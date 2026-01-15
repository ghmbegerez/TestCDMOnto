"""Repository protocol definitions.

Abstract interfaces (Protocols) for data access operations.
These allow swapping database backends (DuckDB, PostgreSQL, Neo4J, etc.).
"""

from __future__ import annotations

from typing import Protocol, Any, runtime_checkable, TYPE_CHECKING

if TYPE_CHECKING:
    # Type-only imports to avoid circular dependencies
    from geaidataserver.cdm.internals.models import CDMPack
    from geaidataserver.ontology.internals.models import (
        OntologyPack,
        ObjectType,
        RelationshipType,
        ActionContract,
        TraversalResult,
    )


@runtime_checkable
class CDMRepositoryAdapter(Protocol):
    """Interface for CDM pack persistence.

    Implementations:
    - CDMDuckDBRepository: DuckDB storage
    - CDMPostgreSQLRepository: PostgreSQL storage (future)
    """

    def get_pack(self, name: str, version: str) -> CDMPack | None:
        """Get a CDM pack from storage.

        Args:
            name: Pack name (e.g., "cross.commercial")
            version: Pack version (e.g., "1.0.0")

        Returns:
            CDMPack if found, None otherwise
        """
        ...

    def save_pack(self, pack: CDMPack) -> None:
        """Save a CDM pack to storage.

        Args:
            pack: CDMPack to save
        """
        ...

    def list_packs(self) -> list[dict[str, Any]]:
        """List all stored CDM packs.

        Returns:
            List of pack info dicts with name, version, description
        """
        ...

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if a pack exists in storage.

        Args:
            name: Pack name
            version: Pack version

        Returns:
            True if pack exists
        """
        ...

    def delete_pack(self, name: str, version: str) -> bool:
        """Delete a pack from storage.

        Args:
            name: Pack name
            version: Pack version

        Returns:
            True if deleted
        """
        ...


@runtime_checkable
class OntologyRepositoryAdapter(Protocol):
    """Interface for Ontology persistence and graph queries.

    Implementations:
    - OntologyDuckDBRepository: SQL JOINs for traversal
    - OntologyNeo4JRepository: Native Cypher queries (future)
    """

    # -------------------------------------------------------------------------
    # Pack operations
    # -------------------------------------------------------------------------

    def get_pack(self, name: str, version: str) -> OntologyPack | None:
        """Get an ontology pack.

        Args:
            name: Pack name
            version: Pack version

        Returns:
            OntologyPack if found, None otherwise
        """
        ...

    def save_pack(self, pack: OntologyPack) -> None:
        """Save an ontology pack with all its types.

        Args:
            pack: OntologyPack to save
        """
        ...

    def list_packs(self) -> list[dict[str, Any]]:
        """List all ontology packs.

        Returns:
            List of pack info dicts
        """
        ...

    # -------------------------------------------------------------------------
    # Type operations
    # -------------------------------------------------------------------------

    def get_object_type(self, ref: str, version: str) -> ObjectType | None:
        """Get an ObjectType by reference.

        Args:
            ref: Type reference (e.g., "cross.ontology.Customer")
            version: Type version

        Returns:
            ObjectType if found, None otherwise
        """
        ...

    def get_relationship_type(self, ref: str, version: str) -> RelationshipType | None:
        """Get a RelationshipType by reference.

        Args:
            ref: Relationship reference
            version: Type version

        Returns:
            RelationshipType if found, None otherwise
        """
        ...

    # -------------------------------------------------------------------------
    # Graph traversal (key difference between DuckDB and Neo4J)
    # -------------------------------------------------------------------------

    def traverse(
        self,
        project_id: str,
        start_type: str,
        start_id: str,
        relationship: str,
        direction: str,
        limit: int,
    ) -> TraversalResult:
        """Traverse graph relationships.

        This is the main operation where backends differ:
        - DuckDB: Uses SQL JOINs with derived_by queries
        - Neo4J: Uses native Cypher traversal

        Args:
            project_id: Project identifier
            start_type: Starting object type
            start_id: Starting object ID
            relationship: Relationship type to traverse
            direction: "outgoing" or "incoming"
            limit: Maximum results

        Returns:
            TraversalResult with matched objects
        """
        ...

    # -------------------------------------------------------------------------
    # Action operations
    # -------------------------------------------------------------------------

    def save_action(self, action: ActionContract) -> None:
        """Save an action contract.

        Args:
            action: ActionContract to save
        """
        ...

    def get_action(self, action_id: str) -> ActionContract | None:
        """Get an action by ID.

        Args:
            action_id: Action identifier

        Returns:
            ActionContract if found, None otherwise
        """
        ...

    def list_actions(self, project_id: str | None = None) -> list[ActionContract]:
        """List action contracts.

        Args:
            project_id: Optional project filter

        Returns:
            List of ActionContract
        """
        ...


@runtime_checkable
class ProjectDataAdapter(Protocol):
    """Interface for project-scoped data operations.

    Used for executing SQL in project context (CDM data tables).
    """

    def get_schema_name(self, project_id: str) -> str:
        """Get schema name for a project.

        Args:
            project_id: Project identifier

        Returns:
            Schema name (e.g., "proj_abc123")
        """
        ...

    def execute(self, project_id: str, sql: str, params: list[Any] | None = None) -> None:
        """Execute SQL in project context.

        Args:
            project_id: Project identifier
            sql: SQL statement
            params: Query parameters
        """
        ...

    def query(
        self, project_id: str, sql: str, params: list[Any] | None = None
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Query data in project context.

        Args:
            project_id: Project identifier
            sql: SQL query
            params: Query parameters

        Returns:
            Tuple of (rows as dicts, column names)
        """
        ...

    def create_schema(self, project_id: str) -> str:
        """Create schema for a project.

        Args:
            project_id: Project identifier

        Returns:
            Created schema name
        """
        ...

    def execute_ddl(self, project_id: str, ddl: str) -> None:
        """Execute DDL statement in project schema.

        Args:
            project_id: Project identifier
            ddl: DDL statement
        """
        ...

    def table_exists(self, project_id: str, table_name: str) -> bool:
        """Check if table exists in project schema.

        Args:
            project_id: Project identifier
            table_name: Table name

        Returns:
            True if table exists
        """
        ...

    def create_entity_table(
        self, project_id: str, table_name: str, fields: list
    ) -> None:
        """Create entity table in project schema.

        Args:
            project_id: Project identifier
            table_name: Table name
            fields: Field definitions
        """
        ...

    def add_column(
        self, project_id: str, table_name: str, column_name: str, column_type: str
    ) -> bool:
        """Add column to table.

        Args:
            project_id: Project identifier
            table_name: Table name
            column_name: Column name
            column_type: Column type

        Returns:
            True if column added
        """
        ...


