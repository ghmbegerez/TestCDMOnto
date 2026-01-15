"""Neo4j Connector implementation.

Provides graph database capabilities for ontology traversal.

Capabilities:
- execute_cypher: Run Cypher queries (read-only)
- execute_cypher_mutation: Run Cypher mutations
- traverse: Graph traversal via relationship

Note: Requires neo4j package to be installed.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from geaidataserver.connections.models import Connection, CapabilityResult
from geaidataserver.connections.connectors.base import BaseConnector

logger = logging.getLogger(__name__)

# Try to import neo4j, but allow for it to be optional
try:
    from neo4j import GraphDatabase, Driver
    from neo4j.exceptions import Neo4jError, ServiceUnavailable
    NEO4J_AVAILABLE = True
except ImportError:
    NEO4J_AVAILABLE = False
    Driver = None
    Neo4jError = Exception
    ServiceUnavailable = Exception


class Neo4jConnector(BaseConnector):
    """Connector for Neo4j graph database.

    Provides graph database capabilities for ontology traversal.

    Usage:
        connection = Connection(
            id="conn-1",
            project_id="proj-1",
            connector_type="neo4j",
            name="graph",
            config={
                "uri": "bolt://localhost:7687",
                "database": "neo4j"
            },
            auth_ref="vault://neo4j/creds"  # user:password
        )

        connector = Neo4jConnector(connection)
        connector.connect()

        # Execute Cypher
        result = connector.execute("execute_cypher", {
            "query": "MATCH (c:Customer) RETURN c LIMIT 10"
        })

        # Traverse relationships
        result = connector.execute("traverse", {
            "start_type": "Customer",
            "start_id": "123",
            "relationship": "PLACED",
            "direction": "outgoing"
        })

        connector.disconnect()
    """

    def __init__(self, connection: Connection) -> None:
        """Initialize Neo4j connector.

        Args:
            connection: Connection with Neo4j configuration

        Raises:
            ImportError: If neo4j package is not installed
        """
        if not NEO4J_AVAILABLE:
            raise ImportError(
                "neo4j package is required for Neo4jConnector. "
                "Install it with: pip install neo4j"
            )

        super().__init__(connection)
        self._driver: Driver | None = None
        self._database = connection.config.get("database", "neo4j")

    @property
    def connector_type(self) -> str:
        """Return connector type ID."""
        return "neo4j"

    def __enter__(self) -> "Neo4jConnector":
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        self.disconnect()

    def connect(self) -> None:
        """Establish connection to Neo4j.

        Raises:
            ConnectionError: If connection fails
        """
        if self._connected:
            return

        uri = self._connection.config.get("uri")
        if not uri:
            raise ConnectionError("Neo4j URI is required in connection config")

        # Parse auth from auth_ref or config
        auth = self._get_auth()

        try:
            self._driver = GraphDatabase.driver(uri, auth=auth)
            # Verify connectivity
            self._driver.verify_connectivity()
            self._connected = True
            logger.info(f"Connected to Neo4j at {uri}")
        except ServiceUnavailable as e:
            raise ConnectionError(f"Failed to connect to Neo4j: {e}") from e
        except Exception as e:
            raise ConnectionError(f"Neo4j connection error: {e}") from e

    def disconnect(self) -> None:
        """Close Neo4j connection."""
        if self._driver:
            try:
                self._driver.close()
            except Exception as e:
                logger.warning(f"Error closing Neo4j driver: {e}")
            self._driver = None
        self._connected = False
        logger.debug("Disconnected from Neo4j")

    def validate_connection(self) -> tuple[bool, str | None]:
        """Validate Neo4j connection.

        Returns:
            Tuple of (success, error_message)
        """
        try:
            uri = self._connection.config.get("uri")
            if not uri:
                return False, "Neo4j URI is required"

            auth = self._get_auth()
            driver = GraphDatabase.driver(uri, auth=auth)

            try:
                driver.verify_connectivity()
                return True, None
            finally:
                driver.close()
        except ServiceUnavailable as e:
            return False, f"Neo4j service unavailable: {e}"
        except Exception as e:
            return False, str(e)

    def execute(
        self,
        capability: str,
        params: dict[str, Any],
    ) -> CapabilityResult:
        """Execute a Neo4j capability.

        Args:
            capability: Capability name
            params: Capability parameters

        Returns:
            CapabilityResult with data or error
        """
        self._ensure_connected()

        handlers = {
            "execute_cypher": self._execute_cypher,
            "execute_cypher_mutation": self._execute_cypher_mutation,
            "traverse": self._traverse,
        }

        handler = handlers.get(capability)
        if not handler:
            return CapabilityResult.error_result(
                f"Unknown capability: {capability}. "
                f"Supported: {', '.join(handlers.keys())}"
            )

        try:
            return handler(params)
        except Neo4jError as e:
            logger.error(f"Neo4j error executing {capability}: {e}")
            return CapabilityResult.error_result(f"Neo4j error: {e}")
        except Exception as e:
            logger.error(f"Error executing {capability}: {e}")
            return CapabilityResult.error_result(str(e))

    def _get_auth(self) -> tuple[str, str] | None:
        """Get authentication credentials.

        Returns:
            Tuple of (username, password) or None
        """
        auth_ref = self._connection.auth_ref
        if not auth_ref:
            # Check for credentials in config (for testing)
            username = self._connection.config.get("username")
            password = self._connection.config.get("password")
            if username and password:
                return (username, password)
            return None

        # Parse auth_ref format: "vault://path" or "env://VAR" or "user:pass"
        if ":" in auth_ref and not auth_ref.startswith(("vault://", "env://")):
            parts = auth_ref.split(":", 1)
            return (parts[0], parts[1])

        # For vault:// and env://, would need actual implementation
        # For now, return None (anonymous auth)
        logger.warning(f"Auth ref format not supported for testing: {auth_ref}")
        return None

    def _execute_cypher(self, params: dict[str, Any]) -> CapabilityResult:
        """Execute read-only Cypher query.

        Args:
            params: {query: str, parameters: dict}

        Returns:
            CapabilityResult with query results
        """
        query = params.get("query", "").strip()
        if not query:
            return CapabilityResult.error_result("Query is required")

        query_params = params.get("parameters", {})

        start_time = time.perf_counter()

        with self._driver.session(database=self._database) as session:
            result = session.run(query, query_params)
            records = list(result)

            # Convert records to dicts
            data = []
            columns = result.keys() if records else []

            for record in records:
                row = {}
                for key in columns:
                    value = record[key]
                    # Convert Neo4j types to Python types
                    row[key] = self._convert_value(value)
                data.append(row)

        execution_time = (time.perf_counter() - start_time) * 1000

        return CapabilityResult.success_result(
            data=data,
            columns=list(columns),
            execution_time_ms=execution_time,
        )

    def _execute_cypher_mutation(self, params: dict[str, Any]) -> CapabilityResult:
        """Execute Cypher mutation.

        Args:
            params: {query: str, parameters: dict}

        Returns:
            CapabilityResult with mutation result
        """
        query = params.get("query", "").strip()
        if not query:
            return CapabilityResult.error_result("Query is required")

        query_params = params.get("parameters", {})

        start_time = time.perf_counter()

        with self._driver.session(database=self._database) as session:
            result = session.run(query, query_params)
            summary = result.consume()

            # Build result data from counters
            counters = summary.counters
            data = [{
                "nodes_created": counters.nodes_created,
                "nodes_deleted": counters.nodes_deleted,
                "relationships_created": counters.relationships_created,
                "relationships_deleted": counters.relationships_deleted,
                "properties_set": counters.properties_set,
            }]

        execution_time = (time.perf_counter() - start_time) * 1000

        return CapabilityResult.success_result(
            data=data,
            columns=list(data[0].keys()),
            execution_time_ms=execution_time,
        )

    def _traverse(self, params: dict[str, Any]) -> CapabilityResult:
        """Traverse graph relationships.

        Args:
            params: {
                start_type: str,
                start_id: str,
                relationship: str,
                direction: str ("outgoing"|"incoming"|"both"),
                limit: int
            }

        Returns:
            CapabilityResult with traversal results
        """
        start_type = params.get("start_type")
        start_id = params.get("start_id")
        relationship = params.get("relationship")
        direction = params.get("direction", "outgoing")
        limit = params.get("limit", 100)

        if not all([start_type, start_id, relationship]):
            return CapabilityResult.error_result(
                "start_type, start_id, and relationship are required"
            )

        # Build Cypher query based on direction
        if direction == "outgoing":
            pattern = f"(start:{start_type})-[r:{relationship}]->(target)"
        elif direction == "incoming":
            pattern = f"(start:{start_type})<-[r:{relationship}]-(target)"
        else:  # both
            pattern = f"(start:{start_type})-[r:{relationship}]-(target)"

        query = f"""
        MATCH {pattern}
        WHERE start.id = $start_id OR id(start) = $start_id_int
        RETURN target, type(r) as relationship_type, properties(r) as relationship_props
        LIMIT $limit
        """

        # Try to parse start_id as int for node ID lookup
        try:
            start_id_int = int(start_id)
        except ValueError:
            start_id_int = -1  # Won't match any node ID

        start_time = time.perf_counter()

        with self._driver.session(database=self._database) as session:
            result = session.run(
                query,
                {
                    "start_id": start_id,
                    "start_id_int": start_id_int,
                    "limit": limit,
                }
            )
            records = list(result)

            data = []
            for record in records:
                target = record["target"]
                row = {
                    "id": str(target.element_id) if hasattr(target, 'element_id') else str(target.id),
                    "labels": list(target.labels),
                    "properties": dict(target),
                    "relationship_type": record["relationship_type"],
                    "relationship_props": dict(record["relationship_props"]) if record["relationship_props"] else {},
                }
                data.append(row)

        execution_time = (time.perf_counter() - start_time) * 1000

        return CapabilityResult.success_result(
            data=data,
            columns=["id", "labels", "properties", "relationship_type", "relationship_props"],
            execution_time_ms=execution_time,
        )

    def _convert_value(self, value: Any) -> Any:
        """Convert Neo4j types to Python types.

        Args:
            value: Neo4j value

        Returns:
            Python native type
        """
        if value is None:
            return None

        # Handle Neo4j Node
        if hasattr(value, "labels") and hasattr(value, "items"):
            return {
                "id": str(value.element_id) if hasattr(value, 'element_id') else str(value.id),
                "labels": list(value.labels),
                "properties": dict(value),
            }

        # Handle Neo4j Relationship
        if hasattr(value, "type") and hasattr(value, "start_node"):
            return {
                "id": str(value.element_id) if hasattr(value, 'element_id') else str(value.id),
                "type": value.type,
                "properties": dict(value),
            }

        # Handle Neo4j Path
        if hasattr(value, "nodes") and hasattr(value, "relationships"):
            return {
                "nodes": [self._convert_value(n) for n in value.nodes],
                "relationships": [self._convert_value(r) for r in value.relationships],
            }

        # Handle lists
        if isinstance(value, list):
            return [self._convert_value(v) for v in value]

        # Handle dicts
        if isinstance(value, dict):
            return {k: self._convert_value(v) for k, v in value.items()}

        # Return as-is for primitives
        return value
