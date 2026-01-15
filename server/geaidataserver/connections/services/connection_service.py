"""Connection Service - business logic for connections.

Manages connector lifecycle and capability execution.
"""

from __future__ import annotations

import logging
from typing import Any, TYPE_CHECKING

from geaidataserver.connections.models import (
    Connection,
    CapabilityResult,
    get_connector_type,
    list_connector_types,
    ConnectorType,
)
from geaidataserver.connections.repository import ConnectionRepository
from geaidataserver.connections.connectors.base import Connector
from geaidataserver.connections.connectors.duckdb_connector import DuckDBConnector
from geaidataserver.connections.connectors.neo4j_connector import Neo4jConnector, NEO4J_AVAILABLE

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


# Registry of connector implementations
CONNECTOR_REGISTRY: dict[str, type[Connector]] = {
    "duckdb": DuckDBConnector,
}

# Add Neo4j if available
if NEO4J_AVAILABLE:
    CONNECTOR_REGISTRY["neo4j"] = Neo4jConnector


class ConnectionService:
    """Service for managing connections and executing capabilities.

    Usage:
        repo = ConnectionRepository(adapter)
        service = ConnectionService(repo)

        # Create connection
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": "/data/db"}
        )

        # Execute capability
        result = service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_sql",
            params={"sql": "SELECT * FROM users"}
        )

        # With bootstrap connections
        from geaidataserver.connections.bootstrap import load_bootstrap_connections
        bootstrap = load_bootstrap_connections()
        repo = ConnectionRepository(adapter, bootstrap_connections=bootstrap)
        service = ConnectionService(repo)
        service.register_bootstrap_connectors()  # Pre-connects bootstrap
    """

    def __init__(self, repository: ConnectionRepository) -> None:
        self._repository = repository
        self._active_connectors: dict[str, Connector] = {}

    # -------------------------------------------------------------------------
    # Bootstrap Operations
    # -------------------------------------------------------------------------

    def register_bootstrap_connectors(self) -> None:
        """Pre-register connectors for bootstrap connections.

        This connects to all bootstrap connections at startup, making them
        immediately available for use (e.g., system connection for CDM storage).
        """
        bootstrap_conns = self._repository.get_bootstrap_connections()

        for conn in bootstrap_conns:
            try:
                connector = self._get_or_create_connector(conn)
                logger.info(
                    f"Registered bootstrap connector: {conn.name} ({conn.id}) "
                    f"[{conn.connector_type}]"
                )
            except Exception as e:
                logger.error(
                    f"Failed to register bootstrap connector {conn.name}: {e}"
                )
                raise RuntimeError(
                    f"Bootstrap connection '{conn.name}' failed to connect: {e}"
                )

    def get_bootstrap_connection(self, connection_id: str) -> Connection | None:
        """Get a bootstrap connection by ID.

        Args:
            connection_id: Connection identifier (e.g., "system")

        Returns:
            Connection if it's a bootstrap connection, None otherwise
        """
        if self._repository.is_bootstrap(connection_id):
            for conn in self._repository.get_bootstrap_connections():
                if conn.id == connection_id:
                    return conn
        return None

    def is_bootstrap_connection(self, connection_id: str) -> bool:
        """Check if a connection is a bootstrap connection."""
        return self._repository.is_bootstrap(connection_id)

    # -------------------------------------------------------------------------
    # Connector Type Operations (catalog)
    # -------------------------------------------------------------------------

    def list_connector_types(self) -> list[ConnectorType]:
        """List available connector types."""
        return list_connector_types()

    def get_connector_type(self, connector_id: str) -> ConnectorType | None:
        """Get connector type by ID."""
        return get_connector_type(connector_id)

    # -------------------------------------------------------------------------
    # Connection CRUD
    # -------------------------------------------------------------------------

    def create_connection(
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
            name: Human-readable name
            config: Connector-specific configuration
            auth_ref: Secret reference
            network_profile: Network connectivity mode
            enabled_capabilities: List of enabled capabilities
            metadata: Additional metadata

        Returns:
            Created Connection

        Raises:
            ValueError: If connector_type is unknown
        """
        # Validate connector type
        ct = get_connector_type(connector_type)
        if not ct:
            raise ValueError(f"Unknown connector type: {connector_type}")

        # Validate capabilities if specified
        if enabled_capabilities:
            for cap in enabled_capabilities:
                if not ct.has_capability(cap):
                    raise ValueError(
                        f"Capability '{cap}' is not supported by connector '{connector_type}'"
                    )

        return self._repository.create(
            project_id=project_id,
            connector_type=connector_type,
            name=name,
            config=config,
            auth_ref=auth_ref,
            network_profile=network_profile,
            enabled_capabilities=enabled_capabilities,
            metadata=metadata,
        )

    def get_connection(self, project_id: str, connection_id: str) -> Connection | None:
        """Get connection by ID."""
        return self._repository.get(project_id, connection_id)

    def get_connection_by_name(self, project_id: str, name: str) -> Connection | None:
        """Get connection by name."""
        return self._repository.get_by_name(project_id, name)

    def list_connections(self, project_id: str) -> list[Connection]:
        """List all connections for a project."""
        return self._repository.list(project_id)

    def delete_connection(self, project_id: str, connection_id: str) -> bool:
        """Delete a connection."""
        # Close connector if active
        key = f"{project_id}:{connection_id}"
        if key in self._active_connectors:
            try:
                self._active_connectors[key].disconnect()
            except Exception as e:
                logger.warning(f"Error disconnecting: {e}")
            del self._active_connectors[key]

        return self._repository.delete(project_id, connection_id)

    # -------------------------------------------------------------------------
    # Connection Validation
    # -------------------------------------------------------------------------

    def validate_connection(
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
        connection = self._repository.get(project_id, connection_id)
        if not connection:
            return False, f"Connection not found: {connection_id}"

        connector = self._get_or_create_connector(connection)
        return connector.validate_connection()

    # -------------------------------------------------------------------------
    # Capability Execution
    # -------------------------------------------------------------------------

    def execute_capability(
        self,
        project_id: str,
        connection_id: str,
        capability: str,
        params: dict[str, Any],
    ) -> CapabilityResult:
        """Execute a capability on a connection.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier
            capability: Capability name
            params: Capability parameters

        Returns:
            CapabilityResult with data or error
        """
        # Get connection
        connection = self._repository.get(project_id, connection_id)
        if not connection:
            return CapabilityResult.error_result(
                f"Connection not found: {connection_id}"
            )

        # Validate capability is enabled
        if not connection.is_capability_enabled(capability):
            return CapabilityResult.error_result(
                f"Capability '{capability}' is not enabled for this connection"
            )

        # Get connector type and validate capability exists
        ct = get_connector_type(connection.connector_type)
        if not ct or not ct.has_capability(capability):
            return CapabilityResult.error_result(
                f"Capability '{capability}' is not supported by connector "
                f"'{connection.connector_type}'"
            )

        # Get or create connector
        try:
            connector = self._get_or_create_connector(connection)
        except Exception as e:
            return CapabilityResult.error_result(f"Connection failed: {e}")

        # Execute capability
        return connector.execute(capability, params)

    def _get_or_create_connector(self, connection: Connection) -> Connector:
        """Get existing connector or create new one.

        Args:
            connection: Connection configuration

        Returns:
            Connector instance

        Raises:
            ValueError: If connector type is not implemented
        """
        key = f"{connection.project_id}:{connection.id}"

        if key not in self._active_connectors:
            connector_class = CONNECTOR_REGISTRY.get(connection.connector_type)
            if not connector_class:
                raise ValueError(
                    f"No implementation for connector type: {connection.connector_type}"
                )

            connector = connector_class(connection)
            connector.connect()
            self._active_connectors[key] = connector

        return self._active_connectors[key]

    # -------------------------------------------------------------------------
    # Lifecycle
    # -------------------------------------------------------------------------

    def close_all_connectors(self) -> None:
        """Close all active connectors."""
        for key, connector in list(self._active_connectors.items()):
            try:
                connector.disconnect()
            except Exception as e:
                logger.warning(f"Error closing connector {key}: {e}")

        self._active_connectors.clear()

    def close_connector(self, project_id: str, connection_id: str) -> None:
        """Close a specific connector."""
        key = f"{project_id}:{connection_id}"
        if key in self._active_connectors:
            try:
                self._active_connectors[key].disconnect()
            except Exception as e:
                logger.warning(f"Error closing connector {key}: {e}")
            del self._active_connectors[key]
