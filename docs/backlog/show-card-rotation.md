---
worth: yes
added: 2026-12-29
---
# the collection does not show which cards rotate, or when

Since summer 2026 the game rotates whole sets once a year, with the winter expansion. In the client every card
shows either "Core Card, Never Rotates" or "Rotates with [set name] in [year]". kardscm shows neither, so a
player cannot see which cards are safe to craft.

What to add:

- store `permanent_pool` from the card JSON (410 active cards; the API baseline already accepts the key, but
  the value is dropped on sync);
- a filter for permanent-pool cards;
- "never rotates" or "rotates with X in Y" in the card details;
- a badge on cards that are in reserve (requested by the maintainer on 2026-12-31). The game client and the
  official site mark cards outside the active pool with a badge. Here, once **Reserved cards** is checked, they
  look the same as active cards, in the card grid and in the table.

What is known about the dates: a set leaves two years after its release year, and a mini-set leaves with the
expansion before it. `NavalWarfare` and `Homefront` leave at the end of 2027, `OceaniaStorm` and `CallToArms`
at the end of 2028.

Open problem: 89 active cards outside the permanent pool belong to older sets (`Allegiance` 20, `Base` 19,
`Breakthrough` 17, `Legions` 11, `WorldAtWar` 11, `BrothersInArms` 4, `TheatersOfWar` 4, `WinterWar` 3). They
returned from reserve and rotate with the expansion that brought them back. The API does not say which one
that was, so show "date unknown" or curate the list from the patch notes.

In the client the permanent pool is one option of the pool filter (Active, Reserved, Both, Permanent Pool,
Draft Pool). If the reserved toggle is reworked into such a selector first, only the data and the card details
remain here.

Sources: https://www.kards.com/news/new-rotation-system-dev-blog-2026, the "Reserve Pool" article on
support.kards.com. Counts are from the live API on 2026-12-27.
