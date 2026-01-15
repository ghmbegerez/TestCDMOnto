"""CDM internal models.

Unified models for Common Data Model operations.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CDMField:
    """A field in a CDM entity."""

    name: str
    type: str  # string, integer, number, boolean, datetime, date
    nullable: bool = True
    primary_key: bool = False
    description: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "type": self.type,
            "nullable": self.nullable,
            "primary_key": self.primary_key,
            "description": self.description,
        }


@dataclass
class CDMRelationship:
    """A relationship between CDM entities."""

    name: str
    from_entity: str
    to_entity: str
    from_field: str = "id"
    to_field: str = ""
    cardinality: str = "ONE_TO_MANY"

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "from_entity": self.from_entity,
            "to_entity": self.to_entity,
            "from_field": self.from_field,
            "to_field": self.to_field,
            "cardinality": self.cardinality,
        }


@dataclass
class CDMEntity:
    """A CDM entity definition."""

    name: str
    ref: str
    fields: list[CDMField] = field(default_factory=list)
    description: str | None = None
    extends: str | None = None
    version: str = "1.0.0"

    @property
    def table_name(self) -> str:
        """Get SQL table name (snake_case)."""
        result = []
        for i, char in enumerate(self.name):
            if char.isupper() and i > 0:
                result.append("_")
            result.append(char.lower())
        return "".join(result)

    @property
    def primary_key_field(self) -> CDMField | None:
        """Get primary key field."""
        for f in self.fields:
            if f.primary_key:
                return f
        return None

    def get_field(self, name: str) -> CDMField | None:
        """Get field by name."""
        for f in self.fields:
            if f.name == name:
                return f
        return None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "ref": self.ref,
            "version": self.version,
            "description": self.description,
            "extends": self.extends,
            "table_name": self.table_name,
            "fields": [f.to_dict() for f in self.fields],
        }

    def to_schema(self) -> dict[str, Any]:
        """Convert to JSON schema format."""
        properties = {}
        for f in self.fields:
            properties[f.name] = {
                "type": f.type,
                "nullable": f.nullable,
                "primary_key": f.primary_key,
            }
        return {"properties": properties}


@dataclass
class CDMPack:
    """A CDM pack (collection of related entities)."""

    name: str
    version: str
    entities: list[CDMEntity] = field(default_factory=list)
    relationships: list[CDMRelationship] = field(default_factory=list)
    description: str | None = None

    def get_entity(self, name: str) -> CDMEntity | None:
        """Get entity by name."""
        for e in self.entities:
            if e.name == name:
                return e
        return None

    def get_entity_by_ref(self, ref: str) -> CDMEntity | None:
        """Get entity by reference."""
        for e in self.entities:
            if e.ref == ref:
                return e
        return None

    @property
    def entity_names(self) -> list[str]:
        """Get list of entity names."""
        return [e.name for e in self.entities]

    @property
    def entity_refs(self) -> list[str]:
        """Get list of entity references."""
        return [e.ref for e in self.entities]

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "entities": [e.to_dict() for e in self.entities],
            "relationships": [r.to_dict() for r in self.relationships],
        }


@dataclass
class CDMQueryResult:
    """Result of a CDM query."""

    rows: list[dict[str, Any]]
    columns: list[str]
    row_count: int
    has_more: bool = False
    limit: int = 1000
    offset: int = 0


@dataclass
class InstallResult:
    """Result of installing a CDM pack."""

    pack: str
    version: str
    project_id: str
    tables_created: list[str] = field(default_factory=list)
    tables_skipped: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)  # (table_name, error_message)

    @property
    def status(self) -> str:
        """Get installation status."""
        if self.errors:
            if self.tables_created:
                return "partial"
            return "failed"
        return "installed"

    @property
    def success(self) -> bool:
        """True if no critical errors occurred."""
        return len(self.errors) == 0

    @property
    def partial(self) -> bool:
        """True if some tables were created but errors occurred."""
        return len(self.tables_created) > 0 and len(self.errors) > 0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "pack": self.pack,
            "version": self.version,
            "project_id": self.project_id,
            "tables_created": self.tables_created,
            "tables_skipped": self.tables_skipped,
            "errors": [{"table": t, "error": e} for t, e in self.errors],
            "status": self.status,
            "success": self.success,
        }
