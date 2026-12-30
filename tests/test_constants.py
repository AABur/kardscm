"""Tests pinning expected values of language-agnostic constants."""

from __future__ import annotations

import pytest

from kardscm.constants import (
    DECK_NATION_TO_DB,
    GRAPHQL_URL,
    GRAPHQL_VARIABLES,
    KNOWN_ABILITIES,
    SPAWNABLE_SETS,
)
from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU, LANGUAGES, LanguageConfig
from kardscm.scraping.baseline import load_baseline
from kardscm.web.constants import (
    ABILITY_LEVELS,
    COMBAT_KEYWORDS,
    FACTIONS,
    OTHER_ABILITIES,
    SET_FILTERS,
    SETS,
    TYPES,
)


def test_graphql_variables_include_reserved_and_spawnables():
    """Sync must fetch reserved + spawnable cards so the diff engine can
    detect cards moving in/out of reserve and so spawned tokens land in
    the catalog. Exiles stay filtered out."""
    assert GRAPHQL_VARIABLES["showReserved"] is True
    assert GRAPHQL_VARIABLES["showSpawnables"] is True
    assert GRAPHQL_VARIABLES["showExiles"] is False


def test_graphql_variables_omit_language():
    """`language` is injected by the caller (per --lang), not hard-coded here."""
    assert "language" not in GRAPHQL_VARIABLES


def test_graphql_url_is_the_host_the_official_site_uses():
    """api.kards.com lost its DNS record; the site itself calls this host."""
    assert GRAPHQL_URL == "https://herokuapi.kards.com/graphql"


class TestContentCoverage:
    """Every value in the accepted baseline must be usable across the app."""

    @staticmethod
    def _baseline_values(field: str) -> set[str]:
        baseline = load_baseline()
        assert baseline is not None
        return set(baseline["enum_values"][field])

    def test_baseline_factions_are_filterable(self):
        assert self._baseline_values("faction") == set(FACTIONS)

    def test_baseline_types_are_filterable(self):
        assert self._baseline_values("type") == set(TYPES)

    def test_playable_factions_are_importable_from_deck_files(self):
        assert self._baseline_values("faction") - {"Neutral"} == set(DECK_NATION_TO_DB.values())

    @pytest.mark.parametrize("card_set", ["OceaniaStorm", "CallToArms"])
    def test_2026_sets_are_filterable(self, card_set: str):
        assert card_set in SETS

    @pytest.mark.parametrize("lang", [LANGUAGE_EN, LANGUAGE_RU], ids=["en", "ru"])
    def test_maintained_locales_name_every_filter_value(self, lang: LanguageConfig):
        assert set(FACTIONS) <= set(lang.faction_names)
        assert set(TYPES) <= set(lang.type_names)
        assert set(SETS) - set(SPAWNABLE_SETS) <= set(lang.set_names)
        assert set(DECK_NATION_TO_DB) <= set(lang.nation_display_names)

    @pytest.mark.parametrize("lang", LANGUAGES.values(), ids=LANGUAGES.keys())
    def test_spawnable_set_labels_are_unique(self, lang: LanguageConfig):
        """`kardscm update` skips spreadsheet rows by these labels."""
        ordinary = (set(SETS) | set(lang.set_names)) - set(SPAWNABLE_SETS)
        ordinary_labels = {lang.set_names.get(s, s) for s in ordinary}
        spawnable_labels = {lang.set_names.get(s, s) for s in SPAWNABLE_SETS}
        assert ordinary_labels.isdisjoint(spawnable_labels)

    def test_every_ability_has_a_checkbox(self):
        """A new API ability must not be missing from the filters unnoticed."""
        shown = [
            name
            for key in COMBAT_KEYWORDS + OTHER_ABILITIES
            for name in ABILITY_LEVELS.get(key, (key,))
        ]
        assert sorted(shown) == sorted(KNOWN_ABILITIES)


def test_filter_order_follows_the_site():
    assert SET_FILTERS == [
        "Base",
        "CallToArms",
        "OceaniaStorm",
        "Homefront",
        "NavalWarfare",
        "BloodAndIron",
        "CovertOps",
        "WinterWar",
        "BrothersInArms",
        "TheatersOfWar",
        "WorldAtWar",
        "Legions",
        "Breakthrough",
        "Allegiance",
    ]
    # The admin form keeps all sets.
    assert SETS == [*SET_FILTERS, "Special", "OnlySpawnable"]
    assert TYPES == [
        "infantry",
        "artillery",
        "tank",
        "bomber",
        "fighter",
        "order",
        "countermeasure",
    ]


def test_russian_names_match_the_site():
    rarities, sets = LANGUAGE_RU.rarity_names, LANGUAGE_RU.set_names
    assert (rarities["Limited"], rarities["Special"]) == ("Ограниченная", "Особая")
    assert (sets["Homefront"], sets["WorldAtWar"]) == ("Тыловой фронт", "Мир в войне")
