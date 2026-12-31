"""Tests for the results of the collection page: bar, cards and table."""

from __future__ import annotations

import json
import re
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU
from kardscm.storage.database import get_connection, initialize_schema
from kardscm.web.active_filters import ActiveFilter, active_filters
from kardscm.web.app import create_app
from kardscm.web.deps import resolve_view

_FACETS = {
    "factions": [("Soviet", "USSR"), ("USA", "USA")],
    "sets": [("Legions", "Legions")],
    "kredits": [(3, "3"), (7, "7+")],
    "types": [],
    "rarities": [],
    "ability_groups": [
        ("Combat Keywords", "abilities", [("blitz", "Blitz")]),
        ("Synergies", "extra_abilities", [("t34", "T-34")]),
    ],
}

_CARDS = [
    # cardId, faction, kredits, title, image, quantity
    ("cheap", "Soviet", 1, "Zebra", "/images/card/v55/en-EN/cheap.avif", 2),
    ("dear", "Germany", 5, "Alpha", "/images/card/v55/en-EN/dear.avif", 0),
    ("markup", "USA", 3, '<b>"X"</b>', "", 0),
]


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    with closing(get_connection(path)) as conn:
        initialize_schema(conn, path)
        conn.executemany(
            """
            INSERT INTO cards (
                cardId, importId, imageUrl, thumbUrl, faction, type, rarity, "set",
                title, text, kredits, quantity
            ) VALUES (?, ?, ?, ?, ?, 'infantry', 'Standard', 'Base', ?, ?, ?, ?)
            """,
            [
                (
                    card_id,
                    card_id,
                    image,
                    image.replace("en-EN", "en-EN/thumb"),
                    faction,
                    json.dumps({"en-EN": title}),
                    json.dumps({"en-EN": f"Text of {card_id}."}),
                    kredits,
                    quantity,
                )
                for card_id, faction, kredits, title, image, quantity in _CARDS
            ],
        )
        conn.commit()
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(db_path, lang_config=LANGUAGE_EN))


def _results(html: str) -> str:
    return html.split('id="results"')[1].split("</section>")[0]


def _card_ids(html: str) -> list[str]:
    return re.findall(r'id="card-row-(\w+)"', html)


def _card_parts(html: str) -> dict[str, str]:
    """Split the results into the HTML of each card."""
    parts = re.split(r'id="card-row-(\w+)"', html)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


class TestActiveFilters:
    def test_one_entry_per_value_with_the_address_without_it(self) -> None:
        params = [("factions", "Soviet"), ("factions", "USA"), ("q", "rifles"), ("sort", "title")]
        assert active_filters(params, _FACETS) == [
            ActiveFilter("factions", "Soviet", "USSR", "/?factions=USA&q=rifles&sort=title"),
            ActiveFilter("factions", "USA", "USA", "/?factions=Soviet&q=rifles&sort=title"),
        ]

    def test_labels_of_kredits_and_abilities(self) -> None:
        params = [("kredits", "7"), ("abilities", "blitz"), ("extra_abilities", "t34")]
        assert [f.label for f in active_filters(params, _FACETS)] == ["7+ K", "Blitz", "T-34"]

    def test_unknown_value_can_still_be_removed(self) -> None:
        assert active_filters([("sets", "Nope")], _FACETS) == [
            ActiveFilter("sets", "Nope", "Nope", "/")
        ]

    def test_repeated_value_is_listed_once(self) -> None:
        params = [("sets", "Legions"), ("sets", "Legions")]
        assert [(f.value, f.url) for f in active_filters(params, _FACETS)] == [("Legions", "/")]

    def test_toggles_and_search_are_not_listed(self) -> None:
        params = [("q", "x"), ("owned", "true"), ("permanent", "true"), ("exiles", "false")]
        assert active_filters(params, _FACETS) == []


@pytest.mark.parametrize(
    ("view", "edit_mode", "admin", "expected"),
    [
        ("cards", False, False, "cards"),
        ("table", False, False, "table"),
        ("", False, False, "cards"),
        ("foo", False, False, "cards"),
        ("", True, False, "table"),
        ("cards", True, False, "cards"),
        ("", True, True, "cards"),
    ],
)
def test_resolve_view(view: str, edit_mode: bool, admin: bool, expected: str) -> None:
    assert resolve_view(view, edit_mode=edit_mode, admin=admin) == expected


class TestViews:
    @pytest.mark.parametrize("params", [{}, {"view": "cards"}, {"view": "foo"}])
    def test_cards_are_the_default(self, client: TestClient, params: dict[str, str]) -> None:
        results = _results(client.get("/", params=params).text)
        assert "<table" not in results
        assert sorted(_card_ids(results)) == ["cheap", "dear", "markup"]

    def test_table_view(self, client: TestClient) -> None:
        results = _results(client.get("/", params={"view": "table"}).text)
        assert "<table" in results
        assert "Text of cheap." in results
        assert sorted(_card_ids(results)) == ["cheap", "dear", "markup"]

    def test_table_has_one_header_per_cell(self, client: TestClient) -> None:
        results = _results(client.get("/", params={"view": "table"}).text)
        row = re.search(r'<tr\s+id="card-row-cheap".*?</tr>', results, re.S)
        assert row is not None
        assert len(re.findall(r"<th\b", results)) == len(re.findall(r"<td\b", row[0])) == 12

    def test_table_is_the_default_while_editing(self, client: TestClient) -> None:
        page = client.get("/", cookies={"kardscm_edit": "1"}).text
        assert "<table" in _results(page)
        assert 'name="view" value="table"' in page

    def test_form_remembers_the_view(self, client: TestClient) -> None:
        assert 'name="view" value="cards"' in client.get("/").text

    @pytest.mark.parametrize("params", [{}, {"sort": "bogus"}])
    def test_cheap_cards_come_first(self, client: TestClient, params: dict[str, str]) -> None:
        page = client.get("/", params=params).text
        assert _card_ids(page) == ["cheap", "markup", "dear"]
        assert 'name="sort" value="kredits"' in page

    @pytest.mark.parametrize(
        ("address", "target"),
        [
            ("/?factions=Soviet&view=cards", "/?factions=Soviet&view=table"),
            ("http://127.0.0.1:8765/?q=t+34", "http://127.0.0.1:8765/?q=t+34&view=table"),
        ],
    )
    def test_edit_button_opens_the_table(
        self, client: TestClient, address: str, target: str
    ) -> None:
        r = client.post("/start-edit", headers={"HX-Current-URL": address})
        assert r.headers["HX-Redirect"] == target

    def test_autosave_hint_is_shown_only_while_editing(self, client: TestClient) -> None:
        hint = LANGUAGE_EN.ui_strings["saved_hint"]
        assert hint not in client.get("/").text
        assert hint in client.get("/", cookies={"kardscm_edit": "1"}).text


