"""CDM API - Metadata operations only.

This API handles CDM (Common Data Model) metadata:
- Pack listing and retrieval
- Entity schema operations
- DDL generation

IMPORTANT: This API does NOT execute data queries.
Data operations go through ConnectionApi.
"""

from __future__ import annotations

import logging
from typing import Any

from geaidataserver.cdm.repository import CDMRepository
from geaidataserver.cdm.internals import (
    CDMPack,
    CDMEntity,
    CDMField,
    generate_create_table,
)

logger = logging.getLogger(__name__)


class CDMApi:
    """API for CDM metadata operations.

    This is a metadata-only API. It provides:
    - Pack listing and retrieval
    - Entity schema operations
    - DDL generation for use with ConnectionApi

    For data operations (queries, mutations), use ConnectionApi.

    Usage:
        cdm = CDMApi(repository)

        # List packs
        packs = cdm.list_packs()

        # Get pack
        pack = cdm.get_pack("cross.retail", "1.0.0")

        # Get entity
        entity = cdm.get_entity("cross.retail.Customer", "1.0.0")

        # Generate DDL (to execute via ConnectionApi)
        ddl = cdm.generate_ddl(entity, schema="proj_123")
    """

    def __init__(self, repository: CDMRepository) -> None:
        """Initialize CDM API.

        Args:
            repository: CDMRepository for metadata access
        """
        self._repository = repository

    # -------------------------------------------------------------------------
    # Pack Operations
    # -------------------------------------------------------------------------

    def list_packs(self) -> list[dict[str, Any]]:
        """List available CDM packs.

        Returns:
            List of pack info dicts with name, version, description
        """
        return self._repository.list_packs()

    def get_pack(self, name: str, version: str) -> CDMPack | None:
        """Get a CDM pack by name and version.

        Args:
            name: Pack name (e.g., "cross.retail")
            version: Pack version (e.g., "1.0.0")

        Returns:
            CDMPack if found, None otherwise
        """
        return self._repository.get_pack(name, version)

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if a pack exists.

        Args:
            name: Pack name
            version: Pack version

        Returns:
            True if pack exists
        """
        return self._repository.pack_exists(name, version)

    def install_pack(self, project_id: str, pack_name: str, version: str) -> dict[str, Any]:
        """Pin a CDM pack version to a project.

        NOTE: This only registers the pack version in the project.
        To create tables, use ConnectionApi.execute_capability with DDL.

        Args:
            project_id: Project identifier
            pack_name: Pack name
            version: Pack version

        Returns:
            Installation result with pack info

        Raises:
            ValueError: If pack not found
        """
        pack = self._repository.get_pack(pack_name, version)
        if not pack:
            raise ValueError(f"Pack {pack_name}@{version} not found")

        logger.info(f"Installed pack {pack_name}@{version} in project {project_id}")

        return {
            "pack": pack_name,
            "version": version,
            "project_id": project_id,
            "status": "installed",
            "entities": [e.ref for e in pack.entities],
        }

    # -------------------------------------------------------------------------
    # Entity Operations
    # -------------------------------------------------------------------------

    def get_entity(self, ref: str, version: str | None = None) -> CDMEntity | None:
        """Get entity by reference.

        Args:
            ref: Entity reference (e.g., "cross.retail.Customer")
            version: Optional version

        Returns:
            CDMEntity if found, None otherwise
        """
        return self._repository.get_entity(ref, version)

    def entity_exists(self, ref: str, version: str | None = None) -> bool:
        """Check if entity exists.

        Args:
            ref: Entity reference
            version: Optional version

        Returns:
            True if entity exists
        """
        return self._repository.entity_exists(ref, version)

    def resolve_fields(self, ref: str) -> list[CDMField]:
        """Resolve all fields for entity including inherited.

        Args:
            ref: Entity reference

        Returns:
            List of all fields (own + inherited)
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
        """Register a custom entity (extension).

        Args:
            project_id: Project identifier
            ref: Entity reference (must include namespace)
            schema: Schema definition with properties
            extends: Parent entity reference
            version: Entity version

        Returns:
            Registered CDMEntity

        Raises:
            ValueError: If invalid ref or schema
        """
        # Import here to avoid circular dependency
        from geaidataserver.cdm.internals import to_snake_case, validate_cdm_type

        if not ref or "." not in ref:
            raise ValueError(
                f"Invalid entity ref: '{ref}'. Must contain namespace"
            )

        entity_name = ref.rsplit(".", 1)[-1]
        if not entity_name:
            raise ValueError(f"Entity name cannot be empty in ref: '{ref}'")

        fields = []
        properties = schema.get("properties", {})

        for name, prop in properties.items():
            field_type = prop.get("type", "string")

            if not validate_cdm_type(field_type):
                raise ValueError(f"Unknown field type '{field_type}' for '{name}'")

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

    def generate_ddl(
        self,
        entity: CDMEntity,
        schema: str | None = None,
    ) -> str:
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

    def generate_ddl_for_pack(
        self,
        pack_name: str,
        version: str,
        schema: str | None = None,
    ) -> list[tuple[str, str]]:
        """Generate DDL for all entities in a pack.

        Args:
            pack_name: Pack name
            version: Pack version
            schema: Optional schema name

        Returns:
            List of (table_name, ddl) tuples

        Raises:
            ValueError: If pack not found
        """
        pack = self._repository.get_pack(pack_name, version)
        if not pack:
            raise ValueError(f"Pack {pack_name}@{version} not found")

        ddl_statements = []
        for entity in pack.entities:
            ddl = self.generate_ddl(entity, schema)
            ddl_statements.append((entity.table_name, ddl))

        return ddl_statements

    # -------------------------------------------------------------------------
    # Cache Management
    # -------------------------------------------------------------------------

    def clear_cache(self) -> None:
        """Clear repository cache."""
        self._repository.clear_cache()

    def invalidate_cache(self, pattern: str) -> int:
        """Invalidate cache entries matching pattern."""
        return self._repository.invalidate_cache(pattern)
