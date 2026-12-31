"""Turns extra-ability rules into the ``extra_ability_*`` card flags."""

from __future__ import annotations

import sqlite3

from kardscm.extra_abilities import KNOWN_EXTRA_ABILITIES, RULES, RULES_SHA256
from kardscm.helpers import extract_locale
from kardscm.storage.metadata import get_metadata, set_metadata

_RULES_LOCALE = "en-EN"

# Named after the card lists that the rules replaced. Kept, so that databases
# from older versions hold a different hash and get the rules on first open.
_RULES_HASH_METADATA_KEY = "extra_abilities_seed_sha256"


def apply_extra_ability_rules(conn: sqlite3.Connection, *, commit: bool = True) -> None:
    """Set every ``extra_ability_*`` flag from the rules.

    Overwrites all flags, including the ones edited in admin mode, and records
    which version of the rules they come from.

    Args:
        conn: SQLite connection.
        commit: Commit at the end. Pass False to make this write part of the
            caller's transaction.
    """
    cards = [
        (card_id, extract_locale(title, _RULES_LOCALE), extract_locale(text, _RULES_LOCALE))
        for card_id, title, text in conn.execute("SELECT cardId, title, text FROM cards")
    ]
    reset_clause = ", ".join(f"extra_ability_{key} = 0" for key in KNOWN_EXTRA_ABILITIES)
    conn.execute(f"UPDATE cards SET {reset_clause}")
    for rule in RULES:
        conn.executemany(
            f"UPDATE cards SET extra_ability_{rule.key} = 1 WHERE cardId = ?",
            [(card_id,) for card_id, title, text in cards if rule.matches(title, text)],
        )
    set_metadata(conn, _RULES_HASH_METADATA_KEY, RULES_SHA256, commit=False)
    if commit:
        conn.commit()


def _apply_extra_ability_rules_if_stale(conn: sqlite3.Connection) -> None:
    """Apply the rules when the flags come from another version of them.

    Compares the hash of the loaded rules with the one stored in the metadata
    table. Applies on a fresh database and after any edit of the rules file.
    Otherwise it changes nothing, so flags edited in admin mode survive a
    restart. A sync that applies a non-empty diff calls
    ``apply_extra_ability_rules`` itself, even when the hash matches; a sync
    without changes does not.
    """
    if get_metadata(conn, _RULES_HASH_METADATA_KEY) != RULES_SHA256:
        apply_extra_ability_rules(conn)
