# Coverage

`g20.json` records, for each G20 member, which official documents were read on the date in `checked_on`, how much of each was read in the original, and whether a card came of it.

- `members`: one line per member with its cards and what was read.
- `cells`: channel and economy pairs that were looked at and have no card of their own. `calm` means the source says the risk is low or policy is easing. `watch` means the source names a weak point and the note says why there is no card. `unread` means no official source could be read.

- `rules`: channel and region pairs that the selection criteria do not open cards for (today: single companies outside the United States). They are shown apart from pairs that were read.

A pair that appears in none of these and on no card was not looked at. This file is a record of reading, not a list of risks: events that were considered for a card and left out are in `selection/criteria.json` under `left_out`.

The weekday event check updates this file when it reads a member again.
