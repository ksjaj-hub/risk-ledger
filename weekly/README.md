# Weekly note

One JSON file per issue (`N.json`), built into `docs/weekly/N.html` (English, with a language switch) and
`docs/weekly/N.ko.html` (Korean) by `python3 scripts/build_weekly.py N`. English is the original.
After a new issue, add it to the `ISSUES` list in `docs/index.html`.

## When it comes out

One issue a week, on Monday morning Korea time. It looks back at the week that ended and ahead at the dates of the week that starts.

- Sunday evening Korea time: the next issue is drafted from the record as it stands (`weekly/N.json`, both HTML files, the `ISSUES` line)
  and opened as a pull request. Every date and figure is read again from its primary source on that day.
- The issue is public once that pull request is merged. Nothing is published without that approval.
- A `weekly/N.json` with no `docs/weekly/N.html` is a draft. `weekly/2.json` was written on Friday, November 27, one day after
  No. 1, and was held back for Monday, November 30. It is rewritten with that day's numbers before it goes out.

The layout is fixed, in this order:

1. **One line at the top**: state, score, since when (from the latest record and `state_durations`).
   From No. 3 on (rule v4, `rules/v4.md`), the number is the OFR rank, not an AFMX score, and the line under it says so:
   "OFR rank: financial stress higher than on 51% of days since 2000 (data of November 26, 2026)", with the OFR data date,
   on the page and in the email. Three states: Calm, Watch, Elevated.
2. **What the score has meant**: the four outcome groups for the current ten-point band (`score_bands` in `docs/data.json`).
   Past counts only. The "not a forecast" line appears once, here.
   From No. 3 on this is **What Watch days have meant** (the current state): the share of days in that state followed by a fall
   of more than 10% within three months, beside the share for any day, since 2004 and since 2020. These are the numbers on
   the home page (`state_ranges`), rounded the same way. When the state's share is no higher than any day's, the builder adds
   "That is no more than on an average day, so this state is not a warning by itself." on the page and in the email,
   and, when the since-2020 share is above that period's any-day share, "Since 2020, though, it was a little more often (19% against 16%)."
   Inside "Read more": the OFR reading and its data date.
3. **Event cards**: counts of open, worse, eased, resolved. Then good news that left the risk in place, and new facts of the week.
   From No. 2 on, this section also carries the cards' new fields:
   - `snapshot.checks`: how many resolution measures are met and on how many cards prices show the risk. Print it with
     `python3 scripts/build_weekly.py --checks` on the day of writing and paste it into `snapshot`.
   - `counter` (`{"h": card title, "p": text}` in each language): one card's "why this reading may be wrong", quoted from the card.
   - Under "good news that left the risk in place", say which numeric measure the good news failed to move, with its number.
4. **Sectors**: only the sectors whose step changed this week (`snapshot.sectors.changed` as `[key, "quiet|normal|strained", "quiet|normal|strained"]`), then the Strained and Quiet lists.
5. **Dates ahead**: scheduled dates with a short pre-event briefing for each. Free sample of the member briefing.
   A briefing is built from the card: the numeric measures for that date (the line and where it stands), what similar
   past events did, and whether prices show the risk. No view on what to buy or sell.
6. **What this is and is not.**

For a rule v4 issue, start `snapshot` with the output of `python3 scripts/build_weekly.py --snapshot` (state, rank, OFR data
date, since, typical spell, past shares), then add `cards`, `sectors` and `checks` as before. Run `--snapshot` again on the
morning of publication and paste it over the draft's numbers: the rank moves daily and 51 sits on the Calm/Watch line.
Write `score_p`, `score_note` and `score_more` about the state, not a score band: the build stops if they still carry
rule v3 words (cells, out of 100, "the score has been between", 칸, 100점, 점수가). `python3 scripts/build_weekly.py --selftest` (run by `guard.yml`)
checks that No. 1 and No. 2 still rebuild byte for byte and that a v4 note carries the home page's numbers.

Rules of writing:

- Short lines up front. Conditions, corrections and sources go inside "Read more".
- Facts link to primary sources (government, central bank, regulator, company filings). No Wikipedia.
- `snapshot` holds the numbers as of writing, so an issue does not change when the record moves on.
- Level words: five market states (No. 1 and No. 2, rule v3) or three (from No. 3, rule v4), and three sector steps only.
  Under rule v3 measures are shown as cells out of 3; under rule v4 the one measure is the OFR rank in percent of past days.
- "Down more than 20%", not "crash". No buy or sell wording.
- From 2026-11-30 on, no values of the series in `rights/withhold.json` (VIX, NFCI, S&P 500, the ICE high-yield spread,
  the Nasdaq Composite, the Nikkei 225): give the cell out of 3, a direction, or a change in percent. Issues already out
  (No. 1 and No. 2) are left as published.
- Corrections stay visible in the issue with their date.

## The email

`python3 scripts/build_weekly.py --email N` writes `weekly/email/N.en.html`, `N.ko.html` and a plain-text copy of each
(first line is the subject). The email is a shorter cut of the same JSON, not the page:

- Mail apps drop style blocks, scripts, web fonts and folds, so the page cannot be mailed as it is. The email uses tables,
  inline styles and system fonts, one language per file.
- It carries the state line (under rule v4 with the OFR rank line and the one past-frequency line from the home page), the title, good news that left the risk in place, new facts, sectors and the dates,
  then one button to the full note. Conditions, sources and briefings stay on the page.
- Every email ends with why the reader gets it, how to stop, the privacy page and the contact address.
- As of 2026-11-28 nothing sends these. Signing up stores an address; no mail has gone out yet.
