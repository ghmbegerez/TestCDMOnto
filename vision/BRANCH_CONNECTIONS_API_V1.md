# GEAI Data Platform - Branch: connections-api-v1

## Overview

The `connections-api-v1` branch is a major evolution of the platform that introduces:
- **Connections Module**: Multi-backend database connections (DuckDB, Neo4j)
- **API Layer**: Unified facade for all platform operations
- **Bootstrap Architecture**: System connections loaded from config (not DB)
- **Connection-Based Adapters**: CDM/Ontology operations routed through Connections
- **Comprehensive Tests**: ~180 unit tests

---

## Project Structure

```mermaid
graph TD
    subgraph Root["TestCDMOnto/"]
        subgraph client["client/"]
            CL[Python Client Library]
        end

        subgraph data["data/"]
            DT[CDM Data Files]
        end

        subgraph vision["vision/"]
            V1[BRANCH_MASTER.md]
            V2[BRANCH_CONNECTIONS_API_V1.md]
            V3[BRANCH_DIFFERENCES.md]
        end

        subgraph server["server/"]
            subgraph config["config/"]
                CFG[connections.yaml]
            end

            subgraph tests["tests/"]
                T1[api/]
                T2[connections/]
            end

            subgraph geaidataserver["geaidataserver/"]
                API[api/]
                CONN[connections/]
                ADAPT[adapters/]
                CDM[cdm/]
                ONTO[ontology/]
            end
        end
    end

    style config fill:#e1f5fe
    style tests fill:#e8f5e9
    style API fill:#fff3e0
    style CONN fill:#fff3e0
```

### New Directories in connections-api-v1

| Directory | Description |
|-----------|-------------|
| `server/config/` | Bootstrap configuration files |
| `server/tests/` | Comprehensive test suite (~180 tests) |
| `server/geaidataserver/api/` | API layer (DataPlatformApi facade) |
| `server/geaidataserver/connections/` | Connections module |
| `server/geaidataserver/adapters/connection_based/` | Connection-based adapters |
| `vision/` | Architecture documentation |

---

## Core Architecture

### Design Principles

1. **All DB Operations Through Connections**: No direct database access
2. **Bootstrap Pattern**: System connection from config, not DB (avoids cycle)
3. **Capability-Based Access**: Connections expose specific capabilities
4. **Multi-Backend Support**: Pluggable connectors (DuckDB, Neo4j, etc.)
5. **Clean API Separation**: Metadata (CDM/Ontology) vs Data (Connections)

### Architecture Diagram

```mermaid
flowchart TB
    subgraph UserCode["USER CODE"]
        UC["api = DataPlatformApi.create_with_bootstrap()"]
    end

    subgraph API["DataPlatformApi (api/internal.py)"]
        CDMApi["CDMApi<br/>(metadata)"]
        OntologyApi["OntologyApi<br/>(metadata)"]
        ConnectionApi["ConnectionApi<br/>(data)"]
    end

    subgraph Adapters["Connection-Based Adapters"]
        CDMAdapter["CDMConnectionAdapter"]
        OntoAdapter["OntologyConnectionAdapter"]
        ConnAdapter["ConnectionDuckDBAdapter"]
    end

    subgraph Service["ConnectionService"]
        SVC["Connection Service"]
    end

    subgraph Connectors["Connectors"]
        DuckDB["DuckDB<br/>Connector"]
        Neo4j["Neo4j<br/>Connector"]
        ODBC["ODBC<br/>Connector"]
    end

    subgraph Databases["Databases"]
        DB1[(DuckDB)]
        DB2[(Neo4j)]
        DB3[(ODBC Server)]
    end

    UserCode --> API

    CDMApi --> CDMAdapter
    OntologyApi --> OntoAdapter
    ConnectionApi --> SVC

    CDMAdapter --> ConnectionApi
    OntoAdapter --> ConnectionApi
    ConnAdapter --> ConnectionApi

    SVC --> DuckDB
    SVC --> Neo4j
    SVC --> ODBC

    DuckDB --> DB1
    Neo4j --> DB2
    ODBC --> DB3
```

