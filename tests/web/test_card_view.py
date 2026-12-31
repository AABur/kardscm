"""Tests for kardscm.web.translate.to_view — card data for the templates."""

from __future__ import annotations

import json
from datetime import date

import pytest

from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU, LANGUAGES, LanguageConfig
from kardscm.rotation import parse_schedule
from kardscm.web import translate
from kardscm.web.translate import localized_image_path, to_view

_NEXT_YEAR = date.today().year + 1

_CARD = {
    "cardId": "monty",
    "faction": "Britain",
    "type": "order",
    "rarity": "Elite",
    "set": "Base",
    "title": json.dumps({"en-EN": "MONTY", "ru-RU": "МОНТИ"}),
    "text": json.dumps({"en-EN": "Draw a card.", "ru-RU": "Вы берёте карту."}),
    "kredits": 1,
    "imageUrl": "/images/card/v55/en-EN/monty.avif",
    "thumbUrl": "/images/card/v55/en-EN/thumb/monty.avif",
}


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/images/card/v55/en-EN/monty.avif", "/images/card/v55/ru-RU/monty.avif"),
        ("/images/card/v55/zh-Hant/monty.avif", "/images/card/v55/ru-RU/monty.avif"),
        ("/images/card/monty.avif", "/images/card/monty.avif"),
        ("", ""),
    ],
)
def test_localized_image_path(path: str, expected: str) -> None:
    assert localized_image_path(path, "ru-RU") == expected


def test_view_offers_the_localized_and_the_stored_image() -> None:
    view = to_view(_CARD, LANGUAGE_RU)
    assert view["imageUrl"] == "/images/card/v55/ru-RU/monty.avif"
    assert view["imageStored"] == "/images/card/v55/en-EN/monty.avif"


def test_view_keeps_raw_keys_for_icons() -> None:
    view = to_view(_CARD, LANGUAGE_RU)
    assert (view["faction_raw"], view["type_raw"], view["rarity_raw"]) == (
        "Britain",
        "order",
        "Elite",
    )


def test_view_joins_both_kinds_of_abilities() -> None:
    assert to_view(_CARD, LANGUAGE_EN)["ability_list"] == ""
    both = _CARD | {"ability_blitz": 1, "extra_ability_t34": 1}
    assert to_view(both, LANGUAGE_EN)["ability_list"] == "Blitz, T-34"
    extra_only = _CARD | {"extra_ability_t34": 1}
    assert to_view(extra_only, LANGUAGE_EN)["ability_list"] == "T-34"


@pytest.fixture
def homefront_schedule(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = f"[Homefront]\nyear = {_NEXT_YEAR}\nreturned = ['monty']"
    monkeypatch.setattr(translate, "SCHEDULE", parse_schedule(raw.encode()))


@pytest.mark.usefixtures("homefront_schedule")
@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"permanent_pool": 0}, f"Rotates with Homefront in {_NEXT_YEAR}"),
        ({"permanent_pool": 0, "cardId": "x", "set": "Homefront"}, f"in {_NEXT_YEAR}"),
        ({"permanent_pool": 0, "cardId": "x"}, "Date unknown"),
        ({"permanent_pool": 1}, "Never rotates"),
        ({"permanent_pool": 0, "reserved": 1}, "Reserved"),
        # Databases synced by an older version: the card may be permanent.
        ({"permanent_pool": None}, "Date unknown"),
        ({"permanent_pool": None, "reserved": 1}, "Reserved"),
    ],
)
def test_view_tells_when_the_card_rotates(fields: dict, expected: str) -> None:
    assert to_view(_CARD | fields, LANGUAGE_EN)["rotation"].endswith(expected)


@pytest.mark.parametrize("card_set", ["Special", "OnlySpawnable"])
def test_cards_that_cannot_be_owned_have_no_rotation(card_set: str) -> None:
    assert to_view(_CARD | {"set": card_set, "permanent_pool": 0}, LANGUAGE_EN)["rotation"] == ""


@pytest.mark.usefixtures("homefront_schedule")
@pytest.mark.parametrize("lang", LANGUAGES.values(), ids=LANGUAGES.keys())
def test_every_language_names_the_set_and_the_year(lang: LanguageConfig) -> None:
    text = to_view(_CARD | {"permanent_pool": 0}, lang)["rotation"]
    assert lang.set_names["Homefront"] in text
    assert str(_NEXT_YEAR) in text
