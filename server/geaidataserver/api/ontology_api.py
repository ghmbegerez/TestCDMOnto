"""Ontology API - Metadata operations only.

This API handles Ontology metadata:
- ObjectType and RelationshipType definitions
- Action contract registration
- Traversal query generation

IMPORTANT: This API does NOT execute traversals directly.
Traversal execution goes through ConnectionApi.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from geaidataserver.ontology.repository import OntologyRepository
from geaidataserver.ontology.internals import (
    OntologyPack,
    ObjectType,
    RelationshipType,
    ActionContract,
)
from geaidataserver.cdm.internals import VALID_PARAM_TYPES

logger = logging.getLogger(__name__)


class OntologyApi:
    """API for Ontology metadata operations.

    This is a metadata-only API. It provides:
    - ObjectType and RelationshipType retrieval
    - Action contract registration
    - Traversal query generation

    For actual traversal execution, use ConnectionApi.

    Usage:
        ontology = OntologyApi(repository)

        # Get object type
        obj_type = ontology.get_object_type("cross.retail.Customer", "1.0.0")

        # Get relationship type
        rel_type = ontology.get_relationship_type("CustomerPlacedOrder", "1.0.0")

        # Register action
        action = ontology.register_action(...)
    """

    def __init__(self, repository: OntologyRepository) -> None:
        """Initialize Ontology API.

        Args:
            repository: OntologyRepository for metadata access
        """
        self._repository = repository

    # -------------------------------------------------------------------------
    # Pack Operations
    # -------------------------------------------------------------------------

    def list_packs(self) -> list[dict[str, Any]]:
        """List available ontology packs.

        Returns:
            List of pack info dicts
        """
        return self._repository.list_packs()

    def get_pack(self, name: str, version: str) -> OntologyPack | None:
        """Get ontology pack.

        Args:
            name: Pack name
            version: Pack version

        Returns:
            OntologyPack if found, None otherwise
        """
        return self._repository.get_pack(name, version)

    def install_pack(
        self,
        project_id: str,
        pack_name: str,
        version: str,
    ) -> dict[str, Any]:
        """Pin an ontology pack version to a project.

        Args:
            project_id: Project identifier
            pack_name: Pack name
            version: Pack version

        Returns:
            Installation result

        Raises:
            ValueError: If pack not found
        """
        pack = self._repository.get_pack(pack_name, version)
        if not pack:
            raise ValueError(f"Pack {pack_name}@{version} not found")

        # Save pack (idempotent)
        self._repository.save_pack(pack)

        return {
            "pack": pack_name,
            "version": version,
            "project_id": project_id,
            "status": "installed",
            "object_types": pack.object_type_refs,
            "relationship_types": pack.relationship_type_refs,
        }

    # -------------------------------------------------------------------------
    # ObjectType Operations
    # -------------------------------------------------------------------------

    def get_object_type(self, ref: str, version: str) -> ObjectType | None:
        """Get object type by reference.

        Args:
            ref: ObjectType reference
            version: Version

        Returns:
            ObjectType if found, None otherwise
        """
        return self._repository.get_object_type(ref, version)

    def list_object_types(self, pack_name: str, version: str) -> list[ObjectType]:
        """List object types in a pack.

        Args:
            pack_name: Pack name
            version: Pack version

        Returns:
            List of ObjectTypes
        """
        return self._repository.list_object_types(pack_name, version)

    # -------------------------------------------------------------------------
    # RelationshipType Operations
    # -------------------------------------------------------------------------

    def get_relationship_type(self, ref: str, version: str) -> RelationshipType | None:
        """Get relationship type by reference.

        Args:
            ref: RelationshipType reference
            version: Version

        Returns:
            RelationshipType if found, None otherwise
        """
        return self._repository.get_relationship_type(ref, version)

    def list_relationship_types(
        self,
        pack_name: str,
        version: str,
    ) -> list[RelationshipType]:
        """List relationship types in a pack.

        Args:
            pack_name: Pack name
            version: Pack version

        Returns:
            List of RelationshipTypes
        """
        return self._repository.list_relationship_types(pack_name, version)

    # -------------------------------------------------------------------------
    # Traversal Query Generation
    # -------------------------------------------------------------------------

    def generate_traversal_query(
        self,
        relationship_ref: str,
        version: str,
        direction: str = "outgoing",
    ) -> dict[str, Any] | None:
        """Generate traversal query for a relationship.

        This returns the query metadata to be executed via ConnectionApi.

        Args:
            relationship_ref: Relationship type reference
            version: Version
            direction: "outgoing", "incoming", or "both"

        Returns:
            Dict with query info, or None if relationship not found
        """
        rel_type = self._repository.get_relationship_type(relationship_ref, version)
        if not rel_type:
            return None

        derived_by = rel_type.derived_by or {}
        query = derived_by.get("query", "")

        if direction == "incoming":
            query = derived_by.get("inverse_query", query)

        return {
            "relationship": relationship_ref,
            "direction": direction,
            "from_type": rel_type.from_object,
            "to_type": rel_type.to_object,
            "query": query,
            "derivation_type": derived_by.get("type", "KEY_MATCH"),
        }

    # -------------------------------------------------------------------------
    # Action Operations
    # -------------------------------------------------------------------------

    def register_action(
        self,
        ref: str,
        version: str,
        target_object: str,
        description: str,
        parameters: dict[str, str],
        handler_ref: str,
        project_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ActionContract:
        """Register an action contract.

        Args:
            ref: Action reference
            version: Action version
            target_object: Target ObjectType
            description: Action description
            parameters: Parameter definitions {name: type}
            handler_ref: Handler reference
            project_id: Optional project scope
            metadata: Additional metadata

        Returns:
            Registered ActionContract

        Raises:
            ValueError: If invalid parameters
        """
        if not ref or not isinstance(ref, str):
            raise ValueError(f"Invalid action ref: '{ref}'")

        # Validate parameter types
        for param_name, param_type in parameters.items():
            if not param_name or not isinstance(param_name, str):
                raise ValueError(f"Invalid parameter name: '{param_name}'")
            if param_type.lower() not in VALID_PARAM_TYPES:
                raise ValueError(
                    f"Invalid parameter type '{param_type}' for '{param_name}'. "
                    f"Valid types: {', '.join(sorted(VALID_PARAM_TYPES))}"
                )

        action = ActionContract(
            id=str(uuid4()),
            ref=ref,
            version=version,
            target_object=target_object,
            description=description,
            parameters=parameters,
            handler_ref=handler_ref,
            project_id=project_id,
            metadata=metadata or {},
        )

        self._repository.save_action(action)
        logger.info(f"Registered action '{ref}' v{version}")

        return action

    def get_action(self, action_id: str) -> ActionContract | None:
        """Get action by ID.

        Args:
            action_id: Action identifier

        Returns:
            ActionContract if found, None otherwise
        """
        return self._repository.get_action(action_id)

    def list_actions(self, project_id: str | None = None) -> list[ActionContract]:
        """List action contracts.

        Args:
            project_id: Optional project filter

        Returns:
            List of ActionContract
        """
        return self._repository.list_actions(project_id)

    # -------------------------------------------------------------------------
    # Cache Management
    # -------------------------------------------------------------------------

    def clear_cache(self) -> None:
        """Clear repository cache."""
        self._repository.clear_cache()

    def invalidate_cache(self, pattern: str) -> int:
        """Invalidate cache entries matching pattern."""
        return self._repository.invalidate_cache(pattern)
