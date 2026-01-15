"""CDM Service - binding layer for CDM operations.

This service binds CDM definitions to data access:
- Pack management (list, get, install)
- Entity management (get, resolve, register)
- Query execution

All pure transformations are delegated to the CDM module.

Architecture:
    CDMService uses adapters for all database operations:
    - CDMRepository: Pack and entity definitions
    - ProjectDataAdapter: Project-scoped SQL execution
    - Project: Domain object for elegant project operations
"""

from __future__ import annotations

import logging
import re
from typing import Any, TYPE_CHECKING

from geaidataserver.cdm.internals import (
    CDMField,
    CDMEntity,
    CDMPack,
    CDMQueryResult,
    InstallResult,
    generate_create_table,
    to_snake_case,
    apply_pagination,
    validate_cdm_type,
)
from geaidataserver.cdm.repository import CDMRepository
from geaidataserver.adapters.protocols import ProjectDataAdapter

if TYPE_CHECKING:
    from geaidataserver.project.models import Project

logger = logging.getLogger(__name__)

# Regex for valid schema names (lowercase alphanumeric + underscore)
_SCHEMA_NAME_PATTERN = re.compile(r'^[a-z][a-z0-9_]*$')


def _validate_schema_name(schema: str) -> bool:
    """Validate that schema name is safe for SQL."""
    return bool(_SCHEMA_NAME_PATTERN.match(schema))


