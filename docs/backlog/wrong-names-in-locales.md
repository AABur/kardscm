---
worth: yes
where: kardscm/locales
added: 2026-12-29
---
# ability and set names in other locales differ from the game

Found while reworking the collection filters. The Russian ability names match the
printed cards; the other locales do not. Names printed on the cards that differ
from ours:

| Locale | Printed on the card |
|---|---|
| de | Bond: Bindung, Fury: Schnellfeuer, Intel: Spionage, Mobilize: Mobilisieren |
| fr | Heavy Armor: Blindage, Intel: Renseignement |
| es | Alpine: Alpina, Covert: Encubierta, Mobilize: Movilizar, Salvage: Reutilización |
| it | Ambush: Imboscata, Bond: Legame, Covert: Copertura, Heavy Armor: Armatura Pesante, Intel: Intelligence, Mobilize: Mobilitazione, Salvage: Recupero |
| pt | Salvage: Recuperação |
| pl | Heavy Armor: Ciężki Pancerz, Intel: Wywiad |
| ja, ko, zh, zh-Hant | Intel: 諜報, 정보, 情报, 情報 (ours are in English) |

Not checked on a card image, but the site's search does not find our name:
Smokescreen (de, it), Shock (it), Heavy Armor (pt, ja, ko, zh, zh-Hant).

Pincer has no name in the ten locales other than `en` and `ru`: no card text shows
the official one, and all Pincer cards are in reserve.

The Japanese name of the SISSI synergy is the title of the card itself, but the
texts of the other cards print "SISSI".

Set names are assigned to the wrong sets in `ja`, `ko`, `zh` and `zh-Hant`, and
`Base` or `WorldAtWar` is empty in several locales. The official titles are in the
source of https://www.kards.com/decks/collection as `"key":"<Set>","title":"..."`.

Do not take ability names from the site's search: its index misses some of them,
for example Russian Bond and Shock. The printed card image is the reliable source.
