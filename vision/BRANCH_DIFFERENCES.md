# Branch Differences: master vs connections-api-v1

## Summary

| Aspect | master | connections-api-v1 |
|--------|--------|-------------------|
| **Commits** | 1 (Initial) | 4 (Initial + 3 feature commits) |
| **Focus** | Base CDM/Ontology | Full platform with Connections |
| **Database Access** | Direct (Singleton) | Via Connections module |
| **API Layer** | None | Complete facade |
| **Multi-Backend** | DuckDB only | DuckDB + Neo4j |
| **Tests** | None | ~180 tests |
| **Bootstrap** | N/A | YAML-based config |

---

## Commit History

```mermaid
gitGraph
    commit id: "1ee90f44" tag: "master"
    branch connections-api-v1
    commit id: "31f63dda" type: HIGHLIGHT
    commit id: "9d3a59b9"
    commit id: "0353ad70"
```

| Branch | Commits |
|--------|---------|
| **master** | `1ee90f44` - Initial commit: CDM and Ontology adapters implementation |
| **connections-api-v1** | `0353ad70` - feat: Add bootstrap connections and connection-based adapters |
| | `9d3a59b9` - Add tests, Neo4j connector, and usage example |
| | `31f63dda` - feat: Add Connections API with multi-backend support |
| | `1ee90f44` - Initial commit: CDM and Ontology adapters implementation |

---

## Architecture Comparison

### master Branch Architecture

```mermaid
flowchart TB
    subgraph master["master Branch - Direct Database Access"]
        CDMRepo["CDMRepository"]
        OntoRepo["OntologyRepository"]

        CDMAdapter["CDMDuckDBRepository"]
        OntoAdapter["OntologyDuckDBRepository"]

        DB[(DuckDB Singleton)]

        CDMRepo --> CDMAdapter
        OntoRepo --> OntoAdapter
        CDMAdapter --> DB
        OntoAdapter --> DB
    end

    style DB fill:#ffcdd2
```

### connections-api-v1 Architecture

```mermaid
flowchart TB
    subgraph connapi["connections-api-v1 Branch - Connection-Based Access"]
        subgraph Facade["DataPlatformApi"]
            CDMApi["CDMApi"]
            OntoApi["OntologyApi"]
            ConnApi["ConnectionApi"]
        end

        subgraph Adapters["Connection-Based Adapters"]
            CDMConn["CDMConnectionAdapter"]
            OntoConn["OntologyConnectionAdapter"]
        end

        subgraph Service["ConnectionService"]
            SVC["Service"]
        end

        subgraph Connectors["Connectors"]
            DuckConn["DuckDB"]
            Neo4jConn["Neo4j"]
        end

        DB1[(DuckDB)]
        DB2[(Neo4j)]

        CDMApi --> CDMConn
        OntoApi --> OntoConn
        ConnApi --> SVC

        CDMConn --> ConnApi
        OntoConn --> ConnApi

        SVC --> DuckConn
        SVC --> Neo4jConn

        DuckConn --> DB1
        Neo4jConn --> DB2
    end

    style Facade fill:#e3f2fd
    style Connectors fill:#e8f5e9
```

### Side-by-Side Comparison

```mermaid
flowchart LR
    subgraph master["master"]
        direction TB
        M_CDM[CDMRepository] --> M_Adapter[DuckDBAdapter]
        M_Adapter --> M_DB[(DuckDB)]
    end

    subgraph connections["connections-api-v1"]
        direction TB
        C_API[DataPlatformApi] --> C_CDM[CDMApi]
        C_CDM --> C_Adapter[CDMConnectionAdapter]
        C_Adapter --> C_ConnAPI[ConnectionApi]
        C_ConnAPI --> C_SVC[ConnectionService]
        C_SVC --> C_DuckDB[(DuckDB)]
        C_SVC --> C_Neo4j[(Neo4j)]
    end

    master -.->|"evolves to"| connections
```

---

## File Differences

### New Directories in connections-api-v1

```mermaid
graph TD
    subgraph NewDirs["New Directories"]
        CONFIG[config/]
        TESTS[tests/]
        API[api/]
        CONN[connections/]
        CONN_BASED[adapters/connection_based/]
    end

    CONFIG --> |contains| YAML[connections.yaml]

    TESTS --> T_API[api/]
    TESTS --> T_CONN[connections/]

    API --> A_INT[internal.py]
    API --> A_CDM[cdm_api.py]
    API --> A_ONTO[ontology_api.py]
    API --> A_CONN[connection_api.py]

    CONN --> C_MOD[models.py]
    CONN --> C_REPO[repository.py]
    CONN --> C_BOOT[bootstrap.py]
    CONN --> C_CONNECTORS[connectors/]
    CONN --> C_SVC[services/]
```

### New Files Summary

