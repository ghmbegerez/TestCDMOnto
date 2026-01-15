"""Query models."""

from typing import Any

from pydantic import BaseModel, Field


class SQLQuery(BaseModel):
    """SQL query request."""

    dataset: str = Field(..., description="Dataset name")
    sql: str = Field(..., description="SQL query string")
    params: list[Any] = Field(default_factory=list, description="Query parameters")
    limit: int | None = Field(None, description="Maximum rows to return")
    cursor: str | None = Field(None, description="Pagination cursor")


class SQLQueryResult(BaseModel):
    """SQL query result."""

    rows: list[dict[str, Any]] = Field(default_factory=list, description="Result rows")
    columns: list[str] = Field(default_factory=list, description="Column names")
    row_count: int = Field(0, description="Total row count")
    next_cursor: str | None = Field(None, description="Next page cursor")


class EntityQuery(BaseModel):
    """CDM entity query request."""

    cdm_ref: str = Field(..., description="CDM entity reference")
    where: dict[str, Any] = Field(default_factory=dict, description="Filter conditions")
    select: list[str] = Field(default_factory=list, description="Fields to return")
    limit: int = Field(100, description="Maximum entities to return")
    cursor: str | None = Field(None, description="Pagination cursor")


class EntityQueryResult(BaseModel):
    """Entity query result."""

    entities: list[dict[str, Any]] = Field(default_factory=list)
    total: int = Field(0, description="Total matching entities")
    next_cursor: str | None = Field(None)


class SemanticQuery(BaseModel):
    """Semantic (vector) search request."""

    dataset: str = Field(..., description="Dataset name")
    text: str = Field(..., description="Natural language query")
    limit: int = Field(10, description="Maximum results")
    filters: dict[str, Any] = Field(default_factory=dict, description="Additional filters")


class SemanticResult(BaseModel):
    """Single semantic search result."""

    id: str = Field(..., description="Record identifier")
    score: float = Field(..., description="Similarity score")
    data: dict[str, Any] = Field(default_factory=dict, description="Record data")


class SemanticQueryResult(BaseModel):
    """Semantic query result."""

    results: list[SemanticResult] = Field(default_factory=list)


class CDMQuery(BaseModel):
    """CDM direct query request (for cursor API)."""

    cdm_scope: str = Field(..., description="CDM scope (e.g., Retail)")
    version: str = Field(..., description="CDM version")
    sql: str = Field(..., description="SQL query")
    params: list[Any] = Field(default_factory=list, description="Query parameters")
    limit: int = Field(1000, description="Maximum rows to return (default 1000, max 10000)")
    offset: int = Field(0, description="Number of rows to skip for pagination")


class CDMQueryResult(BaseModel):
    """CDM query result."""

    rows: list[dict[str, Any]] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)
    row_count: int = Field(0)
    has_more: bool = Field(False, description="True if more rows are available")
    limit: int = Field(1000, description="Limit applied to query")
    offset: int = Field(0, description="Offset applied to query")