class CDMService:
    """Service that binds CDM definitions to data access.

    Usage:
        from geaidataserver.adapters.duckdb import CDMDuckDBRepository, ProjectDataDuckDBAdapter
        from geaidataserver.cdm.repository import CDMRepository

        conn = duckdb.connect("data.db")
        cdm_adapter = CDMDuckDBRepository(conn)
        project_adapter = ProjectDataDuckDBAdapter(conn)
        repository = CDMRepository(adapter=cdm_adapter)

        cdm = CDMService(repository=repository, project_adapter=project_adapter)

        # List packs
        packs = cdm.list_packs()

        # Install pack
        result = cdm.install_pack("proj-123", "RetailBanking", "1.0")

        # Query
        result = cdm.query("proj-123", "SELECT * FROM customer")
    """

    def __init__(
        self,
        repository: CDMRepository,
        project_adapter: ProjectDataAdapter,
    ):
        """Initialize service.

        Args:
            repository: CDMRepository for pack/entity definitions
            project_adapter: ProjectDataAdapter for SQL execution
        """
        self._repository = repository
        self._project_adapter = project_adapter

    # -------------------------------------------------------------------------
    # Pack Operations
    # -------------------------------------------------------------------------

    def list_packs(self) -> list[dict[str, Any]]:
        """List available CDM packs.

        Returns:
            List of pack info dicts with id, name, version, description
        """
        return self._repository.list_packs()

    def get_pack(self, name: str, version: str) -> CDMPack | None:
        """Get a CDM pack.

        Args:
            name: Pack name
            version: Pack version

        Returns:
            CDMPack or None
        """
        return self._repository.get_pack(name, version)

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if pack exists."""
        return self._repository.pack_exists(name, version)

    def install_pack(
        self,
        project_id: str,
        pack_name: str,
        version: str,
    ) -> InstallResult:
        """Install a CDM pack in a project.

        Creates all entity tables in the project schema.

        Args:
            project_id: Project identifier
            pack_name: Pack name
            version: Pack version

        Returns:
            InstallResult with created tables, skipped tables, and errors

        Raises:
            ValueError: If pack not found
        """
        # Get pack
        pack = self._repository.get_pack(pack_name, version)
        if not pack:
            raise ValueError(f"Pack {pack_name}@{version} not found")

        # Get schema name
        schema = self._project_adapter.get_schema_name(project_id)

        # Validate schema name for SQL safety
        if not _validate_schema_name(schema):
            raise ValueError(f"Invalid schema name: {schema}")

        # Ensure schema exists
        self._project_adapter.create_schema(project_id)

        tables_created = []
        tables_skipped = []
        errors = []

        for entity in pack.entities:
            # Resolve all fields (including inherited)
            all_fields = self._repository.resolve_entity_fields(entity.ref)
            if not all_fields:
                all_fields = entity.fields

            # Generate DDL using CDM transformer
            ddl = generate_create_table(schema, entity.table_name, all_fields)

            try:
                self._project_adapter.execute_ddl(project_id, ddl)
                tables_created.append(entity.table_name)
                logger.debug(f"Created table {entity.table_name} in {schema}")
            except Exception as e:
                error_msg = str(e).lower()
                if "already exists" in error_msg or "duplicate" in error_msg:
                    tables_skipped.append(entity.table_name)
                    logger.debug(f"Table {entity.table_name} already exists, skipping")
                else:
                    errors.append((entity.table_name, str(e)))
                    logger.error(f"Failed to create table {entity.table_name}: {e}")

        if errors:
            logger.warning(
                f"Pack {pack_name}@{version} installed with {len(errors)} errors"
            )

        return InstallResult(
            pack=pack_name,
            version=version,
            project_id=project_id,
            tables_created=tables_created,
            tables_skipped=tables_skipped,
            errors=errors,
        )

    # -------------------------------------------------------------------------
    # Entity Operations
    # -------------------------------------------------------------------------

    def get_entity(self, ref: str, version: str | None = None) -> CDMEntity | None:
        """Get entity by reference.

        Args:
            ref: Entity reference (e.g., RetailBanking.Contact)
            version: Optional version

        Returns:
            CDMEntity or None
        """
        return self._repository.get_entity(ref, version)

    def entity_exists(self, ref: str, version: str | None = None) -> bool:
        """Check if entity exists."""
        return self._repository.entity_exists(ref, version)

    def resolve_fields(self, ref: str) -> list[CDMField]:
        """Resolve all fields for entity including inherited.

        Args:
            ref: Entity reference

        Returns:
            List of fields
        """
        return self._repository.resolve_entity_fields(ref)

    def register_entity(
        self,
        project_id: str,
        ref: str,
        schema: dict[str, Any],
        extends: str | None = None,
        version: str = "1.0.0",
    ) -> CDMEntity:
        """Register a custom entity.

        Args:
            project_id: Project identifier
            ref: Entity reference (must contain at least one dot)
            schema: Schema definition with properties
            extends: Parent entity reference
            version: Entity version

        Returns:
            Registered CDMEntity

        Raises:
            ValueError: If invalid ref or invalid field types
        """
        # Validate entity ref format
        if not ref or "." not in ref:
            raise ValueError(
                f"Invalid entity ref: '{ref}'. Must contain namespace (e.g., 'myproject.Customer')"
            )

        # Extract entity name from ref
        entity_name = ref.rsplit(".", 1)[-1]
        if not entity_name:
            raise ValueError(f"Entity name cannot be empty in ref: '{ref}'")

        # Convert schema to fields with validation
        fields = []
        properties = schema.get("properties", {})

        if not properties:
            logger.warning(f"Entity {ref} has no properties defined")

        for name, prop in properties.items():
            if not name or not isinstance(name, str):
                raise ValueError(f"Invalid property name: '{name}'")

            field_type = prop.get("type", "string")

            # Validate field type
            if not validate_cdm_type(field_type):
                raise ValueError(
                    f"Unknown field type '{field_type}' for property '{name}'. "
                    f"Valid types: string, integer, decimal, boolean, datetime, etc."
                )

            fields.append(CDMField(
                name=name,
                type=field_type,
                nullable=prop.get("nullable", True),
                primary_key=prop.get("primary_key", False),
            ))

        table_name = to_snake_case(entity_name)

        logger.info(f"Registered entity {ref} (table: {table_name}) in project {project_id}")

        return CDMEntity(
            name=entity_name,
            ref=ref,
            fields=fields,
            extends=extends,
            version=version,
        )

    # -------------------------------------------------------------------------
    # Schema Generation
    # -------------------------------------------------------------------------

    def generate_ddl(self, entity: CDMEntity, schema: str | None = None) -> str:
        """Generate CREATE TABLE DDL for entity.

        Args:
            entity: CDM entity
            schema: Optional schema name

        Returns:
            SQL DDL statement
        """
        fields = self._repository.resolve_entity_fields(entity.ref)
        if not fields:
            fields = entity.fields

        return generate_create_table(schema, entity.table_name, fields)

    # -------------------------------------------------------------------------
    # Query Execution
    # -------------------------------------------------------------------------

    def query(
        self,
        project_id: str,
        sql: str,
        params: list[Any] | None = None,
        limit: int = 1000,
        offset: int = 0,
    ) -> CDMQueryResult:
        """Execute SQL query in project context.

        Args:
            project_id: Project identifier
            sql: SQL query
            params: Query parameters
            limit: Max rows
            offset: Row offset

        Returns:
            CDMQueryResult
        """
        # Apply limit/offset using CDM transformer
        sql = apply_pagination(sql, limit, offset)

        rows, columns = self._project_adapter.query(project_id, sql, params)

        return CDMQueryResult(
            rows=rows,
            columns=columns,
            row_count=len(rows),
            has_more=len(rows) == min(limit, 10000),
            limit=limit,
            offset=offset,
        )

    def execute(
        self,
        project_id: str,
        sql: str,
        params: list[Any] | None = None,
    ) -> None:
        """Execute SQL statement in project context.

        Args:
            project_id: Project identifier
            sql: SQL statement
            params: Statement parameters
        """
        self._project_adapter.execute(project_id, sql, params)

    # -------------------------------------------------------------------------
    # Cache Management
    # -------------------------------------------------------------------------

    def clear_cache(self) -> None:
        """Clear repository cache."""
        self._repository.clear_cache()

    def invalidate_cache(self, pattern: str) -> int:
        """Invalidate cache entries matching pattern."""
        return self._repository.invalidate_cache(pattern)
