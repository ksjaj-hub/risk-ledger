#!/usr/bin/env python3
"""The live record of the late report odds: writes the two odds of scripts/company_late.py for each new late notice, before the report
is there, and scores them when their date has passed. Runs only when the registered test was passed.

One row is written per notice, by the first run after the SEC's nightly file has it. A run that comes a business day late counts only the
past notices that were still unanswered by then, too; after that no row is written any more. No row either when the report came
first, or when the due date is in doubt: the odds take the legal date nearest to the notice, and the filer group on the SEC's record gives
another one. How many notices got none is told on the page. A row whose report the SEC had accepted before the row was written is void.

  python scripts/company_odds.py start --zip FILE --asof DAY  # one-off, after the test: the notices since the test's last ones -> late_live.csv
  python scripts/company_odds.py run                          # after company_events.py: new rows, scores, docs/e/late.json, once per SEC file
  python scripts/company_odds.py --check                      # rows, scores and page agree, and both program files are the registered ones; no network
  python scripts/company_odds.py --guard BASE                 # rows and scores that are in BASE are unchanged and in place
  python scripts/company_odds.py --selftest                   # made-up companies over some made-up days, no network

research/company/late_live.csv: every notice since the test, answered or not (rewritten: the day of the report is filled in).
research/company/late_forecasts.csv, late_outcomes.csv: the odds and the scores; rows are only ever added.
"""
import argparse, collections, csv, datetime as dt, json, subprocess, sys, urllib.error
from zoneinfo import ZoneInfo

import company_events as ce
import company_late as cl
import company_text as ct

o, iso = ce.o, ce.iso
LIVE, ODDS, SCORED, PAGE = ce.RD / "late_live.csv", ce.RD / "late_forecasts.csv", ce.RD / "late_outcomes.csv", ce.OUT / "late.json"
ROW = ["written", "acc", "cik", "ticker", "form", "filed", "due", "said", "miss", "waited", "ext", "p_ext", "u_ext", "n_ext", "long", "p_long", "u_long", "n_long"]
#   p: the odds; u: the usual share of the n past notices of its sort, before the common step of the last 300
POINT = ["scored", "acc", "ask", "date", "came", "by", "accepted"]
WAIT = 1                                            # business days after the notice that may have passed without the report when a row is written
START = "2026-12-24"                                # the first day whose notices get odds; those before it stand in the live list without any
LOOK = 14                                           # days: how far back the page's events are searched for notices that no list has yet
BACK = 400                                          # days of notices taken from a company's record


class Sec:
    """The SEC's current records, one company at a time, read like the bulk file."""
    def read(self, name):
        return ce.get(f"{ce.ONE.rsplit('/', 1)[0]}/{name}")

    def __contains__(self, name):
        return True


def complete(now):
    """The last day whose filings are all in: the SEC dates what it accepts after 17:30 New York time to the next business day."""
    t = now.astimezone(ZoneInfo("America/New_York"))
    return (t.date() - dt.timedelta((t.hour, t.minute) < (17, 30))).isoformat()


def waited(c, done):
    """Business days that have passed since the notice."""
    k = 0
    while cl.after(c["filed"], k + 1) <= done:
        k += 1
    return k


def dated(co, x, c):
    """The filer group on the SEC's record, for a new notice that of the day, gives the same due date as the rules of the odds."""
    return bool(x.period) and ce.due_date(c["form"], x.period, co["cat"]) == c["due"]


