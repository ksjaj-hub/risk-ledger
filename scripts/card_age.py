#!/usr/bin/env python3
"""How long since each open event card was last checked.

A card counts as checked on the later of two dates: its last history line (a change was recorded)
and its date in checks/cards.json (a check ran and found nothing to record). A card is overdue
when that date is more than max_days calendar days before today (UTC). The weekday check runs
Monday to Friday, twice a day, so the longest normal gap is Friday noon to Monday midnight in
Korea, about two and a half days; three days leaves room for one missed run, not two.

The home page's main theme is an editorial pick. It is overdue when neither its pick date
(aids/reading.json theme.since) nor its last review (checks/cards.json theme) is within
theme_max_days; the page then drops the Main label by itself.

  python scripts/card_age.py            print every open card with its age
  python scripts/card_age.py --check    exit 1 if any card or the theme pick is overdue
  python scripts/card_age.py --selftest
Standard library only.
"""
import datetime as dt
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def day(s):
    return dt.date.fromisoformat(s[:10]) if s else None


def reviewed(card, stamps):
    """Later of the card's last history date and its check stamp."""
    dates = [d for d in (day(card["history"][-1]["date"]) if card.get("history") else None, day(stamps.get(card["id"]))) if d]
    return max(dates) if dates else None


def ages(cards, checks, today):
    """[(id, reviewed date, days, overdue)] for every card that is not resolved, oldest first."""
    stamps, limit = checks.get("cards") or {}, checks["max_days"]
    rows = []
    for c in cards:
        if c.get("status") == "resolved":
            continue
        r = reviewed(c, stamps)
        n = (today - r).days if r else None
        rows.append((c["id"], r, n, n is None or n > limit))
    return sorted(rows, key=lambda x: (x[2] is None, -(x[2] or 0), x[0]), reverse=False)


def theme_age(theme, checks, today):
    """(main card id, reviewed date, days, overdue), or None when no main theme is picked."""
    if not theme or not theme.get("main"):
        return None
    dates = [d for d in (day(theme.get("since")), day(checks.get("theme"))) if d]
    r = max(dates) if dates else None
    n = (today - r).days if r else None
    return theme["main"], r, n, n is None or n > checks["theme_max_days"]


def load():
    cards = [json.loads(p.read_text()) for p in sorted((ROOT / "events").glob("*.json"))]
    checks = json.loads((ROOT / "checks" / "cards.json").read_text())
    theme = json.loads((ROOT / "aids" / "reading.json").read_text()).get("theme")
    return cards, checks, theme


def selftest():
    t = dt.date(2026, 12, 1)
    ck = {"max_days": 3, "theme_max_days": 7, "cards": {"b": "2026-11-30T03:00Z"}, "theme": None}
    cards = [
        {"id": "a", "status": "open", "history": [{"date": "2026-11-27"}]},    # 4 days: overdue
        {"id": "b", "status": "open", "history": [{"date": "2026-11-20"}]},    # stamped 11-30: 1 day
        {"id": "c", "status": "easing", "history": [{"date": "2026-11-28"}]},  # exactly 3 days: not overdue
        {"id": "d", "status": "resolved", "history": [{"date": "2026-10-01"}]},  # resolved: skipped
    ]
    got = {i: (str(r), n, o) for i, r, n, o in ages(cards, ck, t)}
    assert got == {"a": ("2026-11-27", 4, True), "b": ("2026-11-30", 1, False), "c": ("2026-11-28", 3, False)}, got
    assert [x[0] for x in ages(cards, ck, t)] == ["a", "c", "b"]  # oldest first
    assert theme_age({"main": "a", "since": "2026-11-23"}, ck, t)[3] is True  # 8 days
    assert theme_age({"main": "a", "since": "2026-11-23"}, ck | {"theme": "2026-11-30"}, t)[2:] == (1, False)
    assert theme_age({"main": "a", "since": "2026-11-24"}, ck, t)[3] is False  # exactly 7 days
    assert theme_age({"note": "x"}, ck, t) is None
    # a stamp older than the last history line does not pull the date back
    assert reviewed({"id": "x", "history": [{"date": "2026-11-29"}]}, {"x": "2026-11-25"}) == dt.date(2026, 11, 29)
    # the committed file names only cards that exist
    cards, checks, theme = load()
    ids = {c["id"] for c in cards}
    extra = set(checks.get("cards") or {}) - ids
    assert not extra, f"checks/cards.json names cards that do not exist: {sorted(extra)}"
    # every stamp parses, and none is later than now (a check cannot be dated before it ran)
    now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)
    for k, v in list((checks.get("cards") or {}).items()) + [("theme", checks.get("theme"))]:
        if v:
            at = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
            assert at.tzinfo and at <= now, f"checks/cards.json {k}: {v} is in the future or has no time zone"
    print("card_age selftest passed")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    cards, checks, theme = load()
    today = dt.datetime.now(dt.timezone.utc).date()
    rows = ages(cards, checks, today)
    late = [r for r in rows if r[3]]
    for i, r, n, o in rows:
        print(f"{'OVERDUE ' if o else '        '}{i}: last checked {r} ({n} days)")
    th = theme_age(theme, checks, today)
    if th:
        print(f"{'OVERDUE ' if th[3] else '        '}main theme {th[0]}: last reviewed {th[1]} ({th[2]} days)")
    if "--check" in sys.argv and (late or (th and th[3])):
        print(f"\n{len(late)} card(s) not checked for more than {checks['max_days']} days"
              + (f"; main theme not reviewed for more than {checks['theme_max_days']} days" if th and th[3] else ""))
        sys.exit(1)


if __name__ == "__main__":
    main()
