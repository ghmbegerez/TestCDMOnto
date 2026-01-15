"""CDM service for Common Data Model operations."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from geaidataclient.data.cdm.models import CDMEntity, CDMPack
from geaidataclient.data.cdm.connection import CDMDBConnection

if TYPE_CHECKING:
    from geaidataclient.http import HTTPClient


class CDMService:
    """Service for CDM (Common Data Model) operations.

    Provides methods for:
    - Installing CDM packs
    - Getting CDM entities
    - Registering entity extensions
    - Checking pack/entity existence
    - Creating CDM database connections
    """

    def __init__(self, http: "HTTPClient"):
        self._http = http

    def install_pack(
        self,
        project_id: str,
        pack: str,
        version: str,
    ) -> CDMPack:
        """Install a CDM pack in a project.

        Args:
            project_id: Project identifier
            pack: Pack name (e.g., cross.retail)
            version: Pack version (e.g., 1.0.0)

        Returns:
            Installed CDMPack instance
        """
        data = {"pack": pack, "version": version}
        response = self._http.post(f"/projects/{project_id}/cdm/packs:install", data=data)
        return CDMPack(**response)

    def get(
        self,
        project_id: str,
        ref: str,
        version: str,
    ) -> CDMEntity:
        """Get a CDM entity by reference.

        Args:
            project_id: Project identifier
            ref: Entity reference (e.g., cross.retail.Customer)
            version: Entity version

        Returns:
            CDMEntity instance
        """
        params = {"version": version}
        response = self._http.get(f"/projects/{project_id}/cdm/entities/{ref}", params=params)
        return CDMEntity(**response)

    def exists(
        self,
        project_id: str,
        ref: str,
        version: str,
    ) -> bool:
        """Check if a CDM entity exists.

        Args:
            project_id: Project identifier
            ref: Entity reference
            version: Entity version

        Returns:
            True if entity exists, False otherwise
        """
        try:
            self.get(project_id=project_id, ref=ref, version=version)
            return True
        except Exception:
            return False

    def pack_exists(
        self,
        pack: str,
        version: str,
    ) -> bool:
        """Check if a CDM pack exists globally.

        Args:
            pack: Pack name
            version: Pack version

        Returns:
            True if pack exists, False otherwise
        """
        try:
            params = {"pack": pack, "version": version}
            self._http.get("/cdm/packs", params=params)
            return True
        except Exception:
            return False

    def register_entity(
        self,
        project_id: str,
        ref: str,
        schema: dict[str, Any],
        extends: str | None = None,
        version_extends: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> CDMEntity:
        """Register a new CDM entity extension.

        Args:
            project_id: Project identifier
            ref: Entity reference (e.g., retail.commercial.SalesOrder)
            schema: Entity schema definition
            extends: Parent entity reference (optional)
            version_extends: Parent entity version (optional)
            metadata: Entity metadata (optional)

        Returns:
            Registered CDMEntity instance
        """
        data = {
            "ref": ref,
            "schema": schema,
            "metadata": metadata or {},
        }
        if extends:
            data["extends"] = extends
        if version_extends:
            data["version_extends"] = version_extends

        response = self._http.post(f"/projects/{project_id}/cdm/entities", data=data)
        return CDMEntity(**response)

    def list_packs(self) -> list[CDMPack]:
        """List all available CDM packs.

        Returns:
            List of CDMPack instances
        """
        response = self._http.get("/cdm/packs")
        return [CDMPack(**p) for p in response.get("packs", [])]

    def __call__(
        self,
        project_id: str,
        cdm_scope: str,
        version: str,
    ) -> CDMDBConnection:
        """Create a CDM database connection for direct SQL queries.

        Args:
            project_id: Project identifier
            cdm_scope: CDM scope (e.g., cross.commercial)
            version: CDM version

        Returns:
            CDMDBConnection instance with cursor API

        Example:
            cdm_db_conn = geai.data.cdm(
                project_id=ps_id,
                cdm_scope="cross.commercial",
                version="1.0.0"
            )
            cdm_cursor = cdm_db_conn.cursor()
            cdm_cursor.execute("SELECT * FROM Customer WHERE id = %s", (customer_id,))
        """
        return CDMDBConnection(
            http=self._http,
            project_id=project_id,
            cdm_scope=cdm_scope,
            version=version,
        )