def turn(now, past, live, odds, points, who, record, words):
    """One run. past: the notices of 2015 to the test; live: those since; odds, points: the rows of the two published files; who: {cik:
    ticker} of the companies to look at; record(cik): a company's filings at this moment; words(cik, filing): the text of a notice.
    Returns (live brought up to date, new rows, new scores)."""
    done, stamp = complete(now), now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    live, old, fresh, at, seen = {c["acc"]: dict(c) for c in live}, {c["acc"] for c in past}, collections.defaultdict(list), {}, set()
    for cik in who:
        co = record(cik)
        if not co:
            continue
        seen.add(str(cik))
        at.update({r.acc: r.at for r in co["rows"]})
        for x, c in cl.cases_of(co, iso(o(done) - BACK), done):
            if c["acc"] in live:
                live[c["acc"]].update(closed=c["closed"], by=c["by"])
            elif c["acc"] not in old:
                c["said"] = cl.says(words(cik, x), c["filed"], c["ext"])
                live[c["acc"]] = c
                if not c["closed"] and waited(c, done) <= WAIT and dated(co, x, c):
                    fresh[waited(c, done)].append(c)
    rows = []
    for k, cs in fresh.items():
        like = [c for c in [*past, *live.values()] if cl.still(c, k)]
        said = {q: {c["acc"]: (p, u, n) for c, p, u, n, _ in cl.walk(like, q)} for q in cl.ASK}
        for c in cs:
            r = dict(dict.fromkeys(ROW, ""), written=stamp, ticker=who[int(c["cik"])], waited=str(k), **{f: c[f] for f in ("acc", "cik", "form", "filed", "due", "said", "miss")})
            for q in cl.ASK:
                r[q] = cl.limit(c, q)
                if r[q] > done and c["acc"] in said[q]:
                    r["p_" + q], r["u_" + q], r["n_" + q] = (f"{x:.3f}" if x < 1 else str(x) for x in said[q][c["acc"]])
            rows.append(r)
    new, have = [], {(r["acc"], r["ask"]) for r in points}
    for r in [*odds, *rows]:
        c = live[r["acc"]]
        for q in cl.ASK:
            if not r["p_" + q] or (r["acc"], q) in have:
                continue
            came = bool(c["closed"]) and c["closed"] <= r[q]
            if came or r[q] <= done and r["cik"] in seen:
                t = at.get(c["by"], "")
                new.append(dict(zip(POINT, [stamp, r["acc"], q, r[q], "void" if came and t[:16] <= r["written"][:16] else str(int(came)), c["by"], t])))
    return list(live.values()), sorted(rows, key=lambda r: (r["filed"], r["acc"])), new


def score(odds, points, asof):
    """How the odds have done so far, for each question: {n, said and came in %, brier}. A row counts once its date has passed, also when
    its report came earlier: otherwise the quick ones would count before the slow ones. Void rows are left out."""
    got, out = {(r["acc"], r["ask"]): r["came"] for r in points}, {}
    for q in cl.ASK:
        P = [(float(r["p_" + q]), int(got[r["acc"], q])) for r in odds if r[q] <= asof and got.get((r["acc"], q), "void") != "void"]
        if P:
            out[q] = {"n": len(P), "said": round(100 * sum(p for p, _ in P) / len(P), 1), "came": round(100 * sum(y for _, y in P) / len(P), 1), "brier": round(sum((p - y) ** 2 for p, y in P) / len(P), 3)}
    return out


def page(read, asof, live, odds, points):
    """docs/e/late.json. odds: {accession: [day written, [date, odds in %, usual share in %, of how many past notices, came?] for each question, or 0]}, of the
    last 12 months; came is 1, 0, "void" or missing. none: notices since START (from) for which no row was written."""
    got, had = {(r["acc"], r["ask"]): r["came"] for r in points}, {r["acc"] for r in odds}
    T = json.loads(cl.RESULT.read_text(encoding="utf-8"))
    ask = lambda r, q: [r[q], round(100 * float(r["p_" + q])), round(100 * float(r["u_" + q])), int(r["n_" + q]), *([x if x == "void" else int(x)] if (x := got.get((r["acc"], q))) else [])] if r["p_" + q] else 0
    return {"read": read, "asof": asof, "test": {"n": T["notices"], **{q: [T[q]["all"]["said"], T[q]["all"]["came"]] for q in cl.ASK}},
            "rows": len(odds), "none": sum(c["filed"] >= START and c["acc"] not in had for c in live), "void": len({r["acc"] for r in points if r["came"] == "void"}), "from": START,
            "score": score(odds, points, asof), "odds": {r["acc"].replace("-", ""): [r["written"][:10], *(ask(r, q) for q in cl.ASK)] for r in odds if o(asof) - o(r["filed"]) <= ce.YEAR}}


# ------------------------------------------------------------------ files
def load(path):
    return list(csv.DictReader(open(path, encoding="utf-8", newline=""))) if path.exists() else []


