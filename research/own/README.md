# Own-indicator search (round 5)

A search for an indicator that knows something the price and the VIX do not. Everything here was fixed before any
candidate was judged; the last period (2020 on) was read once.

## What is measured

E: among days on which price and VIX read the same (same tenth of VIX rank, same band of fall from the 252-day high,
same band around the 200-day average), how often a day that was followed by a fall had a higher candidate value than
a day that was not. 0.5 means the candidate adds nothing.

- Fast clock (daily and weekly data): a close 10% or more below today's within 63 trading days.
- Slow clock (monthly and quarterly data): 20% or more within 252 trading days.
- Chance: the candidate is slid along its own whole record 2,000 times.
- Three periods in turn, pass marks p ≤ 0.10, then 0.02, then 0.10. Periods depend on when a candidate's record begins.

The reason for every criterion is in `preregistration.json` (`criteria_and_why`). The criteria themselves were tested
on about 7,100 made-up signals first; the summary is in `criteria_were_tested_first`.

## Files

| File | What it holds |
|---|---|
| `catalog.json` | Every candidate with its definition, direction, source and basis; families already closed; what cannot be tested and why |
| `preregistration.json` | Outcomes, periods, pass marks, the reason for each |
| `build.json`, `series/` | Each candidate as a rank against its own past (no outcome read) |
| `results_references.json` | Price-only clones and indicators seen in earlier rounds, as a check of the procedure |
| `results_screen.json`, `results_confirm.json`, `results_holdout.json` | The three stages for the 52 candidates |
| `results_diagnose.json` | A harder look at the one candidate that passed, run after the holdout; it cannot add a pass |
| `panel_*.json` | The same for seven candidates across 36 countries |
| `text_*.json`, `build_text.json`, `results_*_text.json` | Candidates made from FOMC minutes and the Beige Book |
| `stability_docs.json`, `build_stability.json`, `results_*_stability.json` | Candidate made from Fed, ECB and Bank of Japan stability reports |
| `filing_tone.csv`, `build_filings.json`, `results_screen_filings.json` | Candidate made from the tone of 10-K and 10-Q text (21,630 filings of 300 companies) |
| `build_addendum.json`, `results_*_addendum.json` | Household equity share, added after the others were judged |
| `results_diagnose2.json` | The passing candidate with other windows, more delay and the fast outcome; it cannot add a pass |

## How it is run

`stage.txt` names a script and its argument on its first line. Pushing that file runs it in GitHub Actions
(`.github/workflows/own.yml`), which commits what it wrote under `research/`.

    own_run.py build | references | screen | confirm | holdout | diagnose
    own_run.py screen text      (the later batch, same rules, own result files)
    own_panel.py build | noise | screen | confirm | holdout
    own_text.py probe | build | probe3 | build3
    own_filings.py fetch | build
    own_addendum.py build

The holdout stages refuse to run a second time.

## Where it ended (2026-11-29)

64 candidates were judged: 52 on the US market, 7 across 36 countries, 3 from central-bank text, 1 from filing tone, 1 addendum.

| Verdict | Candidates |
|---|---|
| Publishable | C12a `red_zone_business` (Greenwood, Hanson, Shleifer, Sorensen 2022): 0.71 (p 0.09), 0.85 (p 0.0005), 0.89 (p 0.026). A published idea on free data, not ours. |
| Shadow record | X5 `emerging_lag_126`: 0.76 (p 0.0005), 0.68 (p 0.09) |
| Not confirmed | The other 62. Those that passed two stages and failed the last: C6a (0.49), X1 (0.35), H1 household equity share (0.29). T3 stability reports: 0.87 then 0.71 (p 0.13). |

What weakens the one pass: two falls in the last period; neither part passes alone; its first-stage p was 0.092 and a
second draw gave 0.114; a two- or four-year window fails the first stage; before 1990 it says nothing about falls within
three months (0.42); the same idea across 36 countries failed its screen (0.58, p 0.32).

Nothing we built ourselves passed: market-structure measures, SEC filing counts, central-bank text, filing tone.

## Limits

- A short record has little power: a true signal that begins after 2000 fails most of the time.
- The last period holds four separate falls on the fast clock and two on the slow clock.
- Revised series (credit, GDP) are used as they stand today, with publication lags but without old vintages.
- Whether a pass is worth acting on with money is tested separately and is not kept in this repository.
