# Score scale research (2026-11-29)

**Outcome: not proposed. Rule v3 and the published score stay as they are.** The candidate failed four of
the six checks that were written down before any number was computed, all four in the same period (1990-2006).

Everything here is hindsight on revised data. Past frequencies, not forecasts.

| File | What it is |
|---|---|
| `preregistration.json` | The one candidate, what "right" means, six pass criteria and the verdicts, committed before computing |
| `results.json`, `daily.csv` | Results, and the candidate score for every day since 1990 |

Script: `scripts/research_scale.py` (workflow `rule research`).

## The question

The v3 score can take 16 values and its cut points were picked by hand, one yardstick per input. The owner
asked for a number defined by one consistent standard, and for a backtest of whether that number would have
been right. This was not a search for a more accurate score; the five inputs are unchanged.

Candidate P: each input is ranked against its own past (from 1986, nothing after the day), the five ranks are
averaged, and the average is ranked against its own past. "Stress today is higher than on N% of past days."
Nothing is fitted to what the market did afterwards.

## Result

Share of days followed by a 10% fall within 63 trading days, by band of the score:

| Band | 1990-2006 | 2007-2026 | Ten markets outside the US |
|---|---|---|---|
| 0-19 | 5.4% | 1.8% | 8.9% |
| 20-39 | 0.4% | 10.8% | 12.8% |
| 40-59 | 1.4% | 13.5% | 18.7% |
| 60-79 | 22.0% | 17.5% | 22.1% |
| 80-100 | 27.1% | 28.1% | 31.2% |

| Check | 1990-2006 | 2007-2026 | Pass |
|---|---|---|---|
| K1 falls rise band by band | no | yes | no |
| K2 later swings rise band by band | no | yes | no |
| K3 not worse than v3 (O1 AUROC, P / v3) | 0.756 / 0.835 | 0.657 / 0.625 | no |
| K4 ten bands in order (Spearman, P / v3) | 0.66 / 0.69 | 0.96 / 0.41 | no |
| K5 score 60 or more once the market is 10% down | 9 of 9 falls of 15% or more | | yes |
| K6 ten non-US indices, never used before | ladder clean, 10 of 10, AUROC 0.652 (0.631 to 0.672) | | yes |

## What it means

- Since 2007 and on ten markets nobody here had looked at, a past-rank number is right in an orderly way:
  higher bands were followed by more falls and bigger swings, step by step. The v3 number is not orderly at
  that grain since 2007 (1.3% at 60-69 against 25.6% at 50-59).
- In 1990-2006 it fails. v3 was clearly better there (difference -0.165 to -0.006). After the fact, and
  outside the plan: the damage is concentrated in 1990-1997 (AUROC 0.354), when the score had only four
  years of past, 1986-1989, to rank against, and it stood at 2 on the day of the July 1990 high. In
  1998-2006 v3 was still ahead (0.779 against 0.727). v3's cut points were chosen in 2026 by people who had
  seen those years; P only ever uses the past. The data cannot separate the two explanations.
- A rank against the past is only as good as the past it has. That is the weakness of this definition.
- It is a thermometer. On the days of the nine market highs it read 2, 60, 84, 58, 27, 19, 39, 16 and 23.
  It reached 71 to 100 by the time the market was 10% down.
- It is not distinguishable from the rank of the VIX alone (correlation 0.86; O1 AUROC since 2007 0.657
  against 0.643, difference -0.043 to +0.071).
- It moves: median daily change 2 points, 10 points or more on 5.4% of days. v3 is unchanged on 82% of days.

## Round 2: against published indices (2026-11-30)

The owner asked for the design to be checked against peer-reviewed work and the indices that established
researchers publish. Plan: `preregistration2.json` (written before computing). Script: `scripts/research_scale2.py`.
Results: `results2.json`. Sample as in v4 round 4: 2007-12-04 to 2026-07-01, 4,672 days. Sources and what was
taken from each: `research/v4/literature.md`.

