"""Neo4j transformer for CDM definitions.

Transforms CDM to:
- Cypher DDL (constraints, indexes)
- Node and relationship creation
"""

from typing import Any

try:
    from neo4j import GraphDatabase, Driver
    NEO4J_AVAILABLE = True
except ImportError:
    NEO4J_AVAILABLE = False
    Driver = None

from geaidataserver.cdm.repo.definition import CDMDefinition, CDMEntity, CDMRelationship


class Neo4jTransformer:
    """Transforms CDM definitions to Neo4j schema and data."""

    def __init__(
        self,
        cdm: CDMDefinition,
        project_id: str | None = None,
    ):
        """Initialize transformer.

        Args:
            cdm: CDM definition to transform
            project_id: Optional project ID for multi-tenancy
        """
        self.cdm = cdm
        self.project_id = project_id

    def generate_schema_cypher(self) -> list[str]:
        """Generate Cypher statements for schema (constraints, indexes).

        Returns:
            List of Cypher statements
        """
        statements = []

        for entity in self.cdm.entities:
            label = entity.label

            # Create uniqueness constraint on id
            statements.append(
                f"CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS "
                f"FOR (n:{label}) REQUIRE n.id IS UNIQUE"
            )

            # Create index on project_id for multi-tenancy
            if self.project_id:
                statements.append(
                    f"CREATE INDEX {label.lower()}_project IF NOT EXISTS "
                    f"FOR (n:{label}) ON (n._project_id)"
                )

        return statements

    def generate_node_cypher(
        self,
        entity_name: str,
        rows: list[dict[str, Any]],
    ) -> list[str]:
        """Generate Cypher MERGE statements for nodes.

        Args:
            entity_name: Name of the entity
            rows: List of row dictionaries

        Returns:
            List of Cypher statements
        """
        entity = self.cdm.get_entity(entity_name)
        if not entity:
            raise ValueError(f"Entity {entity_name} not found in CDM")

        statements = []
        label = entity.label

        for row in rows:
            props = self._format_properties(row)
            if self.project_id:
                props["_project_id"] = f"'{self.project_id}'"

            props_str = ", ".join([f"{k}: {v}" for k, v in props.items()])
            statements.append(f"MERGE (n:{label} {{id: {props['id']}}}) SET n = {{{props_str}}}")

        return statements

    def generate_relationship_cypher(
        self,
        rows: list[dict[str, Any]],
        entity_name: str,
    ) -> list[str]:
        """Generate Cypher statements for relationships based on *Ref fields.

        Args:
            rows: List of row dictionaries
            entity_name: Name of the entity (target)

        Returns:
            List of Cypher statements
        """
        entity = self.cdm.get_entity(entity_name)
        if not entity:
            return []

        statements = []
        relationships = self.cdm.get_relationships_to(entity_name)

        for row in rows:
            row_id = row.get("id")
            if not row_id:
                continue

            for rel in relationships:
                ref_value = row.get(rel.to_field)
                if not ref_value:
                    continue

                # Ensure related node exists
                statements.append(
                    f"MERGE (n:{rel.from_entity} {{id: '{ref_value}'}})"
                )

                # Create relationship
                statements.append(
                    f"MATCH (a:{rel.from_entity} {{id: '{ref_value}'}}) "
                    f"MATCH (b:{entity.label} {{id: '{row_id}'}}) "
                    f"MERGE (a)-[:{rel.name}]->(b)"
                )

        return statements

    def execute_schema(self, driver: "Driver") -> None:
        """Execute schema creation on Neo4j.

        Args:
            driver: Neo4j driver
        """
        if not NEO4J_AVAILABLE:
            raise RuntimeError("Neo4j driver not installed")

        with driver.session() as session:
            for cypher in self.generate_schema_cypher():
                try:
                    session.run(cypher)
                except Exception:
                    pass  # Constraint might already exist

    def execute_insert(
        self,
        driver: "Driver",
        entity_name: str,
        rows: list[dict[str, Any]],
    ) -> int:
        """Execute node and relationship creation on Neo4j.

        Args:
            driver: Neo4j driver
            entity_name: Name of the entity
            rows: List of row dictionaries

        Returns:
            Number of nodes inserted
        """
        if not NEO4J_AVAILABLE:
            raise RuntimeError("Neo4j driver not installed")

        entity = self.cdm.get_entity(entity_name)
        if not entity:
            raise ValueError(f"Entity {entity_name} not found in CDM")

        inserted = 0
        label = entity.label
        relationships = self.cdm.get_relationships_to(entity_name)

        with driver.session() as session:
            for row in rows:
                # Insert node
                props = {**row}
                if self.project_id:
                    props["_project_id"] = self.project_id

                # Remove None values
                props = {k: v for k, v in props.items() if v is not None}

                props_str = ", ".join([f"{k}: ${k}" for k in props.keys()])
                session.run(
                    f"MERGE (n:{label} {{id: $id}}) SET n = {{{props_str}}}",
                    props
                )
                inserted += 1

                # Create relationships
                for rel in relationships:
                    ref_value = row.get(rel.to_field)
                    if not ref_value:
                        continue

                    # Ensure related node exists
                    session.run(
                        f"MERGE (n:{rel.from_entity} {{id: $id}})",
                        {"id": ref_value}
                    )

                    # Create relationship
                    session.run(
                        f"MATCH (a:{rel.from_entity} {{id: $from_id}}) "
                        f"MATCH (b:{label} {{id: $to_id}}) "
                        f"MERGE (a)-[:{rel.name}]->(b)",
                        {"from_id": ref_value, "to_id": row.get("id")}
                    )

        return inserted

    def _format_properties(self, row: dict[str, Any]) -> dict[str, str]:
        """Format row values for Cypher."""
        result = {}
        for key, value in row.items():
            if value is None:
                continue
            elif isinstance(value, str):
                escaped = value.replace("'", "\\'")
                result[key] = f"'{escaped}'"
            elif isinstance(value, bool):
                result[key] = "true" if value else "false"
            else:
                result[key] = str(value)
        return result
