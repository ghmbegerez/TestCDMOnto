"""Ontology module - Semantic layer.

Submodules:
- ontology.internals: Internal ontology models and generator
- ontology.services: Ontology service layer
"""

from geaidataserver.ontology.services.ontology_service import OntologyService

__all__ = ["OntologyService"]
