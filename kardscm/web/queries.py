"""SQL query builder for the webUI card list.

Builds parametrized SQL with AND-combined filters and a whitelisted sort
column. The query targets the existing `cards` table; no schema changes.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from kardscm.config import LanguageConfig
from kardscm.constants import KNOWN_ABILITIES, SPAWNABLE_SETS
from kardscm.extra_abilities import KNOWN_EXTRA_ABILITIES, MECHANICS, SYNERGIES
from kardscm.web.constants import (
    ABILITY_LEVELS,
    COMBAT_KEYWORDS,
    FACTIONS,
    KREDITS_OPEN_END,
    OTHER_ABILITIES,
)

ALLOWED_SORT_COLUMNS: frozenset[str] = frozenset(
    {
        "faction",
        "title",
        "type",
        "rarity",
        "set",
        "quantity",
        "kredits",
        "operationCost",
        "attack",
        "defense",
    }
)

_ABILITY_COLS = ", ".join(f"ability_{a}" for a in KNOWN_ABILITIES)
_EXTRA_ABILITY_COLS = ", ".join(f"extra_ability_{a}" for a in KNOWN_EXTRA_ABILITIES)
SELECT_COLUMNS = (
    'cardId, importId, imageUrl, thumbUrl, faction, type, rarity, "set", '
    f"title, text, kredits, attack, defense, {_ABILITY_COLS}, "
    f"{_EXTRA_ABILITY_COLS}, operationCost, "
    "reserved, permanent_pool, image, can_create, exile, quantity, updated_at"
)

# Position of a faction in the filter panel; one unknown to the panel comes last.
_FACTION_ORDER = (
    "CASE faction "
    + " ".join(f"WHEN '{name}' THEN {position}" for position, name in enumerate(FACTIONS))
    + f" ELSE {len(FACTIONS)} END"
)

# Shorter texts would match many abilities at once.
_MIN_ABILITY_QUERY_LENGTH = 3


@dataclass(frozen=True)
class CardFilters:
    """Filter state for the webUI card list."""

    factions: list[str] = field(default_factory=list)
    types: list[str] = field(default_factory=list)
    rarities: list[str] = field(default_factory=list)
    sets: list[str] = field(default_factory=list)
    kredits: list[int] = field(default_factory=list)
    abilities: list[str] = field(default_factory=list)
    extra_abilities: list[str] = field(default_factory=list)
    text_query: str = ""
    include_spawnable: bool = False
    include_reserved: bool = False
    permanent_only: bool = False
    include_exiles: bool = True
    owned_only: bool = False


def _title_expr(locale_key: str) -> str:
    """SQL expression that extracts the localized title from the title JSON."""
    return f"json_extract(title, '$.\"{locale_key}\"')"


def _fold_name(name: str) -> str:
    """Fold case and "ё", which people usually type as "е"."""
    return name.casefold().replace("ё", "е")


def ability_columns_for_query(text_query: str, lang: LanguageConfig) -> list[str]:
    """Find the abilities whose name starts with the search text.

    Args:
        text_query: Text from the search box.
        lang: Active language; its ability names are searched.

    Returns:
        Flag columns for ``query_cards``. Empty for a text that is too short to
        mean one ability.
    """
    prefix = _fold_name(text_query)
    if len(prefix) < _MIN_ABILITY_QUERY_LENGTH:
        return []
    names = [(f"ability_{a}", lang.ability_names.get(a, a)) for a in KNOWN_ABILITIES] + [
        (f"extra_ability_{a}", lang.extra_ability_names.get(a, a)) for a in KNOWN_EXTRA_ABILITIES
    ]
    return [column for column, name in names if _fold_name(name).startswith(prefix)]


def _ability_group_columns(filters: CardFilters) -> Iterator[list[str]]:
    """Yield the selected flag columns of each ability filter group.

    Walks the known keys and not the user input, because column names cannot be
    query parameters: an unknown key never reaches the SQL.
    """
    for group in (COMBAT_KEYWORDS, OTHER_ABILITIES):
        yield [
            f"ability_{name}"
            for key in group
            if key in filters.abilities
            for name in ABILITY_LEVELS.get(key, (key,))
        ]
    for group in (MECHANICS, SYNERGIES):
        yield [f"extra_ability_{key}" for key in group if key in filters.extra_abilities]


def _build_where(
    filters: CardFilters, locale_key: str, ability_columns: Sequence[str]
) -> tuple[list[str], list[object]]:
    where: list[str] = []
    params: list[object] = []

    if not filters.include_reserved:
        where.append("reserved = 0")
    if filters.permanent_only:
        where.append("permanent_pool = 1")
    if not filters.include_spawnable:
        placeholders = ",".join("?" for _ in SPAWNABLE_SETS)
        where.append(f'"set" NOT IN ({placeholders})')
        params.extend(SPAWNABLE_SETS)

    if filters.factions:
        placeholders = ",".join("?" for _ in filters.factions)
        if filters.include_exiles:
            # An exile card keeps its own faction but may be played by its
            # exile faction, so a nation view surfaces it too — matching the
            # game client. Without a nation filter this branch is moot: every
            # card is already listed under its own faction.
            where.append(f"(faction IN ({placeholders}) OR exile IN ({placeholders}))")
            params.extend(filters.factions)
            params.extend(filters.factions)
        else:
            where.append(f"faction IN ({placeholders})")
            params.extend(filters.factions)

    if filters.types:
        placeholders = ",".join("?" for _ in filters.types)
        where.append(f"type IN ({placeholders})")
        params.extend(filters.types)

    if filters.rarities:
        placeholders = ",".join("?" for _ in filters.rarities)
        where.append(f"rarity IN ({placeholders})")
        params.extend(filters.rarities)

    if filters.sets:
        placeholders = ",".join("?" for _ in filters.sets)
        where.append(f'"set" IN ({placeholders})')
        params.extend(filters.sets)

    if filters.kredits:
        exact = [cost for cost in filters.kredits if cost < KREDITS_OPEN_END]
        clauses = []
        if exact:
            clauses.append(f"kredits IN ({','.join('?' for _ in exact)})")
            params.extend(exact)
        if len(exact) < len(filters.kredits):
            clauses.append("kredits >= ?")
            params.append(KREDITS_OPEN_END)
        where.append(f"({' OR '.join(clauses)})")

    # OR inside a group, AND between groups, like nation and type.
    for columns in _ability_group_columns(filters):
        if columns:
            where.append(f"({' OR '.join(f'{column} = 1' for column in columns)})")

    if filters.text_query:
        q_fold = filters.text_query.casefold()
        text_expr = f"json_extract(text, '$.\"{locale_key}\"')"
        en_title_expr = "json_extract(title, '$.\"en-EN\"')"
        clauses = [
            f"uni_lower({_title_expr(locale_key)}) LIKE ?",
            f"uni_lower({en_title_expr}) LIKE ?",
            f"uni_lower({text_expr}) LIKE ?",
            *(f"{column} = 1" for column in ability_columns),
        ]
        where.append(f"({' OR '.join(clauses)})")
        params.extend([f"%{q_fold}%", f"%{q_fold}%", f"%{q_fold}%"])

    if filters.owned_only:
        where.append("quantity > 0")

    return where, params


def _build_order_by(sort_col: str, sort_dir: str, locale_key: str) -> str:
    direction = "DESC" if sort_dir.lower() == "desc" else "ASC"
    by_title = f"{_title_expr(locale_key)} COLLATE NOCASE"

    if sort_col not in ALLOWED_SORT_COLUMNS:
        # default: faction, then title
        return f"{_FACTION_ORDER} ASC, {by_title} ASC"

    if sort_col == "title":
        return f"{by_title} {direction}"

    expressions = {"faction": _FACTION_ORDER, "set": '"set"'}
    return f"{expressions.get(sort_col, sort_col)} {direction}, {by_title} ASC"


def build_query(
    filters: CardFilters,
    sort_col: str = "faction",
    sort_dir: str = "asc",
    locale_key: str = "en-EN",
    ability_columns: Sequence[str] = (),
) -> tuple[str, tuple[object, ...]]:
    """Build a parametrized SELECT for the card table."""
    where, params = _build_where(filters, locale_key, ability_columns)
    order_by = _build_order_by(sort_col, sort_dir, locale_key)

    where_clause = f" WHERE {' AND '.join(where)}" if where else ""
    sql = f"SELECT {SELECT_COLUMNS} FROM cards{where_clause} ORDER BY {order_by}"
    return sql, tuple(params)


def query_cards(
    conn: sqlite3.Connection,
    filters: CardFilters,
    sort_col: str = "faction",
    sort_dir: str = "asc",
    locale_key: str = "en-EN",
    ability_columns: Sequence[str] = (),
) -> list[dict]:
    """Run a filtered/sorted SELECT and return rows as plain dicts.

    Args:
        conn: SQLite connection instance.
        filters: Active filters.
        sort_col: Column to sort by; an unknown one means faction, then title.
        sort_dir: "asc" or "desc".
        locale_key: Locale key for titles and texts (e.g. "en-EN").
        ability_columns: Result of ``ability_columns_for_query``. The text search
            also finds cards that have one of these flags.

    Returns:
        Matching cards as raw database rows.
    """
    sql, params = build_query(filters, sort_col, sort_dir, locale_key, ability_columns)
    return [dict(row) for row in conn.execute(sql, params).fetchall()]