def add(path, fields, rows):
    fresh = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        if fresh:
            w.writeheader()
        w.writerows(rows)


def text(d):
    return json.dumps(d, separators=(",", ":")).replace('],"', '],\n"') + "\n"


def tested():
    return cl.RESULT.exists() and json.loads(cl.RESULT.read_text(encoding="utf-8"))["passed"]


def unregistered():
    """The rules of the odds stand in two files. company_late.py --check, itself one of them, compares only itself once the test is done."""
    return cl.changed(json.loads(cl.PLAN.read_text(encoding="utf-8")))


def index():
    p = ce.OUT / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def newcomers(X, known):
    """{cik: ticker} of the companies on the page with a late notice of the last days that no list has yet."""
    name, out, since = {v[1]: k for k, v in X["c"].items()}, {}, iso(o(X["asof"]) - LOOK)
    for p in sorted((ce.OUT / "c").glob("*.json")):
        ev = json.loads(p.read_text(encoding="utf-8"))["ev"]
        if int(p.stem) in name and any(e["k"].startswith("late") and e["on"] >= since and e["a"].split("/")[0] not in known for e in ev):
            out[int(p.stem)] = name[int(p.stem)]
    return out


def run(now=None):
    X = index()
    if not tested() or not X or not LIVE.exists():
        return print("late report odds: none are written (no passed test, no company data or no live list)")
    if unregistered():
        return print("::error::late report odds: none are written, because the program is not the registered one:", ", ".join(unregistered()))
    had = json.loads(PAGE.read_text(encoding="utf-8")) if PAGE.exists() else {"read": "", "asof": ""}
    if had["read"] == X["read"]:
        return print("late report odds: up to date with the SEC's file of", X["read"])
    past, live, odds, points = cl.load(cl.CASES) + cl.load(cl.TESTED), cl.load(LIVE), load(ODDS), load(SCORED)
    waiting = {r["acc"] for r in odds} - {r["acc"] for r in points if r["ask"] == "long"}
    who = {int(c["cik"]): "" for c in live if c["acc"] in waiting or not c["closed"] and cl.limit(c, "long") >= (had["asof"] or c["filed"])}
    who.update(newcomers(X, {c["acc"].replace("-", "") for c in past + live}))
    web = Sec()

    def record(cik):
        try:
            return ce.company(web, web, cik, iso(o(X["asof"]) - 1150))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            print("::warning::the SEC has no record of", cik)

    def words(cik, x):
        try:
            return ct.narrative(ct.clean(ce.get(ce.doc_url(cik, x.acc, x.doc))))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            print("::warning::no text of the notice", x.acc)
            return ""
    try:
        live, rows, new = turn(now or dt.datetime.now(dt.timezone.utc), past, live, odds, points, who, record, words)
    except ce.NO_ANSWER as e:
        return print(f"::warning::late report odds: no answer from the SEC ({e!r}); the next run tries again")
    cl.save(LIVE, live)
    add(ODDS, ROW, rows)
    add(SCORED, POINT, new)
    d = page(X["read"], X["asof"], live, odds + rows, points + new)
    ce.write(PAGE, text(d))
    print(f"late report odds: looked at {len(who)} companies, {len(rows)} new rows, {len(new)} new scores;", json.dumps({k: d[k] for k in ("rows", "none", "void", "score")}))


def start(path, asof):
    """The live list begins with the notices whose long date had not passed on the last day of the test. They get no odds."""
    if LIVE.exists():
        sys.exit("the live list has been started")
    end = json.loads(cl.PLAN.read_text(encoding="utf-8"))["test"]["asof"]
    cs, _ = cl.gather(path, iso(o(end) - cl.LONG - 30), asof)
    cl.save(LIVE, [c for c in cs if cl.limit(c, "long") > end])


