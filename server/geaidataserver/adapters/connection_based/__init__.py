"""Connection-based adapters.

These adapters use ConnectionApi for database access instead of direct connections.
This ensures all database operations go through the Connections module.
"""

from geaidataserver.adapters.connection_based.cdm_adapter import CDMConnectionAdapter
from geaidataserver.adapters.connection_based.ontology_adapter import OntologyConnectionAdapter
from geaidataserver.adapters.connection_based.connection_adapter import ConnectionDuckDBAdapter

__all__ = [
    "CDMConnectionAdapter",
    "OntologyConnectionAdapter",
    "ConnectionDuckDBAdapter",
]
