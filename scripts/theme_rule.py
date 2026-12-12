#!/usr/bin/env python3
"""The home page's main theme by a fixed rule (theme/preregistration1.json). Shadow run: not on the home page yet.

Every day the rule looks at the last 7 days (today and the 6 days before, UTC) and picks at most one open card.

  Tier 1, a condition changed. A card history line carries a criteria_change object marked as written by the
  weekday card check (by = "weekday-check"; a self-declared value that code cannot prove), naming a numeric_criteria item, its old and new state, the primary document
  that moved it (doc, an https link on a host the card already lists among its sources) and that document's date (doc_date). It counts only when both the line's
  date and doc_date fall in the window and doc_date is not after the line's date. Order: more changes toward
  worsening first, then more changes, then the latest doc_date, then the price tie-break, then the card id.
  Tier 2, a decision is coming. No tier 1 card. An official date in the next 7 days (today to today+6) that
  decides one of the card's conditions: calendar/official.json items with a non-empty decides list, or
  aids/reading.json dates with decides and an https source. Shown as "decision ahead", not as Main.
  Order: nearest date, then the price tie-break, then the card id.
  Price tie-break: a card the market check marks as showing (market/check.json verdict "shows") goes first.
  Price is used nowhere else.
  None: neither tier has a card. The page would say there is no main theme this week.

  python scripts/theme_rule.py               print today's pick
  python scripts/theme_rule.py --write       append today's pick to theme/days.json (once per day)
  python scripts/theme_rule.py --guard BASE  fail if theme/days.json lost or changed a row since BASE, or a
                                             numeric_criteria state changed with no matching criteria_change line
                                             (a new numeric_criteria version needs only a history line)
  python scripts/theme_rule.py --selftest
Standard library only.
"""
import datetime as dt
import json
import pathlib
import subprocess
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
DAYS = ROOT / "theme" / "days.json"
WINDOW = 7          # days, today included; fixed in theme/preregistration1.json
BY = "weekday-check"
CLOSED_STATES = {"met", "reached", "holding"}   # a condition that currently holds


def day(s):
    return dt.date.fromisoformat(str(s)[:10])


def in_window(d, today):
    return today - dt.timedelta(days=WINDOW - 1) <= d <= today


def worsening(side, old, new):
    """True when the change moves the card toward worse: a worsened-side condition is reached, or a
    resolved-side condition that held stops holding."""
    if side == "worsened":
        return new in CLOSED_STATES and old not in CLOSED_STATES
    if side == "resolved":
        return old in CLOSED_STATES and new not in CLOSED_STATES
    return False


def card_hosts(card):
    """Hosts of the card's own listed sources: a criteria_change link must point to one of them."""
    urls = list(card.get("sources") or []) + [f.get("url") for f in card.get("sourced_facts") or [] if isinstance(f, dict)]
    return {urllib.parse.urlparse(u).hostname for u in urls if isinstance(u, str) and u.startswith("https://")}


def valid_change(card, line, today):
    """The criteria_change of one history line if it counts for today's window, else None."""
    c = line.get("criteria_change")
    if not isinstance(c, dict) or c.get("by") != BY:
        return None
    items = (card.get("numeric_criteria") or {}).get("items") or []
    i = c.get("item")
    if not isinstance(i, int) or not 0 <= i < len(items) or c.get("from") == c.get("to"):
        return None
    doc = str(c.get("doc") or "")
    try:
        written, doc_day = day(line["date"]), day(c["doc_date"])
    except (KeyError, ValueError):
        return None
    if not doc.startswith("https://") or urllib.parse.urlparse(doc).hostname not in card_hosts(card) or doc_day > written or not (in_window(written, today) and in_window(doc_day, today)):
        return None
    return {"item": i, "worse": worsening(items[i].get("side"), c.get("from"), c.get("to")),
            "doc": doc, "doc_date": doc_day.isoformat()}


def eligible(card, today):
    """Open cards, and cards closed inside the window (a closing is that week's issue too)."""
    if card.get("status") == "open":
        return True
    last = (card.get("history") or [{}])[-1]
    return last.get("status") not in (None, "open") and in_window(day(last["date"]), today)


