"""Ontology generator from CDM.

Transforms CDM definitions into ontology structures:
- CDM Entity -> ObjectType
- CDM Relationship -> RelationshipType
"""

from geaidataserver.cdm.internals import CDMPack, CDMEntity, CDMRelationship
from geaidataserver.ontology.internals.models import (
    ObjectType,
    RelationshipType,
    OntologyPack,
)


class OntologyGenerator:
    """Generates ontology from CDM definitions."""

    def generate(self, cdm_pack: CDMPack) -> OntologyPack:
        """Generate ontology pack from CDM pack.

        Args:
            cdm_pack: Source CDM pack

        Returns:
            Generated OntologyPack
        """
        object_types = [
            self._entity_to_object_type(entity, cdm_pack.version)
            for entity in cdm_pack.entities
        ]

        relationship_types = [
            self._relationship_to_type(rel, cdm_pack.name, cdm_pack.version)
            for rel in cdm_pack.relationships
        ]

        return OntologyPack(
            name=cdm_pack.name,
            version=cdm_pack.version,
            object_types=object_types,
            relationship_types=relationship_types,
            description=f"Ontology generated from {cdm_pack.name} CDM",
        )

    def _entity_to_object_type(self, entity: CDMEntity, version: str) -> ObjectType:
        """Convert CDM entity to ObjectType."""
        # Build properties from fields
        properties = {}
        for field in entity.fields:
            properties[field.name] = {
                "type": field.type,
                "nullable": field.nullable,
                "primary_key": field.primary_key,
            }

        return ObjectType(
            ref=entity.ref,
            version=version,
            backed_by_cdm=entity.ref,
            properties=properties,
            table_name=entity.table_name,
            description=entity.description,
        )

    def _relationship_to_type(
        self,
        rel: CDMRelationship,
        pack_name: str,
        version: str,
    ) -> RelationshipType:
        """Convert CDM relationship to RelationshipType."""
        # Generate traversal query
        derived_by = self._generate_derived_by(rel, pack_name)

        # Map cardinality
        cardinality_map = {
            "ONE_TO_ONE": "one-to-one",
            "ONE_TO_MANY": "one-to-many",
            "MANY_TO_ONE": "many-to-one",
            "MANY_TO_MANY": "many-to-many",
        }
        cardinality = cardinality_map.get(rel.cardinality, "many-to-many")

        return RelationshipType(
            ref=f"{pack_name}.{rel.name}",
            version=version,
            from_object=f"{pack_name}.{rel.from_entity}",
            to_object=f"{pack_name}.{rel.to_entity}",
            cardinality=cardinality,
            derived_by=derived_by,
        )

    def _generate_derived_by(self, rel: CDMRelationship, pack_name: str) -> dict:
        """Generate derivation rule for relationship traversal."""
        # Convert entity names to table names (snake_case)
        from_table = self._to_snake_case(rel.from_entity)
        to_table = self._to_snake_case(rel.to_entity)

        # Generate SQL for traversal
        query = f"""
            SELECT t.*
            FROM {to_table} t
            JOIN {from_table} f ON t.{rel.to_field} = f.{rel.from_field}
            WHERE f.{rel.from_field} = ?
        """.strip()

        return {
            "type": "sql",
            "query": query,
            "from_table": from_table,
            "to_table": to_table,
            "join_field": rel.to_field,
        }

    def _to_snake_case(self, name: str) -> str:
        """Convert PascalCase to snake_case."""
        result = []
        for i, char in enumerate(name):
            if char.isupper() and i > 0:
                result.append("_")
            result.append(char.lower())
        return "".join(result)


def generate_ontology_from_cdm(cdm_pack: CDMPack) -> OntologyPack:
    """Convenience function to generate ontology from CDM.

    Args:
        cdm_pack: Source CDM pack

    Returns:
        Generated OntologyPack
    """
    generator = OntologyGenerator()
    return generator.generate(cdm_pack)
