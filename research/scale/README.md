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
