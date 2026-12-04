#!/usr/bin/env python3
"""What a company added to or dropped from Item 1A Risk Factors: its latest 10-K against the one before, and its latest
10-Q against that 10-K. For the ticker box on the home page.

Every rule here, and the reading check that decides whether any of it is shown, is fixed in
research/riskdiff/preregistration.json, committed before this script existed, with two extraction fixes in addendum-1.json. Do not change a threshold or a definition
below without a new preregistration.

  python scripts/risk_diff.py fetch      # read the filings -> research/riskdiff/diff.json (resumes from rows.jsonl)
  python scripts/risk_diff.py refresh    # re-read only companies with a new 10-K or 10-Q since diff.json (scheduled)
  python scripts/risk_diff.py sample     # draw the 60 reading items -> research/riskdiff/reading_sample.json
  python scripts/risk_diff.py score      # reading_marks.json + diff.json -> results.json (C1, R1, pass or fail)
  python scripts/risk_diff.py --selftest # extraction, sentences and comparison on fixed text, no network
  python scripts/risk_diff.py fetch2 | sample2 | score2   # round 2 (preregistration2.json): 10-K only, boilerplate removed

Source: SEC EDGAR (data.sec.gov/submissions for filing lists, www.sec.gov/Archives for the primary documents).
Only short quoted sentences and counts are stored, never a filing's text. SEC fair access: declared User-Agent, at most
5 requests a second in total.
"""
import gzip, html, json, os, random, re, sys, threading, time, urllib.error, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "research" / "riskdiff"
UA = os.environ.get("SEC_USER_AGENT") or "AFMX risk-ledger AFMX.risk@gmail.com"
GAP, WORKERS = 0.2, 4
MIN_W, MAX_W, SIM, MIN_10K_CHARS, MIN_SENT = 12, 120, 0.5, 2000, 30
SHOW = {"added": 5, "qadded": 5, "dropped": 3}
SEED, DRAW = 20261204, {"added": 30, "dropped": 15, "qadded": 15}
_lock, _last = threading.Lock(), [0.0]


