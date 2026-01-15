"""Ontology API router."""

from fastapi import APIRouter, HTTPException, Query

from geaidataserver.models.ontology import (
    OntologyPack as OntologyPackResponse,
    OntologyPackList,
    OntologyPackInstall,
    ObjectType as ObjectTypeResponse,
    RelationshipType as RelationshipTypeResponse,
    ActionContract as ActionContractResponse,
    ActionContractCreate,
    ActionExecute,
    ActionExecuteResult,
    OntologyTraverseRequest,
    OntologyTraverseResult,
)
from geaidataserver.db import get_db
from geaidataserver.ontology.services.ontology_service import OntologyService

router = APIRouter(tags=["Ontology"])

# Internal services
_ontology = OntologyService()


def _init_service() -> OntologyService:
    """Get Ontology service with DB connection."""
    db = get_db()
    _ontology.set_db(db)
    return _ontology


@router.get("/ontology/packs", response_model=OntologyPackList)
async def list_ontology_packs(
    pack: str | None = Query(None),
    version: str | None = Query(None),
) -> OntologyPackList:
    """List available ontology packs (generated from CDM)."""
    ontology = _init_service()
    packs_data = ontology.list_packs()

    packs = []
    for p in packs_data:
        if pack and p["name"] != pack:
            continue
        if version and p["version"] != version:
            continue

        packs.append(OntologyPackResponse(
            id=p["id"],
            name=p["name"],
            version=p["version"],
            description=p.get("description", ""),
            object_types=p.get("object_types", []),
            relationship_types=p.get("relationship_types", []),
        ))

    return OntologyPackList(packs=packs)


@router.post("/projects/{project_id}/ontology/packs:install")
async def install_ontology_pack(project_id: str, request: OntologyPackInstall) -> dict:
    """Install an ontology pack (generated from CDM)."""
    ontology = _init_service()

    try:
        result = ontology.install_pack(project_id, request.pack, request.version)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return result


@router.get("/projects/{project_id}/ontology/objectTypes/{ref:path}", response_model=ObjectTypeResponse)
async def get_object_type(
    project_id: str,
    ref: str,
    version: str = Query(...),
) -> ObjectTypeResponse:
    """Get an ontology object type (generated from CDM)."""
    ontology = _init_service()

    obj_type = ontology.get_object_type(ref, version)
    if not obj_type:
        raise HTTPException(status_code=404, detail=f"Object type {ref} not found")

    return ObjectTypeResponse(
        id=obj_type.ref,
        ref=obj_type.ref,
        version=obj_type.version,
        backed_by_cdm=obj_type.backed_by_cdm,
        properties=obj_type.properties,
    )


@router.get("/projects/{project_id}/ontology/relationshipTypes/{ref:path}", response_model=RelationshipTypeResponse)
async def get_relationship_type(
    project_id: str,
    ref: str,
    version: str = Query(...),
) -> RelationshipTypeResponse:
    """Get an ontology relationship type (generated from CDM)."""
    ontology = _init_service()

    rel_type = ontology.get_relationship_type(ref, version)
    if not rel_type:
        raise HTTPException(status_code=404, detail=f"Relationship type {ref} not found")

    return RelationshipTypeResponse(
        id=rel_type.ref,
        ref=rel_type.ref,
        version=rel_type.version,
        from_object=rel_type.from_object,
        to_object=rel_type.to_object,
        cardinality=rel_type.cardinality,
        derived_by=rel_type.derived_by,
    )


@router.post("/projects/{project_id}/ontology:traverse", response_model=OntologyTraverseResult)
async def traverse_ontology(project_id: str, request: OntologyTraverseRequest) -> OntologyTraverseResult:
    """Traverse ontology graph using SQL-based relationships."""
    ontology = _init_service()

    try:
        result = ontology.traverse(
            project_id=project_id,
            start_type=request.start_type,
            start_id=request.start_id,
            relationship=request.relationship,
            direction=request.direction,
            limit=request.limit,
        )
        return OntologyTraverseResult(
            objects=result.objects,
            total=result.total,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/ontology/actions:register", response_model=ActionContractResponse)
async def register_action(request: ActionContractCreate) -> ActionContractResponse:
    """Register an action contract."""
    ontology = _init_service()

    try:
        action = ontology.register_action(
            ref=request.ref,
            version=request.version_ref,
            target_object=request.target_object,
            description=request.description,
            parameters=request.parameters,
            handler_ref=request.handler_ref,
            project_id=request.project_id,
            metadata=request.metadata,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return ActionContractResponse(
        id=action.id,
        ref=action.ref,
        version_ref=action.version,
        target_object=action.target_object,
        version_target=request.version_target,
        description=action.description,
        parameters=action.parameters,
        handler_ref=action.handler_ref,
        metadata=action.metadata,
    )


@router.post("/ontology/actions/{action_id}:execute", response_model=ActionExecuteResult)
async def execute_action(action_id: str, request: ActionExecute) -> ActionExecuteResult:
    """Execute an action contract."""
    ontology = _init_service()

    try:
        result = ontology.execute_action(
            action_id=action_id,
            target_id=request.object_id,
            parameters=request.parameters,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return ActionExecuteResult(
        success=result.success,
        result=result.result,
        error=result.error,
    )
