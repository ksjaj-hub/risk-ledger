# Rights in the input data

Read on 2026-11-27, before anything is sold. This is the maintainer's reading of published terms. **It is not legal
advice**, and where a paid service depends on a point below, the owner of the data or a lawyer has the last word.

## Why this page exists

The ledger is free and public today. The plan is to charge for alerts later. Terms that are harmless for a free
personal project can forbid the same use in a paid one, so every input was checked against its owner's terms.

## What the terms say

| Input | Used for | Owner | What the owner's terms say | Usable in a paid service as it stands? |
| --- | --- | --- | --- | --- |
| VIX (`VIXCLS`) | score, part 1 | Cboe | FRED API terms: "Before using data series owned by third parties for anything other than your own personal use, you must contact the data owner to obtain permission." | No. Needs Cboe's permission or a licence. |
| ICE BofA high-yield spread (`BAMLH0A0HYM2`) | score, part 2 | ICE Data Indices | Same FRED clause. The value is already withheld from records; the level derived from it is still a use of the data. | No. Needs ICE's permission or a licence. |
| S&P 500 (`SP500`) | score, part 5 | S&P Dow Jones Indices | Same FRED clause. | No. Needs S&P's permission or a licence. |
| Chicago Fed NFCI (`NFCI`) | score, part 4 | Federal Reserve Bank of Chicago | The Bank's legal notice allows reproduction "provided that reproduction is not for the purpose of private and/or commercial gain" and with credit to the Bank. A regional Reserve Bank is not a federal agency, so its work is not automatically free of copyright. | Doubtful. Needs the Bank's permission. |
| 10-year minus 3-month Treasury yield (`T10Y3M`) | score, part 3 | US Treasury figures, spread computed by the St. Louis Fed | Treasury yields are a US government work. | Yes, when read from the Treasury or the Federal Reserve Board directly. |
| Moody's Baa spread (`BAA10Y`) | considered as a replacement for part 2 in research round 5 | Moody's | FRED marks it "Copyrighted: Citation Required". The series note says Moody's information "may not be copied or otherwise reproduced, repackaged, further transmitted". | No. **It is not the clean replacement it was taken for on 2026-11-27.** |
| FRED itself (the delivery route for all of the above) | every fetch | Federal Reserve Bank of St. Louis | The legal page says FRED content may not be "incorporated in any other database or compilation or sold in any form" without the Bank's permission, and its summary of prohibited uses includes selling FRED data. | Not as the route for a paid service. Government series should be read from the agency that publishes them. |
| OFR Financial Stress Index | benchmark in round 4; candidate input in round 8 | Office of Financial Research (US Treasury) | OFR legal notice: "No copyright may be claimed for any work on this website that was created by a federal employee"; "credit is requested if you reproduce or copy any such work". The notice does not say whether the 33 market variables behind the index are third-party; only the published index and its parts are used here. | Yes, with credit to OFR. Worth one email to OFR to confirm for a paid service. |
| Brent spot (EIA), Treasury yields, federal funds target, exchange rates (Federal Reserve Board H.15, H.10) | market price check | US government bodies | Government works. | Yes, when read from the agency directly, not through FRED. |
| BLS release calendar (bls.ics) and BLS public data API; FOMC meeting calendar and statements (federalreserve.gov) | home "Coming up" dates, settling the short questions (from 2026-12-01) | US government bodies | Government works (17 U.S.C. 105); read straight from the agencies, not through FRED. BLS API terms of service (bls.gov/developers/termsOfService.htm, revised 2023-08-30), read by the pre-merge check on 2026-12-01: no limit on commercial use; anyone using API data must state the date it was retrieved and "BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov." The questions page prints both under every result settled from the API. Version 1 is used without a key (25 requests a day; settling uses about one a run). | Yes, with that statement shown. |
| Kenneth R. French Data Library | sector sensitivity, waves, research | Fama and French | Not read yet. | Unknown. To be read before sector scores are part of a paid product. |
| SEC company list (`company_tickers.json`) and each company's industry code (SIC, `data.sec.gov/submissions`) | home ticker box: company names and industry (from 2026-12-02, `scripts/ticker_sectors.py`) | US Securities and Exchange Commission | Government work; read straight from the SEC with a declared User-Agent under its fair-access rule. | Yes. |
| Kenneth R. French Data Library, SIC ranges of the 49 industries (`Siccodes49`) | home ticker box: which sector a company belongs to; the ranges are stored in `aids/tickers.json` (from 2026-12-02) | Kenneth R. French | Not read yet. Credited on the page as "French industry group". | Unknown. To be read, with the row above, before the ticker box is part of a paid product. |
| SPDR sector fund net asset values (State Street) | shadow breadth record | State Street | Not read yet. | Unknown. Used only in an unpublished-rule shadow record. |

