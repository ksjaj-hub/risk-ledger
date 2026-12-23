# Company events in the ticker box

What a US-listed company itself has reported to the SEC that is still open, and what closes it. Facts from filings: no score, no
price, no forecast. The program is `scripts/company_events.py` (judging) and `scripts/company_text.py` (reading the words).

## How well does it read? It failed our own test twice

The rules and the pass mark were committed before each test. A test is 60 events drawn by a fixed seed, each compared with the filing on
sec.gov: right kind, right date, right status (open or closed), right sentence. All four must be right. The pass mark is 57.

| Test | Filings of | Rules committed | Right | Result |
|---|---|---|---|---|
| 1 | Dec 20, 2024 to Dec 19, 2025 | [a447ee6](https://github.com/ksjaj-hub/risk-ledger/commit/a447ee6) | 55 of 60 | failed |
| 2 | Dec 20, 2023 to Dec 19, 2024 | [e99b620](https://github.com/ksjaj-hub/risk-ledger/commit/e99b620) | 56 of 60 | failed |

After the first failure the rules were corrected and tested on another year. The rule written down for a second failure was: publish it, and
leave out the kinds with mistakes. So three of the ten kinds are not on the page.

| Kind | Test 1, right | Test 2, right | On the page |
|---|---|---|---|
| Late annual report | 6 of 6 | 6 of 6 | shown |
| Late quarterly report | 5 of 6 | 6 of 6 | shown |
| New auditor | 6 of 6 | 6 of 6 | shown |
| Bankruptcy or receivership | 6 of 6 | 6 of 6 | shown |
| Cyberattack | 3 of 3 | 3 of 3 | shown |
| Restructuring costs | 5 of 6 | 6 of 6 | shown |
| Material write-down | 3 of 3 | 3 of 3 | shown |
| Exchange (delisting) notice | 10 of 12 | 10 of 12 | **not shown** |
| Financial statements withdrawn | 6 of 6 | 5 of 6 | **not shown** |
| Default or early repayment | 5 of 6 | 5 of 6 | **not shown** |

The seven kinds on the page: 34 of 36 right in test 1, 36 of 36 in test 2. They were picked after the tests, so these two numbers look
better than a new test would. The same reader (Claude) wrote the rules and marked the events; every mark, with the link, is in the files
below, so anyone can mark them again.

Of 20 filings per test that the program left out, it was wrong to leave out 0 in test 1 and 1 in test 2. The line "Next report due" was
checked against what companies filed later: form and period were right for 99.6% in both.

## Corrected after the tests

The events are judged by the rules of test 2, unchanged. Only the line about the next report was corrected. On its first real day,
December 23, 2026, it called 7 reports overdue. Looked up one by one at the SEC, 4 of the 7 were wrong or in doubt:

- Two had been filed. The SEC's nightly file lacked them: that day it lacked 8 filings of 7 of the 4,313 companies. Every run now compares
  the nightly file with the SEC's index of all filings and reads the companies with a gap again.
- One company had become a foreign filer and owed no quarterly report.
- One could have moved to a group of filers with 30 more days.

"Overdue" is now said only after the last date that any US filer has, and never after a change to foreign forms or of the fiscal year. Tried on
12 days between June 2024 and September 2026, the corrected line called 190 reports overdue: 50 were filed later, 132 were never filed, and 8
times the company went on with another period, so the line was wrong or in doubt.

## The nine mistakes

| Test | Filing | Kind | What was wrong |
|---|---|---|---|
| 1 | [Evolv Technologies Holdings, Inc., 2025-05-15](https://www.sec.gov/Archives/edgar/data/1805385/000110465925049608/tm2515206d1_nt10q.htm) | Late quarterly report | The quoted sentence tells of two older late reports, not of this one |
| 1 | [Unity Biotechnology, Inc., 2025-03-17](https://www.sec.gov/Archives/edgar/data/1463361/000095017025040260/ubx-20250314.htm) | Exchange (delisting) notice | The exchange's decision to remove the shares was not shown (the reader was in doubt and counted it as wrong) |
| 1 | [VINCE HOLDING CORP., 2025-08-06](https://www.sec.gov/Archives/edgar/data/1579157/000095017025103541/vnce-20250805.htm) | Exchange (delisting) notice | A later letter that accepted the company's plan was taken for the first notice |
| 1 | [TUCOWS INC /PA/, 2025-12-05](https://www.sec.gov/Archives/edgar/data/909494/000143774925037049/tcx20251205_8k.htm) | Default or early repayment | A dividend missed on a subsidiary's preferred units was shown as a default |
| 1 | [KALA BIO, Inc., 2025-10-20](https://www.sec.gov/Archives/edgar/data/1479419/000110465925100620/kala-20251019x8k.htm) | Restructuring costs | The quoted sentence tells of the cause, not of the job cuts |
| 2 | [NewAmsterdam Pharma Co N.V., 2024-10-18](https://www.sec.gov/Archives/edgar/data/1936258/000119312524239687/d894508d8k.htm) | Financial statements withdrawn | Shown as open; the corrected report had come as a 20-F/A, a form the program does not look for |
| 2 | [Mondee Holdings, Inc., 2024-12-03](https://www.sec.gov/Archives/edgar/data/1828852/000182885224000156/mond-20241127.htm) | Exchange (delisting) notice | The first notice was in an earlier filing, read only as the company's own wish to leave the exchange |
| 2 | [Profusa, Inc., 2024-06-07](https://www.sec.gov/Archives/edgar/data/1859807/000121390024050834/ea0207517-8k_northview.htm) | Exchange (delisting) notice | "Partially regained compliance" was taken for the end; one report was still missing |
| 2 | [Big Digital Energy, Inc., 2024-03-29](https://www.sec.gov/Archives/edgar/data/1218683/000117184324001726/f8k_032924.htm) | Default or early repayment | The quoted sentence is the company's claim against a lender, not the default |

## What followed in the past

The percentages beside an event are counts of what happened within a year to companies with the same kind of event, 2015 to 2024:
14,858 cases at 7,381 companies, those that have since left the exchange included. "Usual" is the average company of the same size. They are not the odds
of any one company, and a company in trouble often has several events at once.

## Known limits

- Foreign companies that file 20-F, 40-F and 6-K are not covered: those forms carry no event numbers.
- The company picks the item number of its 8-K. A wrong number means a missed event.
- What is told only in a press release, or only in the text of a quarterly report, is not seen.
- Data are a day old: the SEC rewrites its list of filings once a night.
- No open event does not mean safe.

## Files

| File | What it holds |
|---|---|
| `preregistration.json`, `preregistration2.json` | Rules, sizes, wording and pass marks of the two tests, each committed before its test. Never changed |
| `test1_sample.json`, `test2_sample.json` | The 60 events and the 20 left-out filings of each test, with links, committed before they were read |
| `test1_marks.json`, `test2_marks.json` | The four marks of every event, with a note on each mistake |
| `test1_results.json`, `test2_results.json` | The count, written by `scripts/company_test.py` |
| `base_rates.json`, `history.csv` | Counts of past cases, 2015 to 2024, and how each old filing was read (`scripts/company_rates.py`) |
| `log.csv` | One row whenever the page starts to show an event, shows it closed or takes it back. Rows are only added |
| `read/` | What the rules read in each filing: marks and one quoted sentence, never the filing |
| `size.json` | Public float stated on the cover of the last annual report, for the size groups |
| `passages.json` | Sentences from real filings that the text rules must keep reading the same way |

`python scripts/company_events.py --check` compares the page's files with the log, the registered constants and the result of test 2.
