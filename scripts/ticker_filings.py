#!/usr/bin/env python3
"""Ticker box: what a company first wrote about in its 10-K and 10-Q filings of the last two years.

A reading aid, not a signal. The flag is the 'new mention' of research/disclosure/preregistration3.json (a theme that
appears in a filing and in none of the company's 10-K or 10-Q filings of the 400 days before it), which passed round 3 on
150 unseen companies. Round 4 (preregistration4.json) checks it on the 368 ticker-box companies outside rounds 1 to 3;
until research/disclosure/results4.json says it passed, only the 300 companies of rounds 1 to 3 are shown.
No score, no index, no price claim.

  python scripts/ticker_filings.py fetch     # read filings not read before -> research/disclosure/live/filings.csv (resumes)
  python scripts/ticker_filings.py build     # flags, quoted sentences, docs/f/*.json; appends shown flags to live/mentions.csv
  python scripts/ticker_filings.py sample    # round 4 reading sample -> research/disclosure/reading_sample4.json (once)
  python scripts/ticker_filings.py results   # round 4 marks -> research/disclosure/results4.json
  python scripts/ticker_filings.py --selftest
  python scripts/ticker_filings.py --check   # docs/f agrees with the theme table, the scope and the mention record
  python scripts/ticker_filings.py --guard BASE   # rows of live/mentions.csv at BASE are all still there, unchanged, in order

Source: SEC EDGAR. Declared User-Agent, under 6 requests a second. Counts and one short quoted sentence per flag are
stored, never the filing text.
"""
import csv, datetime as dt, html, io, json, pathlib, random, re, subprocess, sys, time

_argv = sys.argv[:]
sys.argv = [sys.argv[0], "--round3"]  # the themes and patterns of the round that passed, read from preregistration3.json
import disclosure_index as di  # noqa: E402
sys.argv = _argv

ROOT = pathlib.Path(__file__).resolve().parent.parent
RD = ROOT / "research" / "disclosure"
LIVE, DOCS = RD / "live", ROOT / "docs" / "f"
FILINGS, QUOTES, MENTIONS, FAILS = LIVE / "filings.csv", LIVE / "quotes.json", LIVE / "mentions.csv", LIVE / "fetch_log.json"
PLAN4 = json.loads((RD / "preregistration4.json").read_text())
THEMES, PAT = di.THEMES, di.PAT
FROM, DAYS, LOOKBACK, MIN_PRIOR, SEED4, N_READ = "2023-09-01", 730, 400, 3, 20261204, 60
FIELDS = ["cik", "ticker", "form", "filed", "acc", "doc"] + THEMES
MFIELDS = ["shown_on", "cik", "ticker", "form", "filed", "acc", "theme", "url", "quote"]
BUDGET = 150 * 60


# ------------------------------------------------------------------ universe and filing lists
def universe():
    """{cik: (ticker, name, seen)} for every company of the ticker box. 'seen' = one of the 300 companies of rounds 1 to 3."""
    seen = set()
    for u in ("universe.json", "universe3.json"):
        seen |= {int(c["cik"]) for c in json.loads((RD / u).read_text())["companies"]}
    by = {}
    for k, v in json.loads((ROOT / "aids" / "tickers.json").read_text())["companies"].items():
        by.setdefault(int(v["cik"]), []).append((k, v["name"]))
    return {c: (sorted(ts, key=lambda x: (len(x[0]), x[0]))[0][0], ts[0][1], c in seen) for c, ts in by.items()}