Sources read: https://fred.stlouisfed.org/docs/api/terms_of_use.html , https://fred.stlouisfed.org/legal/ ,
https://fred.stlouisfed.org/series/BAA10Y , https://www.financialresearch.gov/legal-notices/ ,
https://www.financialresearch.gov/financial-stress-index/ , https://www.chicagofed.org/utilities/legal-notices .
The FRED API terms and the first part of the FRED legal page were read word for word; the end of the FRED legal page
and the end of the Chicago Fed notice were read in summary only.

## What follows from it

1. **Four of the five parts of the score cannot be sold as they stand**, and neither can the Baa replacement. This
   does not make today's free, credited, public ledger wrong, but it has to be settled before the first payment.
2. There are only two ways out: **permission or a licence** from Cboe, S&P, ICE and the Chicago Fed, or **a rule
   that runs on US federal government publications only**.
3. The second way was tested in research round 8 (plan `research/v4/preregistration8.json`, fixed before the run;
   results `research/v4/results8.json`): the same five-part rule with the OFR index's Volatility, Credit, Equity
   valuation and Funding parts in place of VIX, the high-yield spread, the S&P 500 fall and NFCI.
   **It did not pass, and v3 stays.** On 2007-01 to 2026-09 (4,967 days):

   | Check fixed in advance | Result | |
   | --- | --- | --- |
   | 10% fall within 63 days: no more than 0.01 below v3 | 0.636 against 0.625 | passed |
   | 5% fall and VIX 30: no more than 0.02 below v3 | -0.016 and -0.053 | failed |
   | Each state followed by more falls than the one below | Calm 11.9%, Guarded 20.8%, Watch 4.1%, Elevated 19.3%, Stress 42.5% | failed |
   | State changes no more than 25% above v3 | 8.6 a year against 12.4 | passed |
   | Same or neighbouring state as v3 on 90% of days | 96.3% (same state 64.3%) | passed |

   It also reached Elevated later than v3 in 2018 (December against February), 2020 (10 March against 27 February)
   and 2022 (March against January). The OFR total on its own failed as well.
4. So there is no free swap. What is left: **permission or a licence** from Cboe, S&P Dow Jones Indices, ICE Data
   Indices and the Chicago Fed; or **keeping the score out of what is sold**, so that the paid product rests on the
   event cards, which are built from government and company filings. Four cards name a score input in a condition
   (the Fed, private credit, AI buildout and Iran cards) and would need those lines read from a government source.
   A different government-only rule could be tried, but rounds 1 to 8 give little reason to expect one to pass, and
   trying until something passes is exactly what the fixed plans are there to prevent.
5. Whatever is chosen, fetching should move from the FRED API to the publishing agencies before anything is sold.

## Second reading, 2026-11-30: every source, checked against a paid launch

Same caveat: a reading of published terms, **not legal advice**. Long pages were read word for word only for their
first part; where a point rests on a summary it says so. The full table with links, in Korean, is in the project's
"자료 이용 조건 점검" document.

### What changed since the first reading

