"""Connections module - manages data connections per project.

This module provides:
- ConnectorType: catalog of available connector types (duckdb, neo4j, odbc)
- Capability: operations a connector supports (execute_sql, traverse, etc.)
- Connection: instance of a connector for a specific project

Architecture:
    Connections are first-class entities that handle all data operations.
    CDM and Ontology modules only handle metadata - actual data access
    goes through Connections.
"""

from geaidataserver.connections.models import (
    ConnectorType,
    Capability,
    Connection,
    CapabilityResult,
)

__all__ = [
    "ConnectorType",
    "Capability",
    "Connection",
    "CapabilityResult",
]
