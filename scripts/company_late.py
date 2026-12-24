#!/usr/bin/env python3
"""Will a late report still come in time? Two odds for a new late notice (Form NT 10-K or NT 10-Q), written the morning after it was
filed: that the report comes by the end of the extra days the SEC gives, and that it comes within 90 days of its due date.

The odds are a count: how many of the earlier notices of the same sort since 2015 were answered in time. The sort is the form, what the
company says in the notice about the extra days, and whether another late report of it is still missing. Then all odds move together
by as much as the last 300 notices came out better or worse than such counts said, because whole years differ (in 2024 far fewer reports
came in time than in 2023). The rules, the pass marks and what happens if they are missed: research/company/late_preregistration.json,
committed before any notice of 2025 or later was looked at.

  python scripts/company_late.py table --zip FILE   # one-off: the late notices of 2015 to 2024 -> research/company/late_cases.csv
  python scripts/company_late.py study              # how the rules did on those ten years, walking forward day by day
  python scripts/company_late.py test --zip FILE    # the registered test on the notices of 2025 and 2026, once
  python scripts/company_late.py --check            # the table, the registered rules and the results agree, no network
  python scripts/company_late.py --selftest         # the rules on made-up filings, no network
"""
import argparse, collections, csv, hashlib, json, math, re, sys, threading, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import company_events as ce
import company_rates as cr
import company_text as ct

o, iso = ce.o, ce.iso
PLAN, CASES = ce.RD / "late_preregistration.json", ce.RD / "late_cases.csv"
TESTED, RESULT = ce.RD / "late_test_cases.csv", ce.RD / "late_test_results.json"
FROM, SPLIT = "2015-01-01", "2025-01-01"            # the rules were made on the notices from FROM to the day before SPLIT
LEGAL = {"10-K": (60, 75, 90), "10-Q": (40, 45)}    # days from period end to due date, by filer group
EXTRA = {"10-K": 15, "10-Q": 5}                     # the extra days of SEC Rule 12b-25
SLACK, LONG = 7, 90                                 # a notice this far from every legal due date is left out; the long date
LEAST, RECENT = 60, 300                             # the fewest past cases of a sort that are enough; the last notices that show whether times have changed
MISSING = 730                                       # days: an older late report that never came no longer counts as missing
FIELDS = ["filed", "cik", "form", "acc", "due", "ext", "said", "miss", "closed", "by"]
ASK = ("ext", "long")                               # by the end of the extra days; within LONG days of the due date


# ------------------------------------------------------------------ what the company says about the extra days
_EXTRA = (r"(?:extension|extended\s+(?:filing\s+)?(?:period|deadline|due\s+date|time|date)|\bgrace\s+period|additional\s+(?:time|period)\s+(?:allowed|permitted|provided|afforded)"
          r"|(?:five|fifth|5|5th|fifteen|fifteenth|15|15th)(?:\s*\(\w+\))?[\s-]*(?:(?:additional|extra|calendar|business|calender)[\s-]*){0,2}days?|(?:fifth|fifteenth|5th|15th)(?:\s*\(\w+\))?\s+(?:calendar\s+)?day"
          r"|(?:time|period|deadline|timeframe|time\s?frame|date|days?)\s+(?:\w+\s+){0,4}(?:by|under|in|pursuant\s+to|of)\s+(?:\w+\s+){0,3}?(?:rule|regulation|section)\s+12b-?\s?25"
          r"|rule\s+12b-?\s?25(?:\s*\(b\))?\S*\s+(?:extension|period|deadline))")
_IN = (r"\b(?:within|by|on\s+or\s+(?:before|prior\s+to)|before|(?:no|not)\s+later\s+than|prior\s+to|during|in|inside|under|in\s+accordance\s+with|consistent\s+with|for)\b[^.;]{0,80}?" + _EXTRA)
_FILE = r"\b(?:file[ds]?|filing|submit\w*|complet\w*|conclude\w*|finaliz\w*|available)\b"
_NOT = (r"\b(?:(?:do(?:es)?|did|will|would|is|are|may|might)\s+not\b|not\s+(?:currently\s+|yet\s+)?(?:be\s+able|expect|anticipat|believe|in\s+a\s+position)|unable\b|cannot\b|can\s+not\b|unlikely\b"
        r"|no\s+assurance|not\s+certain|uncertain|(?:may|might)\s+be\s+unable|beyond\b|more\s+than)")
