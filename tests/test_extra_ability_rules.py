"""Tests for the rules that tag cards with mechanics and synergies."""

from __future__ import annotations

import pytest

from kardscm.extra_abilities import (
    KNOWN_EXTRA_ABILITIES,
    MECHANICS,
    RULES,
    SYNERGIES,
    ExtraAbilityRule,
    load_rules_or_exit,
    parse_rules,
)
from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU


def _rule(key: str) -> ExtraAbilityRule:
    return next(r for r in RULES if r.key == key)


@pytest.mark.parametrize(
    ("key", "title", "text", "expected"),
    [
        ("t34", "T-34 1942", "", True),
        ("t34", "214th AMUR", "Your T-34 units have +1 Heavy Armor and operate for 1 less.", True),
        ("t34", "", "", False),
        ("sissi", "DARK DEEDS", "Muster a SISSI unit. Draw a card.", True),
        ("legions", "5th LEGIONS REGIMENT", "", False),
        ("naval", "HMAS WARRAMUNGA", "", True),
        ("naval", "U-16", "", True),
        ("naval", "SEMPER FI", "Give them the Navy type.", False),
        ("support_orders", "FW 189", "add a PRODUCTION to your hand", True),
        ("support_orders", "PLAN WEST", "Muster two LEGIONS units.", False),
        ("spitfire", "SEAFIRE Mk XV", "", True),
        # The API sends a literal backslash-r-backslash-n, not a line break.
        ("destruction", "40 ROYAL MARINE", "Fight target enemy unit. \\r\\nDestruction: If", True),
        ("destruction", "OUT WITH THE OLD", "Trigger the destruction effects on a unit", False),
    ],
)
def test_bundled_rules(key: str, title: str, text: str, expected: bool) -> None:
    assert _rule(key).matches(title, text) is expected


def test_shipped_groups() -> None:
    # Subsets on purpose: adding a synergy to the file must not break a test.
    assert {"destruction", "convert", "naval", "develop", "forecast"} <= set(MECHANICS)
    assert {
        "support_orders",
        "spitfire",
        "light_infantry",
        "sissi",
        "routed_troops",
        "resistance",
        "t34",
        "legions",
    } <= set(SYNERGIES)
    assert KNOWN_EXTRA_ABILITIES == tuple(r.key for r in RULES)


def test_keys_keep_file_order() -> None:
    rules = parse_rules(
        b"[abilities.b]\ngroup='synergy'\ntitle='B'\n[abilities.a]\ngroup='synergy'\ntitle='A'"
    )
    assert [r.key for r in rules] == ["b", "a"]


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("[abilities.T34]\ngroup = 'synergy'\ntitle = 'T'", id="bad-key"),
        pytest.param("[abilities.bad]\ngroup = 'other'\ntitle = 'T'", id="unknown-group"),
        pytest.param("[abilities.bad]\ntitle = 'T'", id="no-group"),
        pytest.param("[abilities.bad]\ngroup = ['synergy']\ntitle = 'T'", id="group-not-string"),
        pytest.param("[abilities.bad]\ngroup = 'synergy'", id="no-pattern"),
        pytest.param("[abilities.bad]\ngroup = 'synergy'\ntext = ''", id="empty-pattern"),
        pytest.param("[abilities.bad]\ngroup = 'synergy'\ntext = '('", id="broken-pattern"),
        pytest.param("[abilities.bad]\ngroup = 'synergy'\ntext = 5", id="pattern-not-string"),
        pytest.param('[abilities.bad]\ngroup = "synergy"\ntext = "\\bT-34"', id="double-quotes"),
        pytest.param("[abilities.bad]\ngroup = 'synergy'\ntitel = 'T'", id="unknown-field"),
        pytest.param("[abilities]\nbad = 5", id="not-a-table"),
    ],
)
def test_bad_section_is_named(body: str) -> None:
    with pytest.raises(ValueError, match=r"abilities\.(T34|bad)"):
        parse_rules(body.encode())


def test_double_quotes_error_explains_the_fix() -> None:
    body = '[abilities.bad]\ngroup = "synergy"\ntext = "\\bT-34"'
    with pytest.raises(ValueError, match="single quotes"):
        parse_rules(body.encode())


@pytest.mark.parametrize("body", ["", "abilities = 5", "[abilities]"])
def test_file_without_rules_is_rejected(body: str) -> None:
    with pytest.raises(ValueError, match=r"\[abilities"):
        parse_rules(body.encode())


@pytest.mark.parametrize("content", [b"[abilities.x\n", b"\xff\xfe", b"[abilities.x]\ngroup = 'y'"])
def test_broken_file_exits_with_one_line(tmp_path, content: bytes) -> None:
    path = tmp_path / "rules.toml"
    path.write_bytes(content)
    with pytest.raises(SystemExit, match=r"^FATAL: .*rules\.toml.*$"):
        load_rules_or_exit(path)


def test_missing_file_exits(tmp_path) -> None:
    with pytest.raises(SystemExit, match=r"^FATAL: .*absent\.toml"):
        load_rules_or_exit(tmp_path / "absent.toml")


@pytest.mark.parametrize("lang", [LANGUAGE_EN, LANGUAGE_RU], ids=["en", "ru"])
def test_maintained_locales_name_every_rule(lang) -> None:
    assert set(KNOWN_EXTRA_ABILITIES) <= set(lang.extra_ability_names)