| Input | First reading | Now |
| --- | --- | --- |
| VIX | "needs Cboe's permission" (from the FRED clause) | Cboe's own terms read. Website materials: "one copy ... for your personal non-commercial use"; no derivative work "(for example, a financial product, service or index)" without written consent. The index FAQ says end-of-day data is fee liable: "we consider End of Day data the same as delayed data." **The records publish the VIX close every day (`publish_value: true`), which appears to be outside these terms even while the ledger is free; Cboe has not been asked.** |
| ICE BofA high-yield spread | "needs ICE's permission" | ICE Data Indices terms section 10(a): index data "cannot be redistributed or published in any form to any third party" without written consent; a subscriber's own use is internal only. Derived data from index values is allowed to subscribers under conditions, so a license is the only route. |
| S&P 500 | "needs S&P's permission" | Unchanged. S&P's licensing page was read in summary only; end-of-day, historical and derived data licensing is handled by S&P (index_services@spglobal.com, per CME's FAQ). |
| FRED as the route | "not as the route for a paid service" | Confirmed: the general license is "solely for your personal, non-commercial use", and FRED content may not be "incorporated in any other database or compilation or sold in any form". `market_check.py` reads government series **through the FRED API**; `market/README.md` reads as if they came from the agencies. Fetch from the Federal Reserve Board (H.15, H.10), the Treasury and EIA directly, and compute `T10Y3M` and the 5-year breakeven from H.15 yields. |
| Kenneth R. French Data Library | not read | Read. The page states no terms of use and no copyright line at all. The underlying returns come from CRSP, a licensed commercial database. **Unknown, not allowed**: ask before sector sensitivity or waves are part of what is sold. |
| SPDR fund NAV files (State Street) | not read | Read. Site terms forbid copying or redistributing beyond personal printouts and forbid derivative works. Not usable in a product; the shadow breadth record publishes a number derived from them. |
| Yahoo Finance (research branch, index closes) | not listed | Terms 2.4(i): no collecting data "using any automated means" without permission; 2.5: no access "for any commercial purpose"; 2.8: no reproduction or distribution without written permission. Do not rerun the fetch; no values are in the repository. |
| GitHub Pages (hosting) | not listed | "not intended for or allowed to be used as a free web-hosting service to run your online business, e-commerce site, or ... commercial software as a service". The site has to move before payments are taken. |

### Sources that are clean for a paid service

SEC EDGAR filings ("free to access and reuse"; at most 10 requests a second, declare a user agent), the Federal
Reserve Board ("in the public domain ... may be copied and distributed without permission", cite the Board), EIA
(public domain, cite with date), BLS and BEA (public domain), OFR (credit requested), Eurostat (commercial reuse
allowed with the source; **not** for its non-EU data such as US, Japan or China figures), Japan's Cabinet Office
and e-Stat (commercial use permitted, cite), the ECB (free reuse with the source quoted; read in summary only).

### Sources with conditions

- BIS statistics: unrestricted, provided that in a commercial product "their inclusion ... will not result in any
  additional charge to subscribers". Fine for facts on free cards; not as a paid feature of its own.
- IMF data: "For any potential commercial reuse of IMF Data, email copyright@imf.org to request permission."
- Bank of Japan: copying "for commercial purposes" needs prior contact (post.prd8@boj.or.jp).
- National Bureau of Statistics of China: data may be downloaded and used; reprinting is for "news or free public
  information" with the prescribed credit line. Unclear for a paid product.
- Kalshi: developer terms need written permission to store or share data and to mention Kalshi in promotion.
  Polymarket's terms of use were not found and not read.

Cards cite these as facts with a link, which is a much smaller use than republishing a dataset. The conditions
above matter if a table or chart of the source's figures is ever shown.

### Still in the public repository

1. The VIX close and the NFCI value in every file under `records/us/` and in `docs/data.json`. Going forward they
   can be withheld like the other two; the files already written are timestamped and chained, so removing them is
   the owner's decision.
