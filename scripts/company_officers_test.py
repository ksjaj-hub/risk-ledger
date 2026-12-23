#!/usr/bin/env python3
"""The reading test of the officer rules ("test" in research/company/officers_preregistration.json): does a filing really tell that the
company's own chief executive or finance chief leaves, or that a new one is named, and does the quote say so? Run once, on a year of
filings that nobody read for this item while the rules were written.

  python scripts/company_officers_test.py sample --zip FILE   # read the year, draw the sample -> officers_sample.json (once)
  python scripts/company_officers_test.py results             # officers_marks.json (one mark for each drawn change) -> officers_results.json
  python scripts/company_officers_test.py --check             # the results are what the marks give, and a failed test is not on the page
  python scripts/company_officers_test.py --selftest

The marks are written by reading the filings on sec.gov. scripts/guard.sh keeps the published files as they are.
"""
import argparse, json, random, sys, time, zipfile

import company_events as ce
import company_officers as officers

PLAN, SAMPLE, MARKS, RESULTS = (ce.RD / f"officers_{x}.json" for x in ("preregistration", "sample", "marks", "results"))
FIELDS = ("news", "office", "quote")               # a change told as news, of this office of this company, and the quote says so


def test():
    return json.loads(PLAN.read_text(encoding="utf-8"))["test"]


def filings(path, T):
    """The 8-Ks of the test's year with item 5.02 of the companies that the site calls large: [(cik, row, the company's names)]."""
    X, out = json.loads((ce.OUT / "index.json").read_text(encoding="utf-8")), []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for c in sorted(v[1] for v in X["c"].values() if v[3] == "L"):
            co = ce.company(z, names, c, T["from"])
            out += [(c, r, {k: co[k] for k in ("name", "tickers", "former")}) for r in co["rows"] if r.form == "8-K" and officers.ITEM in r.items.split(",") and r.filed <= T["to"]]
    return out


def draw(jobs, P, T):
    """T["changes"] of the changes that the rules find, T["none"] of the filings in which they find none, by a fixed seed."""
    rng, by = random.Random(T["seed"]), {r.acc: (c, r, who["name"]) for c, r, who in jobs if r.acc in P}
    row = lambda a, **more: {"cik": by[a][0], "name": by[a][2], "filed": by[a][1].filed, "url": ce.doc_url(by[a][0], a, by[a][1].doc), **more}
    found, none = sorted((a, k) for a in by for k in P[a]), sorted(a for a in by if not P[a])
    return ([{"id": n, "k": k, **row(a, quote=P[a][k])} for n, (a, k) in enumerate(rng.sample(found, min(T["changes"], len(found))), 1)],
            [{"id": n, **row(a)} for n, a in enumerate(rng.sample(none, min(T["none"], len(none))), 1)], len(found))


def sample(path):
    if SAMPLE.exists():
        sys.exit("the sample was already drawn; the test is run once")
    T = test()
    jobs, P = filings(path, T), {}
    print(len(jobs), "filings to read", flush=True)
    failed = ce.read_all(jobs, P, time.time() + ce.BUDGET, officers.reading)
    if len(failed) > len(jobs) // 100:
        sys.exit(f"{len(failed)} filings could not be read, first {failed[:3]}; nothing was drawn")
    changes, none, n = draw(jobs, P, T)
    ce.write(SAMPLE, json.dumps({"from": T["from"], "to": T["to"], "companies": len({c for c, *_ in jobs}), "filings": len(P), "unread": len(failed), "with_a_change": sum(map(bool, P.values())), "changes": n,
                                 "sample": changes, "none_sample": none}, ensure_ascii=False, indent=1) + "\n")
    print("sample written:", len(changes), "of", n, "changes")