### Bootstrap Flow

```mermaid
sequenceDiagram
    participant App as Application
    participant API as DataPlatformApi
    participant Boot as Bootstrap
    participant YAML as connections.yaml
    participant Repo as ConnectionRepository
    participant Svc as ConnectionService

    App->>API: create_with_bootstrap()
    API->>Boot: load_bootstrap_connections()
    Boot->>YAML: Read config
    YAML-->>Boot: Connection definitions
    Boot->>Boot: Expand ${ENV_VARS}
    Boot-->>API: Bootstrap connections
    API->>Repo: Initialize with bootstrap
    API->>Svc: register_bootstrap_connectors()
    Svc-->>API: Ready
    API-->>App: DataPlatformApi instance
```

---

## API Layer (`server/geaidataserver/api/`)

### DataPlatformApi (`internal.py`)

The main facade that provides access to all platform operations.

```python
from geaidataserver.api.internal import DataPlatformApi

# Recommended: Create with bootstrap connections
api = DataPlatformApi.create_with_bootstrap()

# Or with custom config
api = DataPlatformApi.create_with_bootstrap(config_path="custom.yaml")

# Or manual initialization
api = DataPlatformApi(
    cdm_repository=cdm_repo,
    ontology_repository=onto_repo,
    connection_repository=conn_repo,
)
```

#### Properties

| Property | Type | Description |
|----------|------|-------------|
| `api.cdm` | `CDMApi` | CDM metadata operations |
| `api.ontology` | `OntologyApi` | Ontology metadata operations |
| `api.connections` | `ConnectionApi` | Connection and data operations |

#### Methods

```python
# High-level operation: Provision CDM pack tables
result = api.provision_cdm_pack(
    project_id="proj-1",
    connection_id="conn-1",
    pack_name="cross.retail",
    version="1.0.0",
    schema="proj_schema"
)
# Returns: {"pack": "cross.retail", "tables_created": [...], "tables_failed": [...]}

# Lifecycle
api.close()  # Close all resources
```

---

### CDMApi (`cdm_api.py`)

CDM metadata operations (no data execution).

```python
# List packs
packs = api.cdm.list_packs()
# Returns: [{"name": "cross.retail", "version": "1.0.0", "description": "..."}]

# Get pack
pack = api.cdm.get_pack("cross.retail", "1.0.0")
# Returns: CDMPack | None

# Check existence
exists = api.cdm.pack_exists("cross.retail", "1.0.0")

# Get entity
entity = api.cdm.get_entity("cross.retail.Customer", version="1.0.0")
# Returns: CDMEntity | None

# Register custom entity
api.cdm.register_entity(
    pack_name="custom",
    entity_name="MyEntity",
    fields=[
        {"name": "id", "type": "integer", "primary_key": True},
        {"name": "name", "type": "string"},
    ],
    version="1.0.0"
)

# Generate DDL
ddl = api.cdm.generate_ddl(entity, schema="my_schema")
# Returns: "CREATE TABLE my_schema.customer (...)"

# Cache management
api.cdm.clear_cache()
api.cdm.invalidate_cache("cross.retail", "1.0.0")
```

---

### OntologyApi (`ontology_api.py`)

Ontology metadata operations.

```python
# List packs
packs = api.ontology.list_packs()

# Get pack
pack = api.ontology.get_pack("cross.ontology", "1.0.0")

# Install pack (file → DB)
success = api.ontology.install_pack("cross.ontology", "1.0.0")

# Get object type
obj_type = api.ontology.get_object_type("Customer", "1.0.0")

# Get relationship type
rel_type = api.ontology.get_relationship_type("CustomerOrders", "1.0.0")

# Generate traversal query
query = api.ontology.generate_traversal_query(
    start_type="Customer",
    relationship="CustomerOrders",
    direction="outgoing",
    version="1.0.0"
)

# Register action
action = api.ontology.register_action(
    ref="SendEmail",
    target_object="Customer",
    parameters={"template": "string", "subject": "string"},
    handler_ref="email.handlers.send_marketing_email",
    project_id="proj-1"
)
```

