"""Example: Extend Ontology ObjectType based on CDM Entity.

This example demonstrates the correct architecture:
1. CDM defines the base data model (entities, fields, relationships)
2. Ontology is generated from CDM (ObjectTypes, RelationshipTypes)
3. Ontology can be EXTENDED to add business-specific semantics

Key concept: CDM is NOT extended. Ontology IS extended.

Pack: RetailBankingCoreDataModel (from FinancialServices)
CDM Entity: Contact (base definition)
Ontology ObjectType: Contact (generated from CDM)
Extended ObjectType: EnterpriseContact (extends Contact in Ontology layer)
"""

import duckdb
from pathlib import Path
import sys

# Add server to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from geaidataserver.cdm.internals.models import CDMPack, CDMEntity, CDMField, CDMRelationship
from geaidataserver.ontology.internals.models import OntologyPack, ObjectType, RelationshipType
from geaidataserver.adapters.duckdb.cdm_repository import CDMDuckDBRepository
from geaidataserver.adapters.duckdb.ontology_repository import OntologyDuckDBRepository


# =============================================================================
# Step 1: Define CDM (Base Data Model - NOT EXTENDED)
# =============================================================================

def create_cdm_pack() -> CDMPack:
    """Create CDM pack with base entities.

    CDM defines the data model structure - these are NOT extended.
    Extensions happen at the Ontology layer.
    """
    contact = CDMEntity(
        name="Contact",
        ref="RetailBankingCoreDataModel.Contact",
        fields=[
            CDMField(name="contactId", type="string", primary_key=True, nullable=False),
            CDMField(name="firstName", type="string"),
            CDMField(name="lastName", type="string"),
            CDMField(name="email", type="string"),
            CDMField(name="phone", type="string"),
        ],
        description="Person with whom a business unit has a relationship.",
        version="1.0",
    )

    account = CDMEntity(
        name="Account",
        ref="RetailBankingCoreDataModel.Account",
        fields=[
            CDMField(name="accountId", type="string", primary_key=True, nullable=False),
            CDMField(name="accountNumber", type="string"),
            CDMField(name="accountType", type="string"),
            CDMField(name="balance", type="number"),
            CDMField(name="contactId", type="string"),  # FK to Contact
        ],
        description="Financial account entity.",
        version="1.0",
    )

    return CDMPack(
        name="RetailBankingCoreDataModel",
        version="1.0",
        entities=[contact, account],
        relationships=[
            CDMRelationship(
                name="HAS_ACCOUNT",
                from_entity="Contact",
                to_entity="Account",
                from_field="contactId",
                to_field="contactId",
                cardinality="ONE_TO_MANY",
            ),
        ],
        description="Retail Banking Core Data Model - CDM definitions.",
    )


# =============================================================================
# Step 2: Generate Ontology from CDM (ObjectTypes, RelationshipTypes)
# =============================================================================

def generate_ontology_from_cdm(cdm_pack: CDMPack) -> OntologyPack:
    """Generate Ontology from CDM Pack.

    This creates ObjectTypes from CDM Entities.
    The generated ObjectTypes can then be EXTENDED.
    """
    object_types = []

    for entity in cdm_pack.entities:
        # Generate ObjectType from CDM Entity
        obj_type = ObjectType(
            ref=f"{cdm_pack.name}.ontology.{entity.name}",
            version=cdm_pack.version,
            backed_by_cdm=entity.ref,  # Links to CDM
            properties={
                "fields": [f.name for f in entity.fields],
                "primary_key": next((f.name for f in entity.fields if f.primary_key), None),
            },
            table_name=entity.table_name,
        )
        object_types.append(obj_type)

    relationship_types = []
    for rel in cdm_pack.relationships:
        rel_type = RelationshipType(
            ref=f"{cdm_pack.name}.ontology.{rel.name}",
            version=cdm_pack.version,
            from_object=f"{cdm_pack.name}.ontology.{rel.from_entity}",
            to_object=f"{cdm_pack.name}.ontology.{rel.to_entity}",
            cardinality=rel.cardinality.lower().replace("_", "-"),
            derived_by={
                "query": f"""
                    SELECT t.* FROM {rel.to_entity.lower()} t
                    WHERE t.{rel.to_field} = ?
                """,
            },
        )
        relationship_types.append(rel_type)

    return OntologyPack(
        name=f"{cdm_pack.name}.ontology",
        version=cdm_pack.version,
        description=f"Ontology generated from {cdm_pack.name} CDM",
        object_types=object_types,
        relationship_types=relationship_types,
    )