def score(S, M, T):
    """A change is right when all three marks are true. Of the filings in which nothing was found, how many do tell of a change."""
    m, none = {x["id"]: x for x in M["marks"]}, {x["id"]: x for x in M["none"]}
    if set(m) != {e["id"] for e in S["sample"]} or set(none) != {e["id"] for e in S["none_sample"]}:
        sys.exit("the marks do not cover the sample")
    wrong = sorted(i for i, x in m.items() if not all(x[f] for f in FIELDS))
    return {"changes": len(m), "right": len(m) - len(wrong), "wrong": wrong, "passed": len(m) >= T["changes"] and len(m) - len(wrong) >= T["pass"], "wrong_by_field": {f: sum(not x[f] for x in m.values()) for f in FIELDS},
            "none_read": len(none), "none_missed": sorted(i for i, x in none.items() if x["missed"])}


def check():
    """The page shows these changes only after a passed test, and the published result is what the marks give."""
    if not PLAN.exists() or not SAMPLE.exists():
        shown = sum(e["k"] in officers.KINDS for p in (ce.OUT / "c").glob("*.json") for e in json.loads(p.read_text(encoding="utf-8"))["ev"])
        return sys.exit(f"{shown} officer changes are on the page before the test") if shown else print("company officers test: not run yet")
    T, S = test(), json.loads(SAMPLE.read_text(encoding="utf-8"))
    if (S["from"], S["to"], len(S["sample"]), len(S["none_sample"])) != (T["from"], T["to"], T["changes"], T["none"]):
        sys.exit("officers_sample.json is not the sample that the registration describes")
    got = score(S, json.loads(MARKS.read_text(encoding="utf-8")), T) if RESULTS.exists() else {"passed": False}
    if RESULTS.exists() and json.loads(RESULTS.read_text(encoding="utf-8")) != got:
        sys.exit("officers_results.json is not what the marks give")
    if not got["passed"] and any(e["k"] in officers.KINDS for p in (ce.OUT / "c").glob("*.json") for e in json.loads(p.read_text(encoding="utf-8"))["ev"]):
        sys.exit("officer changes are on the page without a passed test")
    print("company officers test check passed:", f"{got['right']} of {got['changes']} right" if RESULTS.exists() else "no result yet")


def selftest():
    T = {"seed": 1, "changes": 3, "none": 1, "pass": 2}
    row = lambda a, d: ce.Row("8-K", d, d, "5.02", a, d, "a.htm", "001-1")
    jobs = [(1, row(f"0000000001-24-00000{n}", f"2024-0{n}-01"), {"name": "A"}) for n in range(1, 6)]
    P = {jobs[0][1].acc: {"ceo": "q1", "cfo": "q2"}, jobs[1][1].acc: {}, jobs[2][1].acc: {"cfo": "q3"}, jobs[3][1].acc: {}}      # the fifth could not be read
    changes, none, n = draw(jobs, P, T)
    assert n == 3 and sorted(x["quote"] for x in changes) == ["q1", "q2", "q3"] and len(none) == 1 and none[0]["filed"] in ("2024-02-01", "2024-04-01") and (changes, none, n) == draw(jobs, P, T)
    S = {"sample": changes, "none_sample": none}
    M = {"marks": [{"id": i, "news": True, "office": i != 2, "quote": True} for i in (1, 2, 3)], "none": [{"id": 1, "missed": True}]}
    r = score(S, M, T)
    assert r["right"] == 2 and r["passed"] and r["wrong"] == [2] and r["none_missed"] == [1] and r["wrong_by_field"] == {"news": 0, "office": 1, "quote": 0}
    M["marks"][0]["quote"] = False
    assert not score(S, M, T)["passed"]
    print("company officers test selftest passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", nargs="?", choices=["sample", "results"])
    ap.add_argument("--zip")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    elif a.check:
        check()
    elif a.do == "sample" and a.zip:
        sample(a.zip)
    elif a.do == "results":
        out = score(json.loads(SAMPLE.read_text(encoding="utf-8")), json.loads(MARKS.read_text(encoding="utf-8")), test())
        ce.write(RESULTS, json.dumps(out, indent=1) + "\n")
        print(json.dumps(out, indent=1))
    else:
        ap.error("say what to do: sample --zip FILE, results, --check or --selftest")


if __name__ == "__main__":
    main()