---

### ConnectionApi (`connection_api.py`)

Connection management and data execution.

#### Connection CRUD

```python
# Create connection
conn = api.connections.create(
    project_id="proj-1",
    connector_type="duckdb",
    name="lakehouse",
    config={"path": "/data/db.duckdb"},
    enabled_capabilities=["execute_sql", "execute_ddl"],
    metadata={"env": "production"}
)

# Get connection
conn = api.connections.get(project_id="proj-1", connection_id="conn-id")
conn = api.connections.get_by_name(project_id="proj-1", name="lakehouse")

# List connections
conns = api.connections.list(project_id="proj-1")

# Delete connection
success = api.connections.delete(project_id="proj-1", connection_id="conn-id")
```

#### Capability Execution

```python
# Generic capability execution
result = api.connections.execute_capability(
    project_id="proj-1",
    connection_id="conn-id",
    capability="execute_sql",
    params={"sql": "SELECT * FROM users", "limit": 100}
)

# Convenience methods
result = api.connections.execute_sql(
    project_id="proj-1",
    connection_id="conn-id",
    sql="SELECT * FROM users WHERE id = ?",
    parameters=[1]
)

result = api.connections.execute_ddl(
    project_id="proj-1",
    connection_id="conn-id",
    sql="CREATE TABLE users (id INT PRIMARY KEY, name VARCHAR)"
)
```

---

## Connections Module (`server/geaidataserver/connections/`)

### Class Diagram

```mermaid
classDiagram
    class Connection {
        +str id
        +str project_id
        +str connector_type
        +str name
        +dict config
        +str auth_ref
        +str network_profile
        +list enabled_capabilities
        +ConnectionStatus status
        +dict metadata
        +is_capability_enabled(cap) bool
    }

    class ConnectorType {
        +str id
        +str name
        +str description
        +list~Capability~ capabilities
        +has_capability(name) bool
        +get_capability(name) Capability
    }

    class Capability {
        +str name
        +str description
        +dict input_schema
        +dict output_schema
    }

    class CapabilityResult {
        +bool success
        +list data
        +list columns
        +int row_count
        +str error
        +float execution_time_ms
        +dict metadata
        +success_result() CapabilityResult
        +error_result(error) CapabilityResult
    }

    class ConnectionStatus {
        <<enumeration>>
        ACTIVE
        INACTIVE
        ERROR
    }

    ConnectorType "1" *-- "many" Capability
    Connection --> ConnectionStatus
    Connection --> ConnectorType : references
```

### Connector Hierarchy

```mermaid
classDiagram
    class Connector {
        <<abstract>>
        +Connection connection
        +connect() void
        +disconnect() void
        +validate_connection() tuple
        +execute(capability, params) CapabilityResult
        +connector_type str
    }

    class DuckDBConnector {
        +execute_sql(params) CapabilityResult
        +execute_ddl(params) CapabilityResult
        +execute_mutation(params) CapabilityResult
        +list_tables(params) CapabilityResult
        +describe_table(params) CapabilityResult
    }

    class Neo4jConnector {
        +execute_cypher(params) CapabilityResult
        +execute_cypher_mutation(params) CapabilityResult
        +traverse(params) CapabilityResult
    }

    Connector <|-- DuckDBConnector
    Connector <|-- Neo4jConnector
```

### Available Connector Types

| Connector | Capabilities |
|-----------|--------------|
| **duckdb** | `execute_sql`, `execute_ddl`, `execute_mutation`, `list_tables`, `describe_table` |
| **neo4j** | `execute_cypher`, `execute_cypher_mutation`, `traverse` |

---

### Bootstrap System (`bootstrap.py`)

