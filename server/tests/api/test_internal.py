"""Tests for DataPlatformApi facade."""

import pytest
from unittest.mock import MagicMock

from geaidataserver.api.internal import DataPlatformApi
from geaidataserver.api.cdm_api import CDMApi
from geaidataserver.api.ontology_api import OntologyApi
from geaidataserver.api.connection_api import ConnectionApi
from geaidataserver.connections.repository import (
    ConnectionRepository,
    InMemoryConnectionAdapter,
)
from geaidataserver.cdm.internals import CDMPack, CDMEntity, CDMField


@pytest.fixture
def mock_cdm_repository():
    """Create mock CDM repository."""
    return MagicMock()


@pytest.fixture
def mock_ontology_repository():
    """Create mock Ontology repository."""
    return MagicMock()


@pytest.fixture
def connection_repository():
    """Create in-memory connection repository."""
    adapter = InMemoryConnectionAdapter()
    return ConnectionRepository(adapter)


@pytest.fixture
def api(mock_cdm_repository, mock_ontology_repository, connection_repository):
    """Create DataPlatformApi with repositories."""
    return DataPlatformApi(
        cdm_repository=mock_cdm_repository,
        ontology_repository=mock_ontology_repository,
        connection_repository=connection_repository,
    )


class TestDataPlatformApiProperties:
    """Tests for API properties."""

    def test_cdm_property(self, api):
        """Test CDM property returns CDMApi."""
        assert isinstance(api.cdm, CDMApi)

    def test_ontology_property(self, api):
        """Test ontology property returns OntologyApi."""
        assert isinstance(api.ontology, OntologyApi)

    def test_connections_property(self, api):
        """Test connections property returns ConnectionApi."""
        assert isinstance(api.connections, ConnectionApi)


class TestDataPlatformApiProvisionCDMPack:
    """Tests for CDM pack provisioning."""

    def test_provision_cdm_pack_success(self, api, mock_cdm_repository):
        """Test provisioning CDM pack successfully."""
        # Setup mock
        entity = CDMEntity(
            name="Customer",
            ref="cross.retail.Customer",
            fields=[
                CDMField(name="id", type="integer", primary_key=True),
                CDMField(name="name", type="string"),
            ],
            version="1.0.0",
        )
        pack = CDMPack(name="cross.retail", version="1.0.0", entities=[entity])

        mock_cdm_repository.get_pack.return_value = pack
        mock_cdm_repository.resolve_entity_fields.return_value = entity.fields

        # Create connection
        conn = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": ":memory:"},
        )

        # Provision pack
        result = api.provision_cdm_pack(
            project_id="proj-1",
            connection_id=conn.id,
            pack_name="cross.retail",
            version="1.0.0",
        )

        assert result["pack"] == "cross.retail"
        assert result["version"] == "1.0.0"
        assert "customer" in result["tables_created"]
        assert len(result["tables_failed"]) == 0

    def test_provision_cdm_pack_with_schema(self, api, mock_cdm_repository):
        """Test provisioning CDM pack with schema."""
        entity = CDMEntity(
            name="Product",
            ref="cross.retail.Product",
            fields=[
                CDMField(name="id", type="integer", primary_key=True),
            ],
            version="1.0.0",
        )
        pack = CDMPack(name="cross.retail", version="1.0.0", entities=[entity])

        mock_cdm_repository.get_pack.return_value = pack
        mock_cdm_repository.resolve_entity_fields.return_value = entity.fields

        conn = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": ":memory:"},
        )

        # Create schema first
        api.connections.execute_ddl("proj-1", conn.id, "CREATE SCHEMA proj_123")

        result = api.provision_cdm_pack(
            project_id="proj-1",
            connection_id=conn.id,
            pack_name="cross.retail",
            version="1.0.0",
            schema="proj_123",
        )

        assert "product" in result["tables_created"]

    def test_provision_cdm_pack_not_found(self, api, mock_cdm_repository):
        """Test provisioning nonexistent pack."""
        mock_cdm_repository.get_pack.return_value = None

        conn = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": ":memory:"},
        )

        with pytest.raises(ValueError) as exc_info:
            api.provision_cdm_pack(
                project_id="proj-1",
                connection_id=conn.id,
                pack_name="nonexistent",
                version="1.0.0",
            )

        assert "not found" in str(exc_info.value)


