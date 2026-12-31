# Web UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the web UI a card finder: compact filters as on the official site, a card grid with a table view, and a look of its own.

**Architecture:** Rendering stays on the server. The form `#filters` holds the whole state in its fields; `GET /cards` returns the results plus out-of-band copies of the result bar and the set summary, and puts the state into the page address. One small `static/ui.js` changes form fields and opens windows; it never builds HTML.

**Tech Stack:** Python 3.12, FastAPI, Jinja2, HTMX 1.9.12, plain CSS and JS, pytest. No new dependencies, no build step.

**Spec:** `docs/backlog/redesign-web-ui.md`.

## Global Constraints

- English only in project files; other languages only as locale values and test fixtures.
- Tests first. Commit messages: `type: description`, under 50 characters, no attribution lines.
- Task 1 is on `fix/keep-filters-in-url`; the rest is on `feat/web-redesign`, stacked on it. Never push `main`.
- Never run the UI against the repository's `collection.db`; use a copy.
- No KARDS graphics in the repository. Germany is the plain straight-armed cross, Finland the flag cross.
- Every new text is present in all 12 locale files.
- Colors and fonts exactly as in the "Look" section of the spec.
- `id="filters"`, `id="counter"`, `id="modal"` and `id="card-row-<cardId>"` stay.
- Exports do not change. Quantities survive everything.
- Ability, mechanic and synergy boxes come from `facets.ability_groups`. No template or script lists their keys.
- Baseline before the work: 674 tests pass, coverage 97%.

## Review Focus

1. An address with values the page does not know (`view=foo`, `sort=bogus`, `sets=Nope`): the page opens; an unknown set still shows up as an active filter that can be removed (Task 5).
2. A card without an image, or with an image path that has no language part: the name is shown, no request to a made-up address (Task 3).
3. Edit pressed while the address already says `view=cards`: one `view` value, the table opens (Task 5).
4. A card name with quotes or markup: shown as text in tile, table and tooltip (Task 5).
5. No connection to kards.com: tiles show names, filters work (Task 5, checked in the browser).

---

### Task 1: Keep the state in the page address

**Files:** Modify `kardscm/web/deps.py`, `kardscm/web/routes_collection.py`, `CHANGELOG.md`, `README.md`; test `tests/web/test_routes.py`.

**Interfaces:** Produces `page_url(params: Iterable[tuple[str, str]]) -> str` in `web/deps.py`: `"/"` plus the query without empty values. A checked exile box sends `exiles=false` and `exiles=true`; that is the default, so both are dropped. An unchecked one keeps `exiles=false`.

- [ ] Failing tests: `/cards?factions=Soviet&q=&exiles=false&exiles=true` answers with `HX-Replace-Url: /?factions=Soviet`; `/cards?exiles=false` with `/?exiles=false`; `/cards` with `/`; two values of one field are both kept; `/` itself has no such header.
- [ ] Set the header in `cards_partial` from `request.query_params.multi_items()`. Run the web tests.
- [ ] Browser: select Poland, press Edit, Poland is still selected; reload, still selected.
- [ ] README and CHANGELOG lines; commit `fix: keep filters when edit mode toggles`.

### Task 2: Fonts and icons

**Files:** Create in `kardscm/web/static/`: `icons.svg`, six `sofia-sans-{semi,extra}-condensed-{latin,latin-ext,cyrillic}.woff2`, `OFL.txt`, `fonts.css`; test `tests/web/test_assets.py`.

**Interfaces:** Produces symbols `faction-<Faction>` (one color, `currentColor`), `faction-<Faction>-on` (own colors), `type-<type>`, `rarity-<Rarity>`, `close`; font families `Sofia Sans Semi Condensed` (400 to 700) and `Sofia Sans Extra Condensed` (800).

- [ ] Failing tests: the sprite parses as XML and has every symbol above for all of `FACTIONS`, `TYPES`, `RARITIES`; no `clipPath` or `url(` in it, because references inside an external sprite do not resolve everywhere; every font named in `fonts.css` exists; all files are flat in `static/`, which is all that `pyproject.toml` packages.
- [ ] Add the files. Fonts are the Google Fonts subsets with their `unicode-range`. Rarity is 4, 3, 2 and 1 cards.
- [ ] Run `tests/web/test_assets.py` and `tests/test_packaging.py`; commit `feat: add web UI fonts and icons`.

### Task 3: Texts, order and card images

**Files:** Modify all `kardscm/locales/*.toml`, `kardscm/web/constants.py`, `kardscm/web/queries.py`, `kardscm/web/translate.py`; test `tests/test_locales.py`, `tests/web/test_queries.py`, `tests/web/test_translate_view.py`.

**Interfaces:** Produces
- `ui_strings`: `filter_nations`, `filter_kredits`, `filter_types`, `filter_rarity`, `filter_set`, `filter_search`, `filter_other`, `filter_more`, `sets_all`, `sets_count`, `found`, `reset_all`, `remove_filter`, `to_filters`, `nothing_found`, `sort_by`, `sort_kredits`, `sort_faction`, `sort_title`, `sort_attack`, `sort_defense`, `view_cards`, `view_table`, `col_card`, `col_owned`. New values for `page_title` ("Collection"), `search_placeholder` and the four `toggle_*`.
- `FACTIONS` in the order of the site.
- `to_view()` adds `faction_raw`, `type_raw`, `imageUrl` in the active language, `imageStored` (as in the database), `ability_list` (both kinds, comma-joined), `text` with line breaks instead of the literal `\r\n`.
- `localized_image_path(path: str, locale_key: str) -> str` in `web/translate.py`.