Where P already follows the literature: ranking each input against its own past is the transformation of the
ECB CISS (Holló, Kremer and Lo Duca, [ECB WP 1426](https://econpapers.repec.org/RePEc:ecb:ecbwps:20121426));
using only data up to the day is the rule of the OFR index (Monin,
[OFR WP 17-04](https://www.financialresearch.gov/working-papers/files/OFRwp-17-04_The-OFR-Financial-Stress-Index.pdf));
equal weights are close to what the Kansas City Fed's principal components give (Hakkio and Keeton 2009).

| Indicator | Overall rank of 17 | 10% fall AUROC | Tenths in order (1 = perfect) | Against P |
|---|---|---|---|---|
| OFR index as a rank against its own past | 1 | 0.664 | 0.67 | not distinguishable |
| Distance below the 200-day average | 2 | 0.714 | 0.87 | not distinguishable |
| Fall from the 252-day high | 3 | 0.667 | 0.96 | not distinguishable |
| **P** | 4 | 0.652 | 0.94 | |
| OFR Financial Stress Index | 5 | 0.648 | 0.52 | not distinguishable |
| ECB CISS, United States | 6 | 0.651 | 0.99 | not distinguishable |
| VIX | 7 | 0.631 | 0.79 | not distinguishable |
| v3 (in force) | 9 | 0.625 | 0.71 | not distinguishable |
| Chicago Fed NFCI | 11 | 0.611 | 0.19 | not distinguishable |
| Z: our inputs scaled the OFR / St. Louis way | 12 | 0.613 | 0.47 | behind P |
| St. Louis Fed FSI | 13 | 0.612 | 0.25 | not distinguishable |
| Kansas City Fed FSI | 16 | 0.562 | 0.02 | behind P |

- P matches the official indices on this test; none is ahead of it and none of the daily ones is behind it.
  It is not better than them either. Every difference among the top eight is inside the noise.
- On our inputs, ranks (the CISS way) did better than means and standard deviations (the OFR and St. Louis
  way): Z minus P is -0.084 to -0.004.
- The official OFR index, ranked against its own past, comes out first overall. It is published daily by a
  US government office and is not recomputed. It is as good a base as our five inputs, on 33 indicators
  instead of five. Its tenths are less orderly than P's (0.67 against 0.94).
- This sample starts in 2007. Round 1 showed P failing in 1990-2006, and the official indices that are
  re-estimated (NFCI, St. Louis, Kansas City, CISS) are flattered by revision. Round 1's verdict stands.

## Round 3: what Europe, Japan and China measure, and one test (2026-11-30)

The owner asked what the work outside the US offers, with the aim of a number that is not a copy of others.
Read on 2026-11-30 (abstract or summary page only unless said otherwise):

| Source | What it measures that US stress indexes do not | Taken | Left |
|---|---|---|---|
| Bank of Japan heat map, Financial Activity Indexes ([Nakamura and Ito 2015](https://www.boj.or.jp/en/research/wps_rev/lab/lab15e01.htm); [Ito, Kitamura, Nakamura, Nakazawa 2014](https://www.boj.or.jp/en/research/wps_rev/wps_2014/wp14e07.htm)) | Not one number: 14 cells (who x asset or funding side, plus stock and land prices), each red, green or blue against its own trend. Shows where, and counts too-cold as well as too-hot | The form: a grid that says where the risk is. For AFMX that is region x channel of open cards | Its inputs: quarterly, years ahead, chosen to fit one episode (1987-1990) |
| ECB cyclical systemic risk indicator ([Lang, Izzo, Fahr, Ruzicka 2019](https://econpapers.repec.org/RePEc:ecb:ecbops:2019219)) | Build-up, not stress: credit, real estate, asset prices, external imbalances; rises years before crises, relates to GDP falls three to four years on | Two clocks kept apart: stress now, and build-up | As an input to a three-month number: v4 round 2 found slow measures do not carry |
| BIS early warning indicators ([Aldasoro, Borio, Drehmann 2018](https://www.bis.org/publ/qtrpdf/r_qt1803e.htm)) | Household debt service, cross-border and foreign-currency debt, property prices; property improves the others | Background facts for the China property and private credit cards | Same reason; banking crises, 42 countries, years ahead |
| China financial stress index ([Sun and Huang 2013](https://mpra.ub.uni-muenchen.de/68497/)) | Interbank, stock, foreign exchange and debt markets, monthly | The foreign exchange channel as a card fact | A fifth stress index of the same kind |
| China policy uncertainty from mainland newspapers ([Huang and Luk](https://cbade.hkbu.edu.hk/?p=3957), daily from 114 papers; [Davis, Liu, Sheng](https://fred.stlouisfed.org/series/CHNMAINLANDEPU), from 1949) | Policy as the source of risk, counted from text | Method only (the worry index already counts text) | As a signal: four US policy-uncertainty series showed nothing in internal test 3; Huang-Luk is all rights reserved |
| Geopolitical risk index ([Caldara and Iacoviello 2022, AER](https://www.matteoiacoviello.com/gpr.htm)) | Global, daily, split into threats and acts. The split is the AFMX idea of a risk still open against one that has happened | Tested below | |

Test (`preregistration3.json`, `scripts/research_scale3.py`, `results3.json`): do the threats or the acts
index, as a rank against their own past, order later 10% falls, alone or added to P?

| | 1990-2006 alone | 2007-2026 alone | Added to P, 2007-2026 | Verdict |
|---|---|---|---|---|
| Threats | 0.380 (0.238 to 0.538) | 0.461 (0.342 to 0.593) | -0.107 (-0.237 to +0.033) | fails |
| Acts | 0.456 (0.277 to 0.659) | 0.479 (0.360 to 0.595) | -0.087 (-0.190 to +0.026) | fails |

Counts of geopolitical news do not order later market falls; if anything the calmest fifth of threat days
was followed by the most falls (24.8% in 1990-2006). A number built by counting open events would not be a
market-fall gauge. The cards have to earn their keep through their own public scoring of deadlines and
probabilities, and through saving the reader's time, not through this.
