"""Tests pinning expected values of language-agnostic constants."""

from __future__ import annotations

import pytest

from kardscm.constants import DECK_NATION_TO_DB, GRAPHQL_URL, GRAPHQL_VARIABLES
from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU, LanguageConfig
from kardscm.scraping.baseline import load_baseline
from kardscm.web.constants import FACTIONS, SETS, TYPES

# Sets that hold cards the player cannot own; the UI shows their raw code.
_UNCOLLECTIBLE_SETS = {"OnlySpawnable", "Special"}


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
        assert set(SETS) - _UNCOLLECTIBLE_SETS <= set(lang.set_names)
        assert set(DECK_NATION_TO_DB) <= set(lang.nation_display_names)
