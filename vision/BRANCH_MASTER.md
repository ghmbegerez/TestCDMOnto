# GEAI Data Platform - Branch: master

## Overview

The `master` branch contains the foundational implementation of the GEAI Data Platform, focusing on CDM (Common Data Model) and Ontology management with DuckDB storage adapters.

---

## Project Structure

```mermaid
graph TD
    subgraph TestCDMOnto
        subgraph client["client/"]
            C1[geaidataclient/]
            C2[client.py]
            C3[exceptions.py]
            C4[http.py]
            C5[data/cdm/]
            C6[data/ontology/]
        end

        subgraph data["data/"]
            D1[cdm/]
            D2[docs/]
            D3[objectModel/]
            D4[schemaDocuments/]
        end

        subgraph server["server/"]
            S1[doc/]
            S2[examples/]
            S3[geaidataserver/]
        end
    end
```

### Directory Details

| Directory | Description |
|-----------|-------------|
| `client/geaidataclient/` | Python Client Library |
| `client/geaidataclient/data/cdm/` | CDM client operations |
| `client/geaidataclient/data/ontology/` | Ontology client operations |
| `data/cdm/` | Microsoft Common Data Model files |
| `server/doc/` | API documentation PDFs |
| `server/geaidataserver/` | Main server package |
| `server/geaidataserver/adapters/` | Database adapters |
| `server/geaidataserver/cdm/` | CDM Module |
| `server/geaidataserver/ontology/` | Ontology Module |
| `server/geaidataserver/db/` | Database utilities |

---

## Core Modules

### 1. CDM Module (`server/geaidataserver/cdm/`)

The CDM (Common Data Model) module manages metadata about data entities and their relationships.

#### Key Components

**Models** (`internals/models.py`):
```python
@dataclass
class CDMField:
    name: str
    type: str
    nullable: bool = True
    primary_key: bool = False
    description: str | None = None

@dataclass
class CDMEntity:
    name: str
    ref: str
    fields: list[CDMField]
    version: str = "1.0.0"
    description: str | None = None
    extends: str | None = None

@dataclass
class CDMRelationship:
    name: str
    from_entity: str
    to_entity: str
    cardinality: str = "ONE_TO_MANY"

@dataclass
class CDMPack:
    name: str
    version: str
    entities: list[CDMEntity]
    relationships: list[CDMRelationship]
    description: str | None = None
```

**Repository** (`repository.py`):
- 3-level cache architecture: Memory (TTL) → Database → Files
- Loads CDM packs from various sources
- Generates DDL statements for entities

**File Reader** (`file_reader.py`):
- Parses Microsoft CDM JSON format
- Supports `*.cdm.json` manifest files
- Resolves entity references and inheritance

#### CDM Flow

```mermaid
flowchart LR
    subgraph Cache["3-Level Cache"]
        L1["Memory Cache<br/>(TTL: 300s)"]
        L2["DuckDB DB<br/>(Persistent)"]
        L3["CDM Files<br/>(*.cdm.json)"]
    end

    L1 -->|miss| L2
    L2 -->|miss| L3

    REQ[CDMRepository.get_pack] --> L1
    L3 -->|populate| L2
    L2 -->|populate| L1
```

---

### 2. Ontology Module (`server/geaidataserver/ontology/`)

The Ontology module defines semantic types and relationships for business objects.

#### Key Components

**Models** (`internals/models.py`):
```python
@dataclass
class ObjectType:
    ref: str                           # Unique reference (e.g., "Customer")
    version: str
    backed_by_cdm: str | None = None
    properties: dict[str, Any] = field(default_factory=dict)

@dataclass
class RelationshipType:
    ref: str
    version: str
    from_object: str                   # Source ObjectType ref
    to_object: str                     # Target ObjectType ref
    cardinality: str = "ONE_TO_MANY"
    derived_by: dict[str, Any] | None = None  # SQL derivation logic

@dataclass
class ActionContract:
    id: str
    ref: str
    version: str
    target_object: str                 # ObjectType this action applies to
    description: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    handler_ref: str | None = None     # Function handler reference
    project_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

@dataclass
class OntologyPack:
    name: str
    version: str
    object_types: list[ObjectType]
    relationship_types: list[RelationshipType]
    description: str | None = None
```

**Query Generator** (`internals/generator.py`):
- Generates SQL queries from relationship definitions
- Supports `derived_by` configurations for JOIN logic
- Produces traversal queries for graph-like navigation

---

### 3. Adapters (`server/geaidataserver/adapters/`)

#### Protocols (`protocols.py`)

Defines abstract interfaces for storage backends:

```python
@runtime_checkable
class CDMRepositoryAdapter(Protocol):
    def get_pack(self, name: str, version: str) -> CDMPack | None: ...
    def save_pack(self, pack: CDMPack) -> None: ...
    def list_packs(self) -> list[dict[str, Any]]: ...
    def pack_exists(self, name: str, version: str) -> bool: ...
    def delete_pack(self, name: str, version: str) -> bool: ...

@runtime_checkable
class OntologyRepositoryAdapter(Protocol):
    def get_pack(self, name: str, version: str) -> OntologyPack | None: ...
    def save_pack(self, pack: OntologyPack) -> None: ...
    def get_object_type(self, ref: str, version: str) -> ObjectType | None: ...
    def get_relationship_type(self, ref: str, version: str) -> RelationshipType | None: ...
    def traverse(...) -> TraversalResult: ...
    def save_action(self, action: ActionContract) -> None: ...
    def get_action(self, action_id: str) -> ActionContract | None: ...
```

