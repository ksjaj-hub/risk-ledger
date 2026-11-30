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
| `build_blocked.json`, `results_*_blocked.json` | Survey sentiment, Baker-Wurgler sentiment, equity share in new issues (judged on a local machine, see Limits) |
| `build_flows.json`, `results_screen_flows.json` | Equity fund buying from the Fed's Z.1 accounts |
| `shadow.csv` | One reading of the two surviving candidates, taken 2026-11-29; not continued |

## How it is run

`stage.txt` names a script and its argument on its first line. Pushing that file runs it in GitHub Actions
(`.github/workflows/own.yml`), which commits what it wrote under `research/`.

    own_run.py build | references | screen | confirm | holdout | diagnose | diagnose2 | shadow
    own_run.py screen text      (a later batch, same rules, own result files; batches: text, stability, filings, addendum, blocked, flows)
    own_panel.py build | noise | screen | confirm | holdout
    own_text.py probe | build | probe3 | build3
    own_filings.py fetch | build
    own_addendum.py build
    own_blocked.py build | flows   (build needs OWN_PRIVATE, a folder with the two files that are not in the repository)

The holdout stages refuse to run a second time.

## Where it ended (2026-11-29)

68 candidates were judged: 52 on the US market, 7 across 36 countries, 3 from central-bank text, 1 from filing tone, 1 addendum, and 4 from sources that refuse scripted downloads (fetched in a browser at the owner's request).

| Verdict | Candidates |
|---|---|
| Publishable | C12a `red_zone_business` (Greenwood, Hanson, Shleifer, Sorensen 2022): 0.71 (p 0.09), 0.85 (p 0.0005), 0.89 (p 0.026). A published idea on free data, not ours. |
| Shadow record | X5 `emerging_lag_126`: 0.76 (p 0.0005), 0.68 (p 0.09) |
| Not confirmed | The other 66. Those that passed two stages and failed the last: C6a (0.49), X1 (0.35), H1 household equity share (0.29). T3 stability reports: 0.87 then 0.71 (p 0.13). |

What weakens the one pass: two falls in the last period; neither part passes alone; its first-stage p was 0.092 and a
second draw gave 0.114; a two- or four-year window fails the first stage; before 1990 it says nothing about falls within
three months (0.42); the same idea across 36 countries failed its screen (0.58, p 0.32).

The batch from blocked sources (`own_blocked.py`, results in `results_*_blocked.json` and `results_screen_flows.json`):

| Candidate | Result |
|---|---|
| B1 AAII bullish minus bearish | Screen 0.48 (p 0.53): fails |
| B3 equity fund buying (Fed Z.1, in place of ICI, whose history is a paid subscription) | Screen 0.54 (p 0.36), from 1990 0.55 (p 0.32): fails |
| B4 Baker-Wurgler sentiment | Screen 0.58 (p 0.37), from 1990 0.81 (p 0.049); confirmation 0.81 (p 0.08): fails. Last period not read |
| B5 equity share in new issues | Screen 0.42 (p 0.68), from 1990 0.55 (p 0.39): fails |
| B2 NAAIM exposure | Not tested: the publisher requires permission for commercial use |

The AAII and Baker-Wurgler files and the three rank series made from them are not in this repository.

Nothing we built ourselves passed: market-structure measures, SEC filing counts, central-bank text, filing tone.

## Decision (2026-11-30)

The owner chose to keep this as a research record only: the passing candidate is neither shown on the page nor
recorded going forward. `shadow.csv` holds the single reading taken on 2026-11-29 and is not continued.

## Sources

Papers behind the candidates that went furthest. Every candidate's basis is named in `catalog.json`; only the links below were opened and checked on 2026-11-30, the rest are cited by author, year and journal.

| Candidate | Paper | Link |
|---|---|---|
| C12a | Greenwood, Hanson, Shleifer, Sorensen, "Predictable Financial Crises", Journal of Finance 77(2), 2022 | https://www.nber.org/papers/w27396 |
| F11 | Jiang, Lee, Martin, Zhou, "Manager sentiment and stock returns", Journal of Financial Economics 132(1), 2019 | https://ideas.repec.org/a/eee/jfinec/v132y2019i1p126-149.html |
| B4, B5 | Baker and Wurgler, "Investor Sentiment and the Cross-Section of Stock Returns", Journal of Finance, 2006; data and README | https://pages.stern.nyu.edu/~jwurgler/papers/wurgler_baker_cross_section.pdf , https://github.com/BWInvestorSentimentIndex/BakerandWurglerInvestorSentimentIndex |
| H1 | Yang, "Be Fearful When Households Are Greedy: The Household Equity Share and Expected Market Returns" (working paper) | https://econbiz.de/Record/be-fearful-when-households-are-greedy-the-household-equity-share-and-expected-market-returns-yang-david/10012948149 |

Data: FRED (credit, Z.1, financial conditions), BIS (debt service, country credit and property prices), Kenneth French's data library, Cboe, CFTC, OFR, SEC EDGAR, the Federal Reserve (FOMC minutes, Financial Stability Reports), the Minneapolis Fed (Beige Book archive), the ECB and the Bank of Japan (stability reports), Yahoo Finance (index closes), Shiller's file, Ritter's IPO file, the San Francisco Fed news sentiment file. The exact addresses are in `scripts/own_data.py`, `own_text.py` and `own_panel.py`.

Dates written inside the json files are Korea time; commit times are UTC, so some read one day earlier.

## Limits

- A short record has little power: a true signal that begins after 2000 fails most of the time.
- The last period holds four separate falls on the fast clock and two on the slow clock.
- Revised series (credit, GDP) are used as they stand today, with publication lags but without old vintages.
- Whether a pass is worth acting on with money is tested separately and is not kept in this repository.
- 68 candidates were judged. On made-up noise the three pass marks together let through about 1 in 2,400, and the plan counted 76 paths (2.6% chance of even one lucky pass). The addendum and the blocked batch added about nine paths that the plan had not counted, which lifts that to about 2.9%, still under the 5% the plan allowed. So one pass is unlikely to be luck alone; but the one pass sat on the first mark (p 0.092, and 0.098 and 0.114 on two other draws), so luck at that step cannot be ruled out.
- The batch `blocked` (B1, B4, B5) was judged on a local machine, not in Actions, because its two source files are kept out of the repository. The same code on the same market data gave identical numbers to Actions for a candidate checked both ways (H1 screen: 0.6631, p 0.05647), but nobody can rerun those three from this repository alone without fetching the two files.
- `series/` holds each candidate only as a rank against its own past, not the source values. Several come from sources whose terms on reuse we did not check one by one (index closes, option indexes). They are kept so the results can be rerun exactly; they are not shown on the site.
- Not tested: paid data (ICI history, ICE BofA spread history, dealer positioning, short interest, call transcripts, CDS), sources whose terms forbid it or need permission (NAAIM, prediction markets, CNN Fear and Greed), Google Trends (no official interface), series that stopped before 2025 (Cboe put/call archive, TED spread, OECD leading indicators), the high-yield share of issuance (no primary file found), insider selling (kept for another project), and AFMX's own records, which begin on 2026-11-26 and can be judged only from 2027-11-26.
