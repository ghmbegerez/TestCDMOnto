"""Connection API - Data operations.

This API handles all data operations through connections:
- Connection CRUD
- Capability execution (execute_sql, traverse, etc.)
- Connection validation

This is the only API that touches actual data.
CDM and Ontology APIs only handle metadata.
"""

from __future__ import annotations

import logging
from typing import Any

from geaidataserver.connections.models import (
    Connection,
    ConnectorType,
    CapabilityResult,
)
from geaidataserver.connections.services.connection_service import ConnectionService

logger = logging.getLogger(__name__)


class ConnectionApi:
    """API for connection management and data operations.

    This API provides:
    - Connection CRUD (create, read, update, delete)
    - Capability execution (the main entry point for data operations)
    - Connection validation

    Usage:
        conn_api = ConnectionApi(service)

        # Create connection
        conn = conn_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": "/data/db"}
        )

        # Execute SQL
        result = conn_api.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_sql",
            params={"sql": "SELECT * FROM users"}
        )

        # Execute DDL
        conn_api.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_ddl",
            params={"sql": "CREATE TABLE test (id INT)"}
        )
    """

    def __init__(self, service: ConnectionService) -> None:
        """Initialize Connection API.

        Args:
            service: ConnectionService for connection operations
        """
        self._service = service

    # -------------------------------------------------------------------------
    # Connector Type Catalog (read-only)
    # -------------------------------------------------------------------------

    def list_connector_types(self) -> list[ConnectorType]:
        """List available connector types.

        Returns:
            List of ConnectorType (duckdb, neo4j, odbc, etc.)
        """
        return self._service.list_connector_types()

    def get_connector_type(self, connector_id: str) -> ConnectorType | None:
        """Get connector type by ID.

        Args:
            connector_id: Connector type ID (e.g., "duckdb")

        Returns:
            ConnectorType if found, None otherwise
        """
        return self._service.get_connector_type(connector_id)

    # -------------------------------------------------------------------------
    # Connection CRUD
    # -------------------------------------------------------------------------

    def create(
        self,
        project_id: str,
        connector_type: str,
        name: str,
        config: dict[str, Any] | None = None,
        auth_ref: str | None = None,
        network_profile: str = "default",
        enabled_capabilities: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Connection:
        """Create a new connection.

        Args:
            project_id: Project this connection belongs to
            connector_type: Type of connector (duckdb, neo4j, odbc)
            name: Human-readable name (e.g., "lakehouse", "graph")
            config: Connector-specific configuration
            auth_ref: Secret reference (e.g., "vault://db/creds")
            network_profile: Network connectivity mode
            enabled_capabilities: Capabilities to enable (all if empty)
            metadata: Additional metadata

        Returns:
            Created Connection

        Raises:
            ValueError: If connector_type is unknown or name already exists
        """
        return self._service.create_connection(
            project_id=project_id,
            connector_type=connector_type,
            name=name,
            config=config,
            auth_ref=auth_ref,
            network_profile=network_profile,
            enabled_capabilities=enabled_capabilities,
            metadata=metadata,
        )

    def get(self, project_id: str, connection_id: str) -> Connection | None:
        """Get connection by ID.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            Connection if found, None otherwise
        """
        return self._service.get_connection(project_id, connection_id)

    def get_by_name(self, project_id: str, name: str) -> Connection | None:
        """Get connection by name.

        Args:
            project_id: Project identifier
            name: Connection name

        Returns:
            Connection if found, None otherwise
        """
        return self._service.get_connection_by_name(project_id, name)

    def list(self, project_id: str) -> list[Connection]:
        """List all connections for a project.

        Args:
            project_id: Project identifier

        Returns:
            List of connections
        """
        return self._service.list_connections(project_id)

    def delete(self, project_id: str, connection_id: str) -> bool:
        """Delete a connection.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            True if deleted, False if not found
        """
        return self._service.delete_connection(project_id, connection_id)

    # -------------------------------------------------------------------------
    # Connection Validation
    # -------------------------------------------------------------------------

    def validate(
        self,
        project_id: str,
        connection_id: str,
    ) -> tuple[bool, str | None]:
        """Validate that a connection is working.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            Tuple of (success, error_message)
        """
        return self._service.validate_connection(project_id, connection_id)

    # -------------------------------------------------------------------------
    # Capability Execution (main data operations entry point)
    # -------------------------------------------------------------------------

    def execute_capability(
        self,
        project_id: str,
        connection_id: str,
        capability: str,
        params: dict[str, Any],
    ) -> CapabilityResult:
        """Execute a capability on a connection.

        This is the main entry point for all data operations:
        - execute_sql: Read-only SQL queries
        - execute_mutation: SQL mutations
        - execute_ddl: DDL statements
        - list_tables: List available tables
        - describe_table: Get table schema
        - traverse: Graph traversal (Neo4j)
        - execute_cypher: Cypher queries (Neo4j)

        Args:
            project_id: Project identifier
            connection_id: Connection identifier
            capability: Capability name
            params: Capability-specific parameters

        Returns:
            CapabilityResult with data or error

        Example:
            # Execute SQL
            result = api.execute_capability(
                project_id="proj-1",
                connection_id="conn-1",
                capability="execute_sql",
                params={"sql": "SELECT * FROM users", "limit": 100}
            )

            if result.success:
                for row in result.data:
                    print(row)
            else:
                print(f"Error: {result.error}")
        """
        return self._service.execute_capability(
            project_id=project_id,
            connection_id=connection_id,
            capability=capability,
            params=params,
        )

    # -------------------------------------------------------------------------
    # Convenience Methods
    # -------------------------------------------------------------------------

    def execute_sql(
        self,
        project_id: str,
        connection_id: str,
        sql: str,
        parameters: list[Any] | None = None,
        limit: int = 1000,
    ) -> CapabilityResult:
        """Execute SQL query (convenience method).

        Args:
            project_id: Project identifier
            connection_id: Connection identifier
            sql: SQL query
            parameters: Query parameters
            limit: Maximum rows to return

        Returns:
            CapabilityResult with query results
        """
        params = {"sql": sql, "limit": limit}
        if parameters:
            params["parameters"] = parameters

        return self.execute_capability(
            project_id=project_id,
            connection_id=connection_id,
            capability="execute_sql",
            params=params,
        )

    def execute_ddl(
        self,
        project_id: str,
        connection_id: str,
        sql: str,
    ) -> CapabilityResult:
        """Execute DDL statement (convenience method).

        Args:
            project_id: Project identifier
            connection_id: Connection identifier
            sql: DDL statement

        Returns:
            CapabilityResult
        """
        return self.execute_capability(
            project_id=project_id,
            connection_id=connection_id,
            capability="execute_ddl",
            params={"sql": sql},
        )

    def list_tables(
        self,
        project_id: str,
        connection_id: str,
        schema: str = "main",
    ) -> CapabilityResult:
        """List tables in schema (convenience method).

        Args:
            project_id: Project identifier
            connection_id: Connection identifier
            schema: Schema name

        Returns:
            CapabilityResult with table list
        """
        return self.execute_capability(
            project_id=project_id,
            connection_id=connection_id,
            capability="list_tables",
            params={"schema": schema},
        )

    # -------------------------------------------------------------------------
    # Lifecycle
    # -------------------------------------------------------------------------

    def close_all(self) -> None:
        """Close all active connectors."""
        self._service.close_all_connectors()

    def close(self, project_id: str, connection_id: str) -> None:
        """Close a specific connector."""
        self._service.close_connector(project_id, connection_id)