# ------------------------------------------------------------------ checks
def check():
    if not LIVE.exists():
        return print("late report odds: not started")
    live, odds, points, bad = {c["acc"]: c for c in cl.load(LIVE)}, load(ODDS), load(SCORED), [f"{f} is not the registered file" for f in unregistered()]
    row = {r["acc"]: r for r in odds}
    if len(row) != len(odds) or len({(r["acc"], r["ask"]) for r in points}) != len(points):
        bad.append("a notice with two rows, or a question scored twice")
    for r in odds:
        c = live.get(r["acc"])
        if not c or any(r[q] != cl.limit(r, q) for q in cl.ASK) or any(r[f] != c[f] for f in ("cik", "form", "filed", "due", "ext")) or not 0 <= int(r["waited"]) <= WAIT or r["written"][:10] < r["filed"] \
                or any(r["p_" + q] and not 0 < float(r["p_" + q]) < 1 for q in cl.ASK):
            bad.append(f"malformed row {r['acc']}")
    for r in points:
        f = row.get(r["acc"])
        if not f or not f["p_" + r["ask"]] or r["date"] != f[r["ask"]] or r["came"] not in ("0", "1", "void") or r["scored"] < f["written"] or r["came"] == "0" and r["scored"][:10] < r["date"]:
            bad.append(f"malformed score {r['acc']} {r['ask']}")
    if PAGE.exists():
        d = json.loads(PAGE.read_text(encoding="utf-8"))
        if not tested():
            bad.append("odds on the page without a passed test")
        elif PAGE.read_text(encoding="utf-8") != text(page(d["read"], d["asof"], list(live.values()), odds, points)):
            bad.append("docs/e/late.json is not what the rows and scores give")
    if bad:
        sys.exit("late report odds check failed:\n" + "\n".join(bad[:20]))
    print(f"late report odds check passed: {len(odds)} rows, {len(points)} scores")


def guard(base):
    for p in (ODDS, SCORED):
        old = subprocess.run(["git", "show", f"{base}:{p.relative_to(ce.ROOT).as_posix()}"], cwd=ce.ROOT, capture_output=True, text=True)
        if old.returncode == 0 and not (p.exists() and p.read_text(encoding="utf-8").startswith(old.stdout)):
            sys.exit(f"{p.name}: rows that were already published changed or are gone")
    print("late report odds: append-only")


