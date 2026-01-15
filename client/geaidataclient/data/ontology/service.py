"""Ontology service for ontology operations."""

from typing import Any, TYPE_CHECKING

from geaidataclient.data.ontology.models import OntologyPack, ObjectType, RelationshipType, ActionContract
from geaidataclient.data.ontology.graph import OntologyGraphDriver

if TYPE_CHECKING:
    from geaidataclient.http import HTTPClient


class OntologyService:
    """Service for ontology operations.

    Provides methods for:
    - Installing ontology packs
    - Getting object types and relationship types
    - Registering action contracts
    - Creating graph drivers for Cypher queries
    """

    def __init__(self, http: "HTTPClient"):
        self._http = http

    def list_packs(self) -> list[OntologyPack]:
        """List all available ontology packs.

        Returns:
            List of OntologyPack instances
        """
        response = self._http.get("/ontology/packs")
        return [OntologyPack(**p) for p in response.get("packs", [])]

    def pack_exists(self, pack: str, version: str) -> bool:
        """Check if an ontology pack exists.

        Args:
            pack: Pack name
            version: Pack version

        Returns:
            True if pack exists, False otherwise
        """
        try:
            params = {"pack": pack, "version": version}
            response = self._http.get("/ontology/packs", params=params)
            return len(response.get("packs", [])) > 0
        except Exception:
            return False

    def install_pack(
        self,
        project_id: str,
        pack: str,
        version: str,
    ) -> dict[str, Any]:
        """Install an ontology pack in a project.

        Args:
            project_id: Project identifier
            pack: Pack name (e.g., cross.retail)
            version: Pack version (e.g., 1.0.0)

        Returns:
            Installation result
        """
        data = {"pack": pack, "version": version}
        return self._http.post(f"/projects/{project_id}/ontology/packs:install", data=data)

    def get_object_type(
        self,
        project_id: str,
        ref: str,
        version: str,
    ) -> ObjectType:
        """Get an ontology object type.

        Args:
            project_id: Project identifier
            ref: Object type reference (e.g., cross.ontology.Customer)
            version: Object type version

        Returns:
            ObjectType instance
        """
        params = {"version": version}
        response = self._http.get(
            f"/projects/{project_id}/ontology/objectTypes/{ref}",
            params=params,
        )
        return ObjectType(**response)

    def get_relationship_type(
        self,
        project_id: str,
        ref: str,
        version: str,
    ) -> RelationshipType:
        """Get an ontology relationship type.

        Args:
            project_id: Project identifier
            ref: Relationship reference (e.g., cross.ontology.CustomerPlacedOrder)
            version: Relationship version

        Returns:
            RelationshipType instance
        """
        params = {"version": version}
        response = self._http.get(
            f"/projects/{project_id}/ontology/relationshipTypes/{ref}",
            params=params,
        )
        return RelationshipType(**response)

    def register_action(
        self,
        project_id: str,
        ref: str,
        version_ref: str,
        target_object: str,
        version_target: str,
        description: str,
        parameters: dict[str, str],
        handler_ref: str,
        metadata: dict[str, Any] | None = None,
    ) -> ActionContract:
        """Register an action contract for agent empowerment.

        Action contracts define formal tools for business logic execution
        that agents can invoke.

        Args:
            project_id: Project identifier
            ref: Action reference (e.g., retail.actions.ApplyPromo)
            version_ref: Action version
            target_object: Target ontology object type
            version_target: Target object version
            description: Action description
            parameters: Parameter name to type mapping
            handler_ref: Handler reference (vault://, etc.)
            metadata: Additional metadata (optional)

        Returns:
            ActionContract instance

        Example:
            geai.data.ontology.register_action(
                project_id=ps.id,
                ref="retail.actions.ApplyPromo",
                version_ref="1.0.0",
                target_object="cross.ontology.SalesOrder",
                version_target="1.0.0",
                description="Apply promotionCode to an existing order.",
                parameters={"promoCode": "string", "reason": "string"},
                handler_ref="vault://handlers/retail/apply-promo-v1"
            )
        """
        data = {
            "ref": ref,
            "version_ref": version_ref,
            "target_object": target_object,
            "version_target": version_target,
            "description": description,
            "parameters": parameters,
            "handler_ref": handler_ref,
            "metadata": metadata or {},
        }
        response = self._http.post("/ontology/actions:register", data=data)
        return ActionContract(**response)

    def execute_action(
        self,
        action_id: str,
        object_id: str,
        parameters: dict[str, Any],
    ) -> dict[str, Any]:
        """Execute an action contract.

        Args:
            action_id: Action identifier
            object_id: Target object identifier
            parameters: Action parameters

        Returns:
            Execution result
        """
        data = {
            "object_id": object_id,
            "parameters": parameters,
        }
        return self._http.post(f"/ontology/actions/{action_id}:execute", data=data)

    def __call__(
        self,
        project_id: str,
        ontology_scope: str,
        version: str,
    ) -> OntologyGraphDriver:
        """Create an ontology graph driver for Cypher queries.

        Args:
            project_id: Project identifier
            ontology_scope: Ontology scope (e.g., cross)
            version: Ontology version

        Returns:
            OntologyGraphDriver instance

        Example:
            ontology_graph_driver = geai.data.ontology(
                project_id=ps_id,
                ontology_scope="cross",
                version="1.0.0"
            )
            with ontology_graph_driver.session() as session:
                result = session.run(
                    "MATCH (c:Customer {id: $customer_id})-[:PLACED]->(o:SalesOrder) RETURN o",
                    customer_id=customer_id
                )
        """
        return OntologyGraphDriver(
            http=self._http,
            project_id=project_id,
            ontology_scope=ontology_scope,
            version=version,
        )