# -----------------------------------------------------------------------------
# Connection Repository Adapter (NEW)
# -----------------------------------------------------------------------------

if TYPE_CHECKING:
    from geaidataserver.connections.models import Connection


@runtime_checkable
class ConnectionRepositoryAdapter(Protocol):
    """Interface for Connection persistence.

    Manages CRUD operations for Connection entities.

    Implementations:
    - InMemoryConnectionAdapter: For testing
    - ConnectionDuckDBAdapter: DuckDB storage (future)
    """

    def save_connection(self, connection: "Connection") -> None:
        """Save a connection.

        Args:
            connection: Connection to save
        """
        ...

    def get_connection(self, project_id: str, connection_id: str) -> "Connection | None":
        """Get connection by ID.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            Connection if found, None otherwise
        """
        ...

    def get_connection_by_name(self, project_id: str, name: str) -> "Connection | None":
        """Get connection by name.

        Args:
            project_id: Project identifier
            name: Connection name

        Returns:
            Connection if found, None otherwise
        """
        ...

    def list_connections(self, project_id: str) -> "list[Connection]":
        """List all connections for a project.

        Args:
            project_id: Project identifier

        Returns:
            List of connections
        """
        ...

    def delete_connection(self, project_id: str, connection_id: str) -> bool:
        """Delete a connection.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            True if deleted, False if not found
        """
        ...

    def connection_exists(self, project_id: str, connection_id: str) -> bool:
        """Check if connection exists.

        Args:
            project_id: Project identifier
            connection_id: Connection identifier

        Returns:
            True if exists
        """
        ...