Loads system connections from YAML config to avoid bootstrap cycle.

#### Configuration File (`config/connections.yaml`)

```yaml
bootstrap:
  # System connection - NOT stored in DB
  system:
    id: "system"
    project_id: "__system__"
    connector_type: "duckdb"
    name: "system"
    config:
      # Environment variable expansion: ${VAR:default}
      path: "${GEAI_SYSTEM_DB_PATH::memory:}"
    enabled_capabilities: []  # Empty = all enabled
    metadata:
      description: "System metadata storage"
      managed: true
```

#### Bootstrap Process

```mermaid
flowchart LR
    subgraph Config["Configuration Sources"]
        YAML["connections.yaml"]
        ENV["Environment Variables"]
    end

    subgraph Bootstrap["Bootstrap Process"]
        LOAD["Load YAML"]
        EXPAND["Expand ${VAR:default}"]
        CREATE["Create Connection objects"]
    end

    subgraph Result["Bootstrap Connections"]
        SYS["System Connection"]
        OTHER["Other Bootstrap Connections"]
    end

    YAML --> LOAD
    LOAD --> EXPAND
    ENV --> EXPAND
    EXPAND --> CREATE
    CREATE --> SYS
    CREATE --> OTHER
```

---

## Connection-Based Adapters (`adapters/connection_based/`)

These adapters route operations through ConnectionApi instead of direct DB access.

```mermaid
flowchart LR
    subgraph Adapters["Connection-Based Adapters"]
        CDM["CDMConnectionAdapter"]
        ONTO["OntologyConnectionAdapter"]
        CONN["ConnectionDuckDBAdapter"]
    end

    subgraph API["ConnectionApi"]
        EXEC["execute_sql()"]
        DDL["execute_ddl()"]
        MUT["execute_mutation()"]
    end

    subgraph DB["System Connection"]
        DUCK[(DuckDB)]
    end

    CDM --> EXEC
    CDM --> MUT
    ONTO --> EXEC
    ONTO --> MUT
    CONN --> EXEC
    CONN --> MUT

    EXEC --> DUCK
    DDL --> DUCK
    MUT --> DUCK
```

---

## Complete Usage Example

```python
from geaidataserver.api.internal import DataPlatformApi

# 1. Initialize with bootstrap (recommended)
api = DataPlatformApi.create_with_bootstrap()

# 2. System connection is immediately available
result = api.connections.execute_sql(
    project_id="__system__",
    connection_id="system",
    sql="SELECT 1"
)

# 3. Create user connection
user_conn = api.connections.create(
    project_id="my-project",
    connector_type="duckdb",
    name="analytics",
    config={"path": "/data/analytics.duckdb"}
)

# 4. Work with CDM
packs = api.cdm.list_packs()
entity = api.cdm.get_entity("cross.retail.Customer")
if entity:
    ddl = api.cdm.generate_ddl(entity, schema="retail")
    api.connections.execute_ddl("my-project", user_conn.id, ddl)

# 5. Work with Ontology
obj_type = api.ontology.get_object_type("Customer", "1.0.0")
action = api.ontology.register_action(
    ref="SendPromotion",
    target_object="Customer",
    parameters={"discount": "number"},
    project_id="my-project"
)

# 6. Execute queries
result = api.connections.execute_sql(
    project_id="my-project",
    connection_id=user_conn.id,
    sql="SELECT * FROM retail.customer LIMIT 10"
)

for row in result.data:
    print(row)

# 7. Cleanup
api.close()
```

---

## Test Suite (`server/tests/`)

### Running Tests

```bash
cd server

# Run all tests
python -m pytest tests/ -v

# Run specific test file
python -m pytest tests/connections/test_bootstrap.py -v

# Run with coverage
python -m pytest tests/ --cov=geaidataserver --cov-report=html
```

### Test Coverage

