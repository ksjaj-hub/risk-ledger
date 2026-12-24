#!/usr/bin/env python3
"""The companies list of the Risks tab, the one line on the home page and the table behind a reader's saved tickers, taken from what
docs/e already shows.

  python scripts/company_feed.py             # docs/e/index.json and docs/e/c/*.json -> docs/e/list.json, week.json and events.json
  python scripts/company_feed.py --check     # the three files are what docs/e gives
  python scripts/company_feed.py --selftest

Nothing is judged here. scripts/company_events.py decides whether an event is open, closed or a dated fact; this script only picks
the ones that are open, or that were reported or ended in the last 7 days of filings, and counts the companies. events.json has every event
on the page in short form, so that a browser can look up its saved tickers without telling anyone which ones they are (docs/my.js).
"""
import argparse, json, sys
from pathlib import Path

import company_events as ce

DAYS = 7                                            # the days of filings that count as "this week", the last full one included
KINDS = ["bankruptcy", "late_10k", "late_10q", "cyber", "restructuring", "impairment", "auditor", *ce.UNJUDGED]   # the order within a day and a size: a bankruptcy
#   filing first, then by how often such companies went bankrupt within a year (docs/e/rates.json; a cyberattack has too few past cases),
#   and last the filings that the page only names (scripts/company_events.py, UNJUDGED)
assert set(KINDS) == {*ce.SHOWN, *ce.UNJUDGED}


def lately(r, last):
    """What happened to it in the last DAYS days: "new" (reported, and not closed since), "end" (closed), or ""."""
    at = r[4] if r[3] == "c" else r[2]
    return "" if not 0 <= last - at < DAYS else "end" if r[3] == "c" else "new"


def feed(X, files, L=None):
    """(list.json, week.json) from the index and {cik: its file}. A row: [cik, kind, day reported, o(pen), c(losed), d(ated fact) or n(ot judged), day closed or 0],
    and for an open late report with odds (L: docs/e/late.json) [the next date that has not passed, the odds in %].
    top, for the home line: of the judged events of the latest day that of the largest company, then the first kind in the order above:
    [ticker, name, size, kind, day]. named: how many of the new companies have nothing but filings that are not judged."""
    day = lambda s: ce.o(s) - ce.o(X["base"]) if s else 0
    last, name = day(X["asof"]), {v[1]: [k, v[0], v[3]] for k, v in X["c"].items()}
    odds = lambda e: next(([day(q[0]), q[1]] for q in (L["odds"].get(e["a"].split("/")[0]) or [])[1:] if q and q[0] >= X["asof"]), None) if L and e["st"] == "open" and e["k"].startswith("late") else None
    rows = [[c, KINDS.index(e["k"]), day(e["on"]), e["st"][0], day(e.get("off", "")), *filter(None, [odds(e)])] for c, f in files.items() if c in name for e in f["ev"]]
    rows += [[c, KINDS.index(n), day(d), "n", 0] for c, f in files.items() if c in name for n, d, *_ in f["sec"]]
    rows = sorted((r for r in rows if r[3] == "o" or lately(r, last)), key=lambda r: (-max(r[2], r[4]), r[0], r[1]))
    of = lambda w: {r[0] for r in rows if lately(r, last) == w}
    first = min((r for r in rows if lately(r, last) == "new" and r[3] != "n"), key=lambda r: (-r[2], "LMS".find(name[r[0]][2] or "x") % 9, r[1], name[r[0]][1]), default=None)
    head = {"asof": X["asof"], "read": X["read"], "days": DAYS}
    late = {"late": {**{k: L[k] for k in ("rows", "none", "void")}, **{k: L["score"].get("ext", {"n": 0}).get(k) for k in ("n", "said", "came")}, "test": [L["test"]["n"], *L["test"]["ext"]]}} if L else {}     # how the odds have done, for the first of the two dates, and how many notices got none
    return ({**head, "base": X["base"], **late, "kinds": KINDS, "co": {str(c): name[c] for c in sorted({r[0] for r in rows})}, "ev": rows},
            {**head, "new": len(of("new")), "named": len(of("new") - {r[0] for r in rows if lately(r, last) == "new" and r[3] != "n"}), "end": len(of("end")), "open": len({r[0] for r in rows if r[3] == "o"}), "top": first and [*name[first[0]], KINDS[first[1]], ce.iso(first[2] + ce.o(X["base"]))]})


def events(X, files):
    """events.json: {cik: [[kind, day reported, o, c, d or n, day closed], ...]}, the latest first. Days are counted from 1970-01-01, not from the
    base of the other files, because a browser keeps them to know what it has shown already."""
    day, c = lambda s: ce.o(s) - ce.o("1970-01-01"), {}
    for k in sorted(files.keys() & {v[1] for v in X["c"].values()}):
        rows = [[KINDS.index(e["k"]), day(e["on"]), e["st"][0]] + ([day(e["off"])] if "off" in e else []) for e in files[k]["ev"]]
        c[str(k)] = sorted(rows + [[KINDS.index(n), day(d), "n"] for n, d, *_ in files[k]["sec"]], key=lambda r: (-r[-1] if len(r) > 3 else -r[1], r[0], r[1]))
    return {"asof": X["asof"], "read": X["read"], "kinds": KINDS, "c": c}


