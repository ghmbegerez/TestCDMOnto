"""CDM (Common Data Model) models."""

from typing import Any

from pydantic import BaseModel, Field


class CDMPackInstall(BaseModel):
    """Request to install a CDM pack."""

    pack: str = Field(..., description="Pack name (e.g., cross.retail)")
    version: str = Field(..., description="Pack version (e.g., 1.0.0)")


class CDMPack(BaseModel):
    """CDM Pack response model."""

    id: str = Field(..., description="Pack identifier")
    name: str = Field(..., description="Pack name")
    version: str = Field(..., description="Pack version")
    description: str = Field("", description="Pack description")
    entities: list[str] = Field(default_factory=list, description="Entity references in pack")


class CDMPackList(BaseModel):
    """List of CDM packs."""

    packs: list[CDMPack] = Field(default_factory=list)


class CDMEntityCreate(BaseModel):
    """Request to register a CDM entity extension."""

    ref: str = Field(..., description="Entity reference (e.g., retail.commercial.SalesOrder)")
    schema_def: dict[str, Any] = Field(..., alias="schema", description="Entity schema definition")
    extends: str | None = Field(None, description="Parent entity reference")
    version_extends: str | None = Field(None, description="Parent entity version")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Entity metadata")

    class Config:
        populate_by_name = True


class CDMEntity(BaseModel):
    """CDM Entity response model."""

    id: str = Field(..., description="Entity identifier")
    ref: str = Field(..., description="Entity reference")
    version: str = Field(..., description="Entity version")
    schema_def: dict[str, Any] = Field(..., alias="schema", description="Entity schema")
    extends: str | None = Field(None, description="Parent entity reference")
    version_extends: str | None = Field(None, description="Parent entity version")
    metadata: dict[str, Any] = Field(default_factory=dict)

    class Config:
        populate_by_name = True
