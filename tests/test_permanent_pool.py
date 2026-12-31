"""Tests for the permanent pool flag on its way from the API to the exports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kardscm.diff import (
    compute_diff,
    format_console_report,
    format_markdown_report,
    is_empty,
)
from kardscm.export import export_to_json
from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU
from kardscm.scraping.normalizer import normalize_card
from kardscm.storage import fetch_cards, initialize_schema, upsert_cards


@pytest.mark.parametrize(
    ("api_fields", "expected"),
    [
        ({"permanent_pool": True}, 1),
        ({"permanent_pool": False}, 0),
        # The API leaves the key out for every other card.
        ({}, 0),
    ],
)
def test_normalizer_reads_the_flag(api_fields: dict, expected: int) -> None:
    node = {"cardId": "x", "json": {"faction": "USA", "title": {"en-EN": "X"}, **api_fields}}
    card = normalize_card(node)
    assert card is not None
    assert card["permanent_pool"] == expected


def test_flag_is_stored_and_updated(db_connection, make_card) -> None:
    upsert_cards(db_connection, [make_card(permanent_pool=1)])
    assert fetch_cards(db_connection)[0]["permanent_pool"] == 1
    upsert_cards(db_connection, [make_card(permanent_pool=0)])
    assert fetch_cards(db_connection)[0]["permanent_pool"] == 0


def test_flag_is_unknown_in_an_existing_db_until_the_next_sync(db_connection, make_card) -> None:
    upsert_cards(db_connection, [make_card()])
    db_connection.execute("UPDATE cards SET quantity = 3")
    db_connection.execute("ALTER TABLE cards DROP COLUMN permanent_pool")

    initialize_schema(db_connection)
    initialize_schema(db_connection)

    card = fetch_cards(db_connection)[0]
    assert (card["quantity"], card["permanent_pool"]) == (3, None)


@pytest.mark.parametrize("old", [None, 0])
def test_diff_reports_a_card_that_joins_the_pool(make_card, old: int | None) -> None:
    report = compute_diff([make_card(permanent_pool=old)], [make_card(permanent_pool=1)], "en-EN")
    assert [c["changes"] for c in report["changed"]] == [
        [{"field": "permanent_pool", "old": 0, "new": 1}]
    ]


def test_diff_ignores_an_unknown_flag_of_an_ordinary_card(make_card) -> None:
    old, new = make_card(permanent_pool=None), make_card(permanent_pool=0)
    assert is_empty(compute_diff([old], [new], "en-EN"))


def test_reports_name_the_flag(make_card) -> None:
    joins = compute_diff([make_card(permanent_pool=0)], [make_card(permanent_pool=1)], "en-EN")
    assert "Rotation: — → Never rotates" in format_console_report(joins, LANGUAGE_EN)
    assert "Rotation: `—` → `Never rotates`" in format_markdown_report(joins, LANGUAGE_EN, "T")
    leaves = compute_diff([make_card(permanent_pool=1)], [make_card(permanent_pool=0)], "ru-RU")
    assert "Ротация: Не ротируется никогда → —" in format_console_report(leaves, LANGUAGE_RU)


def test_json_export_has_the_flag(tmp_path: Path, make_card) -> None:
    out = tmp_path / "cards.json"
    export_to_json([make_card(permanent_pool=1)], str(out))
    assert json.loads(out.read_text(encoding="utf-8"))["cards"][0]["permanent_pool"] == 1