_HOPE = (r"\b(?:expect\w*|intend\w*|anticipat\w*|plans?|will|believes?|confident|undertak\w*|endeavou?r\w*|hopes?|aims?|seeks?|likely|estimat\w*|able|shall|working|best\s+efforts|commit\w*"
         r"|(?:to|be)\s+(?:be\s+)?file[ds]?)\b")
NO = re.compile(r"(?i)" + _NOT + r"[^.;]{0,170}?" + _IN)
YES = re.compile(r"(?i)(?:" + _HOPE + r"[^.;]{0,260}?|" + _FILE + r"[^.;]{0,120}?)" + _IN)
OWN = re.compile(r"(?i)\b(?:unable|could\s+not|cannot|not\s+able|has\s+not|was\s+not)\b[^.;]{0,200}?\b(?:prescribed|original|required|initial)\s+(?:filing\s+)?(?:time|due|deadline|date|period)|without\s+unreasonable\s+(?:effort|expense)")
PROVISO = re.compile(r"(?i)\b(?:while|although|though)\b[^,;]{0,80}?\bno\s+assurances?\b[^,;]{0,40},")
LAWYER = re.compile(r"(?i)\bforward-?\s?looking|\brisks?\s+and\s+uncertaint|\bcould\s+cause\s+actual")
NAMED = re.compile(r"(?i)" + _HOPE + r"[^;]{0,200}?\b(?:on\s+or\s+(?:before|about|prior\s+to)|before|by|(?:no|not)\s+later\s+than|prior\s+to|within|on)\s+(?:or\s+(?:before|about)\s+)?(?:the\s+week\s+of\s+)?(" + ct.DAY + ")")


def says(text, filed, ext):
    """Does the company expect to file within the extra days? "yes"; "no", also when all it says is that it can give no assurance of
    it; or "" when the notice says nothing about it, or both."""
    yes = no = doubt = False
    for s in ct.sentences(text):
        if LAWYER.search(s):
            continue
        s = PROVISO.sub(" ", s)                     # "While there can be no assurance, the company is working to file within ..."
        m = NO.search(s)
        own = m and OWN.search(m.group(0))
        if own:                                     # "unable to file by the prescribed due date and expects to file within the extension"
            s = s[m.start() + own.end():]
            m = NO.search(s)
        if m and re.search(r"(?i)\bno\s+assurance", m.group(0)):           # doubt, which counts only when no plan stands beside it
            doubt, s, m = True, s[:m.start()], None
        if m:
            no = True
        elif YES.search(s):
            yes = True
        elif (m := NAMED.search(s)) and re.search(r"(?i)" + _FILE, s):      # "expects to file on or before April 15, 2021"
            day = (ct.dates(m.group(1)) or [""])[0]
            yes, no = yes or filed < day <= ext, no or day > ext
    return "yes" if yes and not no else "no" if no and not yes or doubt and not yes else ""


# ------------------------------------------------------------------ the cases
def due_of(form, per, filed):
    """The legal due date nearest to the day of the notice: the SEC's record gives a company's filer group of today, not of that day."""
    day = min((ce.workday(o(per) + n) for n in LEGAL[form]), key=lambda d: (abs(o(d) - o(filed)), d))
    return day if abs(o(day) - o(filed)) <= SLACK else None


def cases_of(co, first, last):
    """The late notices that a listed company filed from first to last and that no report had answered by the end of that day, each with
    what was known then: [(row, case)]. "closed" and "by" are the day and the filing that answered it later, if any did."""
    rows, on, seen, out = co["rows"], cr.listed_on(co), [], []
    notices = [r for r in rows if r.form in ce.FAMILY]
    for x in notices:
        form, (lo, hi), d = x.form[3:], ce.WINDOW[x.form], o(x.filed)
        fits = lambda p: bool(p) and lo <= d - o(p) <= hi
        nx = None if fits(x.period) else ce.next_report(co, iso(d - 1))     # the period on the form is a slip: the report that was next
        per = x.period if fits(x.period) else nx["per"] if nx and nx["form"] == form and fits(nx["per"]) else None
        again = any(f == form and ce.same_period(p, per) for f, p in seen)  # a second notice for the same report
        seen.append((form, per))
        due = due_of(form, per, x.filed) if per else None
        if again or not due or not first <= x.filed <= last or not on(d) or not ce.covered(co, x.filed, history=True):
            continue
        y = ce.late_close(rows, x)
        if y and y.filed <= x.filed:
            continue
        before = [(p, ce.late_close(rows, p)) for p in notices if d - MISSING <= o(p.filed) < d]
        miss = any((z is None or z.filed >= x.filed) and not ce.same_period(z.period if z else p.period, per) for p, z in before)
        out.append((x, dict(zip(FIELDS, [x.filed, str(co["cik"]), form, x.acc, due, ce.workday(o(due) + EXTRA[form]), "", str(int(miss)), y.filed if y else "", y.acc if y else ""]))))
    return out


