#!/usr/bin/env python3
"""What happened next to companies that had the same kind of event, 2015 to 2024: the base rate beside each event in the ticker box.

A count of past cases, not this company's odds and not a forecast. One case = a company's first event of a kind in 365 days; the
outcome is looked for in the 365 days after it. The comparison is the average company of the same size: every annual report filed in
the same ten years is one case. Definitions and the line shown per kind: research/company/preregistration2.json, "base_rates".

  python scripts/company_rates.py --zip FILE   # one-off, from the SEC's bulk file; the first time it also reads about 11,500 old
                                               # exchange notices and debt filings (research/company/history.csv keeps the readings)
  python scripts/company_rates.py --selftest   # the counting on made-up filings, no network
  python scripts/company_rates.py --check      # docs/e/rates.json is what base_rates.json and the lists of cases say, no network
"""
import argparse, bisect, collections, csv, io, json, os, sys, time, zipfile

import company_events as ce
import company_text as ct

FROM, TO, SINCE = "2015-01-01", "2025-01-01", "2013-06-01"      # cases from FROM to the day before TO; filings are read from SINCE
RATES, PAGE, HIST, CASES = ce.RD / "base_rates.json", ce.OUT / "rates.json", ce.RD / "history.csv", ce.RD / "cases"
OUTCOMES = ("late", "nonreliance", "auditor", "listing", "delist", "default", "bankruptcy", "charge")
SHOW = {"late_10k": "late", "late_10q": "late", "auditor": "late", "restructuring": "charge", "impairment": "charge"}
ON_PAGE = tuple(x for x in OUTCOMES if x not in ce.HELD + ("delist",))      # the three kinds that failed the reading test are not shown as outcomes either
MIN_N, TOP, DAYS = 30, 5, (5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 270, 365)
Case = collections.namedtuple("Case", "kind why size got days float name cik row")
o = ce.o


# ------------------------------------------------------------------ the filings
def scan(job):
    """Companies of one share of the bulk file that filed as listed operating companies at some time since SINCE."""
    path, k, n = job
    out = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for f in sorted(x for x in names if len(x) == 18 and x.startswith("CIK"))[k::n]:
            raw = z.read(f)
            if b'"operating"' in raw and b'"001-' in raw and (b'"10-K' in raw or b'"10-Q' in raw):
                co = ce.company(z, names, int(f[3:13]), SINCE)
                if co["sic"] and co["sic"] not in ("6189", "6770") and any(r.form in ce.PERIODIC and r.num.startswith("001-") for r in co["rows"]):
                    out.append(co)
    return out


def listed_on(co):
    """day -> was the company listed then? (last annual or quarterly report at most REPORT_AGE days old, file number 001-)"""
    per = [(o(r.filed), r.num.startswith("001-")) for r in co["rows"] if r.form in ce.PERIODIC]
    at = [d for d, _ in per]
    return lambda d: (lambda i: i > 0 and d - at[i - 1] <= ce.REPORT_AGE and per[i - 1][1])(bisect.bisect_right(at, d))


def to_read(cos):
    """Old exchange notices and debt filings of companies listed on that day, and the amended reports that can end a do-not-rely
    notice: [(cik, row, items)]."""
    out = []
    for co in cos:
        on = listed_on(co)
        for r in co["rows"]:
            its = set(r.items.split(","))
            got = [i for i in ("3.01", "2.04") if i in its and not (i == "3.01" and {"2.01", "5.01"} & its)]
            if r.form == "8-K" and got and "2014-01-01" <= r.filed < "2025-12-20" and on(o(r.filed)):
                out.append((co["cik"], r, got))
        fix = {}
        for x in co["rows"]:
            if x.form == "8-K" and "4.02" in x.items.split(",") and FROM <= x.filed < TO and on(o(x.filed)):
                end = next((r.filed for r in co["rows"] if r.filed >= ce.since(x) and r.form in ("10-K", "10-KT")), "9999")
                fix.update({r.acc: r for r in co["rows"] if r.form in ce.AMENDED and ce.since(x) <= r.filed <= min(end, ce.iso(o(x.filed) + ce.KEEP_OPEN))})
        out += [(co["cik"], r, ["restates"]) for r in fix.values()]
    return out


