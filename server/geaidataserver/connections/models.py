"""Connection models based on API_Connections.pdf specification.

Entities:
- ConnectorType: catalog of available connectors (read-only)
- Capability: operation a connector can perform
- Connection: instance per project with config and auth
- CapabilityResult: result of executing a capability
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class ConnectionStatus(Enum):
    """Connection status."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    ERROR = "error"


@dataclass
class Capability:
    """Operation that a connector can perform.

    Examples:
        - execute_sql: Run SQL queries (read-only)
        - execute_mutation: Run SQL mutations (INSERT/UPDATE/DELETE)
        - list_tables: List available tables
        - describe_table: Get table schema
        - traverse: Graph traversal (for Neo4j)

    Attributes:
        name: Capability identifier (e.g., "execute_sql")
        input_schema: JSON Schema for input parameters
        output_schema: JSON Schema for output
        side_effects: True if this capability can modify data
        description: Human-readable description
    """
    name: str
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_schema: dict[str, Any] = field(default_factory=dict)
    side_effects: bool = False
    description: str = ""


@dataclass
class ConnectorType:
    """Catalog entry for a connector type (read-only).

    ConnectorTypes are predefined by the platform:
    - duckdb: Local/embedded SQL database
    - postgresql: PostgreSQL database
    - neo4j: Neo4j graph database
    - odbc: Generic ODBC connection

    Attributes:
        id: Unique identifier (e.g., "duckdb", "neo4j")
        name: Display name
        capabilities: List of supported capabilities
        config_schema: JSON Schema for connection config
        description: Human-readable description
    """
    id: str
    name: str
    capabilities: list[Capability] = field(default_factory=list)
    config_schema: dict[str, Any] = field(default_factory=dict)
    description: str = ""

    def has_capability(self, capability_name: str) -> bool:
        """Check if connector supports a capability."""
        return any(c.name == capability_name for c in self.capabilities)

    def get_capability(self, capability_name: str) -> Capability | None:
        """Get capability by name."""
        for cap in self.capabilities:
            if cap.name == capability_name:
                return cap
        return None


@dataclass
class Connection:
    """Instance of a connector for a specific project.

    Connections are project-scoped and provide:
    - Configuration for the specific data source
    - Authentication reference (vault://, env://, etc.)
    - Network profile for connectivity
    - Enabled capabilities (subset of connector's capabilities)

    Attributes:
        id: Unique identifier
        project_id: Project this connection belongs to
        connector_type: Reference to ConnectorType.id
        name: Human-readable name (e.g., "lakehouse", "graph")
        config: Connector-specific configuration
        auth_ref: Secret reference (e.g., "vault://db/creds")
        network_profile: Network connectivity mode
        enabled_capabilities: Capabilities enabled for this connection
        status: Current connection status
        created_at: Creation timestamp
        metadata: Additional metadata
    """
    id: str
    project_id: str
    connector_type: str
    name: str
    config: dict[str, Any] = field(default_factory=dict)
    auth_ref: str | None = None
    network_profile: str = "default"
    enabled_capabilities: list[str] = field(default_factory=list)
    status: ConnectionStatus = ConnectionStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def is_capability_enabled(self, capability_name: str) -> bool:
        """Check if a capability is enabled for this connection."""
        if not self.enabled_capabilities:
            return True  # All capabilities enabled by default
        return capability_name in self.enabled_capabilities


@dataclass
class CapabilityResult:
    """Result of executing a capability.

    Attributes:
        success: Whether execution succeeded
        data: Result data (rows, schema, etc.)
        columns: Column names (for SQL results)
        row_count: Number of rows affected/returned
        error: Error message if failed
        execution_time_ms: Execution time in milliseconds
        metadata: Additional result metadata
    """
    success: bool
    data: list[dict[str, Any]] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)
    row_count: int = 0
    error: str | None = None
    execution_time_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def success_result(
        cls,
        data: list[dict[str, Any]],
        columns: list[str] | None = None,
        execution_time_ms: float = 0.0,
    ) -> CapabilityResult:
        """Create a successful result."""
        return cls(
            success=True,
            data=data,
            columns=columns or [],
            row_count=len(data),
            execution_time_ms=execution_time_ms,
        )

    @classmethod
    def error_result(cls, error: str) -> CapabilityResult:
        """Create an error result."""
        return cls(success=False, error=error)


