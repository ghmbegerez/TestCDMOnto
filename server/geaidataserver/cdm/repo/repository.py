"""CDM Repository - manages CDM definitions using Microsoft CDM SDK.

Responsible for:
- Loading CDM definitions from files using Microsoft CDM SDK
- Persisting CDMs in database when requested
- Serving CDMs from DB if available, otherwise from files
"""

import asyncio
import concurrent.futures
import json
from pathlib import Path
from typing import Any, TYPE_CHECKING

from cdm.objectmodel import CdmCorpusDefinition, CdmManifestDefinition, CdmEntityDefinition
from cdm.storage import LocalAdapter

from geaidataserver.cdm.repo.definition import CDMDefinition, CDMEntity, CDMField, CDMRelationship

if TYPE_CHECKING:
    from geaidataserver.db.database import Database


class CDMRepository:
    """Repository for CDM definitions using Microsoft CDM SDK.

    Sources (in priority order):
    1. Database (if registered)
    2. CDM files via Microsoft SDK (source of truth)

    When a pack is requested and found in files but not in DB,
    it gets automatically registered in DB.
    """

    _instance: "CDMRepository | None" = None

    def __init__(self, cdm_dir: Path | None = None, db: "Database | None" = None):
        """Initialize repository.

        Args:
            cdm_dir: Directory containing CDM definition files
            db: Database instance for persistence
        """
        if cdm_dir is None:
            # repo/repository.py -> cdm/repo -> cdm -> geaidataserver -> server -> project_root
            cdm_dir = Path(__file__).parent.parent.parent.parent.parent / "data" / "CDM"
        self._cdm_dir = cdm_dir
        self._db = db
        self._corpus: CdmCorpusDefinition | None = None

    @classmethod
    def get_instance(cls, cdm_dir: Path | None = None, db: "Database | None" = None) -> "CDMRepository":
        """Get singleton instance."""
        if cls._instance is None:
            cls._instance = cls(cdm_dir, db)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton instance."""
        cls._instance = None

    def set_db(self, db: "Database") -> None:
        """Set database instance."""
        self._db = db

    @property
    def cdm_dir(self) -> Path:
        """Get CDM directory path."""
        return self._cdm_dir

    def _get_corpus(self) -> CdmCorpusDefinition:
        """Get or create CDM corpus."""
        if self._corpus is None:
            self._corpus = CdmCorpusDefinition()
            self._corpus.storage.mount('local', LocalAdapter(root=str(self._cdm_dir)))
            self._corpus.storage.default_namespace = 'local'
        return self._corpus

    def list_packs(self) -> list[str]:
        """List all available CDM packs.

        Returns:
            List of pack identifiers as 'name@version'
        """
        import re

        if not self._cdm_dir.exists():
            return []

        exclude = {'cdmfoundation', 'core', 'extensions'}
        packs = []

        # Regular packs (depth 1)
        for f in self._cdm_dir.glob('*/*.manifest.cdm.json'):
            pack_dir = f.parent.name
            if pack_dir in exclude or pack_dir == 'manifests':
                continue

            filename = f.stem.replace('.manifest.cdm', '')
            match = re.search(r'\.(\d+\.\d+(?:\.\d+)?)$', filename)
            if match:
                packs.append(f'{pack_dir}@{match.group(1)}')

        # Accelerators in manifests/
        manifests_dir = self._cdm_dir / 'manifests'
        if manifests_dir.exists():
            for f in manifests_dir.glob('*.manifest.cdm.json'):
                filename = f.stem.replace('.manifest.cdm', '')
                match = re.match(r'([a-zA-Z]+)\.(\d+\.\d+(?:\.\d+)?)$', filename)
                if match:
                    packs.append(f'{match.group(1)}@{match.group(2)}')

        return sorted(set(packs))

    def get_pack(self, name: str, version: str) -> CDMDefinition | None:
        """Get a CDM pack by name and version.

        Priority:
        1. Database (if available and pack exists)
        2. Microsoft CDM files

        Args:
            name: Pack name (e.g., "Retail", "FinancialServices")
            version: Version (e.g., "1.0")

        Returns:
            CDMDefinition or None if not found
        """
        # 1. Try database first
        if self._db:
            db_pack = self._db.get_cdm_pack_definition(name, version)
            if db_pack and db_pack.get("definition"):
                return self._dict_to_cdm(db_pack["definition"])

        # 2. Load from files
        return self._load_pack_sync(name, version)

    def _load_pack_sync(self, name: str, version: str) -> CDMDefinition | None:
        """Load pack synchronously, handling event loop context."""
        try:
            asyncio.get_running_loop()
            # Inside async context - run in thread pool
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(
                    lambda: asyncio.run(self._load_pack_async(name, version))
                )
                return future.result()
        except RuntimeError:
            # No running loop - safe to use asyncio.run()
            return asyncio.run(self._load_pack_async(name, version))

    async def _load_pack_async(self, name: str, version: str) -> CDMDefinition | None:
        """Load a CDM pack from files."""
        import re

        corpus = self._get_corpus()
        manifest_path = self._find_manifest_path(name, version)

        if not manifest_path:
            return None

        try:
            rel_path = manifest_path.relative_to(self._cdm_dir)
            manifest = await corpus.fetch_object_async(f'local:/{rel_path}')

            if manifest and isinstance(manifest, CdmManifestDefinition):
                return await self._manifest_to_cdm(manifest, name, version)
        except Exception:
            return None

        return None

    def _find_manifest_path(self, name: str, version: str) -> Path | None:
        """Find manifest file path for pack@version."""
        import re

        # Regular packs (e.g., Retail, FinancialServices)
        for f in self._cdm_dir.glob('*/*.manifest.cdm.json'):
            pack_dir = f.parent.name
            if pack_dir != name:
                continue
            filename = f.stem.replace('.manifest.cdm', '')
            match = re.search(r'\.(\d+\.\d+(?:\.\d+)?)$', filename)
            if match and match.group(1) == version:
                return f

        # Accelerators in manifests/
        manifests_dir = self._cdm_dir / 'manifests'
        if manifests_dir.exists():
            for f in manifests_dir.glob('*.manifest.cdm.json'):
                filename = f.stem.replace('.manifest.cdm', '')
                match = re.match(r'([a-zA-Z]+)\.(\d+\.\d+(?:\.\d+)?)$', filename)
                if match and match.group(1) == name and match.group(2) == version:
                    return f

        return None

    async def _manifest_to_cdm(self, manifest: CdmManifestDefinition, pack_name: str, version: str) -> CDMDefinition:
        """Convert Microsoft CDM manifest to our CDMDefinition."""
        entities = []

        # Recursively load entities from manifest and sub-manifests
        await self._collect_entities(manifest, pack_name, entities)

        # Infer relationships from entity fields
        relationships = self._infer_relationships(pack_name, entities) if entities else []

        return CDMDefinition(
            name=pack_name,
            version=version,
            entities=entities,
            relationships=relationships,
            description=manifest.explanation,
        )

    async def _collect_entities(self, manifest: CdmManifestDefinition, pack_name: str, entities: list[CDMEntity], subdomain: str | None = None) -> None:
        """Recursively collect entities from manifest and sub-manifests."""
        current_subdomain = subdomain or manifest.manifest_name

        # Load entities from this manifest
        for entity_decl in manifest.entities or []:
            try:
                entity_def = await manifest.ctx.corpus.fetch_object_async(
                    entity_decl.entity_path,
                    manifest
                )
                if entity_def and isinstance(entity_def, CdmEntityDefinition):
                    # ref = Pack.Subdomain.EntityName
                    ref = f"{pack_name}.{current_subdomain}.{entity_def.entity_name}"
                    cdm_entity = self._entity_to_cdm(entity_def, ref)
                    entities.append(cdm_entity)
            except Exception:
                continue

        # Recurse into sub-manifests
        for sub_decl in manifest.sub_manifests or []:
            try:
                sub_manifest = await manifest.ctx.corpus.fetch_object_async(
                    sub_decl.definition,
                    manifest
                )
                if sub_manifest and isinstance(sub_manifest, CdmManifestDefinition):
                    await self._collect_entities(sub_manifest, pack_name, entities, sub_manifest.manifest_name)
            except Exception:
                continue

    def _entity_to_cdm(self, entity: CdmEntityDefinition, ref: str) -> CDMEntity:
        """Convert Microsoft CDM entity to our CDMEntity."""
        fields = []

        # Get attributes (may be nested in attribute groups)
        for attr in entity.attributes or []:
            fields.extend(self._extract_fields(attr))

        return CDMEntity(
            name=entity.entity_name,
            ref=ref,
            fields=fields,
            description=entity.description,
            extends_entity=entity.extends_entity.named_reference if entity.extends_entity else None,
            source_name=entity.source_name,
        )

    def _extract_fields(self, attr: Any) -> list[CDMField]:
        """Extract fields from attribute, handling nested groups."""
        fields = []

        # Check if it's an attribute group reference
        if hasattr(attr, 'explicit_reference'):
            ref = attr.explicit_reference
            if hasattr(ref, 'members'):
                for member in ref.members:
                    fields.extend(self._extract_fields(member))
        elif hasattr(attr, 'name'):
            # It's a type attribute
            field = CDMField(
                name=attr.name,
                type=self._get_attr_type(attr),
                nullable=getattr(attr, 'is_nullable', True) if hasattr(attr, 'is_nullable') else True,
                primary_key=self._is_primary_key(attr),
                description=getattr(attr, 'description', None),
            )
            fields.append(field)

        return fields

    def _get_attr_type(self, attr: Any) -> str:
        """Get attribute type from CDM attribute."""
        if hasattr(attr, 'data_type'):
            dt = attr.data_type
            if hasattr(dt, 'named_reference'):
                type_name = dt.named_reference.lower()
                type_map = {
                    'string': 'string',
                    'integer': 'integer',
                    'int': 'integer',
                    'decimal': 'number',
                    'double': 'number',
                    'boolean': 'boolean',
                    'bool': 'boolean',
                    'datetime': 'datetime',
                    'date': 'date',
                    'entityid': 'string',
                    'guid': 'string',
                }
                return type_map.get(type_name, 'string')
        return 'string'

    def _is_primary_key(self, attr: Any) -> bool:
        """Check if attribute is primary key."""
        if hasattr(attr, 'purpose'):
            purpose = attr.purpose
            if hasattr(purpose, 'named_reference'):
                return purpose.named_reference == 'identifiedBy'
        return False

    def _infer_relationships(
        self,
        pack_name: str,
        entities: list[CDMEntity],
    ) -> list[CDMRelationship]:
        """Infer relationships from *Ref and *_id fields."""
        relationships = []
        entity_names = {e.name for e in entities}

        for entity in entities:
            for field in entity.fields:
                related_entity = None

                if field.name.endswith("Ref"):
                    related = field.name[:-3]
                    related_entity = related[0].upper() + related[1:]
                elif field.name.endswith("_id") and field.name != "id":
                    related = field.name[:-3]
                    parts = related.split("_")
                    related_entity = "".join(p.capitalize() for p in parts)
                elif field.name.endswith("Id") and field.name != "Id":
                    related = field.name[:-2]
                    related_entity = related

                if related_entity and related_entity in entity_names:
                    rel_name = self._derive_relationship_name(related_entity, entity.name)
                    relationships.append(CDMRelationship(
                        name=rel_name,
                        from_entity=related_entity,
                        to_entity=entity.name,
                        from_field="id",
                        to_field=field.name,
                        cardinality="ONE_TO_MANY",
                    ))

        return relationships

    def _derive_relationship_name(self, from_entity: str, to_entity: str) -> str:
        """Derive relationship name from entity names."""
        result = []
        for i, char in enumerate(to_entity):
            if char.isupper() and i > 0:
                result.append("_")
            result.append(char.upper())
        return "HAS_" + "".join(result)

    def get_entity(self, ref: str, version: str | None = None) -> CDMEntity | None:
        """Get a CDM entity by reference.

        Args:
            ref: Entity reference (e.g., "Retail.Customer")
            version: Optional version filter

        Returns:
            CDMEntity or None if not found
        """
        parts = ref.rsplit(".", 1)
        if len(parts) != 2:
            return None

        pack_name = parts[0]
        entity_name = parts[1]

        cdm = self.get_pack(pack_name, version)
        if not cdm:
            return None

        return cdm.get_entity(entity_name)

    def pack_exists(self, name: str, version: str | None = None) -> bool:
        """Check if a CDM pack exists."""
        return self.get_pack(name, version) is not None

    def entity_exists(self, ref: str, version: str | None = None) -> bool:
        """Check if a CDM entity exists."""
        return self.get_entity(ref, version) is not None

    def _dict_to_cdm(self, data: dict[str, Any]) -> CDMDefinition:
        """Convert dict to CDMDefinition."""
        entities = []
        relationships = []

        for entity_data in data.get("entities", []):
            fields = [
                CDMField(
                    name=f["name"],
                    type=f.get("type", "string"),
                    nullable=f.get("nullable", True),
                    primary_key=f.get("primary_key", False),
                    description=f.get("description"),
                )
                for f in entity_data.get("fields", [])
            ]

            entities.append(CDMEntity(
                name=entity_data["name"],
                ref=entity_data.get("ref", f"{data['name']}.{entity_data['name']}"),
                fields=fields,
                description=entity_data.get("description"),
                extends_entity=entity_data.get("extends_entity"),
                source_name=entity_data.get("source_name"),
            ))

        for rel_data in data.get("relationships", []):
            relationships.append(CDMRelationship(
                name=rel_data["name"],
                from_entity=rel_data["from_entity"],
                to_entity=rel_data["to_entity"],
                from_field=rel_data.get("from_field", "id"),
                to_field=rel_data["to_field"],
                cardinality=rel_data.get("cardinality", "ONE_TO_MANY"),
            ))

        return CDMDefinition(
            name=data["name"],
            version=data.get("version", "1.0.0"),
            entities=entities,
            relationships=relationships,
            description=data.get("description"),
        )

    def _cdm_to_dict(self, cdm: CDMDefinition) -> dict[str, Any]:
        """Convert CDMDefinition to dict for serialization."""
        return {
            "name": cdm.name,
            "version": cdm.version,
            "description": cdm.description,
            "entities": [
                {
                    "name": e.name,
                    "ref": e.ref,
                    "description": e.description,
                    "extends_entity": e.extends_entity,
                    "source_name": e.source_name,
                    "fields": [
                        {
                            "name": f.name,
                            "type": f.type,
                            "nullable": f.nullable,
                            "primary_key": f.primary_key,
                            "description": f.description,
                        }
                        for f in e.fields
                    ],
                }
                for e in cdm.entities
            ],
            "relationships": [
                {
                    "name": r.name,
                    "from_entity": r.from_entity,
                    "to_entity": r.to_entity,
                    "from_field": r.from_field,
                    "to_field": r.to_field,
                    "cardinality": r.cardinality,
                }
                for r in cdm.relationships
            ],
        }


def get_cdm_repository() -> CDMRepository:
    """Get the global CDM repository instance."""
    return CDMRepository.get_instance()
