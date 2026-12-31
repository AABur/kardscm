"""Shared FastAPI dependencies and helpers for the kardscm web UI."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Query, Request

from kardscm.helpers import extract_locale
from kardscm.models import CardDict, DiffReport
from kardscm.storage.database import get_connection, initialize_schema
from kardscm.web.constants import EDIT_MODE_COOKIE
from kardscm.web.queries import SELECT_COLUMNS, CardFilters


@dataclass
class SyncSession:
    """In-memory state passed from /sync/start to /sync/apply.

    Holds the diff preview and the cards needed to apply the change so
    the second phase can reuse the already-fetched data without hitting
    the API a second time.
    """

    report: DiffReport
    new_cards: list[CardDict]
    timestamp: str


def card_filters_dep(
    factions: list[str] = Query(default=[]),
    types: list[str] = Query(default=[]),
    rarities: list[str] = Query(default=[]),
    sets: list[str] = Query(default=[]),
    kredits: list[int] = Query(default=[]),
    abilities: list[str] = Query(default=[]),
    extra_abilities: list[str] = Query(default=[]),
    q: str = Query(default=""),
    spawnable: bool = Query(default=False),
    reserved: bool = Query(default=False),
    permanent: bool = Query(default=False),
    exiles: list[str] = Query(default=[]),
    owned: bool = Query(default=False),
) -> CardFilters:
    """FastAPI dependency that builds CardFilters from query string params.

    `exiles` arrives as a list because the exile toggle defaults to ON: the
    template pairs a hidden ``exiles=false`` with the checkbox's ``exiles=true``
    so an unchecked box still submits a value. Absent entirely (a bare page
    load with no form) means "use the default", which is ON.
    """
    return CardFilters(
        factions=factions,
        types=types,
        rarities=rarities,
        sets=sets,
        kredits=kredits,
        abilities=abilities,
        extra_abilities=extra_abilities,
        text_query=q.strip(),
        include_spawnable=spawnable,
        include_reserved=reserved,
        permanent_only=permanent,
        include_exiles=("true" in exiles) if exiles else True,
        owned_only=owned,
    )


def page_url(params: Iterable[tuple[str, str]]) -> str:
    """Build the page address that restores the given filter form state.

    Args:
        params: Submitted form fields, one pair per value.

    Returns:
        Address of the main page. Empty fields are left out, and so is the exile
        toggle while it is on, because that is its default.
    """
    pairs = [(name, value) for name, value in params if value]
    if ("exiles", "true") in pairs:
        pairs = [pair for pair in pairs if pair[0] != "exiles"]
    return f"/?{urlencode(pairs)}" if pairs else "/"


def table_view_url(url: str) -> str:
    """Return the same page address with the table view selected.

    Args:
        url: Current page address, absolute or relative.
    """
    parts = urlsplit(url)
    pairs = [pair for pair in parse_qsl(parts.query) if pair[0] != "view"]
    return urlunsplit(parts._replace(query=urlencode([*pairs, ("view", "table")])))


def resolve_view(view: str, *, edit_mode: bool, admin: bool) -> str:
    """Choose between the card grid and the table.

    Args:
        view: Requested view; may be empty or unknown.
        edit_mode: Whether quantities are being edited, which only the table offers.
        admin: Whether the server runs in admin mode, where edit mode is always on.

    Returns:
        ``cards`` or ``table``.
    """
    if view in ("cards", "table"):
        return view
    return "table" if edit_mode and not admin else "cards"


def _total_card_count(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) FROM cards").fetchone()
    return int(row[0]) if row else 0


def _open_conn(db_path: str | Path) -> sqlite3.Connection:
    conn = get_connection(db_path)
    initialize_schema(conn, db_path)
    return conn


def _fetch_card(conn: sqlite3.Connection, card_id: str) -> dict | None:
    prev = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            f"SELECT {SELECT_COLUMNS} FROM cards WHERE cardId = ?", (card_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.row_factory = prev


def _is_edit_mode(request: Request, *, admin: bool) -> bool:
    if admin:
        return True
    return bool(request.cookies.get(EDIT_MODE_COOKIE) == "1")


def _decoded_locale_value(raw: object, locale_key: str) -> str:
    return extract_locale(raw, locale_key)
