"""Schedule of the yearly rotation: when a card leaves the active pool.

The API marks the cards that never rotate and the cards in reserve, but not the
date for the others. The dates live in ``kardscm/data/rotation.toml`` and are read
once, at import.
"""

from __future__ import annotations

import sys
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

_SCHEDULE_PATH = Path(__file__).parent / "data" / "rotation.toml"

_FIELDS = frozenset({"year", "returned"})


@dataclass(frozen=True)
class Rotation:
    """The set a card leaves the active pool with, and the year of that."""

    set: str
    year: int


@dataclass(frozen=True)
class RotationSchedule:
    """Known rotations by set, and by card for the cards that returned from reserve."""

    by_set: Mapping[str, Rotation]
    by_returned_card: Mapping[str, Rotation]

    def leaves_with(self, card_id: str, card_set: str, today: date) -> Rotation | None:
        """Find out when an active card outside the permanent pool rotates.

        Args:
            card_id: cardId of the card.
            card_set: API code of its set.
            today: Current date. A year in the past is not an answer: a card that is
                active after it has returned again, and the file does not know that.

        Returns:
            The rotation, or None if the date is unknown.
        """
        rotation = self.by_returned_card.get(card_id) or self.by_set.get(card_set)
        return rotation if rotation and rotation.year >= today.year else None


def parse_schedule(raw: bytes) -> RotationSchedule:
    """Parse the schedule file.

    Args:
        raw: Content of the TOML file.

    Returns:
        The schedule.

    Raises:
        ValueError: If the content is not valid TOML or a section is wrong. The
            message names the section.
    """
    by_set: dict[str, Rotation] = {}
    by_returned_card: dict[str, Rotation] = {}
    for card_set, section in tomllib.loads(raw.decode("utf-8")).items():
        if not isinstance(section, dict):
            raise ValueError(f"{card_set} must be a table")
        name = f"[{card_set}]"
        if unknown := sorted(section.keys() - _FIELDS):
            raise ValueError(f"{name}: unknown field: {', '.join(unknown)}")
        year = section.get("year")
        if type(year) is not int:
            raise ValueError(f"{name}: year must be a whole number")
        returned = section.get("returned", [])
        if not isinstance(returned, list) or not all(c and isinstance(c, str) for c in returned):
            raise ValueError(f"{name}: returned must be a list of card IDs")
        by_set[card_set] = Rotation(card_set, year)
        for card_id in returned:
            if card_id in by_returned_card:
                other = by_returned_card[card_id].set
                raise ValueError(f"{name}: {card_id} is already listed in [{other}]")
            by_returned_card[card_id] = by_set[card_set]
    return RotationSchedule(by_set, by_returned_card)


def load_schedule_or_exit(path: Path) -> RotationSchedule:
    """Load the schedule.

    Args:
        path: Path to the TOML file.

    Returns:
        The schedule.

    Raises:
        SystemExit: If the file cannot be read or is wrong.
    """
    try:
        return parse_schedule(path.read_bytes())
    # TOML and UTF-8 decoding errors are ValueErrors too.
    except (OSError, ValueError) as exc:
        sys.exit(f"FATAL: {path}: {exc}")


SCHEDULE: RotationSchedule = load_schedule_or_exit(_SCHEDULE_PATH)
