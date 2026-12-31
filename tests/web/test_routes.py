"""End-to-end route tests for the kardscm webUI."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kardscm.constants import KNOWN_ABILITIES
from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU
from kardscm.storage.database import get_connection, initialize_schema
from kardscm.web import translate
from kardscm.web.app import TEMPLATES_DIR, _resolve_lang, create_app, run
from kardscm.web.deps import _open_conn
from tests.web.windows import assert_window

_ZERO_ABILITIES = tuple(0 for _ in KNOWN_ABILITIES)
_ABILITY_COLS = ", ".join(f"ability_{a}" for a in KNOWN_ABILITIES)
_ABILITY_PLACEHOLDERS = ", ".join("?" for _ in KNOWN_ABILITIES)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    db_file = tmp_path / "test.db"
    conn = get_connection(db_file)
    initialize_schema(conn)
    _ha1 = tuple(1 if a == "heavyArmor1" else 0 for a in KNOWN_ABILITIES)
    _blitz = tuple(1 if a == "blitz" else 0 for a in KNOWN_ABILITIES)
    cards = [
        (
            "sov_inf",
            "",
            "/images/card/sov_inf.avif",
            "/images/card/thumb/sov_inf.avif",
            "Soviet",
            "infantry",
            "Standard",
            "Base",
            json.dumps({"en-EN": "Soviet Rifles", "ru-RU": "Советские стрелки"}),
            json.dumps({"en-EN": "Standard rifles.", "ru-RU": "Обычные стрелки."}),
            2,
            1,
            2,
            *_blitz,
            None,
            0,
            "",
            None,
            None,
            2,
        ),
        (
            "ger_tank",
            "",
            "",
            "",
            "Germany",
            "tank",
            "Limited",
            "WorldAtWar",
            json.dumps({"en-EN": "Panzer", "ru-RU": "Танк"}),
            json.dumps({"en-EN": "A tank.", "ru-RU": "Танк."}),
            4,
            3,
            5,
            *_ha1,
            None,
            0,
            "",
            None,
            None,
            0,
        ),
        (
            "reserved_card",
            "",
            "",
            "",
            "Soviet",
            "infantry",
            "Standard",
            "Base",
            json.dumps({"en-EN": "Reserved", "ru-RU": "Резерв"}),
            json.dumps({"en-EN": "", "ru-RU": ""}),
            1,
            1,
            1,
            *_ZERO_ABILITIES,
            None,
            1,
            "",
            None,
            None,
            0,
        ),
        (
            "pol_exile",
            "",
            "",
            "",
            "Poland",
            "tank",
            "Standard",
            "Legions",
            json.dumps({"en-EN": "T-34 76 PL", "ru-RU": "Т-34 76 PL"}),
            json.dumps({"en-EN": "A Polish tank.", "ru-RU": "Польский танк."}),
            4,
            4,
            4,
            *_ZERO_ABILITIES,
            None,
            0,
            "",
            None,
            "Soviet",  # exile faction
            0,
        ),
    ]
    conn.executemany(
        f"""
        INSERT INTO cards (
            cardId, importId, imageUrl, thumbUrl,
            faction, type, rarity, "set",
            title, text, kredits, attack, defense,
            {_ABILITY_COLS},
            operationCost, reserved,
            image, can_create, exile, quantity
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {_ABILITY_PLACEHOLDERS}, ?, ?, ?, ?, ?, ?)
        """,
        cards,
    )
    conn.commit()
    conn.close()
    return db_file


@pytest.fixture
def client(db_path: Path) -> TestClient:
    app = create_app(db_path, lang_config=LANGUAGE_EN)
    return TestClient(app)


class TestHealth:
    def test_healthz(self, client: TestClient) -> None:
        r = client.get("/healthz")
        assert r.status_code == 200
        assert r.json() == {"status": "ok"}


class TestIndex:
    def test_index_renders_table(self, client: TestClient) -> None:
        r = client.get("/", params={"view": "table"})
        assert r.status_code == 200
        assert "<table" in r.text
        assert "Soviet Rifles" in r.text
        assert "Panzer" in r.text
        # reserved excluded by default
        assert "card-row-reserved_card" not in r.text

    def test_index_includes_filter_form(self, client: TestClient) -> None:
        r = client.get("/")
        assert 'id="filters"' in r.text
        assert 'name="factions"' in r.text
        assert 'name="abilities"' in r.text
        assert 'name="extra_abilities"' in r.text
        assert 'name="q"' in r.text

    def test_index_renders_extra_ability_chip_labels(self, client: TestClient) -> None:
        r = client.get("/")
        # English labels from LANGUAGE_EN.extra_ability_names
        assert "Spitfire" in r.text
        assert "Resistance" in r.text

    def test_index_renders_ability_chip_labels(self, client: TestClient) -> None:
        r = client.get("/")
        # English labels from LANGUAGE_EN.ability_names
        assert "Blitz" in r.text
        assert "Guard" in r.text

    def test_index_shows_four_ability_groups(self, client: TestClient) -> None:
        r = client.get("/", params={"abilities": "heavyArmor", "extra_abilities": "t34"})
        form = r.text.split('id="filters"')[1].split("</form>")[0]
        legends = re.findall(r"<legend>(.*?)</legend>", form)
        assert legends[-4:] == ["Combat Keywords", "Other abilities", "Mechanics", "Synergies"]
        labels = [label.strip() for label in re.findall(r"<input[^>]*>([^<]*)</label>", form)]
        assert "Heavy Armor" in labels
        assert "Intel" in labels
        assert "Heavy Armor 1" not in labels
        checked = re.findall(r'name="(\w*abilities)" value="(\w+)"\s+checked', form)
        assert checked == [("abilities", "heavyArmor"), ("extra_abilities", "t34")]

    def test_index_offers_costs_and_sets_like_the_site(self, client: TestClient) -> None:
        r = client.get("/", params={"kredits": "7"})
        costs = re.findall(r'name="kredits" value="(\d+)"\s*(checked)?>\s*(\S+)\s*</label>', r.text)
        assert [value for value, _, _ in costs] == [str(n) for n in range(8)]
        assert costs[-1] == ("7", "checked", "7+")
        assert 'name="sets" value="Base"' in r.text
        assert 'name="sets" value="OnlySpawnable"' not in r.text
        assert 'name="sets" value="Special"' not in r.text

    def test_index_counter_visible(self, client: TestClient) -> None:
        r = client.get("/")
        # the reserved card is not counted
        assert "Found: 3" in r.text


@pytest.fixture
def htmx_config(client: TestClient) -> dict[str, object]:
    match = re.search(r"""<meta name="htmx-config" content='(.+?)'>""", client.get("/").text)
    assert match
    return json.loads(match[1])


def test_htmx_parses_a_table_row_next_to_other_parts(htmx_config: dict[str, object]) -> None:
    # An admin save answers with a <tr> and an out-of-band part. By default HTMX
    # wraps such an answer in a table, which loses the row.
    assert htmx_config["useTemplateFragments"] is True


def test_htmx_does_not_store_copies_of_the_page(htmx_config: dict[str, object]) -> None:
    # HX-Replace-Url makes HTMX save the whole page in localStorage on every
    # filter change, for a history that the page does not create.
    assert htmx_config["historyCacheSize"] == 0


class TestFilterPanel:
    @staticmethod
    def _form(client: TestClient, **params: object) -> str:
        text = client.get("/", params=params).text
        return text.split('id="filters"')[1].split("</form>")[0]

    @staticmethod
    def _set_summary(html: str) -> str:
        match = re.search(r'<summary id="set-summary"[^>]*>(.*?)</summary>', html, re.S)
        assert match is not None
        return match[1].strip()

    def test_own_filters_come_after_the_standard_ones(self, client: TestClient) -> None:
        form = self._form(client)
        assert re.findall(r"<legend>(.*?)</legend>", form) == [
            "Nations",
            "Kredits",
            "Other",
            "Types",
            "Rarity",
            "Set",
            "Combat Keywords",
            "Other abilities",
            "Mechanics",
            "Synergies",
        ]
        standard, own = form.split('id="own-filters"')
        assert 'name="q"' in standard
        assert 'name="spawnable"' in standard and 'name="reserved"' in standard
        assert 'name="permanent"' in standard
        assert 'name="exiles"' in own and 'name="owned"' in own

    def test_nations_keep_the_order_of_the_site(self, client: TestClient) -> None:
        nations = re.findall(r'name="factions" value="(\w+)"', self._form(client))
        assert nations[:4] == ["Germany", "Britain", "Soviet", "USA"]
        assert nations[-1] == "Neutral"

    def test_icon_boxes_have_a_name_and_a_tooltip(self, client: TestClient) -> None:
        form = self._form(client)
        for icon, label in (
            ("faction-Britain", "Britain"),
            ("type-countermeasure", "Countermeasure"),
            ("rarity-Elite", "Elite"),
        ):
            box = next(b for b in re.findall(r"<label.*?</label>", form, re.S) if f"#{icon}" in b)
            assert f'title="{label}"' in box
            assert f'aria-label="{label}"' in box

    def test_nation_has_a_plain_and_a_colored_icon(self, client: TestClient) -> None:
        form = self._form(client)
        assert '#faction-Poland"' in form
        assert '#faction-Poland-on"' in form

    @pytest.mark.parametrize(
        ("sets", "summary"),
        [([], "All sets"), (["Legions"], "Legions"), (["Legions", "Base"], "Sets: 2")],
    )
    def test_set_summary(self, client: TestClient, sets: list[str], summary: str) -> None:
        assert self._set_summary(self._form(client, sets=sets)) == summary
        partial = client.get("/cards", params={"sets": sets}).text
        assert self._set_summary(partial) == summary
        assert re.search(r'id="set-summary"[^>]*hx-swap-oob="true"', partial)

    def test_new_synergy_needs_no_template_change(
        self, db_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # A synergy is added in extra_abilities.toml and named in the locale files.
        monkeypatch.setattr(translate, "SYNERGIES", (*translate.SYNERGIES, "zeppelin"))
        names = {**LANGUAGE_EN.extra_ability_names, "zeppelin": "Zeppelin"}
        cfg = replace(LANGUAGE_EN, extra_ability_names=names)
        form = self._form(TestClient(create_app(db_path, lang_config=cfg)))
        synergies = form.split("<legend>Synergies</legend>")[1].split("</fieldset>")[0]
        assert 'name="extra_abilities" value="zeppelin"' in synergies
        assert "Zeppelin" in synergies

    def test_page_shows_each_live_part_once(self, client: TestClient) -> None:
        page = client.get("/").text
        assert page.count('id="counter"') == 1
        assert page.count('id="set-summary"') == 1
        assert "hx-swap-oob" not in page


class TestCardsPartial:
    def test_cards_partial_returns_table_only(self, client: TestClient) -> None:
        r = client.get("/cards", params={"view": "table"})
        assert r.status_code == 200
        # No <html> wrapper — partial response
        assert "<!doctype html>" not in r.text.lower()
        assert "<table" in r.text

    def test_cards_partial_includes_oob_counter(self, client: TestClient) -> None:
        r = client.get("/cards")
        assert 'id="counter"' in r.text
        assert 'hx-swap-oob="true"' in r.text

    def test_filter_by_faction(self, client: TestClient) -> None:
        r = client.get("/cards", params={"factions": "Soviet"})
        assert "Soviet Rifles" in r.text
        assert "Panzer" not in r.text

    def test_filter_text_search(self, client: TestClient) -> None:
        r = client.get("/cards", params={"q": "Panzer"})
        assert "Panzer" in r.text
        assert "Soviet Rifles" not in r.text

    def test_filter_text_search_by_description(self, client: TestClient) -> None:
        # "Standard rifles." is in text_en of sov_inf, not in its title
        r = client.get("/cards", params={"q": "Standard rifles."})
        assert "Soviet Rifles" in r.text
        assert "Panzer" not in r.text

    def test_owned_only_excludes_zero_qty(self, client: TestClient) -> None:
        r = client.get("/cards", params={"owned": "true"})
        assert "Soviet Rifles" in r.text  # qty=2
        assert "Panzer" not in r.text  # qty=0

    def test_permanent_pool_only(self, client: TestClient, db_path: Path) -> None:
        with get_connection(db_path) as conn:
            conn.execute("UPDATE cards SET permanent_pool = 1 WHERE cardId = 'ger_tank'")
        r = client.get("/cards", params={"permanent": "true"})
        assert re.findall(r'id="card-row-(\w+)"', r.text) == ["ger_tank"]
        page = client.get("/", params={"permanent": "true"}).text
        assert re.search(r'name="permanent" value="true" checked', page)

    def test_include_reserved(self, client: TestClient) -> None:
        r = client.get("/cards", params={"reserved": "true"})
        assert "Reserved" in r.text

    def test_faction_filter_includes_exiles_by_default(self, client: TestClient) -> None:
        # No exiles param at all → default ON → the Polish exile tank shows
        # up under a Soviet filter.
        r = client.get("/cards", params={"factions": "Soviet"})
        assert "T-34 76 PL" in r.text
        assert "Soviet Rifles" in r.text

    def test_exiles_off_hides_them_from_faction_filter(self, client: TestClient) -> None:
        # Unchecked box submits the hidden false only.
        r = client.get("/cards", params={"factions": "Soviet", "exiles": "false"})
        assert "T-34 76 PL" not in r.text
        assert "Soviet Rifles" in r.text

    def test_exiles_checked_submits_both_values(self, client: TestClient) -> None:
        # Checked box submits hidden false + checkbox true; last-wins → ON.
        r = client.get(
            "/cards", params=[("factions", "Soviet"), ("exiles", "false"), ("exiles", "true")]
        )
        assert "T-34 76 PL" in r.text

    def test_index_form_has_exiles_toggle_checked(self, client: TestClient) -> None:
        r = client.get("/")
        assert 'name="exiles"' in r.text
        assert 'value="true"' in r.text and "checked" in r.text

    def test_filter_by_single_ability(self, client: TestClient) -> None:
        r = client.get("/cards", params={"abilities": "blitz"})
        # sov_inf has blitz; ger_tank has heavyArmor1 only
        assert "Soviet Rifles" in r.text
        assert "Panzer" not in r.text

    def test_filter_by_multiple_abilities_or(self, client: TestClient) -> None:
        r = client.get("/cards", params=[("abilities", "blitz"), ("abilities", "heavyArmor")])
        assert "Soviet Rifles" in r.text
        assert "Panzer" in r.text

    def test_filter_by_unknown_ability_ignored(self, client: TestClient) -> None:
        r = client.get("/cards", params={"abilities": "bogus"})
        # Unknown ability → no filter → both visible
        assert "Soviet Rifles" in r.text
        assert "Panzer" in r.text

    def test_filter_by_extra_ability(self, client: TestClient, db_path: Path) -> None:
        # Mark sov_inf with legions extra ability
        with get_connection(db_path) as conn:
            conn.execute(
                "UPDATE cards SET extra_ability_legions = 1 WHERE cardId = ?", ("sov_inf",)
            )
            conn.commit()
        r = client.get("/cards", params={"extra_abilities": "legions"})
        assert "Soviet Rifles" in r.text
        assert "Panzer" not in r.text

    def test_search_finds_ability_names_and_titles(self, client: TestClient) -> None:
        # sov_inf has Blitz as an attribute only, not in its title or text.
        by_ability = client.get("/cards", params={"q": "Blitz"}).text
        assert "Soviet Rifles" in by_ability
        assert "Panzer" not in by_ability
        by_title = client.get("/cards", params={"q": "rifles"}).text
        assert "Soviet Rifles" in by_title
        assert "Panzer" not in by_title

    def test_filter_by_multiple_extra_abilities_or(self, client: TestClient, db_path: Path) -> None:
        with get_connection(db_path) as conn:
            conn.execute(
                "UPDATE cards SET extra_ability_legions = 1 WHERE cardId = ?", ("sov_inf",)
            )
            conn.execute(
                "UPDATE cards SET extra_ability_resistance = 1 WHERE cardId = ?", ("ger_tank",)
            )
            conn.commit()
        r = client.get(
            "/cards",
            params=[("extra_abilities", "legions"), ("extra_abilities", "resistance")],
        )
        assert "Soviet Rifles" in r.text
        assert "Panzer" in r.text


class TestPageAddress:
    """The filter form keeps its state in the page address.

    Reloading the page and the Edit button both open the current address, so a
    filter missing from it is lost.
    """

    @staticmethod
    def _address(client: TestClient, params: list[tuple[str, str]]) -> str | None:
        return client.get("/cards", params=params).headers.get("HX-Replace-Url")

    def test_address_keeps_the_filters(self, client: TestClient) -> None:
        address = self._address(
            client, [("factions", "Soviet"), ("factions", "USA"), ("q", "t 34")]
        )
        assert address == "/?factions=Soviet&factions=USA&q=t+34"

    def test_address_leaves_out_empty_fields(self, client: TestClient) -> None:
        assert self._address(client, [("factions", "Soviet"), ("q", "")]) == "/?factions=Soviet"

    def test_address_leaves_out_the_default_exiles_pair(self, client: TestClient) -> None:
        # A checked box submits the hidden "false" and its own "true".
        assert self._address(client, [("exiles", "false"), ("exiles", "true")]) == "/"

    def test_address_keeps_exiles_switched_off(self, client: TestClient) -> None:
        assert self._address(client, [("exiles", "false")]) == "/?exiles=false"

    def test_address_restores_the_same_page(self, client: TestClient) -> None:
        address = self._address(client, [("factions", "Germany"), ("exiles", "false")])
        assert address is not None
        page = client.get(address).text
        assert re.search(r'name="factions" value="Germany"\s+checked', page)
        assert "Panzer" in page
        assert "Soviet Rifles" not in page

    def test_full_page_does_not_change_the_address(self, client: TestClient) -> None:
        assert "HX-Replace-Url" not in client.get("/").headers


class TestQuantityUpdate:
    def test_update_quantity_persists(self, client: TestClient, db_path: Path) -> None:
        # Quantity edits must work regardless of edit_mode cookie — the toggle
        # is a UI affordance, not a server-side gate (localhost only).
        r = client.post(
            "/cards/sov_inf/quantity",
            data={"quantity": 3},
            cookies={"kardscm_edit": "1"},
        )
        assert r.status_code == 200
        assert 'value="3"' in r.text
        assert 'name="quantity"' in r.text
        with get_connection(db_path) as conn:
            row = conn.execute(
                "SELECT quantity FROM cards WHERE cardId = ?", ("sov_inf",)
            ).fetchone()
        assert row[0] == 3

    def test_update_quantity_clamps_negative_to_zero(self, client: TestClient) -> None:
        r = client.post(
            "/cards/sov_inf/quantity",
            data={"quantity": -5},
            cookies={"kardscm_edit": "1"},
        )
        assert r.status_code == 200
        assert 'value="0"' in r.text

    def test_update_quantity_unknown_card(self, client: TestClient) -> None:
        r = client.post("/cards/no_such_card/quantity", data={"quantity": 1})
        assert r.status_code == 404

    def test_update_quantity_clamps_above_rarity_max(
        self, client: TestClient, db_path: Path
    ) -> None:
        # sov_inf is Standard (max 4) — posting 99 should clamp to 4.
        r = client.post(
            "/cards/sov_inf/quantity",
            data={"quantity": 99},
            cookies={"kardscm_edit": "1"},
        )
        assert r.status_code == 200
        assert 'value="4"' in r.text
        with get_connection(db_path) as conn:
            row = conn.execute(
                "SELECT quantity FROM cards WHERE cardId = ?", ("sov_inf",)
            ).fetchone()
        assert row[0] == 4

    def test_update_quantity_clamps_limited_to_three(
        self, client: TestClient, db_path: Path
    ) -> None:
        # ger_tank is Limited (max 3) — posting 99 should clamp to 3.
        r = client.post(
            "/cards/ger_tank/quantity",
            data={"quantity": 99},
            cookies={"kardscm_edit": "1"},
        )
        assert r.status_code == 200
        assert 'value="3"' in r.text
        with get_connection(db_path) as conn:
            row = conn.execute(
                "SELECT quantity FROM cards WHERE cardId = ?", ("ger_tank",)
            ).fetchone()
        assert row[0] == 3

    def test_qty_cell_max_attr_reflects_rarity(self, client: TestClient) -> None:
        # Standard card — input max should be 4.
        r = client.get("/", cookies={"kardscm_edit": "1"})
        assert 'max="4"' in r.text

    def test_qty_cell_is_readonly_without_cookie(self, client: TestClient) -> None:
        # Default page: edit_mode is off, qty cells render as plain numbers.
        r = client.get("/")
        assert 'name="quantity"' not in r.text

    def test_qty_cell_is_editable_with_cookie(self, client: TestClient) -> None:
        r = client.get("/", cookies={"kardscm_edit": "1"})
        assert 'name="quantity"' in r.text
        assert "settle:600ms" in r.text


class TestEditToggle:
    def test_start_edit_sets_cookie(self, client: TestClient) -> None:
        r = client.post("/start-edit", headers={"HX-Current-URL": "/"})
        assert r.status_code == 200
        assert "kardscm_edit=1" in r.headers.get("set-cookie", "")

    def test_start_edit_hx_redirects_to_table_at_current_url(self, client: TestClient) -> None:
        r = client.post(
            "/start-edit",
            headers={"HX-Current-URL": "/?factions=Soviet"},
        )
        assert r.headers.get("HX-Redirect") == "/?factions=Soviet&view=table"

    def test_request_save_redirects_when_no_changes(self, client: TestClient) -> None:
        # Enter edit mode (takes snapshot), then immediately request save → no diff.
        client.post("/start-edit", headers={"HX-Current-URL": "/"})
        r = client.post(
            "/request-save",
            headers={"HX-Current-URL": "/"},
            cookies={"kardscm_edit": "1"},
        )
        assert r.status_code == 200
        assert "kardscm_edit=0" in r.headers.get("set-cookie", "")
        assert r.headers.get("HX-Redirect") == "/"

    def test_request_save_returns_modal_when_changes_exist(
        self, client: TestClient, db_path: Path
    ) -> None:
        # Start edit (snapshot: sov_inf qty=2), change it, then request-save.
        client.post("/start-edit", headers={"HX-Current-URL": "/"})
        client.post("/cards/sov_inf/quantity", data={"quantity": 4})
        r = client.post(
            "/request-save",
            headers={"HX-Current-URL": "/"},
            cookies={"kardscm_edit": "1"},
        )
        assert r.status_code == 200
        assert_window(r.text)
        assert "Soviet Rifles" in r.text
        # Before/after columns present
        assert "2" in r.text  # qty_before
        assert "4" in r.text  # qty_after

    def test_confirm_save_clears_cookie(self, client: TestClient) -> None:
        r = client.post("/confirm-save", headers={"HX-Current-URL": "/?factions=Soviet"})
        assert r.status_code == 200
        assert "kardscm_edit=0" in r.headers.get("set-cookie", "")
        assert r.headers.get("HX-Redirect") == "/?factions=Soviet"

    def test_undo_save_restores_quantities(self, client: TestClient, db_path: Path) -> None:
        # Snapshot at qty=2, change to 4, then undo → back to 2.
        client.post("/start-edit", headers={"HX-Current-URL": "/"})
        client.post("/cards/sov_inf/quantity", data={"quantity": 4})
        r = client.post("/undo-save", headers={"HX-Current-URL": "/?factions=Soviet"})
        assert r.status_code == 200
        assert "kardscm_edit=0" in r.headers.get("set-cookie", "")
        assert r.headers.get("HX-Redirect") == "/?factions=Soviet"
        with get_connection(db_path) as conn:
            row = conn.execute(
                "SELECT quantity FROM cards WHERE cardId = ?", ("sov_inf",)
            ).fetchone()
        assert row[0] == 2

    def test_close_save_modal_returns_empty(self, client: TestClient) -> None:
        r = client.post("/close-save-modal")
        assert r.status_code == 200
        assert r.text == ""


class TestEditToggleButtonRender:
    def test_toggle_button_visible_in_user_mode(self, client: TestClient) -> None:
        r = client.get("/")
        assert "/start-edit" in r.text
        assert "edit-toggle" in r.text

    def test_save_button_visible_in_edit_mode(self, client: TestClient) -> None:
        r = client.get("/", cookies={"kardscm_edit": "1"})
        assert "/request-save" in r.text
        assert "edit-toggle on" in r.text

    def test_toggle_button_hidden_in_admin_mode(self, db_path: Path) -> None:
        from kardscm.web.app import create_app

        admin_app = create_app(
            db_path,
            lang_config=LANGUAGE_EN,
            admin=True,
            backup_path=db_path.with_suffix(".db.bak.test"),
        )
        admin_client = TestClient(admin_app)
        r = admin_client.get("/")
        assert "/start-edit" not in r.text
        assert "/request-save" not in r.text


WINDOW_TEMPLATES = [
    "_modal.html",
    "_admin_form.html",
    "_save_modal.html",
    "_export_modal.html",
    "_sync_confirm.html",
    "_sync_diff.html",
    "_sync_drift.html",
    "_sync_empty.html",
    "_sync_error.html",
]


@pytest.mark.parametrize("name", WINDOW_TEMPLATES)
def test_every_window_uses_the_shared_frame(name: str) -> None:
    source = (TEMPLATES_DIR / name).read_text(encoding="utf-8")
    assert '{% extends "_window.html" %}' in source


def test_page_has_one_place_for_windows(client: TestClient) -> None:
    page = client.get("/").text
    assert re.search(r'<dialog id="window"[^>]*>\s*<div id="modal"></div>\s*</dialog>', page)


class TestCardModal:
    def test_modal_renders(self, client: TestClient) -> None:
        r = client.get("/cards/sov_inf")
        assert r.status_code == 200
        assert "Soviet Rifles" in r.text
        assert "Standard rifles." in r.text
        assert_window(r.text)

    def test_modal_lists_the_properties(self, client: TestClient) -> None:
        text = client.get("/cards/sov_inf").text
        details = dict(re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", text))
        assert details == {
            "Nation": "Soviet Union",
            "Type": "Infantry",
            "Rarity": "Standard",
            "Set": "Base",
            "Rotation": "Date unknown",
            "Abilities": "Blitz",
            "Owned": "2",
            "cardId": "<code>sov_inf</code>",
        }

    def test_modal_image_follows_the_page_language(self, db_path: Path) -> None:
        with get_connection(db_path) as conn:
            conn.execute(
                "UPDATE cards SET imageUrl = ? WHERE cardId = ?",
                ("/images/card/v55/en-EN/x.avif", "sov_inf"),
            )
            conn.commit()
        ru = TestClient(create_app(db_path, lang_config=LANGUAGE_RU)).get("/cards/sov_inf").text
        assert 'src="https://www.kards.com/images/card/v55/ru-RU/x.avif"' in ru
        assert 'data-stored="https://www.kards.com/images/card/v55/en-EN/x.avif"' in ru

    def test_modal_unknown_card(self, client: TestClient) -> None:
        r = client.get("/cards/no_such_card")
        assert r.status_code == 404


class TestI18n:
    def test_index_uses_en_strings_with_en_config(self, client: TestClient) -> None:
        r = client.get("/", params={"view": "table"})
        # English UI strings appear when LANGUAGE_EN is active
        assert LANGUAGE_EN.ui_strings["page_title"] in r.text
        assert LANGUAGE_EN.ui_strings["search_placeholder"] in r.text
        assert LANGUAGE_EN.ui_strings["toggle_owned"] in r.text
        assert LANGUAGE_EN.ui_strings["col_cost"] in r.text
        # Russian UI strings should not leak
        assert LANGUAGE_RU.ui_strings["page_title"] not in r.text

    def test_index_uses_ru_strings_with_ru_config(self, db_path: Path) -> None:
        ru_app = create_app(db_path, lang_config=LANGUAGE_RU)
        ru_client = TestClient(ru_app)
        r = ru_client.get("/", params={"view": "table"})
        assert LANGUAGE_RU.ui_strings["page_title"] in r.text
        assert LANGUAGE_RU.ui_strings["search_placeholder"] in r.text
        assert LANGUAGE_RU.ui_strings["toggle_owned"] in r.text
        assert LANGUAGE_RU.ui_strings["col_cost"] in r.text
        # English chrome should not leak
        assert LANGUAGE_EN.ui_strings["page_title"] not in r.text

    def test_modal_uses_translated_card_id_label(self, client: TestClient) -> None:
        r = client.get("/cards/sov_inf")
        assert LANGUAGE_EN.ui_strings["card_id_label"] in r.text


class TestResolveLang:
    def test_none_returns_none(self) -> None:
        assert _resolve_lang(None) is None
        assert _resolve_lang("") is None

    def test_known_codes_return_configs(self) -> None:
        assert _resolve_lang("en") is LANGUAGE_EN
        assert _resolve_lang("ru") is LANGUAGE_RU

    def test_unknown_code_falls_back_to_english(self) -> None:
        # Unknown codes log a warning and fall back to English (no SystemExit).
        assert _resolve_lang("zz") is LANGUAGE_EN

    def test_compound_code_matches_case_sensitively(self) -> None:
        # 'RU' (uppercase) is not a registry key — falls back to English.
        assert _resolve_lang("RU") is LANGUAGE_EN


class TestAdminHostGuard:
    def test_admin_blocked_on_non_loopback_host(self, db_path: Path) -> None:
        from kardscm.web.app import run

        with pytest.raises(SystemExit, match="not allowed"):
            run(db_path=db_path, host="0.0.0.0", admin=True, open_browser=False)

    def test_admin_allowed_on_loopback(self, db_path: Path, monkeypatch) -> None:
        import kardscm.web.app as app_mod

        monkeypatch.setattr(app_mod, "backup_database", lambda p: p.with_suffix(".bak.test"))
        started = []

        def fake_uvicorn_run(app, **kwargs):
            started.append(kwargs.get("host"))

        monkeypatch.setattr("uvicorn.run", fake_uvicorn_run)
        app_mod.run(db_path=db_path, host="127.0.0.1", admin=True, open_browser=False)
        assert started == ["127.0.0.1"]


class TestLegacyDatabase:
    """A pre-0.6.0 DB (`attributes` column) is rebuilt only after a backup."""

    @pytest.fixture
    def legacy_db(self, tmp_path: Path) -> Path:
        path = tmp_path / "collection.db"
        with closing(sqlite3.connect(path)) as conn:
            conn.executescript(
                """
                CREATE TABLE cards (cardId TEXT PRIMARY KEY, attributes TEXT, quantity INTEGER);
                CREATE TABLE decks (deck_id INTEGER PRIMARY KEY, name TEXT);
                INSERT INTO cards VALUES ('abc', '["blitz"]', 3);
                INSERT INTO decks VALUES (1, 'My Deck');
                """
            )
        return path

    @staticmethod
    def _assert_backup_has_user_data(db: Path) -> None:
        backup = db.with_name("collection.db.bak")
        assert backup.exists()
        with closing(sqlite3.connect(backup)) as conn:
            assert conn.execute("SELECT cardId, quantity FROM cards").fetchall() == [("abc", 3)]
            assert conn.execute("SELECT name FROM decks").fetchall() == [("My Deck",)]

    def test_run_backs_up_before_rebuild(self, legacy_db: Path) -> None:
        with pytest.raises(SystemExit) as exc_info:
            run(db_path=legacy_db, open_browser=False)

        self._assert_backup_has_user_data(legacy_db)
        assert "Backup saved to" in str(exc_info.value)

    def test_open_conn_backs_up_before_rebuild(self, legacy_db: Path) -> None:
        with pytest.raises(SystemExit) as exc_info:
            _open_conn(legacy_db)

        self._assert_backup_has_user_data(legacy_db)
        assert "Backup saved to" in str(exc_info.value)


class TestLocaleWarningStrip:
    def test_strip_visible_when_warnings_present(self, db_path: Path) -> None:
        cfg = replace(LANGUAGE_EN, fallback_warnings=["abilities.mobilize"])
        app = create_app(db_path, lang_config=cfg)
        client = TestClient(app)
        r = client.get("/")
        assert r.status_code == 200
        assert 'class="locale-warning-strip"' in r.text
        assert "abilities.mobilize" in r.text

    def test_strip_absent_when_no_warnings(self, client: TestClient) -> None:
        r = client.get("/")
        assert r.status_code == 200
        assert "locale-warning-strip" not in r.text