- [ ] Failing tests: none of the new keys is in `fallback_warnings` of any locale; `/images/card/v55/en-EN/monty.avif` with `ru-RU` becomes `/images/card/v55/ru-RU/monty.avif`; `/images/card/x.avif` and `""` stay; sorting by faction follows `FACTIONS`; every sorting falls back to the name for equal values.
- [ ] Implement. Labels come from the official page. Exception: its Italian, Japanese and Chinese words for "Set" mean "to set up", so use `Set`, `セット`, `系列`.
- [ ] Commit `feat: add texts and order for the new UI`.

### Task 4: Filter panel

**Files:** Rewrite `kardscm/web/templates/_filters.html`; create `_macros.html` (macro `icon(id, cls="")`), `_set_summary.html`, `kardscm/web/static/ui.js`; replace the filter part of `main.css`; modify `base.html`, `index.html`; test `tests/web/test_routes.py`.

**Interfaces:** Produces the form fields `sort`, `direction`, `view` (hidden); `<summary id="set-summary">` that says "All sets", the name of the one selected set, or "Sets: N"; in `ui.js` one listener per kind: `[data-sort]`/`[data-direction]`, `[data-view]`, `[data-remove-name]`/`[data-remove-value]`, `[data-reset]`, `#sort-select`. Each changes form fields and calls `htmx.trigger("#filters", "change")`.

- [ ] Failing tests: rows and groups in the order of the spec; every icon box has `aria-label` and a tooltip; the set summary for 0, 1 and 2 sets; own filters come after the standard ones; a synergy that exists only in the rules and in the locale appears in the panel.
- [ ] Implement as in the mockup. Below 760 px `#own-filters` is hidden until `#more-filters` is pressed.
- [ ] Commit `feat: rebuild the filter panel`.

### Task 5: Result bar, cards and table

**Files:** Create `_results.html`, `_result_bar.html`, `_card_tile.html`; rewrite `_table.html`, `_table_row.html`; modify `web/routes_collection.py`, `web/deps.py`, `index.html`, `main.css`, `ui.js`; test `tests/web/test_routes.py`, `tests/web/test_result_bar.py`.

**Interfaces:**
- Consumes `page_url`, `to_view`, `icon`.
- Produces `ActiveFilter(name: str, value: str, label: str, url: str)` and `active_filters(params, facets) -> list[ActiveFilter]` in `web/active_filters.py`; `resolve_view(view: str, *, edit_mode: bool, admin: bool) -> str` in `web/deps.py`: `cards` or `table`; without a known value the table while editing quantities, otherwise the cards.
- The default sorting becomes `kredits`.

- [ ] Failing tests: default view has tiles and no `<table`; `view=table` the other way round; `view=foo` gives cards; `/` with the edit cookie gives the table; `/start-edit` from `/?factions=Soviet&view=cards` redirects to `/?factions=Soviet&view=table`; the bar appears once on `/` and out-of-band on `/cards`; one removable filter per value, its link is the address without it; `sets=Nope` is shown as `Nope`; "reset all" only when a filter or search text is set, and an empty result repeats it; quantity badge only above zero; a name `<b>"X"</b>` is escaped; a card without an image has no `<img`; the "saved automatically" hint only while editing.
- [ ] Implement. Tests that assumed the table as default get `view=table`; the counter test becomes `Found: 3`.
- [ ] Browser check at 1440x900 and 390x844; commit `feat: show results as cards or a table`.

### Task 6: Windows

**Files:** Create `_window.html` (blocks `title`, `body`, `actions`); rewrite `_modal.html`, `_save_modal.html`, `_export_modal.html`, `_admin_form.html` and the five `_sync_*.html` on top of it; modify `base.html`, `ui.js`, `main.css`, `web/admin.py`; test `tests/web/test_routes.py`, `test_admin_routes.py`.

**Interfaces:** `<dialog id="window"><div id="modal"></div></dialog>`; `ui.js` watches `#modal` and opens the dialog when it gets content and closes it when it is emptied. Esc, a click outside and `[data-close]` empty `#modal`. Button classes: `btn`, `btn btn-main`, `btn btn-danger`. The admin form carries a hidden `view`; `POST /admin/cards/{id}` answers with a tile for `view=cards` and a table row otherwise.

- [ ] Failing tests: every window template renders inside `class="window"` with a labelled close button; admin save returns the tile or the row by `view`, with the same `id="card-row-<cardId>"`.
- [ ] Implement; browser check of all windows, Esc, focus, admin save in both views; commit `feat: unify web UI windows`.

### Task 7: Docs and final check

**Files:** `README.md`, `CONTRIBUTING.md`, `CHANGELOG.md`; delete `docs/backlog/redesign-web-ui.md` and this plan.

- [ ] `make check`.
- [ ] Browser on a copy of the database: ru, de, ja; edit and admin mode; kards.com blocked. At 1440x900 in Russian the cards start above 460 px and nothing scrolls sideways.
- [ ] Commit `docs: describe the new web UI`.
