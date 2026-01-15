"""Adapters module - Repository interfaces and implementations."""

from geaidataserver.adapters.protocols import (
    CDMRepositoryAdapter,
    OntologyRepositoryAdapter,
)

__all__ = [
    "CDMRepositoryAdapter",
    "OntologyRepositoryAdapter",
]
