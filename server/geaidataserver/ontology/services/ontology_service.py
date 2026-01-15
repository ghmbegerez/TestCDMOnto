"""Ontology Service - binding layer for ontology operations.

This service binds Ontology definitions to data access:
- ObjectTypes and RelationshipTypes (generated from CDM)
- Graph traversal
- Action contracts and execution

Architecture:
    OntologyService uses adapters for all database operations:
    - OntologyRepository: Pack, type, and action definitions
    - ProjectDataAdapter: Project-scoped SQL execution for traversal
"""

import logging
from typing import Any
from uuid import uuid4

from geaidataserver.cdm.internals import TTLCache, VALID_PARAM_TYPES
from geaidataserver.ontology.internals import (
    ObjectType,
    RelationshipType,
    OntologyPack,
    ActionContract,
    ActionResult,
    TraversalResult,
)
from geaidataserver.ontology.internals.generator import generate_ontology_from_cdm
from geaidataserver.ontology.repository import OntologyRepository
from geaidataserver.adapters.protocols import ProjectDataAdapter

logger = logging.getLogger(__name__)


class OntologyService:
    """Service that binds Ontology definitions to data access.

    Usage:
        from geaidataserver.adapters.duckdb import OntologyDuckDBRepository, ProjectDataDuckDBAdapter
        from geaidataserver.ontology.repository import OntologyRepository

        conn = duckdb.connect("data.db")
        onto_adapter = OntologyDuckDBRepository(conn)
        project_adapter = ProjectDataDuckDBAdapter(conn)
        repository = OntologyRepository(adapter=onto_adapter)

        ontology = OntologyService(repository=repository, project_adapter=project_adapter)

        # Get object type
        obj_type = ontology.get_object_type("RetailBanking.ontology.Customer", "1.0")

        # Traverse relationships
        result = ontology.traverse("proj-123", "Customer", "cust-123", "HAS_ACCOUNT")

        # Register and execute actions
        action = ontology.register_action(...)
        result = ontology.execute_action(action_id, target_id, params)
    """

    def __init__(
        self,
        repository: OntologyRepository,
        project_adapter: ProjectDataAdapter,
        cache_ttl: int = 300,
    ):
        """Initialize service.

        Args:
            repository: OntologyRepository for definitions and actions
            project_adapter: ProjectDataAdapter for SQL execution
            cache_ttl: Cache TTL in seconds (default 5 minutes)
        """
        self._repository = repository
        self._project_adapter = project_adapter
        self._ontology_cache: TTLCache[OntologyPack] = TTLCache(ttl_seconds=cache_ttl)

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
            OntologyPack or None
        """
        return self._repository.get_pack(name, version)

    def install_pack(self, project_id: str, pack_name: str, version: str) -> dict[str, Any]:
        """Install ontology pack in project.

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
            ObjectType or None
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
            RelationshipType or None
        """
        return self._repository.get_relationship_type(ref, version)

    def list_relationship_types(self, pack_name: str, version: str) -> list[RelationshipType]:
        """List relationship types in a pack.

        Args:
            pack_name: Pack name
            version: Pack version

        Returns:
            List of RelationshipTypes
        """
        return self._repository.list_relationship_types(pack_name, version)

    # -------------------------------------------------------------------------
    # Traversal Operations
    # -------------------------------------------------------------------------

    def traverse(
        self,
        project_id: str,
        start_type: str,
        start_id: str,
        relationship: str,
        direction: str = "outgoing",
        depth: int = 1,
        limit: int = 100,
    ) -> TraversalResult:
        """Traverse ontology graph.

        Args:
            project_id: Project identifier
            start_type: Starting ObjectType
            start_id: Starting object ID
            relationship: Relationship to traverse
            direction: "outgoing" | "incoming" | "both"
            depth: Maximum traversal depth (1-5, default 1)
            limit: Max results per level

        Returns:
            TraversalResult with matching objects
        """
        # Validate and cap depth
        depth = max(1, min(depth, 5))

        # Validate direction
        if direction not in ("outgoing", "incoming", "both"):
            direction = "outgoing"

        # Find relationship type
        rel_type = self._find_relationship_type(relationship)

        if not rel_type:
            # If no relationship, try to query the start type directly
            return self._query_object_type(project_id, start_type, limit)

        # Execute recursive traversal
        return self._execute_recursive_traversal(
            project_id=project_id,
            rel_type=rel_type,
            start_ids=[start_id],
            direction=direction,
            remaining_depth=depth,
            limit=limit,
            visited=set(),
        )

    def _query_object_type(
        self,
        project_id: str,
        object_type: str,
        limit: int,
    ) -> TraversalResult:
        """Query objects of a specific type."""
        # Search for object type in packs
        for pack_info in self._repository.list_packs():
            pack = self._repository.get_pack(pack_info["name"], pack_info["version"])
            if pack:
                obj_type = pack.get_object_type(object_type)
                if obj_type and obj_type.table_name:
                    try:
                        query = f"SELECT * FROM {obj_type.table_name} LIMIT {limit}"
                        rows, _ = self._project_adapter.query(project_id, query)
                        return TraversalResult(objects=rows, total=len(rows))
                    except Exception:
                        pass

        return TraversalResult(objects=[], total=0)

    def _find_relationship_type(self, relationship: str) -> RelationshipType | None:
        """Find relationship type by name across all packs."""
        for pack_info in self._repository.list_packs():
            pack = self._repository.get_pack(pack_info["name"], pack_info["version"])
            if pack:
                rel_type = pack.get_relationship_type(relationship)
                if rel_type:
                    return rel_type
        return None

    def _execute_recursive_traversal(
        self,
        project_id: str,
        rel_type: RelationshipType,
        start_ids: list[str],
        direction: str,
        remaining_depth: int,
        limit: int,
        visited: set[str],
    ) -> TraversalResult:
        """Execute recursive traversal with depth control."""
        if remaining_depth <= 0 or not start_ids:
            return TraversalResult(objects=[], total=0)

        all_objects: list[dict[str, Any]] = []
        next_ids: list[str] = []

        for start_id in start_ids:
            if start_id in visited:
                continue
            visited.add(start_id)

            # Execute query based on direction
            rows = self._execute_direction_query(
                project_id, rel_type, start_id, direction, limit
            )

            for row in rows:
                if row not in all_objects:
                    all_objects.append(row)

                # Collect IDs for next level
                row_id = row.get("id")
                if row_id and row_id not in visited:
                    next_ids.append(row_id)

        # Recurse if there's more depth and IDs to traverse
        if remaining_depth > 1 and next_ids:
            deeper = self._execute_recursive_traversal(
                project_id=project_id,
                rel_type=rel_type,
                start_ids=next_ids[:limit],
                direction=direction,
                remaining_depth=remaining_depth - 1,
                limit=limit,
                visited=visited,
            )
            all_objects.extend(deeper.objects)

        return TraversalResult(
            objects=all_objects[:limit * remaining_depth],
            total=len(all_objects),
        )

    def _execute_direction_query(
        self,
        project_id: str,
        rel_type: RelationshipType,
        start_id: str,
        direction: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Execute traversal query for specified direction."""
        results: list[dict[str, Any]] = []

        if direction in ("outgoing", "both"):
            outgoing_results = self._execute_single_direction(
                project_id, rel_type, start_id, "outgoing", limit
            )
            results.extend(outgoing_results)

        if direction in ("incoming", "both"):
            incoming_results = self._execute_single_direction(
                project_id, rel_type, start_id, "incoming", limit
            )
            for row in incoming_results:
                if row not in results:
                    results.append(row)

        return results[:limit]

    def _execute_single_direction(
        self,
        project_id: str,
        rel_type: RelationshipType,
        start_id: str,
        direction: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Execute single direction traversal."""
        if not rel_type.derived_by:
            return []

        try:
            query = rel_type.derived_by.get("query", "")
            if not query:
                return []

            # For incoming direction, try to use inverse query if available
            if direction == "incoming":
                inverse_query = rel_type.derived_by.get("inverse_query", "")
                if inverse_query:
                    query = inverse_query
                else:
                    # Try to construct inverse from metadata
                    from_table = rel_type.derived_by.get("from_table")
                    to_table = rel_type.derived_by.get("to_table")
                    join_field = rel_type.derived_by.get("join_field")

                    if from_table and to_table and join_field:
                        query = f"""
                            SELECT f.* FROM {from_table} f
                            JOIN {to_table} t ON f.id = t.{join_field}
                            WHERE t.id = ?
                        """
                    else:
                        logger.debug(f"Cannot construct inverse query for {rel_type.ref}")
                        return []

            # Add limit if not present
            if "LIMIT" not in query.upper():
                query = f"{query} LIMIT {limit}"

            rows, _ = self._project_adapter.query(project_id, query, [start_id])
            return rows
        except Exception as e:
            logger.warning(f"Traversal query error for {rel_type.ref}: {e}")
            return []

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
        validate_target: bool = True,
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
            validate_target: Whether to validate target_object exists

        Returns:
            Registered ActionContract

        Raises:
            ValueError: If invalid target or invalid parameter types
        """
        # Validate action ref format
        if not ref or not isinstance(ref, str):
            raise ValueError(f"Invalid action ref: '{ref}'")

        # Validate target_object exists (optional but recommended)
        if validate_target:
            obj_type = self.get_object_type(target_object, version)
            if not obj_type:
                logger.warning(
                    f"Target object type '{target_object}' not found for action '{ref}'. "
                    "Action will be registered but may not work correctly."
                )

        # Validate parameter types
        for param_name, param_type in parameters.items():
            if not param_name or not isinstance(param_name, str):
                raise ValueError(f"Invalid parameter name: '{param_name}'")
            if param_type.lower() not in VALID_PARAM_TYPES:
                raise ValueError(
                    f"Invalid parameter type '{param_type}' for parameter '{param_name}'. "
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
        logger.info(f"Registered action '{ref}' v{version} for target '{target_object}'")

        return action

    def get_action(self, action_id: str) -> ActionContract | None:
        """Get action by ID.

        Args:
            action_id: Action identifier

        Returns:
            ActionContract or None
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

    def execute_action(
        self,
        action_id: str,
        target_id: str,
        parameters: dict[str, Any],
        validate_params: bool = True,
    ) -> ActionResult:
        """Execute an action.

        Args:
            action_id: Action identifier
            target_id: Target object ID
            parameters: Execution parameters
            validate_params: Whether to validate parameters

        Returns:
            ActionResult

        Raises:
            ValueError: If action not found
        """
        action = self.get_action(action_id)
        if not action:
            raise ValueError(f"Action {action_id} not found")

        # Validate parameters against action contract
        if validate_params:
            validation_errors = self._validate_action_parameters(action, parameters)
            if validation_errors:
                return ActionResult(
                    success=False,
                    error=f"Parameter validation failed: {'; '.join(validation_errors)}",
                )

        # Try to get result from action loader
        try:
            from geaidataserver.seed import get_action_loader
            loader = get_action_loader()
            result = loader.get_execution_result(
                action_ref=action.ref,
                target_id=target_id,
                parameters=parameters,
            )
            return ActionResult(
                success=result.get("success", True),
                result=result.get("result", {}),
                error=result.get("error"),
            )
        except Exception as e:
            logger.error(f"Action execution failed for {action.ref}: {e}")
            return ActionResult(
                success=False,
                error=str(e),
            )

    def _validate_action_parameters(
        self,
        action: ActionContract,
        parameters: dict[str, Any],
    ) -> list[str]:
        """Validate parameters against action contract."""
        errors: list[str] = []

        for param_name, param_type in action.parameters.items():
            if param_name not in parameters:
                errors.append(f"Missing required parameter: {param_name}")
                continue

            value = parameters[param_name]
            if not self._validate_param_value(value, param_type):
                errors.append(
                    f"Invalid type for '{param_name}': expected {param_type}, "
                    f"got {type(value).__name__}"
                )

        return errors

    def _validate_param_value(self, value: Any, expected_type: str) -> bool:
        """Validate parameter value against expected type."""
        type_checks = {
            "string": lambda v: isinstance(v, str),
            "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
            "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            "boolean": lambda v: isinstance(v, bool),
            "object": lambda v: isinstance(v, dict),
            "array": lambda v: isinstance(v, list),
        }
        check = type_checks.get(expected_type.lower(), lambda v: True)
        return check(value)

    # -------------------------------------------------------------------------
    # Cache Management
    # -------------------------------------------------------------------------

    def clear_cache(self) -> None:
        """Clear all caches."""
        self._ontology_cache.clear()
        self._repository.clear_cache()

    def invalidate_cache(self, pattern: str) -> int:
        """Invalidate cache entries matching pattern."""
        count = self._ontology_cache.invalidate(pattern)
        count += self._repository.invalidate_cache(pattern)
        return count