def limit(c, q):
    return c["ext"] if q == "ext" else iso(o(c["due"]) + LONG)


def came(c, q):
    return bool(c["closed"]) and c["closed"] <= limit(c, q)


def after(day, k):
    """The k-th business day after a day."""
    for _ in range(k):
        day = ce.workday(o(day) + 1)
    return day


def still(c, k):
    """Was the report still missing k business days after the notice? Odds written a day late count only the past notices that were."""
    return not c["closed"] or c["closed"] > after(c["filed"], k)


# ------------------------------------------------------------------ the odds
def sorts(c):
    """The groups of like notices a case belongs to, the narrowest first."""
    return [(c["form"], c["miss"], c["said"]), (c["form"], c["miss"]), (c["form"],)]


def form_only(c):
    """The yardstick: the same count without a look at the notice."""
    return [(c["form"],)]


logit, expit = lambda p: math.log(p / (1 - p)), lambda x: 1 / (1 + math.exp(-x))


def usual(c, past, groups=sorts):
    """The share of earlier notices of the same sort that were answered in time, (share, how many, the sort), from {sort: [answered, all]};
    None when even the widest sort has too few."""
    for g in groups(c):
        yes, n = past[g]
        if n >= LEAST:
            return (yes + 1) / (n + 2), n, g
    return None


def drift(last):
    """How far the usual shares have to move, all by the same step in log odds, for the last notices to come out right as a whole.
    last: [(usual share, answered in time?)]."""
    x = 0.0
    for _ in range(12):
        ps = [expit(logit(p) + x) for p, _ in last]
        x = max(-3.0, min(3.0, x + (sum(y for _, y in last) - sum(ps)) / sum(p * (1 - p) for p in ps)))
    return x


def walk(cs, q, groups=sorts):
    """Every case with the odds it would have had the morning after its notice: [(case, odds, usual share, how many, sort)]. A past case
    counts once its date has passed, not when its report comes: otherwise the quick ones would count before the slow ones."""
    past, last, step, i, out = collections.defaultdict(lambda: [0, 0]), [], None, 0, []
    done = sorted(cs, key=lambda c: (limit(c, q), c["acc"]))
    for c in sorted(cs, key=lambda c: (c["filed"], c["acc"])):
        while i < len(done) and limit(done[i], q) <= c["filed"]:
            old, y = usual(done[i], past, groups), int(came(done[i], q))
            if old:
                last.append((old[0], y))
            for g in groups(done[i]):
                past[g][0] += y
                past[g][1] += 1
            i, step = i + 1, None
        now_ = usual(c, past, groups)
        if now_ and len(last) >= LEAST:
            step = drift(last[-RECENT:]) if step is None else step
            out.append((c, expit(logit(now_[0]) + step), *now_))
    return out


def measure(W, q):
    """What was said and what came, for one question: {n, said, came, gap (points), brier}, all and by form. The gap and the Brier score, which
    the pass marks are about, are not rounded (nine decimals, so that a second run gives the same file)."""
    def one(P):
        n, said, true = len(P), sum(p for _, p, *_ in P), sum(came(c, q) for c, *_ in P)
        return {"n": n, "said": round(100 * said / n, 1), "came": round(100 * true / n, 1), "gap": round(100 * (said - true) / n, 9), "brier": round(sum((p - came(c, q)) ** 2 for c, p, *_ in P) / n, 9)}
    return {"all": one(W), **{f: one([w for w in W if w[0]["form"] == f]) for f in LEGAL}}


def bins(W, q, edges=(0, .2, .4, .6, .8, 1.01)):
    """Said and came by how high the odds were."""
    out = []
    for lo, hi in zip(edges, edges[1:]):
        P = [(p, came(c, q)) for c, p, *_ in W if lo <= p < hi]
        if P:
            out.append({"from": round(100 * lo), "to": round(100 * min(hi, 1)), "n": len(P), "said": round(100 * sum(p for p, _ in P) / len(P), 1), "came": round(100 * sum(y for _, y in P) / len(P), 1)})
    return out


