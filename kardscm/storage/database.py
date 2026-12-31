"""SQLite storage helpers for card collections."""

from __future__ import annotations

from kardscm.storage.admin import (  # noqa: F401
    ADMIN_DB_COLUMNS,
    ADMIN_EDITABLE_SCALARS,
    update_card_admin,
)
from kardscm.storage.cards import (  # noqa: F401
    delete_cards,
    fetch_cards,
    find_card_id,
    find_card_id_by_exile,
    get_card_quantity_by_id,
    update_card_quantity_by_id,
    update_quantity,
    upsert_cards,
)
from kardscm.storage.decks import (  # noqa: F401
    delete_all_decks,
    delete_deck,
    fetch_all_decks,
    fetch_deck_cards,
    fetch_deck_names_by_card,
    find_deck_by_name,
    insert_deck,
    insert_deck_cards,
)
from kardscm.storage.extra_ability_flags import apply_extra_ability_rules  # noqa: F401
from kardscm.storage.metadata import (  # noqa: F401
    delete_metadata,
    get_metadata,
    set_metadata,
)
from kardscm.storage.schema import (  # noqa: F401
    SCHEMA_SQL,
    _ensure_extra_ability_columns,
    get_connection,
    initialize_schema,
)
