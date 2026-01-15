"""Connector implementations.

Each connector implements the Connector protocol and provides
capability execution for its specific database type.
"""

from geaidataserver.connections.connectors.base import Connector
from geaidataserver.connections.connectors.duckdb_connector import DuckDBConnector

__all__ = [
    "Connector",
    "DuckDBConnector",
]