def history(cos):
    """{accession: {"3.01": what company_text.short says, e.g. "price", "price!+size" (! the exchange has decided to delist), "size~" (a
    hearings panel lets the company stay), "leave" or "-" (nothing), "2.04": "default", "own" or "-", "restates": "yes" or "no"
    (does an amended report carry corrected figures?)}}, read once."""
    H = {}
    if HIST.exists():
        for r in csv.DictReader(open(HIST, encoding="utf-8")):
            H.setdefault(r["acc"], {})[r["item"]] = r["reads"]
    jobs = [j for j in to_read(cos) if j[1].acc not in H]
    print(f"old filings to read: {len(jobs)}, read before: {len(H)}", flush=True)
    R = {}
    failed = ce.read_all(jobs, R, time.time() + 4 * 3600)
    for _, r, items in jobs:
        for i in items if r.acc in R else ():
            f = R[r.acc].get(i) or {}
            H.setdefault(r.acc, {})[i] = ("yes" if f else "no") if i == "restates" else ct.short(f) if i == "3.01" else f.get("debt") or "-"
    if jobs:
        rows = sorted((r.filed, c, r.acc, i, H[r.acc][i]) for c, r, items in to_read(cos) if r.acc in H for i in items)
        with open(HIST, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["filed", "cik", "acc", "item", "reads"])
            w.writerows(rows)
    print(f"could not read {len(failed)}", flush=True)
    return H, len(failed)


# ------------------------------------------------------------------ cases and outcomes of one company
def days_by_kind(co, H):
    """Every event of the company: {kind: sorted [(day, reason or period, row)]}; exchange notices and defaults by what the text says,
    a filing about two listing rules once for each."""
    by = collections.defaultdict(list)
    for r in co["rows"]:
        d, its = o(r.filed), set(r.items.split(",")) if r.form == "8-K" else set()
        if r.form in ce.FAMILY:
            by["late_10k" if r.form == "NT 10-K" else "late_10q"].append((d, r.period, r))
        for i in its & set(ce.ITEM):
            said = H.get(r.acc, {}).get(i, "-") if i in ("3.01", "2.04") else ""
            if i == "3.01":
                by["listing"] += [(d, why + "~" * said.endswith("~"), r) for why in said.rstrip("~").split("+") if why not in ("", "-", "leave")]
            elif i != "2.04" or said == "default":
                by[ce.ITEM[i]].append((d, said, r))
    return by


def starts(evs, ends=(), keep=0):
    """The days on which a new event starts, as the page counts events. A filing that belongs to the one before it is no second event:
    the new auditor named after the old one left (until one of the days in ends), the next step of a bankruptcy (within keep days)."""
    days = [d for d, _, _ in evs]
    return [(d, None) for was, d in zip([None] + days, days) if was is None or any(was < x < d for x in ends) or keep and d - was > keep]


def outcome_days(by, annual):
    """{outcome: the days it happened on}; annual: the days on which annual reports were filed."""
    late = sorted((d, p) for k in ("late_10k", "late_10q") for d, p, _ in by[k])
    return {"late": late, **{k: [(d, None) for d, _, _ in by[k]] for k in ("nonreliance", "listing", "default")},
            "auditor": starts(by["auditor"], annual), "bankruptcy": starts(by["bankruptcy"], keep=ce.KEEP_OPEN),
            "delist": [(d, None) for d, w, _ in by["listing"] if w.endswith("!")],
            "charge": sorted((d, None) for k in ("restructuring", "impairment") for d, _, _ in by[k])}


def after(days, d, not_period=None):
    """The first day it happened on in the 365 days after day d, or None. A second notice for the same report is not a second late report."""
    return next((x for x, p in days if d < x <= d + ce.YEAR and not ce.same_period(p, not_period)), None)


def closing(co, kind, r, ends):
    """Days until the late report was filed, or until corrected figures were filed after a do-not-rely notice (0 when they came
    first), by the same rules as on the page; None = never."""
    y = ce.late_close(co["rows"], r) if kind.startswith("late") else next((x for x in co["rows"] if ends(x, r)), None)
    return max(0, o(y.filed) - o(r.filed)) if y else None


