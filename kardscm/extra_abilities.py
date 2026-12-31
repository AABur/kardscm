"""Rules that tag cards with mechanics and synergies the API does not mark.

The rules live in ``kardscm/data/extra_abilities.toml`` and are read once, at
import. Their keys name the ``extra_ability_*`` database columns and the filter
checkboxes, so this module is the only source of the key list.
"""

from __future__ import annotations

import hashlib
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

_RULES_PATH = Path(__file__).parent / "data" / "extra_abilities.toml"

_GROUPS = ("mechanic", "synergy")
_FIELDS = frozenset({"group", "title", "text"})
# Keys become SQL column names, which cannot be passed as query parameters.
_KEY_RE = re.compile(r"[a-z][a-z0-9_]*")
_CONTROL_CHARACTER_RE = re.compile(r"[\x00-\x1f\x7f]")
# Some API texts hold these escape sequences literally instead of a line break.
_LITERAL_LINE_BREAK_RE = re.compile(r"\\r\\n|\\r|\\n")


@dataclass(frozen=True)
class ExtraAbilityRule:
    """One mechanic or synergy and the patterns that find its cards."""

    key: str
    group: str
    title: re.Pattern[str] | None
    text: re.Pattern[str] | None

    def matches(self, title_en: str, text_en: str) -> bool:
        """Tell whether a card with this English title and text belongs here."""
        return any(
            pattern is not None and pattern.search(_LITERAL_LINE_BREAK_RE.sub("\n", value))
            for pattern, value in ((self.title, title_en), (self.text, text_en))
        )


def _parse_pattern(name: str, field: str, value: object) -> re.Pattern[str] | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name}: {field} must be a non-empty string")
    if _CONTROL_CHARACTER_RE.search(value):
        raise ValueError(
            f"{name}: {field} contains a control character; put the pattern in single quotes"
        )
    try:
        return re.compile(value)
    except re.error as exc:
        raise ValueError(f"{name}: {field} is not a valid regular expression: {exc}") from exc


def _parse_section(key: str, section: object) -> ExtraAbilityRule:
    name = f"[abilities.{key}]"
    if not _KEY_RE.fullmatch(key):
        raise ValueError(f"{name}: the key may hold only a-z, 0-9 and _, starting with a letter")
    if not isinstance(section, dict):
        raise ValueError(f"{name} must be a table")
    unknown = sorted(section.keys() - _FIELDS)
    if unknown:
        raise ValueError(f"{name}: unknown field: {', '.join(unknown)}")
    group = section.get("group")
    if group not in _GROUPS:
        raise ValueError(f"{name}: group must be one of: {', '.join(_GROUPS)}")
    title = _parse_pattern(name, "title", section.get("title"))
    text = _parse_pattern(name, "text", section.get("text"))
    if title is None and text is None:
        raise ValueError(f"{name}: needs title, text or both")
    return ExtraAbilityRule(key=key, group=group, title=title, text=text)


def parse_rules(raw: bytes) -> tuple[ExtraAbilityRule, ...]:
    """Parse the rules file.

    Args:
        raw: Content of the TOML file.

    Returns:
        Rules in file order.

    Raises:
        ValueError: If the content is not valid TOML or a section is wrong. The
            message names the section.
    """
    document = tomllib.loads(raw.decode("utf-8"))
    unknown = sorted(document.keys() - {"abilities"})
    if unknown:
        raise ValueError(
            f"unknown table: {', '.join(unknown)}; sections are named [abilities.<key>]"
        )
    sections = document.get("abilities")
    if not isinstance(sections, dict) or not sections:
        raise ValueError("no [abilities.<key>] sections found")
    return tuple(_parse_section(key, section) for key, section in sections.items())


def load_rules_or_exit(path: Path) -> tuple[tuple[ExtraAbilityRule, ...], str]:
    """Load the rules and the SHA-256 of the bytes they were read from.

    Args:
        path: Path to the TOML file.

    Returns:
        Tuple of (rules, hex digest).

    Raises:
        SystemExit: If the file cannot be read or is wrong.
    """
    try:
        raw = path.read_bytes()
        rules = parse_rules(raw)
    # TOML and UTF-8 decoding errors are ValueErrors too.
    except (OSError, ValueError) as exc:
        sys.exit(f"FATAL: {path}: {exc}")
    return rules, hashlib.sha256(raw).hexdigest()


RULES, RULES_SHA256 = load_rules_or_exit(_RULES_PATH)
KNOWN_EXTRA_ABILITIES: tuple[str, ...] = tuple(r.key for r in RULES)
MECHANICS: tuple[str, ...] = tuple(r.key for r in RULES if r.group == "mechanic")
SYNERGIES: tuple[str, ...] = tuple(r.key for r in RULES if r.group == "synergy")
