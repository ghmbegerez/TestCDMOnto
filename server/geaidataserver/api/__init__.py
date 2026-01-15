"""Internal API module.

Provides the DataPlatformApi facade that exposes:
- CDMApi: Metadata operations for Common Data Models
- OntologyApi: Metadata operations for Ontology
- ConnectionApi: Connection management and capability execution

Architecture:
    DataPlatformApi
    ├── cdm: CDMApi (metadata only)
    ├── ontology: OntologyApi (metadata only)
    └── connections: ConnectionApi (data operations)
"""

from geaidataserver.api.internal import DataPlatformApi
from geaidataserver.api.cdm_api import CDMApi
from geaidataserver.api.ontology_api import OntologyApi
from geaidataserver.api.connection_api import ConnectionApi

__all__ = [
    "DataPlatformApi",
    "CDMApi",
    "OntologyApi",
    "ConnectionApi",
]
