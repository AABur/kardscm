"""Tests for kardscm.commands business logic."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
from openpyxl import Workbook, load_workbook

from kardscm.commands import (
    add_deck,
    add_decks,
    apply_sync_changes,
    export_collection,
    export_deck,
    fetch_and_compute_diff,
    remove_deck,
    sync_collection,
    update_collection,
)
from kardscm.commands.decks import _select_deck
from kardscm.commands.export import _read_xlsx_quantities
from kardscm.diff import format_console_report, format_markdown_report, is_empty
from kardscm.locales import LANGUAGE_EN, LANGUAGE_RU
from kardscm.scraping import ApiUnavailableError
from kardscm.storage import (
    fetch_all_decks,
    fetch_cards,
    fetch_deck_cards,
    get_connection,
    initialize_schema,
    insert_deck,
    insert_deck_cards,
    set_metadata,
    upsert_cards,
)


class TestExportCollection:
    @pytest.fixture()
    def db_path(self, tmp_path, make_card):
        path = str(tmp_path / "test.db")
        with get_connection(path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card()])
        return path

    @patch("kardscm.commands.export.get_language_config")
    def test_no_cards_raises(self, mock_config, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        db_path = str(tmp_path / "empty.db")
        with pytest.raises(SystemExit, match="No cards"):
            export_collection("json", str(tmp_path / "out.json"), db_path=db_path)

    @patch("kardscm.commands.export.get_language_config")
    def test_xlsx(self, mock_config, db_path, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        out = tmp_path / "out.xlsx"
        export_collection("xlsx", str(out), db_path=db_path)
        assert out.exists()

    @patch("kardscm.commands.export.get_language_config")
    def test_json(self, mock_config, db_path, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        out = tmp_path / "out.json"
        export_collection("json", str(out), db_path=db_path)
        assert out.exists()

    @patch("kardscm.commands.export.get_language_config")
    def test_unsupported_format(self, mock_config, db_path, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        with pytest.raises(ValueError, match="Unsupported format"):
            export_collection("pdf", str(tmp_path / "out.pdf"), db_path=db_path)


class TestUpdateCollection:
    @patch("kardscm.commands.export.get_language_config")
    def test_file_not_found(self, mock_config, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        db_path = str(tmp_path / "test.db")
        missing = str(tmp_path / "missing.xlsx")
        with pytest.raises(SystemExit, match="Failed to read file"):
            update_collection(missing, db_path=db_path)

    @patch("kardscm.commands.export.get_language_config")
    def test_success(self, mock_config, tmp_path, make_card):
        mock_config.return_value = LANGUAGE_EN

        db_path = str(tmp_path / "test.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card()])

        xlsx_path = tmp_path / "update.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.append(LANGUAGE_EN.export_headers)
        ws.append(["USA", "Alpha", "Infantry", "Standard", "", "Base", 3, "1", "1", "1", ""])
        wb.save(str(xlsx_path))

        update_collection(str(xlsx_path), db_path=db_path)

        with get_connection(db_path) as conn:
            cards = fetch_cards(conn)
        assert cards[0]["quantity"] == 3


class TestUpdateCollectionSpawnables:
    """A card that only appears during a match can share nation and title with
    an ordinary card: a veteran version (set "Special") or a spawned card."""

    @staticmethod
    def _quantities(db_path):
        with get_connection(db_path) as conn:
            return {c["cardId"]: c["quantity"] for c in fetch_cards(conn)}

    @pytest.fixture(params=["Special", "OnlySpawnable"])
    def twin_set(self, request):
        return request.param

    @pytest.fixture(params=["base first", "twin first"])
    def db_path(self, request, twin_set, tmp_path, make_card):
        cards = [make_card(cardId="alpha"), make_card(cardId="alpha_twin", set=twin_set)]
        if request.param == "twin first":
            cards.reverse()
        path = str(tmp_path / "test.db")
        with get_connection(path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, cards)
            conn.execute("UPDATE cards SET quantity = 2 WHERE cardId = 'alpha'")
        return path

    @pytest.mark.parametrize("lang", ["en", "ru"])
    def test_unedited_round_trip_changes_nothing(self, db_path, tmp_path, lang):
        xlsx = str(tmp_path / "cards.xlsx")
        export_collection("xlsx", xlsx, db_path=db_path, lang=lang)
        update_collection(xlsx, db_path=db_path, lang=lang)

        assert self._quantities(db_path) == {"alpha": 2, "alpha_twin": 0}

    @pytest.mark.parametrize(
        ("lang", "header", "nation", "title", "base_set"),
        [
            ("en", ("Nation", "Name", "Set", "Quantity"), "USA", "Alpha", "Base"),
            ("ru", ("Нация", "Название", "Сет", "Количество"), "США", "Альфа", "Базовый"),
        ],
        ids=["en", "ru"],
    )
    @pytest.mark.parametrize("twin_row_first", [False, True])
    def test_only_the_base_row_counts(
        self, db_path, twin_set, tmp_path, twin_row_first, lang, header, nation, title, base_set
    ):
        rows = [(nation, title, base_set, 3), (nation, title, twin_set, 1)]
        if twin_row_first:
            rows.reverse()
        wb = Workbook()
        for row in [header, *rows]:
            wb.active.append(row)
        xlsx = str(tmp_path / "cards.xlsx")
        wb.save(xlsx)

        update_collection(xlsx, db_path=db_path, lang=lang)

        assert self._quantities(db_path) == {"alpha": 3, "alpha_twin": 0}


class TestSyncCollection:
    @staticmethod
    def _list_diff_files(directory: Path) -> list[Path]:
        return sorted(directory.glob("sync-diff-*.md"))

    @patch("kardscm.commands.sync.get_language_config")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_first_sync_writes_all_new_cards(
        self, mock_scrape, mock_config, tmp_path, make_card, monkeypatch
    ):
        """Empty DB + non-empty scrape: every card lands in 'new' and
        interactive approval (auto via --yes) writes everything."""
        mock_config.return_value = LANGUAGE_EN
        mock_scrape.return_value = [make_card()]
        monkeypatch.chdir(tmp_path)

        db_path = str(tmp_path / "sync.db")
        sync_collection(db_path=db_path, yes=True)

        with get_connection(db_path) as conn:
            cards = fetch_cards(conn)
        assert len(cards) == 1
        assert json.loads(cards[0]["title"])["en-EN"] == "Alpha"
        assert self._list_diff_files(tmp_path) == []  # no report unless asked

    @patch("kardscm.commands.sync.get_language_config")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_empty_diff_no_prompts_no_report(
        self, mock_scrape, mock_config, tmp_path, make_card, monkeypatch
    ):
        """If old equals new, sync skips prompts/report and updates last_sync."""
        mock_config.return_value = LANGUAGE_EN
        card = make_card()
        mock_scrape.return_value = [card]
        monkeypatch.chdir(tmp_path)

        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [card])

        sync_collection(db_path=db_path)

        assert self._list_diff_files(tmp_path) == []
        with get_connection(db_path) as conn:
            row = conn.execute("SELECT value FROM metadata WHERE key='last_sync'").fetchone()
        assert row is not None

    @patch("kardscm.commands.sync.get_language_config")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_diff_only_makes_no_db_changes_and_writes_nothing(
        self, mock_scrape, mock_config, tmp_path, make_card, monkeypatch
    ):
        mock_config.return_value = LANGUAGE_EN
        old = make_card(kredits=2)
        new = make_card(kredits=5)
        mock_scrape.return_value = [new]
        monkeypatch.chdir(tmp_path)

        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [old])

        sync_collection(db_path=db_path, diff_only=True)

        with get_connection(db_path) as conn:
            cards = fetch_cards(conn)
        assert cards[0]["kredits"] == 2  # unchanged
        assert self._list_diff_files(tmp_path) == []

    @patch("kardscm.commands.sync.scrape_cards")
    def test_diff_only_with_empty_diff_makes_no_db_changes(self, mock_scrape, tmp_path, make_card):
        """A preview must not record a sync that did not happen."""
        card = make_card()
        mock_scrape.return_value = [card]

        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [card])
            set_metadata(conn, "last_sync", "2026-01-01T00:00:00")
            set_metadata(conn, "language", "en")
            before = list(conn.iterdump())

        sync_collection(db_path=db_path, lang="ru", diff_only=True)

        with get_connection(db_path) as conn:
            assert list(conn.iterdump()) == before

    @patch("kardscm.commands.sync.typer.confirm", return_value=False)
    @patch("kardscm.commands.sync.get_language_config")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_user_rejects_aborts_without_db_changes(
        self,
        mock_scrape,
        mock_config,
        _confirm,
        tmp_path,
        make_card,
        monkeypatch,
    ):
        mock_config.return_value = LANGUAGE_EN
        old = make_card(kredits=2)
        new = make_card(kredits=5)
        mock_scrape.return_value = [new]
        monkeypatch.chdir(tmp_path)

        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [old])

        sync_collection(db_path=db_path)

        with get_connection(db_path) as conn:
            cards = fetch_cards(conn)
            last_sync = conn.execute("SELECT value FROM metadata WHERE key='last_sync'").fetchone()
        assert cards[0]["kredits"] == 2  # rejected — DB untouched
        assert last_sync is None  # rejection does not bump last_sync
        assert self._list_diff_files(tmp_path) == []

    @patch("kardscm.commands.sync.delete_cards")
    @patch("kardscm.commands.sync.get_language_config")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_yes_flag_applies_writes_and_deletes(
        self,
        mock_scrape,
        mock_config,
        mock_delete,
        tmp_path,
        make_card,
        monkeypatch,
    ):
        """--yes: removed-card category triggers delete_cards on approval."""
        mock_config.return_value = LANGUAGE_EN
        existing = make_card(cardId="A")
        going_away = make_card(cardId="B", title=json.dumps({"en-EN": "Bravo"}))
        mock_scrape.return_value = [existing]
        monkeypatch.chdir(tmp_path)

        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [existing, going_away])

        sync_collection(db_path=db_path, yes=True)

        mock_delete.assert_called_once()
        deleted_ids = list(mock_delete.call_args[0][1])
        assert deleted_ids == ["B"]

    @patch("kardscm.commands.sync.scrape_cards")
    def test_rarity_only_change_is_saved(self, mock_scrape, tmp_path, make_card):
        mock_scrape.return_value = [make_card(rarity="Elite")]
        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card(rarity="Standard")])
            conn.execute("UPDATE cards SET quantity = 1")

        sync_collection(db_path=db_path, yes=True)

        with get_connection(db_path) as conn:
            card = fetch_cards(conn)[0]
        assert (card["rarity"], card["quantity"]) == ("Elite", 1)

    @patch("kardscm.commands.sync.get_language_config")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_diff_report_custom_path(
        self, mock_scrape, mock_config, tmp_path, make_card, monkeypatch
    ):
        mock_config.return_value = LANGUAGE_EN
        mock_scrape.return_value = [make_card(kredits=9)]
        monkeypatch.chdir(tmp_path)

        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card(kredits=2)])

        custom = tmp_path / "subdir" / "out.md"
        custom.parent.mkdir()
        sync_collection(db_path=db_path, diff_only=True, diff_report_path=custom)

        assert custom.exists()
        assert "kredits" in custom.read_text(encoding="utf-8")

    @patch("kardscm.commands.sync.get_language_config")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_unreachable_api_aborts_sync_with_readable_message(
        self, mock_scrape, mock_config, tmp_path, make_card
    ):
        mock_config.return_value = LANGUAGE_EN
        mock_scrape.side_effect = ApiUnavailableError("https://x.test/graphql: no route to host")

        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card(kredits=2)])

        with pytest.raises(SystemExit, match="no route to host.*unchanged"):
            sync_collection(db_path=db_path, yes=True)

        with get_connection(db_path) as conn:
            assert [c["kredits"] for c in fetch_cards(conn)] == [2]

    @patch("kardscm.commands.sync.get_language_config")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_contract_drift_aborts_sync(
        self, mock_scrape, mock_config, tmp_path, make_card, monkeypatch
    ):
        """API contract drift halts the sync (exit non-zero, DB untouched)."""
        from kardscm.commands.sync import OBSERVED_SNAPSHOT_KEY
        from kardscm.scraping import ApiContractDriftError
        from kardscm.scraping.baseline import DriftReport

        mock_config.return_value = LANGUAGE_EN
        report = DriftReport()
        report.added_json_keys.append("newField")
        observed = {
            "captured_at": "2026-01-01T00:00:00+00:00",
            "card_count": 5,
            "node_keys": ["cardId"],
            "json_keys": {"newField": 5},
            "enum_values": {},
        }
        mock_scrape.side_effect = ApiContractDriftError(report, observed)
        monkeypatch.chdir(tmp_path)

        db_path = str(tmp_path / "sync.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card(kredits=2)])

        with pytest.raises(SystemExit):
            sync_collection(db_path=db_path)

        with get_connection(db_path) as conn:
            cards = fetch_cards(conn)
            last_sync = conn.execute("SELECT value FROM metadata WHERE key='last_sync'").fetchone()
            stashed = conn.execute(
                "SELECT value FROM metadata WHERE key=?", (OBSERVED_SNAPSHOT_KEY,)
            ).fetchone()
        assert cards[0]["kredits"] == 2  # DB untouched
        assert last_sync is None
        # The reviewed shape is stashed for `baseline accept` — and no files.
        assert json.loads(stashed[0])["json_keys"] == {"newField": 5}
        assert not list(tmp_path.glob("sync-schema-*"))


class TestFetchAndComputeDiff:
    @patch("kardscm.commands.sync.scrape_cards")
    def test_returns_report_and_new_cards(self, mock_scrape, tmp_path, make_card):
        """Helper returns (report, new_cards, timestamp) without writing DB."""
        old = make_card(kredits=2)
        new = make_card(kredits=5)
        mock_scrape.return_value = [new]

        db_path = str(tmp_path / "fc.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [old])

        report, new_cards, timestamp = fetch_and_compute_diff(db_path, LANGUAGE_EN)

        assert new_cards == [new]
        assert report["new"] == []
        assert len(report["changed"]) == 1
        assert report["changed"][0]["card"]["cardId"] == "card-1"
        assert isinstance(timestamp, str) and len(timestamp) > 0

        # DB must be untouched.
        with get_connection(db_path) as conn:
            cards = fetch_cards(conn)
        assert cards[0]["kredits"] == 2

    @patch("kardscm.commands.sync.scrape_cards")
    def test_empty_db_routes_all_cards_to_new(self, mock_scrape, tmp_path, make_card):
        new = make_card()
        mock_scrape.return_value = [new]

        db_path = str(tmp_path / "fc_empty.db")
        report, new_cards, _ = fetch_and_compute_diff(db_path, LANGUAGE_EN)

        assert new_cards == [new]
        assert len(report["new"]) == 1
        assert report["changed"] == []


class TestApplySyncChanges:
    @patch("kardscm.commands.sync.scrape_cards")
    def test_writes_db_and_report(self, mock_scrape, tmp_path, make_card):
        old = make_card(kredits=2)
        new = make_card(kredits=5)
        mock_scrape.return_value = [new]

        db_path = str(tmp_path / "ap.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [old])

        report, new_cards, timestamp = fetch_and_compute_diff(db_path, LANGUAGE_EN)
        report_path = tmp_path / "out.md"

        result = apply_sync_changes(
            db_path,
            new_cards,
            report,
            LANGUAGE_EN,
            timestamp,
            diff_report_path=report_path,
        )

        assert result == report_path
        assert report_path.exists()
        assert "kredits" in report_path.read_text(encoding="utf-8")
        with get_connection(db_path) as conn:
            cards = fetch_cards(conn)
            row = conn.execute("SELECT value FROM metadata WHERE key='last_sync'").fetchone()
        assert cards[0]["kredits"] == 5
        assert row is not None

    @patch("kardscm.commands.sync.scrape_cards")
    def test_empty_report_only_updates_metadata(self, mock_scrape, tmp_path, make_card):
        card = make_card()
        mock_scrape.return_value = [card]

        db_path = str(tmp_path / "ap_empty.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [card])

        report, new_cards, timestamp = fetch_and_compute_diff(db_path, LANGUAGE_EN)
        report_path = tmp_path / "should_not_exist.md"

        result = apply_sync_changes(
            db_path,
            new_cards,
            report,
            LANGUAGE_EN,
            timestamp,
            diff_report_path=report_path,
        )

        assert result is None
        assert not report_path.exists()
        with get_connection(db_path) as conn:
            row = conn.execute("SELECT value FROM metadata WHERE key='last_sync'").fetchone()
        assert row is not None

    @patch("kardscm.commands.sync.delete_cards")
    @patch("kardscm.commands.sync.scrape_cards")
    def test_removed_cards_trigger_delete(self, mock_scrape, mock_delete, tmp_path, make_card):
        existing = make_card(cardId="A")
        going_away = make_card(cardId="B", title=json.dumps({"en-EN": "Bravo"}))
        mock_scrape.return_value = [existing]

        db_path = str(tmp_path / "ap_rm.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [existing, going_away])

        report, new_cards, timestamp = fetch_and_compute_diff(db_path, LANGUAGE_EN)

        apply_sync_changes(
            db_path,
            new_cards,
            report,
            LANGUAGE_EN,
            timestamp,
            diff_report_path=tmp_path / "r.md",
        )

        mock_delete.assert_called_once()
        deleted_ids = list(mock_delete.call_args[0][1])
        assert deleted_ids == ["B"]


class TestSyncRemovesDeckCard:
    """The API dropped a card that saved decks use."""

    @pytest.fixture()
    def db_path(self, tmp_path, make_card):
        """Alpha and Bravo, a deck with both, a deck with Bravo only."""
        path = str(tmp_path / "sync.db")
        alpha = {"nation": "usa", "name": "Alpha", "quantity": 1, "cost": 1}
        bravo = {"nation": "usa", "name": "Bravo", "quantity": 2, "cost": 1}
        with get_connection(path) as conn:
            initialize_schema(conn)
            upsert_cards(
                conn,
                [
                    make_card(cardId="A", kredits=2),
                    make_card(cardId="B", title=json.dumps({"en-EN": "Bravo", "ru-RU": "Браво"})),
                ],
            )
            for name, cards in (("Both", [alpha, bravo]), ("Only Bravo", [bravo])):
                deck = {"name": name, "major_power": "usa", "ally": None, "hq": None}
                deck_id = insert_deck(conn, {**deck, "deck_code": None, "cards": []})
                insert_deck_cards(conn, deck_id, cards, "en-EN")
        return path

    @pytest.fixture(autouse=True)
    def api_without_bravo(self, make_card):
        with patch("kardscm.commands.sync.scrape_cards") as mock_scrape:
            mock_scrape.return_value = [make_card(cardId="A", kredits=5)]
            yield

    @staticmethod
    def _state(db_path):
        with get_connection(db_path) as conn:
            return {
                "kredits": {c["cardId"]: c["kredits"] for c in fetch_cards(conn)},
                "decks": {
                    d["name"]: [c["deck_quantity"] for c in fetch_deck_cards(conn, d["deck_id"])]
                    for d in fetch_all_decks(conn)
                },
                "last_sync": conn.execute(
                    "SELECT value FROM metadata WHERE key = 'last_sync'"
                ).fetchone(),
            }

    def test_card_leaves_collection_and_every_deck(self, db_path):
        sync_collection(db_path=db_path, yes=True)

        state = self._state(db_path)
        assert state["kredits"] == {"A": 5}
        assert state["decks"] == {"Both": [1], "Only Bravo": []}

        # The next sync has nothing left to do.
        report, _, _ = fetch_and_compute_diff(db_path, LANGUAGE_EN)
        assert is_empty(report)

    @pytest.mark.parametrize("failing_step", ["delete_cards", "apply_extra_abilities_seed"])
    def test_failed_step_leaves_database_unchanged(self, failing_step, db_path):
        before = self._state(db_path)
        with (
            patch(
                f"kardscm.commands.sync.{failing_step}",
                side_effect=sqlite3.OperationalError("disk I/O error"),
            ),
            pytest.raises(sqlite3.OperationalError),
        ):
            sync_collection(db_path=db_path, yes=True)

        assert self._state(db_path) == before

    def test_failed_last_write_leaves_database_unchanged(self, db_path):
        def fail_on_language(conn, key, value, **kwargs):
            if key == "language":
                raise sqlite3.OperationalError("disk I/O error")
            set_metadata(conn, key, value, **kwargs)

        before = self._state(db_path)
        with (
            patch("kardscm.commands.sync.set_metadata", side_effect=fail_on_language),
            pytest.raises(sqlite3.OperationalError),
        ):
            sync_collection(db_path=db_path, yes=True)

        assert self._state(db_path) == before

    @pytest.mark.parametrize(
        ("lang_config", "line"),
        [
            (LANGUAGE_EN, "Removed from decks: Both, Only Bravo"),
            (LANGUAGE_RU, "Удаляется из колод: Both, Only Bravo"),
        ],
    )
    def test_diff_names_the_decks(self, lang_config, line, db_path):
        report, _, timestamp = fetch_and_compute_diff(db_path, lang_config)

        assert line in format_console_report(report, lang_config)
        assert f"  - {line}" in format_markdown_report(report, lang_config, timestamp)

    def test_diff_mentions_no_decks_for_unused_card(self, db_path):
        with get_connection(db_path) as conn:
            conn.execute("DELETE FROM decks")
        report, _, _ = fetch_and_compute_diff(db_path, LANGUAGE_EN)

        out = format_console_report(report, LANGUAGE_EN)
        assert "Bravo" in out
        assert "decks" not in out


class TestExportDeck:
    @pytest.fixture()
    def deck_db_path(self, tmp_path, make_card):
        db_path = str(tmp_path / "test.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card(title=json.dumps({"en-EN": "Alpha"}))])
            deck_id = insert_deck(
                conn,
                {
                    "name": "Test Deck",
                    "major_power": "usa",
                    "ally": None,
                    "hq": None,
                    "deck_code": None,
                    "cards": [],
                },
            )
            insert_deck_cards(
                conn,
                deck_id,
                [{"nation": "usa", "name": "Alpha", "quantity": 2, "cost": 1}],
                "en-EN",
            )
            conn.commit()
        return db_path

    @patch("kardscm.commands.decks.get_language_config")
    @patch("kardscm.commands.decks._select_deck")
    def test_export_json(self, mock_select, mock_config, deck_db_path, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        mock_select.return_value = {
            "deck_id": 1,
            "name": "Test Deck",
            "major_power": "usa",
            "ally": None,
            "hq": None,
        }

        out = tmp_path / "deck.json"
        export_deck("json", str(out), db_path=deck_db_path)
        assert out.exists()

    def test_export_xlsx_creates_missing_workbook(self, deck_db_path, tmp_path):
        out = tmp_path / "deck.xlsx"
        with patch("builtins.input", return_value="1"):
            export_deck("xlsx", str(out), db_path=deck_db_path)

        # Only the deck sheet: no empty default sheet from openpyxl.
        wb = load_workbook(out)
        assert wb.sheetnames == ["Test Deck"]
        assert wb["Test Deck"].cell(row=9, column=1).value == "Alpha"

    def test_export_xlsx_adds_sheet_to_existing_workbook(self, deck_db_path, tmp_path):
        out = tmp_path / "cards.xlsx"
        existing = Workbook()
        existing.active.title = "Collection"
        existing.active["A1"] = "keep me"
        existing.save(out)

        with patch("builtins.input", return_value="1"):
            export_deck("xlsx", str(out), db_path=deck_db_path)

        wb = load_workbook(out)
        assert wb.sheetnames == ["Collection", "Test Deck"]
        assert wb["Collection"]["A1"].value == "keep me"

    @patch("kardscm.commands.decks.get_language_config")
    @patch("kardscm.commands.decks._select_deck")
    def test_no_cards_raises(self, mock_select, mock_config, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        db_path = str(tmp_path / "test.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            insert_deck(
                conn,
                {
                    "name": "Empty",
                    "major_power": "usa",
                    "ally": None,
                    "hq": None,
                    "deck_code": None,
                    "cards": [],
                },
            )
            conn.commit()

        mock_select.return_value = {"deck_id": 1, "name": "Empty"}
        with pytest.raises(SystemExit, match="no cards"):
            export_deck("json", str(tmp_path / "out.json"), db_path=db_path)


class TestSelectDeck:
    def test_no_decks(self, db_connection):
        with pytest.raises(SystemExit, match="No decks.*'kardscm deck add'"):
            _select_deck(db_connection)

    def test_valid_choice(self, db_connection):
        insert_deck(
            db_connection,
            {
                "name": "Deck A",
                "major_power": "usa",
                "ally": None,
                "hq": None,
                "deck_code": None,
                "cards": [],
            },
        )
        db_connection.commit()

        with patch("builtins.input", return_value="1"):
            result = _select_deck(db_connection)
        assert result["name"] == "Deck A"

    def test_invalid_input(self, db_connection):
        insert_deck(
            db_connection,
            {
                "name": "Deck A",
                "major_power": "usa",
                "ally": None,
                "hq": None,
                "deck_code": None,
                "cards": [],
            },
        )
        db_connection.commit()

        with patch("builtins.input", return_value="abc"):
            with pytest.raises(SystemExit, match="Invalid input"):
                _select_deck(db_connection)

    def test_out_of_range(self, db_connection):
        insert_deck(
            db_connection,
            {
                "name": "Deck A",
                "major_power": "usa",
                "ally": None,
                "hq": None,
                "deck_code": None,
                "cards": [],
            },
        )
        db_connection.commit()

        with patch("builtins.input", return_value="5"):
            with pytest.raises(SystemExit, match="Invalid choice"):
                _select_deck(db_connection)


class TestReadXlsxQuantities:
    def test_file_not_found(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            _read_xlsx_quantities(str(tmp_path / "missing.xlsx"), LANGUAGE_EN)

    def test_missing_columns(self, tmp_path):
        xlsx = tmp_path / "bad.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.append(["Wrong", "Headers"])
        wb.save(str(xlsx))

        with pytest.raises(ValueError, match="Missing required columns"):
            _read_xlsx_quantities(str(xlsx), LANGUAGE_EN)


class TestAddDeck:
    @pytest.fixture()
    def exile_card_data(self, make_card):
        return make_card(
            cardId="card-poland-exile",
            importId="imp-exile",
            faction="Poland",
            type="plane",
            title=json.dumps({"en-EN": "IL-2M PL", "ru-RU": "Ил-2М PL"}),
            text=json.dumps({"en-EN": "Exile card"}),
            kredits=3,
            attack=2,
            defense=2,
            exile="Soviet",
        )

    @pytest.fixture()
    def empty_db(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
        return db_path

    @pytest.fixture()
    def db_with_card(self, tmp_path, make_card):
        db_path = str(tmp_path / "test.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card(title=json.dumps({"en-EN": "Alpha"}))])
        return db_path

    @pytest.fixture()
    def db_with_exile(self, tmp_path, exile_card_data):
        db_path = str(tmp_path / "test.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [exile_card_data])
        return db_path

    @patch("kardscm.commands.decks.get_language_config")
    def test_file_not_found(self, mock_config, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        with pytest.raises(RuntimeError, match="Failed to parse deck"):
            add_deck(str(tmp_path / "missing.txt"), db_path=str(tmp_path / "t.db"))

    @patch("kardscm.commands.decks.get_language_config")
    def test_card_not_found_no_exile(self, mock_config, empty_db, tmp_path):
        mock_config.return_value = LANGUAGE_EN

        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "New Deck\nMajor power: soviet\n\nsoviet:\n1x (1K) MISSING\n",
            encoding="utf-8",
        )

        with pytest.raises(RuntimeError, match="Cards not found"):
            add_deck(str(deck_file), db_path=empty_db)

    @patch("kardscm.commands.decks.get_language_config")
    def test_exile_fallback_success(self, mock_config, db_with_exile, tmp_path):
        mock_config.return_value = LANGUAGE_EN

        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "Soviet Deck\nMajor power: soviet\n\nsoviet:\n0x (3K) IL-2M PL\n",
            encoding="utf-8",
        )

        add_deck(str(deck_file), db_path=db_with_exile)

        with get_connection(db_with_exile) as conn:
            decks = fetch_all_decks(conn)
        assert len(decks) == 1
        assert decks[0]["name"] == "Soviet Deck"

    @patch("kardscm.commands.decks.get_language_config")
    def test_quantity_mismatch_no_update(self, mock_config, db_with_card, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        with get_connection(db_with_card) as conn:
            conn.execute("UPDATE cards SET quantity = 1 WHERE cardId = 'card-1'")
            conn.commit()

        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "Alpha Deck\nMajor power: usa\n\nusa:\n2x (1K) Alpha\n",
            encoding="utf-8",
        )

        with pytest.raises(RuntimeError, match="quantity mismatch"):
            add_deck(str(deck_file), db_path=db_with_card)

    @patch("kardscm.commands.decks.get_language_config")
    def test_quantity_mismatch_with_update(self, mock_config, db_with_card, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        with get_connection(db_with_card) as conn:
            conn.execute("UPDATE cards SET quantity = 1 WHERE cardId = 'card-1'")
            conn.commit()

        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "Alpha Deck\nMajor power: usa\n\nusa:\n2x (1K) Alpha\n",
            encoding="utf-8",
        )

        add_deck(str(deck_file), update=True, db_path=db_with_card)

        with get_connection(db_with_card) as conn:
            cards = fetch_cards(conn)
        assert cards[0]["quantity"] == 2

    @patch("kardscm.commands.decks.get_language_config")
    def test_deck_below_collection_is_not_a_mismatch(self, mock_config, db_with_card, tmp_path):
        """A deck may use fewer copies than the player owns."""
        mock_config.return_value = LANGUAGE_EN
        with get_connection(db_with_card) as conn:
            conn.execute("UPDATE cards SET quantity = 4 WHERE cardId = 'card-1'")
            conn.commit()

        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "Alpha Deck\nMajor power: usa\n\nusa:\n2x (1K) Alpha\n",
            encoding="utf-8",
        )

        add_deck(str(deck_file), db_path=db_with_card)

        with get_connection(db_with_card) as conn:
            assert fetch_all_decks(conn)[0]["name"] == "Alpha Deck"

    @patch("kardscm.commands.decks.get_language_config")
    def test_update_never_lowers_collection_quantity(self, mock_config, db_with_card, tmp_path):
        """--update raises quantities to match the deck; it never lowers them."""
        mock_config.return_value = LANGUAGE_EN
        with get_connection(db_with_card) as conn:
            conn.execute("UPDATE cards SET quantity = 4 WHERE cardId = 'card-1'")
            conn.commit()

        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "Alpha Deck\nMajor power: usa\n\nusa:\n2x (1K) Alpha\n",
            encoding="utf-8",
        )

        add_deck(str(deck_file), update=True, db_path=db_with_card)

        with get_connection(db_with_card) as conn:
            assert fetch_cards(conn)[0]["quantity"] == 4

    @patch("kardscm.commands.decks.get_language_config")
    def test_success_no_mismatch(self, mock_config, db_with_card, tmp_path):
        mock_config.return_value = LANGUAGE_EN

        deck_file = tmp_path / "deck.txt"
        # quantity=0 matches default DB quantity=0
        deck_file.write_text(
            "My Deck\nMajor power: usa\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )

        add_deck(str(deck_file), db_path=db_with_card)

        with get_connection(db_with_card) as conn:
            decks = fetch_all_decks(conn)
        assert len(decks) == 1
        assert decks[0]["name"] == "My Deck"

    @patch("kardscm.commands.decks.get_language_config")
    def test_duplicate_same_code_no_replace_error(self, mock_config, db_with_card, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "My Deck\nMajor power: usa\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )
        add_deck(str(deck_file), db_path=db_with_card)
        with pytest.raises(RuntimeError, match="already exists"):
            add_deck(str(deck_file), db_path=db_with_card)

    @patch("kardscm.commands.decks.get_language_config")
    def test_duplicate_different_code_no_replace_hint(self, mock_config, db_with_card, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "My Deck\nMajor power: usa\n%%AAA\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )
        add_deck(str(deck_file), db_path=db_with_card)

        deck_file2 = tmp_path / "deck2.txt"
        deck_file2.write_text(
            "My Deck\nMajor power: usa\n%%BBB\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )
        with pytest.raises(RuntimeError, match="Use --replace"):
            add_deck(str(deck_file2), db_path=db_with_card)

    @patch("kardscm.commands.decks.get_language_config")
    def test_replace_deletes_old_deck(self, mock_config, db_with_card, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "My Deck\nMajor power: usa\n%%AAA\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )
        add_deck(str(deck_file), db_path=db_with_card)

        deck_file2 = tmp_path / "deck2.txt"
        deck_file2.write_text(
            "My Deck\nMajor power: usa\n%%BBB\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )
        add_deck(str(deck_file2), replace=True, db_path=db_with_card)

        with get_connection(db_with_card) as conn:
            decks = fetch_all_decks(conn)
        assert len(decks) == 1
        assert decks[0]["deck_code"] == "%%BBB"

    @pytest.fixture()
    def db_with_deck(self, db_with_card, tmp_path):
        """One owned copy of Alpha and a saved deck that uses it."""
        with get_connection(db_with_card) as conn:
            conn.execute("UPDATE cards SET quantity = 1 WHERE cardId = 'card-1'")
        deck_file = tmp_path / "old.txt"
        deck_file.write_text(
            "My Deck\nMajor power: usa\n%%OLD\n\nusa:\n1x (1K) Alpha\n",
            encoding="utf-8",
        )
        add_deck(str(deck_file), db_path=db_with_card)
        return db_with_card

    @staticmethod
    def _assert_old_deck_intact(db_path):
        with get_connection(db_path) as conn:
            decks = fetch_all_decks(conn)
            assert [d["deck_code"] for d in decks] == ["%%OLD"]
            deck_cards = fetch_deck_cards(conn, decks[0]["deck_id"])
            assert [c["deck_quantity"] for c in deck_cards] == [1]
            assert fetch_cards(conn)[0]["quantity"] == 1

    @pytest.mark.parametrize(
        ("card_line", "error"),
        [
            ("1x (1K) MISSING", "Cards not found"),
            ("2x (1K) Alpha", "quantity mismatch"),
        ],
    )
    def test_replace_rejected_deck_keeps_old_deck(self, card_line, error, db_with_deck, tmp_path):
        deck_file = tmp_path / "new.txt"
        deck_file.write_text(
            f"My Deck\nMajor power: usa\n%%NEW\n\nusa:\n{card_line}\n",
            encoding="utf-8",
        )

        with pytest.raises(RuntimeError, match=error):
            add_deck(str(deck_file), replace=True, db_path=db_with_deck)

        self._assert_old_deck_intact(db_with_deck)

    @pytest.mark.parametrize("failing_step", ["insert_deck_cards", "update_card_quantity_by_id"])
    def test_replace_write_error_keeps_old_deck(self, failing_step, db_with_deck, tmp_path):
        deck_file = tmp_path / "new.txt"
        deck_file.write_text(
            "My Deck\nMajor power: usa\n%%NEW\n\nusa:\n2x (1K) Alpha\n",
            encoding="utf-8",
        )

        with (
            patch(
                f"kardscm.commands.decks.{failing_step}",
                side_effect=sqlite3.OperationalError("disk I/O error"),
            ),
            pytest.raises(sqlite3.OperationalError),
        ):
            add_deck(str(deck_file), update=True, replace=True, db_path=db_with_deck)

        self._assert_old_deck_intact(db_with_deck)

    @patch("kardscm.commands.decks.get_language_config")
    def test_replace_no_existing_normal_add(self, mock_config, db_with_card, tmp_path):
        mock_config.return_value = LANGUAGE_EN
        deck_file = tmp_path / "deck.txt"
        deck_file.write_text(
            "New Deck\nMajor power: usa\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )
        add_deck(str(deck_file), replace=True, db_path=db_with_card)

        with get_connection(db_with_card) as conn:
            decks = fetch_all_decks(conn)
        assert len(decks) == 1
        assert decks[0]["name"] == "New Deck"


class TestAddDecks:
    @pytest.fixture()
    def db_with_card(self, tmp_path, make_card):
        db_path = str(tmp_path / "test.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            upsert_cards(conn, [make_card(title=json.dumps({"en-EN": "Alpha"}))])
        return db_path

    @patch("kardscm.commands.decks.get_language_config")
    def test_partial_failure(self, mock_config, db_with_card, tmp_path):
        """One file succeeds, one raises RuntimeError: error is collected and
        SystemExit is raised at the end with a summary message."""
        mock_config.return_value = LANGUAGE_EN

        good_file = tmp_path / "good.txt"
        good_file.write_text(
            "Good Deck\nMajor power: usa\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )
        bad_file = tmp_path / "bad.txt"
        bad_file.write_text(
            "Bad Deck\nMajor power: soviet\n\nsoviet:\n1x (1K) MISSING\n",
            encoding="utf-8",
        )

        with pytest.raises(SystemExit, match="Cards not found"):
            add_decks(
                [str(good_file), str(bad_file)],
                db_path=db_with_card,
            )

        # The successful deck must still be in the database.
        with get_connection(db_with_card) as conn:
            decks = fetch_all_decks(conn)
        assert len(decks) == 1
        assert decks[0]["name"] == "Good Deck"

    @patch("kardscm.commands.decks.get_language_config")
    def test_all_success(self, mock_config, db_with_card, tmp_path):
        """All files succeed: add_deck is called for each and no error is raised."""
        mock_config.return_value = LANGUAGE_EN

        deck_file1 = tmp_path / "deck1.txt"
        deck_file1.write_text(
            "Deck One\nMajor power: usa\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )
        deck_file2 = tmp_path / "deck2.txt"
        deck_file2.write_text(
            "Deck Two\nMajor power: usa\n\nusa:\n0x (1K) Alpha\n",
            encoding="utf-8",
        )

        add_decks([str(deck_file1), str(deck_file2)], db_path=db_with_card)

        with get_connection(db_with_card) as conn:
            decks = fetch_all_decks(conn)
        assert len(decks) == 2
        assert {d["name"] for d in decks} == {"Deck One", "Deck Two"}


class TestRemoveDeck:
    @pytest.fixture()
    def two_deck_db(self, tmp_path):
        """DB with two decks, no cards required."""
        db_path = str(tmp_path / "decks.db")
        deck_base = {
            "major_power": "usa",
            "ally": None,
            "hq": None,
            "deck_code": None,
            "cards": [],
        }
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            insert_deck(conn, {**deck_base, "name": "Deck A"})
            insert_deck(conn, {**deck_base, "name": "Deck B"})
            conn.commit()
        return db_path

    def test_no_decks_raises(self, tmp_path):
        db_path = str(tmp_path / "empty.db")
        with get_connection(db_path) as conn:
            initialize_schema(conn)
            conn.commit()
        with pytest.raises(SystemExit, match="No decks.*'kardscm deck add'"):
            remove_deck(db_path=db_path)

    def test_delete_all_confirmed(self, two_deck_db):
        with patch("builtins.input", side_effect=["0", "y"]):
            remove_deck(db_path=two_deck_db)
        with get_connection(two_deck_db) as conn:
            assert fetch_all_decks(conn) == []

    def test_delete_all_aborted(self, two_deck_db):
        with patch("builtins.input", side_effect=["0", "n"]):
            with pytest.raises(SystemExit, match="Aborted"):
                remove_deck(db_path=two_deck_db)
        with get_connection(two_deck_db) as conn:
            assert len(fetch_all_decks(conn)) == 2

    def test_delete_one_still_works(self, two_deck_db):
        with patch("builtins.input", side_effect=["1", "y"]):
            remove_deck(db_path=two_deck_db)
        with get_connection(two_deck_db) as conn:
            remaining = fetch_all_decks(conn)
        assert len(remaining) == 1
        assert remaining[0]["name"] == "Deck B"

    def test_invalid_choice_negative(self, two_deck_db):
        with patch("builtins.input", return_value="-1"):
            with pytest.raises(SystemExit, match="Invalid choice"):
                remove_deck(db_path=two_deck_db)


# ---------------------------------------------------------------------------
# Locale warning tests
# ---------------------------------------------------------------------------


def test_emit_locale_warnings_silent_when_no_warnings(capsys) -> None:
    from kardscm.commands import _emit_locale_warnings

    _emit_locale_warnings(LANGUAGE_EN)
    assert capsys.readouterr().err == ""


def test_emit_locale_warnings_emits_to_stderr(capsys) -> None:
    from dataclasses import replace

    from kardscm.commands import _emit_locale_warnings

    cfg = replace(
        LANGUAGE_EN,
        fallback_warnings=["abilities.mobilize", "ui_strings.modal_close"],
    )
    _emit_locale_warnings(cfg)
    captured = capsys.readouterr()
    assert "Locale 'en': 2 key(s)" in captured.err
    assert "abilities.mobilize" in captured.err
    assert captured.out == ""


def test_emit_locale_warnings_truncates_after_five(capsys) -> None:
    from dataclasses import replace

    from kardscm.commands import _emit_locale_warnings

    keys = [f"section.key{i}" for i in range(8)]
    cfg = replace(LANGUAGE_EN, fallback_warnings=keys)
    _emit_locale_warnings(cfg)
    captured = capsys.readouterr()
    assert "8 key(s)" in captured.err
    assert "… and 3 more" in captured.err
