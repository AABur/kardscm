"""Tests for kardscm.scraping.fetcher."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from kardscm.scraping.fetcher import (
    ApiUnavailableError,
    _extract_card,
    fetch_all_cards,
)


class TestExtractCard:
    def test_with_node(self):
        item = {"node": {"cardId": "1"}, "cursor": "abc"}
        assert _extract_card(item) == {"cardId": "1"}

    def test_without_node(self):
        item = {"cardId": "2"}
        assert _extract_card(item) == {"cardId": "2"}


class TestFetchAllCards:
    @pytest.fixture()
    def mock_httpx_client(self):
        with patch("kardscm.scraping.fetcher.httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            mock_client_cls.return_value = mock_client
            yield mock_client

    @pytest.fixture()
    def default_probe(self):
        return {
            "url": "https://api.example.com/graphql",
            "headers": {},
            "body": {"variables": {"offset": 0, "first": 50}, "query": ""},
        }

    def _make_response(self, data):
        resp = MagicMock()
        resp.json.return_value = data
        resp.raise_for_status = MagicMock()
        return resp

    def _cards_response(self, edges):
        return {"data": {"cards": {"edges": edges}}}

    def test_single_page(self, mock_httpx_client, default_probe):
        mock_httpx_client.post.return_value = self._make_response(
            self._cards_response(
                [
                    {"node": {"cardId": "c1"}},
                    {"node": {"cardId": "c2"}},
                ]
            )
        )

        result = fetch_all_cards(default_probe)
        assert len(result) == 2
        assert result[0]["cardId"] == "c1"

    def test_deduplication(self, mock_httpx_client, default_probe):
        mock_httpx_client.post.return_value = self._make_response(
            self._cards_response(
                [
                    {"node": {"cardId": "c1"}},
                    {"node": {"cardId": "c1"}},
                ]
            )
        )

        result = fetch_all_cards(default_probe)
        assert len(result) == 1

    def test_graphql_errors_raise(self, mock_httpx_client, default_probe):
        mock_httpx_client.post.return_value = self._make_response({"errors": [{"message": "fail"}]})

        with pytest.raises(ApiUnavailableError, match="fail"):
            fetch_all_cards(default_probe)

    def test_graphql_errors_mid_fetch_never_return_a_partial_card_set(
        self, mock_httpx_client, default_probe
    ):
        # A partial list would reach the diff as "removed" cards.
        first_page = [{"node": {"cardId": f"c{i}"}} for i in range(50)]
        mock_httpx_client.post.side_effect = [
            self._make_response(self._cards_response(first_page)),
            self._make_response({"errors": [{"message": "timeout"}]}),
        ]

        with pytest.raises(ApiUnavailableError):
            fetch_all_cards(default_probe)

    def test_connection_failure_raises_with_host(self, mock_httpx_client, default_probe):
        mock_httpx_client.post.side_effect = httpx.ConnectError("name or service not known")

        with pytest.raises(ApiUnavailableError, match="api.example.com.*not known"):
            fetch_all_cards(default_probe)

    def test_http_error_status_raises(self, mock_httpx_client, default_probe):
        response = self._make_response({})
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "503 Service Unavailable", request=MagicMock(), response=MagicMock()
        )
        mock_httpx_client.post.return_value = response

        with pytest.raises(ApiUnavailableError, match="503"):
            fetch_all_cards(default_probe)

    def test_non_json_body_raises(self, mock_httpx_client, default_probe):
        response = self._make_response(None)
        response.json.side_effect = ValueError("Expecting value")
        mock_httpx_client.post.return_value = response

        with pytest.raises(ApiUnavailableError, match="Expecting value"):
            fetch_all_cards(default_probe)

    def test_empty_edges_stops(self, mock_httpx_client, default_probe):
        mock_httpx_client.post.return_value = self._make_response(self._cards_response([]))

        result = fetch_all_cards(default_probe)
        assert result == []

    @pytest.mark.parametrize(
        "body",
        [
            None,
            {},
            {"data": None},
            {"data": {"something": "else"}},
            {"data": {"cards": None}},
            {"data": {"cards": {}}},
            {"data": {"cards": {"edges": None}}},
        ],
    )
    @pytest.mark.parametrize("full_pages_before", [0, 1])
    def test_page_without_card_list_raises(
        self, mock_httpx_client, default_probe, full_pages_before, body
    ):
        # A partial list would reach the diff as "removed" cards.
        full_page = [{"node": {"cardId": f"c{i}"}} for i in range(50)]
        mock_httpx_client.post.side_effect = [
            *[self._make_response(self._cards_response(full_page))] * full_pages_before,
            self._make_response(body),
        ]

        with pytest.raises(ApiUnavailableError, match="api.example.com.*no card list"):
            fetch_all_cards(default_probe)

    def test_empty_edges_after_full_page_ends_pagination(self, mock_httpx_client, default_probe):
        full_page = [{"node": {"cardId": f"c{i}"}} for i in range(50)]
        mock_httpx_client.post.side_effect = [
            self._make_response(self._cards_response(full_page)),
            self._make_response(self._cards_response([])),
        ]

        assert len(fetch_all_cards(default_probe)) == 50

    def test_limit_from_query_text(self, mock_httpx_client):
        mock_httpx_client.post.return_value = self._make_response(
            self._cards_response([{"node": {"cardId": "c1"}}])
        )

        probe = {
            "url": "https://api.example.com/graphql",
            "headers": {},
            "body": {"variables": {"offset": 0}, "query": "cards(first: 20)"},
        }

        result = fetch_all_cards(probe)
        assert len(result) == 1
