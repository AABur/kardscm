"""Shared filter and display constants for the kardscm web UI."""

from __future__ import annotations

from kardscm.constants import SPAWNABLE_SETS
from kardscm.storage.database import ADMIN_DB_COLUMNS

EDIT_MODE_COOKIE = "kardscm_edit"
DEFAULT_SORT = "kredits"

EXPORT_MIME_TYPES: dict[str, str] = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json",
}

# Factions, types and sets keep the order of the official collection page.
FACTIONS = [
    "Germany",
    "Britain",
    "Soviet",
    "USA",
    "Japan",
    "France",
    "Italy",
    "Poland",
    "Finland",
    "Anzac",
    "Neutral",
]
TYPES = ["infantry", "artillery", "tank", "bomber", "fighter", "order", "countermeasure"]
RARITIES = ["Standard", "Limited", "Special", "Elite"]
SETS = [
    "Base",
    "CallToArms",
    "OceaniaStorm",
    "Homefront",
    "NavalWarfare",
    "BloodAndIron",
    "CovertOps",
    "WinterWar",
    "BrothersInArms",
    "TheatersOfWar",
    "WorldAtWar",
    "Legions",
    "Breakthrough",
    "Allegiance",
    "Special",
    "OnlySpawnable",
]
# The spawnable toggle covers the service sets, so the filter leaves them out.
SET_FILTERS = [s for s in SETS if s not in SPAWNABLE_SETS]

# The last cost checkbox has no upper limit.
KREDITS_OPEN_END = 7
KREDITS_OPTIONS: list[tuple[int, str]] = [
    *((cost, str(cost)) for cost in range(KREDITS_OPEN_END)),
    (KREDITS_OPEN_END, f"{KREDITS_OPEN_END}+"),
]

# Ability filters, grouped like the game groups them. The other two groups,
# mechanics and synergies, come from kardscm/data/extra_abilities.toml.
COMBAT_KEYWORDS: tuple[str, ...] = (
    "blitz",
    "guard",
    "smokescreen",
    "heavyArmor",
    "shock",
    "ambush",
    "fury",
)
OTHER_ABILITIES: tuple[str, ...] = (
    "bond",
    "veteran",
    "intel",
    "mobilize",
    "alpine",
    "covert",
    "salvage",
    "pincer",
)
# Filter keys that stand for several ability levels behind one checkbox.
ABILITY_LEVELS: dict[str, tuple[str, ...]] = {
    "heavyArmor": ("heavyArmor1", "heavyArmor2", "heavyArmor3"),
    "intel": ("intel1", "intel2", "intel3"),
}

# Form-side allow-list: DB columns the admin form can write directly,
# plus the locale-merged title/text fields the form exposes.
_ADMIN_FORM_FIELDS: frozenset[str] = ADMIN_DB_COLUMNS | {"title", "text"}