def selftest():
    utc = lambda s: dt.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)
    assert complete(utc("2026-11-12 08:00")) == "2026-11-11" and complete(utc("2026-11-12 22:29")) == "2026-11-11" and complete(utc("2026-11-12 22:30")) == "2026-11-12"
    assert complete(utc("2026-11-13 03:00")) == "2026-11-12" and complete(utc("2026-07-07 21:30")) == "2026-07-07", "summer time"
    assert [waited({"filed": "2026-11-10"}, d) for d in ("2026-11-10", "2026-11-11", "2026-11-12", "2026-11-16")] == [0, 0, 1, 3], "the 11th is a holiday"

    # 300 past notices of 10-Qs that hoped to file within the extra days, three of four answered, and three companies in November 2026
    past = [dict(zip(cl.FIELDS, [iso(o("2025-01-06") + k), "1", "10-Q", f"0000000000-25-{k:06}", iso(o("2025-01-06") + k), iso(o("2025-01-11") + k), "yes", "0", iso(o("2025-01-08") + k) if k % 4 else "", ""])) for k in range(300)]
    R = lambda form, filed, per, at="21:00": ce.Row(form, filed, per, "", f"{form[-1]}{form[0]}-{filed}", f"{filed}T{at}:00.000Z", "d.htm", "001-1")
    base = [R("10-K", "2026-02-20", "2025-12-31"), R("10-Q", "2026-05-08", "2026-03-31"), R("10-Q", "2026-08-07", "2026-06-30")]
    nt, report = [R("NT 10-Q", f"2026-11-{d}", "2026-09-30") for d in (10, 12, 20)], {}
    names, group = {1: "A", 2: "B", 3: "C"}, {1: "Accelerated filer", 2: "Accelerated filer", 3: "Non-accelerated filer"}

    def record(cik):
        rows = sorted([*base, nt[cik - 1], *report.get(cik, [])], key=lambda r: r.filed)
        rows = [r._replace(acc=f"{cik}{r.acc}") for r in rows if r.at[:16].replace("T", " ") <= clock]
        return {"cik": cik, "name": names[cik], "tickers": [names[cik]], "exchanges": ["NYSE"], "sic": "3000", "sicd": "", "fye": "1231", "cat": group[cik], "type": "operating", "amended": [], "rows": rows}
    live, odds, points, clock = [], [], [], ""

    def day(when, *who):
        nonlocal live, odds, points, clock
        clock = when
        live, rows, new = turn(utc(when), past, live, odds, points, {c: names[c] for c in who}, record, lambda *_: "The Company expects to file within the extension period.")
        odds, points = odds + rows, points + new
        return [(r["ticker"], r["waited"], r["p_ext"][:3], r["n_ext"], r["ext"], r["long"]) for r in rows], [(r["acc"][0], r["ask"], r["came"]) for r in new]
    group[1], clock = "Non-accelerated filer", "2026-11-10 23:00"
    assert not turn(utc(clock), past, [], [], [], {1: "A"}, record, lambda *_: "")[1], "its filer group has until the 16th, so the nearest legal date, the 9th, is in doubt"
    group[1] = "Accelerated filer"
    assert day("2026-11-10 23:00", 1) == ([("A", "0", "0.7", "300", "2026-11-16", "2027-02-07")], []), "after 17:30 the day of the notice is over"
    assert day("2026-11-11 08:00", 1) == ([], [])
    report[1] = [R("10-Q", "2026-11-16", "2026-09-30")]
    report[2] = [R("10-Q", "2026-11-13", "2026-09-30", "12:00")]
    assert day("2026-11-13 14:00", 1, 2) == ([], []) and live[1]["closed"] == "2026-11-13", "the report was there before the row"
    assert day("2026-11-17 09:00", 1) == ([], [("1", "ext", "1"), ("1", "long", "1")])
    a, b = day("2026-11-24 09:00", 3)
    assert a == [("C", "1", "", "", "2026-11-23", "2027-02-14")] and not b and int(odds[-1]["n_long"]) == sum(cl.still(c, 1) for c in past) < 300, "a day late: the extra days are over, and the long odds count only those unanswered after a day"
    report[3] = [R("10-Q", "2026-11-24", "2026-09-30", "08:59")]
    assert day("2026-11-25 08:00", 3) == ([], [("3", "long", "void")]), "the SEC had accepted it a minute before the row was written"
    assert score(odds, points, "2026-11-15") == {} and list(score(odds, points, "2026-11-25")) == ["ext"], "the report came early, but its date has not passed"
    assert score(odds, points, "2027-03-01") == {"ext": {"n": 1, "said": round(100 * float(odds[0]["p_ext"]), 1), "came": 100.0, "brier": round((1 - float(odds[0]["p_ext"])) ** 2, 3)}, "long": {"n": 1, "said": round(100 * float(odds[0]["p_long"]), 1), "came": 100.0, "brier": round((1 - float(odds[0]["p_long"])) ** 2, 3)}}
    odds.append(dict(odds[0], acc="1late", p_ext="0.500", p_long="0.900"))
    live.append(dict(live[0], acc="1late", closed="", by=""))
    x = turn(utc("2026-11-17 09:00"), past, live, odds, points, {}, record, None)[2]
    assert not x and [(r["ask"], r["came"]) for r in turn(utc("2026-11-17 09:00"), past, live, odds, points, {1: "A"}, record, None)[2]] == [("ext", "0")], "no score before the company's record was read"
    p = page("r", "2026-12-28", [dict(live[0], acc=a, filed=d) for a, d in (("x", "2026-12-23"), ("y", START), ("z", "2026-12-28"))], [dict(odds[0], acc="z", filed="2026-12-28")], [])
    assert (p["rows"], p["none"], p["void"], p["from"]) == (1, 1, 0, START), "a notice since START without a row is counted, one from before is not"
    real, cl.changed = cl.changed, lambda P: ["scripts/company_text.py"]
    assert unregistered() == ["scripts/company_text.py"]
    cl.changed = real
    print("late report odds selftest passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", choices=["start", "run"])
    ap.add_argument("--zip")
    ap.add_argument("--asof")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--guard", metavar="BASE")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.guard:
        return guard(a.guard)
    if a.check:
        return check()
    if a.what == "start":
        start(a.zip, a.asof)
    elif a.what == "run":
        run()


if __name__ == "__main__":
    main()
