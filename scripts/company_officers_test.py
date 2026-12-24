#!/usr/bin/env python3
"""The reading test of the officer rules ("test" in research/company/officers_preregistration.json): does a filing really tell that the
company's own chief executive or finance chief leaves, or that a new one is named, and does the quote say so? Run once, on a year of
filings that nobody read for this item while the rules were written.

  python scripts/company_officers_test.py sample --zip FILE   # read the year, draw the sample -> officers_sample.json (once)
  python scripts/company_officers_test.py results             # officers_marks.json (one mark for each drawn change) and officers_second.json
                                                              # (a second reader's marks for some of them) -> officers_results.json
  python scripts/company_officers_test.py --check             # the results are what the marks give, and a failed test is not on the page
  python scripts/company_officers_test.py --selftest

The marks are written by reading the filings on sec.gov and committed before the second reader starts. scripts/guard.sh keeps the published files as they are.
"""
import argparse, hashlib, json, random, sys, time, zipfile

import company_events as ce
import company_officers as officers

PLAN, SAMPLE, MARKS, SECOND, RESULTS = (ce.RD / f"officers_{x}.json" for x in ("preregistration", "sample", "marks", "second", "results"))
FIELDS = ("news", "office", "quote")               # a change told as news, of this office of this company, and the quote says so


def test():
    return json.loads(PLAN.read_text(encoding="utf-8"))["test"]


def changed(names=None):
    """The program files that are not the registered ones, by their SHA-256."""
    return [f for f, h in json.loads(PLAN.read_text(encoding="utf-8"))["program"].items() if (not names or f in names) and hashlib.sha256((ce.ROOT / f).read_bytes()).hexdigest() != h]


def filings(path, T):
    """The 8-Ks of the test's year with item 5.02 of the companies that the site calls large: [(cik, row, the company's names)]."""
    X, out = json.loads((ce.OUT / "index.json").read_text(encoding="utf-8")), []
    if X["read"] != T["companies_read"]:
        sys.exit(f"docs/e/index.json is of {X['read']}, the registered list of large companies of {T['companies_read']}: run it in the commit of the registration")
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
    if changed():
        sys.exit(f"not the registered program: {changed()}")
    T = test()
    jobs, P = filings(path, T), {}
    print(len(jobs), "filings to read", flush=True)
    failed = ce.read_all(jobs, P, time.time() + ce.BUDGET, officers.reading)
    if len(failed) * 100 > len(jobs) * T["most_unread_percent"]:
        sys.exit(f"{len(failed)} filings could not be read, first {failed[:3]}; nothing was drawn, and this was not the test")
    changes, none, n = draw(jobs, P, T)
    ce.write(SAMPLE, json.dumps({"from": T["from"], "to": T["to"], "companies": len({c for c, *_ in jobs}), "filings": len(P), "unread": len(failed), "with_a_change": sum(map(bool, P.values())), "changes": n,
                                 "sample": changes, "none_sample": none}, ensure_ascii=False, indent=1) + "\n")
    print("sample written:", len(changes), "of", n, "changes")


def seconds(S, T):
    """The changes that the second reader reads, by the seed."""
    return sorted(random.Random(T["seed"] + 1).sample(sorted(e["id"] for e in S["sample"]), min(T["second"], len(S["sample"]))))


def score(S, M, D, T):
    """A change is right when all three marks are true, for the second reader (D) too where there is one. Of the filings in which nothing was
    found, how many do tell of a change."""
    m, d, none = {x["id"]: x for x in M["marks"]}, {x["id"]: x for x in D["marks"]}, {x["id"]: x for x in M["none"]}
    if set(m) != {e["id"] for e in S["sample"]} or set(none) != {e["id"] for e in S["none_sample"]}:
        sys.exit("the marks do not cover the sample")
    ok, must = lambda x: all(x[f] for f in FIELDS), seconds(S, T)
    if not set(must) <= set(d):
        sys.exit(f"the second reader has not read all of {must}")
    undone = [i for i in must if ok(m[i]) and not ok(d[i])]                # called right by the first reader and wrong by the second
    if len(undone) >= T["second_reads_all_from"] and set(d) != set(m):
        sys.exit(f"the second reader calls {undone} wrong, so has to read all {len(m)}")
    wrong, missed = sorted(i for i, x in m.items() if not ok(x) or i in d and not ok(d[i])), sorted(i for i, x in none.items() if x["missed"])
    return {"changes": len(m), "right": len(m) - len(wrong), "wrong": wrong, "passed": len(m) >= T["changes"] and len(m) - len(wrong) >= T["pass"] and len(missed) <= T["none_most"],
            "wrong_by_field": {f: sum(not x[f] or i in d and not d[i][f] for i, x in m.items()) for f in FIELDS}, "second_read": sorted(d), "second_called_wrong": sorted(i for i in d if ok(m[i]) and not ok(d[i])),
            "none_read": len(none), "none_missed": missed}


