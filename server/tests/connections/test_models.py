"""Tests for connection models."""

import pytest
from datetime import datetime

from geaidataserver.connections.models import (
    ConnectorType,
    Capability,
    Connection,
    ConnectionStatus,
    CapabilityResult,
    get_connector_type,
    list_connector_types,
    CONNECTOR_TYPES,
)


class TestCapability:
    """Tests for Capability model."""

    def test_create_capability(self):
        """Test creating a capability."""
        cap = Capability(
            name="execute_sql",
            description="Execute SQL query",
            side_effects=False,
        )

        assert cap.name == "execute_sql"
        assert cap.description == "Execute SQL query"
        assert cap.side_effects is False
        assert cap.input_schema == {}
        assert cap.output_schema == {}

    def test_capability_with_schemas(self):
        """Test capability with input/output schemas."""
        cap = Capability(
            name="test_cap",
            input_schema={"type": "object", "properties": {"sql": {"type": "string"}}},
            output_schema={"type": "array"},
            side_effects=True,
        )

        assert cap.input_schema["type"] == "object"
        assert cap.output_schema["type"] == "array"
        assert cap.side_effects is True


class TestConnectorType:
    """Tests for ConnectorType model."""

    def test_create_connector_type(self):
        """Test creating a connector type."""
        ct = ConnectorType(
            id="test",
            name="Test Connector",
            description="A test connector",
        )

        assert ct.id == "test"
        assert ct.name == "Test Connector"
        assert ct.capabilities == []

    def test_has_capability(self):
        """Test checking for capability."""
        cap = Capability(name="execute_sql")
        ct = ConnectorType(
            id="test",
            name="Test",
            capabilities=[cap],
        )

        assert ct.has_capability("execute_sql") is True
        assert ct.has_capability("nonexistent") is False

    def test_get_capability(self):
        """Test getting a capability."""
        cap = Capability(name="execute_sql", description="SQL")
        ct = ConnectorType(id="test", name="Test", capabilities=[cap])

        result = ct.get_capability("execute_sql")
        assert result is not None
        assert result.name == "execute_sql"

        assert ct.get_capability("nonexistent") is None


class TestConnection:
    """Tests for Connection model."""

    def test_create_connection(self):
        """Test creating a connection."""
        conn = Connection(
            id="conn-1",
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": "/data/db"},
        )

        assert conn.id == "conn-1"
        assert conn.project_id == "proj-1"
        assert conn.connector_type == "duckdb"
        assert conn.name == "lakehouse"
        assert conn.config["path"] == "/data/db"
        assert conn.status == ConnectionStatus.ACTIVE

    def test_connection_defaults(self):
        """Test connection default values."""
        conn = Connection(
            id="conn-1",
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
        )

        assert conn.config == {}
        assert conn.auth_ref is None
        assert conn.network_profile == "default"
        assert conn.enabled_capabilities == []
        assert conn.metadata == {}
        assert isinstance(conn.created_at, datetime)

    def test_is_capability_enabled_all(self):
        """Test capability enabled when list is empty (all enabled)."""
        conn = Connection(
            id="conn-1",
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            enabled_capabilities=[],
        )

        assert conn.is_capability_enabled("execute_sql") is True
        assert conn.is_capability_enabled("any_capability") is True

    def test_is_capability_enabled_restricted(self):
        """Test capability enabled with restricted list."""
        conn = Connection(
            id="conn-1",
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            enabled_capabilities=["execute_sql", "list_tables"],
        )

        assert conn.is_capability_enabled("execute_sql") is True
        assert conn.is_capability_enabled("list_tables") is True
        assert conn.is_capability_enabled("execute_ddl") is False


class TestCapabilityResult:
    """Tests for CapabilityResult model."""

    def test_success_result(self):
        """Test creating a success result."""
        data = [{"id": 1, "name": "test"}]
        result = CapabilityResult.success_result(data, ["id", "name"], 10.5)

        assert result.success is True
        assert result.data == data
        assert result.columns == ["id", "name"]
        assert result.row_count == 1
        assert result.execution_time_ms == 10.5
        assert result.error is None

    def test_error_result(self):
        """Test creating an error result."""
        result = CapabilityResult.error_result("Connection failed")

        assert result.success is False
        assert result.error == "Connection failed"
        assert result.data == []
        assert result.row_count == 0


class TestConnectorTypeCatalog:
    """Tests for connector type catalog functions."""

    def test_get_connector_type_duckdb(self):
        """Test getting DuckDB connector type."""
        ct = get_connector_type("duckdb")

        assert ct is not None
        assert ct.id == "duckdb"
        assert ct.name == "DuckDB"
        assert ct.has_capability("execute_sql")
        assert ct.has_capability("execute_ddl")

    def test_get_connector_type_neo4j(self):
        """Test getting Neo4j connector type."""
        ct = get_connector_type("neo4j")

        assert ct is not None
        assert ct.id == "neo4j"
        assert ct.has_capability("traverse")
        assert ct.has_capability("execute_cypher")

    def test_get_connector_type_nonexistent(self):
        """Test getting nonexistent connector type."""
        ct = get_connector_type("nonexistent")
        assert ct is None

    def test_list_connector_types(self):
        """Test listing all connector types."""
        types = list_connector_types()

        assert len(types) >= 3  # duckdb, neo4j, odbc
        ids = [t.id for t in types]
        assert "duckdb" in ids
        assert "neo4j" in ids
        assert "odbc" in ids