def filing_list(cik):
    """10-K and 10-Q filings of one company since FROM: [(form, filed, acc, doc)]."""
    sub = json.loads(di.get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json", gap=0.2))
    pages = [sub["filings"]["recent"]]
    for f in sub["filings"].get("files", []):
        if f.get("filingTo", "9999") >= FROM:
            pages.append(json.loads(di.get("https://data.sec.gov/submissions/" + f["name"], gap=0.2)))
    out = {}
    for p in pages:
        for form, filed, acc, doc in zip(p["form"], p["filingDate"], p["accessionNumber"], p["primaryDocument"]):
            if form in ("10-K", "10-Q") and filed >= FROM:
                out[acc] = (form, filed, acc, doc)
    return sorted(out.values(), key=lambda x: x[1])


def count_one(job):
    """One filing: theme counts of the round 3 patterns on the round 3 cleaned text."""
    cik, ticker, form, filed, acc, doc = job
    try:
        t = di.clean(di.get(di.doc_url(cik, acc, doc)))
    except Exception as e:  # noqa: BLE001
        return job, (f"http {e.code}" if hasattr(e, "code") else str(e)[:60])
    return job, {"cik": cik, "ticker": ticker, "form": form, "filed": filed, "acc": acc, "doc": doc,
                 **{k: len(PAT[k].findall(t)) for k in THEMES}}


def read_rows():
    return list(csv.DictReader(open(FILINGS))) if FILINGS.exists() else []


def fetch():
    from concurrent.futures import ProcessPoolExecutor
    LIVE.mkdir(parents=True, exist_ok=True)
    U, done = universe(), {r["acc"] for r in read_rows()}
    jobs, no_doc, list_fail, t0 = [], 0, [], time.time()
    for n, (cik, (ticker, _, _)) in enumerate(sorted(U.items())):
        try:
            fl = filing_list(cik)
        except Exception as e:  # noqa: BLE001
            list_fail.append([ticker, str(e)[:60]]); continue
        for form, filed, acc, doc in fl:
            if not doc:
                no_doc += 1
            elif acc not in done:
                jobs.append((str(cik), ticker, form, filed, acc, doc))
        if n % 100 == 0:
            print("lists", n, "of", len(U), f"{time.time() - t0:.0f}s", flush=True)
    print("filings to read:", len(jobs), "already read:", len(done), "no primary document:", no_doc, "list failures:", len(list_fail), flush=True)
    new, fails = not FILINGS.exists(), []
    with open(FILINGS, "a", newline="") as fh, ProcessPoolExecutor(di.WORKERS) as ex:
        w = csv.DictWriter(fh, FIELDS)
        if new:
            w.writeheader()
        for n, (job, res) in enumerate(ex.map(count_one, jobs, chunksize=2)):
            if isinstance(res, dict):
                w.writerow(res)
            else:
                fails.append([job[1], job[4], res])
            if n % 250 == 0:
                fh.flush(); print(n, "of", len(jobs), "failed", len(fails), f"{time.time() - t0:.0f}s", flush=True)
            if time.time() - t0 > BUDGET:
                print("time budget reached; run again to continue"); ex.shutdown(cancel_futures=True); break
    FAILS.write_text(json.dumps({"run": now(), "failed": fails, "list_failures": list_fail, "no_primary_document": no_doc}, indent=1))
    if len(list_fail) > len(U) // 10:
        raise SystemExit(f"{len(list_fail)} of {len(U)} filing lists could not be read")


# ------------------------------------------------------------------ flags
def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def flags_of(fs, asof):
    """fs: one company's filing rows (counts as int, 'd' as date), any order. Returns [(row, theme)] for the flags in the window:
    eligible (at least MIN_PRIOR other filings in the LOOKBACK days before) and no earlier filing in those days matching the theme."""
    fs = sorted(fs, key=lambda r: (r["d"], r["acc"]))
    out = []
    for i, r in enumerate(fs):
        if not 0 <= (asof - r["d"]).days <= DAYS:
            continue
        prior = [q for q in fs[:i] if 0 < (r["d"] - q["d"]).days <= LOOKBACK]
        if len(prior) < MIN_PRIOR:
            continue
        out += [(r, k) for k in THEMES if r[k] > 0 and not any(q[k] > 0 for q in prior)]
    return out


def by_company(rows):
    by = {}
    for r in rows:
        r = dict(r, d=dt.date.fromisoformat(r["filed"]), **{k: int(r[k]) for k in THEMES})
        by.setdefault(int(r["cik"]), []).append(r)
    return by


def text_of(raw):
    """The filing's text with case kept, for quoting (the counts use di.clean, which lower-cases)."""
    t = raw.decode("utf-8", "replace")
    t = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", t)
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
    t = re.sub(r"(?s)<[^>]*>", " ", t)
    t = html.unescape(t).replace("\xa0", " ").replace("’", "'").replace("‐", "-").replace("‑", "-")
    return re.sub(r"\s+", " ", t)


STOP = r"(?<!U\.S)(?<!U\.K)(?<!\b[A-Z])(?<!\bNo)(?<!\bInc)(?<!\bCo)[.?] |; | • |^• "


def quote(t, pat):
    """The sentence around the first match (PR 40's cut): back to the last sentence end, on to the next; a bare list item gets
    the words around it instead."""
    m = re.compile(pat, re.I).search(t)
    if not m:
        return None
    a, b = max(0, m.start() - 260), min(len(t), m.end() + 260)
    left, right = t[a:m.start()], t[m.end():b]
    ends = [x.end() for x in re.finditer(STOP, left)]
    head = left[ends[-1]:] if ends else "… " + left[left.find(" ") + 1:]
    nxt = re.search(STOP, right)
    tail = right[:nxt.start() + 1].rstrip(" •") if nxt else right[:right.rfind(" ")] + " …"
    out = (head + t[m.start():m.end()] + tail).strip()
    if len(out) < 90:
        left, right = t[max(0, m.start() - 170):m.start()], t[m.end():m.end() + 170]
        out = "… " + left[left.find(" ") + 1:] + t[m.start():m.end()] + right[:right.rfind(" ")] + " …"
    return out


def same(q):
    """The key two cuts of one sentence share: its first 80 characters without the ellipsis a cut may start with."""
    return q.strip(" …")[:80]


def scope():
    """'all' once round 4 passed, else 'seen' (the 300 companies of rounds 1 to 3). Themes the round 4 check removed are dropped."""
    p = RD / "results4.json"
    r = json.loads(p.read_text()) if p.exists() else {}
    t = r.get("R4_reading_check") or {}
    return ("all" if t.get("pass") is True else "seen"), set(t.get("themes_removed") or [])


def build(offline=False, asof=None):
    asof = asof or dt.datetime.now(dt.timezone.utc).date()
    U, by = universe(), by_company(read_rows())
    sc, removed = scope()
    quotes = json.loads(QUOTES.read_text()) if QUOTES.exists() else {}
    tdocs = {}  # one read per filing even when it carries several flags
    shown_rows, files, idx = [], {}, {}
    for cik, (ticker, name, seen) in sorted(U.items()):
        fs = by.get(cik, [])
        if not fs:
            continue
        covered = sc == "all" or seen
        flags = []
        for r, k in (flags_of(fs, asof) if covered else []):
            if k in removed:
                continue
            key = r["acc"] + "|" + k
            if key not in quotes and not offline:
                try:
                    if r["acc"] not in tdocs:
                        tdocs = {r["acc"]: text_of(di.get(di.doc_url(cik, r["acc"], r["doc"]), gap=0.2))}
                    quotes[key] = quote(tdocs[r["acc"]], di.PLAN["themes"][k]) or ""
                except Exception as e:  # noqa: BLE001
                    print("could not read", ticker, r["filed"], e)
            if not quotes.get(key):
                continue  # no sentence to show means nothing is shown
            url = di.doc_url(cik, r["acc"], r["doc"])
            flags.append({"theme": k, "form": r["form"], "filed": r["filed"], "url": url, "quote": quotes[key], "acc": r["acc"]})
            shown_rows.append({"cik": cik, "ticker": ticker, "form": r["form"], "filed": r["filed"], "acc": r["acc"], "theme": k,
                               "url": url, "quote": quotes[key]})
        merged = {}  # one sentence can name two themes: show it once, even when the two cuts end at different places
        for f in flags:
            m = merged.setdefault((f["url"], same(f["quote"])), {k: f[k] for k in ("form", "filed", "url", "quote")} | {"themes": []})
            m["themes"].append(f["theme"])
            if len(f["quote"].strip(" …")) > len(m["quote"].strip(" …")):
                m["quote"] = f["quote"]
        flags = sorted(merged.values(), key=lambda x: (x["filed"], x["url"]), reverse=True)
        inwin = [r for r in fs if 0 <= (asof - r["d"]).days <= DAYS]
        last = max(fs, key=lambda r: (r["d"], r["acc"]))
        files[f"{cik}.json"] = {"cik": cik, "name": name, "covered": covered, "read": len(inwin),
                                "latest": {"form": last["form"], "filed": last["filed"], "url": di.doc_url(cik, last["acc"], last["doc"])},
                                "flags": flags}
        idx[cik] = [len(flags), int(covered)]
    if not offline:
        QUOTES.write_text(json.dumps(quotes, indent=0, ensure_ascii=False, sort_keys=True))
    T = json.loads((ROOT / "aids" / "disclosure_themes.json").read_text())["themes"]
    tick = {k: int(v["cik"]) for k, v in json.loads((ROOT / "aids" / "tickers.json").read_text())["companies"].items() if int(v["cik"]) in idx}
    index = {"checked": now(), "asof": asof.isoformat(), "days": DAYS, "scope": sc, "themes_removed": sorted(removed),
             "themes": {k: T[k] for k in THEMES if k not in removed}, "t": tick, "c": {str(k): v for k, v in idx.items()}}
    DOCS.mkdir(parents=True, exist_ok=True)
    for old in DOCS.glob("*.json"):
        if old.name not in files and old.name != "index.json":
            old.unlink()
    for f, o in files.items():
        (DOCS / f).write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n")
    (DOCS / "index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")) + "\n")
    added = record(shown_rows, asof.isoformat())
    print("companies", len(files), "covered", sum(v[1] for v in idx.values()), "flags shown", sum(v[0] for v in idx.values()),
          "scope", sc, "new mention rows", added, "as of", asof)


