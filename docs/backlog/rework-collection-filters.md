---
worth: yes
where: kardscm/web/templates/_filters.html
added: 2026-12-29
---
# collection filters lag behind the game and the official site

The web UI filters were modelled on https://www.kards.com/decks/collection; the game client has roughly the same
ones. Both have moved on since. The ability checkboxes come from a very old version of the game, and their grouping
was invented for kardscm. This file holds the design first, then the findings behind it. Counts are active cards
(900, without reserve and spawnable) from the live API on 2026-12-29 unless stated otherwise.

# Design

Status: approved by the maintainer on 2026-12-29.

## Goal

- Group the ability filters the way the game groups them today.
- Let the maintainer add a card synergy while playing, without touching Python code.
- Bring kredits, set order, type order and Russian names in line with the official site.

## Decided by the maintainer

- Abilities and synergies stay as checkboxes, not only as search.
- Several selected abilities in one group are combined with OR; different groups are combined with AND, like nation
  and type.
- The 7+ kredits checkbox selects every card that costs 7 or more.
- Pincer and Veteran come from the API, not from a manual list.
- Covert, Salvage and Pincer are always shown, although all their cards are in reserve today.
- The Navy filter keeps its Russian name "Морская".
- Synergies are defined by rules, and all eight listed below ship in the first version.
- Set rotation, including the permanent pool, stays in `show-card-rotation.md`.

## Approaches

1. **Rules in a file, result stored in the database (chosen).** `extra_abilities.toml` holds rules instead of card
   lists; the existing startup and sync steps turn them into `extra_ability_*` flags. The table, the exports and the
   admin form keep working. A manual change of such a flag in admin mode is lost on the next sync, as it is today.
2. **Same rules, matched on every request.** Nothing is stored, but the table column and the exports need rework, and
   the admin checkboxes have to go.
3. **Keep the card lists and add T-34 by hand.** Rejected: every expansion would need manual work.

## Filter groups

Checkboxes appear in this order. One checkbox covers all levels of Heavy Armor, and one all levels of Intel; the card
table still shows the exact level.

| Group | Checkboxes | Source |
|---|---|---|
| Combat Keywords | Blitz, Guard, Smokescreen, Heavy Armor, Shock, Ambush, Fury | API attributes; the official group of seven |
| Other abilities | Bond, Veteran, Intel, Mobilize, Alpine, Covert, Salvage, Pincer | API attributes |
| Mechanics | Destruction, Convert, Navy, Develop, Forecast | rules |
| Synergies | BLAST / PLAN / PRODUCTION, Spitfire, Light Infantry, SISSI, Routed Troops, Resistance, T-34, Legions | rules |

OR inside a group, AND between groups: Blitz + T-34 shows the T-34 synergy cards that have Blitz.

## Rules

Each section of `kardscm/data/extra_abilities.toml` has a `group` (`mechanic` or `synergy`) and at least one of `title`
and `text`. Both are Python regular expressions matched against the English title and text. A card is tagged when
either one matches. The order of sections is the order of checkboxes.

| Key | title | text | Active cards |
|---|---|---|---|
| `destruction` | | `\bDestruction:` | 42 |
| `convert` | | `\bConvert` | 26 |
| `naval` | `^(HMS\|HMAS\|USS\|KM\|IJN\|RM\|ORP\|U-\d+)\b` | | 24 |
| `develop` | | `\bDevelop` | 12 |
| `forecast` | | `\bForecast` | 11 |
| `support_orders` | `^(BLAST\|PLAN\|PRODUCTION)$` | `\b(BLAST\|PLAN\|PRODUCTION)S?\b` | 18 |
| `spitfire` | `(?i)\b(spitfire\|seafire)` | `(?i)\bspitfire` | 14 |
| `light_infantry` | `^LIGHT INFANTRY$` | `\bLIGHT INFANTRY\b` | 12 |
| `sissi` | `\bSISSI\b` | `\bSISSI\b` | 9 |
| `routed_troops` | `^ROUTED TROOPS$` | `\bROUTED TROOPS\b` | 8 |
| `resistance` | `^RESISTANCE$` | `\bRESISTANCE\b` | 7 |
| `t34` | `^T-?34` | `\bT-?34` | 5 |
| `legions` | `^LEGIONS$` | `\bLEGIONS\b` | 3 |

