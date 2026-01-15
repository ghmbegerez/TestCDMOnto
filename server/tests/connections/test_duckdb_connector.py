"""Tests for DuckDB connector."""

import pytest

from geaidataserver.connections.models import Connection, ConnectionStatus
from geaidataserver.connections.connectors.duckdb_connector import DuckDBConnector


@pytest.fixture
def memory_connection():
    """Create an in-memory DuckDB connection."""
    return Connection(
        id="conn-test",
        project_id="proj-test",
        connector_type="duckdb",
        name="test-db",
        config={"path": ":memory:"},
    )


@pytest.fixture
def connector(memory_connection):
    """Create a connected DuckDB connector."""
    conn = DuckDBConnector(memory_connection)
    conn.connect()
    yield conn
    conn.disconnect()


class TestDuckDBConnectorLifecycle:
    """Tests for connector lifecycle."""

    def test_connect_disconnect(self, memory_connection):
        """Test connecting and disconnecting."""
        connector = DuckDBConnector(memory_connection)

        assert connector.is_connected() is False

        connector.connect()
        assert connector.is_connected() is True

        connector.disconnect()
        assert connector.is_connected() is False

    def test_context_manager(self, memory_connection):
        """Test using connector as context manager."""
        with DuckDBConnector(memory_connection) as connector:
            assert connector.is_connected() is True

        assert connector.is_connected() is False

    def test_validate_connection(self, memory_connection):
        """Test validating connection."""
        connector = DuckDBConnector(memory_connection)
        success, error = connector.validate_connection()

        assert success is True
        assert error is None

    def test_connector_type(self, memory_connection):
        """Test connector type property."""
        connector = DuckDBConnector(memory_connection)
        assert connector.connector_type == "duckdb"


class TestDuckDBConnectorSQL:
    """Tests for SQL execution."""

    def test_execute_sql_simple(self, connector):
        """Test simple SQL query."""
        result = connector.execute("execute_sql", {"sql": "SELECT 1 as num"})

        assert result.success is True
        assert len(result.data) == 1
        assert result.data[0]["num"] == 1
        assert "num" in result.columns

    def test_execute_sql_with_limit(self, connector):
        """Test SQL query with limit."""
        # Create test table
        connector.execute("execute_ddl", {
            "sql": "CREATE TABLE test_limit (id INT)"
        })

        # Insert data
        for i in range(10):
            connector.execute("execute_mutation", {
                "sql": f"INSERT INTO test_limit VALUES ({i})"
            })

        # Query with limit
        result = connector.execute("execute_sql", {
            "sql": "SELECT * FROM test_limit",
            "limit": 5
        })

        assert result.success is True
        assert len(result.data) == 5

    def test_execute_sql_empty_query(self, connector):
        """Test SQL with empty query."""
        result = connector.execute("execute_sql", {"sql": ""})

        assert result.success is False
        assert "required" in result.error.lower()


class TestDuckDBConnectorDDL:
    """Tests for DDL execution."""

    def test_execute_ddl_create_table(self, connector):
        """Test creating a table."""
        result = connector.execute("execute_ddl", {
            "sql": "CREATE TABLE test_ddl (id INT PRIMARY KEY, name VARCHAR)"
        })

        assert result.success is True

        # Verify table exists
        check = connector.execute("execute_sql", {
            "sql": "SELECT * FROM test_ddl"
        })
        assert check.success is True

    def test_execute_ddl_empty(self, connector):
        """Test DDL with empty statement."""
        result = connector.execute("execute_ddl", {"sql": ""})

        assert result.success is False


class TestDuckDBConnectorMutation:
    """Tests for mutation execution."""

    def test_execute_mutation_insert(self, connector):
        """Test inserting data."""
        # Create table
        connector.execute("execute_ddl", {
            "sql": "CREATE TABLE test_insert (id INT, name VARCHAR)"
        })

        # Insert data
        result = connector.execute("execute_mutation", {
            "sql": "INSERT INTO test_insert VALUES (1, 'Alice'), (2, 'Bob')"
        })

        assert result.success is True

        # Verify data
        check = connector.execute("execute_sql", {
            "sql": "SELECT * FROM test_insert ORDER BY id"
        })
        assert len(check.data) == 2
        assert check.data[0]["name"] == "Alice"


class TestDuckDBConnectorMetadata:
    """Tests for metadata operations."""

    def test_list_tables(self, connector):
        """Test listing tables."""
        # Create some tables
        connector.execute("execute_ddl", {"sql": "CREATE TABLE table_a (id INT)"})
        connector.execute("execute_ddl", {"sql": "CREATE TABLE table_b (id INT)"})

        result = connector.execute("list_tables", {"schema": "main"})

        assert result.success is True
        table_names = [row["table_name"] for row in result.data]
        assert "table_a" in table_names
        assert "table_b" in table_names

    def test_describe_table(self, connector):
        """Test describing a table."""
        connector.execute("execute_ddl", {
            "sql": "CREATE TABLE test_describe (id INT, name VARCHAR, active BOOLEAN)"
        })

        result = connector.execute("describe_table", {
            "table": "test_describe",
            "schema": "main"
        })

        assert result.success is True
        column_names = [row["column_name"] for row in result.data]
        assert "id" in column_names
        assert "name" in column_names
        assert "active" in column_names

    def test_describe_table_missing(self, connector):
        """Test describing missing table."""
        result = connector.execute("describe_table", {
            "table": "",
            "schema": "main"
        })

        assert result.success is False


class TestDuckDBConnectorErrors:
    """Tests for error handling."""

    def test_unknown_capability(self, connector):
        """Test executing unknown capability."""
        result = connector.execute("unknown_capability", {})

        assert result.success is False
        assert "unknown" in result.error.lower()

    def test_invalid_sql(self, connector):
        """Test executing invalid SQL."""
        result = connector.execute("execute_sql", {
            "sql": "SELECT * FROM nonexistent_table"
        })

        assert result.success is False

    def test_execute_without_connect(self, memory_connection):
        """Test executing without connecting first."""
        connector = DuckDBConnector(memory_connection)

        with pytest.raises(ConnectionError):
            connector.execute("execute_sql", {"sql": "SELECT 1"})
