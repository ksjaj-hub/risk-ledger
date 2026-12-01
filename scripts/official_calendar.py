#!/usr/bin/env python3
"""Upcoming official release dates for the home page's 'Coming up', read from the agencies' own calendars.

  python scripts/official_calendar.py            fetch, write calendar/official.json when the list changed
  python scripts/official_calendar.py --selftest parse the saved pages in tests/official/
Which releases and cards: calendar/sources.json. The page shows the two nearest dates of open cards, hand-written
(aids/reading.json dates) and fetched together; scripts/build_site.py merges them. Run by .github/workflows/calendar.yml.
"""
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import official as off  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "calendar" / "sources.json", ROOT / "calendar" / "official.json"


def items(cfg, ics, fomc_page, today):
    """Dates from today to days_ahead, one line per release; a release name must match exactly."""
    end = today + dt.timedelta(days=cfg["days_ahead"])
    rel, out = cfg["bls"]["releases"], []
    for day, name in off.bls_releases(ics):
        if name in rel and today <= day <= end:
            out.append({"date": day.isoformat(), "event": rel[name]["card"], "en": rel[name]["en"], "ko": rel[name]["ko"],
                        "source": cfg["bls"]["url"], "decides": rel[name].get("decides", [])})
    f = cfg["fomc"]
    for day, _ in off.fomc_meetings(fomc_page):
        if today <= day <= end:
            out.append({"date": day.isoformat(), "event": f["card"], "en": f["en"], "ko": f["ko"], "source": f["url"],
                        "decides": f.get("decides", [])})
    return sorted(out, key=lambda x: (x["date"], x["en"]))


def selftest():
    t = ROOT / "tests" / "official"
    ics, page = (t / "bls.ics").read_text(), (t / "fomc.html").read_text()
    rel = off.bls_releases(ics)
    assert (dt.date(2026, 12, 4), "Employment Situation") in rel and (dt.date(2026, 12, 10), "Consumer Price Index") in rel, rel
    assert (dt.date(2026, 4, 28), "Employment Situation of Veterans") in rel  # a similar name is kept apart
    folded = "BEGIN:VEVENT\r\nDTSTART;TZID=US-Eastern:20270108T083000\r\nSUMMARY:Employment Situ\r\n ation\r\nEND:VEVENT\r\n"
    assert off.bls_releases(folded) == [(dt.date(2027, 1, 8), "Employment Situation")]
    m = off.fomc_meetings(page)
    assert [d for d, _ in m] == [dt.date(2026, 10, 28), dt.date(2026, 12, 9), dt.date(2027, 1, 27)], m
    assert m[0][1].endswith("/monetary20261028a.htm") and m[1][1] is None
    cfg = json.loads(SRC.read_text())
    got = items(cfg, ics, page, dt.date(2026, 12, 1))
    assert [(x["date"], x["en"]) for x in got] == [("2026-12-04", "US jobs report (BLS)"), ("2026-12-09", "Fed rate decision (FOMC)"),
                                                   ("2026-12-10", "US consumer prices (BLS)")], got
    assert [x["decides"] for x in got] == [[], [0, 2], [1]], got  # which card conditions each release can settle
    assert [x["date"] for x in items(cfg, ics, page, dt.date(2026, 12, 15))] == ["2027-01-27"]  # past dates drop, 45 days ahead
    cards = {p.stem for p in (ROOT / "events").glob("*.json")}
    used = {r["card"] for r in cfg["bls"]["releases"].values()} | {cfg["fomc"]["card"]}
    assert used <= cards, f"calendar/sources.json names cards that do not exist: {sorted(used - cards)}"
    print("official calendar selftest passed")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    cfg = json.loads(SRC.read_text())
    today = dt.datetime.now(dt.timezone.utc).date()
    new = items(cfg, off.fetch(cfg["bls"]["url"]), off.fetch(cfg["fomc"]["url"]), today)
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if old.get("items") == new:
        print("no date changed; file left as it is")
        return
    OUT.write_text(json.dumps({"note": "Written by scripts/official_calendar.py from the agencies' own calendars (calendar/sources.json). Do not edit by hand.",
                               "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "items": new},
                              indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {len(new)} dates")


if __name__ == "__main__":
    main()
