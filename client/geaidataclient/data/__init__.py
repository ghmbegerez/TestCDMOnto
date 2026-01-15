"""Data namespace - CDM and Ontology services."""

from typing import TYPE_CHECKING

from geaidataclient.data.cdm import CDMService
from geaidataclient.data.ontology import OntologyService, OntologyGraphDriver

if TYPE_CHECKING:
    from geaidataclient.http import HTTPClient


class DataNamespace:
    """Namespace for CDM and Ontology services."""

    def __init__(self, http: "HTTPClient"):
        self._http = http
        self._cdm = CDMService(http)
        self._ontology = OntologyService(http)

    @property
    def cdm(self) -> CDMService:
        """CDM service for Common Data Model operations."""
        return self._cdm

    @property
    def ontology(self) -> OntologyService:
        """Ontology service for ontology operations."""
        return self._ontology


__all__ = [
    "DataNamespace",
    "CDMService",
    "OntologyService",
    "OntologyGraphDriver",
]
