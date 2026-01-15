"""Connection Repository - persistence layer for connections.

Manages CRUD operations for Connection entities.
Uses the adapter pattern to support different storage backends.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import uuid4

from geaidataserver.connections.models import Connection, ConnectionStatus
from geaidataserver.adapters.protocols import ConnectionRepositoryAdapter

logger = logging.getLogger(__name__)


class ConnectionRepository:
    """Repository for Connection entities.

    Uses an adapter for actual storage operations.
    Supports bootstrap connections loaded from config (not stored in DB).

    Usage:
        adapter = ConnectionDuckDBAdapter(conn)
        repo = ConnectionRepository(adapter)

        # Create connection
        connection = repo.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": "/data/db"}
        )

        # Get connection
        conn = repo.get(project_id="proj-1", connection_id="conn-1")
        conn = repo.get_by_name(project_id="proj-1", name="lakehouse")

        # With bootstrap connections (loaded from config, not DB)
        from geaidataserver.connections.bootstrap import load_bootstrap_connections
        bootstrap = load_bootstrap_connections()
        repo = ConnectionRepository(adapter, bootstrap_connections=bootstrap)
    """

    def __init__(
        self,
        adapter: ConnectionRepositoryAdapter,
        bootstrap_connections: list[Connection] | None = None,
    ) -> None:
        """Initialize repository.

        Args:
            adapter: Storage adapter for persistence
            bootstrap_connections: Connections loaded from config (not stored in DB)
        """
        self._adapter = adapter
        # Index bootstrap connections by ID for fast lookup
        self._bootstrap: dict[str, Connection] = {}
        self._bootstrap_by_name: dict[str, Connection] = {}
        for conn in bootstrap_connections or []:
            self._bootstrap[conn.id] = conn
            key = f"{conn.project_id}:{conn.name}"
            self._bootstrap_by_name[key] = conn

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
            name: Human-readable name
            config: Connector-specific configuration
            auth_ref: Secret reference
            network_profile: Network connectivity mode
            enabled_capabilities: List of enabled capabilities
            metadata: Additional metadata

        Returns:
            Created Connection

        Raises:
            ValueError: If connection with same name exists in project
        """
        # Check for duplicate name
        existing = self.get_by_name(project_id, name)
        if existing:
            raise ValueError(
                f"Connection with name '{name}' already exists in project '{project_id}'"
            )

        connection = Connection(
            id=str(uuid4()),
            project_id=project_id,
            connector_type=connector_type,
            name=name,
            config=config or {},
            auth_ref=auth_ref,
            network_profile=network_profile,
            enabled_capabilities=enabled_capabilities or [],
            status=ConnectionStatus.ACTIVE,
            metadata=metadata or {},
        )

        self._adapter.save_connection(connection)
        logger.info(f"Created connection '{name}' ({connection.id}) in project '{project_id}'")

        return connection

    def get(self, project_id: str, connection_id: str) -> Connection | None:
        """Get connection by ID.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            Connection if found, None otherwise
        """
        # Check bootstrap connections first (not stored in DB)
        if connection_id in self._bootstrap:
            return self._bootstrap[connection_id]
        return self._adapter.get_connection(project_id, connection_id)

    def get_by_name(self, project_id: str, name: str) -> Connection | None:
        """Get connection by name.

        Args:
            project_id: Project identifier
            name: Connection name

        Returns:
            Connection if found, None otherwise
        """
        # Check bootstrap connections first
        key = f"{project_id}:{name}"
        if key in self._bootstrap_by_name:
            return self._bootstrap_by_name[key]
        return self._adapter.get_connection_by_name(project_id, name)

    def list(self, project_id: str) -> list[Connection]:
        """List all connections for a project.

        Args:
            project_id: Project identifier

        Returns:
            List of connections (includes bootstrap connections)
        """
        # Get bootstrap connections for this project
        bootstrap_conns = [
            conn for conn in self._bootstrap.values()
            if conn.project_id == project_id
        ]
        # Get stored connections
        stored_conns = self._adapter.list_connections(project_id)
        # Combine (bootstrap first)
        return bootstrap_conns + stored_conns

    def update(self, connection: Connection) -> None:
        """Update a connection.

        Args:
            connection: Connection to update

        Raises:
            ValueError: If trying to update a bootstrap connection
        """
        # Protect bootstrap connections from updates
        if connection.id in self._bootstrap:
            raise ValueError(
                f"Cannot update bootstrap connection '{connection.id}'. "
                "Bootstrap connections are read-only (configured in config file)."
            )
        self._adapter.save_connection(connection)
        logger.info(f"Updated connection '{connection.name}' ({connection.id})")

    def delete(self, project_id: str, connection_id: str) -> bool:
        """Delete a connection.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            True if deleted, False if not found

        Raises:
            ValueError: If trying to delete a bootstrap connection
        """
        # Protect bootstrap connections from deletion
        if connection_id in self._bootstrap:
            raise ValueError(
                f"Cannot delete bootstrap connection '{connection_id}'. "
                "Bootstrap connections are read-only (configured in config file)."
            )
        result = self._adapter.delete_connection(project_id, connection_id)
        if result:
            logger.info(f"Deleted connection '{connection_id}' from project '{project_id}'")
        return result

    def exists(self, project_id: str, connection_id: str) -> bool:
        """Check if connection exists.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            True if exists
        """
        # Check bootstrap first
        if connection_id in self._bootstrap:
            return True
        return self._adapter.connection_exists(project_id, connection_id)

    def is_bootstrap(self, connection_id: str) -> bool:
        """Check if connection is a bootstrap connection.

        Args:
            connection_id: Connection identifier

        Returns:
            True if it's a bootstrap connection
        """
        return connection_id in self._bootstrap

    def get_bootstrap_connections(self) -> list[Connection]:
        """Get all bootstrap connections.

        Returns:
            List of bootstrap connections
        """
        return list(self._bootstrap.values())


class InMemoryConnectionAdapter:
    """In-memory adapter for testing.

    Stores connections in a dict without persistence.
    """

    def __init__(self) -> None:
        self._connections: dict[str, Connection] = {}

    def _key(self, project_id: str, connection_id: str) -> str:
        return f"{project_id}:{connection_id}"

    def save_connection(self, connection: Connection) -> None:
        key = self._key(connection.project_id, connection.id)
        self._connections[key] = connection

    def get_connection(self, project_id: str, connection_id: str) -> Connection | None:
        key = self._key(project_id, connection_id)
        return self._connections.get(key)

    def get_connection_by_name(self, project_id: str, name: str) -> Connection | None:
        for conn in self._connections.values():
            if conn.project_id == project_id and conn.name == name:
                return conn
        return None

    def list_connections(self, project_id: str) -> list[Connection]:
        return [
            conn for conn in self._connections.values()
            if conn.project_id == project_id
        ]

    def delete_connection(self, project_id: str, connection_id: str) -> bool:
        key = self._key(project_id, connection_id)
        if key in self._connections:
            del self._connections[key]
            return True
        return False

    def connection_exists(self, project_id: str, connection_id: str) -> bool:
        key = self._key(project_id, connection_id)
        return key in self._connections
