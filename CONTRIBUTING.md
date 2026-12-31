# Contributing

This project is a local Python CLI and web UI for managing a KARDS collection
and saved decks. Keep changes small, verified, and documented.

## Setup

```bash
make sync-dev
```

This installs runtime and development dependencies through `uv`.

Use only `uv` for project work.

### Secret Scanning Hook

`.pre-commit-config.yaml` defines a gitleaks hook that blocks a commit when the
staged changes contain a secret. Enable it once per clone:

```bash
uvx pre-commit install
```

The first commit after that takes longer, because pre-commit builds the hook. If
a commit later fails with "`pre-commit` not found", run the command again: the
installed hook can point into the `uv` cache, which may have been cleaned.

## Commands

```bash
make help       # list available make targets
make sync       # install runtime dependencies
make sync-dev   # install runtime/dev dependencies
make run        # show kardscm CLI help
make sync-diff  # preview card-set sync without DB changes
make web        # start the local web UI
make web-admin  # start admin web UI with DB backup
make test       # pytest with coverage
make lint       # ruff check
make format     # ruff format
make typecheck  # mypy over kardscm/
make check      # format, lint, typecheck, test
make clean      # remove local caches
make release    # run checks and print the release checklist
```

Useful local runs:

```bash
uv run kardscm --help
uv run kardscm sync --diff-only
uv run kardscm web --no-browser
uv run kardscm web --admin --no-browser
uv run pytest tests/test_deck_parser.py -v
```

## Reporting Bugs

