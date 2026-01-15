"""Connection adapter that uses ConnectionApi for database access.

This adapter implements ConnectionRepositoryAdapter protocol but routes all
database operations through ConnectionApi instead of direct access.

This creates a two-tier system:
- Bootstrap connections: Loaded from config (not stored in DB)
- User connections: Stored in DB via the system bootstrap connection
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, TYPE_CHECKING

from geaidataserver.connections.models import Connection, ConnectionStatus

if TYPE_CHECKING:
    from geaidataserver.api.connection_api import ConnectionApi

logger = logging.getLogger(__name__)

# Schema for connection metadata tables
SCHEMA = "geai_dp"


class ConnectionDuckDBAdapter:
    """Connection repository adapter that uses ConnectionApi.

    Instead of direct database access, all operations go through
    the Connections module via ConnectionApi (using the system connection).

    This adapter stores user-defined connections in the database.
    Bootstrap connections (like "system") are NOT stored here.

    Usage:
        conn_api = ConnectionApi(service)
        adapter = ConnectionDuckDBAdapter(conn_api)
        repository = ConnectionRepository(adapter, bootstrap_connections=[...])
    """

    def __init__(
        self,
        connection_api: "ConnectionApi",
        system_connection_id: str = "system",
        system_project_id: str = "__system__",
    ) -> None:
        """Initialize Connection adapter.

        Args:
            connection_api: ConnectionApi for database operations
            system_connection_id: ID of system connection for metadata storage
            system_project_id: Project ID for system operations
        """
        self._api = connection_api
        self._conn_id = system_connection_id
        self._project_id = system_project_id
        self._initialized = False

    def _ensure_schema(self) -> None:
        """Ensure connection schema and tables exist."""
        if self._initialized:
            return

        # Create schema
        self._execute_ddl(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

        # Create connections table
        self._execute_ddl(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.connections (
                id VARCHAR PRIMARY KEY,
                project_id VARCHAR NOT NULL,
                connector_type VARCHAR NOT NULL,
                name VARCHAR NOT NULL,
                config JSON,
                auth_ref VARCHAR,
                network_profile VARCHAR DEFAULT 'default',
                enabled_capabilities JSON,
                status VARCHAR DEFAULT 'active',
                metadata JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(project_id, name)
            )
        """)

        # Create index for project lookups
        self._execute_ddl(f"""
            CREATE INDEX IF NOT EXISTS idx_connections_project
            ON {SCHEMA}.connections(project_id)
        """)

        self._initialized = True
        logger.debug("Connection schema initialized via ConnectionApi")

    def _execute_ddl(self, sql: str) -> None:
        """Execute DDL statement via ConnectionApi."""
        result = self._api.execute_ddl(
            project_id=self._project_id,
            connection_id=self._conn_id,
            sql=sql,
        )
        if not result.success:
            logger.error(f"DDL failed: {result.error}")

    def _execute_sql(self, sql: str, parameters: list[Any] | None = None) -> list[dict]:
        """Execute SQL query via ConnectionApi."""
        result = self._api.execute_sql(
            project_id=self._project_id,
            connection_id=self._conn_id,
            sql=sql,
            parameters=parameters,
        )
        if not result.success:
            logger.error(f"SQL query failed: {result.error}")
            return []
        return result.data

    def _execute_mutation(self, sql: str, parameters: list[Any] | None = None) -> bool:
        """Execute SQL mutation via ConnectionApi."""
        result = self._api.execute_capability(
            project_id=self._project_id,
            connection_id=self._conn_id,
            capability="execute_mutation",
            params={"sql": sql, "parameters": parameters or []},
        )
        if not result.success:
            logger.error(f"Mutation failed: {result.error}")
            return False
        return True

    # -------------------------------------------------------------------------
    # ConnectionRepositoryAdapter Protocol Implementation
    # -------------------------------------------------------------------------

    def save_connection(self, connection: Connection) -> None:
        """Save a connection to database."""
        self._ensure_schema()

        now = datetime.now(timezone.utc).isoformat()
        config = json.dumps(connection.config or {})
        capabilities = json.dumps(connection.enabled_capabilities or [])
        metadata = json.dumps(connection.metadata or {})

        # UPSERT connection
        self._execute_mutation(f"""
            INSERT INTO {SCHEMA}.connections
            (id, project_id, connector_type, name, config, auth_ref,
             network_profile, enabled_capabilities, status, metadata,
             created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (id) DO UPDATE SET
                connector_type = EXCLUDED.connector_type,
                name = EXCLUDED.name,
                config = EXCLUDED.config,
                auth_ref = EXCLUDED.auth_ref,
                network_profile = EXCLUDED.network_profile,
                enabled_capabilities = EXCLUDED.enabled_capabilities,
                status = EXCLUDED.status,
                metadata = EXCLUDED.metadata,
                updated_at = EXCLUDED.updated_at
        """, [
            connection.id, connection.project_id, connection.connector_type,
            connection.name, config, connection.auth_ref, connection.network_profile,
            capabilities, connection.status.value, metadata, now, now
        ])

        logger.debug(f"Saved connection {connection.name} ({connection.id}) via ConnectionApi")

    def get_connection(self, project_id: str, connection_id: str) -> Connection | None:
        """Get connection by ID."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT * FROM {SCHEMA}.connections "
            f"WHERE project_id = ? AND id = ?",
            [project_id, connection_id],
        )

        if not rows:
            return None

        return self._row_to_connection(rows[0])

    def get_connection_by_name(self, project_id: str, name: str) -> Connection | None:
        """Get connection by name."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT * FROM {SCHEMA}.connections "
            f"WHERE project_id = ? AND name = ?",
            [project_id, name],
        )

        if not rows:
            return None

        return self._row_to_connection(rows[0])

    def list_connections(self, project_id: str) -> list[Connection]:
        """List all connections for a project."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT * FROM {SCHEMA}.connections "
            f"WHERE project_id = ? ORDER BY name",
            [project_id],
        )

        return [self._row_to_connection(row) for row in rows]

    def delete_connection(self, project_id: str, connection_id: str) -> bool:
        """Delete a connection."""
        self._ensure_schema()

        return self._execute_mutation(
            f"DELETE FROM {SCHEMA}.connections "
            f"WHERE project_id = ? AND id = ?",
            [project_id, connection_id],
        )

    def connection_exists(self, project_id: str, connection_id: str) -> bool:
        """Check if connection exists."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT 1 FROM {SCHEMA}.connections "
            f"WHERE project_id = ? AND id = ?",
            [project_id, connection_id],
        )

        return len(rows) > 0

    # -------------------------------------------------------------------------
    # Serialization Helpers
    # -------------------------------------------------------------------------

    def _parse_json(self, value: Any) -> Any:
        """Parse JSON string or return value."""
        if value is None:
            return None
        if isinstance(value, (dict, list)):
            return value
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return None
        return None

    def _row_to_connection(self, row: dict[str, Any]) -> Connection:
        """Convert DB row to Connection."""
        return Connection(
            id=row["id"],
            project_id=row["project_id"],
            connector_type=row["connector_type"],
            name=row["name"],
            config=self._parse_json(row.get("config")) or {},
            auth_ref=row.get("auth_ref"),
            network_profile=row.get("network_profile", "default"),
            enabled_capabilities=self._parse_json(row.get("enabled_capabilities")) or [],
            status=ConnectionStatus(row.get("status", "active")),
            metadata=self._parse_json(row.get("metadata")) or {},
        )
