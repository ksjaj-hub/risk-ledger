# Test 1b result: failed (computed 2026-12-02)

Plan: `theme/preregistration2.json`. Method: `theme/test1/conditions-method.md`. Conditions: `theme/test1/conditions.json`
(commit 2beedc5, written before any pick). Every document link opened by the workflow: `theme/test1/link-check.json`.
Full output, day by day: `theme/test1/result-1b.json` (`scripts/theme_test1b_run.py --run`).

한국어 요약: 시험 1b는 탈락입니다. 표 A에서 80개월 중 월 메인이 있는 달은 16개월, 그중 정답과 맞은 달은
2개월(12%)로 기준 60%에 크게 못 미치고, 달력·문서 수·무작위 기준선보다도 낮습니다. 표 B도
1/22(5%)입니다. 메인 없는 날은 52%로 상한 50%를 넘었습니다. 문턱(1.0, 2.0)과
6개월 변화로 바꿔도, 정답을 한 달 앞당겨도 모두 탈락입니다.
이 결과는 공식으로 만든 조건에서 떨어진 것이고, 사람이 쓴 지금 카드 조건을 시험한 것은 아닙니다. 그건 12/7 그림자 운영이 시험합니다. 규칙과 계획은 고쳐서 다시 시험하지 않습니다.

| Run | Months with a month main | Matched | Rate | (a) calendar | (b) documents | (c) random | 2019-21 / 2022-25 | No-main days | Top card's share of matches | All bars |
|---|---|---|---|---|---|---|---|---|---|---|
| A/main | 16 | 2 | 12% | 19% | 19% | 20% | 0% / 29% | 52% | 50% | no |
| B/main | 22 | 1 | 5% | 27% | 27% | 19% | 0% / 9% | 55% | 100% | no |
| A/k1.0 | 23 | 3 | 13% | 22% | 43% | 23% | 9% / 17% | 51% | 33% | no |
| A/k2.0 | 13 | 2 | 15% | 8% | 8% | 20% | 0% / 40% | 52% | 50% | no |
| A/h6 | 14 | 3 | 21% | 14% | 14% | 19% | 11% / 40% | 52% | 67% | no |
| B/k1.0 | 27 | 2 | 7% | 33% | 41% | 22% | 7% / 8% | 54% | 50% | no |
| B/k2.0 | 19 | 2 | 11% | 26% | 21% | 19% | 0% / 22% | 55% | 50% | no |
| B/h6 | 21 | 3 | 14% | 24% | 19% | 17% | 9% / 20% | 55% | 67% | no |

Bars (all must hold, in Table A and in Table B): rate at least 60%; at least 10 points above each baseline; at least
55% in each half; no-main days between 10% and 50%; no card above 40% of the matched months. Not one bar holds in
either table's main run.

Reported, not judged:
- Truth one month earlier: Table A 2/16, Table B 2/22.
- Without the card that matched most: Table A t1b-15, 8% of 13 months; Table B t1b-28, 0% of 21 months.
- Month mains on a card outside the US: Table A 1, Table B 2.
- Days that are not Main (tier 1): Table A 95%, Table B 94%.

## What the failure says

- The rule is Main only when a condition changes. With formula conditions (v0 ± 1.5 s on monthly data), conditions
  change rarely: a card is Main on about one day in twenty, so most months have no month main at all.
- When a month main exists it is usually a different subject from the month's newspapers: in 2020-2021 the truth is
  Infectious Disease almost every month, while the rule's Main came from monetary, credit, election and fiscal cards.
- The calendar and document-count baselines, which use no conditions, do as well or better.

## What it does not test

This failure is of conditions made by formula (v0 ± k·s on official monthly data), not of the conditions people write
on today's cards. Those are tested by the shadow run from 2026-12-07. The rule and the plan are not changed and tested
again on this data.

## Where this run departs from the method (all known before the run, none changed after it)

- Treasury did not serve its yield files to the workflow (CSV and XML both 404; the market check fails the same way).
  The same daily 10-year par and real yields were read from the Federal Reserve's H.15, which republishes them.
- The Monthly Treasury Statements as served today carry no release date. Each says it is released on the 8th
  workday of the following month; that day is used for every month.
- FHFA: release dates come from the release pages (today's pages and, for 2015-2024, the old addresses found through
  the Internet Archive's index). Every release found from 2021 on is on the last Tuesday of the second month after the
  data month; five months of card 'Commercial and residential real estate' whose release was not found get that day,
  marked inferred in `conditions.json`.
- NBS: older English releases were found through the Internet Archive's index and read from www.stats.gov.cn. The
  70-city releases for November 2021 and March 2022 were not found, so those months are not judged for card
  'China regulatory/property risks' (Table B).
- Event documents: 'relief law' is read as the first appropriations act after opening that names the coronavirus
  (Public Law 116-260, 27 December 2020; a law named 'Impact Aid Coronavirus Relief Act' that is not an appropriation
  does not count). 'Rule naming China' is read as a final rule whose title or abstract names China (2023-06-14); the
  first rule found by full-text search (2023-05-23, Russia and Belarus sanctions) does not name China there.
- The method's table numbers the two cards opened 2023-10-20 the other way round from `fsr_cards.json`; cards are
  matched by label and opening date.
- The link check's date test misses the MM/DD/YYYY form, so three FHFA pages show "not found" though their date
  lines were read (`theme_test1b_series.fhfa_releases`).