# =============================================================================
# Step 3: EXTEND Ontology (This is where extensions happen!)
# =============================================================================

def extend_ontology(base_ontology: OntologyPack) -> OntologyPack:
    """Extend Ontology with business-specific ObjectTypes.

    This is where extensions happen - at the ONTOLOGY level, not CDM.

    Example: Extend Contact ObjectType to create EnterpriseContact
    with additional business semantics.
    """
    # Get base Contact ObjectType
    base_contact = base_ontology.get_object_type("RetailBankingCoreDataModel.ontology.Contact")

    if not base_contact:
        raise ValueError("Base Contact ObjectType not found")

    # Create EXTENDED ObjectType: EnterpriseContact
    # This extends the base Contact with additional properties
    enterprise_contact = ObjectType(
        ref="RetailBankingCoreDataModel.ontology.EnterpriseContact",
        version=base_ontology.version,
        backed_by_cdm=base_contact.backed_by_cdm,  # Still backed by same CDM
        properties={
            # Inherit base properties
            **base_contact.properties,
            # Add extended properties (business semantics)
            "extends": base_contact.ref,  # <-- KEY: This marks it as extension
            "additional_fields": [
                "companyName",
                "jobTitle",
                "department",
                "linkedInProfile",
                "accountManagerId",
                "contractValue",
                "lastContactDate",
                "preferredContactMethod",
            ],
            "business_rules": {
                "requires_account_manager": True,
                "min_contract_value": 10000,
            },
        },
        table_name="enterprise_contact",  # Can have different table
    )

    # Create new relationship for extended type
    enterprise_account_rel = RelationshipType(
        ref="RetailBankingCoreDataModel.ontology.HAS_ENTERPRISE_ACCOUNT",
        version=base_ontology.version,
        from_object="RetailBankingCoreDataModel.ontology.EnterpriseContact",
        to_object="RetailBankingCoreDataModel.ontology.Account",
        cardinality="one-to-many",
        derived_by={
            "query": """
                SELECT a.* FROM account a
                JOIN enterprise_contact ec ON ec.contact_id = a.contact_id
                WHERE ec.contact_id = ?
            """,
        },
    )

    # Create extended ontology pack
    return OntologyPack(
        name=base_ontology.name,
        version=base_ontology.version,
        description=f"{base_ontology.description} (Extended)",
        object_types=base_ontology.object_types + [enterprise_contact],
        relationship_types=base_ontology.relationship_types + [enterprise_account_rel],
    )


# =============================================================================
# Main: Demonstrate the Architecture
# =============================================================================