# -----------------------------------------------------------------------------
# Predefined Connector Types (catalog)
# -----------------------------------------------------------------------------

DUCKDB_CAPABILITIES = [
    Capability(
        name="execute_sql",
        description="Execute read-only SQL query",
        input_schema={
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "parameters": {"type": "array"},
                "limit": {"type": "integer", "default": 1000},
            },
            "required": ["sql"],
        },
        output_schema={"type": "array", "items": {"type": "object"}},
        side_effects=False,
    ),
    Capability(
        name="execute_mutation",
        description="Execute SQL mutation (INSERT/UPDATE/DELETE)",
        input_schema={
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "parameters": {"type": "array"},
            },
            "required": ["sql"],
        },
        side_effects=True,
    ),
    Capability(
        name="execute_ddl",
        description="Execute DDL statement (CREATE/ALTER/DROP)",
        input_schema={
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
        side_effects=True,
    ),
    Capability(
        name="list_tables",
        description="List tables in schema",
        input_schema={
            "type": "object",
            "properties": {
                "schema": {"type": "string"},
            },
        },
        side_effects=False,
    ),
    Capability(
        name="describe_table",
        description="Get table schema",
        input_schema={
            "type": "object",
            "properties": {
                "table": {"type": "string"},
                "schema": {"type": "string"},
            },
            "required": ["table"],
        },
        side_effects=False,
    ),
]

NEO4J_CAPABILITIES = [
    Capability(
        name="execute_cypher",
        description="Execute Cypher query",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "parameters": {"type": "object"},
            },
            "required": ["query"],
        },
        side_effects=False,
    ),
    Capability(
        name="execute_cypher_mutation",
        description="Execute Cypher mutation",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "parameters": {"type": "object"},
            },
            "required": ["query"],
        },
        side_effects=True,
    ),
    Capability(
        name="traverse",
        description="Traverse graph relationships",
        input_schema={
            "type": "object",
            "properties": {
                "start_type": {"type": "string"},
                "start_id": {"type": "string"},
                "relationship": {"type": "string"},
                "direction": {"type": "string", "enum": ["outgoing", "incoming", "both"]},
                "limit": {"type": "integer", "default": 100},
            },
            "required": ["start_type", "start_id", "relationship"],
        },
        side_effects=False,
    ),
]

ODBC_CAPABILITIES = [
    Capability(
        name="execute_sql",
        description="Execute read-only SQL query via ODBC",
        input_schema={
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "parameters": {"type": "array"},
                "limit": {"type": "integer", "default": 1000},
            },
            "required": ["sql"],
        },
        side_effects=False,
    ),
    Capability(
        name="list_tables",
        description="List tables via ODBC",
        input_schema={
            "type": "object",
            "properties": {
                "schema": {"type": "string"},
                "catalog": {"type": "string"},
            },
        },
        side_effects=False,
    ),
]


# Connector type catalog
CONNECTOR_TYPES: dict[str, ConnectorType] = {
    "duckdb": ConnectorType(
        id="duckdb",
        name="DuckDB",
        description="Embedded analytical SQL database",
        capabilities=DUCKDB_CAPABILITIES,
        config_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Database file path"},
                "read_only": {"type": "boolean", "default": False},
            },
        },
    ),
    "neo4j": ConnectorType(
        id="neo4j",
        name="Neo4j",
        description="Graph database for ontology traversal",
        capabilities=NEO4J_CAPABILITIES,
        config_schema={
            "type": "object",
            "properties": {
                "uri": {"type": "string", "description": "Bolt URI"},
                "database": {"type": "string", "default": "neo4j"},
            },
            "required": ["uri"],
        },
    ),
    "odbc": ConnectorType(
        id="odbc",
        name="ODBC",
        description="Generic ODBC connection for external databases",
        capabilities=ODBC_CAPABILITIES,
        config_schema={
            "type": "object",
            "properties": {
                "dsn": {"type": "string", "description": "ODBC DSN"},
                "connection_string": {"type": "string"},
            },
        },
    ),
}


def get_connector_type(connector_id: str) -> ConnectorType | None:
    """Get connector type by ID."""
    return CONNECTOR_TYPES.get(connector_id)


def list_connector_types() -> list[ConnectorType]:
    """List all available connector types."""
    return list(CONNECTOR_TYPES.values())