def record(rows, day):
    """Append every shown flag not yet in live/mentions.csv. Rows are never rewritten (see guard)."""
    have = set()
    if MENTIONS.exists():
        have = {(r["acc"], r["theme"]) for r in csv.DictReader(open(MENTIONS))}
    new = [r for r in sorted(rows, key=lambda r: (r["filed"], r["acc"], r["theme"])) if (r["acc"], r["theme"]) not in have]
    first = not MENTIONS.exists()
    with open(MENTIONS, "a", newline="") as fh:
        w = csv.DictWriter(fh, MFIELDS)
        if first:
            w.writeheader()
        for r in new:
            w.writerow({"shown_on": day, **r})
    return len(new)


# ------------------------------------------------------------------ round 4 reading check
def draw(events, seed=SEED4, n=N_READ):
    """events: [(theme, row)]. Round 3's draw: a pool per theme sorted by accession and shuffled, round-robin in theme order."""
    rng = random.Random(seed)
    pools = {k: sorted((r for kk, r in events if kk == k), key=lambda r: r["acc"]) for k in THEMES}
    for k in THEMES:
        rng.shuffle(pools[k])
    out, depth = [], 0
    while len(out) < n and any(len(pools[k]) > depth for k in THEMES):
        for k in THEMES:
            if len(out) < n and len(pools[k]) > depth:
                out.append((k, pools[k][depth]))
        depth += 1
    return out