2. A few real values in `tests/fixture/*.csv`. Small; replace with made-up numbers.
3. Day-by-day levels (0 to 3) derived from VIX, the S&P 500, the ICE spread and NFCI since 1990 in
   `backtest/*/daily.csv` and `research/v4/daily.csv`. They cannot be turned back into the source values, but
   whether that is allowed is unknown; ask together with the license question.

### Not read

License fee schedules (none is public; Cboe, S&P and ICE quote on request), Polymarket, the individual notices of
the Treasury, GAO, USTR, the White House, the Bank of England and the People's Bank of China, the eight academic
sources used only in research (AAII, NAAIM, Shiller, Ritter, Baker-Wurgler, geopolitical risk, policy uncertainty,
the Jorda-Schularick-Taylor database), Cloudflare and Google Fonts.

Sources read on 2026-11-30: https://www.cboe.com/terms , https://www.cboe.com/use-of-content ,
https://www.cboe.com/us/indices/faq/ , https://cdn.cboe.com/resources/us/indices/Information_License_Request_Form.pdf ,
https://www.ice.com/publicdocs/IDI_-_Terms_and_Conditions_for_the_Index_Data_and_Custom_Index_Services.pdf ,
https://fred.stlouisfed.org/legal/ , https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html ,
https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html ,
https://www.ssga.com/footer/terms-and-conditions ,
https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits ,
https://www.sec.gov/about/webmaster-frequently-asked-questions , https://federalreserve.gov/disclaimer.htm ,
https://www.eia.gov/about/copyrights_reuse.php , https://www.bls.gov/opub/copyright-information.htm ,
https://bea.gov/help/faq/147 , https://ec.europa.eu/eurostat/help/copyright-notice ,
https://www.bis.org/terms_statistics.htm , https://www.imf.org/en/about/copyright-and-terms ,
https://www.boj.or.jp/en/about/copyright.htm , https://www.cao.go.jp/en/notice-e.html ,
https://www.e-stat.go.jp/en/node/308 , https://www.stats.gov.cn/english/nbs/200701/t20070104_59236.html ,
https://www.newyorkfed.org/privacy/termsofuse .

## Decision, 2026-11-30

The owner decided two things after the second reading:

1. **The score is a free reference, not part of what is sold.** Membership is built on the event cards, company
   filings and the alerts drawn from them (`docs/alerts.html` says so). The score keeps its five inputs and rule v3;
   nothing about how it is computed changed.
2. **Values of third-party series are no longer shown.** `rights/withhold.json` lists them. `collect.py` writes only
   the step for those components from now on, whatever the rule's `publish_value` says (rule files are append-only);
   `build_site.py` leaves the values out of the record the page shows, including older records; `market_check.py`
   keeps only the step for ledger readings; card readings give steps or percent changes. The three records written
   before the decision keep their values, because the guard forbids changing them and they are chained.

Still open: whether the score may be shown at all, even free, without the owners' permission (VIX, ICE, S&P,
Chicago Fed). Showing a step derived from their data is a derived use under the Cboe and ICE terms read above.

## Market check moved off FRED, 2026-11-30

`market_check.py` now reads every government series from the body that publishes it (`scripts/gov_sources.py`):
Treasury yield curves (nominal and real) from the U.S. Treasury, the target range from the New York Fed's effective
federal funds rate file, yen and yuan per dollar from the Federal Reserve Board's H.10 pages, and Brent from EIA. The
5-year breakeven is computed here from the two Treasury curves. Before the switch, a one-off run set all ten series
against FRED's copy over 250 common days: no value differed. The workflow no longer passes the FRED key to it.

FRED is still the route for the score's inputs in `collect.py` (VIX, ICE high-yield spread, NFCI, S&P 500, and the
Treasury series it uses). The third-party ones need the owners' answer first (draft inquiries to Cboe and ICE were
written on 2026-11-30); the government ones can move the same way.
