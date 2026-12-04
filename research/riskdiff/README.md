# Risk Factors comparison: failed its reading check twice, not shown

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

## Round 2: 10-Ks only, boilerplate removed (also failed)

Rules fixed first in `preregistration2.json`, written after round 1 failed and before any round 2 code or output:
10-Ks only, every earlier sentence of 4 words or more compared, a fixed boilerplate list, and a second rewording
test (60% of a sentence's content words found in any 3 consecutive earlier sentences). Round 1's items were left
out of the draw.

| Test | Bar | Result |
|---|---|---|
| C1 sections found, both 10-Ks | 80% | 496 of 520, 95%: pass |
| R2 reading, 60 new items at random | 51 correct | **44: fail** |

By kind: added 30 of 40, dropped 14 of 20. The run kept 2,317 added and 1,314 dropped sentences across 496 companies.
Each mark and its reason is in `reading_marks2.json`.

Why it failed, from the marks: 14 of the 16 wrong items were the same content in other words (tariffs, war and
sanctions, cookies, delivery costs, refinancing, settlements, AI regulation), which neither word test caught; 2
stated no risk (how buybacks are made, a list of company initiatives). Counting every arguable wrong mark (items 1, 26, 33,
37, 52) as correct would give 49, still under the bar.

By `preregistration2.json` this design is not tried a third time and nothing is shown. Word matching does not tell
a new risk from an old one reworded often enough for a paid page; a different method (for example a reader model
with its own preregistered check) would be a new study, not a retry.

Files: `diff2.json` (`scripts/risk_diff.py fetch2`), `reading_sample2.json` (`sample2`), `reading_marks2.json`
(the reading), `results2.json` (`score2`).