def results(cs, first, last):
    """The numbers of the pass marks for the cases filed from first to last, with the odds walking through all of cs."""
    out = {}
    for q in ASK:
        W = [w for w in walk(cs, q) if first <= w[0]["filed"] <= last]
        plain = [w for w in walk(cs, q, form_only) if first <= w[0]["filed"] <= last]
        out[q] = {**measure(W, q), "brier_form_only": measure(plain, q)["all"]["brier"], "groups": bins(W, q)}
    return out


def passed(res):
    """The registered pass marks: [(what, number, mark, passed)], on the numbers before rounding."""
    m = json.loads(PLAN.read_text(encoding="utf-8"))["pass_marks"]
    out = []
    for q in ASK:
        out += [(f"{q}, {f}: gap in points", res[q][f]["gap"], m["gap_points"], abs(res[q][f]["gap"]) <= m["gap_points"]) for f in ("all", *LEGAL)]
        out.append((f"{q}: Brier score against the form alone", res[q]["all"]["brier"], res[q]["brier_form_only"], res[q]["all"]["brier"] < res[q]["brier_form_only"]))
        out.append((f"{q}: Brier score against always 50%", res[q]["all"]["brier"], .25, res[q]["all"]["brier"] < .25))
    return out


# ------------------------------------------------------------------ files
def load(path):
    return list(csv.DictReader(open(path, encoding="utf-8", newline=""))) if path.exists() else []


def save(path, cs):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(cs, key=lambda c: (c["filed"], c["acc"])))


def share(job):
    path, k, n, first, last = job
    return [(co["cik"], x, c) for co in cr.scan((path, k, n)) for x, c in cases_of(co, first, last)]


def gather(path, first, last):
    """The cases of a period from the SEC's bulk file, with what each notice says: every company listed at the time, those since gone too."""
    with ProcessPoolExecutor(3) as ex:
        found = [r for p in ex.map(share, [(path, k, 12, first, last) for k in range(12)]) for r in p]
    found = list({r[2]["acc"]: r for r in sorted(found, key=lambda r: -r[0])}.values())     # one notice for a parent and its subsidiary is one case
    lost, lock = [], threading.Lock()

    def one(r):
        cik, x, c = r
        try:
            c["said"] = says(ct.narrative(ct.clean(ce.get(ce.doc_url(cik, x.acc, x.doc)))), c["filed"], c["ext"])
        except Exception as e:  # noqa: BLE001
            with lock:
                lost.append((x.acc, str(e)[:80]))
    t = time.time()
    with ThreadPoolExecutor(ce.WORKERS) as ex:
        list(ex.map(one, found))
    print(f"{len(found)} notices from {first} to {last}, {len(lost)} could not be read, {time.time() - t:.0f}s", *lost[:5], flush=True)
    return [c for _, _, c in found], lost


def both(cs, T):
    """The numbers of the test, and the same for the notices still unanswered a business day later."""
    return tuple(results([c for c in cs if still(c, k)], T["from"], T["asof"]) for k in (0, 1))


def changed(P, names=None):
    """The program files that are not the registered ones, by their SHA-256."""
    return [f for f, h in P["program"].items() if (not names or f in names) and hashlib.sha256((ce.ROOT / f).read_bytes()).hexdigest() != h]


def test(path):
    """The registered test: every notice from the first day of the test on whose long date has passed. Once."""
    if RESULT.exists():
        sys.exit("the test has been run, and it is run only once")
    P = json.loads(PLAN.read_text(encoding="utf-8"))
    if changed(P):
        sys.exit(f"not the registered program: {changed(P)}")
    T = P["test"]
    cs, lost = gather(path, T["from"], T["asof"])
    if len(lost) * 100 > len(cs) * T["most_unread_percent"]:
        sys.exit(f"{len(lost)} of {len(cs)} notices could not be read. Nothing was compared or written, and this was not the test.")
    cs = [c for c in cs if limit(c, "long") <= T["asof"]]
    save(TESTED, cs)
    res, later = both(load(CASES) + cs, T)
    marks = passed(res)
    ce.write(RESULT, json.dumps({"notices": len(cs), "not_read": len({x for x, _ in lost} & {c["acc"] for c in cs}), **res,
                                 "marks": [dict(zip(("what", "number", "mark", "passed"), m)) for m in marks], "passed": all(m[3] for m in marks), "a_day_later": later}, indent=1) + "\n")
    show(res)
    print("a business day later, for the notices still unanswered then (no pass mark):")
    show(later)
    for m in marks:
        print("  passed" if m[3] else "  FAILED", *m[:3])


