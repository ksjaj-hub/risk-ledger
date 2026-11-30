# Own-indicator search (round 5)

A search for an indicator that knows something the price and the VIX do not. Everything here was fixed before any
candidate was judged; the last period (2020 on) was read once.

## What is measured

E: among days on which price and VIX read the same (same tenth of VIX rank, same band of fall from the 252-day high,
same band around the 200-day average), how often a day that was followed by a fall had a higher candidate value than
a day that was not. 0.5 means the candidate adds nothing.

- Fast clock (daily and weekly data): a close 10% or more below today's within 63 trading days.
- Slow clock (monthly and quarterly data): 20% or more within 252 trading days.
- Chance: the candidate is slid along its own whole record 2,000 times.
- Three periods in turn, pass marks p ≤ 0.10, then 0.02, then 0.10. Periods depend on when a candidate's record begins.

The reason for every criterion is in `preregistration.json` (`criteria_and_why`). The criteria themselves were tested
on about 7,100 made-up signals first; the summary is in `criteria_were_tested_first`.

## Files

| File | What it holds |
|---|---|
| `catalog.json` | Every candidate with its definition, direction, source and basis; families already closed; what cannot be tested and why |
| `preregistration.json` | Outcomes, periods, pass marks, the reason for each |
| `build.json`, `series_manifest.csv` | What was built for each candidate (no outcome read). The rank series themselves (`series/`, 75 files) are not committed, see below; the manifest lists each file's rows, first and last day and sha256 as judged |
| `results_references.json` | Price-only clones and indicators seen in earlier rounds, as a check of the procedure |
| `results_screen.json`, `results_confirm.json`, `results_holdout.json` | The three stages for the 52 candidates |
| `results_diagnose.json` | A harder look at the one candidate that passed, run after the holdout; it cannot add a pass |
| `panel_*.json` | The same for seven candidates across 36 countries |
| `text_*.json`, `build_text.json`, `results_*_text.json` | Candidates made from FOMC minutes and the Beige Book |
| `stability_docs.json`, `build_stability.json`, `results_*_stability.json` | Candidate made from Fed, ECB and Bank of Japan stability reports |
| `filing_tone.csv`, `build_filings.json`, `results_screen_filings.json` | Candidate made from the tone of 10-K and 10-Q text (21,630 filings of 300 companies) |
| `build_addendum.json`, `results_*_addendum.json` | Household equity share, added after the others were judged |
| `results_diagnose2.json` | The passing candidate with other windows, more delay and the fast outcome; it cannot add a pass |
| `build_blocked.json`, `results_*_blocked.json` | Survey sentiment, Baker-Wurgler sentiment, equity share in new issues (judged on a local machine, see Limits) |
| `build_flows.json`, `results_screen_flows.json` | Equity fund buying from the Fed's Z.1 accounts |
| `shadow.csv` | One reading of the two surviving candidates, taken 2026-11-29; not continued |

## How it is run

`stage.txt` names a script and its arguments on each line. Pushing that file runs the lines in order in one GitHub
Actions job (`.github/workflows/own.yml`), which commits what it wrote under `research/`. Blank lines and lines starting with `#`
are skipped. Since the search closed (2026-11-30) the file holds only a note, so a push that touches it runs nothing.

