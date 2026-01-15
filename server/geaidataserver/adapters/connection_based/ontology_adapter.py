"""Ontology adapter that uses ConnectionApi for database access.

This adapter implements OntologyRepositoryAdapter protocol but routes all
database operations through ConnectionApi instead of direct access.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, TYPE_CHECKING
from uuid import uuid4

from geaidataserver.ontology.internals import (
    OntologyPack,
    ObjectType,
    RelationshipType,
    ActionContract,
)

if TYPE_CHECKING:
    from geaidataserver.api.connection_api import ConnectionApi

logger = logging.getLogger(__name__)

# Schema for Ontology metadata tables
SCHEMA = "geai_dp"


class OntologyConnectionAdapter:
    """Ontology repository adapter that uses ConnectionApi.

    Instead of direct database access, all operations go through
    the Connections module via ConnectionApi.

    Usage:
        conn_api = ConnectionApi(service)
        adapter = OntologyConnectionAdapter(conn_api)
        repository = OntologyRepository(adapter)
    """

    def __init__(
        self,
        connection_api: "ConnectionApi",
        system_connection_id: str = "system",
        system_project_id: str = "__system__",
    ) -> None:
        """Initialize Ontology connection adapter.

        Args:
            connection_api: ConnectionApi for database operations
            system_connection_id: ID of system connection for metadata storage
            system_project_id: Project ID for system operations
        """
        self._api = connection_api
        self._conn_id = system_connection_id
        self._project_id = system_project_id
        self._initialized = False

    def _ensure_schema(self) -> None:
        """Ensure Ontology schema and tables exist."""
        if self._initialized:
            return

        # Create schema
        self._execute_ddl(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

        # Create ontology pack definitions table
        self._execute_ddl(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.ontology_pack_definitions (
                id VARCHAR PRIMARY KEY,
                pack_name VARCHAR NOT NULL,
                pack_version VARCHAR NOT NULL,
                description VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                definition JSON,
                UNIQUE(pack_name, pack_version)
            )
        """)

        # Create object types table
        self._execute_ddl(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.ontology_object_types (
                id VARCHAR PRIMARY KEY,
                ref VARCHAR NOT NULL,
                version VARCHAR NOT NULL,
                pack_name VARCHAR,
                backed_by_cdm VARCHAR,
                table_name VARCHAR,
                description VARCHAR,
                properties JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(ref, version)
            )
        """)

        # Create relationship types table
        self._execute_ddl(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.ontology_relationship_types (
                id VARCHAR PRIMARY KEY,
                ref VARCHAR NOT NULL,
                version VARCHAR NOT NULL,
                pack_name VARCHAR,
                from_object VARCHAR NOT NULL,
                to_object VARCHAR NOT NULL,
                cardinality VARCHAR,
                derived_by JSON,
                description VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(ref, version)
            )
        """)

        # Create actions table
        self._execute_ddl(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.ontology_actions (
                id VARCHAR PRIMARY KEY,
                ref VARCHAR NOT NULL,
                version VARCHAR NOT NULL,
                target_object VARCHAR NOT NULL,
                description VARCHAR,
                parameters JSON,
                handler_ref VARCHAR,
                project_id VARCHAR,
                metadata JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self._initialized = True
        logger.debug("Ontology schema initialized via ConnectionApi")

    def _execute_ddl(self, sql: str) -> None:
        """Execute DDL statement via ConnectionApi."""
        result = self._api.execute_ddl(
            project_id=self._project_id,
            connection_id=self._conn_id,
            sql=sql,
        )
        if not result.success:
            logger.error(f"DDL failed: {result.error}")

    def _execute_sql(self, sql: str, parameters: list[Any] | None = None) -> list[dict]:
        """Execute SQL query via ConnectionApi."""
        result = self._api.execute_sql(
            project_id=self._project_id,
            connection_id=self._conn_id,
            sql=sql,
            parameters=parameters,
        )
        if not result.success:
            logger.error(f"SQL query failed: {result.error}")
            return []
        return result.data

    def _execute_mutation(self, sql: str, parameters: list[Any] | None = None) -> bool:
        """Execute SQL mutation via ConnectionApi."""
        result = self._api.execute_capability(
            project_id=self._project_id,
            connection_id=self._conn_id,
            capability="execute_mutation",
            params={"sql": sql, "parameters": parameters or []},
        )
        if not result.success:
            logger.error(f"Mutation failed: {result.error}")
            return False
        return True

    # -------------------------------------------------------------------------
    # Pack Operations
    # -------------------------------------------------------------------------

    def get_pack(self, name: str, version: str) -> OntologyPack | None:
        """Get ontology pack by name and version."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT definition FROM {SCHEMA}.ontology_pack_definitions "
            f"WHERE pack_name = ? AND pack_version = ?",
            [name, version],
        )

        if not rows or not rows[0].get("definition"):
            return None

        data = self._parse_json(rows[0]["definition"])
        if not data:
            return None

        return self._dict_to_pack(data)

    def save_pack(self, pack: OntologyPack) -> None:
        """Save ontology pack to database."""
        self._ensure_schema()

        pack_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        definition = json.dumps(self._pack_to_dict(pack))

        # UPSERT pack definition
        self._execute_mutation(f"""
            INSERT INTO {SCHEMA}.ontology_pack_definitions
            (id, pack_name, pack_version, description, definition, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (pack_name, pack_version) DO UPDATE SET
                definition = EXCLUDED.definition,
                description = EXCLUDED.description
        """, [pack_id, pack.name, pack.version, pack.description, definition, now])

        # Save individual object types
        for obj_type in pack.object_types:
            self.save_object_type(obj_type, pack.name)

        # Save individual relationship types
        for rel_type in pack.relationship_types:
            self.save_relationship_type(rel_type, pack.name)

        logger.debug(f"Saved ontology pack {pack.name}@{pack.version} via ConnectionApi")

    def list_packs(self) -> list[dict[str, Any]]:
        """List all ontology packs."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT pack_name, pack_version, description "
            f"FROM {SCHEMA}.ontology_pack_definitions "
            f"ORDER BY pack_name, pack_version"
        )

        return [
            {
                "name": row["pack_name"],
                "version": row["pack_version"],
                "description": row.get("description"),
            }
            for row in rows
        ]

    # -------------------------------------------------------------------------
    # ObjectType Operations
    # -------------------------------------------------------------------------

    def get_object_type(self, ref: str, version: str) -> ObjectType | None:
        """Get object type by reference and version."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT * FROM {SCHEMA}.ontology_object_types "
            f"WHERE ref = ? AND version = ?",
            [ref, version],
        )

        if not rows:
            return None

        return self._row_to_object_type(rows[0])

    def save_object_type(self, obj_type: ObjectType, pack_name: str | None = None) -> None:
        """Save object type to database."""
        self._ensure_schema()

        type_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        properties = json.dumps(obj_type.properties or {})

        self._execute_mutation(f"""
            INSERT INTO {SCHEMA}.ontology_object_types
            (id, ref, version, pack_name, backed_by_cdm, table_name, description, properties, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (ref, version) DO UPDATE SET
                backed_by_cdm = EXCLUDED.backed_by_cdm,
                table_name = EXCLUDED.table_name,
                description = EXCLUDED.description,
                properties = EXCLUDED.properties
        """, [
            type_id, obj_type.ref, obj_type.version, pack_name,
            obj_type.backed_by_cdm, obj_type.table_name, obj_type.description, properties, now
        ])

    def list_object_types(self, pack_name: str, version: str) -> list[ObjectType]:
        """List object types in a pack."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT * FROM {SCHEMA}.ontology_object_types "
            f"WHERE pack_name = ? AND version = ?",
            [pack_name, version],
        )

        return [self._row_to_object_type(row) for row in rows]

    # -------------------------------------------------------------------------
    # RelationshipType Operations
    # -------------------------------------------------------------------------

    def get_relationship_type(self, ref: str, version: str) -> RelationshipType | None:
        """Get relationship type by reference and version."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT * FROM {SCHEMA}.ontology_relationship_types "
            f"WHERE ref = ? AND version = ?",
            [ref, version],
        )

        if not rows:
            return None

        return self._row_to_relationship_type(rows[0])

    def save_relationship_type(self, rel_type: RelationshipType, pack_name: str | None = None) -> None:
        """Save relationship type to database."""
        self._ensure_schema()

        type_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        derived_by = json.dumps(rel_type.derived_by or {})

        self._execute_mutation(f"""
            INSERT INTO {SCHEMA}.ontology_relationship_types
            (id, ref, version, pack_name, from_object, to_object, cardinality, derived_by, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (ref, version) DO UPDATE SET
                from_object = EXCLUDED.from_object,
                to_object = EXCLUDED.to_object,
                cardinality = EXCLUDED.cardinality,
                derived_by = EXCLUDED.derived_by,
                description = EXCLUDED.description
        """, [
            type_id, rel_type.ref, rel_type.version, pack_name,
            rel_type.from_object, rel_type.to_object, rel_type.cardinality,
            derived_by, rel_type.description, now
        ])

    def list_relationship_types(self, pack_name: str, version: str) -> list[RelationshipType]:
        """List relationship types in a pack."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT * FROM {SCHEMA}.ontology_relationship_types "
            f"WHERE pack_name = ? AND version = ?",
            [pack_name, version],
        )

        return [self._row_to_relationship_type(row) for row in rows]

    # -------------------------------------------------------------------------
    # Action Operations
    # -------------------------------------------------------------------------

    def get_action(self, action_id: str) -> ActionContract | None:
        """Get action by ID."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT * FROM {SCHEMA}.ontology_actions WHERE id = ?",
            [action_id],
        )

        if not rows:
            return None

        return self._row_to_action(rows[0])

    def save_action(self, action: ActionContract) -> None:
        """Save action contract to database."""
        self._ensure_schema()

        now = datetime.now(timezone.utc).isoformat()
        parameters = json.dumps(action.parameters or {})
        metadata = json.dumps(action.metadata or {})

        self._execute_mutation(f"""
            INSERT INTO {SCHEMA}.ontology_actions
            (id, ref, version, target_object, description, parameters, handler_ref, project_id, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            action.id, action.ref, action.version, action.target_object,
            action.description, parameters, action.handler_ref,
            action.project_id, metadata, now
        ])

    def list_actions(self, project_id: str | None = None) -> list[ActionContract]:
        """List action contracts."""
        self._ensure_schema()

        if project_id:
            rows = self._execute_sql(
                f"SELECT * FROM {SCHEMA}.ontology_actions "
                f"WHERE project_id = ? OR project_id IS NULL",
                [project_id],
            )
        else:
            rows = self._execute_sql(
                f"SELECT * FROM {SCHEMA}.ontology_actions"
            )

        return [self._row_to_action(row) for row in rows]

    # -------------------------------------------------------------------------
    # Serialization Helpers
    # -------------------------------------------------------------------------

    def _parse_json(self, value: Any) -> dict | None:
        """Parse JSON string or dict."""
        if value is None:
            return None
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return None
        return None

    def _pack_to_dict(self, pack: OntologyPack) -> dict[str, Any]:
        """Convert OntologyPack to dict."""
        return {
            "name": pack.name,
            "version": pack.version,
            "description": pack.description,
            "object_types": [self._object_type_to_dict(t) for t in pack.object_types],
            "relationship_types": [self._relationship_type_to_dict(t) for t in pack.relationship_types],
        }

    def _object_type_to_dict(self, obj_type: ObjectType) -> dict[str, Any]:
        """Convert ObjectType to dict."""
        return {
            "ref": obj_type.ref,
            "version": obj_type.version,
            "backed_by_cdm": obj_type.backed_by_cdm,
            "table_name": obj_type.table_name,
            "description": obj_type.description,
            "properties": obj_type.properties,
        }

    def _relationship_type_to_dict(self, rel_type: RelationshipType) -> dict[str, Any]:
        """Convert RelationshipType to dict."""
        return {
            "ref": rel_type.ref,
            "version": rel_type.version,
            "from_object": rel_type.from_object,
            "to_object": rel_type.to_object,
            "cardinality": rel_type.cardinality,
            "derived_by": rel_type.derived_by,
            "description": rel_type.description,
        }

    def _dict_to_pack(self, data: dict[str, Any]) -> OntologyPack:
        """Convert dict to OntologyPack."""
        object_types = [
            self._dict_to_object_type(t) for t in data.get("object_types", [])
        ]
        relationship_types = [
            self._dict_to_relationship_type(t) for t in data.get("relationship_types", [])
        ]

        return OntologyPack(
            name=data["name"],
            version=data["version"],
            description=data.get("description"),
            object_types=object_types,
            relationship_types=relationship_types,
        )

    def _dict_to_object_type(self, data: dict[str, Any]) -> ObjectType:
        """Convert dict to ObjectType."""
        return ObjectType(
            ref=data["ref"],
            version=data.get("version", "1.0.0"),
            backed_by_cdm=data.get("backed_by_cdm"),
            table_name=data.get("table_name", ""),
            description=data.get("description"),
            properties=data.get("properties", {}),
        )

    def _dict_to_relationship_type(self, data: dict[str, Any]) -> RelationshipType:
        """Convert dict to RelationshipType."""
        return RelationshipType(
            ref=data["ref"],
            version=data.get("version", "1.0.0"),
            from_object=data["from_object"],
            to_object=data["to_object"],
            cardinality=data.get("cardinality", "ONE_TO_MANY"),
            derived_by=data.get("derived_by", {}),
            description=data.get("description"),
        )

    def _row_to_object_type(self, row: dict[str, Any]) -> ObjectType:
        """Convert DB row to ObjectType."""
        return ObjectType(
            ref=row["ref"],
            version=row["version"],
            backed_by_cdm=row.get("backed_by_cdm"),
            table_name=row.get("table_name", ""),
            description=row.get("description"),
            properties=self._parse_json(row.get("properties")) or {},
        )

    def _row_to_relationship_type(self, row: dict[str, Any]) -> RelationshipType:
        """Convert DB row to RelationshipType."""
        return RelationshipType(
            ref=row["ref"],
            version=row["version"],
            from_object=row["from_object"],
            to_object=row["to_object"],
            cardinality=row.get("cardinality", "ONE_TO_MANY"),
            derived_by=self._parse_json(row.get("derived_by")) or {},
            description=row.get("description"),
        )

    def _row_to_action(self, row: dict[str, Any]) -> ActionContract:
        """Convert DB row to ActionContract."""
        return ActionContract(
            id=row["id"],
            ref=row["ref"],
            version=row["version"],
            target_object=row["target_object"],
            description=row.get("description"),
            parameters=self._parse_json(row.get("parameters")) or {},
            handler_ref=row.get("handler_ref"),
            project_id=row.get("project_id"),
            metadata=self._parse_json(row.get("metadata")) or {},
        )
