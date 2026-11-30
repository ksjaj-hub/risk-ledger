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

## Round 4: the deep backtest of a two-input score (2026-11-30)

The owner asked for a score in which every choice rests on a firm reason, and said the backtests so far were
too shallow. Plan and criteria: `preregistration4.json`, committed before any number. Script:
`scripts/research_scale4.py`. Results: `results4.json`, one file per section in `deep/`, daily values in
`daily4.csv`. Hindsight; not a forecast; no rule change.

On 2026-11-30 the VIX rank column was taken out of `daily4.csv` (a rank of one series is close to a copy of it, and
Cboe's index is not ours to republish); the two scores stay. The script was run again in Actions after that edit
and `results4.json` came out the same except for its timestamp.

**F2**: 100 x the plain average of two ranks against their own past, equal weights, nothing fitted.
F2v uses the VIX and the fall from the 252-day high (1990 on). F2r uses 21-day realized volatility in place
of the VIX so it can be computed from prices alone: US from 1930-09, and ten non-US indices. Prices and the
VIX are not revised, so each value is what would have been shown that day.

**Verdict by the plan: not proposed.** Two of the five must-pass criteria fail, both in the recent US data.

| Criterion | Result |
|---|---|
| D1 3-month 10% fall, better than chance after correction, all five samples | pass |
| D2 five-band ladder rises in all five samples | **fail**: US 1990 on (6.5, 4.9, 9.4, 20.1, 31.4%) and VIX sample 2007 on (7.7, 10.9, 13.9, 28.2, 24.6%) |
| D3 no US era below 0.45, six of eight above 0.55 | pass (0.74, 0.67, 0.62, 0.81, 0.66; F2v 0.78, 0.70, 0.58) |
| D4 30 of 40 fall tests survive, every horizon covered | **fail**: 36 survive, but none at 126 or 252 days in the VIX sample since 2007 |
| D5 not behind the VIX rank alone or the OFR index | pass (none of 15 comparisons distinguishable) |
| D6 may say it adds to the VIX | no: +0.019 (-0.014 to +0.053) |
| D7 may show band frequencies as probabilities | no: walk-forward skill 0.050 (-0.016 to 0.105), 0.068 (0.000 to 0.135), 0.018 (-0.005 to 0.039) |

What is weak, first:

- **It does not warn.** At the highs before the 17 US falls of 20% or more since 1930, the median score was
  20; it was 60 or more at one of them. It reached 80 before the market was 10% down in 3 of 17; at the
  median the market had already lost 14.5% when the score first read 80.
- **It is the VIX.** Correlation with the VIX rank alone 0.94. Against the VIX rank, OFR, CISS, v3 and round
  1's P, all 15 differences are inside chance.
- **Weakest lately.** Since 2020 the AUROC is 0.58 (0.48 to 0.77), and the calmest band was followed by a
  10% fall on 17.4% of days, more than the middle bands.
- **Not a probability.** With frequencies taken only from the past, the US forecast for the top band
  averaged 37.5% and 27.2% happened.
- The choices in F2 were made after seeing US data from 1990 on. The cleaner evidence is US 1930-1989 and
  the ten non-US indices (price indexes of ten markets that exist today).

What held:

| Sample | Days | 5d 5% | 21d 10% | 63d 10% | 126d 10% | 252d 20% | Share with a 10% fall in 3 months, bottom to top band |
|---|---|---|---|---|---|---|---|
| US 1930-1989, F2r | 15,833 | 0.81 | 0.79 | 0.71 (0.64 to 0.77) | 0.66 | 0.66 | 3.1, 9.1, 13.8, 24.7, 35.4% |
| US 1990 on, F2r | 9,191 | 0.81 | 0.78 | 0.72 (0.64 to 0.80) | 0.67 | 0.72 | 6.5, 4.9, 9.4, 20.1, 31.4% |
| 1990-2006, F2v | 4,287 | 0.86 | 0.84 | 0.78 (0.67 to 0.87) | 0.80 | 0.84 | 2.1, 4.0, 4.6, 24.6, 31.3% |
| 2007 on, F2v | 4,904 | 0.81 | 0.73 | 0.66 (0.55 to 0.76) | 0.58 n.s. | 0.61 n.s. | 7.7, 10.9, 13.9, 28.2, 24.6% |
| Ten non-US indices, F2r | 84,897 | 0.75 | 0.72 | 0.65 (0.63 to 0.68) | 0.63 | 0.65 | 8.5, 13.1, 19.3, 22.3, 33.8% |

AUROC, 95% moving-block bootstrap intervals, Benjamini-Hochberg at 10% over 60 tests; n.s. = does not
survive. Swings (next 21 days) and the tail (worst 5% of 21-day returns, top fifth against bottom fifth:
8.7 to 10.3 points worse) survive in every sample. So: a thermometer of stress that is already there, about
as good as the VIX, steadier over one to three months than over six to twelve, and silent at the top.
