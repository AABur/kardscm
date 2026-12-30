"""GraphQL paginator using httpx."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from kardscm.models import ProbeData

logger = logging.getLogger(__name__)


class ApiUnavailableError(Exception):
    """Raised when the card set could not be fetched in full."""


def _extract_card(item: dict[str, Any]) -> dict[str, Any]:
    """Extract card node from an edge, or return the item directly."""
    if "node" in item:
        return dict(item["node"])
    return item


def fetch_all_cards(probe: ProbeData) -> list[dict]:
    """Fetch all cards via GraphQL pagination.

    Args:
        probe: Captured probe data with URL, headers, and body template.

    Returns:
        List of raw API card nodes.

    Raises:
        ApiUnavailableError: A page could not be fetched. A partial list is
            never returned: the sync diff would report the rest as removed.
    """
    url = probe["url"]
    headers = probe["headers"]
    body_template = probe["body"]
    variables = body_template.get("variables", {})

    query_text = body_template.get("query", "")

    all_cards: list[dict] = []
    seen_ids: set[str] = set()

    offset = 0
    limit = variables.get("first", variables.get("limit", variables.get("pageSize", 0)))
    if not limit:
        m = re.search(r"\bfirst:\s*(\d+)", query_text)
        limit = int(m.group(1)) if m else 50
    page = 0

    with httpx.Client(timeout=30.0) as client:
        while True:
            page += 1
            body = dict(body_template)
            vars_copy = dict(variables)
            vars_copy["offset"] = offset
            body["variables"] = vars_copy

            logger.info("Page %d (offset=%d)", page, offset)

            try:
                response = client.post(url, headers=headers, json=body)
                response.raise_for_status()
                data = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise ApiUnavailableError(f"{url}: {exc}") from exc

            if isinstance(data, dict) and "errors" in data:
                raise ApiUnavailableError(f"{url}: {data['errors']}")

            try:
                edges = data["data"]["cards"]["edges"]
            except (KeyError, TypeError):
                edges = None
            if not isinstance(edges, list):
                raise ApiUnavailableError(f"{url}: no card list on page {page}")

            if not edges:
                logger.info("No data on page %d, stopping", page)
                break

            new_count = 0
            for item in edges:
                card = _extract_card(item)
                card_id = card.get("cardId") or card.get("id") or card.get("importId")
                if card_id and card_id in seen_ids:
                    continue
                if card_id:
                    seen_ids.add(card_id)
                all_cards.append(card)
                new_count += 1

            logger.info("Got %d new cards (total: %d)", new_count, len(all_cards))

            if new_count == 0:
                break

            if len(edges) < limit:
                break
            offset += limit

    logger.info("Fetched %d total cards", len(all_cards))
    return all_cards
