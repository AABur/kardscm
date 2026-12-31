---
worth: yes
where: kardscm/web/templates/, kardscm/web/static/main.css
added: 2026-12-31
---
# the web UI is hard to search and shows no cards

The page exists to find cards. Today the filters fill half of the screen, the table is wider than the window, and no
card image is visible until a row is clicked. Measured on 2026-12-31 in a 1440x900 window with Russian names: the
filter panel is 418 px high, the table starts at 498 px and needs 1820 px of width.

# Design

Status: the maintainer approved the look on 2026-12-31 in a clickable mockup with real cards. This text awaits approval.
The mockup stays outside the repository, because it contains card data.

## Goal

- Filters and search come first: see all of them at once, see what is switched on, reset with one click.
- Show the results as cards, with a table one click away.
- Give the tool its own look that fits the cards.

Not a goal: a faster way to enter quantities. The maintainer wants that later, semi-automatically from decks.

## Decided by the maintainer

- The filters are placed as on https://www.kards.com/decks/collection. The filters that only kardscm has go below them.
- Colors, type, card grid and table as in the mockup.

## Approaches

1. **Panel on top, as on the official site (chosen).** Familiar to a player; costs height, so the panel is compact.
2. **Column on the left.** Filters stay next to the results, but take about 280 px of width.
3. **Drop-down buttons on top.** Most room for cards, but every group is hidden behind a click.
4. **One smart search box** that turns words into filters. Fastest with a keyboard, needs the most new logic. Can still
   be added later.

## Filter panel

| Row | Groups |
|---|---|
| 1 | Nations, Kredits, Other (generated cards, reserved cards) |
| 2 | Types, Rarity, Set, Search |
| 3, darker | Combat Keywords, Other abilities |
| 4, darker | Mechanics, Synergies |
| 5, darker | Exile cards, only my cards |

- Nations use the order of the site: Germany, Britain, Soviet, USA, Japan, France, Italy, Poland, Finland, Anzac,
  Neutral. The table and the "by nation" sorting use the same order.
- Nations, types and rarities are icons with a tooltip and an accessible name. Rarity is drawn as the number of copies
  a player may own: 4, 3, 2, 1.
- Set is a drop-down with checkboxes; several sets can be selected.
- "Other" sits next to Kredits and not in its own row, unlike on the site. This saves a row.
- Filter logic does not change.
- The groups with abilities, mechanics and synergies are drawn from `facets.ability_groups`, never from a list in a
  template. A new synergy still takes only a section in `extra_abilities.toml` and names in `en.toml` and `ru.toml`.
- Below 760 px of width, rows 3 to 5 fold into one "more filters" button.

## Result bar

One line under the panel that stays on screen while scrolling: the number of cards found, one button per active filter
that removes it, "reset all", sorting, and the cards/table switch. Scrolled down, it also has a link back to the filters.

- "Reset all" clears the filters and the search text. It leaves the four toggles, the sorting and the view as they are.
- An empty result says which way out there is and repeats the reset button.
- Default sorting is by kredits, then by name.

## Cards and table

- **Cards (default).** Six in a row at 1440 px, two on a phone. A badge shows the owned quantity when it is above zero.
- **Table.** Thumbnail, kredits, name with the card text under it, type, attack, defense, operation cost, abilities,
  nation, rarity, set, quantity. Both ability columns become one. Column headers still sort. No sideways scrolling at
  1440 px.
- **Card window.** The large image on the left; text and properties on the right.
- Images come from kards.com, as the card window does today, and load only when they scroll into view. The path gets the
  language of the UI; if that image is missing, the stored one is used. Without a connection the tile shows the card
  name, and the table keeps working.
- The XLSX and JSON exports do not change. The web table no longer has the same columns as the XLSX.

## Editing

- Quantities are edited in the table, as today. The Edit button switches to the table view.
- In admin mode a click on a card opens the edit form in both views. The red banner stays.
- The "saved automatically" hint is shown only while editing.

## State in the address

Filters, search, sorting and view are kept in the page address. Reloading and switching Edit no longer reset them. Today
Edit drops every filter: 32 Polish cards turn into 900. This is a bug of its own and is fixed first, in a separate pull
request. The address is replaced, not added to the browser history, so that typing in the search box does not fill it.

## Look

| Name | Value | Use |
|---|---|---|
| Drab | `#555c49` | page |
| Deep drab | `#3b4133` | filter panel, table |
| Well | `#2d3227` | own filters, inputs |
| Ink | `#1c1f18` | text on card stock, kredits tiles |
| Paint | `#eeebda` | text and idle icons |
| Card stock | `#cdc8ae` | everything that is switched on, windows |
| Kredits orange | `#e79a2b` | kredits only, as on the cards |

- Olive drab paint for the page; whatever is switched on turns into card stock. A nation icon is a one-color stencil
  until it is selected, then it gets its colors.
- Type: Sofia Sans Semi Condensed for text, Sofia Sans Extra Condensed 800 for the title, counters and stats. Both have
  Latin and Cyrillic, use the OFL license, and are stored in `static/` (about 120 KB) with the license text. Japanese,
  Korean and Chinese use the system fonts.
- All windows (sync, export, save, card, admin form) share one frame and three kinds of buttons: main, plain, dangerous.
- Keyboard focus is always visible. Esc closes a window.

## Constraints

- Icons are our own drawings. The repository must not contain KARDS graphics.
- Germany is the plain straight-armed cross, Finland the flag cross, as neutral as on the official site.
- No JavaScript build. One small script file for removing filters, "reset all" and closing the drop-down and windows.
- New interface texts go into all 12 locales; a missing one would show the English fallback warning. The search
  hint says in every language that it also looks in texts and ability names. Names of the
  standard filters come from the official page in each language.

## Order of work

1. `fix/keep-filters-in-url`: state in the address. Separate pull request.
2. `feat/web-redesign`, one commit per step: fonts, colors and icons; filter panel; result bar and cards; table; windows
   and admin form; docs.

## Tests and docs

- Tests first: state in the address, the two views, active filters in the result bar, the Edit button and the admin save
  in both views, image path per language, all icons present for every nation, type and rarity, texts in all locales.
- Existing checks for `id="filters"`, `id="counter"`, `id="modal"` and `id="card-row-<cardId>"` keep working.
- Final check in a browser on a copy of the database: 1440x900 and 390x844; Russian, German and Japanese; edit and admin
  mode; no connection to kards.com. At 1440x900 in Russian the cards start above 460 px and nothing scrolls sideways.
- Docs: README (web UI, table columns compared with XLSX, images loaded from kards.com), CONTRIBUTING (icons, fonts,
  script file), CHANGELOG. This file is deleted in the change that completes the work.

## Not included

- Faster quantity entry, set rotation (`show-card-rotation.md`), the smart search box, card counts next to filters.
