# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- **Ability names match the printed cards in every language.** Italian used
  Spanish names, French, Polish and the Asian languages mostly English ones, and
  German, Spanish and Portuguese had a few wrong ones. Pincer now has a name in
  every language.
- **Set names match the official site.** Japanese, Korean and Chinese showed most
  sets under the name of another set, and Base or World at War had no name in
  several languages.

### Added

- **Badge on reserved cards (web UI).** With **Reserved cards** checked, cards in the
  reserve pool are marked with a crossed-out shield, in the card grid and in the
  table. Previously, they looked the same as active cards.
- **Rotation in the card details (web UI).** A card never rotates, or rotates with a
  certain set in a certain year. For cards that returned from reserve it is the set
  that brought them back.
- **Only cards that never rotate**: a filter for the cards of the permanent pool, as
  on the official site.
- The JSON export has `permanent_pool`, and admin mode can edit it.

### Changed

- **The sync stores the permanent pool of the game.** Run `kardscm sync` once after
  updating: until then active cards have the rotation date unknown, and the new
  filter is empty. Existing databases are kept, and the sync reports about 410 cards
  as changed once.

## [0.10.0] - 2026-12-31

### Fixed

- **Sync works again** (#42). `api.kards.com` no longer resolves; the sync now
  uses `herokuapi.kards.com`, the host the official site calls.
- **An API failure no longer ends in a traceback or a partial sync.** The CLI
  and the web Sync flow report the failure and leave the database unchanged.
  Previously, a GraphQL error partway through the download was only logged, and
  the cards not yet fetched could show up in the diff as removed.
- **New veteran cards no longer halt the sync.** Each `VeteranOf:<cardId>` /
  `BecomesVeteran:<cardId>` pair counted as a new ability, so almost every
  expansion looked like an API contract change.
- **Veteran versions are hidden by default** in the web UI, together with
  spawnable cards. They cannot be owned, and the official site hides them too.
- Brothers in Arms and the bomber type had no display name in most locales.
- **Installing from GitHub works** (#50). `uv tool install` left out the locale,
  data, template and static files, so every command failed right after
  installation.
- **`kardscm deck export -f xlsx` creates the workbook** when the output file
  does not exist (#51). Previously, it failed with a traceback.
- **A failed `kardscm deck add --replace` keeps the old deck** (#52). Previously,
  the old deck was deleted before the new one was checked.
- **`kardscm web` backs up a database with the old `attributes` schema** before
  rebuilding it (#53), as the CLI commands do. Previously, cards, quantities and
  decks were dropped without a copy.
- **A page without a card list counts as an API failure** (#54). Previously, the
  sync took it for the end of the card set or crashed.
- **The sync diff shows and saves changes of title, nation, type, rarity, set
  and exile** (#55). Previously, a card where only these changed was reported as
  unchanged.
- **Help examples, `--version` and error messages use the real command name**,
  `kardscm` (#56). They also recommend `deck add` instead of the removed
  `deck import`.
- **`kardscm update` no longer resets owned cards** that share their name with a
  veteran version or a spawned card (#57). Cards that only appear during a match
  are skipped.
- **A sync that removes a card used in a saved deck no longer fails** (#58). The
  card is removed from the deck too, and the diff names the affected decks
  first. If saving the changes fails, none of them are kept.
- **`kardscm sync --diff-only` no longer updates the sync metadata** when there
  are no changes. Previously, it saved a new `last_sync` time and language, as if
  a sync had taken place.
- **Web filters survive the Edit button and a page reload.** Filters, search,
  sorting and view are now kept in the page address. Previously, both reset them.
- **Saving a card in admin mode shows the changed card again.** Previously, its
  row disappeared from the table and the edit form stayed open.
- **The web search reacts to pasted and cleared text.** Previously, it only
  noticed key presses.

### Added

- **Card view (web UI).** The collection now opens as a grid of card images with
  a badge for owned copies. The images come from kards.com in the language of the
  UI. The table is one click away.
- **Active filters (web UI).** A bar that stays on screen shows how many cards are
  found, lists every active filter with a button to remove it, and resets all of
  them at once. It also has the sorting and the switch between cards and table.
- **ANZAC** as a nation: web filter, deck import, and names in all 12 locales.
- **Oceania Storm** and **Call to Arms** card sets in the web filter, with
  official names in all 12 locales.
- **Ability filters grouped like in the game (web UI)**: Combat Keywords, Other
  abilities, Mechanics, and Synergies. Boxes in one group are combined with OR,
  different groups with AND.
- **New filters**: Veteran, Convert, Develop, and Forecast, and the synergies
  BLAST / PLAN / PRODUCTION, Spitfire, Light Infantry, Routed Troops, and T-34.
- **Search by ability name (web UI).** The search box also finds cards by the
  start of an ability, mechanic, or synergy name in the active language.
- **Exile-aware nation filter (web UI).** Filtering the collection by nation now
  includes that nation's exile cards by default — cards of another nation that
  can be played in its decks (for example the Polish *T-34 76 PL* under Soviet),
  matching the game client. Unchecking the new **Exile cards with the nation**
  (on by default) restricts the view to the nation's own cards. It has no effect
  when no nation is selected.
- **Web UI Sync flow**: a **Sync** button in the page header opens a
  confirmation modal, runs the same fetch + diff the CLI does (with a
  spinner during the request), and shows a categorized preview (new /
  changed / reserve transitions / removed). Apply persists the
  changes; Cancel leaves the DB untouched. Empty diffs collapse to a
  single "no changes" notice and only update the `last_sync` and `language`
  metadata.
- **Web UI Export flow**: an **Export** button opens a format
  selector (XLSX, JSON). The browser downloads the file
  directly; the server only uses a tempfile that is cleaned up after
  the response is sent.
- New CLI helpers `commands.fetch_and_compute_diff` and
  `commands.apply_sync_changes` extracted from `sync_collection` so
  the web routes can reuse the same logic without duplicating it.
- `nav_sync`, `nav_export`, `sync_*`, and `export_*` UI strings added
  to all 12 locale TOMLs.

### Changed

- **New look of the web UI.** Filters are placed as on the official site, with
  icons for nations, types and rarities; the filters that only `kardscm` has
  follow below. The table fits the window, shows the card text, and has one
  column for all abilities. All windows look alike and close with Esc. The page
  also works on a phone.
- **The web UI sorts by credits first.** Previously, it sorted by nation. Sorting
  by nation now follows the order of the official site.
- **Extra abilities follow rules instead of card lists.** The rules match the
  English card title and text, so cards of a new expansion are tagged on sync.
  Navy now finds the named ships; previously, it found nothing. Destruction
  leaves out cards that only mention it, and Legions leaves out *5th LEGIONS
  REGIMENT*, which only has the word in its title.
- **Pincer and Veteran come from the API.** Run `kardscm sync` once after
  updating: both filters are empty until then. Existing databases are kept, and
  the sync reports these cards as changed once. All Pincer cards are in reserve
  now, so they need **Reserved cards** to be checked.
- **Filters follow the official site (web UI).** Credits end with **7+**, which
  finds every card that costs 7 or more. Sets and types have the order of the
  site, and Heavy Armor and Intel have one box for all levels.
- Russian names match the site: «Ограниченная», «Особая», «Тыловой фронт», and
  «Мир в войне».
- API baseline refreshed: new `permanent_pool` and `real_name` card fields and
  the `Anzac` faction.
- **Collection export redesigned.** The JSON export is now a raw API-shape dump
  for downstream LLM use: raw codes for faction/type/rarity/set, `title`/`text`
  as their stored locale objects, `attributes` and `extra_abilities` as arrays
  of raw keys, plus the per-card `quantity`. It is no longer localized and is
  unaffected by `--lang`; the metadata wrapper now carries only `total_cards`.
  The XLSX export now has twelve columns: it adds **Extra abilities** and
  **Cost** and drops the **Description** column. `pincer` moved from
  `extra_abilities` to `attributes` in the JSON, and `veteran` is new there.
  Known limitation: API attributes this tool does not recognize (for example
  `VeteranOf`) are dropped at normalization and never appear in the JSON.
- **API contract drift now halts the sync.** A real response-shape change (a
  field added or removed, a field becoming sparse, a new
  faction/type/rarity/ability value, or a sharp drop in card count) stops the
  sync before any database write and asks the user to review, instead of
  silently writing a report and continuing. Normal content growth — new card
  sets, more cards — is no longer treated as drift. The CLI exits non-zero with
  guidance; the web Sync flow shows the drift in a window.
- **`kardscm baseline accept` reads the shape from the database**, where the
  halted sync stores it. Previously, it took the latest
  `sync-schema-observed-*.json` file from the working directory.
- **`kardscm sync` writes a diff report only on request.** Pass
  `--diff-report PATH` to get one. Previously, a sync with changes always left a
  `sync-diff-<timestamp>.md` file in the working directory.
- **`kardscm deck add` accepts a deck that uses fewer copies than you own.**
  Previously, any difference from the collection was an error, and `--update`
  could lower a quantity. Now only a shortage is an error, and `--update` only
  raises quantities.
- **`kardscm update` and `kardscm deck add --update` apply the rarity caps.** A
  higher quantity is saved as the cap, with a warning. Previously, only the web
  UI enforced them.

### Removed

- The `Special` and `OnlySpawnable` boxes in the set filter (web UI). Check
  **Spawnable cards** to see these cards.
- **CSV collection export.** The `kardscm export -f csv` format is gone. Use XLSX
  or JSON instead.
- **`kardscm deck import`.** Use `kardscm deck add` instead: it also finds exile
  cards, checks quantities, and accepts several files.
- `kardscm baseline init`. It blindly overwrote the baseline from the live API
  with no review, contradicting the new drift gate. A from-scratch baseline is
  auto-created on first sync; reviewed updates go through `baseline accept`.
- `run_probe` and the Playwright runtime dependency. The production sync
  path has used `build_static_probe` (hardcoded constants) exclusively;
  the browser-based interceptor was unreachable dead code.

## [0.9.0] - 2026-05-08

### Added

- **User edit mode**: in-page **Edit** toggle exposes per-card quantity editing
  with per-cell autosave. A save-confirmation modal shows a before/after diff
  with **Confirm** / **Continue editing** / **Undo** actions.
- **Admin mode** (`kardscm web --admin` / `-A`): full-field editing via a modal
  form covering stats (kredits, attack, defense, operationCost), all ability and
  extra-ability flags, categories (faction, type, rarity, set), the `reserved`
  flag, and localized title/text (active locale only). Admin routes are not
  registered at all without the flag. Mode is restricted to localhost and fails
  at startup otherwise.
- **Rarity quantity caps**: Standard 4 / Limited 3 / Special 2 / Elite 1 —
  enforced server-side on every quantity write and reflected in the HTML input
  `max` attribute.
- `RARITY_MAX_QUANTITY` constant in `kardscm.constants`.
- `kardscm/storage/backup.py`: `backup_database()` — copies the SQLite file to
  a timestamped sibling (`.bak.YYYYMMDDTHHMMSSZ`) before the admin server starts.
- Visible red admin banner in the browser UI showing the backup path.

## [0.8.0] - 2026-05-05

### Added

- **API contract drift detection**: every `sync` compares the observed GraphQL
  response shape (node keys, JSON key presence ratios, enum distinct values,
  card count) against `kardscm/data/api_baseline.json`. Deviations are written
  to `sync-schema-diff-TIMESTAMP.md` without aborting the sync.
- `kardscm baseline init` — fetch the live API and overwrite the committed
  baseline.
- `kardscm baseline accept` — promote the latest `sync-schema-observed-*.json`
  in cwd to the baseline file.

## [0.7.3] - 2026-05-05

### Fixed

- Naval extra-ability seed: populated cards from user screenshots; corrected
  several misclassified entries.

## [0.7.2] - 2026-05-05

### Fixed

- Extra-ability seed data corrections; auto-reapply seed after admin edits to
  keep data consistent.

## [0.7.1] - 2026-05-05

### Fixed

- Extra-ability seed bootstrap: seed was skipped on `init` when no flags were
  set yet; fixed to always run.

## [0.7.0] - 2026-05-05

### Added

- **Extra abilities** (`extra_ability_*` columns): manually curated boolean tags
  for cards with special roles not expressed in the official API (e.g. naval
  units). Idempotent migration adds the columns and seeds known values on schema
  init.
- WebUI: card description field included in text search.
- WebUI: ability filter added to the filters bar.

## [0.6.2] - 2026-05-04

### Added

- WebUI: full-text search extended to include the card description field.

## [0.6.1] - 2026-05-04

### Added

- WebUI: **ability filter** — checkboxes in the filters bar for each of the 17
  known abilities (Stage 3).

## [0.6.0] - 2026-05-03

### Added

- **Binary `ability_*` columns** replace the `attributes` JSON blob (Stage 2).
  Breaking schema migration: existing databases are backed up automatically and
  recreated; users must re-run `kardscm sync` after upgrading.

## [0.5.2] - 2026-05-02

### Changed

- **TOML locale system**: all per-language data extracted from Python literals to
  `kardscm/locales/*.toml`. Adding a new locale no longer requires editing Python
  source — drop a `<code>.toml` in the directory.
- `LanguageConfig` dataclass moved to `kardscm/locales/__init__.py`;
  `from kardscm.config import LanguageConfig` still works via re-export.
- **`--lang` global flag** replaces `config.ini` on every subcommand.
  12 locales: `en`, `ru`, `de`, `fr`, `it`, `es`, `pt`, `pl`, `ja`, `ko`,
  `zh`, `zh-Hant`. Unknown codes warn and fall back to English.

### Added

- `scripts/generate_locale.py`: developer tool to bootstrap a locale TOML from a
  live kards.com page.
- Non-blocking locale diagnostics: missing keys fall back to English and surface a
  warning in CLI (stderr) and web UI (yellow strip).
- Finalized locale files for `en`, `ja`, `ko`, `zh`, `zh-Hant`.

### Removed

- `config.ini`, `config.ini.example`, and the `configparser` dependency.

## [0.5.0] - 2026-04-27

### Added

- `kardscm web` subcommand: a local browser UI for the collection.
  FastAPI + Jinja2 + HTMX, server-rendered, no JS build pipeline.
  Defaults to `127.0.0.1:8765`, auto-opens the system browser.
- Filters bar (top): nation, type, rarity, set, kredits, text search,
  plus `spawnable` / `reserved` / `only owned` toggles. All filters
  combine with AND, applied instantly via HTMX partials.
- Excel-like card table with sortable columns (faction, title, type,
  rarity, set, quantity, kredits, operationCost, attack, defense).
- Card detail modal (description + image) opens on row click.
- `--port`, `--host`, `--no-browser` flags on `kardscm web`.
- Translatable UI chrome (page title, filter labels, column headers) via
  `LanguageConfig.ui_strings`.
- Visual save indicator: quantity cell flashes green for ~600 ms after
  each autosave.

## [0.4.0] - 2026-04-25

### Added

- Interactive `sync`: review and approve diffs before any DB writes.
  Four categories — new cards, changed characteristics, reserve
  transitions, removed cards — are listed and bulk-approved per
  category. Any rejection aborts the sync.
- `sync --diff-only` for a dry-run that prints the diff and writes a
  Markdown report without modifying the database.
- `sync --yes` to auto-approve every category (CI / scripting).
- `sync --diff-report PATH` to override the default report path
  (`./sync-diff-<UTC-iso>.md`).
- Reserved and spawnable cards are now included in sync; reserve
  transitions surface as a dedicated diff category.

### Changed

- `sync` no longer silently overwrites changed card characteristics.
  Cards moved to or returned from reserve are highlighted; cost,
  attack, defense, operation cost, abilities, and ability-text changes
  appear in the diff with old → new values.

## [0.3.0] - 2026-04-24

### Added

- `deck add` command supports `--update` / `-u` to raise collection
  quantities to match the deck.
- `deck add` command supports `--replace` / `-r` to overwrite an
  existing saved deck with the same name.
- `deck add` accepts multiple files; failures are batched and reported
  at the end.
- `deck delete` interactive selection with a "delete all" option.
- `AGENTS.md` at the repo root defining agent operating rules;
  `CLAUDE.md` and `GEMINI.md` now reference it.

### Changed

- README expanded with a typical end-to-end workflow, deck commands,
  and the canonical deck TXT file format.
- Scraper now uses a static GraphQL probe (no interactive browser
  scroll required for a normal sync).

### Fixed

- Card title lookups now ignore NBSP and double-space variants that
  previously caused mismatches between deck files and the database.

[Unreleased]: https://github.com/AABur/kardscm/compare/v0.10.0...HEAD
[0.10.0]: https://github.com/AABur/kardscm/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/AABur/kardscm/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/AABur/kardscm/compare/v0.7.3...v0.8.0
[0.7.3]: https://github.com/AABur/kardscm/compare/v0.7.2...v0.7.3
[0.7.2]: https://github.com/AABur/kardscm/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/AABur/kardscm/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/AABur/kardscm/compare/v0.6.2...v0.7.0
[0.6.2]: https://github.com/AABur/kardscm/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/AABur/kardscm/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/AABur/kardscm/compare/v0.5.2...v0.6.0
[0.5.2]: https://github.com/AABur/kardscm/compare/v0.5.0...v0.5.2
[0.5.0]: https://github.com/AABur/kardscm/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/AABur/kardscm/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/AABur/kardscm/releases/tag/v0.3.0
