"""Ontology internal models.

Models for the semantic layer built on top of CDM.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ObjectType:
    """An ontology object type (backed by CDM entity)."""

    ref: str  # e.g., "cross.ontology.Customer"
    version: str
    backed_by_cdm: str  # CDM entity reference
    properties: dict[str, Any] = field(default_factory=dict)
    table_name: str = ""
    description: str | None = None

    @property
    def name(self) -> str:
        """Get object type name from ref."""
        return self.ref.rsplit(".", 1)[-1]

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "ref": self.ref,
            "version": self.version,
            "backed_by_cdm": self.backed_by_cdm,
            "properties": self.properties,
            "table_name": self.table_name,
            "description": self.description,
        }


@dataclass
class RelationshipType:
    """An ontology relationship type (derived from CDM)."""

    ref: str  # e.g., "HAS_ORDERS"
    version: str
    from_object: str  # Source ObjectType ref
    to_object: str  # Target ObjectType ref
    cardinality: str = "many-to-many"
    derived_by: dict[str, Any] | None = None  # Query/rule to derive
    description: str | None = None

    @property
    def name(self) -> str:
        """Get relationship name from ref."""
        return self.ref.rsplit(".", 1)[-1]

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "ref": self.ref,
            "version": self.version,
            "from_object": self.from_object,
            "to_object": self.to_object,
            "cardinality": self.cardinality,
            "derived_by": self.derived_by,
            "description": self.description,
        }


@dataclass
class OntologyPack:
    """An ontology pack (generated from CDM pack)."""

    name: str
    version: str
    object_types: list[ObjectType] = field(default_factory=list)
    relationship_types: list[RelationshipType] = field(default_factory=list)
    description: str | None = None

    def get_object_type(self, ref: str) -> ObjectType | None:
        """Get object type by reference."""
        for ot in self.object_types:
            if ot.ref == ref:
                return ot
        return None

    def get_relationship_type(self, ref: str) -> RelationshipType | None:
        """Get relationship type by reference."""
        for rt in self.relationship_types:
            if rt.ref == ref:
                return rt
        return None

    @property
    def object_type_refs(self) -> list[str]:
        """Get list of object type references."""
        return [ot.ref for ot in self.object_types]

    @property
    def relationship_type_refs(self) -> list[str]:
        """Get list of relationship type references."""
        return [rt.ref for rt in self.relationship_types]

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "object_types": {ot.ref: ot.to_dict() for ot in self.object_types},
            "relationship_types": {rt.ref: rt.to_dict() for rt in self.relationship_types},
        }


@dataclass
class ActionContract:
    """An action contract definition."""

    id: str
    ref: str  # e.g., "retail.actions.ApplyPromo"
    version: str
    target_object: str  # Target ObjectType ref
    description: str
    parameters: dict[str, str]  # param_name -> type
    handler_ref: str  # e.g., "vault://handlers/..."
    project_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "ref": self.ref,
            "version": self.version,
            "target_object": self.target_object,
            "description": self.description,
            "parameters": self.parameters,
            "handler_ref": self.handler_ref,
            "project_id": self.project_id,
            "metadata": self.metadata,
        }


@dataclass
class ActionResult:
    """Result of executing an action."""

    success: bool
    result: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class TraversalResult:
    """Result of ontology graph traversal."""

    objects: list[dict[str, Any]] = field(default_factory=list)
    total: int = 0