def sample(asof=None):
    sp = RD / "reading_sample4.json"
    if sp.exists():
        raise SystemExit("reading_sample4.json already exists; the sample is drawn once")
    asof = asof or dt.datetime.now(dt.timezone.utc).date()
    U, by = universe(), by_company(read_rows())
    ev = [(k, r) for cik, fs in by.items() if not U[cik][2] for r, k in flags_of(fs, asof)]
    pick = draw(ev)
    items = []
    for k, r in pick:
        url = di.doc_url(r["cik"], r["acc"], r["doc"])
        try:
            raw = di.get(url, gap=0.3)
            t, m = di.clean(raw), None
            m = PAT[k].search(t)
            snip = t[max(0, m.start() - 220): m.end() + 220] if m else None
            shown = quote(text_of(raw), di.PLAN["themes"][k])
        except Exception as e:  # noqa: BLE001
            snip, shown = f"(could not be read: {e})", None
        items.append({"theme": k, "ticker": r["ticker"], "form": r["form"], "filed": r["filed"], "count": r[k], "url": url,
                      "snippet": snip, "shown_sentence": shown})
    sp.write_text(json.dumps({"drawn": now(), "asof": asof.isoformat(), "plan": "research/disclosure/preregistration4.json",
                              "events_in_pool": len(ev), "per_theme_pool": {k: sum(kk == k for kk, _ in ev) for k in THEMES},
                              "items": items}, indent=1, ensure_ascii=False))
    print("drew", len(items), "of", len(ev), "events")


