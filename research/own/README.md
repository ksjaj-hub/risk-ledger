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

## How it is run

`stage.txt` names a script and its argument on its first line. Pushing that file runs it in GitHub Actions
(`.github/workflows/own.yml`), which commits what it wrote under `research/`.

    own_run.py build | references | screen | confirm | holdout | diagnose
    own_run.py screen text      (the later batch, same rules, own result files)
    own_panel.py build | noise | screen | confirm | holdout
    own_text.py probe | build

The holdout stages refuse to run a second time.

## Limits

- A short record has little power: a true signal that begins after 2000 fails most of the time.
- The last period holds four separate falls on the fast clock and two on the slow clock.
- Revised series (credit, GDP) are used as they stand today, with publication lags but without old vintages.
- Whether a pass is worth acting on with money is tested separately and is not kept in this repository.
