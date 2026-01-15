"""Tests for bootstrap connections functionality."""

import os
import tempfile
from pathlib import Path

import pytest

from geaidataserver.connections.models import Connection, ConnectionStatus
from geaidataserver.connections.repository import (
    ConnectionRepository,
    InMemoryConnectionAdapter,
)
from geaidataserver.connections.bootstrap import (
    load_bootstrap_connections,
    get_system_connection,
    _expand_env_vars,
    _expand_env_string,
)


class TestBootstrapLoading:
    """Tests for loading bootstrap connections from config."""

    def test_load_default_when_no_config(self, tmp_path):
        """Test loading default system connection when no config file exists."""
        nonexistent = tmp_path / "nonexistent.yaml"
        connections = load_bootstrap_connections(nonexistent)

        assert len(connections) == 1
        assert connections[0].id == "system"
        assert connections[0].connector_type == "duckdb"

    def test_load_from_yaml_config(self, tmp_path):
        """Test loading connections from YAML config."""
        config_file = tmp_path / "connections.yaml"
        config_file.write_text("""
bootstrap:
  system:
    id: "system"
    project_id: "__system__"
    connector_type: "duckdb"
    name: "system"
    config:
      path: ":memory:"
    metadata:
      description: "Test system"
""")

        connections = load_bootstrap_connections(config_file)

        assert len(connections) == 1
        conn = connections[0]
        assert conn.id == "system"
        assert conn.connector_type == "duckdb"
        assert conn.config["path"] == ":memory:"
        assert conn.metadata["description"] == "Test system"

    def test_load_multiple_bootstrap_connections(self, tmp_path):
        """Test loading multiple bootstrap connections."""
        config_file = tmp_path / "connections.yaml"
        config_file.write_text("""
bootstrap:
  system:
    id: "system"
    project_id: "__system__"
    connector_type: "duckdb"
    name: "system"
    config:
      path: ":memory:"
  analytics:
    id: "analytics"
    project_id: "__analytics__"
    connector_type: "duckdb"
    name: "analytics"
    config:
      path: "/data/analytics.db"
""")

        connections = load_bootstrap_connections(config_file)

        assert len(connections) == 2
        ids = {c.id for c in connections}
        assert ids == {"system", "analytics"}

    def test_get_system_connection(self, tmp_path):
        """Test getting the system connection."""
        config_file = tmp_path / "connections.yaml"
        config_file.write_text("""
bootstrap:
  system:
    id: "system"
    project_id: "__system__"
    connector_type: "duckdb"
    name: "system"
    config:
      path: ":memory:"
""")

        conn = get_system_connection(config_file)

        assert conn is not None
        assert conn.id == "system"


class TestEnvironmentVariableExpansion:
    """Tests for environment variable expansion in config."""

    def test_expand_simple_env_var(self, monkeypatch):
        """Test expanding simple ${VAR} pattern."""
        monkeypatch.setenv("TEST_PATH", "/data/test.db")

        result = _expand_env_string("${TEST_PATH}")
        assert result == "/data/test.db"

    def test_expand_env_var_with_default(self, monkeypatch):
        """Test expanding ${VAR:default} when VAR is not set."""
        monkeypatch.delenv("UNSET_VAR", raising=False)

        result = _expand_env_string("${UNSET_VAR:fallback}")
        assert result == "fallback"

    def test_expand_env_var_ignores_default_when_set(self, monkeypatch):
        """Test that default is ignored when VAR is set."""
        monkeypatch.setenv("MY_VAR", "actual_value")

        result = _expand_env_string("${MY_VAR:default}")
        assert result == "actual_value"

    def test_expand_empty_default(self, monkeypatch):
        """Test expanding ${VAR:} with empty default."""
        monkeypatch.delenv("UNSET_VAR", raising=False)

        result = _expand_env_string("${UNSET_VAR:}")
        assert result == ""

    def test_expand_nested_config(self, monkeypatch):
        """Test expanding env vars in nested config."""
        monkeypatch.setenv("DB_PATH", "/data/db.duckdb")
        monkeypatch.delenv("UNSET_PORT", raising=False)

        config = {
            "path": "${DB_PATH}",
            "port": "${UNSET_PORT:5432}",
            "nested": {
                "value": "${DB_PATH}",
            }
        }

        result = _expand_env_vars(config)

        assert result["path"] == "/data/db.duckdb"
        assert result["port"] == "5432"
        assert result["nested"]["value"] == "/data/db.duckdb"

    def test_expand_list_values(self, monkeypatch):
        """Test expanding env vars in list values."""
        monkeypatch.setenv("HOST1", "server1.local")

        config = {
            "hosts": ["${HOST1}", "server2.local"]
        }

        result = _expand_env_vars(config)

        assert result["hosts"][0] == "server1.local"
        assert result["hosts"][1] == "server2.local"


