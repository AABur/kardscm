---
worth: yes
added: 2026-12-31
---
# typing owned quantities by hand is too tedious

The maintainer wants quantities to be filled semi-automatically, for example from the decks they have built,
instead of typing them card by card in the web UI. In the maintainer's database only 6 of 1745 cards have a
quantity, so most of the collection was never entered.

What exists: `kardscm deck add --update` raises quantities to the counts of a deck exported from the game
(`CONTEXT.md` treats a deck as evidence of ownership), and `kardscm update` reads them from a file. Both are CLI
only, one deck file at a time or a hand-made list.

To decide before the work:

- where it lives: a deck upload in the web UI, several files at once, or deck codes copied from the client;
- a deck proves only a minimum. A card used in no deck stays at 0, and a deck with two copies does not say that
  there are no more, so the result needs a review step and some manual correction.
