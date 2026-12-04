# Risk Factors comparison: failed its reading check, not shown

What was tried (2026-12-04): for each large US company, the sentences its latest 10-K added to or dropped from
Item 1A Risk Factors against the 10-K before it, and the sentences a later 10-Q added, to show in the home page's
ticker box. Rules and bars were fixed first in `preregistration.json`; two extraction faults found during the run
were fixed in `addendum-1.json` before any reading.

| Test | Bar | Result |
|---|---|---|
| C1 sections found, both 10-Ks | 80% | 496 of 520 companies, 95% (96% on the 361 companies no fix was made against): pass |
| R1 reading, 60 items at random | 51 correct | **41: fail** |

By kind: 10-K added 24 of 30, 10-K dropped 13 of 15, 10-Q added 4 of 15. Each mark and its reason is in
`reading_marks.json`.

Why it failed, from the marks:

- 10-Q part: 9 of the 15 were "no material changes" or cross-reference boilerplate, and 2 came from a 10-Q section
  cut in the wrong place. Most 10-Qs restate nothing, so nearly all their "new" sentences are boilerplate.
- 10-K part: 6 added and 2 dropped were rewordings the 0.5 similarity bar did not catch (AI, Russia-Ukraine, T+1,
  transport), and one sentence counted as new only because the earlier copy had 11 words, under the 12-word floor.
  Even the 10-K part alone is 37 of 45 (82%), under the bar; picking it out after the fact would prove nothing.

By the preregistered rule nothing from this study is on the page. A second try needs a new preregistration that
says this one failed. What it would have to change, as seen here (so it is fitted to this sample and needs a new one):
drop the 10-Q part or remove its boilerplate, compare against all earlier sentences regardless of length, and a
stricter rewording test.

Files: `diff.json` (the run, written by `scripts/risk_diff.py fetch`), `reading_sample.json` (the draw),
`reading_marks.json` (the reading), `results.json` (`scripts/risk_diff.py score`). Quotes are the companies' own words
from SEC filings.