def main():
    """Demonstrate CDM → Ontology → Extended Ontology flow."""
    print("=" * 70)
    print("Architecture: CDM → Ontology → Extended Ontology")
    print("=" * 70)

    # Step 1: Create CDM (base data model - NOT extended)
    print("\n[1] CDM Layer (Base Data Model - NOT extended)")
    cdm_pack = create_cdm_pack()
    print(f"    Pack: {cdm_pack.name}@{cdm_pack.version}")
    print(f"    Entities (fixed, not extended):")
    for e in cdm_pack.entities:
        print(f"      - {e.name}: {len(e.fields)} fields")

    # Step 2: Generate Ontology from CDM
    print("\n[2] Ontology Layer (Generated from CDM)")
    ontology = generate_ontology_from_cdm(cdm_pack)
    print(f"    Pack: {ontology.name}@{ontology.version}")
    print(f"    ObjectTypes (generated):")
    for ot in ontology.object_types:
        print(f"      - {ot.name} → backed by: {ot.backed_by_cdm}")
    print(f"    RelationshipTypes:")
    for rt in ontology.relationship_types:
        print(f"      - {rt.name}: {rt.from_object} → {rt.to_object}")

    # Step 3: EXTEND Ontology (this is where extensions happen!)
    print("\n[3] Extended Ontology (Business Extensions)")
    extended_ontology = extend_ontology(ontology)
    print(f"    Pack: {extended_ontology.name} (Extended)")
    print(f"    ObjectTypes (including extensions):")
    for ot in extended_ontology.object_types:
        is_ext = "(EXTENDED)" if ot.properties.get("extends") else ""
        print(f"      - {ot.name} {is_ext}")
        if ot.properties.get("extends"):
            print(f"        extends: {ot.properties['extends']}")
            print(f"        additional_fields: {ot.properties.get('additional_fields', [])}")

    # Step 4: Save to DuckDB using adapters
    print("\n[4] Saving to Database using Adapters")

    conn = duckdb.connect(":memory:")

    # Create schemas and tables
    conn.execute("CREATE SCHEMA IF NOT EXISTS geai_dp")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS geai_dp.cdm_pack_definitions (
            id VARCHAR PRIMARY KEY,
            pack_name VARCHAR NOT NULL,
            pack_version VARCHAR NOT NULL,
            description VARCHAR,
            definition VARCHAR,
            created_at TIMESTAMP,
            UNIQUE(pack_name, pack_version)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS geai_dp.ontology_pack_definitions (
            id VARCHAR PRIMARY KEY,
            pack_name VARCHAR NOT NULL,
            pack_version VARCHAR NOT NULL,
            description VARCHAR,
            created_at TIMESTAMP,
            UNIQUE(pack_name, pack_version)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS geai_dp.ontology_object_types (
            id VARCHAR PRIMARY KEY,
            pack_name VARCHAR NOT NULL,
            pack_version VARCHAR NOT NULL,
            type_name VARCHAR NOT NULL,
            type_ref VARCHAR NOT NULL,
            extends VARCHAR,
            properties VARCHAR,
            created_at TIMESTAMP,
            UNIQUE(pack_name, pack_version, type_name)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS geai_dp.ontology_relationship_types (
            id VARCHAR PRIMARY KEY,
            pack_name VARCHAR NOT NULL,
            pack_version VARCHAR NOT NULL,
            type_name VARCHAR NOT NULL,
            type_ref VARCHAR NOT NULL,
            from_type VARCHAR NOT NULL,
            to_type VARCHAR NOT NULL,
            properties VARCHAR,
            created_at TIMESTAMP,
            UNIQUE(pack_name, pack_version, type_name)
        )
    """)

    # Save CDM
    cdm_adapter = CDMDuckDBRepository(conn, schema="geai_dp")
    cdm_adapter.save_pack(cdm_pack)
    print(f"    CDM Pack saved: {cdm_pack.name}")

    # Save Extended Ontology
    onto_adapter = OntologyDuckDBRepository(conn, schema="geai_dp")
    onto_adapter.save_pack(extended_ontology)
    print(f"    Ontology Pack saved: {extended_ontology.name}")

    # Verify
    print("\n[5] Verification")
    retrieved_cdm = cdm_adapter.get_pack("RetailBankingCoreDataModel", "1.0")
    retrieved_onto = onto_adapter.get_pack("RetailBankingCoreDataModel.ontology", "1.0")

    print(f"    CDM retrieved: {retrieved_cdm.name if retrieved_cdm else 'NOT FOUND'}")
    print(f"    Ontology retrieved: {retrieved_onto.name if retrieved_onto else 'NOT FOUND'}")

    if retrieved_onto:
        print(f"    ObjectTypes in Ontology: {len(retrieved_onto.object_types)}")
        for ot in retrieved_onto.object_types:
            ext_info = ""
            if ot.properties.get("extends"):
                ext_info = f" (extends {ot.properties['extends']})"
            print(f"      - {ot.name}{ext_info}")

    print("\n" + "=" * 70)
    print("KEY TAKEAWAY:")
    print("  - CDM defines base data model (NOT extended)")
    print("  - Ontology is generated from CDM")
    print("  - Ontology CAN BE EXTENDED with business semantics")
    print("=" * 70)


if __name__ == "__main__":
    main()