(`\|` is Markdown escaping; the file has a plain `|`.)

- Matching is case-sensitive, because the game prints card names in capitals: `PLAN` the card, "plan" the word. A rule
  opts out with `(?i)`.
- 18 card texts contain a literal backslash sequence `\r\n` instead of a line break. Convert it to a line break before
  matching, otherwise `\b` misses cards such as 40 ROYAL MARINE.
- `can_create` from the API is not needed: it adds no active card that the text rule misses.
- Keys become column names, so they must match `[a-z][a-z0-9_]*`. A bad key, a bad regular expression, an unknown group
  or a section without `title` and `text` stops the start with a message that names the section.
- The list of keys comes from this file and replaces the hard-coded `KNOWN_EXTRA_ABILITIES` tuple. Adding a synergy
  means a section here and a name in `en.toml` (and `ru.toml`); other locales fall back to English.

Compared with today's card lists, SISSI and Resistance keep every active card. Legions loses 5th LEGIONS REGIMENT, which
only has the word in its title. Destruction loses six cards that mention destruction but have no such trigger.

Navy is not printed on the cards, so the rule follows the official wording: named ships with these prefixes. SEMPER FI,
22nd MARINES and 40 ROYAL MARINE are not tagged: their texts treat Navy as something they give or gain later.

## API abilities

- Add `pincer` and `veteran` to `KNOWN_ABILITIES`. Veteran comes from the `BecomesVeteran:<cardId>` attribute.
- Existing databases get the two columns through `ALTER TABLE`, like the extra-ability columns. The database is not
  rebuilt and quantities stay. The flags are filled by the next sync, which reports those cards as changed once.
- Pincer drops two cards from the manual list that the API does not mark: `91st_astrakhan` and `protect_the_pocket`.
- The old `extra_ability_pincer` column stays in existing databases, unused.

## Other filters

- Kredits: 0 to 6, then 7+, as on the site. 7+ means every card that costs 7 or more, with no upper limit (52 cards,
  including the two that cost 12). It combines with the other cost checkboxes by OR.
- Sets, as on the site: Base, Call to Arms, Oceania Storm, Homefront, Naval Warfare, Blood and Iron, Covert Ops, Winter
  War, Brothers in Arms, Theaters of War, World at War, Legions, Breakthrough, Allegiance. `Special` and
  `OnlySpawnable` leave the filter, because the spawnable toggle covers them. The admin form keeps all sets.
- Types: infantry, artillery, tank, bomber, fighter, order, countermeasure.
- Russian names: Ограниченная, Особая, Тыловой фронт, Мир в войне.
- Search box: also finds cards by the start of an ability, mechanic or synergy name in the active language, from three
  characters. The maintainer has no preference here yet and will judge the result, so keep it easy to remove.

## Exports

The columns stay the same. The "Extra abilities" column and the JSON `extra_abilities` array get the new keys. `pincer`
moves to the JSON `attributes` array, and `veteran` is added there.

## Names

New names go into all 12 locales, taken from the official card texts and card titles in each language. The group titles
"Other abilities", "Mechanics" and "Synergies" are our own wording.

## Tests and docs

- Tests first: rule loading and validation, matching with the literal `\r\n`, column migration on an old database, the
  `BecomesVeteran` mapping, group combination, 7+, set and type order, search by ability name.
- Final check: `make check`, then the filter page in a browser on a copy of the database after a real sync, comparing
  the counts with the tables above.
- Docs: README (filters), CONTRIBUTING ("Extra Abilities" section), AGENTS.md (ability key rule), CHANGELOG.

## Not included

- Permanent pool and rotation dates: `show-card-rotation.md`.
- Wrong names in other locales (below): move them to their own backlog item before this file is deleted.
- Card counts next to the checkboxes.

