"""Ontology models."""

from typing import Any
from pydantic import BaseModel, Field


class OntologyPack(BaseModel):
    """Ontology pack containing object types and relationships."""

    id: str = Field(..., description="Pack identifier")
    name: str = Field(..., description="Pack name (e.g., cross.retail)")
    version: str = Field(..., description="Pack version")
    description: str = Field("", description="Pack description")
    object_types: list[str] = Field(default_factory=list, description="Object types in pack")
    relationship_types: list[str] = Field(default_factory=list, description="Relationship types in pack")


class ObjectType(BaseModel):
    """Ontology object type backed by CDM entity."""

    ref: str = Field(..., description="Object type reference (e.g., cross.ontology.Customer)")
    version: str = Field(..., description="Object type version")
    backed_by: str = Field(..., description="Backing CDM entity reference")
    properties: dict[str, Any] = Field(default_factory=dict, description="Object properties")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Object metadata")


class RelationshipType(BaseModel):
    """Ontology relationship type between object types."""

    ref: str = Field(
        ...,
        description="Relationship reference (e.g., cross.ontology.CustomerPlacedOrder)",
    )
    version: str = Field(..., description="Relationship version")
    from_object: str = Field(..., description="Source object type reference")
    to_object: str = Field(..., description="Target object type reference")
    verb: str = Field(..., description="Relationship verb (e.g., PLACED)")
    derived_by: str | None = Field(
        None,
        description="Derivation rule (e.g., Customer.id == SalesOrder.customerRef)",
    )
    metadata: dict[str, Any] = Field(default_factory=dict, description="Relationship metadata")


class ActionContract(BaseModel):
    """Action contract for agent empowerment.

    Defines business logic tools that agents can execute
    on ontology objects.
    """

    ref: str = Field(..., description="Action reference (e.g., retail.actions.ApplyPromo)")
    version_ref: str = Field(..., description="Action version")
    target_object: str = Field(..., description="Target ontology object type")
    version_target: str = Field(..., description="Target object version")
    description: str = Field(..., description="Action description")
    parameters: dict[str, str] = Field(..., description="Parameter name to type mapping")
    handler_ref: str = Field(
        ...,
        description="Handler reference (e.g., vault://handlers/retail/apply-promo-v1)",
    )
    metadata: dict[str, Any] = Field(default_factory=dict, description="Action metadata")
