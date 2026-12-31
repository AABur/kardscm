"""Compute and render the diff between the DB cards and a fresh API pull.

This module is pure logic — no IO, no DB, no prompts. It is consumed by
`kardscm.commands.sync_collection` to render the four-section diff that
the user approves before any DB writes happen.

Compared fields per `cardId`:
- `title`, `text`: value at `LanguageConfig.locale_key`, compared as strings;
  a missing title falls back to English, as it does on screen
- `faction`, `type`, `rarity`, `set`, `exile`: API code equality
- `kredits`, `attack`, `defense`, `operationCost`: numeric equality
- ability columns (`ability_*`): binary int equality per KNOWN_ABILITIES
- `permanent_pool`: 0/1 equality; an unknown value in the DB counts as 0
- `reserved`: routed into `reserved_in` / `reserved_out` categories,
  not the generic `changed` list

Other fields (ids, image links, `can_create`) are never surfaced: a change in
them alone gives an empty diff, and an empty diff writes no cards.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from kardscm.config import LanguageConfig
from kardscm.constants import COLLECTION_TABLE_FIELDS, KNOWN_ABILITIES
from kardscm.export import build_collection_headers
from kardscm.helpers import extract_locale
from kardscm.models import (
    CardChange,
    CardDict,
    DiffReport,
    FieldChange,
)

NUMERIC_FIELDS = ("kredits", "attack", "defense", "operationCost")
# Stored as API codes, displayed through the locale's name tables.
CODE_FIELDS = ("faction", "type", "rarity", "set", "exile")


def compute_diff(
    old_cards: Iterable[dict],
    new_cards: Iterable[CardDict],
    locale_key: str,
) -> DiffReport:
    """Compare DB rows against fresh API cards and bucket the differences.

    Args:
        old_cards: Rows from `fetch_cards(conn)` — raw DB dicts.
        new_cards: CardDict items from `scrape_cards()`.
        locale_key: Active locale, e.g. "en-EN" or "ru-RU".

    Returns:
        DiffReport with five lists: new, changed, reserved_in, reserved_out,
        removed. Each list is empty if the corresponding category is empty.
    """
    old_by_id = {row["cardId"]: row for row in old_cards if row.get("cardId")}
    new_by_id = {card["cardId"]: card for card in new_cards if card.get("cardId")}

    report: DiffReport = {
        "new": [],
        "changed": [],
        "reserved_in": [],
        "reserved_out": [],
        "removed": [],
    }

    for card_id, new_card in new_by_id.items():
        old_row = old_by_id.get(card_id)
        if old_row is None:
            report["new"].append(new_card)
            continue

        old_reserved = int(old_row.get("reserved") or 0)
        new_reserved = int(new_card.get("reserved") or 0)
        if old_reserved != new_reserved:
            if new_reserved and not old_reserved:
                report["reserved_in"].append(new_card)
            elif old_reserved and not new_reserved:
                report["reserved_out"].append(new_card)

        changes = _card_changes(old_row, new_card, locale_key)
        if changes:
            report["changed"].append({"card": new_card, "changes": changes})

    for card_id, old_row in old_by_id.items():
        if card_id not in new_by_id:
            report["removed"].append(old_row)

    return report


def is_empty(report: DiffReport) -> bool:
    """True when every category in the report is empty."""
    return not (
        report["new"]
        or report["changed"]
        or report["reserved_in"]
        or report["reserved_out"]
        or report["removed"]
    )


def _card_changes(old: dict, new: CardDict, locale_key: str) -> list[FieldChange]:
    """Compute per-field changes between an old DB row and a new API card."""
    changes: list[FieldChange] = []

    old_title = _title_for_locale(old.get("title"), locale_key)
    new_title = _title_for_locale(new.get("title"), locale_key)
    if old_title != new_title:
        changes.append({"field": "title", "old": old_title, "new": new_title})

    for field in (*CODE_FIELDS, *NUMERIC_FIELDS):
        old_val = old.get(field)
        new_val = new.get(field)
        if old_val != new_val:
            changes.append({"field": field, "old": old_val, "new": new_val})

    old_permanent = int(old.get("permanent_pool") or 0)
    new_permanent = int(new.get("permanent_pool") or 0)
    if old_permanent != new_permanent:
        changes.append({"field": "permanent_pool", "old": old_permanent, "new": new_permanent})

    old_abilities = frozenset(a for a in KNOWN_ABILITIES if old.get(f"ability_{a}"))
    new_abilities = frozenset(a for a in KNOWN_ABILITIES if new.get(f"ability_{a}"))
    if old_abilities != new_abilities:
        changes.append(
            {
                "field": "abilities",
                "old": sorted(old_abilities),
                "new": sorted(new_abilities),
            }
        )

    old_text = _text_for_locale(old.get("text"), locale_key)
    new_text = _text_for_locale(new.get("text"), locale_key)
    if old_text != new_text:
        changes.append({"field": "text", "old": old_text, "new": new_text})

    return changes


def _text_for_locale(value: object, locale_key: str) -> str:
    return extract_locale(value, locale_key)


def _faction_label(faction: str, lang_config: LanguageConfig) -> str:
    return lang_config.faction_names.get(faction, faction)


def _title_for_locale(value: object, locale_key: str) -> str:
    """Best-effort localized title for display. Falls back to en-EN, then raw."""
    return extract_locale(value, locale_key, default=str(value or ""), en_fallback=True)


def _deck_line(card: Mapping[str, object], lang_config: LanguageConfig) -> str | None:
    """Line naming the decks that lose a removed card, None when no deck does.

    `decks` is set on removed rows by `commands.fetch_and_compute_diff`.
    """
    decks = card.get("decks")
    if not isinstance(decks, list) or not decks:
        return None
    return f"{lang_config.diff_headers['removed_from_decks']}: {', '.join(decks)}"


def _group_by_faction(cards: list[CardDict] | list[dict]) -> dict[str, list]:
    grouped: dict[str, list] = {}
    for card in cards:
        faction = card.get("faction", "") or ""
        grouped.setdefault(faction, []).append(card)
    return grouped


def field_label(field: str, lang_config: LanguageConfig) -> str:
    """Localized label of a changed field for console, Markdown and web output.

    Title and category labels match the collection table headers. The numeric
    fields, `abilities` and `text` keep their raw names.
    """
    if field == "exile":
        return lang_config.ui_strings["sync_field_exile"]
    if field == "permanent_pool":
        return lang_config.ui_strings["rotation_label"]
    if field == "title" or field in CODE_FIELDS:
        headers = build_collection_headers(lang_config)
        return headers[COLLECTION_TABLE_FIELDS.index(field)]
    return field


def _code_names(field: str, lang_config: LanguageConfig) -> dict[str, str]:
    """Display names for the API codes of a CODE_FIELDS field."""
    return {
        "faction": lang_config.faction_names,
        "exile": lang_config.faction_names,
        "type": lang_config.type_names,
        "rarity": lang_config.rarity_names,
        "set": lang_config.set_names,
    }[field]


def format_value(field: str, value: object, lang_config: LanguageConfig) -> str:
    """Render an old/new value for console, Markdown and web output."""
    if field == "abilities":
        if isinstance(value, list):
            translated = [lang_config.ability_names.get(str(v), str(v)) for v in value]
            return "[" + ", ".join(translated) + "]"
        return str(value)
    if field == "permanent_pool":
        return lang_config.ui_strings["rotation_never"] if value else "—"
    if value is None:
        return "—"
    if field in CODE_FIELDS:
        return _code_names(field, lang_config).get(str(value), str(value))
    return str(value)


def format_console_report(report: DiffReport, lang_config: LanguageConfig) -> str:
    """Render a human-readable report for terminal output. Empty sections skipped."""
    locale_key = lang_config.locale_key
    headers = lang_config.diff_headers
    out: list[str] = []

    def emit_card_list(cards: list[CardDict] | list[dict]) -> None:
        for faction, items in sorted(_group_by_faction(cards).items()):
            out.append(f"  {_faction_label(faction, lang_config)}:")
            for card in sorted(items, key=lambda c: _title_for_locale(c.get("title"), locale_key)):
                out.append(f"    - {_title_for_locale(card.get('title'), locale_key)}")
                if deck_line := _deck_line(card, lang_config):
                    out.append(f"        {deck_line}")

    if report["new"]:
        out.append(f"=== {headers.get('new', 'New cards')} ===")
        emit_card_list(report["new"])
        out.append("")

    if report["changed"]:
        out.append(f"=== {headers.get('changed', 'Changed characteristics')} ===")
        grouped: dict[str, list[CardChange]] = {}
        for change in report["changed"]:
            faction = change["card"].get("faction", "") or ""
            grouped.setdefault(faction, []).append(change)
        for faction, items in sorted(grouped.items()):
            out.append(f"  {_faction_label(faction, lang_config)}:")
            for change in sorted(
                items,
                key=lambda c: _title_for_locale(c["card"].get("title"), locale_key),
            ):
                out.append(f"    - {_title_for_locale(change['card'].get('title'), locale_key)}")
                for field_change in change["changes"]:
                    field = field_change["field"]
                    old_val = format_value(field, field_change["old"], lang_config)
                    new_val = format_value(field, field_change["new"], lang_config)
                    if field == "text":
                        out.append("        text:")
                        out.append(f"          old: {old_val}")
                        out.append(f"          new: {new_val}")
                    else:
                        label = field_label(field, lang_config)
                        out.append(f"        {label}: {old_val} → {new_val}")
        out.append("")

    if report["reserved_in"]:
        out.append(f"=== {headers.get('reserved_in', 'Moved to reserve')} ===")
        emit_card_list(report["reserved_in"])
        out.append("")

    if report["reserved_out"]:
        out.append(f"=== {headers.get('reserved_out', 'Returned from reserve')} ===")
        emit_card_list(report["reserved_out"])
        out.append("")

    if report["removed"]:
        out.append(f"=== {headers.get('removed', 'Removed cards')} ===")
        emit_card_list(report["removed"])
        out.append("")

    return "\n".join(out).rstrip() + "\n" if out else ""


def format_markdown_report(
    report: DiffReport,
    lang_config: LanguageConfig,
    timestamp: str,
) -> str:
    """Render the full diff report as Markdown for `--diff-report` output."""
    locale_key = lang_config.locale_key
    headers = lang_config.diff_headers
    out: list[str] = [f"# {headers.get('title', 'Sync diff')} — {timestamp}", ""]

    def emit_card_list(cards: list[CardDict] | list[dict]) -> None:
        for faction, items in sorted(_group_by_faction(cards).items()):
            out.append(f"### {_faction_label(faction, lang_config)}")
            out.append("")
            for card in sorted(items, key=lambda c: _title_for_locale(c.get("title"), locale_key)):
                out.append(f"- {_title_for_locale(card.get('title'), locale_key)}")
                if deck_line := _deck_line(card, lang_config):
                    out.append(f"  - {deck_line}")
            out.append("")

    if report["new"]:
        out.append(f"## {headers.get('new', 'New cards')}")
        out.append("")
        emit_card_list(report["new"])

    if report["changed"]:
        out.append(f"## {headers.get('changed', 'Changed characteristics')}")
        out.append("")
        grouped: dict[str, list[CardChange]] = {}
        for change in report["changed"]:
            faction = change["card"].get("faction", "") or ""
            grouped.setdefault(faction, []).append(change)
        for faction, items in sorted(grouped.items()):
            out.append(f"### {_faction_label(faction, lang_config)}")
            out.append("")
            for change in sorted(
                items,
                key=lambda c: _title_for_locale(c["card"].get("title"), locale_key),
            ):
                title = _title_for_locale(change["card"].get("title"), locale_key)
                out.append(f"- **{title}**")
                for field_change in change["changes"]:
                    field = field_change["field"]
                    old_val = format_value(field, field_change["old"], lang_config)
                    new_val = format_value(field, field_change["new"], lang_config)
                    if field == "text":
                        out.append("  - text:")
                        out.append(f"    - old: `{old_val}`")
                        out.append(f"    - new: `{new_val}`")
                    else:
                        label = field_label(field, lang_config)
                        out.append(f"  - {label}: `{old_val}` → `{new_val}`")
            out.append("")

    if report["reserved_in"]:
        out.append(f"## {headers.get('reserved_in', 'Moved to reserve')}")
        out.append("")
        emit_card_list(report["reserved_in"])

    if report["reserved_out"]:
        out.append(f"## {headers.get('reserved_out', 'Returned from reserve')}")
        out.append("")
        emit_card_list(report["reserved_out"])

    if report["removed"]:
        out.append(f"## {headers.get('removed', 'Removed cards')}")
        out.append("")
        emit_card_list(report["removed"])

    return "\n".join(out).rstrip() + "\n"
