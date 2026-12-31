"""Tests for kardscm.web.translate.to_view — card data for the templates."""

from __future__ import annotations

import json

import pytest

from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU
from kardscm.web.translate import localized_image_path, to_view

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
