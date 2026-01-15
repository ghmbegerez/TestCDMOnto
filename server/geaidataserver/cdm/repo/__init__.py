"""CDM transformation module.

Transforms CDM definitions to:
- DuckDB (relational schema + data)
- Neo4j (graph schema + data)
"""

from geaidataserver.cdm.repo.definition import CDMDefinition, CDMEntity, CDMField, CDMRelationship
from geaidataserver.cdm.repo.duckdb_transformer import DuckDBTransformer
from geaidataserver.cdm.repo.neo4j_transformer import Neo4jTransformer
from geaidataserver.cdm.repo.repository import CDMRepository, get_cdm_repository

__all__ = [
    "CDMDefinition",
    "CDMEntity",
    "CDMField",
    "CDMRelationship",
    "DuckDBTransformer",
    "Neo4jTransformer",
    "CDMRepository",
    "get_cdm_repository",
]
