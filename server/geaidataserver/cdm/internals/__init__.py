"""CDM module - Common Data Model definitions.

This module provides pure CDM definitions (no data binding):
- CDMField, CDMEntity, CDMPack, CDMRelationship
- Type mappings (CDM to SQL)
- Repository for loading CDM definitions
- Transformers for DDL generation and conversions
- TTLCache for caching with expiration

For data binding operations, use CDMService from internals.
"""

from geaidataserver.cdm.internals.models import (
    CDMField,
    CDMEntity,
    CDMRelationship,
    CDMPack,
    CDMQueryResult,
    InstallResult,
)
from geaidataserver.cdm.internals.types import (
    CDM_TO_SQL,
    SQL_TO_CDM,
    VALID_CDM_TYPES,
    VALID_PARAM_TYPES,
    cdm_type_to_sql,
    sql_type_to_cdm,
    validate_cdm_type,
    validate_param_type,
)
from geaidataserver.cdm.internals.repository import CDMRepository
from geaidataserver.cdm.internals.transformer import (
    generate_ddl,
    generate_create_table,
    to_snake_case,
    apply_pagination,
    fields_to_schema,
)
from geaidataserver.cdm.internals.cache import TTLCache

__all__ = [
    # Models
    "CDMField",
    "CDMEntity",
    "CDMRelationship",
    "CDMPack",
    "CDMQueryResult",
    "InstallResult",
    # Types
    "CDM_TO_SQL",
    "SQL_TO_CDM",
    "VALID_CDM_TYPES",
    "VALID_PARAM_TYPES",
    "cdm_type_to_sql",
    "sql_type_to_cdm",
    "validate_cdm_type",
    "validate_param_type",
    # Repository
    "CDMRepository",
    # Transformers
    "generate_ddl",
    "generate_create_table",
    "to_snake_case",
    "apply_pagination",
    "fields_to_schema",
    # Cache
    "TTLCache",
]
