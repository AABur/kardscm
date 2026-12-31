"""Translation helpers for the webUI templates."""

from __future__ import annotations

import re
from datetime import date

from kardscm.config import LanguageConfig
from kardscm.constants import SPAWNABLE_SETS
from kardscm.export import translate_card_for_export
from kardscm.extra_abilities import MECHANICS, SYNERGIES
from kardscm.rotation import SCHEDULE
from kardscm.web.constants import ABILITY_LEVELS, COMBAT_KEYWORDS, OTHER_ABILITIES

_LEVEL_SUFFIX_RE = re.compile(r"\s*\d+$")
# /images/card/<version>/<language>/<card>.avif
_IMAGE_LANGUAGE_RE = re.compile(r"^(/images/card/[^/]+/)[^/]+(/.+)$")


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


def localized_image_path(path: str, locale_key: str) -> str:
    """Point a card image path to the given language.

    The database keeps the language of the last sync, which may differ from the
    language of the page.

    Args:
        path: Image path from the database.
        locale_key: Locale key, which is also the name of the image directory.

    Returns:
        The path in that language, or the same path if it has no language part.
    """
    return _IMAGE_LANGUAGE_RE.sub(rf"\g<1>{locale_key}\g<2>", path)


def _rotation_text(card: dict, lang_config: LanguageConfig) -> str:
    """Tell when a card leaves the active pool.

    Empty for cards that only appear during a match: they belong to no pool.
    """
    ui = lang_config.ui_strings
    card_set = card.get("set", "")
    if card_set in SPAWNABLE_SETS:
        return ""
    if card.get("reserved"):
        return ui["badge_reserved"]
    if card.get("permanent_pool"):
        return ui["rotation_never"]
    # None means "not synced yet": the card may as well be a permanent one.
    if card.get("permanent_pool") is not None:
        rotation = SCHEDULE.leaves_with(card.get("cardId", ""), card_set, date.today())
        if rotation:
            set_name = lang_config.set_names.get(rotation.set, rotation.set)
            return ui["rotation_leaves"].format(set=set_name, year=rotation.year)
    return ui["rotation_unknown"]


def to_view(card: dict, lang_config: LanguageConfig) -> dict:
    """Translate a raw DB card into a dict for Jinja templates.

    Reuses translate_card_for_export and adds the web-only fields the
    templates need: cardId, raw keys for icons, both kinds of abilities as one
    list, the reserve state, the rotation, and image paths.
    """
    base = translate_card_for_export(card, lang_config)
    stored_image = card.get("imageUrl") or ""
    base["cardId"] = card.get("cardId", "")
    base["imageUrl"] = localized_image_path(stored_image, lang_config.locale_key)
    base["imageStored"] = stored_image
    base["thumbUrl"] = card.get("thumbUrl") or ""
    base["faction_raw"] = card.get("faction", "")
    base["type_raw"] = card.get("type", "")
    base["rarity_raw"] = card.get("rarity", "")
    base["reserved"] = bool(card.get("reserved"))
    base["rotation"] = _rotation_text(card, lang_config)
    base["ability_list"] = ", ".join(
        names for names in (base["abilities"], base["extra_abilities"]) if names
    )
    return base
