"""CDM type mappings.

Single source of truth for CDM to SQL type conversions.
"""

from typing import Literal

# CDM type to DuckDB/SQL type mapping
CDM_TO_SQL: dict[str, str] = {
    # Strings
    "string": "VARCHAR",
    "text": "VARCHAR",
    "guid": "VARCHAR",
    "entityid": "VARCHAR",
    # Integers
    "integer": "INTEGER",
    "int": "INTEGER",
    "bigint": "BIGINT",
    "smallint": "SMALLINT",
    # Numbers
    "number": "DOUBLE",
    "float": "DOUBLE",
    "double": "DOUBLE",
    "decimal": "DECIMAL(18,2)",
    # Boolean
    "boolean": "BOOLEAN",
    "bool": "BOOLEAN",
    # Dates
    "date": "DATE",
    "datetime": "TIMESTAMP",
    "timestamp": "TIMESTAMP",
    "time": "TIME",
    # Complex
    "json": "JSON",
    "object": "JSON",
    "array": "JSON",
}

# SQL type to CDM type mapping (reverse)
SQL_TO_CDM: dict[str, str] = {
    "VARCHAR": "string",
    "TEXT": "string",
    "INTEGER": "integer",
    "INT": "integer",
    "BIGINT": "integer",
    "SMALLINT": "integer",
    "DOUBLE": "number",
    "FLOAT": "number",
    "DECIMAL": "number",
    "BOOLEAN": "boolean",
    "BOOL": "boolean",
    "DATE": "date",
    "TIMESTAMP": "datetime",
    "TIME": "string",
    "JSON": "json",
}

# Set of valid CDM types for validation
VALID_CDM_TYPES: set[str] = set(CDM_TO_SQL.keys())

# Valid action parameter types
VALID_PARAM_TYPES: set[str] = {"string", "integer", "number", "boolean", "object", "array"}


def validate_cdm_type(cdm_type: str) -> bool:
    """Validate that a CDM type is known.

    Args:
        cdm_type: CDM type name to validate

    Returns:
        True if type is valid, False otherwise
    """
    return cdm_type.lower() in VALID_CDM_TYPES


def validate_param_type(param_type: str) -> bool:
    """Validate that a parameter type is valid.

    Args:
        param_type: Parameter type to validate

    Returns:
        True if type is valid, False otherwise
    """
    return param_type.lower() in VALID_PARAM_TYPES


def cdm_type_to_sql(cdm_type: str, strict: bool = False) -> str:
    """Convert CDM type to SQL type.

    Args:
        cdm_type: CDM type name
        strict: If True, raises ValueError for unknown types

    Returns:
        SQL type name, defaults to VARCHAR if not strict

    Raises:
        ValueError: If strict=True and type is unknown
    """
    normalized = cdm_type.lower()
    if strict and normalized not in CDM_TO_SQL:
        raise ValueError(f"Unknown CDM type: {cdm_type}")
    return CDM_TO_SQL.get(normalized, "VARCHAR")


def sql_type_to_cdm(sql_type: str) -> str:
    """Convert SQL type to CDM type.

    Args:
        sql_type: SQL type name

    Returns:
        CDM type name, defaults to string
    """
    # Handle types with parameters like DECIMAL(18,2)
    base_type = sql_type.split("(")[0].upper()
    return SQL_TO_CDM.get(base_type, "string")
