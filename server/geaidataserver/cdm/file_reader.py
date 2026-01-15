"""CDM File Reader - reads CDM packs from Microsoft CDM SDK files.

This module handles reading CDM definitions from the filesystem using
the Microsoft CDM SDK. It is used by CDMRepository as the last resort
when a pack is not found in cache or database.
"""

import asyncio
import concurrent.futures
import re
from pathlib import Path
from typing import Any

from cdm.objectmodel import CdmCorpusDefinition, CdmManifestDefinition, CdmEntityDefinition
from cdm.storage import LocalAdapter

from geaidataserver.cdm.internals.models import (
    CDMPack,
    CDMEntity,
    CDMField,
    CDMRelationship,
)


class CDMFileReader:
    """Reads CDM packs from Microsoft CDM SDK files.

    This class handles:
    - Finding manifest files by pack name and version
    - Loading entities using the CDM SDK
    - Converting CDM SDK objects to our domain models
    - Inferring relationships from entity fields
    """

    # Directories to exclude from pack listing
    EXCLUDE_DIRS = {'cdmfoundation', 'core', 'extensions'}

    def __init__(self, cdm_dir: Path | str | None = None):
        """Initialize reader.

        Args:
            cdm_dir: Directory containing CDM definition files.
                     If None, uses default location.
        """
        if cdm_dir is None:
            # Default: project_root/data/cdm/schemaDocuments
            cdm_dir = Path(__file__).parent.parent.parent.parent / "data" / "cdm" / "schemaDocuments"
        self._cdm_dir = Path(cdm_dir)
        self._corpus: CdmCorpusDefinition | None = None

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

    # -------------------------------------------------------------------------
    # Public API
    # -------------------------------------------------------------------------

    def list_available_packs(self) -> list[str]:
        """List all available CDM packs in the filesystem.

        Returns:
            List of pack identifiers as 'name@version'
        """
        if not self._cdm_dir.exists():
            return []

        packs = []

        # Regular packs (depth 1)
        for f in self._cdm_dir.glob('*/*.manifest.cdm.json'):
            pack_dir = f.parent.name
            if pack_dir in self.EXCLUDE_DIRS or pack_dir == 'manifests':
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

    def read_pack(self, name: str, version: str) -> CDMPack | None:
        """Read a CDM pack from files.

        Args:
            name: Pack name (e.g., "FinancialServices")
            version: Version (e.g., "1.0")

        Returns:
            CDMPack or None if not found
        """
        return self._load_pack_sync(name, version)

    def pack_exists(self, name: str, version: str) -> bool:
        """Check if a pack exists in the filesystem."""
        return self._find_manifest_path(name, version) is not None

    # -------------------------------------------------------------------------
    # Internal - Sync/Async Handling
    # -------------------------------------------------------------------------

    def _load_pack_sync(self, name: str, version: str) -> CDMPack | None:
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

    async def _load_pack_async(self, name: str, version: str) -> CDMPack | None:
        """Load a CDM pack from files asynchronously."""
        corpus = self._get_corpus()
        manifest_path = self._find_manifest_path(name, version)

        if not manifest_path:
            return None

        try:
            rel_path = manifest_path.relative_to(self._cdm_dir)
            manifest = await corpus.fetch_object_async(f'local:/{rel_path}')

            if manifest and isinstance(manifest, CdmManifestDefinition):
                return await self._manifest_to_pack(manifest, name, version)
        except Exception:
            return None

        return None

    # -------------------------------------------------------------------------
    # Internal - Manifest Finding
    # -------------------------------------------------------------------------

    def _find_manifest_path(self, name: str, version: str) -> Path | None:
        """Find manifest file path for pack@version."""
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

    # -------------------------------------------------------------------------
    # Internal - Manifest to Pack Conversion
    # -------------------------------------------------------------------------

    async def _manifest_to_pack(
        self,
        manifest: CdmManifestDefinition,
        pack_name: str,
        version: str,
    ) -> CDMPack:
        """Convert Microsoft CDM manifest to CDMPack."""
        entities: list[CDMEntity] = []

        # Recursively load entities from manifest and sub-manifests
        await self._collect_entities(manifest, pack_name, entities)

        # Infer relationships from entity fields
        relationships = self._infer_relationships(pack_name, entities) if entities else []

        return CDMPack(
            name=pack_name,
            version=version,
            entities=entities,
            relationships=relationships,
            description=manifest.explanation,
        )

    async def _collect_entities(
        self,
        manifest: CdmManifestDefinition,
        pack_name: str,
        entities: list[CDMEntity],
        subdomain: str | None = None,
    ) -> None:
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
                    await self._collect_entities(
                        sub_manifest,
                        pack_name,
                        entities,
                        sub_manifest.manifest_name
                    )
            except Exception:
                continue

    # -------------------------------------------------------------------------
    # Internal - Entity Conversion
    # -------------------------------------------------------------------------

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
            extends=entity.extends_entity.named_reference if entity.extends_entity else None,
            version="1.0",  # Default version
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

    # -------------------------------------------------------------------------
    # Internal - Relationship Inference
    # -------------------------------------------------------------------------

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
