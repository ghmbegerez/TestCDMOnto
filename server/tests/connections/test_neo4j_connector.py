"""Tests for Neo4j connector.

Note: These tests use mocking since Neo4j may not be available.
"""

import pytest
from unittest.mock import MagicMock, patch, PropertyMock

from geaidataserver.connections.models import Connection, ConnectionStatus


# Skip all tests if neo4j is not available
pytest.importorskip("neo4j")

from geaidataserver.connections.connectors.neo4j_connector import Neo4jConnector


@pytest.fixture
def neo4j_connection():
    """Create a Neo4j connection config."""
    return Connection(
        id="conn-test",
        project_id="proj-test",
        connector_type="neo4j",
        name="test-graph",
        config={
            "uri": "bolt://localhost:7687",
            "database": "neo4j",
            "username": "neo4j",
            "password": "test",
        },
    )


@pytest.fixture
def mock_driver():
    """Create mock Neo4j driver."""
    driver = MagicMock()
    driver.verify_connectivity.return_value = None
    return driver


@pytest.fixture
def mock_session():
    """Create mock Neo4j session."""
    session = MagicMock()
    return session


class TestNeo4jConnectorLifecycle:
    """Tests for connector lifecycle."""

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_connect(self, mock_graph_db, neo4j_connection, mock_driver):
        """Test connecting to Neo4j."""
        mock_graph_db.driver.return_value = mock_driver

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()

        assert connector.is_connected() is True
        mock_graph_db.driver.assert_called_once()
        mock_driver.verify_connectivity.assert_called_once()

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_disconnect(self, mock_graph_db, neo4j_connection, mock_driver):
        """Test disconnecting from Neo4j."""
        mock_graph_db.driver.return_value = mock_driver

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()
        connector.disconnect()

        assert connector.is_connected() is False
        mock_driver.close.assert_called_once()

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_context_manager(self, mock_graph_db, neo4j_connection, mock_driver):
        """Test context manager usage."""
        mock_graph_db.driver.return_value = mock_driver

        with Neo4jConnector(neo4j_connection) as connector:
            assert connector.is_connected() is True

        assert connector.is_connected() is False

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_validate_connection_success(self, mock_graph_db, neo4j_connection, mock_driver):
        """Test validating connection."""
        mock_graph_db.driver.return_value = mock_driver

        connector = Neo4jConnector(neo4j_connection)
        success, error = connector.validate_connection()

        assert success is True
        assert error is None

    def test_connector_type(self, neo4j_connection):
        """Test connector type property."""
        connector = Neo4jConnector(neo4j_connection)
        assert connector.connector_type == "neo4j"


class TestNeo4jConnectorCypher:
    """Tests for Cypher execution."""

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_execute_cypher(self, mock_graph_db, neo4j_connection, mock_driver, mock_session):
        """Test executing Cypher query."""
        # Setup mocks
        mock_graph_db.driver.return_value = mock_driver
        mock_driver.session.return_value.__enter__.return_value = mock_session

        mock_result = MagicMock()
        mock_result.keys.return_value = ["name", "age"]
        mock_record = MagicMock()
        mock_record.__getitem__ = lambda self, key: {"name": "Alice", "age": 30}[key]
        mock_result.__iter__ = lambda self: iter([mock_record])
        mock_session.run.return_value = mock_result

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()

        result = connector.execute("execute_cypher", {
            "query": "MATCH (p:Person) RETURN p.name as name, p.age as age"
        })

        assert result.success is True
        mock_session.run.assert_called_once()

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_execute_cypher_empty_query(self, mock_graph_db, neo4j_connection, mock_driver):
        """Test executing empty Cypher query."""
        mock_graph_db.driver.return_value = mock_driver

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()

        result = connector.execute("execute_cypher", {"query": ""})

        assert result.success is False
        assert "required" in result.error.lower()

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_execute_cypher_with_parameters(self, mock_graph_db, neo4j_connection, mock_driver, mock_session):
        """Test executing Cypher with parameters."""
        mock_graph_db.driver.return_value = mock_driver
        mock_driver.session.return_value.__enter__.return_value = mock_session

        mock_result = MagicMock()
        mock_result.keys.return_value = []
        mock_result.__iter__ = lambda self: iter([])
        mock_session.run.return_value = mock_result

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()

        result = connector.execute("execute_cypher", {
            "query": "MATCH (p:Person {id: $id}) RETURN p",
            "parameters": {"id": "123"}
        })

        assert result.success is True
        mock_session.run.assert_called_with(
            "MATCH (p:Person {id: $id}) RETURN p",
            {"id": "123"}
        )