# Findings

## Site compared with kardscm

| Filter | Official site | kardscm |
|---|---|---|
| Abilities | No checkboxes. The search box finds them by name (its hint is "Guard") | Checkboxes; the search box ignores abilities |
| Search "Охрана" (ru, Guard) | 85 cards | 1 card |
| Search "Засада" (ru, Ambush) | 25 cards | 1 card |
| Search "Изгнание" (ru, Exile) | 8 cards | 2 cards |
| Kredits | 0-6 and 7+ | 0-10; two cards that cost 12 cannot be selected |
| Permanent pool | "Only permanent pool cards", 410 cards | Missing |
| Sets | Base first, then newest to oldest; no service sets | Oldest to newest, plus `Special` and `OnlySpawnable` |
| Set selection | One set at a time | Several (better, keep) |
| Type order | Infantry, Artillery, Tank, Bomber, Fighter, Order, Countermeasure | Infantry, Tank, Artillery, Fighter, Bomber, Order, Countermeasure |
| Rarity names (ru) | Ограниченная, Особая | Лимитированная, Специальная |
| Set names (ru) | Тыловой фронт, Мир в войне | Тыл, Мировая война |

The client has a single choice where the site has two checkboxes: Active, Reserved, Both, Permanent Pool, Draft
Pool. The draft pool is not an API parameter: https://www.kards.com/decks/draft lists the cards added to and
removed from the standard pool.

## Problems in the current ability filters

- `naval` always returns 0 cards, because the seed list was never filled. The official rule is that named ships
  (HMS, USS, KM, IJN, RM, ORP, U-boats) have the Navy subtype. 24 active cards match by title, including HMAS
  WARRAMUNGA, which the 2025 article does not cover. The article also points to Semper Fi, 22nd Marines and
  40 Royal Marine as special cases; check them on the card images.
- `covert`, `salvage`, `pincer` and `heavyArmor3` return 0 active cards. All of those cards are in reserve.
- The extra abilities are really a text search. `destruction` finds 48 cards, but only 42 have the trigger
  themselves. `legions`, `sissi` and `resistance` match card names, not abilities.
- `pincer` is now in the API attributes (15 of the 17 seeded cards), so the manual list is mostly redundant.

## Wrong names in other locales

Could be a separate change. The Russian ability names match the printed cards. Names printed on the cards that
differ from ours:

| Locale | Printed on the card |
|---|---|
| de | Bond: Bindung, Fury: Schnellfeuer, Intel: Spionage, Mobilize: Mobilisieren |
| fr | Heavy Armor: Blindage, Intel: Renseignement |
| es | Alpine: Alpina, Covert: Encubierta, Mobilize: Movilizar, Salvage: Reutilización |
| it | Ambush: Imboscata, Bond: Legame, Covert: Copertura, Heavy Armor: Armatura Pesante, Intel: Intelligence, Mobilize: Mobilitazione, Salvage: Recupero |
| pt | Salvage: Recuperação |
| pl | Heavy Armor: Ciężki Pancerz, Intel: Wywiad |
| ja, ko, zh, zh-Hant | Intel: 諜報, 정보, 情报, 情報 (ours are in English) |

Not checked on a card image, but the site's search does not find our name: Smokescreen (de, it), Shock (it),
Heavy Armor (pt, ja, ko, zh, zh-Hant).

Set names are assigned to the wrong sets in `ja`, `ko`, `zh` and `zh-Hant`, and `Base` or `WorldAtWar` is empty in
several locales. The official titles are in the collection page source as `"key":"<Set>","title":"..."`.

Do not take ability names from the site's search: its index misses some of them, for example Russian Bond and
Shock. The printed card image is the reliable source.

## Sources

- https://www.kards.com/decks/collection
- https://www.kards.com/news/homefront-combat-keywords
- https://www.kards.com/news/naval-warfare-navy-subtype
- https://www.kards.com/news/call-to-arms-muster-and-advance
- https://www.kards.com/news/oceania-storm-overview-and-patch-notes (pool filter in the client)
