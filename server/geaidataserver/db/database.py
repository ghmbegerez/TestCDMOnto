"""Database - DuckDB connection manager.

This module handles:
- DuckDB connection management (singleton)
- Schema initialization for CDM and Ontology tables

For all operations, use the adapters:
- CDMDuckDBRepository: CDM pack definitions
- OntologyDuckDBRepository: Ontology pack definitions
- ProjectDataDuckDBAdapter: Project-scoped data operations
- ProjectDuckDBRepository: Project entity CRUD

For project operations, use ProjectService:
    from geaidataserver.project import ProjectService
"""

from pathlib import Path

import duckdb

SCHEMA = "geai_dp"


class Database:
    """DuckDB connection manager.

    This is a singleton that manages the DuckDB connection.
    For data operations, use the adapters instead.

    Usage:
        # Get connection for adapters
        db = Database()
        conn = db.connection

        # Create adapters
        from geaidataserver.adapters.duckdb import (
            CDMDuckDBRepository,
            OntologyDuckDBRepository,
            ProjectDataDuckDBAdapter,
            ProjectDuckDBRepository,
        )

        cdm_adapter = CDMDuckDBRepository(conn)
        onto_adapter = OntologyDuckDBRepository(conn)
        project_data_adapter = ProjectDataDuckDBAdapter(conn)
        project_repo_adapter = ProjectDuckDBRepository(conn)
    """

    _instance: "Database | None" = None

    def __new__(cls, path: str = ":memory:") -> "Database":
        if cls._instance is None:
            instance = super().__new__(cls)
            instance._initialized = False
            cls._instance = instance
        return cls._instance

    def __init__(self, path: str = ":memory:"):
        if self._initialized:
            return

        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = duckdb.connect(path)
        self._init_schema()
        self._initialized = True

    @property
    def connection(self) -> duckdb.DuckDBPyConnection:
        """Get the DuckDB connection for use with adapters."""
        return self._conn

    def _init_schema(self) -> None:
        """Create platform schema and tables.

        Note: Projects table is now managed by ProjectDuckDBRepository.
        """
        self._conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

        # CDM Pack definitions (for adapters)
        self._conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.cdm_pack_definitions (
                id VARCHAR PRIMARY KEY,
                pack_name VARCHAR NOT NULL,
                pack_version VARCHAR NOT NULL,
                description VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                definition JSON,
                UNIQUE(pack_name, pack_version)
            )
        """)

        # Ontology Pack definitions (for adapters)
        self._conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.ontology_pack_definitions (
                id VARCHAR PRIMARY KEY,
                pack_name VARCHAR NOT NULL,
                pack_version VARCHAR NOT NULL,
                description VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(pack_name, pack_version)
            )
        """)

        # Ontology Object Types (for adapters)
        self._conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.ontology_object_types (
                id VARCHAR PRIMARY KEY,
                pack_name VARCHAR NOT NULL,
                pack_version VARCHAR NOT NULL,
                type_name VARCHAR NOT NULL,
                type_ref VARCHAR NOT NULL,
                extends VARCHAR,
                properties JSON NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(pack_name, pack_version, type_name)
            )
        """)

        # Ontology Relationship Types (for adapters)
        self._conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.ontology_relationship_types (
                id VARCHAR PRIMARY KEY,
                pack_name VARCHAR NOT NULL,
                pack_version VARCHAR NOT NULL,
                type_name VARCHAR NOT NULL,
                type_ref VARCHAR NOT NULL,
                from_type VARCHAR NOT NULL,
                to_type VARCHAR NOT NULL,
                properties JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(pack_name, pack_version, type_name)
            )
        """)

        # Ontology Actions (for adapters)
        self._conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.ontology_actions (
                id VARCHAR PRIMARY KEY,
                project_id VARCHAR NOT NULL,
                action_ref VARCHAR NOT NULL,
                action_version VARCHAR NOT NULL,
                target_object VARCHAR NOT NULL,
                description VARCHAR,
                parameters JSON,
                handler_ref VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(project_id, action_ref)
            )
        """)

    # -------------------------------------------------------------------------
    # Lifecycle
    # -------------------------------------------------------------------------

    def close(self) -> None:
        """Close database connection."""
        if self._conn:
            self._conn.close()
        Database._instance = None
        self._initialized = False

    @classmethod
    def reset(cls) -> None:
        """Reset singleton (for testing)."""
        if cls._instance:
            cls._instance.close()
        cls._instance = None


def get_db() -> Database:
    """Get database instance."""
    return Database()