def results():
    S = json.loads((RD / "reading_sample4.json").read_text())
    M = json.loads((RD / "reading_marks4.json").read_text())
    items, marks = S["items"], M["marks"]
    assert len(marks) == len(items)
    per = {}
    for it, mk in zip(items, marks):
        per.setdefault(it["theme"], []).append(bool(mk))
    removed = [k for k, v in per.items() if len(v) >= 4 and sum(v) / len(v) < 0.7]
    shown = M.get("shown_sentence_marks")
    U, by, asof = universe(), by_company(read_rows()), dt.date.fromisoformat(S["asof"])
    rate = {}
    for grp, want in (("new", False), ("seen", True)):
        cs = [c for c in by if U[c][2] == want]
        fl = [len(flags_of(by[c], asof)) for c in cs]
        lat = sum(any(r["acc"] == max(by[c], key=lambda x: (x["d"], x["acc"]))["acc"] for r, _ in flags_of(by[c], asof)) for c in cs)
        rate[grp] = {"companies_with_filings": len(cs), "flags_in_window": sum(fl), "flags_per_company_per_year": round(sum(fl) / max(len(cs), 1) / (DAYS / 365.25), 3),
                     "companies_with_any_flag": sum(x > 0 for x in fl), "latest_filing_with_a_flag": lat}
    res = {"computed": now(), "plan": "research/disclosure/preregistration4.json", "asof": S["asof"],
           "R4_reading_check": {"read": len(marks), "about_the_risk": sum(map(bool, marks)), "share": round(sum(map(bool, marks)) / len(marks), 4),
                                "per_theme": {k: [sum(v), len(v)] for k, v in per.items()}, "themes_removed": removed,
                                "pass": bool(len(marks) == N_READ and sum(map(bool, marks)) >= 51)},
           "reported_not_a_test": {"shown_sentence_same_mark": None if shown is None else [sum(a == b for a, b in zip(shown, marks)), len(marks)],
                                   "flag_rate": rate, "events_in_pool": S["events_in_pool"]}}
    (RD / "results4.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res["R4_reading_check"]))


# ------------------------------------------------------------------ checks
def check():
    idx = json.loads((DOCS / "index.json").read_text())
    T = json.loads((ROOT / "aids" / "disclosure_themes.json").read_text())["themes"]
    cards = {p.stem for p in (ROOT / "events").glob("*.json")}
    bad = [k for k in T if k not in THEMES] + [k for k in THEMES if k not in T]
    bad += [f"{k}: {c}" for k, v in T.items() for c in v["cards"] if c not in cards]
    sc, removed = scope()
    if idx["scope"] != sc or set(idx["themes_removed"]) != removed:
        bad.append(f"index scope {idx['scope']} but results4 says {sc}")
    U = universe()
    have = {(r["acc"], r["theme"]) for r in csv.DictReader(open(MENTIONS))} if MENTIONS.exists() else set()
    for cik, (n, cov) in idx["c"].items():
        o = json.loads((DOCS / f"{cik}.json").read_text())
        if bool(cov) != (sc == "all" or U[int(cik)][2]) or len(o["flags"]) != n:
            bad.append(f"{cik}: coverage or count")
        for f in o["flags"]:
            acc = f["url"].split("/")[-2]
            acc = f"{acc[:10]}-{acc[10:12]}-{acc[12:]}"
            bad += [f"{cik} {acc} {k}: shown but not in mentions.csv" for k in f["themes"] if (acc, k) not in have]
            bad += [f"{cik}: removed theme {k} shown" for k in f["themes"] if k in removed]
    if bad:
        raise SystemExit("ticker_filings check failed:\n" + "\n".join(bad[:30]))
    print("ticker filings check passed:", len(idx["c"]), "companies, scope", sc)


def guard(base):
    """Every row of live/mentions.csv at BASE is still there, unchanged and in the same order; new rows only at the end."""
    rel = MENTIONS.relative_to(ROOT).as_posix()
    try:
        old = subprocess.run(["git", "show", f"{base}:{rel}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        print("mentions.csv not in base; nothing to guard"); return
    cur = MENTIONS.read_text() if MENTIONS.exists() else ""
    if not cur.startswith(old):
        raise SystemExit("research/disclosure/live/mentions.csv: a row shown before was changed or removed")
    print("mentions record only grew:", old.count("\n") - 1, "->", cur.count("\n") - 1, "rows")


def selftest():
    D = lambda s: dt.date.fromisoformat(s)
    z = {k: 0 for k in THEMES}
    mk = lambda acc, d, **kw: {"cik": "1", "ticker": "X", "form": "10-Q", "acc": acc, "doc": "x.htm", "filed": d, "d": D(d), **z, **kw}
    fs = [mk("a0", "2023-10-10"), mk("a1", "2024-01-10"), mk("a2", "2024-04-10"), mk("a3", "2024-07-10", tariffs=2), mk("a4", "2024-10-10", tariffs=1, recession=1),
          mk("a5", "2025-01-10", recession=3), mk("a6", "2026-06-01", recession=1)]
    got = [(r["acc"], k) for r, k in flags_of(fs, D("2026-06-01"))]
    # a3: tariffs new (3 prior filings, none with tariffs). a4: tariffs not new, recession new. a5: recession already in a4.
    # a6: no filing in its 400 days back (a5 is 507 days before), so it is not eligible.
    assert got == [("a3", "tariffs"), ("a4", "recession")], got
    assert [(r["acc"], k) for r, k in flags_of(fs, D("2026-10-20"))] == [], "a3 and a4 are older than 730 days on 2026-10-20"
    t = "Our results depend on many things. Changes in trade policy, including new tariffs on imports from China and Mexico, could raise our costs and lower our margins. We sell widgets."
    assert quote(t, PAT["tariffs"].pattern) == "Changes in trade policy, including new tariffs on imports from China and Mexico, could raise our costs and lower our margins.", quote(t, PAT["tariffs"].pattern)
    assert quote("We operate in the U.S. and are exposed to a recession if demand falls sharply across our regions next year. We sell.", r"recession") \
        .startswith("… operate in the U.S. and are exposed"), "U.S. does not end a sentence"
    ev = [(k, {"acc": f"{k}{i}"}) for k in THEMES for i in range(3 if k == "brexit" else 9)]
    pick = draw(ev)
    assert len(pick) == 60 and [k for k, _ in pick[:12]] == THEMES and sum(k == "brexit" for k, _ in pick) == 3
    assert draw(ev) == pick, "the draw is fixed by its seed"
    assert sum(k == "tariffs" for k, _ in pick) == 5 or sum(k == "tariffs" for k, _ in pick) == 6
    # the mention record: an appended row passes, a changed row fails
    import tempfile
    global MENTIONS
    keep = MENTIONS
    with tempfile.TemporaryDirectory() as d:
        MENTIONS = pathlib.Path(d) / "m.csv"
        row = {"cik": 1, "ticker": "X", "form": "10-Q", "filed": "2026-01-01", "acc": "a", "theme": "tariffs", "url": "u", "quote": "q"}
        assert record([row], "2026-12-04") == 1 and record([row], "2026-12-05") == 0
        old = MENTIONS.read_text()
        assert record([dict(row, acc="b")], "2026-12-05") == 1 and MENTIONS.read_text().startswith(old)
        assert not MENTIONS.read_text().replace("2026-12-04", "2026-12-03").startswith(old), "a changed row is caught"
    MENTIONS = keep
    assert same("A" * 90 + " one end.") == same("A" * 90 + " another end …"), "two cuts of one long sentence share a key"
    assert PLAN4["tests"]["R4_reading_check"]["pass"].startswith("At least 51 of 60"), "the bar of the plan"
    print("ticker_filings selftest passed")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--selftest" in a:
        selftest()
    elif "--check" in a:
        check()
    elif "--guard" in a:
        guard(a[a.index("--guard") + 1])
    elif a and a[0] in ("fetch", "build", "sample", "results"):
        {"fetch": fetch, "build": lambda: build("--offline" in a), "sample": sample, "results": results}[a[0]]()
    else:
        print(__doc__)
