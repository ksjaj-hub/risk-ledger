# Card checks

`cards.json` holds the date each open event card was last checked against its resolution conditions,
including checks that found nothing to record, and the date the home page's main theme pick was last reviewed.

Why: a card's history only gets a line when something changes, so a quiet check and a missed check
looked the same. From 2026-12-01 every check writes its date here, changed or not.

- Written by the weekday card check (Monday to Friday, 00:00 and 12:00 in Korea). Dates are UTC, ISO 8601.
- A card counts as checked on the later of its last history date and its date here.
- `max_days` (3): a card older than this is overdue. The weekday schedule's longest normal gap is about
  two and a half days (Friday noon to Monday midnight in Korea), so three days allows one missed run, not two.
- `theme_max_days` (7): when neither the pick date (`aids/reading.json` theme.since) nor `theme` here is within
  this many days, the page drops the Main label until someone reviews the pick.
- `scripts/card_age.py --check` fails on any overdue card; `.github/workflows/card_age.yml` runs it every day,
  and a failed scheduled run emails the repository owner. The home page shows one line with the count on its own.
- This file is not append-only: each check overwrites the dates. Git history keeps every earlier version.
- Only judgment is recorded elsewhere: a stamp here says a check ran, never what it concluded.
- A stamp says the card was looked at, not how deeply. A check that only searched the news and found nothing writes the
  same stamp as one that read the primary source again; this container cannot open govinfo.gov or congress.gov, so a
  rule that only primary reads count would leave cards flagged that no run could clear.
- Times are the real time of the check. Never write a time that has not come yet.