class TestNeo4jConnectorMutation:
    """Tests for Cypher mutations."""

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_execute_cypher_mutation(self, mock_graph_db, neo4j_connection, mock_driver, mock_session):
        """Test executing Cypher mutation."""
        mock_graph_db.driver.return_value = mock_driver
        mock_driver.session.return_value.__enter__.return_value = mock_session

        mock_result = MagicMock()
        mock_summary = MagicMock()
        mock_counters = MagicMock()
        mock_counters.nodes_created = 1
        mock_counters.nodes_deleted = 0
        mock_counters.relationships_created = 0
        mock_counters.relationships_deleted = 0
        mock_counters.properties_set = 2
        mock_summary.counters = mock_counters
        mock_result.consume.return_value = mock_summary
        mock_session.run.return_value = mock_result

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()

        result = connector.execute("execute_cypher_mutation", {
            "query": "CREATE (p:Person {name: $name, age: $age})",
            "parameters": {"name": "Alice", "age": 30}
        })

        assert result.success is True
        assert len(result.data) == 1
        assert result.data[0]["nodes_created"] == 1


class TestNeo4jConnectorTraverse:
    """Tests for graph traversal."""

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_traverse_outgoing(self, mock_graph_db, neo4j_connection, mock_driver, mock_session):
        """Test traversing outgoing relationships."""
        mock_graph_db.driver.return_value = mock_driver
        mock_driver.session.return_value.__enter__.return_value = mock_session

        # Create mock target node
        mock_target = MagicMock()
        mock_target.element_id = "node-123"
        mock_target.labels = ["Order"]
        mock_target.__iter__ = lambda self: iter({"id": "order-1", "total": 100}.items())

        mock_record = MagicMock()
        mock_record.__getitem__ = lambda self, key: {
            "target": mock_target,
            "relationship_type": "PLACED",
            "relationship_props": {"date": "2024-01-01"}
        }[key]

        mock_result = MagicMock()
        mock_result.__iter__ = lambda self: iter([mock_record])
        mock_session.run.return_value = mock_result

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()

        result = connector.execute("traverse", {
            "start_type": "Customer",
            "start_id": "cust-123",
            "relationship": "PLACED",
            "direction": "outgoing"
        })

        assert result.success is True
        mock_session.run.assert_called_once()

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_traverse_missing_params(self, mock_graph_db, neo4j_connection, mock_driver):
        """Test traversing with missing parameters."""
        mock_graph_db.driver.return_value = mock_driver

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()

        result = connector.execute("traverse", {
            "start_type": "Customer",
            # Missing start_id and relationship
        })

        assert result.success is False
        assert "required" in result.error.lower()


class TestNeo4jConnectorErrors:
    """Tests for error handling."""

    @patch("geaidataserver.connections.connectors.neo4j_connector.GraphDatabase")
    def test_unknown_capability(self, mock_graph_db, neo4j_connection, mock_driver):
        """Test executing unknown capability."""
        mock_graph_db.driver.return_value = mock_driver

        connector = Neo4jConnector(neo4j_connection)
        connector.connect()

        result = connector.execute("unknown_capability", {})

        assert result.success is False
        assert "unknown" in result.error.lower()

    def test_execute_without_connect(self, neo4j_connection):
        """Test executing without connecting first."""
        connector = Neo4jConnector(neo4j_connection)

        with pytest.raises(ConnectionError):
            connector.execute("execute_cypher", {"query": "MATCH (n) RETURN n"})

    def test_connect_missing_uri(self):
        """Test connecting without URI."""
        connection = Connection(
            id="conn-test",
            project_id="proj-test",
            connector_type="neo4j",
            name="test",
            config={},  # No URI
        )

        connector = Neo4jConnector(connection)

        with pytest.raises(ConnectionError) as exc_info:
            connector.connect()

        assert "URI is required" in str(exc_info.value)
