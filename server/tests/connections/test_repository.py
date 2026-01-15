"""Tests for connection repository."""

import pytest

from geaidataserver.connections.models import Connection, ConnectionStatus
from geaidataserver.connections.repository import (
    ConnectionRepository,
    InMemoryConnectionAdapter,
)


@pytest.fixture
def adapter():
    """Create in-memory adapter."""
    return InMemoryConnectionAdapter()


@pytest.fixture
def repository(adapter):
    """Create repository with in-memory adapter."""
    return ConnectionRepository(adapter)


class TestInMemoryConnectionAdapter:
    """Tests for InMemoryConnectionAdapter."""

    def test_save_and_get(self, adapter):
        """Test saving and getting a connection."""
        conn = Connection(
            id="conn-1",
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )

        adapter.save_connection(conn)
        result = adapter.get_connection("proj-1", "conn-1")

        assert result is not None
        assert result.id == "conn-1"
        assert result.name == "test"

    def test_get_nonexistent(self, adapter):
        """Test getting nonexistent connection."""
        result = adapter.get_connection("proj-1", "nonexistent")
        assert result is None

    def test_get_by_name(self, adapter):
        """Test getting connection by name."""
        conn = Connection(
            id="conn-1",
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
        )

        adapter.save_connection(conn)
        result = adapter.get_connection_by_name("proj-1", "lakehouse")

        assert result is not None
        assert result.id == "conn-1"

    def test_get_by_name_nonexistent(self, adapter):
        """Test getting nonexistent connection by name."""
        result = adapter.get_connection_by_name("proj-1", "nonexistent")
        assert result is None

    def test_list_connections(self, adapter):
        """Test listing connections for a project."""
        conn1 = Connection(
            id="conn-1", project_id="proj-1", connector_type="duckdb", name="db1"
        )
        conn2 = Connection(
            id="conn-2", project_id="proj-1", connector_type="duckdb", name="db2"
        )
        conn3 = Connection(
            id="conn-3", project_id="proj-2", connector_type="duckdb", name="db3"
        )

        adapter.save_connection(conn1)
        adapter.save_connection(conn2)
        adapter.save_connection(conn3)

        proj1_conns = adapter.list_connections("proj-1")
        assert len(proj1_conns) == 2

        proj2_conns = adapter.list_connections("proj-2")
        assert len(proj2_conns) == 1

    def test_delete_connection(self, adapter):
        """Test deleting a connection."""
        conn = Connection(
            id="conn-1", project_id="proj-1", connector_type="duckdb", name="test"
        )

        adapter.save_connection(conn)
        assert adapter.connection_exists("proj-1", "conn-1") is True

        result = adapter.delete_connection("proj-1", "conn-1")
        assert result is True
        assert adapter.connection_exists("proj-1", "conn-1") is False

    def test_delete_nonexistent(self, adapter):
        """Test deleting nonexistent connection."""
        result = adapter.delete_connection("proj-1", "nonexistent")
        assert result is False

    def test_connection_exists(self, adapter):
        """Test checking connection existence."""
        conn = Connection(
            id="conn-1", project_id="proj-1", connector_type="duckdb", name="test"
        )

        assert adapter.connection_exists("proj-1", "conn-1") is False

        adapter.save_connection(conn)
        assert adapter.connection_exists("proj-1", "conn-1") is True


class TestConnectionRepository:
    """Tests for ConnectionRepository."""

    def test_create_connection(self, repository):
        """Test creating a connection."""
        conn = repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": "/data/db.duckdb"},
        )

        assert conn.id is not None
        assert conn.project_id == "proj-1"
        assert conn.connector_type == "duckdb"
        assert conn.name == "lakehouse"
        assert conn.config["path"] == "/data/db.duckdb"
        assert conn.status == ConnectionStatus.ACTIVE

    def test_create_connection_defaults(self, repository):
        """Test creating connection with defaults."""
        conn = repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        assert conn.config == {}
        assert conn.auth_ref is None
        assert conn.network_profile == "default"
        assert conn.enabled_capabilities == []
        assert conn.metadata == {}

    def test_create_duplicate_name_fails(self, repository):
        """Test creating connection with duplicate name fails."""
        repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
        )

        with pytest.raises(ValueError) as exc_info:
            repository.create(
                project_id="proj-1",
                connector_type="duckdb",
                name="lakehouse",
            )

        assert "already exists" in str(exc_info.value)

    def test_same_name_different_project_ok(self, repository):
        """Test same name in different project is allowed."""
        conn1 = repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
        )

        conn2 = repository.create(
            project_id="proj-2",
            connector_type="duckdb",
            name="lakehouse",
        )

        assert conn1.id != conn2.id

    def test_get_connection(self, repository):
        """Test getting connection by ID."""
        created = repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        result = repository.get("proj-1", created.id)
        assert result is not None
        assert result.id == created.id

    def test_get_nonexistent(self, repository):
        """Test getting nonexistent connection."""
        result = repository.get("proj-1", "nonexistent")
        assert result is None

    def test_get_by_name(self, repository):
        """Test getting connection by name."""
        created = repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
        )

        result = repository.get_by_name("proj-1", "lakehouse")
        assert result is not None
        assert result.id == created.id

    def test_list_connections(self, repository):
        """Test listing connections."""
        repository.create(
            project_id="proj-1", connector_type="duckdb", name="db1"
        )
        repository.create(
            project_id="proj-1", connector_type="duckdb", name="db2"
        )
        repository.create(
            project_id="proj-2", connector_type="duckdb", name="db3"
        )

        proj1_conns = repository.list("proj-1")
        assert len(proj1_conns) == 2

        proj2_conns = repository.list("proj-2")
        assert len(proj2_conns) == 1

    def test_update_connection(self, repository):
        """Test updating a connection."""
        conn = repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": "/old/path"},
        )

        # Modify and update
        conn.config["path"] = "/new/path"
        conn.metadata["updated"] = True
        repository.update(conn)

        # Verify update
        result = repository.get("proj-1", conn.id)
        assert result.config["path"] == "/new/path"
        assert result.metadata["updated"] is True

    def test_delete_connection(self, repository):
        """Test deleting a connection."""
        conn = repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        assert repository.exists("proj-1", conn.id) is True

        result = repository.delete("proj-1", conn.id)
        assert result is True
        assert repository.exists("proj-1", conn.id) is False

    def test_delete_nonexistent(self, repository):
        """Test deleting nonexistent connection."""
        result = repository.delete("proj-1", "nonexistent")
        assert result is False

    def test_exists(self, repository):
        """Test checking if connection exists."""
        assert repository.exists("proj-1", "nonexistent") is False

        conn = repository.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        assert repository.exists("proj-1", conn.id) is True
