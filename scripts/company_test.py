#!/usr/bin/env python3
"""The reading tests of the company events ("test" in research/company/preregistration.json and preregistration2.json), on filings
not read while the rules were written. The first one failed on 2026-12-23 (55 of 60, 57 needed); its files stay as they are.

  python scripts/company_test.py sample --zip FILE   # judge every company as of the test day, draw the sample -> test2_sample.json (once)
  python scripts/company_test.py results             # test2_marks.json (one mark per sampled event) -> test2_results.json
  python scripts/company_test.py results --test 1    # the same for the first test
  python scripts/company_test.py --selftest

The sample is drawn by a fixed seed from what the program itself says for that day; the marks are written by reading the filings on sec.gov.
"""
import argparse, collections, json, random, sys

import company_events as ce
import company_rates as cr

FIELDS = ("event", "date", "status", "quote")
PLANS = {1: "preregistration.json", 2: "preregistration2.json"}


def use(n):
    """Choose the test: the block that its registration fixed and its three files."""
    global T, SAMPLE, MARKS, RESULTS
    T = json.loads((ce.RD / PLANS[n]).read_text(encoding="utf-8"))["test"]
    SAMPLE, MARKS, RESULTS = (ce.RD / f"test{n}_{x}.json" for x in ("sample", "marks", "results"))


use(2)


def reports(cos, day):
    """The next-report line, checked against what each company filed next: {shown, right form and period, filed by the due date...}."""
    n = collections.Counter()
    for co in cos.values():
        said = ce.next_report(co, day)
        real = next((r for r in co["rows"] if r.form in ce.PERIODIC and r.filed > day), None)
        if not real:
            n["no later report"] += 1
        elif not said:
            n["no line"] += 1
        else:
            n["shown"] += 1
            right = real.form[:4] == said["form"] and abs(ce.o(real.period or "2000-01-01") - ce.o(said["per"])) <= 7
            n["right"] += right
            late = any(r.form in ce.FAMILY and r.filed > day and r.filed <= real.filed for r in co["rows"])
            if right and not late:
                n["no late notice"] += 1
                n["filed by the due date"] += real.filed <= said["due"]
    return dict(n)


def hidden(cos, R, day):
    """8-K filings with one of the ten items that the rules read and decided not to show."""
    out = []
    for c, co in cos.items():
        for r in co["rows"]:
            for i in ce.wanted(co, day).get(r.acc, ()) if r.form == "8-K" and T["from"] <= r.filed <= day else ():
                f = R.get(r.acc, {}).get(i, 0)
                if f is None or (i == "3.01" and f == {}) or (i == "2.04" and f and f.get("debt") == "own"):
                    out.append({"cik": c, "name": co["name"], "item": i, "filed": r.filed, "url": ce.doc_url(c, r.acc, r.doc)})
    return sorted(out, key=lambda x: (x["filed"], x["url"]))


def draw(shown, names, day):
    """T["per_kind"] events of each kind, first notice inside the test window, companies read during development left out."""
    rng, by, out = random.Random(T["seed"]), collections.defaultdict(list), []
    for c, ev in sorted(shown.items()):
        for e in ev:
            if e["on"] >= T["from"] and c not in T["left_out"]:
                by[e["k"]].append((c, e))
    for k in ce.KINDS:
        some = rng.sample(by[k], min(T["per_kind"][k], len(by[k])))
        out += [{"id": len(out) + n, "cik": c, "name": names[c], "url": ce.doc_url(c, "", "").rsplit("/", 1)[0] + "/" + e["a"], **e} for n, (c, e) in enumerate(some, 1)]
    return out, {k: len(by[k]) for k in ce.KINDS}


