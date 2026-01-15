"""CDM definition classes.

Defines the structure of a Common Data Model including:
- Entities (tables/node types)
- Fields (columns/properties)
- Relationships (foreign keys/edges)
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CDMField:
    """A field/column in a CDM entity."""

    name: str
    type: str  # string, integer, number, boolean, datetime, date
    nullable: bool = True
    primary_key: bool = False
    description: str | None = None


@dataclass
class CDMRelationship:
    """A relationship between CDM entities."""

    name: str  # e.g., "PLACED", "CONTAINS"
    from_entity: str  # e.g., "Customer"
    to_entity: str  # e.g., "SalesOrder"
    from_field: str  # e.g., "id"
    to_field: str  # e.g., "customerRef"
    cardinality: str = "ONE_TO_MANY"  # ONE_TO_ONE, ONE_TO_MANY, MANY_TO_MANY


@dataclass
class CDMEntity:
    """An entity in the CDM (maps to table in SQL, node type in Neo4j)."""

    name: str  # e.g., "ProductCategory"
    ref: str  # e.g., "Retail.Commerce.ProductCategory"
    fields: list[CDMField] = field(default_factory=list)
    description: str | None = None
    extends_entity: str | None = None  # e.g., "CdmEntity"
    source_name: str | None = None  # e.g., "msrex_productcategory"

    @property
    def primary_key_field(self) -> CDMField | None:
        """Get the primary key field."""
        for f in self.fields:
            if f.primary_key:
                return f
        return None

    @property
    def table_name(self) -> str:
        """Get SQL table name (snake_case)."""
        # SalesOrder -> sales_order
        name = self.name
        result = []
        for i, char in enumerate(name):
            if char.isupper() and i > 0:
                result.append("_")
            result.append(char.lower())
        return "".join(result)

    @property
    def label(self) -> str:
        """Get Neo4j label (PascalCase)."""
        return self.name


@dataclass
class CDMDefinition:
    """A complete CDM definition with entities and relationships."""

    name: str  # e.g., "cross.retail"
    version: str  # e.g., "1.0.0"
    entities: list[CDMEntity] = field(default_factory=list)
    relationships: list[CDMRelationship] = field(default_factory=list)
    description: str | None = None

    def get_entity(self, name: str) -> CDMEntity | None:
        """Get entity by name."""
        for e in self.entities:
            if e.name == name:
                return e
        return None

    def get_entity_by_ref(self, ref: str) -> CDMEntity | None:
        """Get entity by ref."""
        for e in self.entities:
            if e.ref == ref:
                return e
        return None

    def get_relationships_from(self, entity_name: str) -> list[CDMRelationship]:
        """Get relationships originating from an entity."""
        return [r for r in self.relationships if r.from_entity == entity_name]

    def get_relationships_to(self, entity_name: str) -> list[CDMRelationship]:
        """Get relationships pointing to an entity."""
        return [r for r in self.relationships if r.to_entity == entity_name]

    @classmethod
    def from_builtin_pack(cls, pack_name: str, pack_def: dict[str, Any]) -> "CDMDefinition":
        """Create CDMDefinition from builtin pack definition.

        Args:
            pack_name: Pack name (e.g., "cross.retail")
            pack_def: Pack definition dict with tables

        Returns:
            CDMDefinition instance
        """
        entities = []
        relationships = []

        for table_name, table_def in pack_def.get("tables", {}).items():
            fields = []
            for col_name, col_def in table_def.get("columns", {}).items():
                fields.append(CDMField(
                    name=col_name,
                    type=col_def.get("type", "string"),
                    nullable=not col_def.get("primary_key", False),
                    primary_key=col_def.get("primary_key", False),
                ))

                # Detect relationships from *Ref or *_id fields
                if col_name.endswith("Ref") or col_name.endswith("_id"):
                    # customerRef -> Customer, customer_id -> Customer
                    if col_name.endswith("Ref"):
                        related = col_name[:-3]  # customerRef -> customer
                    else:
                        related = col_name[:-3]  # customer_id -> customer

                    # Capitalize first letter
                    related_entity = related[0].upper() + related[1:]

                    # Create relationship
                    entity_name = cls._table_to_entity_name(table_name)
                    rel_name = cls._get_relationship_name(related_entity, entity_name)

                    relationships.append(CDMRelationship(
                        name=rel_name,
                        from_entity=related_entity,
                        to_entity=entity_name,
                        from_field="id",
                        to_field=col_name,
                        cardinality="ONE_TO_MANY",
                    ))

            entity_name = cls._table_to_entity_name(table_name)
            entities.append(CDMEntity(
                name=entity_name,
                ref=table_def.get("table_ref", f"{pack_name}.{entity_name}"),
                fields=fields,
            ))

        return cls(
            name=pack_name,
            version=pack_def.get("version", "1.0.0"),
            entities=entities,
            relationships=relationships,
            description=pack_def.get("description"),
        )

    @staticmethod
    def _table_to_entity_name(table_name: str) -> str:
        """Convert table name to entity name (PascalCase)."""
        # sales_order -> SalesOrder
        parts = table_name.split("_")
        return "".join(p.capitalize() for p in parts)

    @staticmethod
    def _get_relationship_name(from_entity: str, to_entity: str) -> str:
        """Derive relationship name from entity names.

        Pattern: {FromEntity}Has{ToEntity} -> HAS_{TO_ENTITY}
        Example: Customer -> SalesOrder = HAS_SALES_ORDER
        """
        # Convert ToEntity to UPPER_SNAKE_CASE
        to_name = to_entity
        result = []
        for i, char in enumerate(to_name):
            if char.isupper() and i > 0:
                result.append("_")
            result.append(char.upper())
        return "HAS_" + "".join(result)
