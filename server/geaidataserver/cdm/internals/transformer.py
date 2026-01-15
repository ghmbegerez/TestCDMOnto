"""CDM Transformer - pure transformation functions.

All functions in this module are pure (no I/O, no side effects):
- DDL generation
- String transformations
- SQL manipulation
"""

from geaidataserver.cdm.internals.models import CDMEntity, CDMField
from geaidataserver.cdm.internals.types import cdm_type_to_sql


def generate_ddl(entity: CDMEntity, schema: str | None = None) -> str:
    """Generate CREATE TABLE DDL for entity.

    Args:
        entity: CDM entity
        schema: Optional schema name

    Returns:
        SQL DDL statement
    """
    return generate_create_table(schema, entity.table_name, entity.fields)


def generate_create_table(
    schema: str | None,
    table_name: str,
    fields: list[CDMField],
) -> str:
    """Generate CREATE TABLE statement.

    Args:
        schema: Optional schema name
        table_name: Table name
        fields: List of CDM fields

    Returns:
        SQL CREATE TABLE statement
    """
    columns = []
    for field in fields:
        sql_type = cdm_type_to_sql(field.type)
        col_def = f"{field.name} {sql_type}"
        if field.primary_key:
            col_def += " PRIMARY KEY"
        columns.append(col_def)

    table = f"{schema}.{table_name}" if schema else table_name
    return f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(columns)})"


def to_snake_case(name: str) -> str:
    """Convert PascalCase to snake_case.

    Args:
        name: PascalCase string

    Returns:
        snake_case string

    Examples:
        >>> to_snake_case("CustomerOrder")
        'customer_order'
        >>> to_snake_case("SalesOrder")
        'sales_order'
    """
    result = []
    for i, char in enumerate(name):
        if char.isupper() and i > 0:
            result.append("_")
        result.append(char.lower())
    return "".join(result)


def apply_pagination(sql: str, limit: int, offset: int = 0) -> str:
    """Apply LIMIT/OFFSET to SQL query.

    Args:
        sql: SQL query string
        limit: Max rows (capped at 10000)
        offset: Row offset

    Returns:
        SQL with pagination applied

    Note:
        Does nothing if query already has LIMIT clause.
    """
    sql_upper = sql.upper().strip()
    if "LIMIT" in sql_upper:
        return sql

    limit = min(limit, 10000)
    suffix = f" LIMIT {limit}"
    if offset > 0:
        suffix += f" OFFSET {offset}"

    return sql.rstrip(";") + suffix


def fields_to_schema(fields: list[CDMField]) -> dict:
    """Convert CDM fields to JSON Schema format.

    Args:
        fields: List of CDM fields

    Returns:
        JSON Schema dict with properties
    """
    properties = {}
    required = []

    for field in fields:
        prop = {"type": field.type}
        if field.primary_key:
            prop["primary_key"] = True
        if not field.nullable:
            required.append(field.name)
        properties[field.name] = prop

    schema = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required

    return schema
