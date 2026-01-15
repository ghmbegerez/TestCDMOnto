"""CDM models."""

from typing import Any
from pydantic import BaseModel, Field


class CDMPack(BaseModel):
    """CDM Pack model representing a package of CDM entities."""

    name: str = Field(..., description="Pack name (e.g., cross.retail)")
    version: str = Field(..., description="Semantic version (e.g., 1.0.0)")
    description: str | None = Field(None, description="Pack description")
    entities: list[str] = Field(default_factory=list, description="Entity references in pack")
    dependencies: list[str] = Field(default_factory=list, description="Dependent packs")


class CDMEntity(BaseModel):
    """CDM Entity model representing a data model entity."""

    ref: str = Field(..., description="Entity reference (e.g., cross.retail.Customer)")
    version: str = Field(..., description="Entity version")
    extends: str | None = Field(None, description="Parent entity reference")
    version_extends: str | None = Field(None, description="Parent entity version")
    schema_def: dict[str, Any] = Field(default_factory=dict, description="Entity schema definition", alias="schema")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Entity metadata")

    class Config:
        extra = "allow"
        populate_by_name = True
