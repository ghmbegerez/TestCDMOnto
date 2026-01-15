"""Ontology module - semantic layer definitions.

This module provides pure Ontology definitions (no data binding):
- ObjectType (backed by CDM entities)
- RelationshipType (derived from CDM relationships)
- OntologyPack (collection of types)
- ActionContract (behavior contracts)
- Generator functions for creating Ontology from CDM

For data binding operations, use OntologyService from internals.
"""

from geaidataserver.ontology.internals.models import (
    ObjectType,
    RelationshipType,
    OntologyPack,
    ActionContract,
    ActionResult,
    TraversalResult,
)
from geaidataserver.ontology.internals.generator import (
    OntologyGenerator,
    generate_ontology_from_cdm,
)

__all__ = [
    # Models
    "ObjectType",
    "RelationshipType",
    "OntologyPack",
    "ActionContract",
    "ActionResult",
    "TraversalResult",
    # Generator
    "OntologyGenerator",
    "generate_ontology_from_cdm",
]
