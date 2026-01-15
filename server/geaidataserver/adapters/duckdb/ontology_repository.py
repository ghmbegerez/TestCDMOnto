"""DuckDB adapter for Ontology operations."""

import hashlib
import json
from uuid import uuid4
from datetime import datetime, timezone
from typing import Any

import duckdb

from geaidataserver.ontology.internals.models import (
    OntologyPack,
    ObjectType,
    RelationshipType,
    ActionContract,
    TraversalResult,
)


def _parse_json(value: Any) -> Any:
    """Parse JSON value from DuckDB."""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value
    return value


class OntologyDuckDBRepository:
    """DuckDB implementation of OntologyRepositoryAdapter.

    Uses SQL JOINs for graph traversal (via derived_by queries).
    """

    def __init__(self, connection: duckdb.DuckDBPyConnection, schema: str = "geai_dp"):
        """Initialize adapter.

        Args:
            connection: DuckDB connection
            schema: Schema name (default: geai_dp)
        """
        self._conn = connection
        self._schema = schema

    # -------------------------------------------------------------------------
    # Pack operations
    # -------------------------------------------------------------------------

    def get_pack(self, name: str, version: str) -> OntologyPack | None:
        """Get an ontology pack."""
        # Check if pack definition exists
        result = self._conn.execute(f"""
            SELECT pack_name, pack_version, description
            FROM {self._schema}.ontology_pack_definitions
            WHERE pack_name = ? AND pack_version = ?
        """, [name, version]).fetchone()

        if not result:
            return None

        # Get object types for this pack
        object_types = self._get_object_types_for_pack(name, version)

        # Get relationship types for this pack
        relationship_types = self._get_relationship_types_for_pack(name, version)

        return OntologyPack(
            name=result[0],
            version=result[1],
            description=result[2],
            object_types=object_types,
            relationship_types=relationship_types,
        )

    def save_pack(self, pack: OntologyPack) -> None:
        """Save an ontology pack with all its types."""
        pack_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()

        # Save pack definition
        self._conn.execute(f"""
            INSERT INTO {self._schema}.ontology_pack_definitions
            (id, pack_name, pack_version, description, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (pack_name, pack_version) DO UPDATE SET
                description = EXCLUDED.description
        """, [pack_id, pack.name, pack.version, pack.description, now])

        # Save object types
        for obj_type in pack.object_types:
            self._save_object_type(pack.name, pack.version, obj_type)

        # Save relationship types
        for rel_type in pack.relationship_types:
            self._save_relationship_type(pack.name, pack.version, rel_type)

    def list_packs(self) -> list[dict[str, Any]]:
        """List all ontology packs."""
        results = self._conn.execute(f"""
            SELECT pack_name, pack_version, description
            FROM {self._schema}.ontology_pack_definitions
            ORDER BY pack_name, pack_version
        """).fetchall()

        packs = []
        for r in results:
            # Get object type refs for this pack
            obj_types = self._conn.execute(f"""
                SELECT type_ref FROM {self._schema}.ontology_object_types
                WHERE pack_name = ? AND pack_version = ?
            """, [r[0], r[1]]).fetchall()

            # Get relationship type refs for this pack
            rel_types = self._conn.execute(f"""
                SELECT type_ref FROM {self._schema}.ontology_relationship_types
                WHERE pack_name = ? AND pack_version = ?
            """, [r[0], r[1]]).fetchall()

            packs.append({
                "id": f"{r[0]}@{r[1]}",
                "name": r[0],
                "version": r[1],
                "description": r[2] or "",
                "object_types": [ot[0] for ot in obj_types],
                "relationship_types": [rt[0] for rt in rel_types],
            })

        return packs

    def _get_object_types_for_pack(self, pack_name: str, version: str) -> list[ObjectType]:
        """Get all object types for a pack."""
        results = self._conn.execute(f"""
            SELECT type_name, type_ref, extends, properties
            FROM {self._schema}.ontology_object_types
            WHERE pack_name = ? AND pack_version = ?
        """, [pack_name, version]).fetchall()

        return [
            ObjectType(
                ref=r[1],
                version=version,
                backed_by_cdm=r[1].replace(".ontology.", "."),  # Derive CDM ref
                properties=_parse_json(r[3]) or {},
                table_name=self._to_snake_case(r[0]),
            )
            for r in results
        ]

    def _get_relationship_types_for_pack(self, pack_name: str, version: str) -> list[RelationshipType]:
        """Get all relationship types for a pack."""
        results = self._conn.execute(f"""
            SELECT type_name, type_ref, from_type, to_type, properties
            FROM {self._schema}.ontology_relationship_types
            WHERE pack_name = ? AND pack_version = ?
        """, [pack_name, version]).fetchall()

        relationship_types = []
        for r in results:
            props = _parse_json(r[4]) or {}
            relationship_types.append(RelationshipType(
                ref=r[1],
                version=version,
                from_object=r[2],
                to_object=r[3],
                cardinality=props.get("cardinality", "many-to-many"),
                derived_by=props.get("derived_by"),
            ))

        return relationship_types

    def _save_object_type(self, pack_name: str, version: str, obj_type: ObjectType) -> None:
        """Save an object type."""
        type_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()

        self._conn.execute(f"""
            INSERT INTO {self._schema}.ontology_object_types
            (id, pack_name, pack_version, type_name, type_ref, extends, properties, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (pack_name, pack_version, type_name) DO UPDATE SET
                type_ref = EXCLUDED.type_ref,
                extends = EXCLUDED.extends,
                properties = EXCLUDED.properties
        """, [
            type_id, pack_name, version, obj_type.name, obj_type.ref,
            None, json.dumps(obj_type.properties), now
        ])

    def _save_relationship_type(self, pack_name: str, version: str, rel_type: RelationshipType) -> None:
        """Save a relationship type."""
        type_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()

        properties = {
            "cardinality": rel_type.cardinality,
            "derived_by": rel_type.derived_by,
        }

        self._conn.execute(f"""
            INSERT INTO {self._schema}.ontology_relationship_types
            (id, pack_name, pack_version, type_name, type_ref, from_type, to_type, properties, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (pack_name, pack_version, type_name) DO UPDATE SET
                type_ref = EXCLUDED.type_ref,
                from_type = EXCLUDED.from_type,
                to_type = EXCLUDED.to_type,
                properties = EXCLUDED.properties
        """, [
            type_id, pack_name, version, rel_type.name, rel_type.ref,
            rel_type.from_object, rel_type.to_object, json.dumps(properties), now
        ])

    # -------------------------------------------------------------------------
    # Type operations
    # -------------------------------------------------------------------------

    def get_object_type(self, ref: str, version: str) -> ObjectType | None:
        """Get an ObjectType by reference."""
        result = self._conn.execute(f"""
            SELECT type_name, type_ref, extends, properties, pack_version
            FROM {self._schema}.ontology_object_types
            WHERE type_ref = ? AND pack_version = ?
        """, [ref, version]).fetchone()

        if not result:
            return None

        return ObjectType(
            ref=result[1],
            version=result[4],
            backed_by_cdm=result[1].replace(".ontology.", "."),
            properties=_parse_json(result[3]) or {},
            table_name=self._to_snake_case(result[0]),
        )

    def get_relationship_type(self, ref: str, version: str) -> RelationshipType | None:
        """Get a RelationshipType by reference."""
        result = self._conn.execute(f"""
            SELECT type_name, type_ref, from_type, to_type, properties, pack_version
            FROM {self._schema}.ontology_relationship_types
            WHERE type_ref = ? AND pack_version = ?
        """, [ref, version]).fetchone()

        if not result:
            return None

        props = _parse_json(result[4]) or {}
        return RelationshipType(
            ref=result[1],
            version=result[5],
            from_object=result[2],
            to_object=result[3],
            cardinality=props.get("cardinality", "many-to-many"),
            derived_by=props.get("derived_by"),
        )

    # -------------------------------------------------------------------------
    # Graph traversal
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
        """Traverse graph relationships using SQL JOINs.

        Uses the derived_by SQL query from the RelationshipType.
        """
        # Get relationship type with derived_by SQL
        rel_type = self.get_relationship_type(relationship, "1.0.0")
        if not rel_type or not rel_type.derived_by:
            return TraversalResult(objects=[], total=0)

        # Get the SQL query from derived_by
        query = rel_type.derived_by.get("query", "")
        if not query:
            return TraversalResult(objects=[], total=0)

        # Set project schema context
        project_schema = self._get_project_schema(project_id)
        self._conn.execute(f"SET search_path TO {project_schema}")

        try:
            # Execute derived query with start_id parameter
            result = self._conn.execute(query, [start_id])
            columns = [desc[0] for desc in result.description] if result.description else []
            rows = result.fetchall()

            objects = [dict(zip(columns, row)) for row in rows[:limit]]
            return TraversalResult(objects=objects, total=len(rows))
        except Exception as e:
            # Log error and return empty result
            return TraversalResult(objects=[], total=0)

    def _get_project_schema(self, project_id: str) -> str:
        """Get schema name for a project."""
        return f"proj_{hashlib.md5(project_id.encode()).hexdigest()[:8]}"

    # -------------------------------------------------------------------------
    # Action operations
    # -------------------------------------------------------------------------

    def save_action(self, action: ActionContract) -> None:
        """Save an action contract."""
        now = datetime.now(timezone.utc).isoformat()

        self._conn.execute(f"""
            INSERT INTO {self._schema}.ontology_actions
            (id, project_id, action_ref, action_version, target_object, description, parameters, handler_ref, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (project_id, action_ref) DO UPDATE SET
                action_version = EXCLUDED.action_version,
                target_object = EXCLUDED.target_object,
                description = EXCLUDED.description,
                parameters = EXCLUDED.parameters,
                handler_ref = EXCLUDED.handler_ref
        """, [
            action.id,
            action.project_id or "global",
            action.ref,
            action.version,
            action.target_object,
            action.description,
            json.dumps(action.parameters),
            action.handler_ref,
            now,
        ])

    def get_action(self, action_id: str) -> ActionContract | None:
        """Get an action by ID."""
        result = self._conn.execute(f"""
            SELECT id, action_ref, action_version, target_object, description,
                   parameters, handler_ref, project_id
            FROM {self._schema}.ontology_actions
            WHERE id = ?
        """, [action_id]).fetchone()

        if not result:
            return None

        return ActionContract(
            id=result[0],
            ref=result[1],
            version=result[2],
            target_object=result[3],
            description=result[4],
            parameters=_parse_json(result[5]) or {},
            handler_ref=result[6],
            project_id=result[7] if result[7] != "global" else None,
        )

    def list_actions(self, project_id: str | None = None) -> list[ActionContract]:
        """List action contracts."""
        if project_id:
            results = self._conn.execute(f"""
                SELECT id, action_ref, action_version, target_object, description,
                       parameters, handler_ref, project_id
                FROM {self._schema}.ontology_actions
                WHERE project_id = ? OR project_id = 'global'
                ORDER BY action_ref
            """, [project_id]).fetchall()
        else:
            results = self._conn.execute(f"""
                SELECT id, action_ref, action_version, target_object, description,
                       parameters, handler_ref, project_id
                FROM {self._schema}.ontology_actions
                ORDER BY action_ref
            """).fetchall()

        return [
            ActionContract(
                id=r[0],
                ref=r[1],
                version=r[2],
                target_object=r[3],
                description=r[4],
                parameters=_parse_json(r[5]) or {},
                handler_ref=r[6],
                project_id=r[7] if r[7] != "global" else None,
            )
            for r in results
        ]

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _to_snake_case(self, name: str) -> str:
        """Convert CamelCase to snake_case."""
        result = []
        for i, char in enumerate(name):
            if char.isupper() and i > 0:
                result.append("_")
            result.append(char.lower())
        return "".join(result)