#### DuckDB Implementation (`duckdb/`)

- **CDMDuckDBRepository**: Stores CDM packs in DuckDB tables
- **OntologyDuckDBRepository**: Stores Ontology definitions in DuckDB
- **ProjectDataAdapter**: Manages project-scoped data tables

---

### 4. Database Layer (`server/geaidataserver/db/`)

**Database Singleton** (`database.py`):
```python
class Database:
    _instance: "Database | None" = None

    @classmethod
    def get_instance(cls) -> "Database":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def get_connection(self) -> duckdb.DuckDBPyConnection:
        # Returns DuckDB connection
```

---

## Client Library (`client/geaidataclient/`)

Python client for consuming the Data Platform API.

### Usage Example
```python
from geaidataclient import DataPlatformClient

client = DataPlatformClient(base_url="http://localhost:8000")

# CDM operations
packs = client.cdm.list_packs()
entity = client.cdm.get_entity("cross.retail.Customer")

# Ontology operations
obj_type = client.ontology.get_object_type("Customer", "1.0.0")
```

---

## Data Files (`data/cdm/`)

Contains the Microsoft Common Data Model definitions:
- Schema documents in JSON format
- Entity definitions for various industries (retail, healthcare, etc.)
- Relationship definitions between entities

---

## Limitations in Master Branch

| Limitation | Description |
|------------|-------------|
| No Connections Module | Direct database access via singletons |
| No API Layer | Missing unified API facade |
| No Tests | Test infrastructure not implemented |
| Routers Incomplete | FastAPI routers are stubs |
| No Multi-Backend Support | Only DuckDB supported |

---

## How to Run

### Prerequisites
- Python 3.12+
- DuckDB
- Dependencies: `pip install duckdb pydantic`

### Basic Usage
```python
from geaidataserver.cdm.repository import CDMRepository
from geaidataserver.adapters.duckdb.cdm_repository import CDMDuckDBRepository
from geaidataserver.db.database import Database

# Get database connection
db = Database.get_instance()
conn = db.get_connection()

# Create repository
adapter = CDMDuckDBRepository(conn)
repo = CDMRepository(adapter)

# Load CDM pack
pack = repo.get_pack("cross.retail", "1.0.0")
```

---

## Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Client Library (geaidataclient)"]
        CDMClient[CDM Service Client]
        OntoClient[Ontology Service Client]
    end

    CDMClient -->|HTTP/REST| CDMRepo
    OntoClient -->|HTTP/REST| OntoRepo

    subgraph Server["Server (geaidataserver)"]
        subgraph Repositories
            CDMRepo[CDM Repository]
            OntoRepo[Ontology Repository]
        end

        subgraph Adapters
            CDMAdapter[DuckDB CDM Adapter]
            OntoAdapter[DuckDB Ontology Adapter]
        end

        CDMRepo --> CDMAdapter
        OntoRepo --> OntoAdapter

        CDMAdapter --> DB
        OntoAdapter --> DB

        DB[(DuckDB Database<br/>Singleton)]
    end
```

---

## Class Diagram

```mermaid
classDiagram
    class CDMPack {
        +str name
        +str version
        +list~CDMEntity~ entities
        +list~CDMRelationship~ relationships
        +str description
    }

    class CDMEntity {
        +str name
        +str ref
        +list~CDMField~ fields
        +str version
        +str description
        +str extends
    }

    class CDMField {
        +str name
        +str type
        +bool nullable
        +bool primary_key
        +str description
    }

    class OntologyPack {
        +str name
        +str version
        +list~ObjectType~ object_types
        +list~RelationshipType~ relationship_types
    }

    class ObjectType {
        +str ref
        +str version
        +str backed_by_cdm
        +dict properties
    }

    class RelationshipType {
        +str ref
        +str version
        +str from_object
        +str to_object
        +str cardinality
        +dict derived_by
    }

    CDMPack "1" *-- "many" CDMEntity
    CDMPack "1" *-- "many" CDMRelationship
    CDMEntity "1" *-- "many" CDMField
    OntologyPack "1" *-- "many" ObjectType
    OntologyPack "1" *-- "many" RelationshipType
```

---

## Key Files Summary

| File | Purpose |
|------|---------|
| `cdm/repository.py` | Main CDM repository with 3-level cache |
| `cdm/file_reader.py` | Parse Microsoft CDM JSON files |
| `cdm/internals/models.py` | CDMPack, CDMEntity, CDMField dataclasses |
| `ontology/repository.py` | Ontology pack and type management |
| `ontology/internals/models.py` | ObjectType, RelationshipType, ActionContract |
| `adapters/protocols.py` | Abstract interfaces for storage |
| `adapters/duckdb/*.py` | DuckDB storage implementations |
| `db/database.py` | DuckDB singleton connection |
