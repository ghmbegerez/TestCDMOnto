"""DuckDB transformer for CDM definitions.

Transforms CDM to:
- DDL statements (CREATE TABLE)
- INSERT statements for data
"""

from typing import Any

from geaidataserver.cdm.repo.definition import CDMDefinition, CDMEntity, CDMField


# Type mapping from CDM types to DuckDB types
TYPE_MAP = {
    "string": "VARCHAR",
    "integer": "INTEGER",
    "number": "DECIMAL(18,2)",
    "boolean": "BOOLEAN",
    "datetime": "TIMESTAMP",
    "date": "DATE",
}


class DuckDBTransformer:
    """Transforms CDM definitions to DuckDB schema and data."""

    def __init__(self, cdm: CDMDefinition, schema: str | None = None):
        """Initialize transformer.

        Args:
            cdm: CDM definition to transform
            schema: Optional schema name (e.g., "proj_abc123")
        """
        self.cdm = cdm
        self.schema = schema

    def generate_ddl(self) -> list[str]:
        """Generate CREATE TABLE statements for all entities.

        Returns:
            List of DDL statements
        """
        statements = []

        # Create schema if specified
        if self.schema:
            statements.append(f"CREATE SCHEMA IF NOT EXISTS {self.schema}")

        # Create tables for each entity
        for entity in self.cdm.entities:
            statements.append(self._entity_to_ddl(entity))

        return statements

    def generate_insert(
        self,
        entity_name: str,
        rows: list[dict[str, Any]],
    ) -> list[str]:
        """Generate INSERT statements for data.

        Args:
            entity_name: Name of the entity
            rows: List of row dictionaries

        Returns:
            List of INSERT statements
        """
        entity = self.cdm.get_entity(entity_name)
        if not entity:
            raise ValueError(f"Entity {entity_name} not found in CDM")

        statements = []
        table = self._qualified_table(entity.table_name)

        for row in rows:
            columns = list(row.keys())
            values = []
            for col in columns:
                val = row[col]
                if val is None:
                    values.append("NULL")
                elif isinstance(val, str):
                    # Escape single quotes
                    escaped = val.replace("'", "''")
                    values.append(f"'{escaped}'")
                elif isinstance(val, bool):
                    values.append("TRUE" if val else "FALSE")
                else:
                    values.append(str(val))

            col_str = ", ".join(columns)
            val_str = ", ".join(values)
            statements.append(f"INSERT INTO {table} ({col_str}) VALUES ({val_str})")

        return statements

    def execute_ddl(self, connection) -> None:
        """Execute DDL statements on a DuckDB connection.

        Args:
            connection: DuckDB connection
        """
        for ddl in self.generate_ddl():
            connection.execute(ddl)

    def execute_insert(
        self,
        connection,
        entity_name: str,
        rows: list[dict[str, Any]],
    ) -> int:
        """Execute INSERT statements on a DuckDB connection.

        Args:
            connection: DuckDB connection
            entity_name: Name of the entity
            rows: List of row dictionaries

        Returns:
            Number of rows inserted
        """
        entity = self.cdm.get_entity(entity_name)
        if not entity:
            raise ValueError(f"Entity {entity_name} not found in CDM")

        table = self._qualified_table(entity.table_name)
        inserted = 0

        for row in rows:
            columns = list(row.keys())
            placeholders = ", ".join(["?" for _ in columns])
            col_str = ", ".join(columns)
            values = [row[col] for col in columns]

            connection.execute(
                f"INSERT INTO {table} ({col_str}) VALUES ({placeholders})",
                values
            )
            inserted += 1

        return inserted

    def _entity_to_ddl(self, entity: CDMEntity) -> str:
        """Generate CREATE TABLE for an entity."""
        columns = []

        for field in entity.fields:
            col_def = self._field_to_column(field)
            columns.append(col_def)

        table = self._qualified_table(entity.table_name)
        return f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(columns)})"

    def _field_to_column(self, field: CDMField) -> str:
        """Generate column definition for a field."""
        sql_type = TYPE_MAP.get(field.type, "VARCHAR")
        parts = [field.name, sql_type]

        if field.primary_key:
            parts.append("PRIMARY KEY")
        elif not field.nullable:
            parts.append("NOT NULL")

        return " ".join(parts)

    def _qualified_table(self, table_name: str) -> str:
        """Get fully qualified table name."""
        if self.schema:
            return f"{self.schema}.{table_name}"
        return table_name
