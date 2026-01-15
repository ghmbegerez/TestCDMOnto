"""GEAI Data Platform Client - CDM and Ontology.

Example:
    from geaidataclient import GEAI

    geai = GEAI(
        base_url="https://api.example.com",
        api_key="YOUR_API_KEY",
    )

    # List CDM packs
    packs = geai.data.cdm.list_packs()

    # List Ontology packs
    ontology_packs = geai.data.ontology.list_packs()
"""

__version__ = "0.1.0"

from geaidataclient.client import GEAI
from geaidataclient.exceptions import (
    GEAIError,
    ValidationError,
    AuthenticationError,
    NotFoundError,
)
from geaidataclient.data import (
    DataNamespace,
    CDMService,
    OntologyService,
    OntologyGraphDriver,
)

__all__ = [
    "GEAI",
    "__version__",
    "GEAIError",
    "ValidationError",
    "AuthenticationError",
    "NotFoundError",
    "DataNamespace",
    "CDMService",
    "OntologyService",
    "OntologyGraphDriver",
]