def cases(co, H, size_at):
    """The cases of one company, and its average-company cases. got: {outcome: first day or None}; days: until it closed, "" when not tracked."""
    by, on, out = days_by_kind(co, H), listed_on(co), []
    came = outcome_days(by, [o(r.filed) for r in co["rows"] if r.form in ("10-K", "10-KT")])
    ends = ce.corrected({r.acc: {"restates": True} for r in co["rows"] if H.get(r.acc, {}).get("restates") == "yes"})
    lo, hi = o(FROM), o(TO)

    def case(kind, why, d, r, own, days):
        size, usd = size_at(co["cik"], d)
        name = next((n for n, to in sorted(co.get("former", []), key=lambda f: f[1]) if r.filed <= to), co["name"])       # at that time
        out.append(Case(kind, why, size, {k: after(v, d, own if k == "late" else None) for k, v in came.items()}, days, usd, name, co["cik"], r))

    for kind, evs in by.items():
        last = {}
        for d, why, r in evs:
            tag = why.rstrip("!~") if kind == "listing" else ""
            new = d - last.get(tag, -9999) > ce.YEAR
            last[tag] = d
            if new and lo <= d < hi and on(d) and not (kind == "listing" and why[-1] in "!~"):      # a case starts with a warning, not with a later step
                case(kind, tag, d, r, r.period if kind.startswith("late") else None, closing(co, kind, r, ends) if kind in ("late_10k", "late_10q", "nonreliance") else "")
    for r in co["rows"]:
        if r.form == "10-K" and r.num.startswith("001-") and lo <= o(r.filed) < hi:
            case("average", "", o(r.filed), r, None, "")
    return out


# ------------------------------------------------------------------ the public float at the time
def floats():
    """{cik: sorted [(day, USD or None)]} of every float on an annual report's cover, 2012 to 2024, typing errors of scale put right."""
    return {c: sorted((d, x) for d, (x, _) in v.items()) for c, v in ce.floats([(y, q) for y in range(2012, 2025) for q in range(1, 5)]).items()}


def size_at(F):
    """(cik, day) -> (S, M, L or "", USD): the last float known on that day. It is printed about 60 days or more after its own date."""
    def at(cik, d):
        v = F.get(cik) or []
        i = bisect.bisect_right([a for a, _ in v], d - 60)
        size = ce.size_of([v[i - 1][1], ce.iso(v[i - 1][0])], ce.iso(d)) if i else ""
        return size, v[i - 1][1] if size else None
    return at


# ------------------------------------------------------------------ counting and writing
def table(C):
    """{kind: {size or "all": {"n", outcome: number of cases}}}; exchange notices also by reason, as "listing:price"."""
    T = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for kind, why, size, got, *_ in C:
        for k in (kind,) + ((f"{kind}:{why}",) if why else ()):
            for s in ("all",) + ((size,) if size else ()):
                T[k][s]["n"] += 1
                T[k][s].update({x: 0 for x in OUTCOMES} | {x: 1 for x, v in got.items() if v})
    return {k: {s: {x: v[x] for x in ("n",) + OUTCOMES} for s, v in sorted(t.items())} for k, t in sorted(T.items())}


def closings(C):
    """{kind: {size: {"n", "by": [cases closed within DAYS[i] days], "days": every closing time, sorted}}}"""
    T = collections.defaultdict(lambda: collections.defaultdict(list))
    for kind, _, size, _, g, *_ in C:
        if g != "":
            for s in ("all",) + ((size,) if size else ()):
                T[kind][s].append(g)
    return {k: {s: {"n": len(v), "by": [sum(g is not None and g <= n for g in v) for n in DAYS], "days": sorted(g for g in v if g is not None and g <= ce.KEEP_OPEN)}
                for s, v in sorted(t.items())} for k, t in sorted(T.items())}


def pct(a, n):
    """Whole percents from 10 up, one decimal below."""
    p = 100 * a / n
    return round(p) if p >= 9.95 else round(p, 1)


