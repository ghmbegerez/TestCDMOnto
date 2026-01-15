"""CDM Repository - unified access to CDM definitions with 3-level caching.

Caching Strategy:
1. Cache (in-memory TTL cache) - fastest
2. Database (via adapter) - persistent storage
3. Files (via CDMFileReader) - Microsoft CDM SDK source

Flow:
    get_pack(name, version):
        1. Check Cache → if HIT, return
        2. Check Database → if HIT, populate Cache, return
        3. Check Files → if HIT, save to DB, populate Cache, return
        4. Return None
"""

from typing import Any

from geaidataserver.cdm.internals.models import CDMPack, CDMEntity, CDMField
from geaidataserver.cdm.internals.cache import TTLCache
from geaidataserver.cdm.file_reader import CDMFileReader
from geaidataserver.adapters.protocols import CDMRepositoryAdapter


class CDMRepository:
    """Unified repository for CDM definitions with 3-level caching.

    This class provides:
    - Fast in-memory caching with TTL
    - Persistent storage via database adapter
    - Fallback to filesystem via CDMFileReader
    """

    def __init__(
        self,
        adapter: CDMRepositoryAdapter,
        file_reader: CDMFileReader | None = None,
        cache_ttl: int = 300,
    ):
        """Initialize repository.

        Args:
            adapter: Database adapter (DuckDB, PostgreSQL, etc.)
            file_reader: File reader for MS CDM SDK files (optional)
            cache_ttl: Cache TTL in seconds (default 5 minutes)
        """
        self._adapter = adapter
        self._file_reader = file_reader or CDMFileReader()
        self._pack_cache: TTLCache[CDMPack] = TTLCache(ttl_seconds=cache_ttl)
        self._entity_cache: TTLCache[CDMEntity] = TTLCache(ttl_seconds=cache_ttl)

    # -------------------------------------------------------------------------
    # Pack Operations
    # -------------------------------------------------------------------------

    def get_pack(self, name: str, version: str) -> CDMPack | None:
        """Get a CDM pack by name and version.

        Uses 3-level caching strategy:
        1. Cache → 2. Database → 3. Files

        Args:
            name: Pack name (e.g., "RetailBankingCoreDataModel")
            version: Pack version (e.g., "1.0")

        Returns:
            CDMPack or None if not found
        """
        cache_key = f"{name}@{version}"

        # 1. Check Cache
        cached = self._pack_cache.get(cache_key)
        if cached:
            return cached

        # 2. Check Database (via adapter)
        pack = self._adapter.get_pack(name, version)
        if pack:
            self._pack_cache.set(cache_key, pack)
            return pack

        # 3. Check Files (via file reader)
        pack = self._file_reader.read_pack(name, version)
        if pack:
            # Save to DB for future access
            self._adapter.save_pack(pack)
            # Populate cache
            self._pack_cache.set(cache_key, pack)
            return pack

        return None

    def save_pack(self, pack: CDMPack) -> None:
        """Save a CDM pack.

        Saves to database and populates cache.

        Args:
            pack: CDMPack to save
        """
        self._adapter.save_pack(pack)
        cache_key = f"{pack.name}@{pack.version}"
        self._pack_cache.set(cache_key, pack)

    def list_packs(self) -> list[dict[str, Any]]:
        """List all available CDM packs.

        Combines packs from database and filesystem.

        Returns:
            List of pack info dicts
        """
        # Get packs from database
        db_packs = self._adapter.list_packs()
        pack_ids = {f"{p['name']}@{p['version']}" for p in db_packs}

        # Add packs from filesystem that aren't in DB
        file_packs = self._file_reader.list_available_packs()
        for pack_id in file_packs:
            if pack_id not in pack_ids:
                name, version = pack_id.split("@")
                db_packs.append({
                    "id": pack_id,
                    "name": name,
                    "version": version,
                    "description": "",
                    "entities": [],
                    "source": "filesystem",
                })

        return db_packs

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if a pack exists."""
        return self.get_pack(name, version) is not None

    def delete_pack(self, name: str, version: str) -> bool:
        """Delete a pack.

        Removes from database and invalidates cache.

        Args:
            name: Pack name
            version: Pack version

        Returns:
            True if deleted
        """
        cache_key = f"{name}@{version}"
        self._pack_cache.invalidate(cache_key)
        return self._adapter.delete_pack(name, version)

    # -------------------------------------------------------------------------
    # Entity Operations
    # -------------------------------------------------------------------------

    def get_entity(self, ref: str, version: str | None = None) -> CDMEntity | None:
        """Get entity by reference.

        Args:
            ref: Entity reference (e.g., "RetailBankingCoreDataModel.Contact")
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
        for pack_info in self.list_packs():
            pack_name = pack_info["name"]
            pack_version = pack_info["version"]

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
    # Cache Management
    # -------------------------------------------------------------------------

    def clear_cache(self) -> None:
        """Clear all caches."""
        self._pack_cache.clear()
        self._entity_cache.clear()

    def invalidate_cache(self, pattern: str) -> int:
        """Invalidate cache entries matching pattern.

        Args:
            pattern: Pattern to match against keys (substring match)

        Returns:
            Number of entries invalidated
        """
        count = self._pack_cache.invalidate(pattern)
        count += self._entity_cache.invalidate(pattern)
        return count

    @property
    def adapter(self) -> CDMRepositoryAdapter:
        """Get the database adapter."""
        return self._adapter

    @property
    def file_reader(self) -> CDMFileReader:
        """Get the file reader."""
        return self._file_reader