def show(res):
    for q in ASK:
        for f in ("all", *LEGAL):
            m = res[q][f]
            print(f"  {q:4} {f:5} n {m['n']:5}  said {m['said']:5}%  came {m['came']:5}%  gap {m['gap']:+5.1f}  Brier {m['brier']:.4f}" + (f" (form alone {res[q]['brier_form_only']:.4f})" if f == "all" else ""))


# ------------------------------------------------------------------ checks
def selftest():
    say = lambda s: says(s, "2026-11-13", "2026-11-23")
    assert say("The Company expects to file the Form 10-Q within the five-day extension period.") == "yes"
    assert say("The Company does not expect to file its Form 10-Q within the extension period provided under Rule 12b-25.") == "no"
    assert say("The Company was unable to file by the prescribed due date and intends to file no later than the fifth calendar day following it.") == "yes"
    assert say("The Company needs more time to close its books.") == "" and say("The Company expects to file on or before November 20, 2026.") == "yes"
    assert say("The Company expects to file its report on or before December 20, 2026.") == "no"
    assert say("The Company is working on it; however, there can be no assurance that it will be able to file within the extension period.") == "no"
    assert say("While there can be no assurances, the Company is working to file on or before the fifth calendar day extension provided by Rule 12b-25.") == "yes"
    assert say("The Company expects to file within the extension period, but there can be no assurance that it will do so within the extension period.") == "yes"
    assert say("The Company intends to file within the extension period. There can be no assurance that it will be able to file within the extension period.") == "yes"
    assert say("The Company intends to file its report within the extension period. It does not expect to file its amended report within the extension period.") == ""
    assert due_of("10-Q", "2026-09-30", "2026-11-10") == "2026-11-09" and due_of("10-Q", "2026-09-30", "2026-11-13") == "2026-11-16" and due_of("10-K", "2025-12-31", "2026-03-17") == "2026-03-16"
    assert due_of("10-Q", "2026-09-30", "2026-12-20") is None, "a notice far from every due date"

    R = lambda form, filed, per="", items="": ce.Row(form, filed, per, items, f"{form}-{filed}", filed + "T10:00:00.000Z", "d.htm", "001-1")
    base = [R("10-K", "2025-02-20", "2024-12-31"), R("10-Q", "2025-05-08", "2025-03-31"), R("10-Q", "2025-08-08", "2025-06-30"), R("10-Q", "2025-11-07", "2025-09-30")]
    co = lambda *r: {"cik": 1, "name": "A", "tickers": ["A"], "exchanges": ["NYSE"], "sic": "3000", "sicd": "", "fye": "1231", "cat": "", "type": "operating", "amended": [], "rows": sorted([*base, *r], key=lambda x: x.filed)}
    of = lambda *r: [c for _, c in cases_of(co(*r), "2026-01-01", "2026-12-31")]
    nt = R("NT 10-K", "2026-03-31", "2025-12-31")
    a = of(nt, R("10-K", "2026-04-15", "2025-12-31"))[0]
    assert (a["due"], a["ext"], a["miss"], a["closed"], came(a, "ext"), came(a, "long"), limit(a, "long")) == ("2026-03-31", "2026-04-15", "0", "2026-04-15", True, True, "2026-06-29")
    b = of(nt, R("10-K", "2026-04-16", "2025-12-31"))[0]
    assert not came(b, "ext") and came(b, "long") and of(nt)[0]["closed"] == "" and of(nt, R("10-K", "2026-03-31", "2025-12-31")) == [], "a report of the same day leaves nothing to forecast"
    two = of(nt, R("NT 10-K", "2026-04-02", "2025-12-31"), R("NT 10-Q", "2026-05-15", "2026-03-31"))
    assert [(c["form"], c["miss"]) for c in two] == [("10-K", "0"), ("10-Q", "1")], "a second notice for one report is one case, and that report is still missing in May"
    assert [c["miss"] for c in of(nt, R("10-K", "2026-04-20", "2025-12-31"), R("NT 10-Q", "2026-05-15", "2026-03-31"))] == ["0", "0"]
    assert of(R("NT 10-K", "2026-03-31", "2026-12-31"), R("10-K", "2026-04-20", "2025-12-31"))[0]["due"] == "2026-03-31", "a period typed wrong: the report that was next"

    assert after("2026-12-23", 0) == "2026-12-23" and after("2026-12-24", 1) == "2026-12-28", "the 25th is a holiday, then a weekend"
    assert [still({"filed": "2026-12-23", "closed": x}, 1) for x in ("", "2026-12-24", "2026-12-28")] == [True, False, True] and still({"filed": "2026-12-23", "closed": "2026-12-24"}, 0)

    # walking forward: a past case counts from the day its date has passed, whether or not its report came earlier
    day = lambda s, k: iso(o(s) + k)
    made = [dict(zip(FIELDS, [day("2020-01-01", k), "1", f, f"{k:04}{f}", day("2020-01-01", k), day("2020-01-06", k), "", "0", day("2020-01-02", k) if k % 4 else "", ""])) for k in range(200) for f in LEGAL]
    W = walk(made, "ext")
    assert W[0][0]["acc"] == "009410-K" and W[0][3] == 90 and W[-1][3] == 195 and abs(W[-1][1] - .75) < .02, W[0]
    m = measure(W, "ext")
    assert m["all"]["n"] == len(W) == 2 * m["10-K"]["n"] and abs(m["all"]["came"] - 75) < 1 and abs(m["all"]["gap"]) < 1 and bins(W, "ext") == [{"from": 60, "to": 80, "n": len(W), "said": m["all"]["said"], "came": m["all"]["came"]}]
    assert usual(made[0], {("10-K", "0", ""): [44, 59], ("10-K", "0"): [45, 61], ("10-K",): [50, 70]}) == (46 / 63, 61, ("10-K", "0")), "too few of the sort: the wider one"
    worse = drift([(.7, 1), (.7, 0), (.5, 0), (.5, 1), (.5, 0)] * 60)
    assert worse < 0 and abs(sum(expit(logit(p) + worse) for p in (.7, .7, .5, .5, .5)) - 2) < 1e-9 and abs(drift([(.5, 1), (.5, 0)] * 30)) < 1e-9
    print("late reports selftest passed")


