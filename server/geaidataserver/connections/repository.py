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
    """

    def __init__(self, adapter: ConnectionRepositoryAdapter) -> None:
        self._adapter = adapter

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
        return self._adapter.get_connection(project_id, connection_id)

    def get_by_name(self, project_id: str, name: str) -> Connection | None:
        """Get connection by name.

        Args:
            project_id: Project identifier
            name: Connection name

        Returns:
            Connection if found, None otherwise
        """
        return self._adapter.get_connection_by_name(project_id, name)

    def list(self, project_id: str) -> list[Connection]:
        """List all connections for a project.

        Args:
            project_id: Project identifier

        Returns:
            List of connections
        """
        return self._adapter.list_connections(project_id)

    def update(self, connection: Connection) -> None:
        """Update a connection.

        Args:
            connection: Connection to update
        """
        self._adapter.save_connection(connection)
        logger.info(f"Updated connection '{connection.name}' ({connection.id})")

    def delete(self, project_id: str, connection_id: str) -> bool:
        """Delete a connection.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            True if deleted, False if not found
        """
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
        return self._adapter.connection_exists(project_id, connection_id)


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