def made():
    X = json.loads((ce.OUT / "index.json").read_text(encoding="utf-8"))
    L = ce.OUT / "late.json"
    files = {int(p.stem): json.loads(p.read_text(encoding="utf-8")) for p in (ce.OUT / "c").glob("*.json")}
    return [text(d) for d in feed(X, files, json.loads(L.read_text(encoding="utf-8")) if L.exists() else None)] + [text(events(X, files), "]],\"")]


def text(d, line="],["):
    """One row, or one company, a line: a day's commit then changes a few lines."""
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace(line, line[:-1] + "\n" + line[-1]) + "\n"


FILES = (ce.OUT / "list.json", ce.OUT / "week.json", ce.OUT / "events.json")


def check():
    if not (ce.OUT / "index.json").exists():
        return print("companies list: no company data yet")
    for p, d in zip(FILES, made()):
        if not p.exists() or p.read_text(encoding="utf-8") != d:
            sys.exit(f"{p.relative_to(ce.ROOT)} is not what docs/e gives: run scripts/company_feed.py")
    print("companies list check passed")


def selftest():
    X = {"asof": "2026-12-21", "read": "r", "base": "2024-01-01", "c": {"AA": ["A Inc", 1, 0, "L"], "BB": ["B Inc", 2, 0, "S"]}}
    ev = lambda k, on, st, **m: {"k": k, "on": on, "st": st, **m}
    F = lambda E, **sec: {c: {"ev": e, "sec": sec.get(f"s{c}", [])} for c, e in E.items()}
    E = {1: [ev("late_10q", "2026-12-18", "open"), ev("auditor", "2026-03-02", "closed", off="2026-12-15"), ev("cyber", "2026-02-01", "dated")],
         2: [ev("auditor", "2026-05-01", "open"), ev("impairment", "2026-12-15", "dated"), ev("restructuring", "2026-12-14", "dated"), ev("late_10k", "2026-12-15", "closed", off="2026-12-21"),
             ev("late_10q", "2026-08-14", "closed", off="2026-12-14")],
         3: [ev("auditor", "2026-12-20", "open")]}
    L, W = feed(X, F(E, s1=[["3.01", "2026-12-19", "a", 2], ["4.02", "2026-05-05", "b", 1]]))
    last = ce.o("2026-12-21") - ce.o("2024-01-01")
    assert [(r[0], KINDS[r[1]], lately(r, last)) for r in L["ev"]] == [(2, "late_10k", "end"), (1, "3.01", "new"), (1, "late_10q", "new"), (1, "auditor", "end"), (2, "impairment", "new"), (2, "auditor", "")], L["ev"]
    assert W == {"asof": "2026-12-21", "read": "r", "days": 7, "new": 2, "named": 0, "end": 2, "open": 2, "top": ["AA", "A Inc", "L", "late_10q", "2026-12-18"]}, W
    both = {1: [ev("auditor", "2026-12-18", "open")], 2: [ev("auditor", "2026-12-18", "open"), ev("late_10k", "2026-12-18", "open")]}
    assert feed(X, F(both))[1]["top"][:4] == ["AA", "A Inc", "L", "auditor"] and feed(X, F({2: both[2]}))[1]["top"][:4] == ["BB", "B Inc", "S", "late_10k"], "the larger company first, then the kind"
    assert feed(X, F({1: []}, s1=[["3.01", "2026-12-19", "a", 2]]))[1] == {**W, "new": 1, "named": 1, "end": 0, "open": 0, "top": None}, "a filing that is only named never leads the home line"
    acc = {1: [ev("late_10q", "2026-12-18", "open", a="1/d.htm"), ev("late_10k", "2026-03-31", "closed", off="2026-12-20", a="2/d.htm")]}
    O = {"odds": {"1": ["2026-12-19", ["2026-12-20", 60, 70, 99, 0], ["2027-03-14", 88, 90, 99]], "2": ["2026-04-01", 0, ["2026-06-29", 80, 80, 99, 1]]}, "score": {}, "rows": 2, "none": 3, "void": 1, "test": {"n": 9, "ext": [62.0, 61.0], "long": [1, 1]}}
    Z = feed(X, F(acc), O)[0]
    assert [r[5:] for r in Z["ev"]] == [[], [[ce.o("2027-03-14") - ce.o("2024-01-01"), 88]]] and Z["late"] == {"rows": 2, "none": 3, "void": 1, "n": 0, "said": None, "came": None, "test": [9, 62.0, 61.0]}, "the first date has passed, so the next one is shown; none for a closed event"
    assert L["co"] == {"1": ["AA", "A Inc", "L"], "2": ["BB", "B Inc", "S"]} and json.loads(text(L)) == L
    V = events(X, F(E, s1=[["3.01", "2026-12-19", "a", 2]]))
    n = ce.o("2026-12-21") - ce.o("1970-01-01")
    assert [(KINDS[r[0]], n - r[1], *r[2:]) for r in V["c"]["1"]] == [("3.01", 2, "n"), ("late_10q", 3, "o"), ("auditor", 294, "c", n - 6), ("cyber", 323, "d")] and set(V["c"]) == {"1", "2"}, V["c"]["1"]
    assert json.loads(text(V, "]],\"")) == V and text(V, "]],\"").count("\n") == 2, "one line for each company"
    print("companies list selftest passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.check:
        return check()
    for p, d in zip(FILES, made()):
        ce.write(p, d)
    print("companies list:", FILES[1].read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    main()