def get(url, tries=5):
    for k in range(tries):
        with _lock:
            wait = GAP - (time.time() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read()
                return gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                raise
            time.sleep(2 ** k * 2)
        except Exception:  # noqa: BLE001
            time.sleep(2 ** k * 2)
    raise RuntimeError(f"gave up: {url}")


# ------------------------------------------------------------------ text
BLOCK = re.compile(r"(?is)<\s*(?:/p|/div|br\s*/?|/tr|/li|/h[1-6]|/table|/td)\s*>")


def blocks(raw):
    """HTML -> text with one line per block (paragraph, div, row, heading). Case kept."""
    t = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    t = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", t)
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
    t = BLOCK.sub("\n", t)
    # other tags are inline (span, font, b): removed without a space, or "RIS<span>K FACTORS" reads as two words
    t = re.sub(r"(?s)<[^>]*>", "", t)
    t = html.unescape(t).replace("\xa0", " ").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    return re.sub(r"\n\s*", "\n", t).strip()


SEP = r"[\s.:\-–—]*"
START = re.compile(r"(?i)(?:^|\n)[ ]*item" + SEP + r"1a" + SEP + r"risk\s+factors")
END_K = re.compile(r"(?i)(?:^|\n)[ ]*item" + SEP + r"(?:1b|1c|2)\b")
END_Q = re.compile(r"(?i)(?:^|\n)[ ]*item" + SEP + r"2\b")


def section(text, form):
    """The Risk Factors section: from the last 'Item 1A Risk Factors' heading that a qualifying end heading follows
    (10-K: at least MIN_10K_CHARS later) to that end heading. None when there is none."""
    end_re = END_K if form == "10-K" else END_Q
    groups = {}
    for m in START.finditer(text):
        e = end_re.search(text, m.end())
        if not e or (form == "10-K" and e.start() - m.end() < MIN_10K_CHARS):
            continue
        groups.setdefault(e.start(), m.end())   # addendum 1: a running page header repeats the heading; the first one counts
    if not groups:
        return None
    e = max(groups)
    return text[groups[e]:e]


SPLIT = re.compile(r"(?<=[.!?])[\"')\]]?\s+(?=[A-Z\"(“])")


def sentences(body):
    out = []
    for line in body.split("\n"):
        for s in SPLIT.split(line.strip()):
            s = s.strip()
            if MIN_W <= len(s.split()) <= MAX_W:
                out.append(s)
    return out


def norm(s):
    s = re.sub(r"\d+", "#", s.lower())
    s = re.sub(r"[^a-z# ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def grams(s):
    w = norm(s).split()
    return {(a, b) for a, b in zip(w, w[1:])}


def best_match(new, old):
    """For each sentence of new: (highest similarity to any sentence of old, index of that sentence or -1).
    Similarity: the share of the shorter sentence's word 2-grams that occur in the other."""
    og = [grams(s) for s in old]
    post = defaultdict(list)
    for j, g in enumerate(og):
        for x in g:
            post[x].append(j)
    out = []
    for s in new:
        g = grams(s)
        c = Counter(j for x in g for j in post.get(x, ()))
        best, bj = 0.0, -1
        for j, n in c.items():
            d = min(len(g), len(og[j])) or 1
            if n / d > best:
                best, bj = n / d, j
        out.append((best, bj))
    return out


def compare(new, old):
    """Sentences of new whose best similarity to old is below SIM, as (index, similarity, closest old sentence or '')."""
    return [(i, round(b, 3), old[j] if j >= 0 else "") for i, (b, j) in enumerate(best_match(new, old)) if b < SIM]


def pick(items, sents, n):
    """The shown ones: lowest similarity first, ties in document order."""
    return [{"s": sents[i], "sim": b, "close": c} for i, b, c in sorted(items, key=lambda x: (x[1], x[0]))[:n]]


# ------------------------------------------------------------------ fetch
def filing_list(cik):
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"))
    pages, older = [sub["filings"]["recent"]], list(sub["filings"].get("files", []))
    rows = []
    while True:
        r = pages[-1]
        rows += [(f, d, a, p) for f, d, a, p in zip(r["form"], r["filingDate"], r["accessionNumber"], r["primaryDocument"]) if f in ("10-K", "10-Q")]
        # "recent" holds the last 1,000 filings; a bank that files many notes can push its 10-Ks into the older pages
        if sum(1 for x in rows if x[0] == "10-K") >= 2 or not older:
            break
        pages.append(json.loads(get("https://data.sec.gov/submissions/" + older.pop(0)["name"])))
    rows.sort(key=lambda x: x[1], reverse=True)
    ks = [x for x in rows if x[0] == "10-K"]
    k1, k0 = (ks + [None, None])[:2]
    q = next((x for x in rows if x[0] == "10-Q" and k1 and x[1] > k1[1]), None)
    return k1, k0, q


def doc_url(cik, f):
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f[2].replace('-', '')}/{f[3]}"


CACHE = os.environ.get("RISKDIFF_CACHE")   # a folder outside the repository; filings are never stored in it


def doc(cik, f):
    if not CACHE:
        return get(doc_url(cik, f))
    p = Path(CACHE) / (f[2] + ".gz")
    if p.exists():
        return gzip.decompress(p.read_bytes())
    raw = get(doc_url(cik, f))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(gzip.compress(raw))
    return raw


def read(cik, f):
    if not f:
        return None, None
    body = section(blocks(doc(cik, f)), f[0])
    return body, (sentences(body) if body is not None else None)


def one(job):
    cik, tickers, name = job
    row = {"cik": cik, "tickers": tickers, "name": name}
    try:
        k1, k0, q = filing_list(cik)
        if not (k1 and k0):
            return row | {"status": "fewer than two 10-Ks"}
        meta = lambda f, s: {"form": f[0], "filed": f[1], "url": doc_url(cik, f), "n": None if s is None else len(s)}
        _, s1 = read(cik, k1)
        _, s0 = read(cik, k0)
        row |= {"k1": meta(k1, s1), "k0": meta(k0, s0)}
        if s1 is None or s0 is None or len(s1) < MIN_SENT or len(s0) < MIN_SENT:
            return row | {"status": "section not found or under 30 sentences"}
        add, drop = compare(s1, s0), compare(s0, s1)
        row |= {"status": "ok", "n_added": len(add), "n_dropped": len(drop),
                "added": pick(add, s1, SHOW["added"]), "dropped": pick(drop, s0, SHOW["dropped"])}
        if q:
            _, sq = read(cik, q)
            row["q"] = meta(q, sq)
            if sq:
                qa = compare(sq, s1)
                row |= {"n_qadded": len(qa), "qadded": pick(qa, sq, SHOW["qadded"])}
        return row
    except Exception as e:  # noqa: BLE001
        return row | {"status": "error: " + str(e)[:80]}


def universe():
    tk = json.loads((ROOT / "aids" / "tickers.json").read_text())["companies"]
    by = {}
    for t, c in tk.items():
        if re.fullmatch(r"[A-Z]+(-[A-Z])?", t):
            by.setdefault(c["cik"], [c["name"], []])[1].append(t)
    return [(cik, ts, nm) for cik, (nm, ts) in by.items()]


def fetch():
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / "rows.jsonl"
    done = {}
    if cache.exists():
        for line in cache.read_text().splitlines():
            r = json.loads(line)
            if not r["status"].startswith("error"):
                done[r["cik"]] = r
    jobs = [j for j in universe() if j[0] not in done]
    print(f"{len(done)} done, {len(jobs)} to read", flush=True)
    with ThreadPoolExecutor(WORKERS) as ex, cache.open("a") as fh:
        for i, r in enumerate(ex.map(one, jobs), 1):
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
            done[r["cik"]] = r
            if i % 25 == 0:
                print(i, r["tickers"][0], r["status"], flush=True)
    uni = {j[0] for j in universe()}
    rows = [done[c] for c in sorted(done) if c in uni]
    (OUT / "diff.json").write_text(json.dumps({
        "note": "Written by scripts/risk_diff.py; do not edit by hand. Rules in preregistration.json.",
        "read_on": time.strftime("%Y-%m-%d", time.gmtime()), "companies": rows}, ensure_ascii=False, indent=0) + "\n")
    print(Counter(r["status"] for r in rows))


def refresh():
    """Weekday run: a company is read again only when its latest 10-K or 10-Q is not the one diff.json compared;
    companies new to aids/tickers.json are read, ones gone from it are dropped. The rules are those of fetch."""
    path = OUT / "diff.json"
    old = {r["cik"]: r for r in json.loads(path.read_text())["companies"]}
    uni = universe()

    def same(job):
        r = old.get(job[0])
        if not r or r["status"].startswith("error"):
            return False
        k1, k0, q = filing_list(job[0])
        url = lambda f: doc_url(job[0], f) if f else None
        return (r.get("k1") or {}).get("url") == url(k1) and (r.get("q") or {}).get("url") == url(q)

    with ThreadPoolExecutor(WORKERS) as ex:
        keep = dict(zip([j[0] for j in uni], ex.map(lambda j: _safe(same, j), uni)))
        todo = [j for j in uni if not keep[j[0]]]
        new = list(ex.map(one, todo))
    rows = {c: old[c] | {"tickers": t, "name": n} for c, t, n in uni if keep[c]} | {r["cik"]: r for r in new}
    path.write_text(json.dumps({
        "note": "Written by scripts/risk_diff.py; do not edit by hand. Rules in preregistration.json.",
        "read_on": time.strftime("%Y-%m-%d", time.gmtime()), "companies": [rows[c] for c in sorted(rows)]}, ensure_ascii=False, indent=0) + "\n")
    print(f"{len(todo)} companies read again of {len(uni)}", Counter(r["status"] for r in new))


def _safe(f, job):
    try:
        return f(job)
    except Exception:  # noqa: BLE001  a failed check means read again, never keep a stale row silently
        return False


# ------------------------------------------------------------------ reading check
def eligible(rows):
    """C1: companies with two 10-Ks whose sections were both found with at least 30 sentences."""
    two = [r for r in rows if r["status"] != "fewer than two 10-Ks"]
    ok = [r for r in two if r["status"] == "ok"]
    return two, ok


def draw(rows, seed=SEED):
    pools = {k: [(r["cik"], k, x) for r in rows if r["status"] == "ok" for x in r.get(k, [])] for k in DRAW}
    rnd = random.Random(seed)
    out, short = [], 0
    for k in ("dropped", "qadded"):
        n = min(DRAW[k], len(pools[k]))
        out += rnd.sample(pools[k], n)
        short += DRAW[k] - n
    out += rnd.sample(pools["added"], min(len(pools["added"]), DRAW["added"] + short))
    rnd.shuffle(out)
    return [{"i": i, "cik": c, "kind": k, "s": x["s"], "closest": x["close"], "sim": x["sim"]} for i, (c, k, x) in enumerate(out)]


def sample():
    rows = json.loads((OUT / "diff.json").read_text())["companies"]
    items = draw(rows)
    (OUT / "reading_sample.json").write_text(json.dumps({"seed": SEED, "items": items}, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(items)} items -> reading_sample.json", Counter(x["kind"] for x in items))


def score():
    rows = json.loads((OUT / "diff.json").read_text())["companies"]
    two, ok = eligible(rows)
    marks = json.loads((OUT / "reading_marks.json").read_text())["marks"]
    right = sum(1 for m in marks if m["correct"])
    c1, r1 = len(ok) / len(two), right
    order = [j[0] for j in universe()][211:]   # addendum 1: companies after the first 211 in run order, against which nothing was fixed
    later = [r for r in two if r["cik"] in set(order)]
    res = {"C1_extraction": {"companies_with_two_10Ks": len(two), "both_sections_found": len(ok), "share": round(c1, 3), "pass": c1 >= 0.8,
                             "after_first_211": {"companies": len(later), "found": sum(1 for r in later if r["status"] == "ok"),
                                                 "share": round(sum(1 for r in later if r["status"] == "ok") / max(1, len(later)), 3)}},
           "R1_reading": {"read": len(marks), "correct": right, "pass": len(marks) == 60 and right >= 51,
                          "by_kind": {k: [sum(1 for m in marks if m["kind"] == k and m["correct"]), sum(1 for m in marks if m["kind"] == k)] for k in DRAW}}}
    res["shown"] = res["C1_extraction"]["pass"] and res["R1_reading"]["pass"]
    (OUT / "results.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ round 2 (preregistration2.json)
P2 = json.loads((OUT / "preregistration2.json").read_text()) if (OUT / "preregistration2.json").exists() else None
BOILER = [re.compile(x, re.I) for x in (
    r"forward-looking statement", r"not (currently|presently) known", r"currently (deem|believe|consider)[a-z]* (to be )?immaterial",
    r"no material change", r"carefully consider",
    r"\b(see|refer to|described in|discussed in|set forth in|included in)\b.{0,60}\b(part|item|note)\s+[ivx0-9]", r"\bitem\s+[0-9]+[a-c]?\b")]
STOP = set(P2["changes"]["stop_list"].split()) if P2 else set()
POOL_W, WIN, WIN_SHARE = 4, 3, 0.6
SEED2, DRAW2 = 20261205, {"added": 40, "dropped": 20}


def sentences_all(body):
    """Every sentence of 4 words or more: the pool candidates are compared against (round 2)."""
    out = []
    for line in body.split("\n"):
        out += [x.strip() for x in SPLIT.split(line.strip()) if len(x.split()) >= POOL_W]
    return out


def boiler(s):
    return any(r.search(s) for r in BOILER)


def content(s):
    return {w for w in re.findall(r"[a-z]{4,}", s.lower().replace("’", "'")) if w not in STOP}


def windows(pool_words):
    return [set().union(*pool_words[i:i + WIN]) for i in range(max(1, len(pool_words) - WIN + 1))] if pool_words else [set()]


def window_share(cand, pool_words, wins=None):
    """Highest share of the candidate's content words found in any WIN consecutive sentences of the other section."""
    c = content(cand)
    if not c:
        return 1.0
    return max(len(c & w) for w in (wins or windows(pool_words))) / len(c)


def compare2(cands, pool):
    """Candidates shown as new against pool: 2-gram similarity under SIM to every pool sentence, no boilerplate pattern,
    and under WIN_SHARE of content words in any window. Returns (index, window share, similarity, closest)."""
    wins = windows([content(x) for x in pool])
    out = []
    for i, (b, j) in enumerate(best_match(cands, pool)):
        if b >= SIM or boiler(cands[i]):
            continue
        ws = window_share(cands[i], None, wins)
        if ws < WIN_SHARE:
            out.append((i, round(ws, 3), round(b, 3), pool[j] if j >= 0 else ""))
    return out


def pick2(items, sents, n):
    return [{"s": sents[i], "win": w, "sim": b, "close": c} for i, w, b, c in sorted(items, key=lambda x: (x[1], x[2], x[0]))[:n]]


def one2(job):
    cik, tickers, name = job
    row = {"cik": cik, "tickers": tickers, "name": name}
    try:
        k1, k0, _ = filing_list(cik)
        if not (k1 and k0):
            return row | {"status": "fewer than two 10-Ks"}
        b1, s1 = read(cik, k1)
        b0, s0 = read(cik, k0)
        meta = lambda f, s: {"form": f[0], "filed": f[1], "url": doc_url(cik, f), "n": None if s is None else len(s)}
        row |= {"k1": meta(k1, s1), "k0": meta(k0, s0)}
        if s1 is None or s0 is None or len(s1) < MIN_SENT or len(s0) < MIN_SENT:
            return row | {"status": "section not found or under 30 sentences"}
        p1, p0 = sentences_all(b1), sentences_all(b0)
        add, drop = compare2(s1, p0), compare2(s0, p1)
        return row | {"status": "ok", "n_added": len(add), "n_dropped": len(drop), "added": pick2(add, s1, 5), "dropped": pick2(drop, s0, 3)}
    except Exception as e:  # noqa: BLE001
        return row | {"status": "error: " + str(e)[:80]}


def fetch2():
    jobs = universe()
    with ThreadPoolExecutor(WORKERS) as ex:
        rows = list(ex.map(one2, jobs))
    (OUT / "diff2.json").write_text(json.dumps({
        "note": "Written by scripts/risk_diff.py fetch2; do not edit by hand. Rules in preregistration2.json.",
        "read_on": time.strftime("%Y-%m-%d", time.gmtime()), "companies": sorted(rows, key=lambda r: r["cik"])}, ensure_ascii=False, indent=0) + "\n")
    print(Counter(r["status"] for r in rows))


def draw2(rows, seen, seed=SEED2):
    pools = {k: [(r["cik"], k, x) for r in rows if r["status"] == "ok" for x in r.get(k, []) if x["s"] not in seen] for k in DRAW2}
    rnd = random.Random(seed)
    nd = min(DRAW2["dropped"], len(pools["dropped"]))
    na = min(len(pools["added"]), DRAW2["added"] + DRAW2["dropped"] - nd)
    out = rnd.sample(pools["dropped"], nd) + rnd.sample(pools["added"], na)
    rnd.shuffle(out)
    return [{"i": i, "cik": c, "kind": k, "s": x["s"], "closest": x["close"], "win": x["win"], "sim": x["sim"]} for i, (c, k, x) in enumerate(out)]


def sample2():
    rows = json.loads((OUT / "diff2.json").read_text())["companies"]
    seen = {x["s"] for x in json.loads((OUT / "reading_sample.json").read_text())["items"]}
    items = draw2(rows, seen)
    (OUT / "reading_sample2.json").write_text(json.dumps({"seed": SEED2, "items": items}, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(items)} items -> reading_sample2.json", Counter(x["kind"] for x in items))


def score2():
    rows = json.loads((OUT / "diff2.json").read_text())["companies"]
    two, ok = eligible(rows)
    marks = json.loads((OUT / "reading_marks2.json").read_text())["marks"]
    right = sum(1 for m in marks if m["correct"])
    res = {"C1_extraction": {"companies_with_two_10Ks": len(two), "both_sections_found": len(ok), "share": round(len(ok) / len(two), 3), "pass": len(ok) / len(two) >= 0.8},
           "R2_reading": {"read": len(marks), "correct": right, "pass": len(marks) == 60 and right >= 51,
                          "by_kind": {k: [sum(1 for m in marks if m["kind"] == k and m["correct"]), sum(1 for m in marks if m["kind"] == k)] for k in DRAW2}}}
    res["shown"] = res["C1_extraction"]["pass"] and res["R2_reading"]["pass"]
    (OUT / "results2.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ self-test
def selftest():
    doc = ("<html><body><p>Table of Contents</p><p>Item 1A. Risk Factors</p><p>10</p><p>Item 1B. Unresolved Staff Comments</p>"
           "<p>PART I</p><p><b>Item 1A.</b></p><p><b>Risk Factors</b></p>"
           "<p>Our business depends on a small number of customers in the United States and the loss of any of them could hurt us badly. "
           "We had 3 plants in 2024 and every one of them could be closed for weeks by a storm or a strike at a port.</p>"
           + "<p>" + "Filler risk sentence number one about the general economy and the markets we serve today. " * 40 + "</p>"
           "<p>Item 1B. Unresolved Staff Comments</p><p>None. See Item 1A for more information on the matters above.</p></body></html>")
    b = section(blocks(doc), "10-K")
    assert b is not None and b.lstrip().startswith("Our business") and "Unresolved" not in b, b[:80]
    s = sentences(b)
    assert s[0].startswith("Our business") and s[1].startswith("We had 3 plants"), s[:2]
    assert norm("We had 3 plants in 2024, and $12.5 billion.") == "we had # plants in # and # # billion"
    old = ["We had 7 plants in 2023 and every one of them could be closed for weeks by a storm or a strike at a port.",
           "Our suppliers in one country make most of the parts we use and a dispute there would stop production quickly."]
    new = ["We had 3 plants in 2024 and every one of them could be closed for weeks by a storm or a strike at a port.",
           "New tariffs on imported steel announced this year could raise our costs and we may not pass them on to buyers."]
    bm = best_match(new, old)
    assert bm[0][0] == 1.0 and bm[0][1] == 0 and bm[1][0] < SIM, bm   # a changed number is not new; a new topic is
    add = compare(new, old)
    assert [i for i, _, _ in add] == [1] and pick(add, new, 5)[0]["s"].startswith("New tariffs")
    run = ("<p>Item 1A. Risk Factors</p><p>1</p><p>Item 1B. Unresolved</p><p>ITEM 1A. RIS<span>K</span> FACTORS</p><p>" + "First page risk sentence about our customers and our suppliers in many countries. " * 30
           + "</p><p>ITEM 1A. RISK FACTORS</p><p>" + "Second page risk sentence about our lenders and the rates we pay on our notes. " * 30 + "</p><p>ITEM 1B. UNRESOLVED</p>")
    rb = section(blocks(run), "10-K")
    assert rb.lstrip().startswith("First page") and "Second page" in rb, rb[:60]   # a running header does not cut the section
    q = "<p>PART II</p><p>Item 1A. Risk Factors</p><p>There have been no material changes to our risk factors since our annual report on Form 10-K.</p><p>Item 2. Unregistered Sales</p>"
    assert sentences(section(blocks(q), "10-Q")) == ["There have been no material changes to our risk factors since our annual report on Form 10-K."]
    assert section(blocks("<p>Item 1A. Risk Factors</p><p>short</p><p>Item 2. Properties</p>"), "10-K") is None
    rows = [{"cik": c, "status": "ok", "added": [{"s": f"a{c}{i}", "sim": 0.1, "close": ""} for i in range(20)],
             "dropped": [{"s": f"d{c}", "sim": 0.1, "close": ""}], "qadded": []} for c in range(40)]
    d = draw(rows)
    assert len(d) == 60 and Counter(x["kind"] for x in d) == {"added": 45, "dropped": 15}, Counter(x["kind"] for x in d)
    assert draw(rows) == d   # the draw depends on the seed only
    # round 2: boilerplate never shown; a reworded sentence whose words sit in three neighbouring old sentences is not new
    assert boiler("There have been no material changes to our risk factors.") and boiler("See Part II, Item 7 for more.")
    assert not boiler("New tariffs on imported steel could raise our costs and we may not pass them on.")
    old2 = ["Russia's invasion of Ukraine resulted in political instability and sanctions.", "It also brought economic and currency volatility.",
            "Inflation and supply disruptions followed in many of our markets."]
    re2 = ["The ongoing Russia-Ukraine conflict has resulted in sanctions, currency volatility, inflation and supply disruptions in our markets."]
    assert window_share(re2[0], [content(x) for x in old2]) >= WIN_SHARE and compare2(re2, old2) == []
    new2 = ["A ransomware attack on our largest payment processor could stop customer billing for several weeks this year."]
    assert len(compare2(new2, old2)) == 1
    assert "ukraine" in content("Ukraine's war") and "would" not in content("It would affect results")
    r2 = [{"cik": c, "status": "ok", "added": [{"s": f"a{c}{i}", "win": .1, "sim": .1, "close": ""} for i in range(5)],
           "dropped": [{"s": f"d{c}", "win": .1, "sim": .1, "close": ""}]} for c in range(30)]
    d2 = draw2(r2, {"a00", "d0"})
    assert len(d2) == 60 and Counter(x["kind"] for x in d2) == {"added": 40, "dropped": 20} and not {"a00", "d0"} & {x["s"] for x in d2}
    print("risk_diff selftest passed")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--selftest" in a:
        selftest()
    elif a[:1] == ["fetch"]:
        fetch()
    elif a[:1] == ["refresh"]:
        refresh()
    elif a[:1] == ["fetch2"]:
        fetch2()
    elif a[:1] == ["sample2"]:
        sample2()
    elif a[:1] == ["score2"]:
        score2()
    elif a[:1] == ["sample"]:
        sample()
    elif a[:1] == ["score"]:
        score()
    else:
        sys.exit(__doc__)
