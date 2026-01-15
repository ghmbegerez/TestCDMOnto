"""DuckDB adapter implementations."""

from geaidataserver.adapters.duckdb.cdm_repository import CDMDuckDBRepository
from geaidataserver.adapters.duckdb.ontology_repository import OntologyDuckDBRepository
from geaidataserver.adapters.duckdb.project_data_adapter import ProjectDataDuckDBAdapter

__all__ = [
    "CDMDuckDBRepository",
    "OntologyDuckDBRepository",
    "ProjectDataDuckDBAdapter",
]
