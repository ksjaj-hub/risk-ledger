# Main theme rule (shadow run)

The home page's main theme is still an editorial pick (`aids/reading.json` theme). This folder holds the rule that
is meant to replace it, and the record of what that rule would have picked. Nothing here is on the home page yet.

- `preregistration1.json`: the rule and the two tests it must pass, fixed on 2026-12-01 before the first run.
  Append-only (`scripts/guard.sh`).
- `days.json`: one row per day, appended by `.github/workflows/theme.yml` (`scripts/theme_rule.py --write`).
  Rows are never changed or removed (`scripts/theme_rule.py --guard`).
- The rule in one line: a card whose condition changed this week on an official document first; otherwise a card
  with a deciding official date in the next 7 days ("decision ahead", not Main); otherwise no main theme.
  The price check only breaks ties.
- Test 1 rebuilds 2019-2025 from the Federal Reserve's market outreach surveys and judges the picks against the
  Equity Market Volatility tracker's categories. Test 2 is the shadow run, 2026-12-07 to 2027-01-31.
  The home page changes only after both pass, by the owner's decision.
- Test 1 could not measure anything (`test1/result.json`): its truth, the largest EMV category, was
  "Macroeconomic News and Outlook" in 65 of 80 months. `preregistration2.json` (test 1b) keeps the rule and the
  pass bars and takes the largest of the narrowest categories instead (trackers that contain another left out). It was written after that distribution was
  seen, and says so.
- `test1/`: the sources as read by `.github/workflows/theme_test1.yml` (Fed Financial Stability Reports as text with
  each PDF's sha256, the EMV data file) and the 31 past cards taken from the reports' market outreach surveys
  (`test1/fsr_cards.json`).
- Test 1b failed (2026-12-02, `test1/result-1b.md`). With formula conditions on official monthly data, Table A had a
  month main in 16 of 80 months and 2 matched the truth (12%); Table B 1 of 22 (5%). Both are below the calendar,
  document-count and random baselines, and no-main days were above 50%. Every sensitivity run failed too. The
  conditions (`test1/conditions.json`) were committed before any pick; the data are in `test1/series/`.
  This tests formula conditions, not the conditions people write on today's cards; those are tested by the shadow
  run from 2026-12-07. The rule and the plan are not changed and tested again on this data.
