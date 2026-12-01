# OFR stress index as the v4 market score (2026-12-01)

**Outcome: pass.** The three checks written down before computing all passed, so rule v4 reads the OFR
Financial Stress Index instead of v3's five inputs. The change is for data rights, not accuracy.

Everything here is hindsight on today's OFR file. Past frequencies, not forecasts.

| File | What it is |
|---|---|
| `preregistration.json` | Score, states, what is compared, the three pass rules, committed before computing |
| `results.json` | Results; the `page` block is what the site shows under "what each state means" |

Script: `scripts/research_ofr.py` (workflow `research_ofr.yml`). Rule: `rules/v4.md`.

## Result

Outcome O1: the market falls 10% or more within the next 63 trading days.

| Check | v4 | v3 (long stand-in) | Rule | |
|---|---|---|---|---|
| N1 AUROC, 2007-01-03 to 2026-07-01 | 0.677 | 0.625 | v4 not more than 0.01 lower | pass |
| N2 share followed by O1: Calm, Watch, Elevated | 12.4%, 12.7%, 56.8% | | rises, 60+ days each | pass |
| N3 state changes per year | 3.3 | 12.5 | at most 1.25 x v3 | pass |

The 95% interval of the N1 difference is -0.015 to 0.112: v4 is not shown to be better, only not worse.

Days from 2003-12-29 (the first scored day) to 2026-07-01, published v4 states:

| State | Days | Followed by O1 | Worst 5% of 63-day moves | Spells | Median spell |
|---|---|---|---|---|---|
| Calm | 4,081 | 10.1% | -13.9% | 29 | 59 days |
| Watch | 1,171 | 12.7% | -13.2% | 32 | 15 days |
| Elevated | 410 | 56.8% | -38.0% | 4 | 31 days |
| All days | 5,662 | 14.0% | | | |

## Weaknesses

- Watch says almost nothing beyond Calm (12.7% against 10.1-12.4%).
- Elevated came in four spells, all in 2007-09, 2011 and 2020. Since 2020 Elevated lasted 37 days and was
  followed by O1 only 8% of the time; Watch, 18.5%. The headline 56.8% is mostly 2008.
- The highest yearly ranks outside those years: 2016 78, 2022 82, 2023 76, April 2025 80. None reached 90.
- Not blind: `research/scale/results2.json` had already shown the ranked OFR index's AUROC (0.664 against
  0.625) before this plan was written. The bands, confirmation, N2 and N3 had not been computed.
- OFR re-estimates past values; this is today's vintage, not what was known on each day.
- Market data for O1 is Fama-French (CRSP based), used here only for the check and not published day by day.

## Terms

OFR legal notices: works created by federal employees in the course of their duties carry no copyright,
and credit is requested when reproduced. OFR says the index is presented for informative purposes and
should not be relied upon for financial decisions. OFR does not endorse AFMX. OFR builds the index from
33 market series and does not name their vendors; AFMX publishes only OFR's index and its rank, not
any of those series.