def pick(cards, calendar_items, aids_dates, market, today):
    shows = {k for k, v in (market.get("cards") or {}).items() if v.get("verdict") == "shows"}
    live = {c["id"]: c for c in cards if eligible(c, today)}
    tier1 = []
    for cid, c in live.items():
        ch = [x for x in (valid_change(c, h, today) for h in c.get("history") or []) if x]
        if ch:
            latest = max(ch, key=lambda x: x["doc_date"])
            tier1.append(((-sum(x["worse"] for x in ch), -len(ch), _neg_date(latest["doc_date"]), cid not in shows, cid),
                          {"card": cid, "tier": 1, "label": "main", "changes": len(ch), "worse": sum(x["worse"] for x in ch),
                           "doc": latest["doc"], "doc_date": latest["doc_date"]}))
    if tier1:
        return sorted(tier1)[0][1]
    ahead = []
    end = today + dt.timedelta(days=WINDOW - 1)
    dated = [dict(x, _from="calendar/official.json") for x in calendar_items if x.get("decides")]
    dated += [dict(x, _from="aids/reading.json") for x in aids_dates
              if x.get("decides") and str(x.get("source") or "").startswith("https://")]
    for x in dated:
        d = day(x["date"])
        if x.get("event") in live and today <= d <= end:
            ahead.append(((d, x["event"] not in shows, x["event"]),
                          {"card": x["event"], "tier": 2, "label": "decision_ahead", "date": d.isoformat(),
                           "en": x.get("en"), "ko": x.get("ko"), "source": x.get("source"), "from": x["_from"]}))
    if ahead:
        return sorted(ahead, key=lambda t: t[0])[0][1]
    return {"card": None, "tier": None, "label": "none"}


def _neg_date(s):
    return -day(s).toordinal()


def load(root):
    cards = [json.loads(p.read_text()) for p in sorted((root / "events").glob("*.json")) if p.name != "README.md"]
    cal = json.loads((root / "calendar" / "official.json").read_text()).get("items", [])
    aids = json.loads((root / "aids" / "reading.json").read_text()).get("dates", [])
    market = json.loads((root / "market" / "check.json").read_text())
    return cards, cal, aids, market


def head_sha(root):
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def today_row(root, today):
    row = {"date": today.isoformat(), "commit": head_sha(root)}
    row.update(pick(*load(root), today))
    return row


