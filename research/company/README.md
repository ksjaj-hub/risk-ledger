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
leave out the kinds with mistakes. So the page judges seven of the ten kinds. Of the other three it only names the filings: see "Named, not judged".

| Kind | Test 1, right | Test 2, right | On the page |
|---|---|---|---|
| Late annual report | 6 of 6 | 6 of 6 | judged |
| Late quarterly report | 5 of 6 | 6 of 6 | judged |
| New auditor | 6 of 6 | 6 of 6 | judged |
| Bankruptcy or receivership | 6 of 6 | 6 of 6 | judged |
| Cyberattack | 3 of 3 | 3 of 3 | judged |
| Restructuring costs | 5 of 6 | 6 of 6 | judged |
| Material write-down | 3 of 3 | 3 of 3 | judged |
| Exchange (delisting) notice | 10 of 12 | 10 of 12 | **named, not judged** |
| Financial statements withdrawn | 6 of 6 | 5 of 6 | **named, not judged** |
| Default or early repayment | 5 of 6 | 5 of 6 | **named, not judged** |

The seven kinds on the page: 34 of 36 right in test 1, 36 of 36 in test 2. They were picked after the tests, so these two numbers look
better than a new test would. The same reader (Claude) wrote the rules and marked the events; every mark, with the link, is in the files
below, so anyone can mark them again. Read more strictly the numbers are lower still: see the next section.

Of 20 filings per test that the program left out, it was wrong to leave out 0 in test 1 and 1 in test 2. The line "Next report due" was
checked against what companies filed later: form and period were right for 99.6% in both.

## Named, not judged

What we had written down before the second test was that the kinds with mistakes "do not go on the page". That was changed after the failure:
since December 2026 the page names the 8-Ks that a company files under the SEC's items for them (3.01, 4.02, 2.04), with the item, the day, how many there were in 12 months and the
link, and says "not judged" beside each. It does not say what the notice is about, whether the matter is open or closed, or what followed at
past companies, so it makes none of the statements that the tests found wrong. What can still be wrong is the item, which the company picks: item 3.01, for
one, is used for a delisting notice, for a broken listing rule and for a move to another exchange that the company chose. These filings are
not in the count of open events, and none leads the line on the home page. To judge them again takes new rules and a new registered test.

Form 25, which takes a security off an exchange, is named the same way. The program reads only which security it is about. Of the 303 forms that
covered companies filed in the 12 months to December 22, 2026, 96 were about the shares themselves and 207 only about warrants, notes, units or preferred
shares; those are left out. A takeover, a move to another exchange and a delisting all use this form, so the box adds which exchange the SEC's
list of tickers names now.

## Read more strictly: 54 and 51 of 60

The program does not read amended 8-Ks (form 8-K/A). The rules say that an 8-K/A "starts no event", and that a cyberattack, a
restructuring and a write-down carry the day of "the latest filing". When the tests were marked, the 8-K on the page was taken for the
latest one. A second reader (another Claude session, which read 17 events of test 2 again before this went online and agreed on 16)
objected: an 8-K/A under the same item is a later filing, too. Read that way, six more events are wrong:

| Test | On the page | Later 8-K/A | What it told |
|---|---|---|---|
| 1 | Nucor, cyberattack, 2025-05-14 | [2025-06-20](https://www.sec.gov/Archives/edgar/data/73309/000119312525143135/d926586d8ka.htm) | The attackers had taken data |
| 2 | Brandywine Realty Trust, cyberattack, 2024-05-07 | [2024-05-28](https://www.sec.gov/Archives/edgar/data/790816/000119312524147625/d774339d8ka.htm) | Personal data had been taken; no material effect expected |
| 2 | UnitedHealth, cyberattack, 2024-02-22 | [2024-03-08](https://www.sec.gov/Archives/edgar/data/731766/000073176624000085/unh-20240221.htm), [2024-04-24](https://www.sec.gov/Archives/edgar/data/731766/000073176624000150/unh-20240221.htm) | Two updates on the damage and the repair |
| 2 | Trinseo, restructuring, 2024-09-30 | [2024-11-19](https://www.sec.gov/Archives/edgar/data/1519061/000155837024015854/tse-20240926x8ka.htm) | A new decision to take down the plant in Stade, and new costs |
| 2 | Ginkgo Bioworks, restructuring, 2024-05-09 | [2024-06-24](https://www.sec.gov/Archives/edgar/data/1830214/000162828024029635/dna-20240509.htm), [2024-08-08](https://www.sec.gov/Archives/edgar/data/1830214/000162828024036226/dna-20240509.htm) | Job cuts of 35% instead of 25%, and their cost |
| 2 | Jade Biosciences (then Aerovate), restructuring, 2024-06-28 | [2024-07-01](https://www.sec.gov/Archives/edgar/data/1798749/000179874924000039/tmb-20240625x8ka.htm) | Only a title in the signature was corrected |

That makes 54 of 60 in test 1, 51 of 60 in test 2, and 64 of 72 for the seven kinds on the page (cyberattack 3 of 6, restructuring 8 of
12). Both tests had failed anyway. But read that way cyberattack and restructuring are kinds with mistakes, too, and by the rule above they
would have to go. They are still on the page because what the page said of these six (kind, day of the filing, sentence) is what the
filing says, and what was missing can be shown without judging it: every 8-K event now names the later 8-K/As under its item, with day and
link, and says that they are not read. On December 23, 2026 that was the case for 48 of the 905 8-K events shown.

## Corrected after the tests

The events are judged by the rules of test 2, unchanged. What was added beside them are the later 8-K/As (above) and a line in the box of
a company when one of its filings could not be read. The line about the next report was corrected. On its first real day,
December 23, 2026, it called 7 reports overdue. Looked up one by one at the SEC, 4 of the 7 were wrong or in doubt:

- Two had been filed. The SEC's nightly file lacked them: that day it lacked 8 filings of 7 of the 4,313 companies. Every run now compares
  the nightly file with the SEC's index of all filings and reads the companies with a gap again.
- One company had become a foreign filer and owed no quarterly report.
- One could have moved to a group of filers with 30 more days.

"Overdue" is now said only after the last date that any US filer has, and never after a change to foreign forms or of the fiscal year. Tried on
12 days between June 2024 and September 2026, the corrected line called 190 reports overdue: 50 were filed later, 132 were never filed, and 8
times the company went on with another period, so the line was wrong or in doubt.

The title of a bankruptcy did not say whose it was. Companies use item 1.03 for a subsidiary's bankruptcy too: of the 19 bankruptcies on the page
on December 23, 2026, the quoted sentence names only subsidiaries in six (Amaze Holdings, Cambium Networks, EchoStar, Greenlane, Kartoon Studios,
Olenox). In its first days the Korean title said that the company itself had gone into bankruptcy, and the English one left it open. Both now say
"the company or a subsidiary". The program does not tell the two apart; the quoted sentence does.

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

## Late reports: odds, tested once and passed

When a company tells the SEC that its annual or quarterly report will be late (Form NT 10-K or NT 10-Q), the page says how likely the
report is to come by the end of the extra days that the SEC gives (15 for an annual report, 5 for a quarterly one), and within 90 days of its due
date. The odds are a count of how earlier notices of the same sort ended, moved by how the last 300 came out. The rules are in
`scripts/company_late.py`, the 6,048 notices of 2015 to 2024 on which they were made in `late_cases.csv`, the one test and its pass marks in
`late_preregistration.json`. All three were committed before the test.

The test was run once, on December 24, 2026, on every such notice of 2025 and 2026 whose 90 days were over: 1,175. (1,318 notices fit the rules, and
for 143 of them the 90 days had not passed. The registration had guessed about 1,290.) All were read. To pass, what the odds said and what came
could differ by at most 5 points in each of six comparisons:

| | Notices | By the end of the extra days: said | came | Within 90 days: said | came |
|---|---|---|---|---|---|
| All | 1,175 | 57.9% | 58.9% | 82.5% | 83.4% |
| Annual reports | 487 | 62.9% | 63.7% | 84.0% | 83.2% |
| Quarterly reports | 688 | 54.3% | 55.5% | 81.4% | 83.6% |

The largest difference is 2.2 points. The Brier score (the mean squared error, lower is better) is 0.190 for the first date and 0.107 for the second;
odds that know only the form get 0.242 and 0.139.

What this does not show:

- The odds are right on average, not for each company. Two small groups came out far from what was said: of the 24 notices given 20 to 40% for the
  first date 8% came (21% said), and of the 27 given 40 to 60% for the second date 63% came (47% said).
- They lean on the company's own words: whether it says it expects to file within the extra days.
- They say when a report comes, not whether it is right, and nothing about the share price.
- The due date is the legal one nearest to the notice, because the SEC's record tells a company's filer group of today and not of that day. Today's
  group gives another date for 78 of the 1,175. With those dates 16 answers for the first date would be different, 11 of them yes and 5 no.
  This was counted after the test and changes nothing in it.
- Those 78 came out worst. For the first date 52.1% was said and 43.6% came, against 58.3% and 60.0% for the other 1,097; within 90 days 78.1% and
  74.4%, against 82.8% and 84.0%. In most of them today's group gives a later date, so the odds were for a day that was too early. For a new
  notice the group is that of the day, and where the two dates differ no odds are written. So the live record leaves out the sort of notice on
  which the test did worst, and that should make it look better than the test.

After the test 20 of its notices, drawn at random, were read at the SEC: what the notice says, its period and the day of the report were right in all 20.

`late_test_cases.csv` has every notice of the test, `late_test_results.json` every number. The test is not repeated.

From then on `scripts/company_odds.py` writes the odds for each new notice before the report is in and scores them when their date has passed
(`late_forecasts.csv`, `late_outcomes.csv`). Rows are only ever added; `scripts/guard.sh` fails a change that removes or edits one. A notice whose
report came before the odds could be written gets none, nor does one whose due date is in doubt (12 of the 143 between the test and December 24, 2026,
the first day whose notices get odds). The page says how many notices since that day got none, and beside an open late report why it has none.
The rules stand in `scripts/company_late.py` and `scripts/company_text.py`; `company_odds.py --check` fails, and no odds are written, when either
is not the registered file.

## Chief executives and finance chiefs: tested once and failed

For large companies (at least $700 million of shares in public hands, about 1,880 companies) the page was to quote the sentence in which a company
itself says that its chief executive or its finance chief leaves or that a new one is named (8-K, item 5.02). The rules are in
`scripts/company_officers.py`; the one test and its pass mark, 54 of 60, are in `officers_preregistration.json`. Both were committed before the test.

**48 of 60 were right. The test failed, and nothing of this is on the page.** It was run once, on December 24, 2026. The rules read all 3,990 such
filings that these companies made from December 20, 2023 to December 19, 2024 and found 728 changes, of which 60 were drawn. In the 40 filings drawn from those
without a finding no change was missed. A second reader, another AI model of this project that did not write the rules, read 15 of the 60 without
seeing the first marks and called none of them wrong that the first had called right.

| No. | Filing | Taken for a change of the | What the filing says |
|---|---|---|---|
| 3 | [DiamondRock Hospitality Co, 2024-05-16](https://www.sec.gov/Archives/edgar/data/1298946/000129894624000077/drh-20240514.htm) | finance chief | The finance chief stays; only the task of principal accounting officer goes to somebody else. |
| 7 | [Macerich, 2024-02-23](https://www.sec.gov/Archives/edgar/data/912242/000091224224000024/mac-20240220.htm) | chief executive | A board seat. That Mr. Hsieh becomes chief executive on March 1 is told as a known date; the company had announced it on February 5. |
| 8 | [New York Community Bancorp (now Flagstar), 2024-06-04](https://www.sec.gov/Archives/edgar/data/910073/000091007324000139/nycb-20240604.htm) | chief executive | Mr. Otting goes on as chief executive and becomes chairman as well: the same person with a wider title. |
| 14 | [Workday, Inc., 2024-01-31](https://www.sec.gov/Archives/edgar/data/1327811/000132781124000024/wday-20240126.htm) | chief executive | The filing itself refers to the succession plan it had announced on December 20, 2022; one of two co-chiefs becomes the only one. |
| 16 | [GE HealthCare Technologies Inc., 2024-04-15](https://www.sec.gov/Archives/edgar/data/1932393/000193239324000027/gehc-20240409.htm) | chief executive | The head of the Imaging business, not of the company. |
| 21 | [Celanese Corp, 2024-03-14](https://www.sec.gov/Archives/edgar/data/1306830/000130683024000079/ce-20240312.htm) | chief executive | A director of Celanese becomes chief executive of 3M. |
| 31 | [Core Scientific, 2024-01-23](https://www.sec.gov/Archives/edgar/data/1839341/000119312524013078/d661343d8k.htm) | chief executive | A list of the directors after the bankruptcy plan. Mr. Sullivan was chief executive already. |
| 32 | [Macy's, Inc., 2024-02-02](https://www.sec.gov/Archives/edgar/data/794367/000079436724000010/n-20240202.htm) | chief executive | The filing itself says that this follows the succession plan announced in March 2023. |
| 38 | [Intel, 2024-12-05](https://www.sec.gov/Archives/edgar/data/50863/000005086324000180/intc-20241204.htm) | chief executive | A new director of Intel is interim chief executive of Microchip. |
| 42 | [Papa John's, 2024-08-05](https://www.sec.gov/Archives/edgar/data/901491/000162828024034527/pzza-20240731.htm) | finance chief | Mr. Thanawala was finance chief all along and interim chief executive beside it; he gives the second office up. The change of chief executive in the same filing is another entry. |
| 51 | [Hilton Grand Vacations Inc., 2024-03-28](https://www.sec.gov/Archives/edgar/data/1674168/000114036124016165/ef20025435_8k.htm) | finance chief | Mr. Mathewes stays finance chief and becomes president as well: the same person with a wider title. |
| 55 | [Raymond James, 2024-05-24](https://www.sec.gov/Archives/edgar/data/720005/000072000524000042/rjf-20240520.htm) | chief executive | The news is the new finance chief. That Mr. Shoukry is to become chief executive is only expected, part of a planned transition told before. |

9 of these 12 are wrong beyond doubt. In two of them, Workday and Macy's, the filing itself says that the succession was announced before, which the
registration names as a reason to call a mark false. The other 3 (numbers 7, 42 and 55) can be argued about; the second reader read one of them (55)
and called it wrong. The registration says that in doubt a mark is false. With all three counted as right it would be 51, still below 54.

The mark was not 54 from the start. The registration was committed on December 23, 2026 with 51 (`ee3025e`; its own text gives the day as
December 24) and raised to 54 on December 24, before the test, on the advice of the independent check (`874df01`). The strict count, 48, misses both
marks. The lenient one, 51, would have just met the first.

While the rules were written they read 10,556 other filings in six sets, and in each set that was new to them the same reader had called 92 to 94% right.
On this year it is 80%. Practice looked better than the test, which is why there was one.

These rules are not repaired and tried again on this year: its filings are seen now. New rules, however small the change, could be tested only on
filings made after those rules are committed. `python scripts/company_officers_test.py --check` fails if any of this appears on the page.

## What followed in the past

The percentages beside an event are counts of what happened within a year to companies with the same kind of event, 2015 to 2024:
14,858 cases at 7,380 companies, those that have since left the exchange included. "Usual" is the average company of the same size. They are not the odds
of any one company, and a company in trouble often has several events at once.

Every case behind a percentage on the page is in `cases/`, one table for each kind: the day, the company under its name of that day, its size,
what followed and when, and the link to the filing. The box names the five largest companies among them.
`python scripts/company_rates.py --check` counts the tables again and compares them with `base_rates.json`.

Cases are counted by the SEC form or the 8-K item that the company chose, not by reading. Of the 8-Ks that are read for the page, the rules find no
such event in about 1 of 100. What was read at the SEC on December 23, 2026:

| Read | Right | Not right |
|---|---|---|
| The 75 cases that the box names, five for each kind and size | 73 | 2 write-downs were only going to be looked into (Digirad 2017, Lannett 2018) |
| How long the 30 late reports among them took | 30 | |
| 24 of the bankruptcies that followed, drawn at random | 23 | 1 was a subsidiary's |
| 14 of the new auditors that followed, drawn at random | 13 | 1 was the second half of the change before |
| 24 restructurings or write-downs that followed one, drawn at random | 18 were another one | 4 made the same plan larger, 2 were about the same deal. So the page says "reported ... again", not "had another" |

**Counted twice until December 23, 2026.** An auditor that leaves and the new one that is named are often two filings. Both were counted, so that a
change of auditor seemed to be followed by another one within a year in 9.6%, 16% and 24% of cases (large, mid-size, small companies). Counted as
the page itself counts, one change until the next annual report, it is 1.3%, 3.8% and 7.4%. A bankruptcy, too, has more than one
filing: the petition, later the confirmed plan. Counted once, 7.4% instead of 12% of mid-size companies went bankrupt within a year of a late
quarterly report, and 6.6% instead of 9.8% after a late annual report. The mistake was found by naming the cases.

`base_rates.json` also has the kinds that the page does not judge, and there the change is larger: a bankruptcy seemed to follow 45% of 521
defaults within a year, and now follows 12%. 271 of these companies were bankrupt already when they reported the default, most of them on the same day.
Two bankruptcies are told apart by 730 days without such a filing, so a company that goes bankrupt again sooner counts once. A new auditor
that leaves before the next annual report is no second change, here as on the page.

## Company size, and amounts typed a thousand times too large

Large, mid-size and small follow the SEC's own limits for filers: $700 million and $75 million of shares in public hands, as the company
states them on the cover of its annual report. In the SEC's data some of these amounts are in the wrong scale, just as the company typed them:
Civista Bancshares has $351,125,166,000 there, while the words on the same cover say $351,125,166. So each amount is compared with three other
figures of the same company: the shares on the cover, total assets and its other years.

- Two of the three say that it is 1,000 or 1,000,000 times too large: it is divided. That was so for 474 of the 49,139 amounts that listed
  companies gave for 2012 to 2024.
- All three say that it is too small (111 amounts): the size is left unknown, because the shares of a company about to go bankrupt look the
  same. A large company can be among them: PTC Therapeutics has $3,350,589 in the data and $3,350,589,128 on the cover. Five amounts that are
  far too large for the company's assets, with no other year to compare, are left unknown, too.
- `size.json` keeps the typed amount beside each one that was changed.

100 divided amounts, drawn at random, were compared with the words on the cover: 88 are the amount stated there; 9 covers print an impossible
amount in words, too; one was not found; two are wrong, one of them enough to put the company in another group. A third wrong one was
found outside the draw: Jingbo Technology, which is not on the page, states $1,033,970,872 in words as well.

Before December 23, 2026 the amounts were taken as typed. 11 of the 4,313 companies stood in the wrong group, 8 of them among the large, and
the percentages beside events were up to 2 points off, most of them less than 1.

## Known limits

- Foreign companies that file 20-F, 40-F and 6-K are not covered: those forms carry no event numbers.
- The company picks the item number of its 8-K. A wrong number means a missed event.
- An amended 8-K (8-K/A) is named with day and link but not read. What a company adds or corrects that way, such as the damage from a
  cyberattack or a further plant to be closed, is not in our line, and an event told only in an 8-K/A is not shown at all.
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
| `late_preregistration.json` | Rules, results on 2015 to 2024, test and pass marks of the odds for late reports, committed before the test. Never changed |
| `late_cases.csv` | The 6,048 late notices of 2015 to 2024 on which those rules were made: due date, what the notice says, and how long the report took |
| `late_test_cases.csv`, `late_test_results.json` | The 1,175 notices of the one test, and its result. Never changed |
| `late_live.csv` | Every late notice since the test, answered or not. Rewritten by the program when a report comes |
| `late_forecasts.csv`, `late_outcomes.csv` | The odds as they were written before the report was in, and how each came out. Rows are only added |
| `officers_preregistration.json` | Rules, practice results, sample and pass mark of the one test on chief executives and finance chiefs, committed before it. Never changed |
| `officers_sample.json`, `officers_marks.json`, `officers_second.json`, `officers_results.json` | The 60 changes and 40 other filings of that test, the marks of both readers, each committed before the next step, and the result. Never changed |
| `base_rates.json`, `history.csv` | Counts of past cases, 2015 to 2024, and how each old filing was read (`scripts/company_rates.py`) |
| `cases/` | Every past case behind a percentage on the page, by name, with what followed and the link to the filing |
| `log.csv` | One row whenever the page starts to show an event, shows it closed or takes it back. Rows are only added |
| `read/` | What the rules read in each filing: marks and one quoted sentence, never the filing |
| `size.json` | Public float stated on the cover of the last annual report, for the size groups, with the typed amount where it was changed |
| `passages.json` | Sentences from real filings that the text rules must keep reading the same way |

`python scripts/company_events.py --check` compares the page's files with the log, the registered constants and the result of test 2.
