"""Ontology Repository - unified access to ontology definitions with caching.

Caching Strategy:
1. Cache (in-memory TTL cache) - fastest
2. Database (via adapter) - persistent storage
3. Generate from CDM - if not in DB, generate from CDM pack

Flow:
    get_pack(name, version):
        1. Check Cache → if HIT, return
        2. Check Database → if HIT, populate Cache, return
        3. Generate from CDM → save to DB, populate Cache, return
        4. Return None

Important: Ontology is GENERATED from CDM (CDM → Ontology).
CDM generates equivalent schemas in database and equivalent ontologies.
Ontology can be EXTENDED with business semantics.
"""

from typing import Any

from geaidataserver.ontology.internals.models import (
    OntologyPack,
    ObjectType,
    RelationshipType,
    ActionContract,
    TraversalResult,
)
from geaidataserver.cdm.internals.cache import TTLCache
from geaidataserver.cdm.internals.models import CDMPack
from geaidataserver.adapters.protocols import OntologyRepositoryAdapter


class OntologyRepository:
    """Unified repository for Ontology definitions with caching.

    This class provides:
    - Fast in-memory caching with TTL
    - Persistent storage via database adapter
    - Generation from CDM when not in DB
    """

    def __init__(
        self,
        adapter: OntologyRepositoryAdapter,
        cache_ttl: int = 300,
    ):
        """Initialize repository.

        Args:
            adapter: Database adapter (DuckDB, Neo4J, etc.)
            cache_ttl: Cache TTL in seconds (default 5 minutes)
        """
        self._adapter = adapter
        self._pack_cache: TTLCache[OntologyPack] = TTLCache(ttl_seconds=cache_ttl)
        self._object_type_cache: TTLCache[ObjectType] = TTLCache(ttl_seconds=cache_ttl)
        self._relationship_type_cache: TTLCache[RelationshipType] = TTLCache(ttl_seconds=cache_ttl)

    # -------------------------------------------------------------------------
    # Pack Operations
    # -------------------------------------------------------------------------

    def get_pack(self, name: str, version: str) -> OntologyPack | None:
        """Get an ontology pack by name and version.

        Uses caching strategy:
        1. Cache → 2. Database

        Note: Generation from CDM should be done externally via generate_from_cdm()

        Args:
            name: Pack name (e.g., "RetailBankingCoreDataModel.ontology")
            version: Pack version (e.g., "1.0")

        Returns:
            OntologyPack or None if not found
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

        return None

    def save_pack(self, pack: OntologyPack) -> None:
        """Save an ontology pack.

        Saves to database and populates cache.

        Args:
            pack: OntologyPack to save
        """
        self._adapter.save_pack(pack)
        cache_key = f"{pack.name}@{pack.version}"
        self._pack_cache.set(cache_key, pack)

    def list_packs(self) -> list[dict[str, Any]]:
        """List all available ontology packs.

        Returns:
            List of pack info dicts
        """
        return self._adapter.list_packs()

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if a pack exists."""
        return self.get_pack(name, version) is not None

    # -------------------------------------------------------------------------
    # Type Operations
    # -------------------------------------------------------------------------

    def get_object_type(self, ref: str, version: str) -> ObjectType | None:
        """Get an ObjectType by reference.

        Args:
            ref: Type reference (e.g., "RetailBankingCoreDataModel.ontology.Contact")
            version: Type version

        Returns:
            ObjectType or None
        """
        cache_key = f"{ref}@{version}"

        # Check cache
        cached = self._object_type_cache.get(cache_key)
        if cached:
            return cached

        # Check database via adapter
        obj_type = self._adapter.get_object_type(ref, version)
        if obj_type:
            self._object_type_cache.set(cache_key, obj_type)
            return obj_type

        return None

    def get_relationship_type(self, ref: str, version: str) -> RelationshipType | None:
        """Get a RelationshipType by reference.

        Args:
            ref: Relationship reference
            version: Type version

        Returns:
            RelationshipType or None
        """
        cache_key = f"{ref}@{version}"

        # Check cache
        cached = self._relationship_type_cache.get(cache_key)
        if cached:
            return cached

        # Check database via adapter
        rel_type = self._adapter.get_relationship_type(ref, version)
        if rel_type:
            self._relationship_type_cache.set(cache_key, rel_type)
            return rel_type

        return None

    def list_object_types(self, pack_name: str, version: str) -> list[ObjectType]:
        """List all ObjectTypes for a pack.

        Args:
            pack_name: Pack name
            version: Pack version

        Returns:
            List of ObjectTypes
        """
        pack = self.get_pack(pack_name, version)
        return pack.object_types if pack else []

    def list_relationship_types(self, pack_name: str, version: str) -> list[RelationshipType]:
        """List all RelationshipTypes for a pack.

        Args:
            pack_name: Pack name
            version: Pack version

        Returns:
            List of RelationshipTypes
        """
        pack = self.get_pack(pack_name, version)
        return pack.relationship_types if pack else []

    # -------------------------------------------------------------------------
    # Graph Traversal
    # -------------------------------------------------------------------------

    def traverse(
        self,
        project_id: str,
        start_type: str,
        start_id: str,
        relationship: str,
        direction: str = "outgoing",
        limit: int = 100,
    ) -> TraversalResult:
        """Traverse graph relationships.

        Delegates to adapter which uses appropriate strategy:
        - DuckDB: SQL JOINs with derived_by queries
        - Neo4J: Native Cypher traversal

        Args:
            project_id: Project identifier
            start_type: Starting object type
            start_id: Starting object ID
            relationship: Relationship type to traverse
            direction: "outgoing" or "incoming"
            limit: Maximum results

        Returns:
            TraversalResult with matched objects
        """
        return self._adapter.traverse(
            project_id=project_id,
            start_type=start_type,
            start_id=start_id,
            relationship=relationship,
            direction=direction,
            limit=limit,
        )

    # -------------------------------------------------------------------------
    # Action Operations
    # -------------------------------------------------------------------------

    def save_action(self, action: ActionContract) -> None:
        """Save an action contract."""
        self._adapter.save_action(action)

    def get_action(self, action_id: str) -> ActionContract | None:
        """Get an action by ID."""
        return self._adapter.get_action(action_id)

    def list_actions(self, project_id: str | None = None) -> list[ActionContract]:
        """List action contracts."""
        return self._adapter.list_actions(project_id)

    # -------------------------------------------------------------------------
    # Generation from CDM
    # -------------------------------------------------------------------------

    def generate_from_cdm(self, cdm_pack: CDMPack) -> OntologyPack:
        """Generate ontology from CDM pack.

        CDM generates equivalent ontologies.
        The generated ontology can then be extended.

        Args:
            cdm_pack: Source CDM pack

        Returns:
            Generated OntologyPack
        """
        object_types = []

        for entity in cdm_pack.entities:
            # Generate ObjectType from CDM Entity
            obj_type = ObjectType(
                ref=f"{cdm_pack.name}.ontology.{entity.name}",
                version=cdm_pack.version,
                backed_by_cdm=entity.ref,
                properties={
                    "fields": [f.name for f in entity.fields],
                    "primary_key": next(
                        (f.name for f in entity.fields if f.primary_key),
                        None
                    ),
                },
                table_name=entity.table_name,
            )
            object_types.append(obj_type)

        relationship_types = []
        for rel in cdm_pack.relationships:
            rel_type = RelationshipType(
                ref=f"{cdm_pack.name}.ontology.{rel.name}",
                version=cdm_pack.version,
                from_object=f"{cdm_pack.name}.ontology.{rel.from_entity}",
                to_object=f"{cdm_pack.name}.ontology.{rel.to_entity}",
                cardinality=rel.cardinality.lower().replace("_", "-"),
                derived_by=self._generate_derived_by(rel, cdm_pack.name),
            )
            relationship_types.append(rel_type)

        return OntologyPack(
            name=f"{cdm_pack.name}.ontology",
            version=cdm_pack.version,
            description=f"Ontology generated from {cdm_pack.name} CDM",
            object_types=object_types,
            relationship_types=relationship_types,
        )

    def _generate_derived_by(self, rel, pack_name: str) -> dict[str, Any]:
        """Generate derived_by SQL for a relationship."""
        # Convert entity name to table name (snake_case)
        to_table = self._to_snake_case(rel.to_entity)
        return {
            "query": f"""
                SELECT t.* FROM {to_table} t
                WHERE t.{rel.to_field} = ?
            """,
        }

    def _to_snake_case(self, name: str) -> str:
        """Convert CamelCase to snake_case."""
        result = []
        for i, char in enumerate(name):
            if char.isupper() and i > 0:
                result.append("_")
            result.append(char.lower())
        return "".join(result)

    # -------------------------------------------------------------------------
    # Cache Management
    # -------------------------------------------------------------------------

    def clear_cache(self) -> None:
        """Clear all caches."""
        self._pack_cache.clear()
        self._object_type_cache.clear()
        self._relationship_type_cache.clear()

    def invalidate_cache(self, pattern: str) -> int:
        """Invalidate cache entries matching pattern.

        Args:
            pattern: Pattern to match against keys (substring match)

        Returns:
            Number of entries invalidated
        """
        count = self._pack_cache.invalidate(pattern)
        count += self._object_type_cache.invalidate(pattern)
        count += self._relationship_type_cache.invalidate(pattern)
        return count

    @property
    def adapter(self) -> OntologyRepositoryAdapter:
        """Get the database adapter."""
        return self._adapter