| Path | Purpose |
|------|---------|
| `config/connections.yaml` | Bootstrap connection configuration |
| `api/__init__.py` | API package |
| `api/internal.py` | DataPlatformApi facade |
| `api/cdm_api.py` | CDM metadata operations |
| `api/ontology_api.py` | Ontology metadata operations |
| `api/connection_api.py` | Connection operations |
| `connections/__init__.py` | Connections package |
| `connections/models.py` | Connection, ConnectorType, Capability models |
| `connections/repository.py` | ConnectionRepository with bootstrap |
| `connections/bootstrap.py` | YAML config loader |
| `connections/connectors/base.py` | Abstract Connector |
| `connections/connectors/duckdb_connector.py` | DuckDB connector |
| `connections/connectors/neo4j_connector.py` | Neo4j connector |
| `connections/services/connection_service.py` | Connection business logic |
| `adapters/connection_based/__init__.py` | Connection-based adapters package |
| `adapters/connection_based/cdm_adapter.py` | CDM via ConnectionApi |
| `adapters/connection_based/ontology_adapter.py` | Ontology via ConnectionApi |
| `adapters/connection_based/connection_adapter.py` | User connections persistence |
| `examples/usage_example.py` | Complete usage example |
| `tests/**/*.py` | ~180 test files |

### Modified Files

| File | Change |
|------|--------|
| `adapters/protocols.py` | Added `ConnectionRepositoryAdapter` protocol |

---

## Feature Comparison

### Database Access

```mermaid
flowchart LR
    subgraph master_access["master: Direct Access"]
        M1[Code] --> M2[Repository] --> M3[Adapter] --> M4[(DuckDB)]
    end

    subgraph conn_access["connections-api-v1: Via Connections"]
        C1[Code] --> C2[API] --> C3[ConnectionApi] --> C4[Service] --> C5[Connector] --> C6[(Database)]
    end
```

| Feature | master | connections-api-v1 |
|---------|--------|-------------------|
| Access Pattern | Direct via singleton | Through ConnectionApi |
| Multiple DBs | No | Yes (per project) |
| Connection Pooling | No | Via connectors |
| Capability Control | N/A | Per-connection restrictions |

### CDM Operations

| Operation | master | connections-api-v1 |
|-----------|--------|-------------------|
| Get pack | `CDMRepository.get_pack()` | `api.cdm.get_pack()` |
| Storage | Direct DuckDB | Via system connection |
| API | Repository only | Full CDMApi |
| DDL Generation | In repository | Via CDMApi |

### Ontology Operations

| Operation | master | connections-api-v1 |
|-----------|--------|-------------------|
| Get types | `OntologyRepository` | `api.ontology.get_object_type()` |
| Actions | In repository | Full API with registration |
| Storage | Direct DuckDB | Via system connection |
| Query Generation | Generator module | Via OntologyApi |

### Connector Support

| Connector | master | connections-api-v1 |
|-----------|--------|-------------------|
| DuckDB | Direct access | Full connector with capabilities |
| Neo4j | Transformer only | Full connector with Cypher support |
| ODBC | No | Planned (interface ready) |

---

## API Differences

### master: No Unified API

```python
# Direct repository access
from geaidataserver.cdm.repository import CDMRepository
from geaidataserver.adapters.duckdb.cdm_repository import CDMDuckDBRepository
from geaidataserver.db.database import Database

db = Database.get_instance()
adapter = CDMDuckDBRepository(db.get_connection())
repo = CDMRepository(adapter)

pack = repo.get_pack("cross.retail", "1.0.0")
```

### connections-api-v1: Unified DataPlatformApi

```python
from geaidataserver.api.internal import DataPlatformApi

# One-liner initialization
api = DataPlatformApi.create_with_bootstrap()

# Clean API access
pack = api.cdm.get_pack("cross.retail", "1.0.0")
obj_type = api.ontology.get_object_type("Customer", "1.0.0")

# Connection operations
conn = api.connections.create(
    project_id="proj-1",
    connector_type="duckdb",
    name="analytics",
    config={"path": ":memory:"}
)

result = api.connections.execute_sql("proj-1", conn.id, "SELECT 1")
```

---

## Configuration Differences

### master: No Configuration

- Database path hardcoded or via singleton
- No environment variable support
- No bootstrap concept

### connections-api-v1: YAML Configuration

```yaml
# config/connections.yaml
bootstrap:
  system:
    id: "system"
    project_id: "__system__"
    connector_type: "duckdb"
    config:
      path: "${GEAI_SYSTEM_DB_PATH::memory:}"
    metadata:
      managed: true
```

Features:
- Environment variable expansion: `${VAR:default}`
- Multiple bootstrap connections
- Bootstrap protection (read-only, no delete)

---

## Test Coverage Comparison

### master

| Tests | Count |
|-------|-------|
| Unit Tests | 0 |
| Integration Tests | 0 |
| **Total** | **0** |

### connections-api-v1

```mermaid
pie title Test Distribution
    "Models" : 15
    "Repository" : 19
    "Service" : 21
    "DuckDB Connector" : 16
    "Neo4j Connector" : 14
    "Bootstrap" : 22
    "CDM API" : 18
    "Ontology API" : 20
    "Connection API" : 15
    "Internal API" : 16
```

