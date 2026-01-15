"""CDM API router."""

import logging
import time

from fastapi import APIRouter, HTTPException, Query

from geaidataserver.models.cdm import (
    CDMPack as CDMPackResponse,
    CDMPackList,
    CDMPackInstall,
    CDMEntity as CDMEntityResponse,
    CDMEntityCreate,
)
from geaidataserver.models.query import CDMQuery, CDMQueryResult
from geaidataserver.db import get_db
from geaidataserver.cdm.services.cdm_service import CDMService

router = APIRouter(tags=["CDM"])
logger = logging.getLogger(__name__)

# Internal services
_cdm = CDMService()


def _init_service() -> CDMService:
    """Get CDM service with DB connection."""
    db = get_db()
    _cdm.set_db(db)
    return _cdm


@router.get("/cdm/packs", response_model=CDMPackList)
async def list_packs(
    pack: str | None = Query(None),
    version: str | None = Query(None),
) -> CDMPackList:
    """List available CDM packs."""
    cdm = _init_service()
    packs_data = cdm.list_packs()

    packs = []
    for p in packs_data:
        # Filter by name if specified
        if pack and p["name"] != pack:
            continue
        # Filter by version if specified
        if version and p["version"] != version:
            continue

        packs.append(CDMPackResponse(
            id=p["id"],
            name=p["name"],
            version=p["version"],
            description=p.get("description", ""),
            entities=p.get("entities", []),
        ))

    return CDMPackList(packs=packs)


@router.post("/projects/{project_id}/cdm/packs:install", response_model=CDMPackResponse)
async def install_pack(project_id: str, request: CDMPackInstall) -> CDMPackResponse:
    """Install a CDM pack in a project."""
    cdm = _init_service()

    try:
        result = cdm.install_pack(project_id, request.pack, request.version)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return CDMPackResponse(
        id=f"{result.pack}@{result.version}",
        name=result.pack,
        version=result.version,
        description="",
        entities=result.tables_created,
    )


@router.get("/projects/{project_id}/cdm/entities/{ref:path}", response_model=CDMEntityResponse)
async def get_entity(
    project_id: str,
    ref: str,
    version: str = Query(...),
) -> CDMEntityResponse:
    """Get a CDM entity schema."""
    cdm = _init_service()

    entity = cdm.get_entity(ref, version)
    if not entity:
        raise HTTPException(status_code=404, detail=f"Entity {ref} not found")

    return CDMEntityResponse(
        id=entity.ref,
        ref=entity.ref,
        version=entity.version,
        schema_def=entity.to_schema(),
        extends=entity.extends,
    )


@router.post("/projects/{project_id}/cdm/entities", response_model=CDMEntityResponse)
async def register_entity(project_id: str, request: CDMEntityCreate) -> CDMEntityResponse:
    """Register a CDM entity extension."""
    cdm = _init_service()

    try:
        entity = cdm.register_entity(
            project_id=project_id,
            ref=request.ref,
            schema=request.schema_def,
            extends=request.extends,
            version="1.0.0",
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return CDMEntityResponse(
        id=entity.ref,
        ref=entity.ref,
        version=entity.version,
        schema_def=entity.to_schema(),
        extends=entity.extends,
        version_extends=request.version_extends,
        metadata=request.metadata,
    )


@router.post("/projects/{project_id}/query/cdm", response_model=CDMQueryResult)
async def query_cdm(project_id: str, request: CDMQuery) -> CDMQueryResult:
    """Execute a CDM query."""
    cdm = _init_service()
    start_time = time.time()

    try:
        result = cdm.query(
            project_id=project_id,
            sql=request.sql,
            params=request.params,
            limit=request.limit,
            offset=request.offset,
        )

        elapsed_ms = round((time.time() - start_time) * 1000, 2)
        logger.info(
            "CDM query executed: project=%s scope=%s rows=%d time=%sms",
            project_id,
            request.cdm_scope,
            result.row_count,
            elapsed_ms,
        )

        return CDMQueryResult(
            rows=result.rows,
            columns=result.columns,
            row_count=result.row_count,
            has_more=result.has_more,
            limit=result.limit,
            offset=result.offset,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("CDM query failed: project=%s error=%s", project_id, str(e))
        raise HTTPException(status_code=500, detail=f"Query failed: {e}")
