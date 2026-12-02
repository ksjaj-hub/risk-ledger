# Test 1b: how the 31 past cards get their conditions (fixed 2026-12-02, before any card is written)

Plan: `theme/preregistration2.json`. This file fixes how each past card's measure, conditions, deciding dates and
condition changes are made. It was written before any value was fetched and before any card or pick exists.
Append-only once merged (`scripts/guard.sh`).

한국어 요약: 과거 카드 31장의 조건을 사람이 쓰지 않고 규칙으로 만듭니다. 카드의 측정 통계는 그 카드에 고정된 EMV
분야의 기본 통계(표 A)로 정합니다. 모든 통계는 월 단위로 맞추고, 개장 전 5년 자료로 같은 공식의 문턱을 계산합니다.
문턱을 넘은 뒤에는 개장 때 값까지 돌아와야 상태가 풀립니다. 작성자가 고른 통계 표(표 B)로도 똑같이 돌려서, 두 표
모두에서 통과해야 통과로 적습니다. 상수를 바꾼 민감도는 판정 없이 따로 보고합니다.

## Two tables, both must pass

- Table A (primary, by rule): each card's measure is the default statistic of the EMV category the card is mapped
  to in `theme/preregistration2.json` (card_to_category). The writer chooses nothing per card.
- Table B (check): the writer's per-card choice, kept because a category default can be a poor measure of a
  particular card.
- Test 1b is recorded as passed only if every pass bar of `preregistration2.json` holds with Table A and with
  Table B. Both results are published.

## The formula

- Monthly only. Every series is turned into one value per month: the monthly mean for daily and weekly series, the
  monthly sum for weekly counts (CDC cases), the month's value for monthly series, the end-of-month value for the
  FOMC range, the 12-month change or 12-month sum where the table says so.
- A weekly value that spans two months belongs to the month of the week's last day.
- NBS publishes industrial value added for January and February together: that value is February's, and January has
  no value.
- A month's value is judged once, on its decision date: the release date of the agency's first publication of that
  month's value (monthly series), or the first business day after the month ends (daily and weekly series, whose
  last value for the month is out by then). The `criteria_change` line has that release's page (or the agency's data
  page for daily and weekly series) as `doc` and the decision date as `doc_date`.
- v0: the last monthly value whose decision date is before the card's opening date.
- s: the standard deviation of 3-month changes of the monthly value over the 60 months before the opening.
  If fewer than 8 three-month changes exist in that window (a series that did not exist), the card has no
  condition from that series.
- Worsened condition: becomes "reached" when the value is at or beyond v0 + 1.5 s in the card's risk direction;
  returns to "not_reached" only when the value is back at or behind v0.
- Resolved condition: becomes "met" when the value is at or beyond v0 − 1.5 s against the risk direction; returns
  to "not_met" only when the value is back at or beyond v0.
- Risk direction: the direction the card's label names; where it names none, the direction the box text names first
  for that risk (card 2, "Fed policy risks": "overly restrictive", up).
- Deciding dates (tier 2): the decision dates of the card's series inside the card's open period.
- First releases: where the agency keeps each release (BLS CPI, FOMC statements, Treasury yields, EIA prices, MTS),
  the first published value is used; otherwise the current vintage, and the card says so.

Constants (1.5, 3-month changes, 60 months, 8 changes) are fixed here for every card.

## Event cards

A card whose category default is an event (Table A: card 9; Table B: cards 9, 11, 22, 26) has one condition: the
named official document. Its date is the change date; a date for it published before the opening is its deciding
date. Which side each event condition is on, and what counts:

- Card 9 (both tables): resolved, "met" when Congress completes the count of electoral votes.
- Card 11 (Table B): resolved, "met" when the first federal relief law after opening is enacted (govinfo public law).
- Card 22 (Table B): worsened, "reached" on the first final rule after opening; later rules do not change it again.
- Card 26 (Table B): two conditions. Worsened, "reached" on the first Treasury letter to Congress after opening that
  announces extraordinary measures. Resolved, "met" on the first public law after opening that raises or suspends
  the debt limit. Only the first document on each side counts.

## Table A: category defaults

| EMV category | Default statistic, source | Risk direction unless the label says otherwise |
|---|---|---|
| Macro – Inflation | CPI-U all items, 12-month change, BLS | up |
| Macro – Interest Rates | 10-year Treasury par yield, monthly mean, Treasury | up |
| Monetary Policy | FOMC target range upper bound, end of month, Federal Reserve | from the label or box |
| Macro – Broad Quantity Indicators | Industrial production, 12-month change, of the card's country (China: NBS value added of industry) | down |
| Infectious Disease | New cases, CDC, monthly sum | up |
| Macro – Other Financial Indicators | OFR Financial Stress Index, monthly mean | up |
| Financial Crises | Deposits, all commercial banks, H.8 monthly, Federal Reserve | down |
| National Security Policy | Brent spot price, monthly mean, EIA | up |
| Trade Policy | Customs duties, 12-month sum, Monthly Treasury Statement | up |
| Elections and Political Governance | Event: the electoral vote count in Congress (Congressional Record) | — |
| Government Spending, Deficits, and Debt | Federal deficit, 12-month sum, Monthly Treasury Statement | from the label |
| Housing and Land Management | FHFA House Price Index, 12-month change | down |
| Energy and Environmental Regulation | CPI-U energy, 12-month change, BLS | up |
| Other Regulation, none | no default: the card has no condition and cannot be Main | — |