class TestBootstrapInRepository:
    """Tests for bootstrap connections in ConnectionRepository."""

    @pytest.fixture
    def bootstrap_connection(self):
        """Create a bootstrap connection."""
        return Connection(
            id="system",
            project_id="__system__",
            connector_type="duckdb",
            name="system",
            config={"path": ":memory:"},
            status=ConnectionStatus.ACTIVE,
            metadata={"managed": True},
        )

    @pytest.fixture
    def repository_with_bootstrap(self, bootstrap_connection):
        """Create repository with bootstrap connections."""
        adapter = InMemoryConnectionAdapter()
        return ConnectionRepository(
            adapter,
            bootstrap_connections=[bootstrap_connection],
        )

    def test_get_bootstrap_connection_by_id(self, repository_with_bootstrap):
        """Test getting bootstrap connection by ID."""
        conn = repository_with_bootstrap.get("__system__", "system")

        assert conn is not None
        assert conn.id == "system"
        assert conn.connector_type == "duckdb"

    def test_get_bootstrap_connection_by_name(self, repository_with_bootstrap):
        """Test getting bootstrap connection by name."""
        conn = repository_with_bootstrap.get_by_name("__system__", "system")

        assert conn is not None
        assert conn.id == "system"

    def test_bootstrap_included_in_list(self, repository_with_bootstrap):
        """Test bootstrap connections are included in list."""
        connections = repository_with_bootstrap.list("__system__")

        assert len(connections) == 1
        assert connections[0].id == "system"

    def test_bootstrap_exists(self, repository_with_bootstrap):
        """Test checking bootstrap connection existence."""
        assert repository_with_bootstrap.exists("__system__", "system") is True

    def test_is_bootstrap(self, repository_with_bootstrap):
        """Test checking if connection is bootstrap."""
        assert repository_with_bootstrap.is_bootstrap("system") is True
        assert repository_with_bootstrap.is_bootstrap("other") is False

    def test_get_bootstrap_connections(self, repository_with_bootstrap, bootstrap_connection):
        """Test getting all bootstrap connections."""
        bootstrap = repository_with_bootstrap.get_bootstrap_connections()

        assert len(bootstrap) == 1
        assert bootstrap[0].id == "system"

    def test_cannot_update_bootstrap(self, repository_with_bootstrap, bootstrap_connection):
        """Test that bootstrap connections cannot be updated."""
        with pytest.raises(ValueError) as exc_info:
            repository_with_bootstrap.update(bootstrap_connection)

        assert "Cannot update bootstrap connection" in str(exc_info.value)

    def test_cannot_delete_bootstrap(self, repository_with_bootstrap):
        """Test that bootstrap connections cannot be deleted."""
        with pytest.raises(ValueError) as exc_info:
            repository_with_bootstrap.delete("__system__", "system")

        assert "Cannot delete bootstrap connection" in str(exc_info.value)

    def test_user_connections_work_alongside_bootstrap(self, repository_with_bootstrap):
        """Test that user connections work alongside bootstrap."""
        # Create user connection
        user_conn = repository_with_bootstrap.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="user_db",
            config={"path": "/data/user.db"},
        )

        # Verify user connection
        assert user_conn is not None
        assert repository_with_bootstrap.get("proj-1", user_conn.id) is not None

        # Bootstrap still works
        assert repository_with_bootstrap.get("__system__", "system") is not None

        # List includes both (when same project)
        system_list = repository_with_bootstrap.list("__system__")
        assert len(system_list) == 1  # Only bootstrap

        user_list = repository_with_bootstrap.list("proj-1")
        assert len(user_list) == 1  # Only user connection

    def test_bootstrap_takes_precedence(self):
        """Test that bootstrap connection takes precedence over stored."""
        # Create adapter with a stored connection with same ID
        adapter = InMemoryConnectionAdapter()
        stored_conn = Connection(
            id="system",
            project_id="__system__",
            connector_type="duckdb",
            name="stored_system",
            config={"path": "/stored/path"},
        )
        adapter.save_connection(stored_conn)

        # Create bootstrap with same ID but different config
        bootstrap_conn = Connection(
            id="system",
            project_id="__system__",
            connector_type="duckdb",
            name="system",
            config={"path": ":memory:"},
        )

        repo = ConnectionRepository(adapter, bootstrap_connections=[bootstrap_conn])

        # Bootstrap should take precedence
        result = repo.get("__system__", "system")
        assert result.config["path"] == ":memory:"
        assert result.name == "system"


class TestConnectionServiceWithBootstrap:
    """Tests for ConnectionService with bootstrap connections."""

    def test_register_bootstrap_connectors(self):
        """Test registering bootstrap connectors."""
        from geaidataserver.connections.services.connection_service import ConnectionService

        bootstrap_conn = Connection(
            id="system",
            project_id="__system__",
            connector_type="duckdb",
            name="system",
            config={"path": ":memory:"},
            status=ConnectionStatus.ACTIVE,
        )

        adapter = InMemoryConnectionAdapter()
        repo = ConnectionRepository(adapter, bootstrap_connections=[bootstrap_conn])
        service = ConnectionService(repo)

        # Should not raise
        service.register_bootstrap_connectors()

        # Connector should be active
        assert service.is_bootstrap_connection("system") is True

    def test_get_bootstrap_connection(self):
        """Test getting bootstrap connection via service."""
        from geaidataserver.connections.services.connection_service import ConnectionService

        bootstrap_conn = Connection(
            id="system",
            project_id="__system__",
            connector_type="duckdb",
            name="system",
            config={"path": ":memory:"},
            status=ConnectionStatus.ACTIVE,
        )

        adapter = InMemoryConnectionAdapter()
        repo = ConnectionRepository(adapter, bootstrap_connections=[bootstrap_conn])
        service = ConnectionService(repo)

        result = service.get_bootstrap_connection("system")
        assert result is not None
        assert result.id == "system"

        result2 = service.get_bootstrap_connection("nonexistent")
        assert result2 is None
