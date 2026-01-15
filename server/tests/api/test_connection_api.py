"""Tests for Connection API."""

import pytest

from geaidataserver.api.connection_api import ConnectionApi
from geaidataserver.connections.repository import (
    ConnectionRepository,
    InMemoryConnectionAdapter,
)
from geaidataserver.connections.services.connection_service import ConnectionService


@pytest.fixture
def connection_api():
    """Create Connection API with in-memory storage."""
    adapter = InMemoryConnectionAdapter()
    repository = ConnectionRepository(adapter)
    service = ConnectionService(repository)
    return ConnectionApi(service)


class TestConnectionApiConnectorTypes:
    """Tests for connector type catalog."""

    def test_list_connector_types(self, connection_api):
        """Test listing connector types."""
        types = connection_api.list_connector_types()

        assert len(types) >= 3
        ids = [t.id for t in types]
        assert "duckdb" in ids
        assert "neo4j" in ids
        assert "odbc" in ids

    def test_get_connector_type(self, connection_api):
        """Test getting connector type."""
        ct = connection_api.get_connector_type("duckdb")

        assert ct is not None
        assert ct.id == "duckdb"
        assert ct.has_capability("execute_sql")

    def test_get_nonexistent_connector_type(self, connection_api):
        """Test getting nonexistent connector type."""
        ct = connection_api.get_connector_type("nonexistent")
        assert ct is None


class TestConnectionApiCRUD:
    """Tests for connection CRUD."""

    def test_create_connection(self, connection_api):
        """Test creating connection."""
        conn = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": ":memory:"},
        )

        assert conn.id is not None
        assert conn.project_id == "proj-1"
        assert conn.connector_type == "duckdb"
        assert conn.name == "lakehouse"

    def test_get_connection(self, connection_api):
        """Test getting connection."""
        created = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        result = connection_api.get("proj-1", created.id)

        assert result is not None
        assert result.id == created.id

    def test_get_by_name(self, connection_api):
        """Test getting connection by name."""
        created = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
        )

        result = connection_api.get_by_name("proj-1", "lakehouse")

        assert result is not None
        assert result.id == created.id

    def test_list_connections(self, connection_api):
        """Test listing connections."""
        connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="db1",
        )
        connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="db2",
        )

        conns = connection_api.list("proj-1")

        assert len(conns) == 2

    def test_delete_connection(self, connection_api):
        """Test deleting connection."""
        conn = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        result = connection_api.delete("proj-1", conn.id)

        assert result is True
        assert connection_api.get("proj-1", conn.id) is None


class TestConnectionApiValidation:
    """Tests for connection validation."""

    def test_validate_connection(self, connection_api):
        """Test validating connection."""
        conn = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        success, error = connection_api.validate("proj-1", conn.id)

        assert success is True
        assert error is None

    def test_validate_nonexistent(self, connection_api):
        """Test validating nonexistent connection."""
        success, error = connection_api.validate("proj-1", "nonexistent")

        assert success is False
        assert "not found" in error.lower()


class TestConnectionApiCapabilityExecution:
    """Tests for capability execution."""

    def test_execute_capability(self, connection_api):
        """Test executing capability."""
        conn = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        result = connection_api.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_sql",
            params={"sql": "SELECT 1 as num"},
        )

        assert result.success is True
        assert len(result.data) == 1
        assert result.data[0]["num"] == 1

    def test_execute_sql_convenience(self, connection_api):
        """Test execute_sql convenience method."""
        conn = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        result = connection_api.execute_sql(
            project_id="proj-1",
            connection_id=conn.id,
            sql="SELECT 42 as answer",
        )

        assert result.success is True
        assert result.data[0]["answer"] == 42

    def test_execute_ddl_convenience(self, connection_api):
        """Test execute_ddl convenience method."""
        conn = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        result = connection_api.execute_ddl(
            project_id="proj-1",
            connection_id=conn.id,
            sql="CREATE TABLE test (id INT)",
        )

        assert result.success is True

    def test_list_tables_convenience(self, connection_api):
        """Test list_tables convenience method."""
        conn = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        # Create a table first
        connection_api.execute_ddl(
            project_id="proj-1",
            connection_id=conn.id,
            sql="CREATE TABLE my_table (id INT)",
        )

        result = connection_api.list_tables(
            project_id="proj-1",
            connection_id=conn.id,
        )

        assert result.success is True
        table_names = [r["table_name"] for r in result.data]
        assert "my_table" in table_names


class TestConnectionApiLifecycle:
    """Tests for lifecycle management."""

    def test_close_connection(self, connection_api):
        """Test closing a connection."""
        conn = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        # Use the connection
        connection_api.execute_sql(
            project_id="proj-1",
            connection_id=conn.id,
            sql="SELECT 1",
        )

        # Close it
        connection_api.close("proj-1", conn.id)

        # Should still be able to use it (will reconnect)
        result = connection_api.execute_sql(
            project_id="proj-1",
            connection_id=conn.id,
            sql="SELECT 2",
        )
        assert result.success is True

    def test_close_all(self, connection_api):
        """Test closing all connections."""
        conn1 = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="db1",
            config={"path": ":memory:"},
        )
        conn2 = connection_api.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="db2",
            config={"path": ":memory:"},
        )

        # Use both connections
        connection_api.execute_sql("proj-1", conn1.id, "SELECT 1")
        connection_api.execute_sql("proj-1", conn2.id, "SELECT 1")

        # Close all
        connection_api.close_all()

        # Both should still be usable (reconnect on demand)
        result1 = connection_api.execute_sql("proj-1", conn1.id, "SELECT 1")
        result2 = connection_api.execute_sql("proj-1", conn2.id, "SELECT 1")

        assert result1.success is True
        assert result2.success is True