The rank series a stage reads (`research/own/series/`) are not committed, so a rerun must build before it judges, in
the same job or on the same machine: for example a `stage.txt` of `own_run.py build` then `own_run.py screen`. They
were committed while the search ran and were taken out on 2026-11-30: a rank of a single series against its own past
is close to a copy of that series, and the terms we read do not allow republishing (Yahoo: no reproduction or
distribution without written permission; FRED: series owned by third parties, such as the VIX or the Michigan survey,
need the owner's permission beyond personal use). Every file can be rebuilt from the sources with the commands below.
A rebuild on a later day adds rows and picks up revisions, so its hashes will differ from the manifest; rows up to the
manifest's last day should match where the source was not revised. The multi-line form of the workflow was checked
only as a shell loop, not by a run in Actions, because every stage had already been run.

    own_run.py build | references | screen | confirm | holdout | diagnose | diagnose2 | shadow
    own_run.py screen text      (a later batch, same rules, own result files; batches: text, stability, filings, addendum, blocked, flows)
    own_panel.py build | noise | screen | confirm | holdout
    own_text.py probe | build | probe3 | build3
    own_filings.py fetch | build
    own_addendum.py build
    own_blocked.py build | flows | aaii FILE
        build needs OWN_PRIVATE, a folder. It fetches the Baker-Wurgler file from the authors' repository itself.
        The AAII history has to be downloaded in a browser (https://www.aaii.com/files/surveys/sentiment.xls) and
        converted with `own_blocked.py aaii sentiment.xls`. Hashes of the files used are in the script's header.

The holdout stages refuse to run a second time.

## Where it ended (2026-11-29)

68 candidates were judged: 52 on the US market, 7 across 36 countries, 3 from central-bank text, 1 from filing tone, 1 addendum, and 4 from sources that refuse scripted downloads (fetched in a browser at the owner's request).

| Verdict | Candidates |
|---|---|
| Publishable | C12a `red_zone_business` (Greenwood, Hanson, Shleifer, Sorensen 2022): 0.71 (p 0.09), 0.85 (p 0.0005), 0.89 (p 0.026). A published idea on free data, not ours. |
| Shadow record | X5 `emerging_lag_126`: 0.76 (p 0.0005), 0.68 (p 0.09) |
| Not confirmed | The other 66. Those that passed two stages and failed the last: C6a (0.49), X1 (0.35), H1 household equity share (0.29). T3 stability reports: 0.87 then 0.71 (p 0.13). |

What weakens the one pass: two falls in the last period; neither part passes alone; its first-stage p was 0.092 and a
second draw gave 0.114; a two- or four-year window fails the first stage; before 1990 it says nothing about falls within
three months (0.42); the same idea across 36 countries failed its screen (0.58, p 0.32).

The batch from blocked sources (`own_blocked.py`, results in `results_*_blocked.json` and `results_screen_flows.json`):

| Candidate | Result |
|---|---|
| B1 AAII bullish minus bearish | Screen 0.48 (p 0.53): fails |
| B3 equity fund buying (Fed Z.1, in place of ICI, whose history is a paid subscription) | Screen 0.54 (p 0.36), from 1990 0.55 (p 0.32): fails |
| B4 Baker-Wurgler sentiment | Screen 0.58 (p 0.37), from 1990 0.81 (p 0.049); confirmation 0.81 (p 0.08): fails. Last period not read |
| B5 equity share in new issues | Screen 0.42 (p 0.68), from 1990 0.55 (p 0.39): fails |
| B2 NAAIM exposure | Not tested: the publisher requires permission for commercial use |

The AAII and Baker-Wurgler files and the three rank series made from them are not in this repository.

Nothing we built ourselves passed: market-structure measures, SEC filing counts, central-bank text, filing tone.

## Decision (2026-11-30)

The owner chose to keep this as a research record only: the passing candidate is neither shown on the page nor
recorded going forward. `shadow.csv` holds the single reading taken on 2026-11-29 and is not continued.

## Sources

Each paper below was looked up on 2026-11-30 and its title, authors, journal and year were matched against a
bibliographic record or the publisher's page (the link). That confirms the paper exists as cited; it does not mean we
replicated the paper. Where the basis says "our reading" or "practitioner lore" in `catalog.json`, there is no paper
behind the use we made of it. Candidates with no paper at all: S1, S7, S12, M9, M1, O7, O8, P2, P13, X2, X4, X5, X10,
F4, F7, B2; C3 and X8 are standard gauges inside official indexes.

| Candidate | Paper | Link |
|---|---|---|
| C12a, C12b, X12f, X12g | Greenwood, Hanson, Shleifer, Sorensen, "Predictable Financial Crises", Journal of Finance 77(2), 2022 | https://www.nber.org/papers/w27396 |
| S2 | Daniel, Moskowitz, "Momentum crashes", JFE 2016 | https://www.nber.org/papers/w20439 |
| S5 | Cohen, Polk, Vuolteenaho, "The Value Spread", Journal of Finance 58(2), 2003 | https://ideas.repec.org/a/bla/jfinan/v58y2003i2p609-641.html |
| S6 | Asness, Frazzini, Pedersen, "Quality minus junk", Review of Accounting Studies 24(1), 2019 | https://ideas.repec.org/a/spr/reaccs/v24y2019i1d10.1007_s11142-018-9470-2.html |
| S8 | Kritzman, Li, "Skulls, Financial Turbulence, and Risk Management", Financial Analysts Journal 66(5), 2010 | https://ideas.repec.org/a/taf/ufajxx/v66y2010i5p30-41.html |
| S9, X12e | Greenwood, Shleifer, You, "Bubbles for Fama", JFE 131(1), 2019 | https://econpapers.repec.org/RePEc:eee:jfinec:v:131:y:2019:i:1:p:20-43 |
| S11 | Baron, Verner, Xiong, "Banking Crises Without Panics", QJE 2021 | https://www.nber.org/papers/w26908 |
| S13 | Brown, Goetzmann, Kumar, "The Dow Theory: William Peter Hamilton's Track Record Reconsidered", Journal of Finance 1998 | https://archive.nyu.edu/handle/2451/26858 |
| S14 | Nagel, "Evaporating Liquidity", RFS 25(7), 2012 | https://ideas.repec.org/a/oup/rfinst/v25y2012i7p2005-2039.html |
| S3 | Frazzini, Pedersen, "Betting against beta", JFE 111(1), 2014 | https://econpapers.repec.org/RePEc:eee:jfinec:v:111:y:2014:i:1:p:1-25 |
| M3 | Campbell, Pflueger, Viceira, "Macroeconomic Drivers of Bond and Equity Risks", JPE 2020 | https://www.nber.org/papers/w20070 |
| O3 | Bollerslev, Tauchen, Zhou, "Expected Stock Returns and Variance Risk Premia", RFS 22(11), 2009 | https://econpapers.repec.org/RePEc:oup:rfinst:v:22:y:2009:i:11:p:4463-4492 |
| O4 | Park, "Volatility-of-volatility and tail risk hedging returns", Journal of Financial Markets 26, 2015 (the catalog first named the wrong journal; corrected) | https://ideas.repec.org/a/eee/finmar/v26y2015icp38-63.html |
| O6 | Driessen, Maenhout, Vilkov, "The Price of Correlation Risk: Evidence from Equity Options", Journal of Finance 64(3), 2009 | https://ideas.repec.org/a/bla/jfinan/v64y2009i3p1377-1406.html |
| C5a, C5b, C5c | Monin, "The OFR Financial Stress Index", OFR Working Paper 17-04, 2017 | https://www.financialresearch.gov/working-papers/files/OFRwp-17-04_The-OFR-Financial-Stress-Index.pdf |
| C6a, C6b | Brave, Butters, "Diagnosing the Financial System: Financial Conditions and Financial Stress", IJCB 2012 | https://ideas.repec.org/a/ijc/ijcjou/y2012q2a6.html |
| C6a | Adrian, Shin, "Liquidity and leverage", Journal of Financial Intermediation 19(3), 2010 | https://econpapers.repec.org/RePEc:eee:jfinin:v:19:y:2010:i:3:p:418-437 |
| C9, X12a | Schularick, Taylor, "Credit Booms Gone Bust", AER 2012 | https://www.nber.org/papers/w15512 |
| C9 | Baron, Xiong, "Credit Expansion and Neglected Crash Risk", QJE 2017 | https://www.nber.org/papers/w22695 |
| C10, X12b | Drehmann, Borio, Tsatsaronis, "Anchoring countercyclical capital buffers: the role of credit aggregates", BIS Working Paper 355, 2011 | https://www.bis.org/publ/work355.htm |
| C11, X12c | Drehmann, Juselius, "Do debt service costs affect macroeconomic and financial stability?", BIS Quarterly Review, September 2012 | https://www.bis.org/publ/qtrpdf/r_qt1209e.htm |
| P1 | Wang, "The behavior and performance of major types of futures traders", Journal of Futures Markets 23(1), 2003 | https://ideas.repec.org/a/wly/jfutmk/v23y2003i1p1-31.html |
| P5 | Fisher, Statman, "Consumer Confidence and Stock Returns", Journal of Portfolio Management, 2003 | https://scilit.com/publications/b8b5e62e2d62966d3f5febc4b732e741 |
| P7, F2 | Lowry, "Why does IPO volume fluctuate so much?", JFE 67(1), 2003 | https://ideas.repec.org/a/eee/jfinec/v67y2003i1p3-40.html |
| P8 | Shapiro, Sudhof, Wilson, "Measuring news sentiment", Journal of Econometrics 228(2), 2022 | https://econpapers.repec.org/RePEc:eee:econom:v:228:y:2022:i:2:p:221-243 |
| P11 | Moat, Curme, Avakian, Kenett, Stanley, Preis, "Quantifying Wikipedia Usage Patterns Before Stock Market Moves", Scientific Reports 3, 2013 | https://www.nature.com/articles/srep01801 |
| V1 | Campbell, Shiller, "Valuation Ratios and the Long-Run Stock Market Outlook", Journal of Portfolio Management 24(2), 1998 (link is the authors' 2001 update) | https://www.nber.org/papers/w8221 |
| X1 | Forbes, Rigobon, "No Contagion, Only Interdependence: Measuring Stock Market Comovements", Journal of Finance 57(5), 2002 | https://ideas.repec.org/a/bla/jfinan/v57y2002i5p2223-2261.html |
| X3 | Diebold, Yilmaz, "Measuring Financial Asset Return and Volatility Spillovers", Economic Journal 119, 2009 | https://ideas.repec.org/a/wly/econjl/v119y2009i534p158-171.html |
| X3 | Diebold, Yilmaz, "Better to give than to receive", International Journal of Forecasting 28(1), 2012 | https://econpapers.repec.org/RePEc:eee:intfor:v:28:y:2012:i:1:p:57-66 |
| X12d | Jorda, Schularick, Taylor, "Leveraged bubbles", Journal of Monetary Economics 76, 2015 | https://www.nber.org/papers/w21486 |
| F1 | Bartov, DeFond, Konchitchki, "The Consequences of Untimely Quarterly and Annual Financial Reporting" (working paper; the catalog's "2011" is the draft year) | https://escholarship.org/content/qt1sp8v8v3/qt1sp8v8v3.pdf |
| F5 | Leuz, Triantis, Wang, "Why do firms go dark?", Journal of Accounting and Economics 45(2-3), 2008 | https://ideas.repec.org/a/eee/jaecon/v45y2008i2-3p181-208.html |
| F6 | Rhodes-Kropf, Viswanathan, "Market Valuation and Merger Waves", Journal of Finance 2004 | https://scholars.duke.edu/publication/796083 |
| F6 | Harford, "What drives merger waves?", JFE 77(3), 2005 | https://ideas.repec.org/a/eee/jfinec/v77y2005i3p529-560.html |
| F11 | Jiang, Lee, Martin, Zhou, "Manager sentiment and stock returns", JFE 132(1), 2019 | https://ideas.repec.org/a/eee/jfinec/v132y2019i1p126-149.html |
| T2, T3 | Correa, Garud, Londono, Mislang, "Sentiment in Central Banks' Financial Stability Reports", Review of Finance 25(1), 2021 | https://www.federalreserve.gov/econres/ifdp/sentiment-in-central-banks-financial-stability-reports.htm |
| T4 | Balke, Petersen, "How Well Does the Beige Book Reflect Economic Activity?", JMCB 34(1), 2002 | https://ideas.repec.org/a/mcb/jmoncb/v34y2002i1p114-36.html |
| H1 | Yang, "Be Fearful When Households Are Greedy: The Household Equity Share and Expected Market Returns" (working paper) | https://econbiz.de/Record/be-fearful-when-households-are-greedy-the-household-equity-share-and-expected-market-returns-yang-david/10012948149 |
| B1 | Fisher, Statman, "Investor Sentiment and Stock Returns", Financial Analysts Journal 56(2), 2000 | https://ideas.repec.org/a/taf/ufajxx/v56y2000i2p16-23.html |
| B3 | Ben-Rephael, Kandel, Wohl, "Measuring investor sentiment with mutual fund flows", JFE 104(2), 2012 | https://ideas.repec.org/a/eee/jfinec/v104y2012i2p363-382.html |
| B3 | Frazzini, Lamont, "Dumb money: Mutual fund flows and the cross-section of stock returns", JFE 88(2), 2008 | https://www.nber.org/papers/w11526 |
| B4, B5 | Baker, Wurgler, "Investor Sentiment and the Cross-Section of Stock Returns", Journal of Finance, 2006; data and README | https://pages.stern.nyu.edu/~jwurgler/papers/wurgler_baker_cross_section.pdf , https://github.com/BWInvestorSentimentIndex/BakerandWurglerInvestorSentimentIndex |
| B4 | Baker, Wurgler, "Investor Sentiment in the Stock Market", Journal of Economic Perspectives, 2007 | https://www.nber.org/papers/w13189 |
| B4 | Huang, Jiang, Tu, Zhou, "Investor Sentiment Aligned: A Powerful Predictor of Stock Returns", RFS 28(3), 2015 | https://econpapers.repec.org/RePEc:oup:rfinst:v:28:y:2015:i:3:p:791-837 |
| B5 | Baker, Wurgler, "The Equity Share in New Issues and Aggregate Stock Returns", Journal of Finance 55(5), 2000 | https://ideas.repec.org/a/bla/jfinan/v55y2000i5p2219-2257.html |
| criteria | Ferson, Sarkissian, Simin, "Spurious Regressions in Financial Economics?", Journal of Finance 58(4), 2003 | https://www.nber.org/papers/w9143 |

Data: FRED (credit, Z.1, financial conditions), BIS (debt service, country credit and property prices), Kenneth French's data library, Cboe, CFTC, OFR, SEC EDGAR, the Federal Reserve (FOMC minutes, Financial Stability Reports), the Minneapolis Fed (Beige Book archive), the ECB and the Bank of Japan (stability reports), Yahoo Finance (index closes), Shiller's file, Ritter's IPO file, the San Francisco Fed news sentiment file. The exact addresses are in `scripts/own_data.py`, `own_text.py` and `own_panel.py`.

Dates written inside the json files are Korea time; commit times are UTC, so some read one day earlier.

## Limits

- A short record has little power: a true signal that begins after 2000 fails most of the time.
- The last period holds four separate falls on the fast clock and two on the slow clock.
- Revised series (credit, GDP) are used as they stand today, with publication lags but without old vintages.
- Whether a pass is worth acting on with money is tested separately and is not kept in this repository.
- 68 candidates were judged. On made-up noise the three pass marks together let through about 1 in 2,400, and the plan counted 76 paths (2.6% chance of even one lucky pass). The addendum and the blocked batch added about nine paths that the plan had not counted, which lifts that to about 2.9%, still under the 5% the plan allowed. So one pass is unlikely to be luck alone; but the one pass sat on the first mark (p 0.092, and 0.098 and 0.114 on two other draws), so luck at that step cannot be ruled out.
- The batch `blocked` (B1, B4, B5) was judged on a local machine, not in Actions, because its two source files are kept out of the repository. The same code on the same market data gave identical numbers to Actions for a candidate checked both ways (H1 screen: 0.6631, p 0.05647). On 2026-11-30 the build was repeated from a fresh folder: the Baker-Wurgler file fetched by the script had the same sha256 as the one judged, and the three rank series came out byte for byte the same. The AAII step still needs a person with a browser, and its converter was checked only against a file we made in the same layout, not against AAII's own download.
- The rank series are no longer in the repository (see "How it is run"), so an exact rerun of the published numbers is not possible from the repository alone: a rebuild reads today's data. We read the terms of Yahoo and FRED; we did not read each remaining source's terms (Kenneth French's library, Shiller, Ritter, BIS, Cboe's data pages), which is why all 75 were taken out rather than only some. They remain in the branch's earlier commits until the branch is deleted; a squash merge keeps them out of the main history.
- Things that cannot be mended after the fact: the count of paths tested (above), the first-stage p of the one pass sitting at the mark, the absence of old data vintages, and a last period with only two slow falls. More data in later years is the only cure for the last; nothing cures the first three.
- Not tested: paid data (ICI history, ICE BofA spread history, dealer positioning, short interest, call transcripts, CDS), sources whose terms forbid it or need permission (NAAIM, prediction markets, CNN Fear and Greed), Google Trends (no official interface), series that stopped before 2025 (Cboe put/call archive, TED spread, OECD leading indicators), the high-yield share of issuance (no primary file found), insider selling (kept for another project), and AFMX's own records, which begin on 2026-11-26 and can be judged only from 2027-11-26.
