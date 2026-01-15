"""Ontology models."""

from typing import Any

from pydantic import BaseModel, Field


class OntologyPack(BaseModel):
    """Ontology Pack."""

    id: str = Field(..., description="Pack identifier")
    name: str = Field(..., description="Pack name (e.g., cross.retail)")
    version: str = Field(..., description="Pack version")
    description: str = Field("", description="Pack description")
    object_types: list[str] = Field(default_factory=list, description="Object types in pack")
    relationship_types: list[str] = Field(default_factory=list, description="Relationship types in pack")


class OntologyPackList(BaseModel):
    """List of ontology packs."""

    packs: list[OntologyPack] = Field(default_factory=list)


class OntologyPackInstall(BaseModel):
    """Request to install an ontology pack."""

    pack: str = Field(..., description="Pack name (e.g., cross.retail)")
    version: str = Field(..., description="Pack version (e.g., 1.0.0)")


class ObjectType(BaseModel):
    """Ontology Object Type."""

    id: str = Field(..., description="Object type identifier")
    ref: str = Field(..., description="Object type reference (e.g., cross.ontology.Customer)")
    version: str = Field(..., description="Object type version")
    backed_by_cdm: str = Field(..., description="Backing CDM entity reference")
    properties: dict[str, Any] = Field(default_factory=dict, description="Object properties")
    metadata: dict[str, Any] = Field(default_factory=dict)


class RelationshipType(BaseModel):
    """Ontology Relationship Type."""

    id: str = Field(..., description="Relationship type identifier")
    ref: str = Field(..., description="Relationship reference")
    version: str = Field(..., description="Relationship version")
    from_object: str = Field(..., description="Source object type")
    to_object: str = Field(..., description="Target object type")
    cardinality: str = Field("many-to-many", description="Relationship cardinality")
    derived_by: dict[str, Any] | None = Field(None, description="Derivation rule")
    metadata: dict[str, Any] = Field(default_factory=dict)


class ActionContractCreate(BaseModel):
    """Request to register an action contract."""

    project_id: str | None = Field(None, description="Project ID (optional, defaults to global)")
    ref: str = Field(..., description="Action reference (e.g., retail.actions.ApplyPromo)")
    version_ref: str = Field(..., description="Action version")
    target_object: str = Field(..., description="Target ontology object type")
    version_target: str = Field(..., description="Target object version")
    description: str = Field(..., description="Action description")
    parameters: dict[str, str] = Field(..., description="Parameter name to type mapping")
    handler_ref: str = Field(..., description="Handler reference (vault://...)")
    metadata: dict[str, Any] = Field(default_factory=dict)


class ActionContract(BaseModel):
    """Action Contract response model."""

    id: str = Field(..., description="Action identifier")
    ref: str = Field(..., description="Action reference")
    version_ref: str = Field(..., description="Action version")
    target_object: str = Field(..., description="Target ontology object type")
    version_target: str = Field(..., description="Target object version")
    description: str = Field(..., description="Action description")
    parameters: dict[str, str] = Field(default_factory=dict)
    handler_ref: str = Field(..., description="Handler reference")
    metadata: dict[str, Any] = Field(default_factory=dict)


class ActionExecute(BaseModel):
    """Request to execute an action."""

    object_id: str = Field(..., description="Target object identifier")
    parameters: dict[str, Any] = Field(..., description="Action parameters")


class ActionExecuteResult(BaseModel):
    """Action execution result."""

    success: bool = Field(..., description="Whether action succeeded")
    result: dict[str, Any] = Field(default_factory=dict, description="Execution result")
    error: str | None = Field(None, description="Error message if failed")


class OntologyTraverseRequest(BaseModel):
    """Request for ontology traversal."""

    start_type: str = Field(..., description="Start object type")
    start_id: str = Field(..., description="Start object ID")
    relationship: str = Field(..., description="Relationship to traverse")
    direction: str = Field("outgoing", description="Traversal direction")
    filters: dict[str, Any] = Field(default_factory=dict)
    limit: int = Field(100, description="Maximum results")


class OntologyTraverseResult(BaseModel):
    """Ontology traversal result."""

    objects: list[dict[str, Any]] = Field(default_factory=list)
    total: int = Field(0, description="Total matching objects")