Search the [existing issues](https://github.com/AABur/kardscm/issues), open and
closed, then open a new one with:

- the exact command or web UI action, and the result you expected
- the full output or error text
- the output of `uv run kardscm --version` and `uv run python --version`, and
  your operating system

Issues are public. Do not attach `collection.db` or anything with credentials.

## Branches And Pull Requests

`main` changes only through pull requests.

1. Create a branch from `main` named `type/short-topic`, with a type from
   [Commit Messages](#commit-messages): `feat/exile-filter`, `fix/naval-cards`.
2. Keep the branch to one purpose. Include the tests and docs for the change.
3. Run `make check`. It reformats files in place, so commit the result.
4. Open a pull request to `main` that says what changed, why, and how it was
   verified. If it resolves an issue, add `Fixes #N` to the description.
5. Wait for CI to pass. `.github/workflows/ci.yml` runs the lint, format, type,
   and test checks on every pull request to `main`.

## Commit Messages

Use conventional commits: `type: description`, or `type(scope): description`
when a scope helps.

```text
feat      new behavior
fix       bug fix
refactor  code change without behavior change
docs      documentation
test      tests
config    tool and repository configuration
chore     maintenance, dependencies, release prep
style     formatting only
ci        CI workflow
```

Write the description in the imperative and keep the first line near 50
characters. Add a body when the reason is not obvious from the diff. Examples
from the history:

```text
fix: hide veteran versions with spawnable cards
test: add failing tests for exile collection filter
```

## Project Shape

```text
kardscm/
  cli.py              Typer command declarations
  commands/           CLI business workflows (package)
  config.py           language lookup compatibility layer
  constants.py        URLs, GraphQL query, known ability keys, DB defaults
  diff.py             sync diff computation and rendering
  extra_abilities.py  rules that tag cards with mechanics and synergies
  helpers.py          small parsing/text helpers
  models.py           TypedDict models used across modules
  rotation.py         dates when card sets leave the active pool
  scraping/           GraphQL probe, fetch, normalization, API baseline drift
  storage/            SQLite schema, migrations, card/deck persistence, backups
  export/             collection and deck exporters
  importing/          KARDS client deck TXT parser
  locales/            TOML locale files and locale loader
  data/               committed API baseline, extra-ability rules, rotation dates
  web/                FastAPI + Jinja2 + HTMX local web UI
tests/                pytest suite
```

Root files are intentionally sparse:

- `README.md`: user-facing guide
- `CONTRIBUTING.md`: developer and maintainer guide
- `AGENTS.md`: coding-agent operating rules
- `CLAUDE.md`: Claude-specific pointer to `AGENTS.md`
- `CONTEXT.md`: domain glossary
- `CHANGELOG.md`: release history
- `Makefile`: common commands
- `pyproject.toml` / `uv.lock`: package metadata and locked dependency graph
- `LICENSE`: MIT license

Do not add a new top-level documentation tree unless there is a clear need that
does not fit README or CONTRIBUTING.

## Architecture

`kardscm` has one local source of truth: `collection.db`.

The main data flows are:

```text
official KARDS GraphQL API
  -> scraping.fetcher/probe
  -> scraping.normalizer
  -> commands.sync_collection
  -> storage.database
  -> collection.db
```

```text
collection.db
  -> export.exporters
  -> XLSX / JSON
```

```text
KARDS deck TXT
  -> importing.parser
  -> commands.add_deck
  -> storage.database
  -> collection.db
```

```text
collection.db
  -> web.queries / web.translate
  -> FastAPI + Jinja templates
  -> local browser UI
```

Important boundaries:

- `cli.py` should stay thin. It declares command shape and forwards to
  `commands/`.
- `commands/` owns user workflows and IO orchestration.
- `scraping/` owns raw API acquisition and normalization.
- `storage/` owns SQLite schema and persistence.
- `export/` owns file output formats.
- `web/` owns local browser routes, queries, templates, and view translation.
- `locales/` owns UI/export translations. English is the baseline.

## Database

The default database path is `collection.db` in the current working directory.
It is local user data and must not be committed.

Card columns follow the KARDS API shape where practical (`cardId`,
`operationCost`, etc.). User-managed `quantity` is preserved across syncs.

Schema initialization also handles:

- incompatible old `nation` schemas: fail with manual reset instructions
- legacy `attributes` schema: backup, recreate, and ask the user to re-sync
- ability columns: `_ensure_ability_columns` idempotently adds missing `ability_*`
  columns; they stay 0 until the next sync
- extra-ability columns: idempotently add missing `extra_ability_*` columns
- `permanent_pool` column: added when it is missing; it stays `NULL` (unknown)
  until the next sync, because 0 would show a wrong rotation date
- extra-ability rules: apply them again when their hash changes

## Sync And API Drift

`kardscm sync` fetches the card set, computes a diff, asks for category approval,
and writes only after approval. Rejected syncs leave the DB unchanged. The diff
is shown on screen; nothing is written unless `--diff-report PATH` is passed.

The API baseline lives at:

```text
kardscm/data/api_baseline.json
```

During sync, the raw GraphQL response *shape* is compared with this committed
baseline. A contract change **halts the sync** (it raises
`ApiContractDriftError` before any DB write). The halt prints the drift to the
terminal (CLI) or renders it in the sync modal (web); no files are written. The
observed shape is stashed in the database under the `drift_observed_snapshot`
metadata key so it can be promoted later.

A contract change means: a top-level or JSON key added or removed, a key
becoming sparse, a `faction`/`type`/`rarity`/ability value added or removed, or a
sharp drop (>=10%) in card count. Benign content growth — new card sets, more cards — is not
drift and never halts. Attributes that point at another card
(`VeteranOf:<cardId>`, `BecomesVeteran:<cardId>`) are compared by kind only, since
every expansion adds new pairs.

A fetch that fails on any page raises `ApiUnavailableError`. Never return the
pages collected so far: the diff would list every missing card as removed, and
applying it would delete those cards together with their quantities.

Workflow when a sync halts on drift:

1. Review the drift printed by the halt.
2. Update code/constants/locales if the new shape needs handling.
3. Run `uv run kardscm baseline accept` to promote the stashed observed
   snapshot — exactly the shape you reviewed — and clear it.
4. Commit the baseline update with the related code or data change, then re-run
   the sync.

A from-scratch baseline is created automatically on the first sync when the
baseline file is missing; there is no separate init command.

### New Factions And Card Sets

A new faction halts the sync; a new card set does not. Either way, update these
together:

- `kardscm/web/constants.py`: `FACTIONS`, `SETS` (both keep the order of the
  official collection page; sorting by nation follows it too)
- `kardscm/web/static/icons.svg`: `faction-<name>` and `faction-<name>-on`
  (factions only, see [Web UI](#web-ui))
- `kardscm/constants.py`: `DECK_NATION_TO_DB` (factions only)
- `kardscm/locales/*.toml`: `[factions]` and `[nation_display_names]`, or
  `[sets]`; use the official titles from kards.com
- `kardscm/data/extra_abilities.toml`: a new ship prefix in the `naval` rule, if
  the set brings ships of another navy; other rules tag new cards by themselves
- `kardscm/data/rotation.toml` (sets only, see [Card Rotation](#card-rotation))

`tests/test_constants.py` fails when an accepted baseline contains a faction or
type that the filters, the deck importer, or the maintained locales miss. Card
sets are not part of the baseline, so check those by hand.

### New API Abilities

A new ability value halts the sync. After accepting the baseline, update these
together:

- `kardscm/constants.py`: `KNOWN_ABILITIES`; also `ATTRIBUTE_TO_ABILITY` when the
  API attribute has another name, as `BecomesVeteran` does
- `kardscm/web/constants.py`: `COMBAT_KEYWORDS` or `OTHER_ABILITIES`, and
  `ABILITY_LEVELS` when the ability has levels
- `kardscm/locales/en.toml` and `kardscm/locales/ru.toml`: `[abilities]`

`tests/test_constants.py` fails when a known ability has no filter checkbox.
Existing databases get the new column by themselves.

GraphQL introspection is not assumed to be available. Treat the baseline as a
data-derived contract snapshot.

## Extra Abilities

Extra abilities are the mechanics and synergies that the GraphQL API does not mark
on cards. Rules in `kardscm/data/extra_abilities.toml` find these cards by their
English title and text. The result is stored in the `extra_ability_*` columns.

Relevant files:

```text
kardscm/data/extra_abilities.toml       rules, one section per filter checkbox
kardscm/extra_abilities.py              loads and checks the rules at import
kardscm/storage/extra_ability_flags.py  turns the rules into card flags
```

To add a synergy, add a section to the rules file:

```toml
[abilities.t34]
group = 'synergy'
title = '^T-?34'
text = '\bT-?34'
```

- `group` is `mechanic` or `synergy`: the filter group that shows the checkbox.
  The order of the sections is the order of the checkboxes.
- `title` and `text` are Python regular expressions; one of them is enough. A card
  is tagged when either one matches.
- Matching is case-sensitive, because the game prints card names in capitals:
  `PLAN` is the card, "plan" is the word. Start a pattern with `(?i)` to ignore
  case.
- Write patterns in single quotes. In double quotes, TOML reads `\b` as a
  backspace character.

Then add its name to `[extra_abilities]` in `kardscm/locales/en.toml` and
`kardscm/locales/ru.toml`; other locales fall back to English. No Python change is
needed. Check the result in the web UI: the filter must find the cards you expect
and no others.

Do not rename a key: it is a column name, and the old column stays in existing
databases.

A mistake in the file stops every command with a message that names the section.
The rules are applied in two cases: when the schema initializes after the rules
have changed (every command that opens the database initializes it), and when a
sync applies a non-empty diff. A sync without changes does not apply unchanged
rules again.

## Card Rotation

The API tells which cards never rotate (`permanent_pool`) and which are in reserve
(`reserved`). It does not tell when the other cards leave the active pool, so the
dates are kept by hand in `kardscm/data/rotation.toml`; `kardscm/rotation.py` loads
and checks the file at import.

```toml
[Homefront]
year = 2027
returned = [
    "seaforth_highlanders",
]
```

- The section is the set code from the API. `year` is the release year of the set
  plus two: it leaves with the winter expansion of that year.
- `returned` lists the `cardId`s of older cards that this set brought back from
  reserve. They leave together with it. Keep only IDs here: the repository ships no
  card data.

Update the file with every big expansion:

1. Add a section for the new set. A mini-set needs none: its cards have the set code
   of the expansion before it.
2. Add the returned cards from the announcement on
   [kards.com/news](https://www.kards.com/news) and link it above the section.
   Leave out cards of the permanent pool. A sync lists the same cards under
   "Returned from reserve".
3. After a winter expansion, delete the sections of the sets that have rotated out.

A card that is missing here shows "Date unknown", and so does a date from a past
year. A mistake in the file stops every command with a message that names the
section.

## Locales

Locale files live in `kardscm/locales/*.toml`.

English is the canonical baseline. Other locale files may omit keys; missing
values fall back to English and are surfaced as warnings.

When adding or changing a locale:

1. Use `kardscm/locales/en.toml` as the schema reference.
2. Omit unknown translations instead of setting them to empty strings.
3. Take game terms from the game, not from a dictionary:
   - abilities: the ability line on the card image in that language. Pincer is
     printed only in the card text. Do not use the search on kards.com: its index
     misses some names.
   - sets: the source of the collection page in that language, for example
     `https://www.kards.com/ja/decks/collection`, as
     `"key":"<Set>","title":"..."`. When that title is in English or has a typo,
     use the one from the site menu on the same page. Write titles that the site
     prints in capitals in normal case.
4. Run `uv run pytest tests/test_locales.py -v`. It compares the names with the
   tables of printed and official ones, so update the tables too.
5. If user-facing language behavior changes, update `README.md`.

## Web UI

The web UI is server-rendered FastAPI + Jinja2 + HTMX. There is no JavaScript
build pipeline.

The state of the page lives in the fields of the filter form (`_filters.html`),
including hidden ones for the sorting and the view. `GET /cards` gets the whole
form and answers with the results (`_results.html`: `_card_tile.html` for the
cards, `_table_row.html` for the table) and, out of band, with the result bar and
the summary of the set list. The `HX-Replace-Url` header puts the state into the
page address.

Static files, all directly in `kardscm/web/static/`:

- `ui.js` covers what HTML and HTMX do not: controls outside of the form that
  change its fields, opening and closing the window, and images that do not load.
- `icons.svg` holds all icons as `<symbol>` elements. The icons are our own
  drawings: do not add graphics from KARDS. An icon uses `currentColor`; only the
  `faction-<name>-on` variants, shown when a nation is selected, have colors of
  their own. `tests/web/test_assets.py` fails when a nation, type, or rarity has
  no icon.
- `fonts.css` and the `.woff2` files are Sofia Sans, in Latin and Cyrillic
  subsets, under the license in `OFL.txt`. Other scripts use the system fonts.
- `htmx.min.js` is HTMX 1.9.12.

The page adds a hash of these files to their addresses, so that a browser does
not show a new page with cached old styles. The hash is computed at startup:
restart the server after changing a static file.

A window is a template that extends `_window.html` and is swapped into `#modal`:
the dialog opens when there is content and closes when it is gone. An element
with `data-close` closes the window.

Card images are loaded from kards.com by the browser. Do not store them in the
repository.

Admin mode is intentionally separate from normal user edit mode:

- normal mode edits collection quantities only
- admin mode exposes full-field editing
- admin mode only runs on localhost
- admin mode creates a DB backup before startup
- admin routes are not registered unless `--admin` is passed

The web Sync and Export flows reuse the CLI orchestrators rather than
re-implementing them:

- `commands.fetch_and_compute_diff` performs the read-only fetch + diff
  step. `commands.apply_sync_changes` performs the DB write, and writes
  a report only when it receives `diff_report_path`, which the web flow
  never passes. `commands.sync_collection` (the CLI orchestrator)
  composes both with the typer prompts in between.
- The web `POST /sync/start` route runs `fetch_and_compute_diff` in a
  thread, stashes the result in a per-app `dict[str, SyncSession]`, and
  renders the diff window. `POST /sync/apply/{sync_id}` reuses the
  cached cards via `apply_sync_changes`. Sessions are evicted on apply
  or cancel; abandoned sessions die with the process.
- `GET /export/{fmt}` writes a `NamedTemporaryFile`, calls the existing
  `commands.export_collection` unchanged, and returns a `FileResponse` with a
  `BackgroundTask(os.unlink, ...)` cleanup hook. The CLI export path is
  unchanged.

The Sync and Export flows run their blocking work (`scrape_cards`, DB writes,
file writers) through `asyncio.to_thread` so the event loop stays responsive.
The admin save handler in `kardscm/web/admin.py` does not: it is `async` and
writes to the DB directly on the event loop.

For UI changes, inspect the rendered page in a browser before calling the work
done.

## Release Process

The package version must match in all three files:

```text
pyproject.toml
kardscm/__init__.py
uv.lock
```

Release checklist:

1. Create a release branch from `main`.
2. Update `CHANGELOG.md` with a dated release entry.
3. Bump `version` in `pyproject.toml`.
4. Bump `__version__` in `kardscm/__init__.py`.
5. Run `uv lock` to update the project version in `uv.lock`.
6. Run `make check`.
7. Commit the release prep, including `uv.lock`, and open a pull request to
   `main`.
8. After the merge, tag the merged commit on `main` and push only the tag:

   ```bash
   git switch main
   git pull --ff-only
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

9. Create the GitHub release from the changelog notes.

`make release` runs the checks and prints these steps in short form. It does not
tag or push. Keep the two lists in sync.

## Documentation Maintenance

Documentation is part of the change.

Update docs in the same branch when a change affects any of these:

- user workflow or command behavior -> `README.md`
- setup, architecture, maintainer workflow, release process -> `CONTRIBUTING.md`
- agent workflow or repository rules -> `AGENTS.md` / `CLAUDE.md`
- released behavior -> `CHANGELOG.md`
- Make targets -> `README.md` or `CONTRIBUTING.md`, depending on audience

Do not leave outdated docs for a later cleanup. If a change makes a documented
statement false, update or remove that statement in the same PR.

Avoid standalone docs unless the project grows past what README and
CONTRIBUTING can reasonably hold. Historical implementation plans should not be
kept as active project documentation. Deferred work lives in `docs/backlog/`, one
file per item; an item and its plan are deleted when the work is done.

## Git Hygiene

- Keep commits focused.
- Do not commit local databases, sync reports, Playwright logs, cache folders,
  or personal test data.
- Do not revert unrelated user changes in the working tree.
- Before committing, check `git status --short` and make sure only intended
  files are staged.

Known local-only paths are ignored:

```text
collection.db
.playwright-mcp/
experiments/
test_data/
.venv/
.pytest_cache/
.mypy_cache/
.ruff_cache/
```
