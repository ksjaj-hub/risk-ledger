# Residual risk index

One number for how much unresolved event risk is on AFMX's open cards.

**Read the limits first.** This is a sum of AFMX's own judgment. It is not a measurement of the market, it is not a
forecast of prices, and its relation to prices has not been tested. It is published because the cards already carry
odds that are scored in public, and a reader should be able to see what those odds add up to.

## Formula (version 1, fixed on 2026-11-28)

For every card that is not resolved or withdrawn:

- **stage** = 1 - p_resolved + p_worsened, from the card's newest forecast. This is the expected stage at the forecast's
  deadline when resolved counts 0, still open 1 and worsened 2. A card already marked worsened counts 2; a card with no
  forecast counts 1.
- **reach** = 1 if the card is marked market-wide in `aids/reading.json`, otherwise the number of sectors it names
  divided by 11.

**Index = sum of reach x stage.** The unit is "market-wide open risks": 5 reads as five risks that each touch the whole
market and are expected to stay open. There is no 0 to 100 scale and there are no bands, because there is no history to
set them from.

`preregistration.json` holds the full wording. It was committed before the index was computed for the first time and
is not edited (the append-only guard checks this). A different formula is version 2 in a new file.

## Limits

- Every input is AFMX's judgment. The index moves only when AFMX edits a card.
- 12 cards. Three market-wide cards carry more than half of the index.
- The number of cards is an editorial choice. Opening more cards raises the index even if the world did not change.
- Reach is a count of sectors, not a size of damage. On 2026-11-27 private credit had the second-highest stage (1.43)
  and a 2% share, because it names one sector. With every reach set equal the total is 13.24 and the order changes;
  that total is published next to the index (`equal_reach`).
- The Japan card is marked market-wide in `aids/reading.json`, which gives a risk that starts outside the US the largest
  share. That marking predates this index and was not changed for it.
- Forecast deadlines run from 2026-12-12 to 2027-06-30, so stages are not over one horizon.
- Cards share causes, so shared causes are counted more than once.
- History starts on 2026-11-26. Nothing is back-filled.

## Version 2: a shared cause is counted once (2026-11-29)

**Weak points first.** Which cards share a cause is AFMX's own reading. The rule below is the harshest one available,
not a tested one, and it hides breadth: nine central banks answering one shock count the same as one card. Version 2
is shown **next to** version 1, not in place of it, because neither is tested and the truth is between the two.

Why it exists: on 2026-11-29 ten cards were opened for G20 members and version 1 rose from 5.59 to 6.36 on a day when
nothing in the world changed. Most of the ten are central banks answering the same rise in energy prices. Version 1
already listed this as a limit; version 2 does something about it.

- `drivers.json` lists causes. A card is put under a cause **only if one of its own sourced facts names that cause**;
  the file records which fact and the words in it, and `scripts/residual.py` stops if those words are not in the card.
  A card belongs to one cause at most, and a cause needs two open cards.
- For each cause, the card with the largest reach x stage counts and the others are dropped. Cards with no cause count
  as in version 1.
- Today there is one cause (energy prices after the US-Iran conflict) with nine cards. Indonesia, Korea, the Fed and
  the Bank of Japan, the two US budget cards and the AI cards were considered and left separate; `drivers.json` says
  why for each.

| Choice | Ground | How firm |
| --- | --- | --- |
| Do not add cards on one cause as if independent | Version 1's own limit, written before any value was seen. Published stress indices do not add parts independently either (ECB composite indicator of systemic stress, Hollo, Kremer and Lo Duca 2012; Meucci's effective number of bets, 2009) | The papers are cited from memory and were not reopened; they support the direction, not this rule |
| Group by a cause named in the card's own facts | No price history exists for the cards, so correlation cannot be measured; a named cause is the only evidence a reader can check | No test; editorial |
| Count the largest card, drop the rest | Any partial weight needs a correlation number that does not exist. This is the only rule with no free number, and opening another card on the same cause cannot raise the index | No test; errs toward too low, as version 1 errs toward too high |

`preregistration2.json` holds the full wording and was committed, with `drivers.json`, before the script computed the
number. The author could work out a rough value by hand from version 1's published shares and says so there. The same
market test is run on both numbers on the same date; if only one of the two passes, the page says "one of two".

On 2026-11-29: version 1 is 6.47 on 23 cards, version 2 is 5.80 on 15 separate causes.

## Market test

Not run. The plan is fixed in `preregistration.json`: one look, no earlier than 2026-11-26 plus one year, asking
whether a four-week rise in the index was followed by a higher AFMX backdrop score. If it fails or cannot be run, the
page says so and the index stays labeled as a summary of open cards.

## Files

- `python3 scripts/residual.py` writes `index.json` (latest value, each card's share, history). Run it after a card
  changes status or gets a new forecast, before `build_site.py`.
- `python3 scripts/residual.py --selftest` checks the arithmetic of both versions.
- `drivers.json` is the list of causes for version 2; `index.json` carries version 2 under `v2`.
- History is recomputed from the card files for each day a card was opened, changed status or got a forecast. It uses
  today's reach for every day; a change of reach is listed here with its date. None so far.
