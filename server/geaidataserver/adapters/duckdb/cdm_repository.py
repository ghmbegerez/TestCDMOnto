"""DuckDB adapter for CDM pack operations."""

import json
from uuid import uuid4
from datetime import datetime, timezone
from typing import Any

import duckdb

from geaidataserver.cdm.internals.models import (
    CDMPack,
    CDMEntity,
    CDMField,
    CDMRelationship,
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


class CDMDuckDBRepository:
    """DuckDB implementation of CDMRepositoryAdapter.

    Stores CDM pack definitions in the cdm_pack_definitions table
    with the full definition serialized as JSON.
    """

    def __init__(self, connection: duckdb.DuckDBPyConnection, schema: str = "geai_dp"):
        """Initialize adapter.

        Args:
            connection: DuckDB connection
            schema: Schema name (default: geai_dp)
        """
        self._conn = connection
        self._schema = schema

    def get_pack(self, name: str, version: str) -> CDMPack | None:
        """Get a CDM pack from storage."""
        result = self._conn.execute(f"""
            SELECT definition FROM {self._schema}.cdm_pack_definitions
            WHERE pack_name = ? AND pack_version = ?
        """, [name, version]).fetchone()

        if not result or not result[0]:
            return None

        data = _parse_json(result[0])
        if not data:
            return None

        return self._dict_to_pack(data)

    def save_pack(self, pack: CDMPack) -> None:
        """Save a CDM pack to storage."""
        pack_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        definition = json.dumps(pack.to_dict())

        self._conn.execute(f"""
            INSERT INTO {self._schema}.cdm_pack_definitions
            (id, pack_name, pack_version, description, definition, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (pack_name, pack_version) DO UPDATE SET
                definition = EXCLUDED.definition,
                description = EXCLUDED.description
        """, [pack_id, pack.name, pack.version, pack.description, definition, now])

    def list_packs(self) -> list[dict[str, Any]]:
        """List all stored CDM packs."""
        results = self._conn.execute(f"""
            SELECT pack_name, pack_version, description, definition
            FROM {self._schema}.cdm_pack_definitions
            ORDER BY pack_name, pack_version
        """).fetchall()

        packs = []
        for r in results:
            definition = _parse_json(r[3])
            entities = []
            if definition and "entities" in definition:
                entities = [e.get("name", "") for e in definition.get("entities", [])]

            packs.append({
                "id": f"{r[0]}@{r[1]}",
                "name": r[0],
                "version": r[1],
                "description": r[2] or "",
                "entities": entities,
            })

        return packs

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if a pack exists in storage."""
        result = self._conn.execute(f"""
            SELECT 1 FROM {self._schema}.cdm_pack_definitions
            WHERE pack_name = ? AND pack_version = ?
        """, [name, version]).fetchone()
        return result is not None

    def delete_pack(self, name: str, version: str) -> bool:
        """Delete a pack from storage."""
        self._conn.execute(f"""
            DELETE FROM {self._schema}.cdm_pack_definitions
            WHERE pack_name = ? AND pack_version = ?
        """, [name, version])
        return True

    def _dict_to_pack(self, data: dict[str, Any]) -> CDMPack:
        """Convert dictionary to CDMPack."""
        entities = []
        for e in data.get("entities", []):
            fields = [
                CDMField(
                    name=f["name"],
                    type=f.get("type", "string"),
                    nullable=f.get("nullable", True),
                    primary_key=f.get("primary_key", False),
                    description=f.get("description"),
                )
                for f in e.get("fields", [])
            ]
            entities.append(CDMEntity(
                name=e["name"],
                ref=e.get("ref", f"{data['name']}.{e['name']}"),
                fields=fields,
                description=e.get("description"),
                extends=e.get("extends"),
                version=e.get("version", data.get("version", "1.0.0")),
            ))

        relationships = [
            CDMRelationship(
                name=r["name"],
                from_entity=r["from_entity"],
                to_entity=r["to_entity"],
                from_field=r.get("from_field", "id"),
                to_field=r.get("to_field", ""),
                cardinality=r.get("cardinality", "ONE_TO_MANY"),
            )
            for r in data.get("relationships", [])
        ]

        return CDMPack(
            name=data["name"],
            version=data.get("version", "1.0.0"),
            entities=entities,
            relationships=relationships,
            description=data.get("description"),
        )
