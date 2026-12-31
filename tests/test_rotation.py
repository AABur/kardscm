"""Tests for the schedule that tells when cards leave the active pool."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from kardscm.rotation import SCHEDULE, Rotation, load_schedule_or_exit, parse_schedule
from kardscm.web.constants import SET_FILTERS

_TOML = b"""
[NavalWarfare]
year = 2027
returned = ["u16"]

[CallToArms]
year = 2028
returned = ["parade"]

[Homefront]
year = 2027
"""


@pytest.mark.parametrize(
    ("card_id", "card_set", "expected"),
    [
        ("new_card", "CallToArms", Rotation("CallToArms", 2028)),
        ("new_card", "Homefront", Rotation("Homefront", 2027)),
        # A returned card leaves with the set that brought it back.
        ("u16", "Breakthrough", Rotation("NavalWarfare", 2027)),
        ("parade", "NavalWarfare", Rotation("CallToArms", 2028)),
        ("other_card", "Breakthrough", None),
    ],
)
def test_card_leaves_with_its_set(card_id: str, card_set: str, expected: Rotation | None) -> None:
    assert parse_schedule(_TOML).leaves_with(card_id, card_set, date(2026, 12, 31)) == expected


@pytest.mark.parametrize(
    ("today", "known"),
    [(date(2027, 12, 31), True), (date(2028, 1, 1), False)],
)
def test_past_year_is_not_a_date(today: date, known: bool) -> None:
    # A card still active after that year has returned later: the file is outdated.
    schedule = parse_schedule(_TOML)
    assert (schedule.leaves_with("u16", "Breakthrough", today) is not None) is known
    assert (schedule.leaves_with("new_card", "Homefront", today) is not None) is known


def test_shipped_sets_exist() -> None:
    assert {rotation.set for rotation in SCHEDULE.by_set.values()} <= set(SET_FILTERS)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"year = 2027", "year must be a table"),
        (b"[A]\nreturned = []", r"\[A\]: year must be a whole number"),
        (b"[A]\nyear = '2027'", r"\[A\]: year must be a whole number"),
        (b"[A]\nyear = true", r"\[A\]: year must be a whole number"),
        (b"[A]\nyear = 2027\nreturnd = []", r"\[A\]: unknown field: returnd"),
        (b"[A]\nyear = 2027\nreturned = 'x'", r"\[A\]: returned must be a list of card IDs"),
        (b"[A]\nyear = 2027\nreturned = ['']", r"\[A\]: returned must be a list of card IDs"),
        (
            b"[A]\nyear = 2027\nreturned = ['x']\n[B]\nyear = 2028\nreturned = ['x']",
            r"\[B\]: x is already listed in \[A\]",
        ),
    ],
)
def test_mistake_names_the_section(raw: bytes, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_schedule(raw)


@pytest.mark.parametrize("raw", [None, b"[A", b"[A]"])
def test_unusable_file_stops_the_command(tmp_path: Path, raw: bytes | None) -> None:
    path = tmp_path / "rotation.toml"
    if raw is not None:
        path.write_bytes(raw)
    with pytest.raises(SystemExit, match="rotation.toml"):
        load_schedule_or_exit(path)
