# Test 1b: how the 31 past cards get their conditions (draft for review, 2026-12-02)

Plan: `theme/preregistration2.json`. This file says how each past card's conditions, deciding dates and condition
changes are written. It is fixed before any condition is written and before any pick is computed. No card file
exists yet.

한국어 요약: 과거 카드 31장의 조건을 사람이 한 장씩 쓰지 않고, 카드마다 공식 통계 하나를 정해 같은 공식으로 기준선을
계산합니다. 조건 상태가 바뀐 날은 그 통계가 발표된 날이고, 근거 문서는 그 발표문입니다. 통계로 잴 수 없는 카드 다섯
장은 법·인증 같은 공식 문서 사건으로 조건을 정하고, 표에 그 문서 종류를 미리 적습니다. 한 장('정책 불확실성')은
잴 것이 없어 조건이 없습니다. 그래서 그 카드는 메인이 될 수 없습니다.

## Why a formula, not hand-written conditions

The rule's Main (tier 1) depends only on when a card's condition changes state. If conditions were written card by
card today, their thresholds would carry hindsight about when things happened. So each card gets one measure from an
official series, chosen in the table below, and one formula sets both of its conditions from data published before
the card opened.

## The formula (series cards)

- x: the measure as the agency publishes it, in the form named in the table (12-month change for price indexes;
  level for rates and indexes).
- v0: the last value published before the card's opening date.
- s: the standard deviation of the 3-month change in x over the 5 years before the opening date (13 weeks for
  weekly series; quarterly series use 1-quarter changes).
- Worsened condition: x is at or beyond v0 + 1.5 s in the risk direction. State "reached" or "not_reached".
- Resolved condition: x is at or beyond v0 − 1.5 s against the risk direction. State "met" or "not_met".
- A condition changes state only on a release, using the value in that release as first published. The
  `criteria_change` line has the release's own page as `doc` and its release date as `doc_date`.
- Deciding dates (tier 2): the series' scheduled release dates inside the card's open period, from the agency's
  release calendar or release archive.
- Revisions: where the agency archives each release (BLS CPI, FOMC statements, Treasury yields, EIA prices), the first
  published value is used. Where it does not, the current vintage is used and the card says so.

Constants (1.5, 3 months, 5 years) are fixed here for every card; they are not tuned.

## The formula (event cards)

Five cards are about events with no fitting series. Their conditions are the official documents named in the table,
known in kind on the opening date (an election certification, a law, a debt limit action). The document's date is the
change date; its scheduled date, where one was published before the opening, is the deciding date.

## Per card

| # | Card (opens) | Measure, source | Risk direction | Form |
|---|---|---|---|---|
| 1 | Trade frictions (2019-05-06) | Customs duties, Monthly Treasury Statement (Treasury) | up | 12-month sum |
| 2 | Fed policy risks (2019-05-06) | FOMC target range upper bound, FOMC statements (Fed) | change either way | level |
| 3 | China sharp slowdown (2019-05-06) | Real GDP, year on year, NBS quarterly release | down | quarterly |
| 4 | Global monetary policy efficacy (2019-11-15) | FOMC target range upper bound (Fed) | down | level |
| 5 | Market liquidity (2019-11-15) | OFR Financial Stress Index, funding category (OFR) | up | weekly mean |
| 6 | COVID-19 (2020-05-15) | New cases, weekly, CDC | up | weekly |
| 7 | Efficacy of global policy response (2020-05-15) | FOMC target range upper bound (Fed) | down | level |
| 8 | Corporate debt/credit cycle turn (2020-05-15) | OFR FSI, credit category | up | weekly mean |
| 9 | U.S. political uncertainty (2020-11-09) | Event: electoral votes counted by Congress (Congressional Record) | — | event |
| 10 | Corporate & SME stress/defaults (2020-11-09) | OFR FSI, credit category | up | weekly mean |
| 11 | Insufficient fiscal stimulus (2020-11-09) | Event: a federal relief law enacted (govinfo public law) | — | event |
| 12 | Vaccine-resistant variants (2021-05-06) | New cases, weekly, CDC | up | weekly |
| 13 | Sharp rise in real interest rates (2021-05-06) | 10-year TIPS real yield, Treasury real yield curve | up | monthly mean |
| 14 | Inflation surge (2021-05-06) | CPI-U all items, 12-month change, BLS | up | monthly |
| 15 | Persistent inflation; monetary tightening (2021-11-08) | CPI-U all items, 12-month change, BLS | up | monthly |
| 16 | China regulatory/property risks (2021-11-08) | NBS 70-city new home prices, number of cities falling month on month | up | monthly |
| 17 | Russian invasion of Ukraine (2022-05-09) | Brent spot price, EIA | up | monthly mean |
| 18 | Risk asset valuations/correction (2022-05-09) | OFR FSI, equity valuation category | up | weekly mean |
| 19 | Market liquidity strains and volatility (2022-11-04) | OFR FSI, volatility category | up | weekly mean |
| 20 | Higher energy prices (2022-11-04) | CPI-U energy, 12-month change, BLS | up | monthly |
| 21 | Banking-sector stress (2023-05-08) | Deposits, all commercial banks, H.8 (Fed) | down | weekly |
| 22 | U.S.-China tensions (2023-05-08) | Event: export-control or investment rules naming China (Federal Register) | — | event |
| 23 | Market liquidity strains and volatility (2023-10-20) | OFR FSI, volatility category | up | weekly mean |
| 24 | Commercial and residential real estate (2023-10-20) | FHFA House Price Index, 12-month change | down | monthly |
| 25 | Policy uncertainty (2024-04-19) | none | — | no condition; cannot be Main |
| 26 | Fiscal debt sustainability (2024-11-22) | Event: debt limit actions (Treasury letters to Congress, public law) | — | event |
| 27 | Middle East tensions (2024-11-22) | Brent spot price, EIA | up | monthly mean |
| 28 | Risks to global trade (2025-04-25) | Customs duties, Monthly Treasury Statement | up | 12-month sum |
| 29 | Geopolitical risks (2025-11-07) | Brent spot price, EIA | up | monthly mean |
| 30 | Higher long-term rates (2025-11-07) | 10-year Treasury par yield, Treasury | up | monthly mean |
| 31 | Persistent inflation (2025-11-07) | CPI-U all items, 12-month change, BLS | up | monthly |

Card 2 ("Fed policy risks") was cited in both directions in the May 2019 box (too restrictive, then too
accommodative), so any change of the target range counts as a change; no resolved or worsened side.

## Baselines with these cards

- (a) calendar only: the open card with the nearest deciding date ahead, from the dates above.
- (b) document count only: the open card with the most releases or event documents dated in the last 7 days.
- (c) random: exact, from the number of open cards.

## Weaknesses of this method

- One measure per card is narrow: a war card measured by the oil price says when energy moved, not when the war did.
- Weekly series (OFR, CDC, H.8) can change state more often than monthly ones, so their cards can be Main more often.
  The 1.5 s band is the same for all; it is not tuned to even this out.
- The measure for each card is still chosen by the writer, after the outcomes are known. The table is fixed here,
  before any value is fetched.
- OFR FSI categories are revised as the index is re-estimated; first releases are not archived.
- NBS releases are read from NBS English press releases; the 70-city count is computed from the release table.
- Data are read by GitHub Actions (this container cannot reach the agencies), and every release link is opened by the
  workflow and its date checked before the run.
