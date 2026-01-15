"""CDM Loader - Preloads CDM packs to database.

Initialization loader that populates cdm_pack_definitions
with CDM packs from the Microsoft CDM repository.
"""

import logging
from typing import TYPE_CHECKING

from geaidataserver.cdm.repo.repository import CDMRepository

if TYPE_CHECKING:
    from geaidataserver.db.database import Database

logger = logging.getLogger(__name__)


def preload_all_cdm_packs(db: "Database", force: bool = False) -> int:
    """Load all CDM packs to the database.

    This function is idempotent - it skips packs that are already loaded
    unless force=True is specified.

    Args:
        db: Database instance
        force: If True, reload all packs even if already present

    Returns:
        Number of packs loaded
    """
    repo = CDMRepository(db=db)
    packs = repo.list_packs()
    loaded = 0
    skipped = 0

    # Get existing packs from DB
    existing_packs = set()
    if not force:
        for pack_def in db.list_cdm_pack_definitions():
            existing_packs.add(f"{pack_def['pack_name']}@{pack_def['pack_version']}")

    for pack_id in packs:
        name, version = pack_id.split('@')

        # Skip if already loaded (unless force=True)
        if pack_id in existing_packs and not force:
            skipped += 1
            continue

        try:
            # Load CDMDefinition from files
            cdm = repo.get_pack(name, version)
            if cdm:
                # Save to DB with serialized definition
                db.register_cdm_pack(
                    pack_name=cdm.name,
                    pack_version=cdm.version,
                    description=cdm.description,
                    definition=repo._cdm_to_dict(cdm),
                )
                loaded += 1
                logger.debug(f"Loaded CDM pack: {pack_id}")
        except Exception as e:
            logger.warning(f"Failed to load CDM pack {pack_id}: {e}")

    if skipped > 0:
        logger.info(f"Skipped {skipped} already loaded CDM packs")
    if loaded > 0:
        logger.info(f"Loaded {loaded} CDM packs to database")

    return loaded


def preload_cdm_pack(db: "Database", pack_name: str, version: str) -> bool:
    """Load a specific CDM pack to the database.

    Args:
        db: Database instance
        pack_name: Pack name (e.g., "Retail")
        version: Pack version (e.g., "1.0")

    Returns:
        True if loaded successfully, False otherwise
    """
    repo = CDMRepository(db=db)

    # Check if already loaded
    existing = db.get_cdm_pack_definition(pack_name, version)
    if existing:
        logger.debug(f"CDM pack {pack_name}@{version} already loaded")
        return True

    try:
        cdm = repo.get_pack(pack_name, version)
        if cdm:
            db.register_cdm_pack(
                pack_name=cdm.name,
                pack_version=cdm.version,
                description=cdm.description,
                definition=repo._cdm_to_dict(cdm),
            )
            logger.info(f"Loaded CDM pack: {pack_name}@{version}")
            return True
    except Exception as e:
        logger.error(f"Failed to load CDM pack {pack_name}@{version}: {e}")

    return False


def ensure_cdm_loaded(db: "Database") -> int:
    """Ensure CDM packs are loaded (idempotent startup method).

    This is the recommended method to call at application startup.
    It will only load packs that aren't already in the database.

    Args:
        db: Database instance

    Returns:
        Number of packs loaded (0 if all were already loaded)
    """
    return preload_all_cdm_packs(db, force=False)