class TestCards:
    def test_badge_shows_owned_cards_only(self, client: TestClient) -> None:
        results = _results(client.get("/").text)
        assert re.findall(r'class="owned"[^>]*>([^<]*)<', results) == ["×2"]

    @pytest.mark.parametrize("view", ["cards", "table"])
    def test_reserved_cards_have_a_named_badge(
        self, client: TestClient, db_path: Path, view: str
    ) -> None:
        with closing(get_connection(db_path)) as conn:
            conn.execute("UPDATE cards SET reserved = 1 WHERE cardId = 'dear'")
            conn.commit()
        page = client.get("/", params={"view": view, "reserved": "true"}).text
        cards = _card_parts(_results(page))
        assert set(cards) == {"cheap", "dear", "markup"}
        assert [card_id for card_id, html in cards.items() if "#reserved" in html] == ["dear"]
        assert 'aria-label="Reserved" title="Reserved"' in cards["dear"]

    @pytest.mark.parametrize("view", ["cards", "table"])
    def test_name_with_markup_is_shown_as_text(self, client: TestClient, view: str) -> None:
        results = _results(client.get("/", params={"view": view}).text)
        assert "<b>" not in results
        assert "&lt;b&gt;&#34;X&#34;&lt;/b&gt;" in results

    @pytest.mark.parametrize("view", ["cards", "table"])
    def test_card_without_an_image(self, client: TestClient, view: str) -> None:
        results = _results(client.get("/", params={"view": view}).text)
        assert len(re.findall(r"<img\b", results)) == 2

    def test_image_in_the_page_language_with_the_stored_one_in_reserve(self, db_path: Path) -> None:
        page = TestClient(create_app(db_path, lang_config=LANGUAGE_RU)).get("/").text
        assert 'src="https://www.kards.com/images/card/v55/ru-RU/cheap.avif"' in page
        assert 'data-stored="https://www.kards.com/images/card/v55/en-EN/cheap.avif"' in page


class TestResultBar:
    def test_bar_is_in_the_page_and_out_of_band_in_the_partial(self, client: TestClient) -> None:
        page = client.get("/").text
        assert page.count('id="result-bar"') == 1
        assert "hx-swap-oob" not in page
        partial = client.get("/cards").text
        assert re.search(r'id="result-bar"[^>]*hx-swap-oob="true"', partial)
        assert "Found: 3" in partial

    def test_active_filters_can_be_removed(self, client: TestClient) -> None:
        params = {"factions": ["Soviet", "USA"], "sets": "Nope"}
        bar = client.get("/", params=params).text.split('id="result-bar"')[1]
        pills = re.findall(r'<a class="pill" href="([^"]*)"[^>]*>\s*([^<]*?)\s*<', bar)
        assert pills == [
            ("/?factions=USA&amp;sets=Nope", "Soviet Union"),
            ("/?factions=Soviet&amp;sets=Nope", "USA"),
            ("/?factions=Soviet&amp;factions=USA", "Nope"),
        ]

    @pytest.mark.parametrize(
        ("params", "count"),
        [
            ({}, 0),
            ({"owned": "true", "view": "table"}, 0),
            ({"factions": "Soviet"}, 1),
            ({"q": "zebra"}, 1),
            ({"factions": "Soviet", "q": "no such card"}, 2),
        ],
    )
    def test_reset_all(self, client: TestClient, params: dict[str, str], count: int) -> None:
        assert client.get("/", params=params).text.count("data-reset") == count

    def test_reset_keeps_toggles_sorting_and_view(self, client: TestClient) -> None:
        params = {"factions": "Soviet", "q": "zebra", "owned": "true", "sort": "title"}
        page = client.get("/", params={**params, "view": "table"}).text
        assert re.search(r'href="/\?owned=true&amp;sort=title&amp;view=table"[^>]*data-reset', page)

    def test_empty_result_says_what_to_do(self, client: TestClient) -> None:
        results = _results(client.get("/", params={"q": "no such card"}).text)
        assert LANGUAGE_EN.ui_strings["nothing_found"] in results
        assert "data-reset" in results

    def test_sort_list_shows_the_current_sorting(self, client: TestClient) -> None:
        def selected(**params: str) -> list[str]:
            page = client.get("/", params=params).text
            return re.findall(r"<option [^>]*selected>([^<]*)<", page)

        assert selected() == ["By kredits"]
        assert selected(sort="title") == ["By name"]
        # The table can also be sorted by a column that the list does not offer.
        assert selected(sort="rarity", view="table") == ["Rarity"]
