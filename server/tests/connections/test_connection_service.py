"""Tests for connection service."""

import pytest

from geaidataserver.connections.models import Connection, ConnectionStatus
from geaidataserver.connections.repository import (
    ConnectionRepository,
    InMemoryConnectionAdapter,
)
from geaidataserver.connections.services.connection_service import ConnectionService


@pytest.fixture
def repository():
    """Create repository with in-memory adapter."""
    adapter = InMemoryConnectionAdapter()
    return ConnectionRepository(adapter)


@pytest.fixture
def service(repository):
    """Create connection service."""
    return ConnectionService(repository)


class TestConnectionServiceConnectorTypes:
    """Tests for connector type catalog operations."""

    def test_list_connector_types(self, service):
        """Test listing connector types."""
        types = service.list_connector_types()

        assert len(types) >= 3
        ids = [t.id for t in types]
        assert "duckdb" in ids
        assert "neo4j" in ids
        assert "odbc" in ids

    def test_get_connector_type(self, service):
        """Test getting connector type."""
        ct = service.get_connector_type("duckdb")

        assert ct is not None
        assert ct.id == "duckdb"
        assert ct.name == "DuckDB"

    def test_get_nonexistent_connector_type(self, service):
        """Test getting nonexistent connector type."""
        ct = service.get_connector_type("nonexistent")
        assert ct is None


class TestConnectionServiceCRUD:
    """Tests for connection CRUD operations."""

    def test_create_connection(self, service):
        """Test creating a connection."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": ":memory:"},
        )

        assert conn.id is not None
        assert conn.project_id == "proj-1"
        assert conn.connector_type == "duckdb"
        assert conn.name == "lakehouse"

    def test_create_unknown_connector_type_fails(self, service):
        """Test creating with unknown connector type fails."""
        with pytest.raises(ValueError) as exc_info:
            service.create_connection(
                project_id="proj-1",
                connector_type="unknown",
                name="test",
            )

        assert "Unknown connector type" in str(exc_info.value)

    def test_create_invalid_capability_fails(self, service):
        """Test creating with invalid capability fails."""
        with pytest.raises(ValueError) as exc_info:
            service.create_connection(
                project_id="proj-1",
                connector_type="duckdb",
                name="test",
                enabled_capabilities=["nonexistent_capability"],
            )

        assert "not supported" in str(exc_info.value)

    def test_get_connection(self, service):
        """Test getting connection."""
        created = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        result = service.get_connection("proj-1", created.id)
        assert result is not None
        assert result.id == created.id

    def test_get_connection_by_name(self, service):
        """Test getting connection by name."""
        created = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
        )

        result = service.get_connection_by_name("proj-1", "lakehouse")
        assert result is not None
        assert result.id == created.id

    def test_list_connections(self, service):
        """Test listing connections."""
        service.create_connection(
            project_id="proj-1", connector_type="duckdb", name="db1"
        )
        service.create_connection(
            project_id="proj-1", connector_type="duckdb", name="db2"
        )

        conns = service.list_connections("proj-1")
        assert len(conns) == 2

    def test_delete_connection(self, service):
        """Test deleting connection."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        result = service.delete_connection("proj-1", conn.id)
        assert result is True

        assert service.get_connection("proj-1", conn.id) is None


class TestConnectionServiceValidation:
    """Tests for connection validation."""

    def test_validate_connection(self, service):
        """Test validating a connection."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        success, error = service.validate_connection("proj-1", conn.id)

        assert success is True
        assert error is None

    def test_validate_nonexistent_connection(self, service):
        """Test validating nonexistent connection."""
        success, error = service.validate_connection("proj-1", "nonexistent")

        assert success is False
        assert "not found" in error.lower()


class TestConnectionServiceCapabilityExecution:
    """Tests for capability execution."""

    def test_execute_sql(self, service):
        """Test executing SQL capability."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        result = service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_sql",
            params={"sql": "SELECT 1 as num"},
        )

        assert result.success is True
        assert len(result.data) == 1
        assert result.data[0]["num"] == 1

    def test_execute_ddl_and_mutation(self, service):
        """Test executing DDL and mutation."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        # Create table
        result = service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_ddl",
            params={"sql": "CREATE TABLE users (id INT, name VARCHAR)"},
        )
        assert result.success is True

        # Insert data
        result = service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_mutation",
            params={"sql": "INSERT INTO users VALUES (1, 'Alice')"},
        )
        assert result.success is True

        # Query data
        result = service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_sql",
            params={"sql": "SELECT * FROM users"},
        )
        assert result.success is True
        assert len(result.data) == 1
        assert result.data[0]["name"] == "Alice"

    def test_execute_nonexistent_connection(self, service):
        """Test executing on nonexistent connection."""
        result = service.execute_capability(
            project_id="proj-1",
            connection_id="nonexistent",
            capability="execute_sql",
            params={"sql": "SELECT 1"},
        )

        assert result.success is False
        assert "not found" in result.error.lower()

    def test_execute_disabled_capability(self, service):
        """Test executing disabled capability."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
            enabled_capabilities=["execute_sql"],  # Only SQL enabled
        )

        result = service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_ddl",  # Not enabled
            params={"sql": "CREATE TABLE test (id INT)"},
        )

        assert result.success is False
        assert "not enabled" in result.error.lower()

    def test_execute_unsupported_capability(self, service):
        """Test executing unsupported capability."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        result = service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="traverse",  # Not supported by DuckDB
            params={},
        )

        assert result.success is False
        assert "not supported" in result.error.lower()


class TestConnectionServiceLifecycle:
    """Tests for connector lifecycle management."""

    def test_connector_reuse(self, service):
        """Test that connectors are reused."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        # Execute multiple times
        for _ in range(3):
            result = service.execute_capability(
                project_id="proj-1",
                connection_id=conn.id,
                capability="execute_sql",
                params={"sql": "SELECT 1"},
            )
            assert result.success is True

        # Should only have one active connector
        assert len(service._active_connectors) == 1

    def test_close_connector(self, service):
        """Test closing a specific connector."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        # Use the connection
        service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_sql",
            params={"sql": "SELECT 1"},
        )

        assert len(service._active_connectors) == 1

        # Close it
        service.close_connector("proj-1", conn.id)

        assert len(service._active_connectors) == 0

    def test_close_all_connectors(self, service):
        """Test closing all connectors."""
        # Create multiple connections
        conn1 = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="db1",
            config={"path": ":memory:"},
        )
        conn2 = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="db2",
            config={"path": ":memory:"},
        )

        # Use both
        service.execute_capability(
            "proj-1", conn1.id, "execute_sql", {"sql": "SELECT 1"}
        )
        service.execute_capability(
            "proj-1", conn2.id, "execute_sql", {"sql": "SELECT 1"}
        )

        assert len(service._active_connectors) == 2

        # Close all
        service.close_all_connectors()

        assert len(service._active_connectors) == 0

    def test_delete_connection_closes_connector(self, service):
        """Test that deleting connection closes its connector."""
        conn = service.create_connection(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        # Use the connection
        service.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_sql",
            params={"sql": "SELECT 1"},
        )

        assert len(service._active_connectors) == 1

        # Delete connection
        service.delete_connection("proj-1", conn.id)

        assert len(service._active_connectors) == 0
