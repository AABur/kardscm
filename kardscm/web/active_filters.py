"""Active filters shown in the result bar of the webUI."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from kardscm.web.deps import page_url

_FACET_NAMES = ("factions", "kredits", "types", "rarities", "sets")


@dataclass(frozen=True)
class ActiveFilter:
    """One selected filter value and the page address without it."""

    name: str
    value: str
    label: str
    url: str


def _labels(facets: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    """Map each filter parameter to the labels of its values."""
    labels: dict[str, dict[str, str]] = {
        name: {str(value): label for value, label in facets[name]} for name in _FACET_NAMES
    }
    labels["kredits"] = {value: f"{label} K" for value, label in labels["kredits"].items()}
    for _legend, name, options in facets["ability_groups"]:
        labels.setdefault(name, {}).update(options)
    return labels


def active_filters(
    params: Sequence[tuple[str, str]], facets: Mapping[str, Any]
) -> list[ActiveFilter]:
    """List the selected filter values in the order of the address.

    Toggles, sorting and the search text are not listed: they stay visible in
    their own controls.

    Args:
        params: Query parameters of the request, one pair per value.
        facets: Options of the filter panel, as the templates get them.

    Returns:
        One entry per value. A value unknown to the panel is its own label, so
        that it can still be removed.
    """
    labels = _labels(facets)
    selected = dict.fromkeys(pair for pair in params if pair[0] in labels and pair[1])
    return [
        ActiveFilter(
            name=name,
            value=value,
            label=labels[name].get(value, value),
            url=page_url(pair for pair in params if pair != (name, value)),
        )
        for name, value in selected
    ]


def address_without_filters(params: Sequence[tuple[str, str]], facets: Mapping[str, Any]) -> str:
    """Build the page address without filter values and search text.

    Args:
        params: Query parameters of the request, one pair per value.
        facets: Options of the filter panel, as the templates get them.

    Returns:
        Address that keeps the toggles, the sorting and the view.
    """
    dropped = {"q", *_labels(facets)}
    return page_url(pair for pair in params if pair[0] not in dropped)