## Both tables per card

| # | Card (opens) | Category | Table A measure | Table B measure |
|---|---|---|---|---|
| 1 | Trade frictions (2019-05-06) | Trade Policy | customs duties | customs duties |
| 2 | Fed policy risks (2019-05-06) | Monetary Policy | FOMC range, up | FOMC range, up |
| 3 | China sharp slowdown (2019-05-06) | Broad Quantity | NBS industry value added, down | NBS industry value added, down |
| 4 | Global monetary policy efficacy (2019-11-15) | Monetary Policy | FOMC range, down | FOMC range, down |
| 5 | Market liquidity (2019-11-15) | Other Financial | OFR FSI | OFR FSI volatility category |
| 6 | COVID-19 (2020-05-15) | Infectious Disease | CDC cases (short history: no condition) | CDC cases (no condition) |
| 7 | Efficacy of global policy response (2020-05-15) | none | no condition | Fed total assets, H.4.1 monthly mean, down |
| 8 | Corporate debt/credit cycle turn (2020-05-15) | Other Financial | OFR FSI | OFR FSI credit category |
| 9 | U.S. political uncertainty (2020-11-09) | Elections | event: electoral count | event: electoral count |
| 10 | Corporate & SME stress/defaults (2020-11-09) | Other Financial | OFR FSI | OFR FSI credit category |
| 11 | Insufficient fiscal stimulus (2020-11-09) | Government Spending | federal deficit, down | event: a federal relief law enacted |
| 12 | Vaccine-resistant variants (2021-05-06) | Infectious Disease | CDC cases | CDC cases |
| 13 | Sharp rise in real interest rates (2021-05-06) | Interest Rates | 10-year par yield | 10-year TIPS real yield |
| 14 | Inflation surge (2021-05-06) | Inflation | CPI | CPI |
| 15 | Persistent inflation; monetary tightening (2021-11-08) | Inflation | CPI | CPI |
| 16 | China regulatory/property risks (2021-11-08) | Other Regulation | no condition | NBS 70-city new home prices, cities falling month on month |
| 17 | Russian invasion of Ukraine (2022-05-09) | National Security | Brent | Brent |
| 18 | Risk asset valuations/correction (2022-05-09) | Other Financial | OFR FSI | OFR FSI equity valuation category |
| 19 | Market liquidity strains and volatility (2022-11-04) | Other Financial | OFR FSI | OFR FSI volatility category |
| 20 | Higher energy prices (2022-11-04) | Energy | CPI energy | CPI energy |
| 21 | Banking-sector stress (2023-05-08) | Financial Crises | H.8 deposits | H.8 deposits |
| 22 | U.S.-China tensions (2023-05-08) | National Security | Brent | event: first export-control or investment rule naming China (Federal Register) |
| 23 | Market liquidity strains and volatility (2023-10-20) | Other Financial | OFR FSI | OFR FSI volatility category |
| 24 | Commercial and residential real estate (2023-10-20) | Housing | FHFA HPI | FHFA HPI |
| 25 | Policy uncertainty (2024-04-19) | none | no condition | no condition |
| 26 | Fiscal debt sustainability (2024-11-22) | Government Spending | federal deficit, up | event: debt limit actions (Treasury letters, public law) |
| 27 | Middle East tensions (2024-11-22) | National Security | Brent | Brent |
| 28 | Risks to global trade (2025-04-25) | Trade Policy | customs duties | customs duties |
| 29 | Geopolitical risks (2025-11-07) | National Security | Brent | Brent |
| 30 | Higher long-term rates (2025-11-07) | Interest Rates | 10-year par yield | 10-year par yield |
| 31 | Persistent inflation (2025-11-07) | Inflation | CPI | CPI |

## Baselines with these cards

- (a) calendar only: the open card with the nearest deciding date ahead.
- (b) document count only: the open card with the most decision dates or event documents in the last 7 days.
- (c) random: exact, from the number of open cards.

## Reported, not judged

The match rate with the truth shifted one month earlier (the month main of month m set against the truth of month
m−1), for both tables. The full run repeated with 1.0 and 2.0 in place of 1.5, and with 6-month changes in place of 3-month changes, for
both tables. If test 1b passes at 1.5 but not at 1.0 or 2.0, the results will say the pass is unstable.

## Weaknesses

- Main always rests on the previous month's data, while the truth is the current month's newspapers, so the rule is
  about a month behind the truth by construction. A comparison with the truth shifted one month earlier is reported,
  not judged.
- Decision dates fall early in each month and the bands make changes rare, so the bar "no main theme on 10% to 50%
  of days" may fail because of this method rather than the rule.

- The test uses conditions made by formula; the live cards use conditions written by people. Passing says the rule
  works on formula conditions, not that it works on the live cards as written.
- One measure per card is narrow: a war card measured by the oil price says when energy moved, not when the war did.
- Table B is the writer's choice, made after the outcomes are known. Table A removes that choice but uses category
  defaults that can fit a card badly.
- Cards with no condition (Table A: 6, 7, 16, 25) can never be Main, so they can never miss; that helps the rate.
- OFR FSI is re-estimated, and its first releases are not archived; the current vintage is used.
- NBS values come from NBS English press releases.
- Data are read by GitHub Actions (this container cannot reach the agencies); every release link is opened by the
  workflow and its date checked before the run.
