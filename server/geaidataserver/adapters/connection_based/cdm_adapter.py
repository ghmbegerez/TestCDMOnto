"""CDM adapter that uses ConnectionApi for database access.

This adapter implements CDMRepositoryAdapter protocol but routes all
database operations through ConnectionApi instead of direct access.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, TYPE_CHECKING
from uuid import uuid4

from geaidataserver.cdm.internals import CDMPack, CDMEntity, CDMField, CDMRelationship

if TYPE_CHECKING:
    from geaidataserver.api.connection_api import ConnectionApi

logger = logging.getLogger(__name__)

# Schema for CDM metadata tables
SCHEMA = "geai_dp"


class CDMConnectionAdapter:
    """CDM repository adapter that uses ConnectionApi.

    Instead of direct database access, all operations go through
    the Connections module via ConnectionApi.

    Usage:
        conn_api = ConnectionApi(service)
        adapter = CDMConnectionAdapter(conn_api)
        repository = CDMRepository(adapter)
    """

    def __init__(
        self,
        connection_api: "ConnectionApi",
        system_connection_id: str = "system",
        system_project_id: str = "__system__",
    ) -> None:
        """Initialize CDM connection adapter.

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
        """Ensure CDM schema and tables exist."""
        if self._initialized:
            return

        # Create schema
        self._execute_ddl(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

        # Create CDM pack definitions table
        self._execute_ddl(f"""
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

        self._initialized = True
        logger.debug("CDM schema initialized via ConnectionApi")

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
    # CDMRepositoryAdapter Protocol Implementation
    # -------------------------------------------------------------------------

    def get_pack(self, name: str, version: str) -> CDMPack | None:
        """Get CDM pack by name and version."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT definition FROM {SCHEMA}.cdm_pack_definitions "
            f"WHERE pack_name = ? AND pack_version = ?",
            [name, version],
        )

        if not rows or not rows[0].get("definition"):
            return None

        data = self._parse_json(rows[0]["definition"])
        if not data:
            return None

        return self._dict_to_pack(data)

    def save_pack(self, pack: CDMPack) -> None:
        """Save CDM pack to database."""
        self._ensure_schema()

        pack_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        definition = json.dumps(self._pack_to_dict(pack))

        # Use UPSERT pattern
        sql = f"""
            INSERT INTO {SCHEMA}.cdm_pack_definitions
            (id, pack_name, pack_version, description, definition, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (pack_name, pack_version) DO UPDATE SET
                definition = EXCLUDED.definition,
                description = EXCLUDED.description
        """

        self._execute_mutation(sql, [
            pack_id, pack.name, pack.version, pack.description, definition, now
        ])

        logger.debug(f"Saved CDM pack {pack.name}@{pack.version} via ConnectionApi")

    def list_packs(self) -> list[dict[str, Any]]:
        """List all CDM packs."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT pack_name, pack_version, description, definition "
            f"FROM {SCHEMA}.cdm_pack_definitions "
            f"ORDER BY pack_name, pack_version"
        )

        result = []
        for row in rows:
            pack_info = {
                "name": row["pack_name"],
                "version": row["pack_version"],
                "description": row.get("description"),
            }

            # Extract entity count from definition if available
            definition = self._parse_json(row.get("definition"))
            if definition:
                entities = definition.get("entities", [])
                pack_info["entity_count"] = len(entities)

            result.append(pack_info)

        return result

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if pack exists."""
        self._ensure_schema()

        rows = self._execute_sql(
            f"SELECT 1 FROM {SCHEMA}.cdm_pack_definitions "
            f"WHERE pack_name = ? AND pack_version = ?",
            [name, version],
        )

        return len(rows) > 0

    def delete_pack(self, name: str, version: str) -> bool:
        """Delete a CDM pack."""
        self._ensure_schema()

        return self._execute_mutation(
            f"DELETE FROM {SCHEMA}.cdm_pack_definitions "
            f"WHERE pack_name = ? AND pack_version = ?",
            [name, version],
        )

    def get_entity(self, ref: str, version: str | None = None) -> CDMEntity | None:
        """Get entity by reference."""
        self._ensure_schema()

        # Parse pack name from ref (e.g., "cross.retail.Customer" -> "cross.retail")
        parts = ref.rsplit(".", 1)
        if len(parts) < 2:
            return None

        pack_name = parts[0]
        entity_name = parts[1]

        # Get pack(s) that might contain this entity
        if version:
            packs = self._execute_sql(
                f"SELECT definition FROM {SCHEMA}.cdm_pack_definitions "
                f"WHERE pack_name = ? AND pack_version = ?",
                [pack_name, version],
            )
        else:
            # Get latest version
            packs = self._execute_sql(
                f"SELECT definition FROM {SCHEMA}.cdm_pack_definitions "
                f"WHERE pack_name = ? ORDER BY pack_version DESC LIMIT 1",
                [pack_name],
            )

        for row in packs:
            data = self._parse_json(row.get("definition"))
            if not data:
                continue

            for entity_data in data.get("entities", []):
                if entity_data.get("name") == entity_name or entity_data.get("ref") == ref:
                    return self._dict_to_entity(entity_data)

        return None

    def entity_exists(self, ref: str, version: str | None = None) -> bool:
        """Check if entity exists."""
        return self.get_entity(ref, version) is not None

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

    def _pack_to_dict(self, pack: CDMPack) -> dict[str, Any]:
        """Convert CDMPack to dict for JSON storage."""
        return {
            "name": pack.name,
            "version": pack.version,
            "description": pack.description,
            "entities": [self._entity_to_dict(e) for e in pack.entities],
            "relationships": [self._relationship_to_dict(r) for r in pack.relationships],
        }

    def _entity_to_dict(self, entity: CDMEntity) -> dict[str, Any]:
        """Convert CDMEntity to dict."""
        return {
            "name": entity.name,
            "ref": entity.ref,
            "description": entity.description,
            "extends": entity.extends,
            "version": entity.version,
            "fields": [self._field_to_dict(f) for f in entity.fields],
        }

    def _field_to_dict(self, field: CDMField) -> dict[str, Any]:
        """Convert CDMField to dict."""
        return {
            "name": field.name,
            "type": field.type,
            "nullable": field.nullable,
            "primary_key": field.primary_key,
            "description": field.description,
        }

    def _relationship_to_dict(self, rel: CDMRelationship) -> dict[str, Any]:
        """Convert CDMRelationship to dict."""
        return {
            "name": rel.name,
            "from_entity": rel.from_entity,
            "to_entity": rel.to_entity,
            "cardinality": rel.cardinality,
        }

    def _dict_to_pack(self, data: dict[str, Any]) -> CDMPack:
        """Convert dict to CDMPack."""
        entities = [self._dict_to_entity(e) for e in data.get("entities", [])]
        relationships = [self._dict_to_relationship(r) for r in data.get("relationships", [])]

        return CDMPack(
            name=data["name"],
            version=data["version"],
            description=data.get("description"),
            entities=entities,
            relationships=relationships,
        )

    def _dict_to_entity(self, data: dict[str, Any]) -> CDMEntity:
        """Convert dict to CDMEntity."""
        fields = [self._dict_to_field(f) for f in data.get("fields", [])]

        return CDMEntity(
            name=data["name"],
            ref=data.get("ref", data["name"]),
            description=data.get("description"),
            extends=data.get("extends"),
            version=data.get("version", "1.0.0"),
            fields=fields,
        )

    def _dict_to_field(self, data: dict[str, Any]) -> CDMField:
        """Convert dict to CDMField."""
        return CDMField(
            name=data["name"],
            type=data.get("type", "string"),
            nullable=data.get("nullable", True),
            primary_key=data.get("primary_key", False),
            description=data.get("description"),
        )

    def _dict_to_relationship(self, data: dict[str, Any]) -> CDMRelationship:
        """Convert dict to CDMRelationship."""
        return CDMRelationship(
            name=data["name"],
            from_entity=data["from_entity"],
            to_entity=data["to_entity"],
            cardinality=data.get("cardinality", "ONE_TO_MANY"),
        )
