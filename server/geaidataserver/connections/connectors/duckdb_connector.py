"""DuckDB Connector implementation.

Provides capability execution for DuckDB databases.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import duckdb

from geaidataserver.connections.models import Connection, CapabilityResult
from geaidataserver.connections.connectors.base import BaseConnector

logger = logging.getLogger(__name__)


class DuckDBConnector(BaseConnector):
    """DuckDB connector for SQL operations.

    Capabilities:
        - execute_sql: Read-only SQL queries
        - execute_mutation: SQL mutations (INSERT/UPDATE/DELETE)
        - execute_ddl: DDL statements (CREATE/ALTER/DROP)
        - list_tables: List tables in schema
        - describe_table: Get table schema

    Usage:
        connection = Connection(
            id="conn-1",
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": "/data/project.db"}
        )
        connector = DuckDBConnector(connection)
        connector.connect()

        result = connector.execute("execute_sql", {"sql": "SELECT * FROM users"})
        print(result.data)

        connector.disconnect()
    """

    def __init__(self, connection: Connection) -> None:
        super().__init__(connection)
        self._conn: duckdb.DuckDBPyConnection | None = None

    @property
    def connector_type(self) -> str:
        return "duckdb"

    def connect(self) -> None:
        """Connect to DuckDB database."""
        if self._connected:
            return

        config = self._connection.config
        path = config.get("path", ":memory:")
        read_only = config.get("read_only", False)

        try:
            self._conn = duckdb.connect(path, read_only=read_only)
            self._connected = True
            logger.info(f"Connected to DuckDB: {path}")
        except Exception as e:
            logger.error(f"Failed to connect to DuckDB: {e}")
            raise ConnectionError(f"DuckDB connection failed: {e}") from e

    def disconnect(self) -> None:
        """Close DuckDB connection."""
        if self._conn:
            try:
                self._conn.close()
            except Exception as e:
                logger.warning(f"Error closing DuckDB connection: {e}")
            finally:
                self._conn = None
                self._connected = False
                logger.info("Disconnected from DuckDB")

    def validate_connection(self) -> tuple[bool, str | None]:
        """Validate DuckDB connection."""
        try:
            if not self._connected:
                self.connect()
            self._conn.execute("SELECT 1")
            return True, None
        except Exception as e:
            return False, str(e)

    def execute(
        self,
        capability: str,
        params: dict[str, Any],
    ) -> CapabilityResult:
        """Execute a DuckDB capability.

        Args:
            capability: One of execute_sql, execute_mutation, execute_ddl,
                       list_tables, describe_table
            params: Capability-specific parameters

        Returns:
            CapabilityResult with data or error
        """
        self._validate_capability(capability)
        self._ensure_connected()

        start_time = time.time()

        try:
            if capability == "execute_sql":
                result = self._execute_sql(params)
            elif capability == "execute_mutation":
                result = self._execute_mutation(params)
            elif capability == "execute_ddl":
                result = self._execute_ddl(params)
            elif capability == "list_tables":
                result = self._list_tables(params)
            elif capability == "describe_table":
                result = self._describe_table(params)
            else:
                return CapabilityResult.error_result(
                    f"Unknown capability: {capability}"
                )

            result.execution_time_ms = (time.time() - start_time) * 1000
            return result

        except Exception as e:
            logger.error(f"DuckDB capability '{capability}' failed: {e}")
            return CapabilityResult.error_result(str(e))

    def _execute_sql(self, params: dict[str, Any]) -> CapabilityResult:
        """Execute read-only SQL query."""
        sql = params.get("sql", "")
        parameters = params.get("parameters", [])
        limit = params.get("limit", 1000)

        if not sql:
            return CapabilityResult.error_result("SQL query is required")

        # Add limit if not present (check for LIMIT keyword, not substring)
        sql_upper = sql.upper().strip()
        has_limit = " LIMIT " in sql_upper or sql_upper.endswith(" LIMIT") or sql_upper.rstrip(";").endswith(" LIMIT")
        if not has_limit and sql_upper.startswith("SELECT"):
            sql = f"{sql} LIMIT {limit}"

        if parameters:
            result = self._conn.execute(sql, parameters)
        else:
            result = self._conn.execute(sql)

        columns = [desc[0] for desc in result.description] if result.description else []
        rows = result.fetchall()

        # Convert to list of dicts
        data = [dict(zip(columns, row)) for row in rows]

        return CapabilityResult.success_result(data, columns)

    def _execute_mutation(self, params: dict[str, Any]) -> CapabilityResult:
        """Execute SQL mutation (INSERT/UPDATE/DELETE)."""
        sql = params.get("sql", "")
        parameters = params.get("parameters", [])

        if not sql:
            return CapabilityResult.error_result("SQL statement is required")

        if parameters:
            self._conn.execute(sql, parameters)
        else:
            self._conn.execute(sql)

        return CapabilityResult(
            success=True,
            data=[],
            row_count=self._conn.rowcount if hasattr(self._conn, 'rowcount') else 0,
        )

    def _execute_ddl(self, params: dict[str, Any]) -> CapabilityResult:
        """Execute DDL statement."""
        sql = params.get("sql", "")

        if not sql:
            return CapabilityResult.error_result("DDL statement is required")

        self._conn.execute(sql)

        return CapabilityResult(success=True, data=[])

    def _list_tables(self, params: dict[str, Any]) -> CapabilityResult:
        """List tables in schema."""
        schema = params.get("schema", "main")

        sql = """
            SELECT table_name, table_type
            FROM information_schema.tables
            WHERE table_schema = ?
            ORDER BY table_name
        """

        result = self._conn.execute(sql, [schema])
        columns = ["table_name", "table_type"]
        rows = result.fetchall()
        data = [dict(zip(columns, row)) for row in rows]

        return CapabilityResult.success_result(data, columns)

    def _describe_table(self, params: dict[str, Any]) -> CapabilityResult:
        """Get table schema."""
        table = params.get("table", "")
        schema = params.get("schema", "main")

        if not table:
            return CapabilityResult.error_result("Table name is required")

        sql = """
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = ? AND table_name = ?
            ORDER BY ordinal_position
        """

        result = self._conn.execute(sql, [schema, table])
        columns = ["column_name", "data_type", "is_nullable", "column_default"]
        rows = result.fetchall()
        data = [dict(zip(columns, row)) for row in rows]

        return CapabilityResult.success_result(data, columns)

    # -------------------------------------------------------------------------
    # Context manager support
    # -------------------------------------------------------------------------

    def __enter__(self) -> "DuckDBConnector":
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.disconnect()