def page(B):
    """What the page loads, for the kinds it shows: per kind and size the outcome shown, [cases, percent, percent for the average
    company], and closing times. base_rates.json keeps the counts of every kind."""
    line = {}
    for k, t in B["next_year"].items():
        kind = k.split(":")[0]
        if kind == "average" or kind not in SHOW:
            continue
        x, avg = SHOW[kind], B["next_year"]["average"]
        line[k] = {"to": x, **{s: [v["n"], pct(v[x], v["n"]), pct(avg[s][x], avg[s]["n"])] for s, v in t.items() if v["n"] >= MIN_N}}
        line[k]["more"] = {s: {y: [pct(v[y], v["n"]), pct(avg[s][y], avg[s]["n"])] for y in ON_PAGE} for s, v in t.items() if v["n"] >= MIN_N}
    return {"years": [FROM[:4], str(int(TO[:4]) - 1)], "next": line, "close": {k: {s: {"n": v["n"], "days": v["days"]} for s, v in t.items() if v["n"] >= MIN_N} for k, t in B["closing"].items() if k in ce.SHOWN}}


def write_cases(C):
    """research/company/cases: every case behind a percentage on the page, with what followed it and the filing."""
    for kind in SHOW:
        text = io.StringIO()
        w = csv.writer(text, lineterminator="\n")
        w.writerow(["filed", "company", "size", "float_usd", *(["days_until_filed"] if kind.startswith("late") else []), *ON_PAGE, "filing"])
        for c in sorted((c for c in C if c.kind == kind), key=lambda c: (c.row.filed, c.cik)):
            w.writerow([c.row.filed, c.name, c.size, c.float and int(c.float), *(["never" if c.days is None else c.days] if kind.startswith("late") else []),
                        *(c.got[k] and ce.iso(c.got[k]) for k in ON_PAGE), ce.doc_url(c.cik, c.row.acc, c.row.doc)])
        ce.write(CASES / f"{kind}.csv", text.getvalue())


def read_cases():
    return {k: list(csv.DictReader(open(CASES / f"{k}.csv", encoding="utf-8", newline=""))) for k in SHOW}


def largest(L):
    """{kind: {size: the TOP largest companies, each with its largest case: [company, day, days until filed or null, {outcome: day}, path of the filing at the SEC]}}"""
    def lines(rows):
        best = {}
        for r in sorted(rows, key=lambda r: -int(r["float_usd"])):
            path = r["filing"].split("/data/")[1]
            best.setdefault(path.split("/")[0], [r["company"], r["filed"], int(r["days_until_filed"]) if r.get("days_until_filed", "never") != "never" else None, {k: r[k] for k in ON_PAGE if r[k]}, path])
        return list(best.values())[:TOP]
    return {k: {s: lines(r for r in v if r["size"] == s) for s in "LMS"} for k, v in L.items()}


def write_page(B):
    ce.write(PAGE, json.dumps(page(B) | {"top": largest(read_cases())}, separators=(",", ":"), ensure_ascii=False) + "\n")


def run(path):
    from concurrent.futures import ProcessPoolExecutor
    t0, n = time.time(), os.cpu_count() or 2
    with ProcessPoolExecutor(n) as ex:
        cos = [c for part in ex.map(scan, [(path, k, n) for k in range(n)]) for c in part]
    print(f"{len(cos)} companies filed as listed operating companies since {SINCE}, {time.time() - t0:.0f}s", flush=True)
    H, failed = history(cos)
    if failed > 100:
        sys.exit("too many old filings could not be read; run again")
    at = size_at(floats())
    C = [c for co in cos for c in cases(co, H, at)]
    B = {"note": "Counts of past cases, 2015 to 2024. Definitions: preregistration2.json, base_rates. Written by scripts/company_rates.py; do not edit by hand.",
         "bulk_file": ce.dt.datetime.fromtimestamp(os.path.getmtime(path), ce.dt.timezone.utc).strftime("%Y-%m-%d"), "companies": len(cos), "unread": failed,
         "days": DAYS, "next_year": table(C), "closing": closings(C)}
    ce.write(RATES, json.dumps(B, indent=1) + "\n")
    write_cases(C)
    write_page(B)
    for k, t in B["next_year"].items():
        for s, v in t.items():
            print(f"{k:16}{s:4}n={v['n']:6}", *[f"{x} {v[x] / v['n']:.1%}" for x in OUTCOMES])


