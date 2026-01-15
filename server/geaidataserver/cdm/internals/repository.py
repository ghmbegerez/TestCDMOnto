"""CDM Repository - unified access to CDM definitions.

Sources (priority order):
1. Database (if pack is installed)
2. Microsoft CDM SDK files (via existing cdm/repository.py)

This module delegates to the existing CDM repository implementation
that uses the Microsoft CDM SDK to load definitions from files.
"""

from pathlib import Path
from typing import Any, TYPE_CHECKING

from geaidataserver.cdm.internals.models import (
    CDMField,
    CDMEntity,
    CDMRelationship,
    CDMPack,
)
from geaidataserver.cdm.internals.cache import TTLCache

if TYPE_CHECKING:
    from geaidataserver.db.database import Database


class CDMRepository:
    """Unified repository for CDM definitions.

    This class acts as a facade that delegates to the existing CDM
    repository implementation (geaidataserver.cdm.repository) which
    uses the Microsoft CDM SDK to load definitions from files.
    """

    def __init__(
        self,
        db: "Database | None" = None,
        cdm_dir: Path | None = None,
        cache_ttl: int = 300,
    ):
        """Initialize repository.

        Args:
            db: Database for persistence
            cdm_dir: Directory with MS CDM files (optional, uses default)
            cache_ttl: Cache TTL in seconds (default 5 minutes)
        """
        self._db = db
        self._cdm_dir = cdm_dir
        self._entity_cache: TTLCache[CDMEntity] = TTLCache(ttl_seconds=cache_ttl)
        self._pack_cache: TTLCache[CDMPack] = TTLCache(ttl_seconds=cache_ttl)
        self._legacy_repo = None

    def _get_legacy_repo(self):
        """Get or create the legacy CDM repository instance."""
        if self._legacy_repo is None:
            from geaidataserver.cdm.repo.repository import CDMRepository as LegacyRepo
            self._legacy_repo = LegacyRepo(cdm_dir=self._cdm_dir, db=self._db)
        return self._legacy_repo

    def set_db(self, db: "Database") -> None:
        """Set database connection."""
        self._db = db
        # Update legacy repo if it exists
        if self._legacy_repo is not None:
            self._legacy_repo.set_db(db)

    # -------------------------------------------------------------------------
    # Pack Operations
    # -------------------------------------------------------------------------

    def list_packs(self) -> list[str]:
        """List available pack identifiers.

        Returns:
            List of pack@version strings
        """
        packs = set()

        # Get packs from legacy repository (MS CDM SDK files)
        try:
            legacy_repo = self._get_legacy_repo()
            for pack_id in legacy_repo.list_packs():
                packs.add(pack_id)
        except ImportError:
            pass

        # DB packs (if available)
        if self._db:
            for pack_def in self._db.list_cdm_pack_definitions():
                pack_id = f"{pack_def['pack_name']}@{pack_def['pack_version']}"
                packs.add(pack_id)

        return sorted(packs)

    def get_pack(self, name: str, version: str) -> CDMPack | None:
        """Get a CDM pack by name and version.

        Args:
            name: Pack name
            version: Pack version

        Returns:
            CDMPack or None
        """
        # Check cache first
        cache_key = f"{name}@{version}"
        cached = self._pack_cache.get(cache_key)
        if cached:
            return cached

        pack: CDMPack | None = None

        # 1. Try database first
        if self._db:
            db_pack = self._db.get_cdm_pack_definition(name, version)
            if db_pack and db_pack.get("definition"):
                pack = self._dict_to_pack(db_pack["definition"])

        # 2. Try MS SDK (via legacy repository)
        if not pack:
            pack = self._load_from_sdk(name, version)

        # Cache the result
        if pack:
            self._pack_cache.set(cache_key, pack)

        return pack

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if pack exists."""
        return self.get_pack(name, version) is not None

    # -------------------------------------------------------------------------
    # Entity Operations
    # -------------------------------------------------------------------------

    def get_entity(self, ref: str, version: str | None = None) -> CDMEntity | None:
        """Get entity by reference.

        Args:
            ref: Entity reference (e.g., Retail.RetailOperations.Customer)
            version: Optional version filter

        Returns:
            CDMEntity or None
        """
        # Check cache
        cache_key = f"{ref}@{version or 'latest'}"
        cached = self._entity_cache.get(cache_key)
        if cached:
            return cached

        # Parse ref to find pack name
        # Format: Pack.Subdomain.EntityName or Pack.EntityName
        parts = ref.split(".")
        if len(parts) < 2:
            return None

        entity_name = parts[-1]

        # Try to find the pack
        # For refs like "Retail.RetailOperations.Customer", pack might be "Retail"
        # We need to search through available packs
        for pack_id in self.list_packs():
            pack_name, pack_version = pack_id.split("@")

            # Skip if version doesn't match (when specified)
            if version and pack_version != version:
                continue

            # Check if ref starts with pack name
            if ref.startswith(f"{pack_name}."):
                pack = self.get_pack(pack_name, pack_version)
                if pack:
                    entity = pack.get_entity(entity_name)
                    if entity:
                        self._entity_cache.set(cache_key, entity)
                        return entity

        return None

    def resolve_entity_fields(self, ref: str) -> list[CDMField]:
        """Resolve all fields for an entity, including inherited.

        Args:
            ref: Entity reference

        Returns:
            List of fields (parent fields first)
        """
        entity = self.get_entity(ref)
        if not entity:
            return []

        fields = []

        # First resolve parent fields
        if entity.extends:
            parent_fields = self.resolve_entity_fields(entity.extends)
            fields.extend(parent_fields)

        # Then add own fields
        fields.extend(entity.fields)

        return fields

    def entity_exists(self, ref: str, version: str | None = None) -> bool:
        """Check if entity exists."""
        return self.get_entity(ref, version) is not None

    # -------------------------------------------------------------------------
    # Conversion Helpers
    # -------------------------------------------------------------------------

    def _dict_to_pack(self, data: dict[str, Any]) -> CDMPack:
        """Convert dict to CDMPack."""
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
                to_field=r["to_field"],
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

    def _load_from_sdk(self, name: str, version: str) -> CDMPack | None:
        """Load pack from MS CDM SDK files.

        Delegates to the existing cdm/repository.py implementation.
        """
        try:
            legacy_repo = self._get_legacy_repo()
            legacy_pack = legacy_repo.get_pack(name, version)
            if legacy_pack:
                return self._legacy_to_pack(legacy_pack)
        except ImportError:
            pass
        return None

    def _legacy_to_pack(self, legacy) -> CDMPack:
        """Convert legacy CDMDefinition to CDMPack."""
        entities = []
        for e in legacy.entities:
            fields = [
                CDMField(
                    name=f.name,
                    type=f.type,
                    nullable=f.nullable,
                    primary_key=f.primary_key,
                    description=f.description,
                )
                for f in e.fields
            ]
            entities.append(CDMEntity(
                name=e.name,
                ref=e.ref,
                fields=fields,
                description=e.description,
                extends=e.extends_entity,
                version=legacy.version,
            ))

        relationships = [
            CDMRelationship(
                name=r.name,
                from_entity=r.from_entity,
                to_entity=r.to_entity,
                from_field=r.from_field,
                to_field=r.to_field,
                cardinality=r.cardinality,
            )
            for r in legacy.relationships
        ]

        return CDMPack(
            name=legacy.name,
            version=legacy.version,
            entities=entities,
            relationships=relationships,
            description=legacy.description,
        )

    def clear_cache(self) -> None:
        """Clear all caches."""
        self._entity_cache.clear()
        self._pack_cache.clear()

    def invalidate_cache(self, pattern: str) -> int:
        """Invalidate cache entries matching pattern.

        Args:
            pattern: Pattern to match against keys (substring match)

        Returns:
            Number of entries invalidated
        """
        count = self._entity_cache.invalidate(pattern)
        count += self._pack_cache.invalidate(pattern)
        return count