def check():
    P = json.loads(PLAN.read_text(encoding="utf-8")) if PLAN.exists() else None
    bad, cs = [], load(CASES)
    if P:
        now = {"legal_days": {k: list(v) for k, v in LEGAL.items()}, "extra_days": EXTRA, "slack_days": SLACK, "long_days": LONG, "fewest_cases": LEAST, "recent_cases": RECENT, "missing_days": MISSING}
        bad += [f"{k} differs from the preregistration" for k, v in now.items() if P["constants"].get(k) != v]
        bad += [f"{f} is not the registered file" for f in changed(P, None if not RESULT.exists() else ["scripts/company_late.py"])]
    if any(not FROM <= c["filed"] < SPLIT or c["said"] not in ("yes", "no", "") or c["closed"] and c["closed"] <= c["filed"] for c in cs):
        bad.append("late_cases.csv: a row that does not belong there")
    if len({c["acc"] for c in cs}) != len(cs):
        bad.append("late_cases.csv: a notice counted twice")
    if RESULT.exists():
        want = json.loads(RESULT.read_text(encoding="utf-8"))
        have, later = both(cs + load(TESTED), P["test"])
        if any(have[q] != want[q] for q in ASK) or later != want["a_day_later"] or [list(m) for m in passed(have)] != [list(m.values()) for m in want["marks"]] or want["passed"] != all(m["passed"] for m in want["marks"]):
            bad.append("late_test_results.json is not what the cases give")
    if bad:
        sys.exit("late reports check failed:\n" + "\n".join(bad))
    print(f"late reports check passed: {len(cs)} past cases" + (", test done" if RESULT.exists() else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", choices=["table", "study", "test"])
    ap.add_argument("--zip")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.check:
        return check()
    if a.what == "table":
        cs, lost = gather(a.zip, FROM, iso(o(SPLIT) - 1))
        save(CASES, [c for c in cs if c["acc"] not in {x for x, _ in lost}])
    elif a.what == "test":
        test(a.zip)
    elif a.what == "study":
        for first, last in (("2018-01-01", "2024-12-31"), ("2018-01-01", "2019-09-30"), ("2019-07-01", "2021-03-31"), ("2021-01-01", "2022-09-30"), ("2022-01-01", "2023-09-30"), ("2023-04-01", "2024-12-31")):
            print(first, "to", last)
            show(results(load(CASES), first, last))


if __name__ == "__main__":
    main()