def check():
    B = json.loads(RATES.read_text(encoding="utf-8"))
    L = read_cases()
    if json.loads(PAGE.read_text(encoding="utf-8")) != json.loads(json.dumps(page(B) | {"top": largest(L)})):
        sys.exit("docs/e/rates.json is not what research/company/base_rates.json and cases/ say; run scripts/company_rates.py")
    for k, v in L.items():
        for s, t in B["next_year"][k].items():
            of = [r for r in v if s in ("all", r["size"])]
            if [len(of), *(sum(r[x] != "" for r in of) for x in ON_PAGE)] != [t[x] for x in ("n",) + ON_PAGE]:
                sys.exit(f"base rates: cases/{k}.csv does not add up to the counts of base_rates.json ({s})")
    for k, t in B["next_year"].items():
        for s, v in t.items():
            if any(not 0 <= v[x] <= v["n"] for x in OUTCOMES):
                sys.exit(f"base rates: impossible count in {k} {s}")
    print(f"company base rates check passed: {B['companies']} companies, {sum(t['all']['n'] for k, t in B['next_year'].items() if ':' not in k and k != 'average')} cases")


def selftest():
    n = [0]

    def co(*rows):
        rs = []
        for form, filed, *rest in rows:
            n[0] += 1
            per, items = list(rest) + ["", ""][len(rest):]
            rs.append(ce.Row(form, filed, per, items, f"a{n[0]}", f"{filed}T{n[0]:04d}", "a.htm", "001-1"))
        return {"cik": 7, "rows": rs, "name": "New Name Inc", "former": [["Old Name Inc", "2019-05-31"]]}
    size = size_at({7: [(o("2018-06-30"), 1e9)]})
    c = co(("10-K", "2019-03-01", "2018-12-31"), ("NT 10-Q", "2019-05-10", "2019-03-31"), ("NT 10-Q", "2019-05-12", "2019-03-31"), ("10-Q", "2019-05-20", "2019-03-31"),
           ("8-K", "2019-06-01", "", "3.01"), ("8-K", "2019-07-01", "", "3.01"), ("8-K", "2019-08-01", "", "2.04"), ("8-K", "2019-09-01", "", "1.03"), ("8-K", "2019-10-01", "", "3.01,5.01"))
    a = [r.acc for r in c["rows"]]
    got = cases(c, {a[4]: {"3.01": "price"}, a[5]: {"3.01": "price!"}, a[6]: {"2.04": "-"}}, size)
    by = {k: (w, s, sorted(x for x, v in out.items() if v), g) for k, w, s, out, g, *_ in got}
    assert by["late_10q"] == ("", "L", ["bankruptcy", "delist", "listing"], 10), by      # the second notice is for the same report; the company's own debt move is no default
    assert by["listing"] == ("price", "L", ["bankruptcy", "delist", "listing"], "") and by["average"][2] == ["bankruptcy", "delist", "late", "listing"]
    assert "default" not in by and by["bankruptcy"][2] == []
    # an auditor leaves and the next one is named: one change, over with the annual report; a petition and the confirmed plan: one bankruptcy
    def followed(*more):
        q = co(("10-K", "2019-03-01", "2018-12-31"), ("8-K", "2019-04-01", "", "4.01"), ("8-K", "2019-05-01", "", "1.03"), ("NT 10-Q", "2019-05-10", "2019-03-31"),
               ("8-K", "2019-05-20", "", "4.01"), ("10-K", "2020-02-20", "2019-12-31"), ("8-K", "2020-03-20", "", "1.03"), *more)
        return {k: [x for x, v in out.items() if v] for k, _, _, out, *_ in cases(q, {}, size) if k in ("auditor", "late_10q")}
    assert followed() == {"auditor": ["late", "bankruptcy"], "late_10q": []}
    assert followed(("8-K", "2020-03-25", "", "4.01")) == {"auditor": ["late", "auditor", "bankruptcy"], "late_10q": ["auditor"]}
    assert starts([(1, "", 0), (5, "", 0), (9, "", 0)], [0, 5, 7]) == [(1, None), (9, None)] and starts([(1, "", 0), (700, "", 0), (1500, "", 0)], keep=730) == [(1, None), (1500, None)]
    first = {c.kind: c for c in got}
    assert first["late_10q"].got["bankruptcy"] == o("2019-09-01") and [first[k].name for k in ("late_10q", "bankruptcy")] == ["Old Name Inc", "New Name Inc"] and first["late_10q"].float == 1e9
    two = cases(c, {a[4]: {"3.01": "price+size"}, a[5]: {"3.01": "price~"}, a[8]: {"3.01": "board!+size!"}}, size)
    assert [(w, sorted(x for x, v in out.items() if v)) for k, w, _, out, *_ in two if k == "listing"] == [("price", ["bankruptcy", "delist", "listing"]), ("size", ["bankruptcy", "delist", "listing"])]
    # a do-not-rely notice ends with corrected figures, not with any amended report; the corrected report can come days before the notice
    c = co(("10-K", "2019-03-01", "2018-12-31"), ("10-Q/A", "2019-04-29", "2018-09-30"), ("8-K", "2019-05-01", "2019-04-28", "4.02"), ("10-Q", "2019-05-10", "2019-03-31"), ("10-K/A", "2019-06-01", "2018-12-31"), ("10-Q/A", "2019-06-20", "2018-09-30"), ("10-K", "2020-03-01", "2019-12-31"))
    a = [r.acc for r in c["rows"]]
    days = lambda **fixed: next(g for k, _, _, _, g, *_ in cases(c, {a[int(n[1:])]: {"restates": v} for n, v in fixed.items()}, size) if k == "nonreliance")
    assert [r.acc for _, r, its in to_read([c]) if its == ["restates"]] == [a[1], a[4], a[5]]
    assert days(f1="no", f4="no", f5="yes") == 50 and days(f1="yes") == 0 and days(f4="no") == 305
    assert [size(7, o(d)) for d in ("2018-07-15", "2018-09-15", "2021-06-01")] == [("", None), ("L", 1e9), ("", None)]
    many = [("late_10q", "", "L", {"late": i < 45}, i if i < 80 else None) for i in range(100)] + [("average", "", "L", {"late": i < 2}, "") for i in range(100)]
    P = page({"next_year": table(many), "closing": closings(many)})
    assert P["next"]["late_10q"]["L"] == [100, 45, 2.0] and P["close"]["late_10q"]["L"]["n"] == 100 and len(P["close"]["late_10q"]["L"]["days"]) == 80
    assert "L" not in page({"next_year": table(many[:20] + many[100:]), "closing": closings(many[:20])})["next"]["late_10q"], "too few cases: no line"
    row = lambda i: {"filed": "2019-05-10", "company": f"No {i}", "size": "L" if i else "S", "float_usd": str(10 ** i), "days_until_filed": "never" if i == 7 else "3", "late": "", "auditor": "2019-06-01",
                     "bankruptcy": "", "charge": "", "filing": ce.doc_url(5 if i == 5 else 100 + i // 2 if i in (6, 7) else i, "1-2", "a.htm")}
    top = largest({"late_10q": [row(i) for i in range(9)]})["late_10q"]              # 6 and 7 are the same company
    assert [x[0] for x in top["L"]] == ["No 8", "No 7", "No 5", "No 4", "No 3"] and len(top["S"]) == 1
    assert top["L"][1:3] == [["No 7", "2019-05-10", None, {"auditor": "2019-06-01"}, "103/12/a.htm"], ["No 5", "2019-05-10", 3, {"auditor": "2019-06-01"}, "5/12/a.htm"]]
    print("company base rates selftest passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    elif a.check:
        check()
    elif a.zip:
        run(a.zip)
    else:
        ap.error("say what to do: --zip FILE, --selftest or --check")


if __name__ == "__main__":
    main()
