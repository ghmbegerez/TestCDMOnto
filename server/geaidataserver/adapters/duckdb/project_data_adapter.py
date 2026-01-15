"""DuckDB adapter for project-scoped data operations.

This adapter handles SQL execution within project-specific schemas,
used for CDM entity data tables.
"""

import hashlib
from typing import Any

import duckdb

from geaidataserver.cdm.internals.models import CDMField


class ProjectDataDuckDBAdapter:
    """DuckDB implementation of ProjectDataAdapter.

    Handles:
    - Project schema naming (proj_{hash})
    - SQL execution in project context
    - Entity table creation from CDM definitions
    """

    def __init__(
        self,
        connection: duckdb.DuckDBPyConnection,
        schema: str = "geai_dp",
    ):
        """Initialize adapter.

        Args:
            connection: DuckDB connection
            schema: Default schema name (for returning to after project ops)
        """
        self._conn = connection
        self._schema = schema

    def get_schema_name(self, project_id: str) -> str:
        """Get schema name for a project.

        Uses MD5 hash prefix for consistent, short schema names.

        Args:
            project_id: Project identifier

        Returns:
            Schema name (e.g., "proj_abc12345")
        """
        return f"proj_{hashlib.md5(project_id.encode()).hexdigest()[:8]}"

    def create_schema(self, project_id: str) -> str:
        """Create schema for a project.

        Args:
            project_id: Project identifier

        Returns:
            Created schema name
        """
        schema = self.get_schema_name(project_id)
        self._conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        return schema

    def execute(
        self,
        project_id: str,
        sql: str,
        params: list[Any] | None = None,
    ) -> None:
        """Execute SQL in project context.

        Sets search_path to project schema, executes, then restores.

        Args:
            project_id: Project identifier
            sql: SQL statement to execute
            params: Query parameters
        """
        schema = self.get_schema_name(project_id)
        self._conn.execute(f'SET search_path TO "{schema}"')
        try:
            if params:
                self._conn.execute(sql, params)
            else:
                self._conn.execute(sql)
        finally:
            self._conn.execute(f'SET search_path TO "{self._schema}"')

    def query(
        self,
        project_id: str,
        sql: str,
        params: list[Any] | None = None,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Query data in project context.

        Args:
            project_id: Project identifier
            sql: SQL query
            params: Query parameters

        Returns:
            Tuple of (rows as dicts, column names)
        """
        schema = self.get_schema_name(project_id)
        self._conn.execute(f'SET search_path TO "{schema}"')
        try:
            if params:
                result = self._conn.execute(sql, params)
            else:
                result = self._conn.execute(sql)

            columns = [desc[0] for desc in result.description] if result.description else []
            rows = [dict(zip(columns, row)) for row in result.fetchall()]
            return rows, columns
        finally:
            self._conn.execute(f'SET search_path TO "{self._schema}"')

    def create_entity_table(
        self,
        project_id: str,
        table_name: str,
        fields: list[CDMField],
    ) -> None:
        """Create a table for a CDM entity.

        Args:
            project_id: Project identifier
            table_name: Table name (snake_case)
            fields: List of CDMField definitions
        """
        schema = self.get_schema_name(project_id)
        columns = self._fields_to_columns(fields)
        sql = f"CREATE TABLE IF NOT EXISTS {schema}.{table_name} ({columns})"
        self._conn.execute(sql)

    def add_column(
        self,
        project_id: str,
        table_name: str,
        column_name: str,
        column_type: str,
    ) -> bool:
        """Add a column to an existing table.

        Args:
            project_id: Project identifier
            table_name: Table name
            column_name: Column name (will be converted to snake_case)
            column_type: Column type string

        Returns:
            True if column was added, False if it already exists
        """
        schema = self.get_schema_name(project_id)
        sql_type = self._type_to_sql(column_type)
        col_name_snake = self._camel_to_snake(column_name)

        try:
            self._conn.execute(
                f"ALTER TABLE {schema}.{table_name} ADD COLUMN {col_name_snake} {sql_type}"
            )
            return True
        except Exception:
            # Column might already exist
            return False

    def table_exists(self, project_id: str, table_name: str) -> bool:
        """Check if a table exists in project schema.

        Args:
            project_id: Project identifier
            table_name: Table name

        Returns:
            True if table exists
        """
        schema = self.get_schema_name(project_id)
        try:
            result = self._conn.execute(f"""
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = ? AND table_name = ?
            """, [schema, table_name]).fetchone()
            return result[0] > 0 if result else False
        except Exception:
            return False

    def execute_ddl(self, project_id: str, ddl: str) -> None:
        """Execute DDL statement directly in project schema.

        For cases where create_entity_table isn't flexible enough.

        Args:
            project_id: Project identifier
            ddl: DDL statement
        """
        schema = self.get_schema_name(project_id)
        # Replace {schema} placeholder if present
        ddl = ddl.replace("{schema}", schema)
        self._conn.execute(ddl)

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    def _fields_to_columns(self, fields: list[CDMField]) -> str:
        """Convert CDM fields to SQL column definitions.

        Args:
            fields: List of CDMField

        Returns:
            SQL column definitions string
        """
        columns = []
        for field in fields:
            col_name = self._camel_to_snake(field.name)
            sql_type = self._type_to_sql(field.type)

            constraints = []
            if field.primary_key:
                constraints.append("PRIMARY KEY")
            if not field.nullable:
                constraints.append("NOT NULL")

            col_def = f"{col_name} {sql_type}"
            if constraints:
                col_def += " " + " ".join(constraints)

            columns.append(col_def)

        return ", ".join(columns)

    def _type_to_sql(self, type_str: str) -> str:
        """Convert type string to SQL type.

        Args:
            type_str: Type string (e.g., "string", "integer")

        Returns:
            SQL type (e.g., "VARCHAR", "INTEGER")
        """
        type_map = {
            "string": "VARCHAR",
            "integer": "INTEGER",
            "int": "INTEGER",
            "number": "DECIMAL(18,2)",
            "decimal": "DECIMAL(18,2)",
            "boolean": "BOOLEAN",
            "bool": "BOOLEAN",
            "datetime": "TIMESTAMP",
            "date": "DATE",
        }
        return type_map.get(type_str.lower(), "VARCHAR")

    def _camel_to_snake(self, name: str) -> str:
        """Convert CamelCase to snake_case.

        Args:
            name: CamelCase string

        Returns:
            snake_case string
        """
        result = []
        for i, char in enumerate(name):
            if char.isupper() and i > 0:
                result.append("_")
            result.append(char.lower())
        return "".join(result)
