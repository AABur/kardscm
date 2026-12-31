"""Tests for the static files of the webUI."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kardscm.storage.database import get_connection, initialize_schema
from kardscm.web.app import STATIC_DIR, create_app, static_version
from kardscm.web.constants import FACTIONS, RARITIES, TYPES

_SVG = "{http://www.w3.org/2000/svg}"
_SPRITE = STATIC_DIR / "icons.svg"
_FONTS_CSS = STATIC_DIR / "fonts.css"


def _symbols() -> dict[str, ET.Element]:
    root = ET.parse(_SPRITE).getroot()
    return {symbol.attrib["id"]: symbol for symbol in root.iter(f"{_SVG}symbol")}


@pytest.mark.parametrize(
    "icon_id",
    [
        *(f"faction-{faction}" for faction in FACTIONS),
        *(f"faction-{faction}-on" for faction in FACTIONS),
        *(f"type-{card_type}" for card_type in TYPES),
        *(f"rarity-{rarity}" for rarity in RARITIES),
        "reserved",
        "close",
    ],
)
def test_sprite_has_icon(icon_id: str) -> None:
    symbol = _symbols()[icon_id]
    assert "viewBox" in symbol.attrib
    assert len(symbol) > 0


def test_only_the_switched_on_nations_have_own_colors() -> None:
    # Everything else must follow the text color of the place it is used in.
    for icon_id, symbol in _symbols().items():
        colors = set(re.findall(r'(?:fill|stroke)="([^"]+)"', ET.tostring(symbol, "unicode")))
        if not icon_id.endswith("-on"):
            assert colors <= {"currentColor", "none"}, icon_id


def test_sprite_has_no_internal_references() -> None:
    # A clip path or gradient of an external sprite does not resolve in every browser.
    assert "url(" not in _SPRITE.read_text(encoding="utf-8")


def test_rarity_icon_shows_how_many_copies_fit_into_a_deck() -> None:
    counts = {rarity: len(_symbols()[f"rarity-{rarity}"]) for rarity in RARITIES}
    assert counts == {"Standard": 4, "Limited": 3, "Special": 2, "Elite": 1}


def test_fonts_are_shipped_with_their_license() -> None:
    files = re.findall(r'url\("(.+?)"\)', _FONTS_CSS.read_text(encoding="utf-8"))
    assert len(files) == 6
    for name in files:
        assert (STATIC_DIR / name).read_bytes()[:4] == b"wOF2"
    assert "SIL Open Font License" in (STATIC_DIR / "OFL.txt").read_text(encoding="utf-8")


def test_static_files_are_not_nested() -> None:
    # pyproject.toml packages web/static/* only, without subdirectories.
    assert [p.name for p in STATIC_DIR.iterdir() if p.is_dir()] == []


def test_page_asks_for_the_current_static_files(tmp_path: Path) -> None:
    # A browser keeps the old styles for days unless their address changes.
    db_path = tmp_path / "test.db"
    with closing(get_connection(db_path)) as conn:
        initialize_schema(conn, db_path)
    page = TestClient(create_app(db_path)).get("/").text
    addresses = re.findall(r'(?:href|src)="(/static/[^"#]+)', page)
    assert {a.split("?")[0].removeprefix("/static/") for a in addresses} == {
        "fonts.css",
        "htmx.min.js",
        "icons.svg",
        "main.css",
        "ui.js",
    }
    version = static_version(STATIC_DIR)
    assert all(a.endswith(f"?v={version}") for a in addresses)


def test_static_version_follows_the_content(tmp_path: Path) -> None:
    (tmp_path / "main.css").write_text("old")
    before = static_version(tmp_path)
    assert static_version(tmp_path) == before
    (tmp_path / "main.css").write_text("new")
    assert static_version(tmp_path) != before