def write(today):
    rows = json.loads(DAYS.read_text())["days"] if DAYS.exists() else []
    if rows and rows[-1]["date"] >= today.isoformat():
        print("today already written")
        return
    rows.append(today_row(ROOT, today))
    DAYS.parent.mkdir(exist_ok=True)
    DAYS.write_text(json.dumps({
        "note": "One row per day, appended by scripts/theme_rule.py (.github/workflows/theme.yml). Shadow run under "
                "theme/preregistration1.json: not shown on the home page. Never edited or removed.",
        "days": rows}, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(rows[-1], ensure_ascii=False))


def git_show(base, path):
    r = subprocess.run(["git", "show", f"{base}:{path}"], cwd=ROOT, capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def guard_problems(old_days, new_days, old_cards, new_cards):
    """Rows of days.json may only be added; a changed criteria state needs a new criteria_change line naming it."""
    out = []
    old_rows, new_rows = (old_days or {}).get("days", []), (new_days or {}).get("days", [])
    if new_rows[:len(old_rows)] != old_rows:
        out.append("theme/days.json: an earlier row was changed or removed")
    for cid, new in new_cards.items():
        old = old_cards.get(cid)
        if not old:
            continue
        added_lines = new.get("history", [])[len(old.get("history", [])):]
        if (old.get("numeric_criteria") or {}).get("version") != (new.get("numeric_criteria") or {}).get("version"):
            # A new way of counting (events/README.md): items may be added, removed or reordered, so states are
            # not compared one by one; the new version needs its own history line.
            if not added_lines:
                out.append(f"{cid}: numeric_criteria has a new version with no history line for it")
            continue
        before = [x.get("state") for x in (old.get("numeric_criteria") or {}).get("items", [])]
        after = [x.get("state") for x in (new.get("numeric_criteria") or {}).get("items", [])]
        added = []
        for h in added_lines:
            c = h.get("criteria_change")
            if c is not None and not isinstance(c, dict):  # e.g. a list of two changes (RBI card, 2026-12-09)
                out.append(f"{cid}: history line {h.get('date')} has a criteria_change that is not one object; "
                           "write one change per history line (events/README.md)")
                continue
            added.append(c or {})
        for i, (a, b) in enumerate(zip(before, after)):
            if a != b and not any(c.get("item") == i and c.get("from") == a and c.get("to") == b for c in added):
                out.append(f"{cid}: numeric_criteria item {i} went from {a} to {b} with no criteria_change line for it")
    return out


def guard(base):
    new_cards = {p.stem: json.loads(p.read_text()) for p in (ROOT / "events").glob("*.json")}
    old_cards = {k: v for k in new_cards if (v := git_show(base, f"events/{k}.json"))}
    new_days = json.loads(DAYS.read_text()) if DAYS.exists() else None
    probs = guard_problems(git_show(base, "theme/days.json"), new_days, old_cards, new_cards)
    for p in probs:
        print(p)
    if probs:
        sys.exit(1)
    print("theme guard passed")


def selftest():
    T = dt.date(2026, 12, 10)

    def card(cid, items, history, status="open"):
        return {"id": cid, "status": status, "sources": ["https://www.bls.gov/cpi/"], "numeric_criteria": {"items": [{"side": s, "state": st} for s, st in items]},
                "history": [{"date": "2026-11-26", "status": "open", "note": "opened"}] + history}

    def cc(date, item, old, new, doc_date, by=BY, doc="https://www.bls.gov/x"):
        return {"date": date, "status": "open", "note": "x",
                "criteria_change": {"item": item, "from": old, "to": new, "doc": doc, "doc_date": doc_date, "by": by}}

    fed = card("fed", [("resolved", "not_met"), ("worsened", "not_reached")], [cc("2026-12-10", 1, "not_reached", "reached", "2026-12-09")])
    ecb = card("ecb", [("resolved", "not_met")], [cc("2026-12-08", 0, "not_met", "met", "2026-12-08")])
    boj = card("boj", [("resolved", "not_met")], [])
    none_market = {"cards": {}}
    # tier 1: a worsening change beats an easing one
    assert pick([fed, ecb, boj], [], [], none_market, T)["card"] == "fed"
    # equal: both easing; latest document date first
    ecb2 = card("ecb2", [("resolved", "not_met")], [cc("2026-12-09", 0, "not_met", "met", "2026-12-09")])
    assert pick([ecb, ecb2], [], [], none_market, T)["card"] == "ecb2"
    # full tie: the price check breaks it, then the id
    a = card("a", [("resolved", "not_met")], [cc("2026-12-09", 0, "not_met", "met", "2026-12-09")])
    b = card("b", [("resolved", "not_met")], [cc("2026-12-09", 0, "not_met", "met", "2026-12-09")])
    assert pick([a, b], [], [], none_market, T)["card"] == "a"
    assert pick([a, b], [], [], {"cards": {"b": {"verdict": "shows"}}}, T)["card"] == "b"
    # the edit hole: a hand-made change, an old document, a document after the line, a doc without a link: none count
    for bad in (cc("2026-12-09", 0, "not_met", "met", "2026-12-09", by="hand"),
                cc("2026-12-09", 0, "not_met", "met", "2026-12-01"),
                cc("2026-12-08", 0, "not_met", "met", "2026-12-09"),
                cc("2026-12-09", 0, "not_met", "met", "2026-12-09", doc="see the minutes"),
                cc("2026-12-09", 0, "not_met", "met", "2026-12-09", doc="https://example.com/fake"),  # not a host the card lists
                cc("2026-12-09", 5, "not_met", "met", "2026-12-09"),
                cc("2026-12-02", 0, "not_met", "met", "2026-12-02")):  # 9 days before: outside the window
        assert pick([card("x", [("resolved", "not_met")], [bad])], [], [], none_market, T)["label"] == "none", bad
    # the window holds today and the 6 days before
    edge = card("e", [("resolved", "not_met")], [cc("2026-12-04", 0, "not_met", "met", "2026-12-04")])
    assert pick([edge], [], [], none_market, T)["card"] == "e"
    # tier 2: only dates that decide a condition, nearest first; never Main
    cal = [{"date": "2026-12-11", "event": "boj", "en": "jobs", "decides": []},
           {"date": "2026-12-15", "event": "boj", "en": "BOJ decision", "decides": [0], "source": "https://www.boj.or.jp/"},
           {"date": "2026-12-12", "event": "gone", "en": "closed card", "decides": [0]}]
    got = pick([boj], cal, [], none_market, T)
    assert (got["card"], got["tier"], got["label"], got["date"]) == ("boj", 2, "decision_ahead", "2026-12-15"), got
    assert pick([boj], [dict(cal[1], date="2026-12-17")], [], none_market, T)["label"] == "none"  # 7 days ahead is outside
    # hand-kept dates count only with decides and an official link
    aids = [{"date": "2026-12-11", "event": "boj", "en": "x", "decides": [0]}]
    assert pick([boj], [], aids, none_market, T)["label"] == "none"
    assert pick([boj], [], [dict(aids[0], source="https://www.boj.or.jp/")], none_market, T)["date"] == "2026-12-11"
    # tier 1 wins over tier 2
    assert pick([fed, boj], cal, [], none_market, T)["card"] == "fed"
    # a card closed inside the window still counts; one closed before does not
    closed = card("c", [("worsened", "not_reached")], [dict(cc("2026-12-09", 0, "not_reached", "reached", "2026-12-09"), status="worsened")], status="worsened")
    assert pick([closed], [], [], none_market, T)["card"] == "c"
    assert pick([closed], [], [], none_market, T + dt.timedelta(days=7))["label"] == "none"
    # guard: rows only added; a state change needs its line
    d1 = {"days": [{"date": "2026-12-09", "card": None}]}
    assert guard_problems(d1, {"days": d1["days"] + [{"date": "2026-12-10", "card": "a"}]}, {}, {}) == []
    assert guard_problems(d1, {"days": [{"date": "2026-12-09", "card": "a"}]}, {}, {})
    old = card("k", [("resolved", "not_met")], [])
    silent = card("k", [("resolved", "met")], [])
    logged = card("k", [("resolved", "met")], [cc("2026-12-09", 0, "not_met", "met", "2026-12-09")])
    assert guard_problems(None, None, {"k": old}, {"k": silent})
    assert guard_problems(None, None, {"k": old}, {"k": logged}) == []
    # two changes written as a list in one line: a clear problem, not a crash
    listed = card("k", [("resolved", "met")], [])
    listed["history"] = old["history"] + [{"date": "2026-12-09", "criteria_change": [logged["history"][-1]["criteria_change"]] * 2}]
    probs = guard_problems(None, None, {"k": old}, {"k": listed})
    assert any("not one object" in x for x in probs), probs
    # a new numeric_criteria version may add or reorder items; it needs a history line, not a state-by-state match
    v1 = dict(card("v", [("resolved", "not_met"), ("worsened", "not_reached")], []), numeric_criteria={"version": 1, "items": [
        {"side": "resolved", "state": "not_met"}, {"side": "worsened", "state": "not_reached"}]})
    v2_items = [{"side": "added", "state": "info"}] + v1["numeric_criteria"]["items"]
    v2_logged = dict(v1, numeric_criteria={"version": 2, "items": v2_items},
                     history=v1["history"] + [{"date": "2026-12-09", "status": "open", "note": "numeric_criteria version 2"}])
    v2_silent = dict(v1, numeric_criteria={"version": 2, "items": v2_items})
    assert guard_problems(None, None, {"v": v1}, {"v": v2_logged}) == []
    assert guard_problems(None, None, {"v": v1}, {"v": v2_silent})
    # the real files load and give an answer
    row = today_row(ROOT, dt.datetime.now(dt.timezone.utc).date())
    assert row["label"] in ("main", "decision_ahead", "none")
    # every decides list on a real date names an existing condition of an existing card, with an official link
    cards_by_id = {c["id"]: c for c in load(ROOT)[0]}
    for x in load(ROOT)[1] + load(ROOT)[2]:
        if x.get("decides"):
            n = len(cards_by_id[x["event"]]["numeric_criteria"]["items"])
            assert all(isinstance(i, int) and 0 <= i < n for i in x["decides"]), x
            assert str(x.get("source") or "").startswith("https://"), x
    pre = json.loads((ROOT / "theme" / "preregistration1.json").read_text())
    assert pre["rule"]["window_days"] == WINDOW and pre["rule"]["by"] == BY
    print("theme rule selftest passed")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    if "--guard" in sys.argv:
        return guard(sys.argv[sys.argv.index("--guard") + 1])
    today = dt.datetime.now(dt.timezone.utc).date()
    if "--write" in sys.argv:
        return write(today)
    print(json.dumps(today_row(ROOT, today), ensure_ascii=False))


if __name__ == "__main__":
    main()