def check():
    """The page shows these changes only after a passed test, the published result is what the marks give, and the rules are the registered ones."""
    if PLAN.exists() and changed(["scripts/company_officers.py", "scripts/company_officers_test.py"] if SAMPLE.exists() else None):
        sys.exit("the program is not the registered one")
    if not PLAN.exists() or not SAMPLE.exists():
        shown = sum(e["k"] in officers.KINDS for p in (ce.OUT / "c").glob("*.json") for e in json.loads(p.read_text(encoding="utf-8"))["ev"])
        return sys.exit(f"{shown} officer changes are on the page before the test") if shown else print("company officers test: not run yet")
    T, S = test(), json.loads(SAMPLE.read_text(encoding="utf-8"))
    if (S["from"], S["to"], len(S["sample"]), len(S["none_sample"])) != (T["from"], T["to"], T["changes"], T["none"]):
        sys.exit("officers_sample.json is not the sample that the registration describes")
    got = score(S, *(json.loads(p.read_text(encoding="utf-8")) for p in (MARKS, SECOND)), T) if RESULTS.exists() else {"passed": False}
    if RESULTS.exists() and json.loads(RESULTS.read_text(encoding="utf-8")) != got:
        sys.exit("officers_results.json is not what the marks give")
    if not got["passed"] and any(e["k"] in officers.KINDS for p in (ce.OUT / "c").glob("*.json") for e in json.loads(p.read_text(encoding="utf-8"))["ev"]):
        sys.exit("officer changes are on the page without a passed test")
    print("company officers test check passed:", f"{got['right']} of {got['changes']} right" if RESULTS.exists() else "no result yet")


def selftest():
    T = {"seed": 1, "changes": 3, "none": 1, "pass": 2, "second": 2, "second_reads_all_from": 2, "none_most": 1}
    row = lambda a, d: ce.Row("8-K", d, d, "5.02", a, d, "a.htm", "001-1")
    jobs = [(1, row(f"0000000001-24-00000{n}", f"2024-0{n}-01"), {"name": "A"}) for n in range(1, 6)]
    P = {jobs[0][1].acc: {"ceo": "q1", "cfo": "q2"}, jobs[1][1].acc: {}, jobs[2][1].acc: {"cfo": "q3"}, jobs[3][1].acc: {}}      # the fifth could not be read
    changes, none, n = draw(jobs, P, T)
    assert n == 3 and sorted(x["quote"] for x in changes) == ["q1", "q2", "q3"] and len(none) == 1 and none[0]["filed"] in ("2024-02-01", "2024-04-01") and (changes, none, n) == draw(jobs, P, T)
    S = {"sample": changes, "none_sample": none}
    M = {"marks": [{"id": i, "news": True, "office": i != 2, "quote": True} for i in (1, 2, 3)], "none": [{"id": 1, "missed": True}]}
    assert len(seconds(S, T)) == 2 and seconds(S, T) == seconds(S, T)
    D = lambda *bad: {"marks": [{"id": i, "news": i not in bad, "office": True, "quote": True} for i in seconds(S, T)]}
    r = score(S, M, D(), T)
    assert r["right"] == 2 and r["passed"] and r["wrong"] == [2] and r["none_missed"] == [1] and r["wrong_by_field"] == {"news": 0, "office": 1, "quote": 0} and r["second_called_wrong"] == []
    i = next(i for i in seconds(S, T) if i != 2)
    r = score(S, M, D(i), T)
    assert r["wrong"] == sorted([2, i]) and r["second_called_wrong"] == [i] and not r["passed"], "what the second reader calls wrong is wrong"
    assert score(S, {**M, "none": [{"id": 1, "missed": False}]}, D(), {**T, "none_most": 0})["passed"] and not score(S, M, D(), {**T, "none_most": 0})["passed"], "too many missed"
    M["marks"][0]["quote"] = False
    assert not score(S, M, D(), T)["passed"]
    M["marks"][0]["quote"] = M["marks"][1]["office"] = True
    try:
        score(S, M, D(*seconds(S, T)), T)
        raise AssertionError("two called wrong by the second reader, and the rest not read")
    except SystemExit:
        pass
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
        out = score(*(json.loads(p.read_text(encoding="utf-8")) for p in (SAMPLE, MARKS, SECOND)), test())
        ce.write(RESULTS, json.dumps(out, indent=1) + "\n")
        print(json.dumps(out, indent=1))
    else:
        ap.error("say what to do: sample --zip FILE, results, --check or --selftest")


if __name__ == "__main__":
    main()
