"""Tests for the extra_ability_* columns and the flags that rules put there."""

from __future__ import annotations

import json
import sqlite3

import pytest

from kardscm.constants import KNOWN_ABILITIES
from kardscm.extra_abilities import KNOWN_EXTRA_ABILITIES, RULES_SHA256
from kardscm.storage import extra_ability_flags
from kardscm.storage.database import (
    _ensure_extra_ability_columns,
    apply_extra_ability_rules,
    get_metadata,
    initialize_schema,
)


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _en(value: str) -> str:
    return json.dumps({"en-EN": value})


def _insert_minimal_card(
    conn: sqlite3.Connection, card_id: str, *, title: str = "{}", text: str | None = None
) -> None:
    ability_cols = ", ".join(f"ability_{a}" for a in KNOWN_ABILITIES)
    ability_zeros = ", ".join("0" for _ in KNOWN_ABILITIES)
    conn.execute(
        f"""
        INSERT INTO cards (
            cardId, faction, type, rarity, "set", title, text, kredits,
            {ability_cols}
        ) VALUES (?, 'Soviet', 'infantry', 'Standard', 'Base', ?, ?, 0,
            {ability_zeros})
        """,
        (card_id, title, text),
    )


def _flags(conn: sqlite3.Connection, key: str) -> dict[str, int]:
    return dict(conn.execute(f"SELECT cardId, extra_ability_{key} FROM cards").fetchall())


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    initialize_schema(c)
    yield c
    c.close()


class TestEnsureExtraAbilityColumns:
    def test_fresh_schema_has_all_extra_ability_columns(self, conn):
        cols = _table_columns(conn, "cards")
        for ability in KNOWN_EXTRA_ABILITIES:
            assert f"extra_ability_{ability}" in cols

    def test_idempotent_on_second_call(self, conn):
        # initialize_schema already ran in fixture; calling ensure again is fine
        _ensure_extra_ability_columns(conn)
        _ensure_extra_ability_columns(conn)
        cols = _table_columns(conn, "cards")
        for ability in KNOWN_EXTRA_ABILITIES:
            assert f"extra_ability_{ability}" in cols

    def test_adds_missing_columns_to_legacy_schema(self):
        # Simulate a DB that has cards table but no extra_ability_* columns —
        # this is the realistic upgrade path for existing users.
        c = sqlite3.connect(":memory:")
        ability_cols_sql = ",\n".join(
            f"    ability_{a} INTEGER NOT NULL DEFAULT 0" for a in KNOWN_ABILITIES
        )
        c.executescript(
            f"""
            CREATE TABLE cards (
                cardId TEXT PRIMARY KEY,
                faction TEXT NOT NULL,
                type TEXT NOT NULL,
                rarity TEXT NOT NULL,
                "set" TEXT NOT NULL,
                title TEXT NOT NULL,
                kredits INTEGER NOT NULL DEFAULT 0,
                quantity INTEGER DEFAULT 0,
            {ability_cols_sql}
            );
            """
        )
        c.execute(
            'INSERT INTO cards (cardId, faction, type, rarity, "set", title, kredits, quantity) '
            "VALUES ('test_card', 'Soviet', 'infantry', 'Standard', 'Base', '{}', 1, 5)"
        )

        before_cols = _table_columns(c, "cards")
        for ability in KNOWN_EXTRA_ABILITIES:
            assert f"extra_ability_{ability}" not in before_cols

        _ensure_extra_ability_columns(c)

        after_cols = _table_columns(c, "cards")
        for ability in KNOWN_EXTRA_ABILITIES:
            assert f"extra_ability_{ability}" in after_cols

        # Existing data preserved
        row = c.execute(
            "SELECT cardId, quantity FROM cards WHERE cardId = ?", ("test_card",)
        ).fetchone()
        assert row == ("test_card", 5)
        c.close()


class TestApplyExtraAbilityRules:
    def test_flags_follow_rules_and_reset(self, conn):
        _insert_minimal_card(conn, "card_a", title=_en("T-34 1942"))
        _insert_minimal_card(conn, "card_b", title=_en("OTHER"))
        conn.execute("UPDATE cards SET extra_ability_t34 = 1 WHERE cardId = 'card_b'")

        apply_extra_ability_rules(conn)

        assert _flags(conn, "t34") == {"card_a": 1, "card_b": 0}

    def test_text_is_matched_too(self, conn):
        _insert_minimal_card(conn, "card_a", title=_en("OTHER"), text=_en("Muster a SISSI unit."))
        apply_extra_ability_rules(conn)
        assert _flags(conn, "sissi") == {"card_a": 1}

    @pytest.mark.parametrize(
        ("title", "text"),
        [("{}", None), ('{"ru-RU": "T-34"}', ""), ("not json", "{}"), ("[]", "5")],
    )
    def test_card_without_english_text_is_skipped(self, conn, title, text):
        _insert_minimal_card(conn, "card_a", title=title, text=text)
        apply_extra_ability_rules(conn)
        assert all(_flags(conn, key) == {"card_a": 0} for key in KNOWN_EXTRA_ABILITIES)

    def test_changed_rules_apply_on_next_open(self, conn, monkeypatch):
        _insert_minimal_card(conn, "card_a", title=_en("T-34 1942"))
        monkeypatch.setattr(extra_ability_flags, "RULES_SHA256", "different")

        initialize_schema(conn)

        assert _flags(conn, "t34") == {"card_a": 1}
        assert get_metadata(conn, "extra_abilities_seed_sha256") == "different"

    def test_unchanged_rules_keep_manual_edits_on_next_open(self, conn):
        _insert_minimal_card(conn, "card_a", title=_en("OTHER"))
        conn.execute("UPDATE cards SET extra_ability_t34 = 1")

        initialize_schema(conn)

        assert _flags(conn, "t34") == {"card_a": 1}

    def test_stored_hash_describes_loaded_rules(self, conn):
        # A running server must not record the hash of a file it has not loaded.
        assert get_metadata(conn, "extra_abilities_seed_sha256") == RULES_SHA256