def sample(path):
    if SAMPLE.exists():
        sys.exit("the sample was already drawn; the test is run once")
    from concurrent.futures import ProcessPoolExecutor
    day = T["as_of"]
    with ProcessPoolExecutor(4) as ex:
        cos = {co["cik"]: co for part in ex.map(cr.scan, [(path, k, 4) for k in range(4)]) for co in part}
    cos = {c: {**co, "exchanges": []} for c, co in cos.items() if ce.covered(co, day, history=True)}     # today's exchange says nothing about that day
    print(len(cos), "companies covered on", day, flush=True)
    R = {}
    failed = ce.settle_all(cos, R, day)
    shown = {c: ev for c, co in cos.items() if (ev := ce.judge(co, R, day))}
    picks, pool = draw(shown, {c: co["name"] for c, co in cos.items()}, day)
    not_shown = hidden(cos, R, day)
    ce.write(SAMPLE, json.dumps({"as_of": day, "companies": len(cos), "with_events": len(shown), "unread": len(failed), "events_in_window": pool, "reports": reports(cos, day),
                                 "sample": picks, "not_shown": len(not_shown), "not_shown_sample": random.Random(T["seed"]).sample(not_shown, min(T["not_shown"], len(not_shown)))},
                                ensure_ascii=False, indent=1) + "\n")
    print("sample written:", len(picks), "events;", pool)


def score(S, M):
    """An event is right when all four marks are true (a missing quote is not a fault); the marks file must cover the whole sample."""
    m = {x["id"]: x for x in M["marks"]}
    if set(m) != {e["id"] for e in S["sample"]}:
        sys.exit("the marks do not cover the sample")
    wrong = [e["id"] for e in S["sample"] if not all(m[e["id"]][f] for f in FIELDS)]
    n, r = len(S["sample"]), S["reports"]
    return {"events": n, "right": n - len(wrong), "wrong": wrong, "passed": n - len(wrong) >= T["pass"] * n // 60,
            "wrong_by_field": {f: sum(not m[e["id"]][f] for e in S["sample"]) for f in FIELDS},
            "not_shown_read": len(M["not_shown"]), "not_shown_wrongly": sum(x["should_show"] for x in M["not_shown"]),
            "next_report_right": round(100 * r["right"] / r["shown"], 1), "filed_by_due_date": round(100 * r["filed by the due date"] / r["no late notice"], 1),
            "next_report_shown_on_page": min(r["right"] / r["shown"], r["filed by the due date"] / r["no late notice"]) >= T["report_line"]}


def selftest():
    global T
    T = {"seed": 1, "from": "2025-01-01", "left_out": [9], "per_kind": {k: 1 for k in ce.KINDS}, "pass": 57, "report_line": .95, "not_shown": 5}
    e = {"k": "late_10q", "on": "2025-05-10", "a": "1/a.htm", "st": "open"}
    picks, pool = draw({1: [e], 2: [dict(e, on="2024-05-10")], 9: [e]}, {1: "A", 2: "B", 9: "C"}, "2025-12-19")
    assert [(p["id"], p["cik"], p["url"]) for p in picks] == [(1, 1, "https://www.sec.gov/Archives/edgar/data/1/1/a.htm")] and sum(pool.values()) == pool["late_10q"] == 1
    S = {"sample": [{"id": i} for i in range(1, 61)], "reports": {"shown": 100, "right": 97, "no late notice": 90, "filed by the due date": 89}}
    M = {"marks": [{"id": i, "event": True, "date": True, "status": i > 3, "quote": True} for i in range(1, 61)], "not_shown": [{"should_show": False}, {"should_show": True}]}
    r = score(S, M)
    assert r["right"] == 57 and r["passed"] and r["next_report_shown_on_page"] and r["not_shown_wrongly"] == 1 and r["wrong_by_field"]["status"] == 3
    M["marks"][10]["quote"] = False
    assert not score(S, M)["passed"]
    print("company test selftest passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", nargs="?", choices=["sample", "results"])
    ap.add_argument("--zip")
    ap.add_argument("--test", type=int, choices=[1, 2], default=2)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    use(a.test)
    if a.selftest:
        selftest()
    elif a.do == "sample" and a.zip:
        sample(a.zip)
    elif a.do == "results":
        out = score(json.loads(SAMPLE.read_text(encoding="utf-8")), json.loads(MARKS.read_text(encoding="utf-8")))
        ce.write(RESULTS, json.dumps(out, indent=1) + "\n")
        print(json.dumps(out, indent=1))
    else:
        ap.error("say what to do: sample --zip FILE, results or --selftest")


if __name__ == "__main__":
    main()
