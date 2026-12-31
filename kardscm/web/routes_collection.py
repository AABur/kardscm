"""Collection route handlers for the kardscm webUI."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from kardscm.config import LanguageConfig
from kardscm.helpers import extract_locale
from kardscm.storage.database import (
    get_card_quantity_by_id,
    update_card_quantity_by_id,
)
from kardscm.web.active_filters import active_filters, address_without_filters
from kardscm.web.constants import (
    DEFAULT_SORT,
    EDIT_MODE_COOKIE,
    FACTIONS,
    KREDITS_OPTIONS,
    RARITIES,
    SET_FILTERS,
    TYPES,
)
from kardscm.web.deps import (
    _fetch_card,
    _is_edit_mode,
    _open_conn,
    card_filters_dep,
    page_url,
    resolve_view,
    table_view_url,
)
from kardscm.web.queries import (
    ALLOWED_SORT_COLUMNS,
    CardFilters,
    ability_columns_for_query,
    query_cards,
)
from kardscm.web.translate import ability_filter_groups, to_view


def create_collection_router(
    templates: Jinja2Templates,
    cfg: LanguageConfig,
    db_path: str,
    admin: bool,
) -> tuple[APIRouter, dict]:
    """Create the collection APIRouter and its associated edit snapshot.

    Args:
        templates: Shared Jinja2Templates instance.
        cfg: Active LanguageConfig.
        db_path: Resolved path to the SQLite database (as a str).
        admin: If True, edit mode is treated as always-on.

    Returns:
        A tuple of (router, edit_snapshot) where edit_snapshot is the
        mutable dict used to track pre-edit quantities.
    """
    router = APIRouter()
    edit_snapshot: dict = {}
    db_path_resolved = Path(db_path)

    facets = {
        "factions": [(f, cfg.faction_names.get(f, f)) for f in FACTIONS],
        "types": [(t, cfg.type_names.get(t, t)) for t in TYPES],
        "rarities": [(r, cfg.rarity_names.get(r, r)) for r in RARITIES],
        "sets": [(s, cfg.set_names.get(s, s)) for s in SET_FILTERS],
        "kredits": KREDITS_OPTIONS,
        "ability_groups": ability_filter_groups(cfg),
    }

    def render_results(
        request: Request,
        filters: CardFilters,
        sort: str,
        direction: str,
        view: str,
        *,
        partial: bool,
    ) -> HTMLResponse:
        edit_mode = _is_edit_mode(request, admin=admin)
        sort = sort if sort in ALLOWED_SORT_COLUMNS else DEFAULT_SORT
        params = request.query_params.multi_items()
        with closing(_open_conn(db_path_resolved)) as conn:
            rows = query_cards(
                conn,
                filters,
                sort,
                direction,
                cfg.locale_key,
                ability_columns_for_query(filters.text_query, cfg),
            )
        active = active_filters(params, facets)
        return templates.TemplateResponse(
            request,
            "_results.html" if partial else "index.html",
            {
                "cards": [to_view(row, cfg) for row in rows],
                "sort": sort,
                "direction": "desc" if direction.lower() == "desc" else "asc",
                "view": resolve_view(view, edit_mode=edit_mode, admin=admin),
                "filters": filters,
                "facets": facets,
                "active_filters": active,
                "reset_url": address_without_filters(params, facets)
                if active or filters.text_query
                else "",
                "headers": cfg.export_headers,
                "ui": cfg.ui_strings,
                "lang": cfg.code,
                "edit_mode": edit_mode,
                # Parts outside of the results are swapped out of band.
                "oob": partial,
            },
        )

    @router.get("/", response_class=HTMLResponse)
    def index(
        request: Request,
        filters: CardFilters = Depends(card_filters_dep),
        sort: str = Query(default=DEFAULT_SORT),
        direction: str = Query(default="asc"),
        view: str = Query(default=""),
    ) -> HTMLResponse:
        return render_results(request, filters, sort, direction, view, partial=False)

    @router.get("/cards", response_class=HTMLResponse)
    def cards_partial(
        request: Request,
        filters: CardFilters = Depends(card_filters_dep),
        sort: str = Query(default=DEFAULT_SORT),
        direction: str = Query(default="asc"),
        view: str = Query(default=""),
    ) -> HTMLResponse:
        response = render_results(request, filters, sort, direction, view, partial=True)
        # Replace and not push: typing in the search box must not fill the
        # browser history.
        response.headers["HX-Replace-Url"] = page_url(request.query_params.multi_items())
        return response

    @router.post("/start-edit")
    def start_edit(request: Request) -> Response:
        with closing(_open_conn(db_path_resolved)) as conn:
            rows = conn.execute("SELECT cardId, quantity FROM cards").fetchall()
        edit_snapshot.clear()
        edit_snapshot.update({row[0]: row[1] for row in rows})
        target = request.headers.get("HX-Current-URL") or request.headers.get("referer") or "/"
        response = Response(content="", status_code=200)
        response.set_cookie(EDIT_MODE_COOKIE, "1", samesite="lax", httponly=False)
        response.headers["HX-Redirect"] = table_view_url(target)
        return response

    @router.post("/request-save", response_class=HTMLResponse)
    def request_save(request: Request) -> Response:
        with closing(_open_conn(db_path_resolved)) as conn:
            rows = conn.execute("SELECT cardId, title, quantity FROM cards").fetchall()
        target = request.headers.get("HX-Current-URL") or "/"
        if not edit_snapshot:
            response = Response(content="", status_code=200)
            response.set_cookie(EDIT_MODE_COOKIE, "0", samesite="lax", httponly=False)
            response.headers["HX-Redirect"] = target
            return response
        changes = []
        for row in rows:
            card_id, title_raw, current_qty = row[0], row[1], row[2]
            original_qty = edit_snapshot.get(card_id)
            if original_qty is None or current_qty == original_qty:
                continue
            title = extract_locale(title_raw, cfg.locale_key, default=card_id)
            changes.append({"title": title, "qty_before": original_qty, "qty_after": current_qty})
        if not changes:
            response = Response(content="", status_code=200)
            response.set_cookie(EDIT_MODE_COOKIE, "0", samesite="lax", httponly=False)
            response.headers["HX-Redirect"] = target
            return response
        return templates.TemplateResponse(
            request, "_save_modal.html", {"changes": changes, "ui": cfg.ui_strings}
        )

    @router.post("/confirm-save")
    def confirm_save(request: Request) -> Response:
        edit_snapshot.clear()
        target = request.headers.get("HX-Current-URL") or request.headers.get("referer") or "/"
        response = Response(content="", status_code=200)
        response.set_cookie(EDIT_MODE_COOKIE, "0", samesite="lax", httponly=False)
        response.headers["HX-Redirect"] = target
        return response

    @router.post("/undo-save")
    def undo_save(request: Request) -> Response:
        if edit_snapshot:
            with closing(_open_conn(db_path_resolved)) as conn:
                for card_id, qty in edit_snapshot.items():
                    update_card_quantity_by_id(conn, card_id, qty)
                conn.commit()
        edit_snapshot.clear()
        target = request.headers.get("HX-Current-URL") or request.headers.get("referer") or "/"
        response = Response(content="", status_code=200)
        response.set_cookie(EDIT_MODE_COOKIE, "0", samesite="lax", httponly=False)
        response.headers["HX-Redirect"] = target
        return response

    @router.post("/close-save-modal", response_class=HTMLResponse)
    def close_save_modal() -> HTMLResponse:
        return HTMLResponse("")

    @router.post("/cards/{card_id}/quantity", response_class=HTMLResponse)
    def update_quantity(
        request: Request,
        card_id: str,
        quantity: int = Form(...),
    ) -> HTMLResponse:
        if quantity < 0:
            quantity = 0
        with closing(_open_conn(db_path_resolved)) as conn:
            row = conn.execute("SELECT rarity FROM cards WHERE cardId = ?", (card_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="card not found")
            rarity_raw = row[0] or ""
            update_card_quantity_by_id(conn, card_id, quantity)
            conn.commit()
            persisted = get_card_quantity_by_id(conn, card_id)
        edit_mode = _is_edit_mode(request, admin=admin)
        return templates.TemplateResponse(
            request,
            "_qty_cell.html",
            {
                "card": {"cardId": card_id, "quantity": persisted, "rarity_raw": rarity_raw},
                "edit_mode": edit_mode,
            },
        )

    @router.get("/cards/{card_id}", response_class=HTMLResponse)
    def card_modal(request: Request, card_id: str) -> HTMLResponse:
        with closing(_open_conn(db_path_resolved)) as conn:
            row = _fetch_card(conn, card_id)
        if row is None:
            raise HTTPException(status_code=404, detail="card not found")
        card = to_view(row, cfg)
        return templates.TemplateResponse(
            request,
            "_modal.html",
            {"card": card, "headers": cfg.export_headers, "ui": cfg.ui_strings},
        )

    @router.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return router, edit_snapshot