```mermaid
pie title Test Distribution by Module
    "connections/models" : 15
    "connections/repository" : 19
    "connections/service" : 21
    "connectors/duckdb" : 16
    "connectors/neo4j" : 14
    "connections/bootstrap" : 22
    "api/cdm" : 18
    "api/ontology" : 20
    "api/connection" : 15
    "api/internal" : 16
```

| Module | Tests | Coverage |
|--------|-------|----------|
| `connections/test_models.py` | 15 | Connection, Capability, ConnectorType models |
| `connections/test_repository.py` | 19 | ConnectionRepository, InMemoryAdapter |
| `connections/test_connection_service.py` | 21 | ConnectionService CRUD and execution |
| `connections/test_duckdb_connector.py` | 16 | DuckDB connector capabilities |
| `connections/test_neo4j_connector.py` | 14 | Neo4j connector capabilities |
| `connections/test_bootstrap.py` | 22 | Bootstrap loading, env vars, protection |
| `api/test_cdm_api.py` | 18 | CDMApi operations |
| `api/test_ontology_api.py` | 20 | OntologyApi operations |
| `api/test_connection_api.py` | 15 | ConnectionApi operations |
| `api/test_internal.py` | 16 | DataPlatformApi facade |

**Total: ~180 tests**

---

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `GEAI_SYSTEM_DB_PATH` | `:memory:` | Path to system DuckDB database |

### Bootstrap Config Location

Default: `server/config/connections.yaml`

Override via: `DataPlatformApi.create_with_bootstrap(config_path="...")`

---

## Database Schema

### Schema Overview

```mermaid
erDiagram
    cdm_pack_definitions {
        varchar id PK
        varchar pack_name
        varchar pack_version
        varchar description
        timestamp created_at
        json definition
    }

    ontology_pack_definitions {
        varchar id PK
        varchar pack_name
        varchar pack_version
        varchar description
        timestamp created_at
        json definition
    }

    ontology_object_types {
        varchar id PK
        varchar ref
        varchar version
        varchar pack_name
        varchar backed_by_cdm
        varchar table_name
        varchar description
        json properties
    }

    ontology_relationship_types {
        varchar id PK
        varchar ref
        varchar version
        varchar from_object
        varchar to_object
        varchar cardinality
        json derived_by
        varchar description
    }

    ontology_actions {
        varchar id PK
        varchar ref
        varchar version
        varchar target_object
        varchar description
        json parameters
        varchar handler_ref
        varchar project_id
        json metadata
    }

    connections {
        varchar id PK
        varchar project_id
        varchar connector_type
        varchar name
        json config
        varchar auth_ref
        varchar network_profile
        json enabled_capabilities
        varchar status
        json metadata
        timestamp created_at
    }

    ontology_pack_definitions ||--o{ ontology_object_types : contains
    ontology_pack_definitions ||--o{ ontology_relationship_types : contains
    ontology_object_types ||--o{ ontology_actions : target
```

---

## Key Files Reference

| File | Purpose |
|------|---------|
| `api/internal.py` | DataPlatformApi facade, `create_with_bootstrap()` |
| `api/cdm_api.py` | CDM metadata operations |
| `api/ontology_api.py` | Ontology metadata operations |
| `api/connection_api.py` | Connection CRUD and capability execution |
| `connections/models.py` | Connection, ConnectorType, Capability, CapabilityResult |
| `connections/repository.py` | ConnectionRepository with bootstrap support |
| `connections/bootstrap.py` | Load connections from YAML, env var expansion |
| `connections/connectors/base.py` | Abstract Connector class |
| `connections/connectors/duckdb_connector.py` | DuckDB implementation |
| `connections/connectors/neo4j_connector.py` | Neo4j implementation |
| `connections/services/connection_service.py` | Connection business logic |
| `adapters/connection_based/cdm_adapter.py` | CDM via ConnectionApi |
| `adapters/connection_based/ontology_adapter.py` | Ontology via ConnectionApi |
| `adapters/connection_based/connection_adapter.py` | User connections persistence |
| `config/connections.yaml` | Bootstrap connection configuration |
