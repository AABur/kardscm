# KARDS Collection Manager

[![CI](https://github.com/AABur/kardscm/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/AABur/kardscm/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

`kardscm` is a local collection and deck manager for
[KARDS](https://www.kards.com/).

It syncs the official card set into a local SQLite database, lets you keep
your owned card quantities up to date, saves decks from KARDS client TXT files,
and exports collection or deck data to XLSX or JSON.

The tool is local-first:

- no account
- no hosted service
- no PyPI package
- database stored as `collection.db` in the working directory

## Disclaimer

`kardscm` is an **unofficial fan tool**, not affiliated with or endorsed by
1939 Games ehf. KARDS and all related card names, art, and trademarks are the
property of 1939 Games ehf.

The tool is intended for **personal, non-commercial use**. Users are
responsible for complying with the
[KARDS Terms of Use](https://www.kards.com/terms-of-use).

This repository ships no card data, card art, or pre-built database. The local
SQLite collection is built on the user's own machine.

## What It Does

- Syncs the full KARDS card set, including reserved and spawnable cards.
- Preserves user-managed card quantities across syncs.
- Shows card-set changes before applying them: new cards, changed cards
  (title, categories, stats, abilities, text, permanent pool), reserve
  transitions, and removed cards.
- Exports the collection to XLSX or JSON.
- Updates card quantities from an edited XLSX export.
- Adds decks from KARDS client TXT files; replaces, deletes, and exports saved
  decks.
- Provides a local browser UI: filters laid out as on the official site, card
  images or a table, and quantity editing.
- Provides an admin-only local mode for full card-field correction with an
  automatic database backup.
- Tracks API contract drift against a committed baseline.
- Shows which cards never rotate and when the others leave the active pool.
- Tags card mechanics and synergies that the official GraphQL API does not mark,
  such as Destruction, Navy, or T-34.

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)

## Installation

`kardscm` is distributed only from GitHub. It is not published to PyPI.

To install the `kardscm` command directly from GitHub:

```bash
uv tool install git+https://github.com/AABur/kardscm.git
```

If uv warns that its tool directory is not on your `PATH`, run
`uv tool update-shell` and open a new terminal.

To work from a clone:

```bash
git clone https://github.com/AABur/kardscm.git
cd kardscm
make sync
source .venv/bin/activate
```

`make sync` installs the `kardscm` command only into the clone's `.venv`, so
activate it in every new terminal. Without activation the shell answers
`command not found: kardscm`; you can put `uv run` in front of the command
instead, for example `uv run kardscm web`.

Check the installed version with `kardscm --version` (short: `-v`).

## Quick Start

After `uv tool install`, or in a clone with `.venv` active:

```bash
# 1. Sync the card set into collection.db.
kardscm sync

# 2. Open the local browser UI and edit quantities.
kardscm web

# 3. Export your collection.
kardscm export -f xlsx -o cards.xlsx

# 4. Add a deck exported from the KARDS client.
kardscm deck add my-deck.txt

# 5. Export a saved deck.
kardscm deck export -f xlsx -o deck.xlsx
```

In a clone without activation, the same commands need the `uv run` prefix:

```bash
uv run kardscm sync
uv run kardscm web
```

This applies to every `kardscm` example below.

## Language

Use the global `--lang` (short: `-l`) flag before the subcommand:

```bash
kardscm --lang ru sync
kardscm -l de export -f xlsx -o cards.xlsx
kardscm --lang zh-Hant web
```

Supported codes: `en`, `ru`, `de`, `fr`, `it`, `es`, `pt`, `pl`, `ja`, `ko`,
`zh`, `zh-Hant`.

English and Russian are maintained. Other locale files may be partial; missing
translation keys fall back to English and are reported in the CLI or web UI.

## Sync

```bash
kardscm sync
kardscm sync --diff-only
kardscm sync --yes
kardscm sync --diff-report ./sync-report.md
```

`sync` fetches the official card set, compares it with the local database, and
shows a diff before writing changes. Any rejected prompt aborts the sync and
leaves the database unchanged.

When a removed card is part of a saved deck, the diff names the deck. Applying
the change also removes the card from that deck.

`--diff-only` prints the diff without modifying the database. `--yes`
(short: `-y`) auto-approves every category for scripted runs.

The diff is shown on screen and no file is written. Pass `--diff-report PATH`
to also save it as Markdown — useful for scripted runs where nobody is
watching the terminal. The file is not written when there are no changes or when
you reject a prompt.

If the KARDS API cannot be reached, or fails partway through the download, the
sync stops with a message and the database stays unchanged. An incomplete card
set is never compared with your collection.

Sync also checks the live GraphQL response *shape* against the committed
baseline `kardscm/data/api_baseline.json`. A genuine contract change — a field
added or removed, a field becoming sparse, a `faction`/`type`/`rarity`/ability
value added or removed, or a sharp drop in card count — **halts the sync** and
prints what changed. Normal content growth (new card sets, more cards, new
veteran versions) is not a contract change and never blocks. The observed shape
is stored in the database, so after reviewing a halt you can run
`kardscm baseline accept` to adopt exactly the shape you reviewed, then sync
again.

## Collection Export And Update

```bash
kardscm export -f xlsx -o cards.xlsx
kardscm export -f json -o cards.json
```

The XLSX export contains the whole collection in twelve columns: Nation, Name,
Type, Rarity, Abilities, Extra abilities, Set, Quantity, Credits, Cost, Attack,
Defense. The values are localized to the active `--lang`.

The JSON export is a raw API-shape dump intended for downstream LLM use. It
keeps raw API codes for faction/type/rarity/set, emits `title`/`text` as their
stored locale objects, lists `attributes` and `extra_abilities` as arrays of
raw keys, and adds the player's per-card `quantity`. It is **not** localized
and is unaffected by `--lang`. The `veteran` attribute stands for
`BecomesVeteran:<cardId>` in the API: the unit upgrades into a veteran version.
Known limitation: attributes the API exposes but this tool does not recognize
(for example `VeteranOf`) are dropped during normalization and therefore never
appear in the JSON. `permanent_pool` is 1 for cards that never rotate and 0 for
the others; it is `null` until the first sync after updating from version 0.10.0
or older.

To update quantities from an edited spreadsheet:

```bash
kardscm update -i cards.xlsx
```

Only quantities are updated. Cards are matched by faction and title in the
active language. Cards that only appear during a match (spawned cards and
veteran versions) are skipped: they cannot be owned, and some share a title with
an ordinary card. Keep the Set column in the spreadsheet: without it, the rows
of these cards cannot be recognized and can overwrite the quantity of an
ordinary card with the same name. Whitespace differences such as NBSP and double
spaces are normalized.

## Web UI

```bash
kardscm web
kardscm web --port 9000        # short: -p
kardscm web --no-browser
kardscm web --host 0.0.0.0     # listen on all network interfaces
kardscm --lang ru web
```

Run `kardscm sync` once before the first start: the web UI does not start
without a database that contains cards.

The web UI runs locally at `127.0.0.1:8765` by default. It provides collection
browsing, sorting, filters, card details, quantity editing, and full
**Sync** and **Export** flows. Decks, quantity updates from a spreadsheet, and
`kardscm baseline accept` are available only on the command line.

`--host` changes the address the server binds to. The web UI has no login:
anyone who can reach that address can edit quantities and run a sync. Admin mode
accepts only localhost.

### Cards And Table

The page opens with card images, the cheapest cards first. A badge on a card
shows how many copies you own. **Table** lists the same cards with their text,
stats, abilities, and quantity; click a column header to sort by it. A narrow
window leaves out some of the columns. Click a card in either view to see it
large with all its properties.

Your browser loads the card images from kards.com, in the language of the UI.
Without a connection the page shows card names instead, and everything else keeps
working.

The bar above the cards stays on screen while you scroll. It shows how many cards
are found and lists the active filters: click one to remove it, or **Reset all**
to clear the filters and the search. Your sorting, view, and checkboxes such as
**Only my cards** stay as they are.

Filters, search, sorting, and view are kept in the page address, so reloading the
page does not reset them, and you can bookmark a selection.

### Filters

The filters are placed as on the [official collection
page](https://www.kards.com/decks/collection); the ones that only `kardscm` has
are in the darker area below them. On a narrow screen that area is folded behind
**More filters**. Nations, types, and rarities are icons: point at one to see its
name. The rarity icon shows how many copies of a card fit into a deck, from four
for Standard to one for Elite.

Several boxes checked in one group find cards that match any of them; boxes in
different groups narrow the result. The groups below the standard filters:

- **Combat Keywords**: Blitz, Guard, Smokescreen, Heavy Armor, Shock, Ambush,
  Fury.
- **Other abilities**: Bond, Veteran, Intel, Mobilize, Alpine, Covert, Salvage,
  Pincer.
- **Mechanics**: Destruction, Convert, Navy, Develop, Forecast.
- **Synergies**: cards that work with a certain card or family, for example
  Spitfire, SISSI, or T-34.

So **Blitz** and **Guard** together find cards that have either one, while
**Blitz** and **T-34** find the T-34 synergy cards that have Blitz. Heavy Armor
and Intel have one box for all levels. The **7+** credits box finds every card
that costs 7 or more.

Mechanics and synergies are not marked in the API, so `kardscm` finds these cards
by their English title and text.

The search box looks in card names and texts. From three characters on, it also
finds cards by the start of an ability, mechanic, or synergy name in the active
language.

After updating from version 0.9.0 or older, run `kardscm sync` once: **Veteran**
and **Pincer** find no cards until then. All cards with Pincer, Covert, or Salvage
are in the game's reserve pool at the moment, so check **Reserved cards** to see
them.

Filtering by nation includes that nation's **exile** cards by default — cards
that belong to another nation but can be played in its decks (for example the
Polish *T-34 76 PL* under Soviet), the way the game client shows them. Uncheck
**Exile cards with the nation** to see only a nation's own cards. The checkbox
has no effect when no nation is selected, since every card is already listed
under its own nation.

Cards that only appear during a match are hidden by default: spawned cards and
the **veteran** versions that units upgrade into. Neither can be owned. Check
**Spawnable cards** to look them up.

Cards in the game's reserve pool are hidden by default too. Check **Reserved
cards** to show them. They are marked with a crossed-out shield, on the card image
and next to the name in the table.

**Only cards that never rotate** leaves the cards of the permanent pool: they
always stay in the active pool, so they are safe to craft.

### Card Rotation

Once a year, with the winter expansion, the game moves the card sets released two
years earlier to the reserve pool. The **Rotation** line in the card details tells
what happens to the card:

- **Never rotates**: the card is in the permanent pool.
- **Rotates with Homefront in 2027**: the card leaves the active pool together with
  this set. A card that returned from reserve leaves with the set that brought it
  back, not with its own.
- **Reserved**: the card is in the reserve pool now.
- **Date unknown**: the card has returned from reserve, but this version of
  `kardscm` does not know with which set, or the set is newer than this version.

The line is missing for cards that only appear during a match.

After updating from version 0.10.0 or older, run `kardscm sync` once: until then
active cards have the date unknown, and the filter finds nothing. The sync reports
about 410 changed cards, the whole permanent pool. This happens only once.

### Editing Quantities

Click **Edit** to change quantities: the page switches to the table, where the
last column becomes editable. Every change is saved at once; click **Edit** again
to review all changes and keep or undo them. The server limits a quantity by
rarity:

- Standard: 4
- Limited: 3
- Special: 2
- Elite: 1

### Sync And Export

Click **Sync** to pull the latest cards from the website. The flow is
two-phase:

1. Confirm the action in the window — the server runs the same fetch +
   diff the CLI does, with a spinner while the request is in flight.
2. Review the categorized diff (new / changed / reserve transitions /
   removed) and either **Apply changes** or **Cancel**. Cancel leaves
   the database untouched; apply persists everything in one shot. When
   the API and the local database already match, the window shows
   a single "no changes" notice and only the `last_sync` and `language`
   metadata is updated.

Click **Export** to download the whole collection. Pick **Excel
(.xlsx)** or **JSON** — the browser receives the file directly, and no
copy stays on the server. The current filters and sorting are ignored: the
exported content matches `kardscm export -f <fmt>` exactly. The XLSX has twelve
columns localized to the active language, while the JSON is a raw API-shape dump
(raw codes, locale objects, ability arrays, plus quantity) that ignores `--lang`.

## Admin Mode

```bash
kardscm web --admin            # short: -A
kardscm --lang ru web --admin
```

Admin mode is for trusted local correction of collection data. It exposes editable
card stats, categories, ability flags, extra-ability flags, reserved state,
permanent pool, and localized title/text for the active locale. Click a card in either view to open
the edit form.

Admin mode:

- only starts on localhost: any `--host` other than `127.0.0.1`, `localhost`,
  or `::1` is rejected
- creates a timestamped database backup before startup
- shows the backup path in a red banner
- does not register admin routes unless `--admin` is passed

Manual edits are not permanent, except card quantities. When you apply sync
changes, every card gets its stats, categories, abilities, reserved state,
permanent pool, title, and text from the API again. The sync diff lists the edits it is about to
overwrite, but not a title or text edited in another language than the one you
sync with.

Extra-ability flags (mechanics and synergies) do not come from the API. Every flag
is set again from the bundled rules (`kardscm/data/extra_abilities.toml`) in two
cases:

- when you apply sync changes; the sync diff does not show the reset
- when the rules themselves have changed, for example after updating `kardscm`;
  the reset happens the next time a command opens the database

## Decks

```bash
kardscm deck add deck.txt
kardscm deck add *.txt
kardscm deck add deck.txt -u
kardscm deck add deck.txt -r
kardscm deck delete
kardscm deck export -f xlsx -o deck.xlsx
kardscm deck export -f json -o deck.json
```

`deck add` is the only way to import a deck. It looks up cards by faction, falls
back to exile links when needed, checks collection quantities, and can update
or replace existing data:

- `--update` / `-u`: raise collection quantities to the deck's counts
- `--replace` / `-r`: overwrite an existing saved deck with the same name

Card names are matched in the active language. If the deck file has card names in
another language than English, pass that language:

```bash
kardscm --lang ru deck add deck.txt
```

`deck add` only reports a quantity shortfall when the deck needs more copies
than the collection records — a deck using fewer copies than you own is fine.
Quantities are capped per rarity exactly as in the game.

`deck export` asks which saved deck to export. With `-f xlsx`, an existing
workbook such as `cards.xlsx` keeps its sheets and gets the deck as a new one.

## Deck File Format

KARDS client TXT decks look like this:

```text
My Deck Name
Major power: soviet
Ally: germany
HQ: some_hq_name

soviet:
4x (1K) Card Name One
2x (3K) Card Name Two

germany:
3x (2K) Card Name Three

%%DECKCODE...
```

Rules:

- first non-empty line is the deck name
- `Major power:` is required
- `Ally:` and `HQ:` are optional
- nation sections use `nation:` headers
- card rows use `<qty>x (<cost>K) <name>`
- the `%%` deck-code line is optional

## API Baseline

The committed baseline at `kardscm/data/api_baseline.json` is the contract that
sync drift is checked against. A contract change halts the sync and prints what
changed; the observed shape is stored in the database. After reviewing the drift
and updating any constants or translations, promote the reviewed shape:

```bash
kardscm baseline accept
```

`baseline accept` promotes the shape from the last halted sync — exactly what
you reviewed, not whatever the API happens to serve at accept time — and then
clears it. A from-scratch baseline is created automatically on the first sync
when none exists.

## Output Files

- `collection.db`: local SQLite database
- `collection.db.bak*`: local backups
- sync report: the path you pass with `--diff-report`
- export files: whatever path you pass with `-o`

Generated local data is intentionally not part of the repository.

## Development

Developer setup, architecture, release process, and maintainer workflows are in
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## License

MIT.

The MIT license covers the source code of `kardscm` itself. It does not grant
any rights over KARDS game content, card data, or trademarks; see the
[Disclaimer](#disclaimer) section above.
