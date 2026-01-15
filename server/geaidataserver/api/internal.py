"""Data Platform Internal API.

Main facade that provides access to all platform APIs:
- CDM: Metadata operations for Common Data Models
- Ontology: Metadata operations for Ontology
- Connections: Connection management and data operations

Architecture:
    The DataPlatformApi separates concerns:
    - cdm/ontology = METADATA (no database connections)
    - connections = DATA ACCESS (actual execution)

    This allows:
    - Multiple connections per project (DuckDB, Neo4j, ODBC)
    - Clean separation between schema definitions and data execution
    - Proper capability-based access control
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from geaidataserver.api.cdm_api import CDMApi
from geaidataserver.api.ontology_api import OntologyApi
from geaidataserver.api.connection_api import ConnectionApi
from geaidataserver.connections.services.connection_service import ConnectionService

if TYPE_CHECKING:
    from geaidataserver.cdm.repository import CDMRepository
    from geaidataserver.ontology.repository import OntologyRepository
    from geaidataserver.connections.repository import ConnectionRepository


class DataPlatformApi:
    """Internal API facade for the Data Platform.

    Provides unified access to:
    - CDMApi: CDM metadata (packs, entities, DDL generation)
    - OntologyApi: Ontology metadata (types, relationships, actions)
    - ConnectionApi: Data operations (queries, traversal, DDL execution)

    Usage:
        # Initialize with repositories
        api = DataPlatformApi(
            cdm_repository=cdm_repo,
            ontology_repository=onto_repo,
            connection_repository=conn_repo,
        )

        # Metadata operations (CDM)
        pack = api.cdm.get_pack("cross.retail", "1.0.0")
        ddl = api.cdm.generate_ddl(entity, schema="proj_123")

        # Metadata operations (Ontology)
        obj_type = api.ontology.get_object_type("Customer", "1.0.0")
        action = api.ontology.register_action(...)

        # Data operations (Connections)
        conn = api.connections.create(
            project_id="proj-1",
            connector_type="duckdb",
            name="lakehouse",
            config={"path": "/data/db"}
        )

        # Execute DDL
        api.connections.execute_ddl(
            project_id="proj-1",
            connection_id=conn.id,
            sql=ddl
        )

        # Execute queries
        result = api.connections.execute_sql(
            project_id="proj-1",
            connection_id=conn.id,
            sql="SELECT * FROM customer"
        )
    """

    def __init__(
        self,
        cdm_repository: "CDMRepository",
        ontology_repository: "OntologyRepository",
        connection_repository: "ConnectionRepository",
    ) -> None:
        """Initialize the Data Platform API.

        Args:
            cdm_repository: Repository for CDM metadata
            ontology_repository: Repository for Ontology metadata
            connection_repository: Repository for connection storage
        """
        # Create connection service and API
        conn_service = ConnectionService(connection_repository)

        # Initialize APIs
        self._cdm = CDMApi(cdm_repository)
        self._ontology = OntologyApi(ontology_repository)
        self._connections = ConnectionApi(conn_service)

    @property
    def cdm(self) -> CDMApi:
        """CDM metadata operations.

        Provides:
        - list_packs(), get_pack()
        - get_entity(), register_entity()
        - generate_ddl()

        Note: Does NOT execute data operations.
        """
        return self._cdm

    @property
    def ontology(self) -> OntologyApi:
        """Ontology metadata operations.

        Provides:
        - get_object_type(), get_relationship_type()
        - register_action(), get_action()
        - generate_traversal_query()

        Note: Does NOT execute traversals. Use connections for that.
        """
        return self._ontology

    @property
    def connections(self) -> ConnectionApi:
        """Connection and data operations.

        Provides:
        - Connection CRUD (create, get, list, delete)
        - Capability execution (execute_sql, execute_ddl, traverse)
        - Connection validation

        This is the only API that touches actual data.
        """
        return self._connections

    # -------------------------------------------------------------------------
    # High-Level Operations
    # -------------------------------------------------------------------------

    def provision_cdm_pack(
        self,
        project_id: str,
        connection_id: str,
        pack_name: str,
        version: str,
        schema: str | None = None,
    ) -> dict:
        """Provision CDM pack tables in a connection.

        This is a high-level operation that:
        1. Gets the CDM pack metadata
        2. Generates DDL for each entity
        3. Executes DDL via the connection

        Args:
            project_id: Project identifier
            connection_id: Connection to create tables in
            pack_name: CDM pack name
            version: Pack version
            schema: Optional schema name for tables

        Returns:
            Dict with results per entity
        """
        # Get DDL for all entities
        ddl_statements = self._cdm.generate_ddl_for_pack(pack_name, version, schema)

        results = {
            "pack": pack_name,
            "version": version,
            "tables_created": [],
            "tables_failed": [],
        }

        for table_name, ddl in ddl_statements:
            result = self._connections.execute_ddl(
                project_id=project_id,
                connection_id=connection_id,
                sql=ddl,
            )

            if result.success:
                results["tables_created"].append(table_name)
            else:
                results["tables_failed"].append({
                    "table": table_name,
                    "error": result.error,
                })

        return results

    # -------------------------------------------------------------------------
    # Lifecycle
    # -------------------------------------------------------------------------

    def close(self) -> None:
        """Close all resources."""
        self._connections.close_all()