| Test File | Tests |
|-----------|-------|
| `test_models.py` | 15 |
| `test_repository.py` | 19 |
| `test_connection_service.py` | 21 |
| `test_duckdb_connector.py` | 16 |
| `test_neo4j_connector.py` | 14 |
| `test_bootstrap.py` | 22 |
| `test_cdm_api.py` | 18 |
| `test_ontology_api.py` | 20 |
| `test_connection_api.py` | 15 |
| `test_internal.py` | 16 |
| **Total** | **~180** |

---

## Migration Guide: master → connections-api-v1

### Migration Flow

```mermaid
flowchart TD
    subgraph Step1["Step 1: Update Initialization"]
        OLD1["Database.get_instance()"]
        NEW1["DataPlatformApi.create_with_bootstrap()"]
        OLD1 --> NEW1
    end

    subgraph Step2["Step 2: Update CDM Operations"]
        OLD2["cdm_repo.get_pack()"]
        NEW2["api.cdm.get_pack()"]
        OLD2 --> NEW2
    end

    subgraph Step3["Step 3: Update Ontology Operations"]
        OLD3["onto_repo.get_object_type()"]
        NEW3["api.ontology.get_object_type()"]
        OLD3 --> NEW3
    end

    subgraph Step4["Step 4: Add Connection Operations"]
        NEW4["api.connections.create()"]
        NEW5["api.connections.execute_sql()"]
    end

    subgraph Step5["Step 5: Configure Bootstrap"]
        YAML["config/connections.yaml"]
    end

    Step1 --> Step2 --> Step3 --> Step4 --> Step5
```

### Step 1: Update Initialization

**Before (master):**
```python
from geaidataserver.db.database import Database
from geaidataserver.cdm.repository import CDMRepository
from geaidataserver.adapters.duckdb.cdm_repository import CDMDuckDBRepository

db = Database.get_instance()
adapter = CDMDuckDBRepository(db.get_connection())
cdm_repo = CDMRepository(adapter)
```

**After (connections-api-v1):**
```python
from geaidataserver.api.internal import DataPlatformApi

api = DataPlatformApi.create_with_bootstrap()
```

### Step 2: Update CDM Operations

**Before:**
```python
pack = cdm_repo.get_pack("cross.retail", "1.0.0")
entity = cdm_repo.get_entity("cross.retail.Customer")
```

**After:**
```python
pack = api.cdm.get_pack("cross.retail", "1.0.0")
entity = api.cdm.get_entity("cross.retail.Customer")
```

### Step 3: Update Ontology Operations

**Before:**
```python
from geaidataserver.ontology.repository import OntologyRepository

onto_repo = OntologyRepository(onto_adapter)
obj_type = onto_repo.get_object_type("Customer", "1.0.0")
```

**After:**
```python
obj_type = api.ontology.get_object_type("Customer", "1.0.0")
```

### Step 4: Add Connection Operations (New)

```python
# Create user connection
conn = api.connections.create(
    project_id="my-project",
    connector_type="duckdb",
    name="my-db",
    config={"path": "/data/my.db"}
)

# Execute queries
result = api.connections.execute_sql(
    project_id="my-project",
    connection_id=conn.id,
    sql="SELECT * FROM users"
)
```

### Step 5: Configure Bootstrap (Optional)

Create `config/connections.yaml`:
```yaml
bootstrap:
  system:
    id: "system"
    project_id: "__system__"
    connector_type: "duckdb"
    config:
      path: "${GEAI_SYSTEM_DB_PATH:/data/system.db}"
```

---

## Key Takeaways

### Why connections-api-v1?

```mermaid
mindmap
  root((connections-api-v1))
    Unified API
      Single entry point
      Clean interface
    Multi-Backend
      DuckDB
      Neo4j
      Future ODBC
    Project Isolation
      Per-project connections
      Capability control
    Bootstrap Safety
      Config files
      No DB cycle
    Testability
      ~180 tests
      Full coverage
    Maintainability
      Clean separation
      Protocol-based
```

### Breaking Changes

| Change | Impact |
|--------|--------|
| Direct database access discouraged | Update initialization code |
| Repository constructors may differ | Use `create_with_bootstrap()` |
| New initialization pattern | Single API entry point |

### Backward Compatibility

- Original adapters (`duckdb/`) still exist
- Can still use direct repository access (not recommended)
- CDM/Ontology models unchanged

---

## Files Changed Summary

```mermaid
pie title Lines Added by Component
    "Connection-Based Adapters" : 1143
    "API Layer" : 1200
    "Connections Module" : 1800
    "Tests" : 3300
    "Examples & Config" : 170
```

| Component | Lines Added |
|-----------|-------------|
| `server/config/connections.yaml` | 20 |
| `server/geaidataserver/adapters/connection_based/` | 1143 |
| `server/geaidataserver/adapters/protocols.py` | +76 |
| `server/geaidataserver/api/` | 1200 |
| `server/geaidataserver/connections/` | 1800 |
| `server/tests/` | 3300 |
| `server/examples/usage_example.py` | 150 |
| **Total** | **~7700** |
