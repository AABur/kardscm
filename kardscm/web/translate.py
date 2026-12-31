"""Translation helpers for the webUI templates."""

from __future__ import annotations

import re

from kardscm.config import LanguageConfig
from kardscm.export import translate_card_for_export
from kardscm.extra_abilities import MECHANICS, SYNERGIES
from kardscm.web.constants import ABILITY_LEVELS, COMBAT_KEYWORDS, OTHER_ABILITIES

_LEVEL_SUFFIX_RE = re.compile(r"\s*\d+$")


def _ability_filter_label(key: str, lang_config: LanguageConfig) -> str:
    """Return the checkbox label; a key with levels gets its name without a level."""
    first_level = ABILITY_LEVELS.get(key, (key,))[0]
    name = lang_config.ability_names.get(first_level, first_level)
    return _LEVEL_SUFFIX_RE.sub("", name) if key in ABILITY_LEVELS else name


def ability_filter_groups(
    lang_config: LanguageConfig,
) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """Build the four ability filter groups in display order.

    Args:
        lang_config: Active language configuration.

    Returns:
        List of (legend, query parameter name, [(value, label), ...]).
    """
    ui = lang_config.ui_strings
    extra_names = lang_config.extra_ability_names
    api_groups = (
        (ui["filter_combat_keywords"], COMBAT_KEYWORDS),
        (ui["filter_other_abilities"], OTHER_ABILITIES),
    )
    rule_groups = ((ui["filter_mechanics"], MECHANICS), (ui["filter_synergies"], SYNERGIES))
    return [
        (legend, "abilities", [(key, _ability_filter_label(key, lang_config)) for key in keys])
        for legend, keys in api_groups
    ] + [
        (legend, "extra_abilities", [(key, extra_names.get(key, key)) for key in keys])
        for legend, keys in rule_groups
    ]


def to_view(card: dict, lang_config: LanguageConfig) -> dict:
    """Translate a raw DB card into a dict for Jinja templates.

    Reuses translate_card_for_export (which already provides all 12
    web-table fields, including extra_abilities and operationCost) and
    adds the web-only fields the templates need (cardId, image URLs,
    raw rarity).
    """
    base = translate_card_for_export(card, lang_config)
    base["cardId"] = card.get("cardId", "")
    base["imageUrl"] = card.get("imageUrl") or ""
    base["thumbUrl"] = card.get("thumbUrl") or ""
    base["rarity_raw"] = card.get("rarity", "")
    return base
