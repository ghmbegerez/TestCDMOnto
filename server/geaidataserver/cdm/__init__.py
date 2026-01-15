"""CDM module - Common Data Model.

Submodules:
- cdm.repo: CDM repository using MS CDM SDK
- cdm.internals: Internal CDM models and transformers
- cdm.services: CDM service layer
"""

from geaidataserver.cdm.services.cdm_service import CDMService

__all__ = ["CDMService"]
