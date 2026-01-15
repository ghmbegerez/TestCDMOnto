"""Base Connector Protocol.

Defines the interface that all connectors must implement.
"""

from __future__ import annotations

from typing import Protocol, Any, runtime_checkable

from geaidataserver.connections.models import Connection, CapabilityResult


@runtime_checkable
class Connector(Protocol):
    """Protocol for database connectors.

    Each connector type (DuckDB, Neo4j, ODBC) implements this protocol
    to provide capability execution.

    Usage:
        connector = DuckDBConnector(connection)
        result = connector.execute("execute_sql", {"sql": "SELECT 1"})
    """

    def __init__(self, connection: Connection) -> None:
        """Initialize connector with connection config.

        Args:
            connection: Connection instance with config and auth
        """
        ...

    @property
    def connector_type(self) -> str:
        """Return the connector type ID (e.g., 'duckdb', 'neo4j')."""
        ...

    def connect(self) -> None:
        """Establish connection to the data source.

        Raises:
            ConnectionError: If connection fails
        """
        ...

    def disconnect(self) -> None:
        """Close connection to the data source."""
        ...

    def is_connected(self) -> bool:
        """Check if connector is currently connected."""
        ...

    def execute(
        self,
        capability: str,
        params: dict[str, Any],
    ) -> CapabilityResult:
        """Execute a capability.

        Args:
            capability: Capability name (e.g., "execute_sql")
            params: Capability parameters

        Returns:
            CapabilityResult with data or error

        Raises:
            ValueError: If capability is not supported
        """
        ...

    def validate_connection(self) -> tuple[bool, str | None]:
        """Validate that connection is working.

        Returns:
            Tuple of (success, error_message)
        """
        ...


class BaseConnector:
    """Base class with common connector functionality.

    Provides:
    - Connection management
    - Capability validation
    - Error handling
    """

    def __init__(self, connection: Connection) -> None:
        self._connection = connection
        self._connected = False

    @property
    def connection(self) -> Connection:
        """Get the connection configuration."""
        return self._connection

    @property
    def connector_type(self) -> str:
        """Return the connector type ID."""
        return self._connection.connector_type

    def is_connected(self) -> bool:
        """Check if connector is currently connected."""
        return self._connected

    def _validate_capability(self, capability: str) -> None:
        """Validate that capability is enabled for this connection.

        Raises:
            ValueError: If capability is not enabled
        """
        if not self._connection.is_capability_enabled(capability):
            raise ValueError(
                f"Capability '{capability}' is not enabled for connection "
                f"'{self._connection.name}'"
            )

    def _ensure_connected(self) -> None:
        """Ensure connector is connected.

        Raises:
            ConnectionError: If not connected
        """
        if not self._connected:
            raise ConnectionError(
                f"Connector '{self._connection.name}' is not connected. "
                "Call connect() first."
            )