class TestDataPlatformApiIntegration:
    """Integration tests for DataPlatformApi."""

    def test_full_workflow(self, api, mock_cdm_repository):
        """Test full workflow: create connection, provision pack, query."""
        # Setup CDM pack
        entity = CDMEntity(
            name="Customer",
            ref="cross.retail.Customer",
            fields=[
                CDMField(name="id", type="integer", primary_key=True),
                CDMField(name="name", type="string"),
                CDMField(name="email", type="string"),
            ],
            version="1.0.0",
        )
        pack = CDMPack(name="cross.retail", version="1.0.0", entities=[entity])

        mock_cdm_repository.get_pack.return_value = pack
        mock_cdm_repository.resolve_entity_fields.return_value = entity.fields

        # 1. Create connection
        conn = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": ":memory:"},
        )

        # 2. Provision pack (creates tables)
        result = api.provision_cdm_pack(
            project_id="proj-1",
            connection_id=conn.id,
            pack_name="cross.retail",
            version="1.0.0",
        )
        assert "customer" in result["tables_created"]

        # 3. Insert data
        insert_result = api.connections.execute_capability(
            project_id="proj-1",
            connection_id=conn.id,
            capability="execute_mutation",
            params={
                "sql": "INSERT INTO customer (id, name, email) VALUES (1, 'Alice', 'alice@example.com')"
            },
        )
        assert insert_result.success is True

        # 4. Query data
        query_result = api.connections.execute_sql(
            project_id="proj-1",
            connection_id=conn.id,
            sql="SELECT * FROM customer WHERE id = 1",
        )

        assert query_result.success is True
        assert len(query_result.data) == 1
        assert query_result.data[0]["name"] == "Alice"

    def test_multiple_connections(self, api):
        """Test working with multiple connections."""
        # Create multiple connections
        conn1 = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="analytics",
            config={"path": ":memory:"},
        )
        conn2 = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="operational",
            config={"path": ":memory:"},
        )

        # Create different tables in each
        api.connections.execute_ddl(
            "proj-1", conn1.id, "CREATE TABLE metrics (id INT, value DOUBLE)"
        )
        api.connections.execute_ddl(
            "proj-1", conn2.id, "CREATE TABLE transactions (id INT, amount DECIMAL)"
        )

        # Query each connection
        tables1 = api.connections.list_tables("proj-1", conn1.id)
        tables2 = api.connections.list_tables("proj-1", conn2.id)

        table_names1 = [r["table_name"] for r in tables1.data]
        table_names2 = [r["table_name"] for r in tables2.data]

        assert "metrics" in table_names1
        assert "transactions" in table_names2


class TestDataPlatformApiLifecycle:
    """Tests for lifecycle management."""

    def test_close(self, api):
        """Test closing all resources."""
        # Create and use a connection
        conn = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="test",
            config={"path": ":memory:"},
        )
        api.connections.execute_sql("proj-1", conn.id, "SELECT 1")

        # Close all
        api.close()

        # Should still work (reconnects)
        result = api.connections.execute_sql("proj-1", conn.id, "SELECT 1")
        assert result.success is True


class TestDataPlatformApiBootstrap:
    """Tests for DataPlatformApi with bootstrap connections."""

    def test_create_with_bootstrap_default(self):
        """Test creating API with default bootstrap config."""
        api = DataPlatformApi.create_with_bootstrap()

        # Should have system connection available
        system_conn = api.connections.get("__system__", "system")
        assert system_conn is not None
        assert system_conn.id == "system"
        assert system_conn.connector_type == "duckdb"

        api.close()

    def test_create_with_bootstrap_custom_config(self, tmp_path):
        """Test creating API with custom config file."""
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
      custom: true
""")

        api = DataPlatformApi.create_with_bootstrap(config_path=config_file)

        system_conn = api.connections.get("__system__", "system")
        assert system_conn is not None
        assert system_conn.metadata.get("custom") is True

        api.close()

    def test_bootstrap_connection_is_usable(self):
        """Test that bootstrap connection can execute queries."""
        api = DataPlatformApi.create_with_bootstrap()

        # Execute SQL via bootstrap connection
        result = api.connections.execute_sql(
            project_id="__system__",
            connection_id="system",
            sql="SELECT 1 AS test",
        )

        assert result.success is True
        assert len(result.data) == 1
        assert result.data[0]["test"] == 1

        api.close()

    def test_bootstrap_and_user_connections(self):
        """Test using both bootstrap and user connections."""
        api = DataPlatformApi.create_with_bootstrap()

        # Verify bootstrap connection exists
        system_conn = api.connections.get("__system__", "system")
        assert system_conn is not None

        # Create user connection
        user_conn = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="user_db",
            config={"path": ":memory:"},
        )

        # Both should be usable
        result1 = api.connections.execute_sql("__system__", "system", "SELECT 1")
        result2 = api.connections.execute_sql("proj-1", user_conn.id, "SELECT 2")

        assert result1.success is True
        assert result2.success is True

        api.close()

    def test_cdm_uses_connection_api(self):
        """Test that CDM operations use ConnectionApi."""
        api = DataPlatformApi.create_with_bootstrap()

        # CDM API should be available
        assert api.cdm is not None

        # List packs (should work even if empty)
        packs = api.cdm.list_packs()
        assert isinstance(packs, list)

        api.close()

    def test_ontology_uses_connection_api(self):
        """Test that Ontology operations use ConnectionApi."""
        api = DataPlatformApi.create_with_bootstrap()

        # Ontology API should be available
        assert api.ontology is not None

        # List packs (should work even if empty)
        packs = api.ontology.list_packs()
        assert isinstance(packs, list)

        api.close()
