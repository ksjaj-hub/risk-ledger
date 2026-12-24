#!/usr/bin/env python3
"""Ticker box: what each US-listed company itself has reported to the SEC that is still open, and what closes it.

Ten kinds of event are judged, from the SEC's own form types and 8-K item numbers, then from the words of the filing (scripts/
company_text.py). Rules, sizes, test and pass marks: research/company/preregistration2.json, committed before the second test was run
(preregistration.json is the first version). Both tests failed, 55 and 56 of 60 right where 57 were needed, so the registered rule
applies: the kinds in which the second test found a mistake (HELD) are not published. Seven kinds are.
Facts from filings, never a score, never a price claim.

  python scripts/company_events.py fetch            # new SEC bulk file? read it, read new filings, rewrite docs/e, append log.csv
  python scripts/company_events.py build --zip FILE # the same with a bulk file already on disk
  python scripts/company_events.py --selftest       # the judging rules on made-up filings, no network
  python scripts/company_events.py --check          # docs/e agrees with itself, the rules and the log, no network
  python scripts/company_events.py --guard BASE     # rows of research/company/log.csv at BASE are all still there, unchanged, in order

Source: the SEC's nightly bulk file of filing lists (submissions.zip, about 1.6 GB) and the filings it points to.
Declared User-Agent, under 6 requests a second. Stored: dates, form types, one quoted sentence per event. Never the filing.
"""
import argparse, bisect, collections, contextlib, csv, datetime as dt, gzip, http.client, io, json, os, re, ssl, statistics, subprocess, sys, tempfile, threading, time
import urllib.error, urllib.request, zipfile
from pathlib import Path

import company_text as ct

ROOT = Path(__file__).resolve().parent.parent
RD, OUT = ROOT / "research" / "company", ROOT / "docs" / "e"
LOG, READ = RD / "log.csv", RD / "read"
PLAN = json.loads((RD / "preregistration2.json").read_text(encoding="utf-8"))
UA = os.environ.get("SEC_USER_AGENT") or "AFMX risk-ledger AFMX.risk@gmail.com"
BULK = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"
LISTED = "https://www.sec.gov/files/company_tickers_exchange.json"
INDEX = "https://www.sec.gov/Archives/edgar/full-index/{}/QTR{}/master.gz"      # every filing of a quarter up to the last business day
ONE = "https://data.sec.gov/submissions/CIK{:010d}.json"                        # the same record as in the bulk file, always current
FRAME = "https://data.sec.gov/api/xbrl/frames/{}/CY{}Q{}I.json"                  # one figure of every company that has reported it for that day
FIGURES = ("dei/EntityPublicFloat/USD", "dei/EntityCommonStockSharesOutstanding/shares", "us-gaap/Assets/USD")
US_EXCH = ("NYSE", "Nasdaq", "CBOE", "TXSE")
GAP, WORKERS, BUDGET = 0.18, 8, 45 * 60          # seconds between requests, threads that share that gap, seconds of reading per run
YEAR, KEEP_OPEN, REPORT_AGE = 365, 730, 400      # days: shown window, how far back an open event may have begun, "still files reports"
FLOAT_AGE = 900                                  # days: an older public float tells no size
BEFORE = 14                                      # days: a corrected report can come this long before the notice that tells about it
AFTER = 200                                      # days: a report this long after "all listing rules are met" can still count time for one (it lasts 180 days)
FAMILY = {"NT 10-K": ("10-K", "10-KT", "10-K/A"), "NT 10-Q": ("10-Q", "10-QT", "10-Q/A")}
PERIODIC = ("10-K", "10-KT", "10-Q", "10-QT")
AMENDED = ("10-K/A", "10-KT/A", "10-Q/A", "10-QT/A")
REMOVAL = ("25", "25-NSE")                       # the form that ends a listing, filed by the company or by the exchange
WINDOW = {"NT 10-K": (50, 135), "NT 10-Q": (30, 75)}   # days from period end to the late notice; outside it the typed period is a slip
ITEM = {"4.02": "nonreliance", "4.01": "auditor", "3.01": "listing", "2.04": "default", "1.03": "bankruptcy", "1.05": "cyber",
        "2.05": "restructuring", "2.06": "impairment"}
KINDS = ("late_10k", "late_10q") + tuple(ITEM.values())
HELD = ("nonreliance", "listing", "default")     # judged but never published: --check compares this with the results of the second test
SHOWN = tuple(k for k in KINDS if k not in HELD)
UNJUDGED = ("25", *(n for n, k in ITEM.items() if k in HELD))     # Form 25 and the SEC's items of those kinds: the page names such a filing and links it, and judges nothing
LFIELDS = ["shown_on", "cik", "ticker", "kind", "reason", "what", "filed", "acc", "closed_on", "closed_by"]
Row = collections.namedtuple("Row", "form filed period items acc at doc num")

o = lambda s: dt.date.fromisoformat(s).toordinal()
iso = lambda n: dt.date.fromordinal(n).isoformat()


# ------------------------------------------------------------------ the SEC
_lock, _next = threading.Lock(), [0.0]


def get(url, tries=4, cap=None):
    """One request, spaced across all threads. Returns bytes, or raises after the last try."""
    for k in range(tries):
        with _lock:
            at = max(_next[0], time.time())
            _next[0] = at + GAP
        time.sleep(max(0, at - time.time()))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"}), timeout=90) as r:
                raw = r.read(cap) if cap else r.read()
                return gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" and not cap else raw
        except urllib.error.HTTPError as e:
            if e.code == 404 or k == tries - 1:
                raise
        except Exception:  # noqa: BLE001
            if k == tries - 1:
                raise
        time.sleep(2 ** k * 2)


def bulk_time(tries=4):
    """When the SEC last rewrote the bulk file."""
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(BULK, method="HEAD", headers={"User-Agent": UA}), timeout=60) as r:
                return written(r)
        except OSError:
            if k == tries - 1:
                raise
            time.sleep(5 * 2 ** k)


def written(r):
    """When the file of this answer was written, as an ISO time in UTC."""
    return dt.datetime.strptime(r.headers["Last-Modified"], "%a, %d %b %Y %H:%M:%S %Z").strftime("%Y-%m-%dT%H:%MZ")


def download(url, path, tries=10, wait=5):
    """A large file. After a broken connection it goes on from there (1.6 GB broke off on 2026-12-23), and it starts over if the SEC has
    replaced the file in the meantime. Returns when the file was written."""
    at, size, tag, stamp, broke = 0, 1, "", "", 0
    with open(path, "wb") as f:
        while at < size:
            ask = {"User-Agent": UA, **({"Range": f"bytes={at}-", "If-Range": tag} if at else {})}
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=ask), timeout=120) as r:
                    at = at if r.status == 206 else 0
                    size, tag, stamp = at + int(r.headers["Content-Length"]), r.headers["Last-Modified"], written(r)
                    f.seek(at)
                    while b := r.read(1 << 20):
                        at += f.write(b)
                if at < size:
                    raise ConnectionError(f"cut off at {at} of {size} bytes")
            except (OSError, http.client.HTTPException) as e:
                broke += 1
                if broke == tries:
                    raise
                print(f"download: {e!r} at {at} of {size} bytes, going on", flush=True)
                time.sleep(wait * broke)
        f.truncate(size)
    return stamp


def doc_url(cik, acc, doc):
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}" if doc else f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}.txt"


FORMS = re.compile(r"^(?:8-K|NT 10-[KQ]|10-KT?|10-QT?|10-K/A|10-KT/A|10-Q/A|10-QT/A|20-F|40-F|6-K|15-12[BG]|15-15D|25|25-NSE)$")


def company(z, names, cik, since, live=None, asof=""):
    """One company's record and its filings since a date, newest pages first. None when the bulk file has no record of it. live: the
    company's current record, whose filings up to asof are added to those of the bulk file. Amended 8-Ks are kept apart: no rule reads them."""
    n = f"CIK{int(cik):010d}.json"
    if n not in names:
        return None
    d = json.loads(z.read(n))
    pages = [d["filings"]["recent"]]
    for f in d["filings"].get("files", []):
        if f.get("filingTo", "9999") >= since and f["name"] in names:
            pages.append(json.loads(z.read(f["name"])))
    if live:
        d = live
        pages.append(live["filings"]["recent"])
    rows = {}
    for p in pages:
        for v in zip(p["form"], p["filingDate"], p["reportDate"], p["items"], p["accessionNumber"], p["acceptanceDateTime"], p["primaryDocument"], p["fileNumber"]):
            if v[1] >= since and (FORMS.match(v[0]) or v[0] == "8-K/A") and (p is not pages[-1] or not live or v[1] <= asof):
                rows[v[4]] = Row(*v)
    rows = sorted(rows.values(), key=lambda r: (r.filed, r.at))
    return {"cik": int(cik), "name": d.get("name") or "", "tickers": d.get("tickers") or [], "exchanges": d.get("exchanges") or [], "sic": str(d.get("sic") or ""),
            "sicd": d.get("sicDescription") or "", "former": [[f["name"], (f.get("to") or "9999-12-31")[:10]] for f in d.get("formerNames") or []], "fye": d.get("fiscalYearEnd") or "", "cat": re.split(r"<|\n", d.get("category") or "")[0].strip(), "type": d.get("entityType") or "",
            "rows": [r for r in rows if r.form != "8-K/A"], "amended": [r for r in rows if r.form == "8-K/A"]}


def lacking(index, cos, asof):
    """Which companies' records lack a filing that the SEC's index of all filings has: {cik: how many}. index: lines of master.idx."""
    out, have = collections.Counter(), {}
    for line in index:
        p = line.rstrip().split("|")
        if len(p) != 5 or not p[0].isdigit() or int(p[0]) not in cos or not (FORMS.match(p[2]) or p[2] == "8-K/A") or p[3] > asof:
            continue
        rows = cos[int(p[0])]["rows"]
        mine = have.setdefault(int(p[0]), {r.acc for r in rows + cos[int(p[0])]["amended"]})
        if rows and p[3] >= rows[0].filed and p[4].rsplit("/", 1)[-1][:-4] not in mine:
            out[int(p[0])] += 1
    return out


def fill_gaps(z, cos, today, asof, since):
    """The bulk file can be days behind for a company: on 2026-12-23 it lacked 8 filings of 7 companies, two of them reports that the page
    then called overdue. The index of this quarter and the last one shows which companies; their current records are read one by one."""
    y, q, gaps = int(today[:4]), (int(today[5:7]) + 2) // 3, collections.Counter()
    for yy, qq in ((y, q), (y - (q == 1), q - 1 or 4)):
        try:
            raw = get(INDEX.format(yy, qq))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404) and (yy, qq) == (y, q) and o(today) - dt.date(y, 3 * q - 2, 1).toordinal() < 5:
                continue                            # the first days of a quarter: its index is not there yet
            raise
        gaps += lacking((gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("latin-1").split("\n"), cos, asof)
    names = set(z.namelist())
    for c in gaps:
        cos[c] = company(z, names, c, since, json.loads(get(ONE.format(c))), asof)
    print(f"the bulk file lacks {sum(gaps.values())} filings of {len(gaps)} companies: read again one by one", *sorted(gaps)[:20], flush=True)


def covered(co, today, history=False):
    """A company the ten rules can read: an operating company (not an asset-backed trust or a blank-check shell) that files
    10-K and 10-Q reports, filed one within REPORT_AGE days, and is on a US exchange or has fallen off one (its file number
    still starts with 001-). history=True judges a past day, when only the file number can say that it was listed."""
    if co["type"] != "operating" or not co["sic"] or co["sic"] in ("6189", "6770"):
        return False
    last = [r for r in co["rows"] if r.form in PERIODIC and r.filed <= today]
    if not last or o(today) - o(last[-1].filed) > REPORT_AGE:
        return False
    on = any(e in US_EXCH for e in co["exchanges"])
    return last[-1].num.startswith("001-") if history else bool(co["tickers"]) and (on or last[-1].num.startswith("001-"))


def foreign(co, today):
    """Files as a foreign company (20-F or 40-F): its 6-K reports carry no item numbers, so the ten rules cannot read them."""
    last = [r for r in co["rows"] if r.form in PERIODIC + ("20-F", "40-F", "6-K") and iso(o(today) - REPORT_AGE) <= r.filed <= today]
    return bool(co["sic"]) and co["sic"] not in ("6189", "6770") and bool(last) and not any(r.form in PERIODIC for r in last[-3:])


# ------------------------------------------------------------------ reading filings (each one once)
def wanted(co, today, held=()):
    """8-K filings that carry one of the kinds' items: {accession: [items]}. Of the shown window, and of the year before it for the
    kinds that can still be open or whose first filing may lie there. held: kinds that are no reason to read a filing (one that is
    read for another kind is read in full)."""
    since, out = iso(o(today) - KEEP_OPEN), {}
    for r in co["rows"]:
        if r.form == "8-K" and since <= r.filed <= today:
            its = [i for i in r.items.split(",") if i in ITEM]
            why = {i for i in its if ITEM[i] not in held}
            if why and (r.filed >= iso(o(today) - YEAR) or {"4.01", "4.02", "3.01", "1.03"} & why):
                out[r.acc] = its
    return out


def reading(form, items, raw, filed=""):
    """What one filing says, by the fixed rules of company_text. Stored once in research/company/read/, never re-read."""
    if form in REMOVAL:
        return {"shares": ct.removes_shares(raw)}
    text = ct.clean(raw)
    if form.startswith("NT"):
        per, (lo, hi) = ct.period_of(text), WINDOW[form]
        return {"q": ct.late(text, form, per if not (filed and per) or lo <= o(filed) - o(per) <= hi else "")}      # a period typed wrong says nothing
    out = {}
    if form == "8-K":
        text = ct.twofold(text, ct.body(text, "3.01") or "") if "3.01" in items else text
        for i in items:
            words = ct.body(text, i)
            if not words:
                out[i] = None               # the item number is on the filing's cover but not in its text
            elif i == "3.01":
                f = ct.listing(words)
                out[i] = {"leave": True, "q": ct.quote("leave", words)} if f["leave"] else {}
                if f["warn"]:
                    out[i] = {"warn": [[why, decided, ct.notice(words, why, decided, f["stay"], len(f["warn"]) == 1)] for why, decided in f["warn"]], **({"stay": True} if f["stay"] else {}), **({"stays": f["stays"]} if f["stays"] else {}), **({"own": True} if f["own"] else {}), **({"redo": True} if "late" in dict(f["warn"]) and ct.INVALID.search(words) else {}), **({"new": f["new"]} if f["new"] else {}), **({"again": f["again"]} if f["again"] else {}),
                              **({"back": [[why, decided, day, ct.cut(x, ct.RULE[why].replace("(?i)", ""))] for why, decided, day, x in f["back"]]} if f["back"] else {}),
                              **({"lift": f["lift"], "q": ct.notice(words, "other", False, True)} if f["lift"] else {})}
                elif f["stay"]:
                    out[i] = {"stay": True, **({"stays": f["stays"]} if f["stays"] else {}), "q": ct.notice(words, "other", False, True)}
                out[i] = {**out[i], "move": True} if f["move"] else out[i]
            elif i == "2.04":
                k = ct.debt(words)
                out[i] = {"debt": k, "q": ct.quote("default", words, filed=filed)} if k == "default" else {"debt": k}
            else:
                out[i] = ct.item_says(ITEM[i], text, i, filed)
    elif form.endswith("/A"):
        out["restates"] = ct.restates(text)
    said = [[d, k, s[:300]] for d, k, s in ct.cures_in(text, form == "8-K")]
    if form == "8-K" and "3.01" in items:       # there "the Rule" is a listing rule even when the sentence does not name the exchange
        said += [[d, k, s[:300]] for d, k, s in ct.cures(ct.body(text, "3.01") or "", here=True) if s[:300] not in {x for _, _, x in said}]
    if (out.get("3.01") or {}).get("warn"):     # "the staff has determined that this matter is now closed", told under another item
        gone = ct.over_since(ct.body(text, "3.01"), said)
        left = [w for w in out["3.01"]["warn"] if w[0] not in gone]
        out["3.01"] = {**out["3.01"], "warn": left} if left else {k: v for k, v in out["3.01"].items() if k == "move"}
    over = {k for _, k, _ in said}              # when "all listing rules" are met and none is named, it may be the very one that the text counts time for
    runs = [k for k in ct.counts(text, filed) if k not in over] if over != {"any"} else []
    new = ct.listed(text, filed) if filed and form == "8-K" else None
    new = new and (new[1] or "5.06" in text) and [new[0], new[1], new[2][:300]]
    word = [list(w) for w in ct.fate(text, filed, form == "8-K", ct.body(text, "3.01") or "" if form == "8-K" and "3.01" in items else "")] if filed else []
    return ct.unmark({**out, **({"cures": said} if said else {}), **({"runs": runs} if runs else {}), **({"word": word} if word else {}), **({"listed": new} if new else {})})


# ------------------------------------------------------------------ judging: open or closed, by the written rules
same_period = lambda a, b: bool(a and b) and abs(o(a) - o(b)) <= 7


def late_close(rows, x):
    """The report that ends a late notice: the first one for the period the notice names, a few days apart at most (some type
    December 31 for a year that ended on December 28). The period typed on the form is sometimes plain wrong (about 6% of notices,
    2015 to 2024); then the report whose period fits the notice's date is taken."""
    lo, hi = WINDOW[x.form]
    d = o(x.filed)
    later = [r for r in rows if r.form in FAMILY[x.form] and o(r.filed) >= d]
    same = [r for r in later if same_period(r.period, x.period)]
    if same or (x.period and lo <= d - o(x.period) <= hi):
        return same[0] if same else None
    near = [r for r in later if r.period and lo <= d - o(r.period) <= hi]
    return near[0] if near else None


def event(kind, row, **more):
    return {"k": kind, "on": row.filed, "n": 1, "a": link(row), **more}


link = lambda r: r.acc.replace("-", "") + "/" + r.doc


def close(e, r, on=None):
    e.update(st="closed", off=on or r.filed, by=r.form, c=link(r))


def late_events(co, R, today):
    rows, out = co["rows"], []
    for x in rows:
        if x.form not in FAMILY or not x.filed <= today:
            continue
        lo, hi = WINDOW[x.form]
        y = late_close([r for r in rows if r.filed <= today], x)
        per = x.period if x.period and lo <= o(x.filed) - o(x.period) <= hi else y.period if y else None
        if not per:
            nx = next_report(co, iso(o(x.filed) - 1))
            per = nx["per"] if nx and lo <= o(x.filed) - o(nx["per"]) <= hi else None
        e = event("late_10k" if x.form == "NT 10-K" else "late_10q", x, st="open", q=(R.get(x.acc) or {}).get("q"))
        if per:
            e["per"] = per
        if y:
            close(e, y)
        dup = next((d for d in out if d["k"] == e["k"] and d["st"] == e["st"] and (d.get("per") == e.get("per") or same_period(d.get("per"), e.get("per")))), None)
        if dup:                                 # a second notice for the same report
            dup["n"] += 1
            continue
        out.append(e)
    return out


def open_until(co, today, item, kind, R, ends):
    """Events of one 8-K item that stay open until ends(row) is true for a later filing; a new filing of the same item while
    one is open belongs to it."""
    rows, out = [r for r in co["rows"] if r.filed <= today], []
    for x in rows:
        if x.form != "8-K" or item not in x.items.split(",") or (R.get(x.acc) or {}).get(item, 0) is None:
            continue
        cur = out[-1] if out else None
        if cur and (cur["st"] == "open" or cur["off"] >= x.filed):
            cur["n"] += 1
            cur["last"] = x.filed
        else:
            cur = event(kind, x, st="open", q=((R.get(x.acc) or {}).get(item) or {}).get("q"))
            out.append(cur)
        cur.update(st="open")
        for f in ("off", "by", "c"):
            cur.pop(f, None)
        y = next((r for r in rows if ends(r, x)), None)
        if y:
            close(cur, y, max(y.filed, x.filed))
    return out


def since(x):
    """The day from which a report can be the correction that a do-not-rely notice is about: the day of the company's decision,
    which the 8-K names, when that lies at most BEFORE days before the filing; otherwise the day of the filing."""
    return max(x.period, iso(o(x.filed) - BEFORE)) if x.period and x.period <= x.filed else x.filed


def corrected(R):
    """Ends a do-not-rely notice: an annual report since the decision, or an amended report that carries restated figures."""
    return lambda r, x: r.filed >= since(x) and (r.form in ("10-K", "10-KT") or (r.form in AMENDED and (R.get(r.acc) or {}).get("restates")))


def cures_of(co, R, today):
    """Every back-in-compliance statement in the company's later filings: [(day, reason, row, is the day exact?, text)]. A statement
    that gives only a month counts from the end of that month, one that follows an older notice in the text from the day of that
    notice. One without any day counts only in an 8-K, which reports news; an annual or quarterly report may be telling history."""
    out = []
    for r in co["rows"]:
        if r.filed > today:
            break
        for d, k, x in (R.get(r.acc) or {}).get("cures") or []:
            if d and len(d) == 7:
                y, m = int(d[:4]), int(d[5:])
                d = min(r.filed, iso(dt.date(y + m // 12, m % 12 + 1, 1).toordinal() - 1)) if d <= r.filed[:7] else None
                exact = False
            else:
                exact = bool(d and len(d) == 10 and d <= r.filed)
                d = d and d.rstrip("+")             # "2025-07-17+": the text only tells that the end came after this day
            if exact or d and d <= r.filed or r.form == "8-K":
                out.append((d if d and d <= r.filed else r.filed, k, r, exact, x))
    return out


def listing_events(co, R, today, late):
    """Exchange notices, one event for each listing rule a filing names. A warning stays open until a later filing says the company
    is back in compliance with that rule (or, for a missing report, until the report is filed), or until the shares leave the
    exchange ("gone": Form 25, else the SEC's own list of exchanges). When the company goes to another US exchange, or is on one
    again three months later, that Form 25 closes the warning; so does a new listing, after a blank-check company's merger or after
    the exchange had decided to remove the shares (mv: the shares are on a US exchange). Board-seat notices and a company's own decision to leave are
    dated facts, the latter until its Form 25 is filed. An exchange's decision to remove the shares marks the event (x: its day, xa: the filing); a hearings panel that
    lets the company stay takes the mark off (g, ga) until a new decision."""
    said, out, cur, told, first, moved = cures_of(co, R, today), [], {}, {}, {}, ""
    heard = {}                                  # the day of the last decision about a matter, or of the panel's last word, and which of the two
    runs, notes = {}, {}
    for r in co["rows"]:
        got = R.get(r.acc) or {} if r.filed <= today else {}
        for k in got.get("runs", []):
            runs.setdefault(k, []).append(r.filed)
        for w in (got.get("3.01") or {}).get("warn", []):
            notes.setdefault(w[0], []).append(r.filed)
    vote = lambda t: bool(re.search(r"(?i)\b5635\b|holders?'?\s+approval", t or ""))
    other_vote = lambda e, x: vote(x) and not vote(e["q"])        # a share issue without the holders' vote and, say, a missed annual meeting are two matters
    # the Form 25 that ends a matter: not one long before its last notice, which only took an older class of shares off the list
    # (when the first filing tells of the decision itself, the form can be a few days older)
    removed = lambda e, upto: next((r for r in co["rows"] if r.form in REMOVAL and max(iso(o(e["on"]) - 7 * (e.get("x") == e["on"])), iso(o(e.get("last", e["on"])) - 30)) <= r.filed <= upto and (R.get(r.acc) or {}).get("shares")), None)
    # shares that are newly listed: of a blank-check company that has merged (item 5.06), or after the exchange had decided to remove them;
    # that ends every older matter but a missing report
    begun = [(v[0] or r.filed, r, "5.06" in r.items.split(","), v[1]) for r in co["rows"] if r.filed <= today for v in [(R.get(r.acc) or {}).get("listed")] if v]
    started = lambda e, upto: next(((d, r) for d, r, merged, news in begun if d > e.get("last", e["on"]) and r.filed <= upto and (merged or news and any(y.get("x", d) < d and (y["st"] == "open" or y.get("mv")) for y in cur.values())) and e["r"] not in ("late", "leave")), None)
    # twice 180 days to recover, then the decision and four days to report it
    live = lambda e, x, decided=False: e["st"] in ("open", "dated") and o(x.filed) - o(e.get("last", e["on"])) <= YEAR + 15 * (decided and e["r"] in ("price", "size", "float"))
    # "in compliance with all listing standards" says nothing about a rule for which this filing or a later one still counts time
    void = lambda k, r: any(r.filed <= d and not any(r.filed < n <= d for n in notes.get(k, [])) for d in runs.get(k, []))

    def settle(e, upto):
        """Close e if something ended it by the day `upto`. What the notice itself says is already in its reading."""
        if e["st"] != "open":
            return
        last, miss, end = e.get("last", e["on"]), [], None
        if e["r"] == "late":
            miss = owed = [x for x in late if x["on"] <= last and (x["st"] == "open" or x["off"] >= last)]
            while owed and all(x["st"] == "closed" and x["off"] <= upto for x in owed):
                end = max(owed, key=lambda x: x["off"])
                owed = [x for x in late if x["on"] <= end["off"] and (x["st"] == "open" or x["off"] > end["off"])]      # the next report fell behind meanwhile
            end = None if owed else end
            y = None if miss else next((r for r in co["rows"] if r.form in (AMENDED if e.get("redo") else PERIODIC) and iso(o(last) - 7) <= r.filed <= upto), None)
            end = {"off": y.filed, "by": y.form, "c": link(y)} if y else end
            while end and overdue(co, max(end["off"], last), end["off"] > last):      # ... also one for which the company sent no late notice
                y = next((r for r in co["rows"] if r.form in PERIODIC and end["off"] < r.filed <= upto), None)
                end = {"off": y.filed, "by": y.form, "c": link(y)} if y else None
        fits = [(d, r, exact) for d, k, r, exact, x in said if last <= r.filed <= upto and r.acc != told[id(e)] and o(d) >= o(last) - 7 and (k == e["r"] or k == "any" and not void(e["r"], r) or k == "panel" and ("x" in e or "g" in e) or e["r"] == "other" and not e.get("own"))
                and not (k == e["r"] == "board" and other_vote(e, x))
                and not (exact and d == first[id(e)])       # "we received a notice that we are in compliance", of the very letter that told the failing: a slip
                and not any(x["st"] == "closed" and x["off"] > r.filed for x in miss)]      # "complies" with one report still to come is not the end
        new = started(e, upto)
        if new and not (fits and fits[0][1].filed <= new[1].filed):
            close(e, new[1], new[0])
            e["mv"] = True
        elif end and not (fits and fits[0][1].filed < end["off"]):
            e.update(st="closed", off=max(end["off"], e["on"]), by=end["by"], c=end["c"])
        elif fits:
            r = fits[0][1]                      # its own day when it is an exact one not before the last notice, else the day the filing was made
            close(e, r, next((d for d, y, exact in fits if y is r and exact and d >= last), r.filed))
            if not any(k == e["r"] for d, k, y, *_ in said if y is r):
                e["all"] = True                 # no filing names this rule: the next reports can still show that it was not meant

    def hear(x):
        """The panel's word, or a decision, that the company tells under another item of an 8-K or only in its next report."""
        for day, stays, rules, q in (R.get(x.acc) or {}).get("word", []):
            for e in cur.values():
                settle(e, x.filed)
                when, was = heard.get(id(e), (first[id(e)], None))
                if e["st"] != "open" or not live(e, x) or day < when:
                    continue
                if stays and ("x" in e or e["r"] in rules) and (was != "stays" or o(day) - o(when) > 14):      # not the same word told again
                    e.pop("x", None), e.pop("xa", None)
                    e.update(g=x.filed, ga=link(x), q=q)
                    heard[id(e)] = day, "stays"
                elif not stays and "x" not in e and e["r"] in rules and (was != "stays" or day > when):
                    e.pop("g", None), e.pop("ga", None)
                    e.update(x=x.filed, xa=link(x), q=q)
                    heard[id(e)] = day, "goes"

    for x in sorted(co["rows"], key=lambda r: (r.filed, r.form != "8-K")):      # of one day the 8-K first: its item 3.01 is the source, a report retells it
        if x.filed > today:
            break
        f = (R.get(x.acc) or {}).get("3.01") if x.form == "8-K" else None
        if f and {"2.01", "5.01"} & set(x.items.split(",")):      # a company bought or merged gives up its old listing: only a notice about a listing rule counts
            f = {**{k: v for k, v in f.items() if k != "leave"}, "warn": [w for w in f.get("warn", []) if w[0] != "other" or f.get("own")]}
            f = f if f["warn"] or f.get("stay") or f.get("move") else None
        if not f:
            hear(x)
            continue
        moved = x.filed if f.get("move") else moved
        for e in cur.values():
            settle(e, x.filed)
        for e in [e for e in cur.values() if f.get("lift") and e["st"] == "open" and "x" in e and live(e, x) and e["x"] <= f["lift"]]:
            e.pop("x"), e.pop("xa")             # something newer follows the panel's word: only the decisions before its day are lifted
            e.update(g=x.filed, ga=link(x), q=f.get("q") or e["q"])
            heard[id(e)] = f["lift"], "stays"
        here = []
        for why, decided, q in [("leave", False, f.get("q"))] if f.get("leave") else f.get("warn", []):
            e = cur.get(why)
            if why == "other" and not f.get("own"):      # no rule named: a step in a matter that is already open, unless it is the first decision
                known = [e for e in cur.values() if e["st"] == "open" and live(e, x) and ("x" in e or not decided or e["r"] == why)]
                e = max(known, key=lambda e: ("x" in e, e.get("last", e["on"])), default=None)
            day, count = f.get("new", {}).get(why), f.get("again", {}).get(why)
            gap = o(day or count) - o(e.get("last", e["on"])) if e and (day or count) and o(x.filed) - o(day or count) <= 14 else 0
            y = removed(e, iso(o(x.filed) - 60)) if e and e["st"] == "open" and (day or why not in ("price", "size", "float")) else None
            if gap > 60 and day and why in ("board", "other") or e and e["st"] == "dated" and any(k in (why, "any") and e.get("last", e["on"]) < r.filed < x.filed for _, k, r, *_ in said):
                e = None                                    # another seat or another meeting is a matter of its own, which does not end the older one
            elif y:
                e.update(st="gone", off=y.filed, by=y.form, c=link(y))      # listed again since then: the notice opens a new matter
            elif e and e["st"] == "open" and gap > (30 if day else 190) and (day or not 350 <= gap <= 375):
                e.update(st="past", off=x.filed)            # a first notice, or a new count long after the 180 days (or twice 180) of the older one, which had ended, though no filing says when
            if e and live(e, x, decided):
                e["n"] += 1
                e["last"] = x.filed
            else:
                e = cur[why] = event("listing", x, r=why, st="dated" if why in ("board", "leave") else "open", q=q, **({"own": True} if why == "other" and f.get("own") else {}), **({"redo": True} if why == "late" and f.get("redo") else {}))
                out.append(e)
                first[id(e)] = x.period
            told[id(e)] = x.acc
            here.append(e)
            if decided and "x" not in e:
                e.update(x=x.filed, xa=link(x), q=q or e["q"], st="open")
                e.pop("g", None), e.pop("ga", None)
                heard[id(e)] = x.period or x.filed, "goes"
        if f.get("stay"):                       # the panel's word is about the listing as a whole: it lifts every decision so far
            also, named = [e for e in cur.values() if live(e, x) and e["st"] == "open" and e not in here], f.get("stays", [])
            for e in here + ([e for e in also if "x" in e or e["r"] in named] or ([] if here else also)):
                if e in also and (not here or e["r"] in named):
                    e.update(n=e["n"] + 1, last=x.filed)
                e.pop("x", None), e.pop("xa", None)
                e.update(g=x.filed, ga=link(x), q=(f["warn"][0][2] if f.get("warn") else f.get("q")) or e["q"])
                heard[id(e)] = x.period or x.filed, "stays"
        for why, decided, day, q in f.get("back", []):      # an older letter that no item 3.01 has told so far: the matter starts here
            if why in cur or day and o(x.filed) - o(day) > YEAR or any(k in (why, "any") and r.filed < x.filed for _, k, r, *_ in said):
                continue
            e = event("listing", x, r=why, st="open" if decided or why != "board" else "dated", q=q)
            first[id(e)], told[id(e)] = day, x.acc
            settle(e, x.filed)
            if e["st"] == "closed":
                continue
            if f.get("stay"):
                e.update(g=x.filed, ga=link(x), q=f["warn"][0][2] or q)
                heard[id(e)] = x.period or x.filed, "stays"
            elif decided:
                e.update(x=x.filed, xa=link(x))
                heard[id(e)] = day or x.period or x.filed, "goes"
            cur[why] = e
            out.append(e)
        hear(x)
    for e in out:
        y = removed(e, today)
        settle(e, y.filed if y else today)
        new = started(e, today) if y and e["st"] == "open" else None
        if new:                                 # listed again after its Form 25
            close(e, new[1], new[0])
            e["mv"] = True
        elif y and e["st"] == "open" and (moved and 0 <= o(y.filed) - o(moved) <= 60 or any(z in US_EXCH for z in co["exchanges"][:1]) and o(today) - o(y.filed) > 90):
            close(e, y)
            e.update(by="Form 25", mv=True)
        elif y and (e["st"] == "open" or e["r"] == "leave"):
            e.update(st="gone", off=max(y.filed, e["on"]), by=y.form, c=link(y))
        elif e["st"] == "open" and co["exchanges"] and not any(z in US_EXCH for z in co["exchanges"]):
            e["st"] = "gone"                    # the SEC's own list no longer shows a US exchange for the company
        e.pop("own", None), e.pop("redo", None)
    return out


def dated_events(co, R, today):
    """Bankruptcy, debt default, cyber incident, restructuring, write-down: facts with a date. One line per kind for the last
    12 months, the latest filing in front; for a bankruptcy the first one, followed by the latest step of the same case (last, la,
    lq). A filing that carries two of them counts once, as the heavier one."""
    out, old = {}, iso(o(today) - YEAR)
    for x in co["rows"]:
        if x.form != "8-K" or not iso(o(today) - KEEP_OPEN) <= x.filed <= today:
            continue
        got = R.get(x.acc) or {}
        its = [i for i in ("1.03", "2.04", "1.05", "2.05", "2.06") if got.get(i) and got[i].get("debt") != "own"]
        if "1.03" in its and "2.04" in its:
            its.remove("2.04")
        if "2.05" in its and "2.06" in its:
            its.remove("2.06")
        for i in its:
            e, was = event(ITEM[i], x, st="dated", q=got[i].get("q")), out.get(ITEM[i])
            if was and i == "1.03":
                was.update(n=was["n"] + 1, last=x.filed, la=e["a"], lq=e["q"])
                continue
            if x.filed < old and i != "1.03":
                continue
            if was:
                e.update(n=was["n"] + 1, first=was.get("first", was["on"]))
            out[ITEM[i]] = e
    return [e for e in out.values() if e.get("last", e["on"]) >= old]


def judge(co, R, today, past=False):
    """All events the page shows for one company on one day, the open ones first, newest first within each group: a late report, a
    do-not-rely notice or an auditor change while it is open (two years at most) and for 12 months after it closed; an exchange
    warning for 12 months after its last notice; a dated fact for 12 months. past: also the exchange warnings that a first notice
    replaced and whose end no filing read so far tells, to see what is still to be read."""
    old, far = iso(o(today) - YEAR), iso(o(today) - KEEP_OPEN)
    late = late_events(co, R, today)
    ev = late + open_until(co, today, "4.02", "nonreliance", R, corrected(R))
    ev += open_until(co, today, "4.01", "auditor", R, lambda r, x: r.filed > x.filed and r.form in ("10-K", "10-KT"))
    ev = [e for e in ev if (e["on"] >= far if e["st"] == "open" else e["off"] >= old)]
    ev += [e for e in listing_events(co, R, today, late) if e.get("last", e["on"]) >= old and (past or e["st"] != "past")]
    ev += dated_events(co, R, today)
    for e in ev if not past else ():
        e.pop("all", None)
    rank = {"open": 0, "gone": 1, "dated": 2, "closed": 3, "past": 4}
    return sorted(sorted(ev, key=lambda e: e.get("last", e["on"]), reverse=True), key=lambda e: rank[e["st"]])


# ------------------------------------------------------------------ the next report and its due date
def holidays(y):
    """US federal holidays of a year on the day they are observed."""
    nth = lambda m, wd, n: (lambda f: f + dt.timedelta((wd - f.weekday()) % 7 + 7 * (n - 1)))(dt.date(y, m, 1))
    may = dt.date(y, 5, 31)
    days = [nth(1, 0, 3), nth(2, 0, 3), may - dt.timedelta(may.weekday()), nth(9, 0, 1), nth(10, 0, 2), nth(11, 3, 4)]
    for m, d in ((1, 1), (6, 19), (7, 4), (11, 11), (12, 25)):
        f = dt.date(y, m, d)
        days.append(f + dt.timedelta({5: -1, 6: 1}.get(f.weekday(), 0)))
    f = dt.date(y + 1, 1, 1)
    return set(days) | ({dt.date(y, 12, 31)} if f.weekday() == 5 else set())


def workday(n):
    """The day itself, or the next one that is not a weekend or a federal holiday (SEC Rule 0-3)."""
    d = dt.date.fromordinal(n)
    while d.weekday() > 4 or d in holidays(d.year):
        d += dt.timedelta(1)
    return d.isoformat()


def due_date(form, period, cat):
    """10-K: 60, 75 or 90 days after the year ends; 10-Q: 40 or 45 days after the quarter ends, by the SEC filer category."""
    c = (cat or "").lower()
    big, acc = c.startswith("large accelerated"), c.startswith("accelerated")
    return workday(o(period) + ((60 if big else 75 if acc else 90) if form == "10-K" else 40 if big or acc else 45))


def year_on(s):
    """The same period end one year later: month end to month end, otherwise 52 weeks."""
    d = dt.date.fromisoformat(s)
    if (d + dt.timedelta(1)).day == 1:
        return (dt.date(d.year + 1 + d.month // 12, d.month % 12 + 1, 1) - dt.timedelta(1)).isoformat()
    return (d + dt.timedelta(364)).isoformat()


def next_report(co, today):
    """The report that comes after the last one filed, read off the company's own order of a year ago: {form, per, due} or None."""
    by = {}
    for r in co["rows"]:
        if r.form in ("10-K", "10-Q") and r.period and r.filed <= today:
            by.setdefault(r.period, r)
    ps = sorted(by)
    if not ps:
        return None
    last = ps[-1]
    prior = [i for i, p in enumerate(ps) if 350 <= o(last) - o(p) <= 380]
    if prior and prior[-1] + 1 < len(ps) and ps[prior[-1] + 1] < last:
        per, form = year_on(ps[prior[-1] + 1]), by[ps[prior[-1] + 1]].form
    else:                                           # first year on the market: three months on, an annual report at the year end the SEC lists
        d = dt.date.fromisoformat(last) + dt.timedelta(1)
        if d.day != 1 or not re.fullmatch(r"\d{4}", co["fye"]):
            return None
        per = (dt.date(d.year + (d.month + 2) // 12, (d.month + 2) % 12 + 1, 1) - dt.timedelta(1)).isoformat()
        form = "10-K" if int(per[5:7]) == int(co["fye"][:2]) else "10-Q"
    if not 60 <= o(per) - o(last) <= 130:
        return None
    return {"form": form, "per": per, "due": due_date(form, per, co["cat"])}


def overdue(co, day, spare=True):
    """Was the company's next report still missing on that day? spare: only when the extra days that a late notice gives had passed too."""
    nx = next_report(co, day)
    return bool(nx) and o(day) - o(nx["due"]) > (0 if not spare else 15 if nx["form"] == "10-K" else 5) and not any(
        r.form in PERIODIC and r.period and r.filed <= day and o(r.period) >= o(nx["per"]) - 7 for r in co["rows"])


# ------------------------------------------------------------------ what still has to be read, and reading it
def need(co, R, today, skip=(), held=()):
    """The filings of one company that the rules have not read yet and that could change what they say, [(row, items)], leaving out
    what matters only for the kinds in held; but then the Form 25s of the last 12 months, which the page names (unjudged()).
    First the filings that report events; then, for an exchange warning and up to its end, every later 8-K and Form 25 and every
    annual or quarterly report (does one say that the company is back in compliance, or what a hearings panel decided?), also those of the months after an end
    that no filing tells of this very rule; for a do-not-rely notice, the amended reports."""
    old, far, want = iso(o(today) - YEAR), iso(o(today) - KEEP_OPEN), wanted(co, today, held)
    fresh = [r for r in co["rows"] if r.acc not in R and r.acc not in skip and far <= r.filed <= today]
    out = [(r, want.get(r.acc, [])) for r in fresh if r.acc in want or r.filed >= old and (r.form in FAMILY or held and r.form in REMOVAL)]
    if out:
        return out
    for e in judge(co, R, today, past=True):
        if e["k"] in held:
            continue
        span = [r for r in fresh if e["on"] <= r.filed <= e.get("off", today)]
        if e["k"].startswith("late"):
            out += [(r, []) for r in span if link(r) == e["a"]]
        elif e["k"] == "nonreliance":
            out += [(r, []) for r in fresh if r.form in AMENDED and o(e["on"]) - BEFORE <= o(r.filed) <= o(e.get("off", today))]
        elif e.get("r") == "leave":
            out += [(r, []) for r in span if r.form in REMOVAL]
        elif e["k"] == "listing" and e["st"] != "dated":
            out += [(r, []) for r in span if r.form in ("8-K",) + REMOVAL] or [(r, []) for r in span if r.form in PERIODIC + AMENDED]
            out += [(r, []) for r in fresh if e.get("all") and 0 <= o(r.filed) - o(e["off"]) <= AFTER and r.form in PERIODIC]
    return list({r.acc: (r, i) for r, i in out}.values())


def read_all(jobs, R, stop, how=reading):
    """Fetch and read filings, several at a time; fills R. Returns [(cik, accession, why)] for the ones that failed. how: the rules that read one."""
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
    failed = []
    with ProcessPoolExecutor(os.cpu_count() or 2) as pool, ThreadPoolExecutor(WORKERS) as net:
        def one(job):
            cik, r, items = job
            if time.time() > stop:
                return job, "out of time"
            try:
                return job, pool.submit(how, r.form, items, get(doc_url(cik, r.acc, re.sub(r"^xsl[^/]+/", "", r.doc))), r.filed).result()
            except Exception as e:  # noqa: BLE001
                return job, (f"http {e.code}" if hasattr(e, "code") else f"{type(e).__name__} {e}"[:80])
        for n, ((cik, r, _), got) in enumerate(net.map(one, jobs), 1):
            if isinstance(got, dict):
                R[r.acc] = got
            else:
                failed.append((cik, r.acc, got))
            if n % 500 == 0:
                print("  read", n, "of", len(jobs), "failed", len(failed), flush=True)
    return failed


def settle_all(cos, R, today, held=()):
    """Read until no company's events (of the kinds not in held) wait on an unread filing, or the time is up. Returns the filings that
    could not be read."""
    stop, failed, todo = time.time() + BUDGET, {}, list(cos)
    for turn in range(12):
        jobs = [(c, r, i) for c in todo for r, i in need(cos[c], R, today, failed, held)]
        if not jobs:
            break
        print(f"round {turn + 1}: {len(jobs)} filings of {len({j[0] for j in jobs})} companies to read", flush=True)
        failed.update({a: (c, why) for c, a, why in read_all(jobs, R, stop)})
        todo = sorted({j[0] for j in jobs})
    return failed


def load_readings():
    return {a: v for p in sorted(READ.glob("*.json")) for a, v in json.loads(p.read_text(encoding="utf-8")).items()}


def save_readings(R, when):
    """One file per filing month, so that a day's run changes one or two small files. when: {accession: filing date}."""
    READ.mkdir(parents=True, exist_ok=True)
    by = collections.defaultdict(dict)
    for a, v in R.items():
        if a in when:
            by[when[a][:7]][a] = v
    for m, new in by.items():
        p = READ / f"{m}.json"
        both = {**(json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}), **new}
        write(p, "{\n" + ",\n".join(f"{json.dumps(a)}:{json.dumps(both[a], ensure_ascii=False, separators=(',', ':'))}" for a in sorted(both)) + "\n}\n")


def write(p, text):
    """Write only when something changed, so that the daily commit holds only what is new."""
    if not p.exists() or p.read_text(encoding="utf-8") != text:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


# ------------------------------------------------------------------ size: the public float on the cover of the last annual report
PRICE, WORTH, YEARS = (0.1, 1000), (0.01, 30), (1 / 30, 30)     # ordinary: dollars of float per share, float to total assets, float to the company's other years


def scaled(floats, shares, assets):
    """The floats of one company, {day: USD}, with typing errors of scale put right; None where the size cannot be told.

    Some companies type the float 1,000 or 1,000,000 times too large, others in thousands, and the SEC passes it on as typed. Three
    figures tell: the price it implies for each share on the cover, its ratio to total assets (both from what the company reported
    within a year of that day; two figures that fit are enough) and the company's other years.
    Too large by two of the three: divided. Too small by all three: None, because a company on its way into bankruptcy looks the same.
    """
    def power(v, r):
        """The power of 1,000 that brings v into the range: 1 when it is there already, 0 when none does."""
        return next((f for f in (1, 1e-3, 1e-6, 1e3, 1e6) if r[0] <= v * f <= r[1]), 0)

    def against(day, known, r):
        near = [v for d, v in known.items() if abs(d - day) <= 370]
        fit = sum(r[0] <= floats[day] / v <= r[1] for v in near)
        return None if not near else 1 if fit >= min(2, len(near)) else power(floats[day] / statistics.median(near), r)

    price, worth = ({d: against(d, known, r) for d in floats} for known, r in ((shares, PRICE), (assets, WORTH)))
    out, sure = dict(floats), {d for d in floats if worth[d] == 1}
    for _ in range(2):                              # again with the years that the first round has put right
        for d, v in sorted(floats.items()):
            years = [out[e] for e in sure if e != d and abs(e - d) <= 1500 and out[e]]
            own = power(v / statistics.median(years), YEARS) if years else None
            signs = (price[d], worth[d], own)
            down = next((f for f in (1e-3, 1e-6) if signs.count(f) > 1), None)
            if down and v >= 1e9:
                out[d] = v * down
                sure.add(d)
            elif own in (1e3, 1e6) and signs.count(own) == 3 or worth[d] in (0, 1e-3, 1e-6) and own != 1 and v >= 1e10:
                out[d] = None
            else:
                out[d] = v
    return out


def floats(quarters):
    """{cik: {day: (USD or None, as typed)}} of the floats on annual reports' covers, from the SEC's XBRL frames of those quarters."""
    got = [collections.defaultdict(dict) for _ in FIGURES]
    for y, q in quarters:
        for g, name in zip(got, FIGURES):
            try:
                data = json.loads(get(FRAME.format(name, y, q)))["data"]
            except urllib.error.HTTPError as e:
                if e.code == 404:                   # a quarter with no reports yet
                    continue
                raise
            for d in data:
                if d["val"] > 0:
                    g[d["cik"]][o(d["end"])] = d["val"]
    typed, shares, assets = got
    return {c: {d: (x, v[d]) for d, x in scaled(v, shares.get(c, {}), assets.get(c, {})).items()} for c, v in typed.items()}


def sizes(today, path=None):
    """{cik: [float in USD or None, as of, as typed when we changed it]}, read again when the saved copy is a week old."""
    p = path or RD / "size.json"
    saved = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"read": "2000-01-01", "c": {}}
    if o(today) - o(saved["read"]) < 7:
        return saved["c"]
    now, got = int(today[:4]) * 4 + (int(today[5:7]) - 1) // 3, {}
    for c, v in sorted(floats([((now - k) // 4, (now - k) % 4 + 1) for k in range(28)]).items()):       # seven years, to compare each with
        x, typed = v[max(v)]
        if o(today) - max(v) <= FLOAT_AGE:
            got[str(c)] = [x and int(x), iso(max(v))] + ([int(typed)] if x != typed else [])
    if len(got) < 3000:
        raise SystemExit(f"public float for only {len(got)} companies: the SEC's frames look incomplete")
    write(p, json.dumps({"read": today, "c": got}, separators=(",", ":")) + "\n")
    return got


def size_of(v, today):
    """L: 700 million dollars or more, M: 75 to 700 million, S: under 75 million (the SEC's own filer limits); "" when unknown."""
    if not v or not v[0] or o(today) - o(v[1]) > FLOAT_AGE or v[0] >= 6e12:
        return ""
    return "L" if v[0] >= 700e6 else "M" if v[0] >= 75e6 else "S"


# ------------------------------------------------------------------ the page's files: docs/e
def industries(cos):
    """{sic: [SEC industry name, French industry name, the page's sector id, "i" when AFMX placed the industry]} and the order used."""
    import ticker_sectors as ts
    src = json.loads(ts.OUT.read_text(encoding="utf-8"))
    (rules, ids), sec_of, out = ts.rules_and_ids(), ts.sectors_of(), {}
    for c in cos:
        if c["sic"] and c["sic"] not in out:
            ind, sec = ts.join(c["sic"], src["french_ranges"], sec_of)
            own = rules["defaults"].get(ind) if not sec else None
            out[c["sic"]] = [c["sicd"], src["french_names"].get(ind, ind or ""), sec or own or ""] + (["i"] if own else [])
    order = sorted(out, key=int)
    return [out[k] for k in order], {k: n for n, k in enumerate(order)}


BASE = o("2024-01-01")                              # dates in the index are days from here, to keep the file small
day = lambda s: o(s) - BASE if s else 0


def with_extension(e, co):
    """An open late report also says when the extra days of SEC Rule 12b-25 ended (15 days for a 10-K, 5 for a 10-Q)."""
    if e["k"].startswith("late") and e["st"] == "open" and e.get("per"):
        ten_k = e["k"] == "late_10k"
        e["ext"] = workday(o(due_date("10-K" if ten_k else "10-Q", e["per"], co["cat"])) + (15 if ten_k else 5))
    return e


def with_amendments(ev, co, today):
    """Each 8-K event also names the amended 8-Ks (8-K/A) under its item since then, by day and link. The rules do not read them: one
    of 2024 told of a further plant to be closed, another only corrected a title."""
    for r in co["amended"]:
        for i in r.items.split(","):
            of = [e for e in ev if e["k"] == ITEM.get(i) and e["on"] <= r.filed <= today]
            if of:                                  # of two events of one kind the later one is the one amended
                max(of, key=lambda e: e["on"]).setdefault("am", []).append([r.filed, f"{r.acc.replace('-', '')}/{r.doc}"])
    return ev


def upcoming(co, ev, today, asof):
    """The next report as the page shows it, [form letter, period end, due date]. A due date in the past means that the report is
    not in the SEC's file and no notice explains it. Nothing when an open late report above says so already, or when the date
    cannot be told; ["X", 0, day] when the company has filed Form 15 since its last report, to end its duty to report. A company can
    have moved to a filer group with more time since its last annual report, so once its own date has passed the page gives the date of
    the smallest filers, marked by a small form letter and followed by its own date, and calls a report overdue only after that one. One that files 6-Ks or 20-Fs by
    now owes no 10-K or 10-Q, and after a change of the fiscal year (a 10-KT or 10-QT later than the last 10-K or 10-Q) last year's order
    says nothing. An amended report for the period proves that the report itself was filed."""
    nr, rows = next_report(co, today), [r for r in co["rows"] if r.filed <= today]
    last, usual = [r for r in rows if r.form in PERIODIC][-1], max((r.period for r in rows if r.form in ("10-K", "10-Q")), default="")
    if not nr or any(r.form in ("20-F", "40-F", "6-K") and r.filed > last.filed or r.form in ("10-KT", "10-QT") and r.period > usual
                     or r.form in AMENDED and r.period >= iso(o(nr["per"]) - 7) for r in rows):
        return ["", 0, 0]
    due, letter = nr["due"], nr["form"][3]
    if due < asof:
        if any(e["k"].startswith("late") and e["st"] == "open" for e in ev):
            return ["", 0, 0]
        ended = [r.filed for r in co["rows"] if r.form.startswith("15-") and (last.period or last.filed) < r.filed <= today]
        if ended:                                   # alone it proves little: large companies file it for a single bond, too
            return ["X", 0, day(ended[-1])]
        due, own = due_date(nr["form"], nr["per"], ""), due        # the smallest filers' date
        if own < asof <= due:
            return [letter.lower(), day(nr["per"]), day(due), day(own)]
    return [letter, day(nr["per"]), day(due)]


def unjudged(co, R, today):
    """What the page names without judging it, the latest first: [item, day of the latest filing, that filing, how many, its form].
    The 8-Ks and 8-K/As of the last 12 months under the SEC's items of the kinds left out: what the company ticked on the form, nothing
    is read. And, as item "25", the Form 25s that take the company's shares off an exchange, not only its warrants, bonds or preferred
    shares, with the exchange that the SEC's list names for the ticker now: a takeover, a move and a delisting all use this form."""
    rows = sorted((r for r in co["rows"] + co["amended"] if iso(o(today) - YEAR) <= r.filed <= today), key=lambda r: (r.filed, r.at))
    by = {n: [r for r in rows if r.form in ("8-K", "8-K/A") and n in r.items.split(",")] for n in UNJUDGED}
    by["25"] = [r for r in rows if r.form in REMOVAL and (R.get(r.acc) or {}).get("shares")]
    return sorted(([n, f[-1].filed, link(f[-1]), len(f), f[-1].form, *([(co["exchanges"] or [""])[0] or ""] if n == "25" else [])] for n, f in by.items() if f),
                  key=lambda x: (x[1], x[0]), reverse=True)


def index_row(co, ev, size, coming, ind, sec=()):
    """[name, cik, industry, size, next form, its period end, its due date, last form, its period end, day filed, open, shown, unjudged] and,
    after a small form letter, the due date of the company's own filer group, which has passed"""
    last = [r for r in co["rows"] if r.form in PERIODIC][-1]
    return [co["name"], co["cik"], ind[co["sic"]], size] + coming[:3] \
        + [last.form[3:], day(last.period), day(last.filed), sum(e["st"] in ("open", "gone") for e in ev), len(ev), len(sec)] + coming[3:]


def build(cos, fgn, R, today, asof, stamp, size, unread):
    """Write docs/e: index.json (every covered company: next report, last report, counts) and c/CIK.json (its events and its unjudged
    filings). unread: companies with a filing that could not be read this time; the page says so in their box."""
    table, at = industries(list(cos.values()) + list(fgn.values()))
    rows, share, shown, files = {}, {}, {}, set()
    for c, co in cos.items():
        ev = with_amendments([with_extension(e, co) for e in judge(co, R, today) if e["k"] in SHOWN], co, today)
        main, sec = co["tickers"][0], unjudged(co, R, today)
        rows[main] = index_row(co, ev, size_of(size.get(str(c)), today), upcoming(co, ev, today, asof), at, sec)
        share.update({t: main for t in co["tickers"][1:] if t != main})
        if ev:
            shown[c] = (main, ev)
        if ev or sec:
            files.add(c)
            write(OUT / "c" / f"{c}.json", json.dumps({"ev": [{k: v for k, v in e.items() if v is not None} for e in ev], "sec": sec}, ensure_ascii=False, separators=(",", ":")) + "\n")
    for p in (OUT / "c").glob("*.json"):
        if int(p.stem) not in files:
            p.unlink()                              # nothing in the last 12 months any more; the log keeps every row
    abroad = {c["tickers"][0]: [c["name"], c["cik"], at.get(c["sic"], -1)] for c in fgn.values()}
    share.update({t: c["tickers"][0] for c in fgn.values() for t in c["tickers"][1:] if t != c["tickers"][0]})
    lines = lambda d: "{\n" + ",\n".join(f"{json.dumps(k)}:{json.dumps(d[k], ensure_ascii=False, separators=(',', ':'))}" for k in sorted(d)) + "\n}"
    head = {"asof": asof, "read": stamp, "base": iso(BASE), "unread": unread, "ind": table}
    write(OUT / "index.json", json.dumps(head, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"c":' + lines(rows) + ',"f":' + lines(abroad) + ',"s":' + lines({k: v for k, v in share.items() if k not in rows}) + "}\n")
    return shown


# ------------------------------------------------------------------ the log: what the page showed, never rewritten
def log_rows():
    return list(csv.DictReader(open(LOG, encoding="utf-8", newline=""))) if LOG.exists() else []


def log_new(shown, rows, today):
    """Rows to add so that the log's last word on every event is what the page now shows. An event that disappears before its
    12 months are over was shown by mistake (a rule fix, a corrected filing list): the log says 'withdrawn', it is not erased."""
    last = {(r["cik"], r["kind"], r["reason"], r["acc"]): r for r in rows}
    now_, out = {}, []
    for c, (tk, ev) in shown.items():
        for e in ev:
            now_[(str(c), e["k"], e.get("r", ""), e["a"].split("/")[0])] = (tk, e)
    for k, (tk, e) in now_.items():
        old, what = last.get(k), {"dated": "shown", "gone": "off the exchange"}.get(e["st"], e["st"])
        if not old or (old["what"], old["closed_on"]) != (what, e.get("off", "")):
            out.append(dict(zip(LFIELDS, [today, k[0], tk, k[1], k[2], what, e["on"], k[3], e.get("off", ""), e.get("by", "")])))
    merged = lambda k, r: any((c, e["k"], e.get("r", "")) == k[:3] and e.get("first", e["on"]) <= r["filed"] <= e.get("last", e["on"]) for (c, *_), (_, e) in now_.items() if c == k[0])
    for k, r in last.items():
        span = KEEP_OPEN if r["what"] == "open" and r["kind"] != "listing" else YEAR
        if k not in now_ and r["what"] != "withdrawn" and o(today) - o(max(r["filed"], r["closed_on"])) < span - 1 and not merged(k, r):
            out.append(dict(r, shown_on=today, what="withdrawn", closed_on="", closed_by=""))
    return sorted(out, key=lambda r: (r["filed"], int(r["cik"]), r["kind"], r["reason"]))


def log_add(new):
    fresh = not LOG.exists()
    with open(LOG, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, LFIELDS, lineterminator="\n")
        if fresh:
            w.writeheader()
        w.writerows(new)


# ------------------------------------------------------------------ one run
def listed():
    """CIKs of every company on the SEC's own list of tickers."""
    d = json.loads(get(LISTED))
    return sorted({int(r[d["fields"].index("cik")]) for r in d["data"]})


def load(z, ciks, today, asof=None):
    """Records of the companies the rules can read, and of the foreign ones they cannot: ({cik: record}, {cik: record}). asof: also fill
    what the bulk file lacks up to that day."""
    names, since, cos, fgn = set(z.namelist()), iso(o(today) - 1150), {}, {}
    for c in ciks:
        co = company(z, names, c, since)
        if co and covered(co, today):
            cos[c] = co
        elif co and co["tickers"] and any(e in US_EXCH for e in co["exchanges"]) and foreign(co, today):
            fgn[c] = co
    if asof:
        fill_gaps(z, cos, today, asof, since)
    return cos, fgn


def run(zip_path, stamp, today, asof, ciks=None):
    """One full pass over a bulk file."""
    t0 = time.time()
    with zipfile.ZipFile(zip_path) as z:
        cos, fgn = load(z, ciks or listed(), today, asof)
    print(f"{len(cos)} companies covered, {len(fgn)} foreign filers listed without events, {time.time() - t0:.0f}s", flush=True)
    R = load_readings()
    failed = settle_all(cos, R, today, HELD)
    late = sum(why == "out of time" for _, why in failed.values())
    print(f"readings: {len(R)}, could not read {len(failed) - late}, left for the next run {late}, {time.time() - t0:.0f}s", flush=True)
    save_readings(R, {r.acc: r.filed for co in cos.values() for r in co["rows"]})
    if late:
        print("not published: the next run goes on reading")
        return None
    for a, (c, why) in list(failed.items())[:20]:
        print("  could not read", c, a, why)
    if len(failed) > max(10, len(R) // 50):         # too many holes to publish; what was read is kept for the next run
        raise ConnectionError(f"{len(failed)} filings could not be read")
    shown = build(cos, fgn, R, today, asof, stamp, sizes(today), sorted({c for c, _ in failed.values()}))
    log_add(log_new(shown, log_rows(), today))
    return cos, R, shown


def days_of(stamp):
    """The bulk file's own day in New York (judging day) and the last day it holds in full (shown on the page)."""
    from zoneinfo import ZoneInfo
    d = dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo("America/New_York")).date()
    return d.isoformat(), (d - dt.timedelta(1)).isoformat()


NO_ANSWER = (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, ssl.SSLError)


def bearable(had, now):
    """Whether a run may end well although the SEC gave no answer. Each failed run sends a mail, and the runs come every two hours: while
    the last file read is not older than two days one only leaves a warning, and after that those in four hours of each day fail."""
    age = (dt.datetime.strptime(now, "%Y-%m-%dT%H:%MZ") - dt.datetime.strptime(had, "%Y-%m-%dT%H:%MZ")).total_seconds() / 3600
    return age <= 48 or age % 24 >= 4


def fetch(again=False):
    """Read the SEC's bulk file when it is a new one. again: read it in any case (a trial, which fails when the SEC gives no answer)."""
    idx = OUT / "index.json"
    had = json.loads(idx.read_text(encoding="utf-8"))["read"] if idx.exists() else ""
    try:
        stamp = bulk_time()
        if stamp == had and not again:
            print("the SEC's bulk file is still the one of", stamp)
            return
        with tempfile.TemporaryDirectory() as t:
            stamp = download(BULK, Path(t) / "submissions.zip")
            run(Path(t) / "submissions.zip", stamp, *days_of(stamp))
    except NO_ANSWER as e:
        if again or not had or not bearable(had, dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")):
            raise
        print(f"::warning::no answer from the SEC ({e!r}). The page keeps its file of {had}; the next run tries again")


# ------------------------------------------------------------------ checks
RULES = {"shown_days": YEAR, "open_days": KEEP_OPEN, "report_age_days": REPORT_AGE, "notice_window_days": {k: list(v) for k, v in WINDOW.items()}, "items": ITEM}


def failed_kinds():
    """The registered rule: when the second test fails, the kinds with a mistake do not go on the page."""
    S, r = (json.loads((RD / f"test2_{x}.json").read_text(encoding="utf-8")) for x in ("sample", "results"))
    return set() if r["passed"] else {e["k"] for e in S["sample"] if e["id"] in r["wrong"]}


def check():
    """docs/e agrees with itself, with the preregistered constants, with the test and with the log's last word on every event."""
    bad = [f"{k} differs from the preregistration" for k, v in RULES.items() if PLAN.get("constants", {}).get(k) != v]
    if failed_kinds() != set(HELD):
        bad.append(f"the kinds left out are not those with a mistake in the second test: {sorted(failed_kinds())}")
    if (OUT / "index.json").exists():
        X = json.loads((OUT / "index.json").read_text(encoding="utf-8"))
        today, _ = days_of(X["read"])
        want, have = {v[1]: (k, v) for k, v in X["c"].items() if v[11] or v[12]}, {int(p.stem): p for p in (OUT / "c").glob("*.json")}
        bad += [f"c/{c}.json is missing or not in the index" for c in set(want) ^ set(have)]
        shown = {}
        for c in set(want) & set(have):
            f, (tk, row) = json.loads(have[c].read_text(encoding="utf-8")), want[c]
            ev, sec = f["ev"], f["sec"]
            shown[c] = (tk, ev)
            if (sum(e["st"] in ("open", "gone") for e in ev), len(ev), len(sec)) != (row[10], row[11], row[12]):
                bad.append(f"{tk}: the index and c/{c}.json count different events")
            if any(n not in UNJUDGED or d > today or k < 1 or form not in (REMOVAL if n == "25" else ("8-K", "8-K/A")) or not re.fullmatch(r"\d{18}/\S*", a) for n, d, a, k, form, *_ in sec):
                bad.append(f"{tk}: malformed unjudged filing")
            for e in ev:
                if e["k"] not in SHOWN or e["st"] not in ("open", "dated", "closed") or (e["st"] == "closed") > ("off" in e) or e["st"] in ("open", "dated") and "off" in e or not re.fullmatch(r"\d{18}/[^/\s]*", e["a"]):
                    bad.append(f"{tk}: malformed event {e['k']} {e['on']}")
                if any(not e["on"] <= d <= today or not re.fullmatch(r"\d{18}/[^/\s]*", a) for d, a in e.get("am", [])):
                    bad.append(f"{tk}: malformed amendment of {e['k']} {e['on']}")
                if max(e["on"], *(e.get(k, "") for k in ("off", "last", "x", "g"))) > today or len(e.get("q", "")) > ct.LIMIT + 2:
                    bad.append(f"{tk}: a date after the file's own day or a quote over the limit in {e['k']} {e['on']}")
        bad += [f"{k}: a small form letter goes with the company's own date, and only then" for k, v in X["c"].items() if v[4].islower() != (len(v) == 14) or len(v) == 14 and not v[13] < v[6]]
        gap = log_new(shown, log_rows(), today)
        if gap:
            bad.append(f"the log's last word differs from the page for {len(gap)} events, first {gap[0]}")
        print(f"docs/e: {len(X['c'])} companies, {len(X['f'])} foreign filers, {sum(v[11] > 0 for v in X['c'].values())} with events, {sum(v[12] > 0 for v in X['c'].values())} with unjudged filings, {sum(v[10] for v in X['c'].values())} open, filings through {X['asof']}")
    if bad:
        sys.exit("company events check failed:\n" + "\n".join(bad[:20]))
    print("company events check passed")


def guard(base):
    """The rows of log.csv at BASE are all still there, unchanged and in order (new rows only at the end)."""
    old = subprocess.run(["git", "show", f"{base}:{LOG.relative_to(ROOT)}"], cwd=ROOT, capture_output=True, text=True)
    if old.returncode:
        return print("company events log: not in the base commit yet")
    if not LOG.exists() or not LOG.read_text(encoding="utf-8").startswith(old.stdout):
        sys.exit("research/company/log.csv: rows that were already published changed or are gone")
    print("company events log: append-only")


def selftest():
    """The judging rules on made-up filings of one made-up company."""
    T, n = "2026-12-22", [0]

    def co(*rows, **more):
        rs = []
        for form, filed, *rest in rows:
            n[0] += 1
            per, items, num = (list(rest) + ["", "", ""][len(rest):])
            rs.append(Row(form, filed, per, items, f"0000000001-26-{n[0]:06d}", f"{filed}T{n[0] % 24:02d}", "a.htm", num or "001-1"))
        return {"cik": 1, "name": "X", "tickers": ["X"], "exchanges": ["NYSE"], "sic": "3571", "sicd": "", "fye": "1231", "cat": "Large accelerated filer", "type": "operating", "rows": rs, "amended": [], **more}
    acc = lambda c, k: c["rows"][k].acc
    one = lambda c, R=None, k=0: judge(c, R or {}, T)[k]
    say = lambda e, *f: tuple(e.get(x) for x in f)

    # late reports: closed by the report for the period named; by the period that fits when the typed one is a slip; open otherwise
    c = co(("NT 10-Q", "2026-05-08", "2026-03-31"), ("10-K", "2026-05-19", "2025-12-31"), ("10-Q", "2026-06-11", "2026-03-31"))
    assert say(one(c), "k", "st", "off", "by", "per") == ("late_10q", "closed", "2026-06-11", "10-Q", "2026-03-31")
    c = co(("NT 10-Q", "2026-12-04", "2026-12-04"), ("10-Q", "2026-12-09", "2026-10-25"))
    assert say(one(c), "st", "off", "per") == ("closed", "2026-12-09", "2026-10-25")
    c = co(("NT 10-K", "2026-03-31", "2025-12-31"), ("10-K", "2026-04-30", "2025-12-28"))
    assert say(one(c), "st", "off") == ("closed", "2026-04-30"), "a year end typed a few days off is the same report"
    c = co(("NT 10-Q", "2026-11-09", "2026-09-30"), ("NT 10-Q", "2026-11-12", "2026-09-30"), ("10-Q", "2026-11-20", "2026-06-30"))
    assert say(one(c), "st", "n") == ("open", 2) and len(judge(c, {}, T)) == 1
    c = co(("NT 10-K", "2025-04-01", "2024-12-31"))
    assert one(c)["st"] == "open" and not judge(c, {}, "2027-04-02"), "an open late report is shown for two years at most"
    c = co(("NT 10-K", "2025-04-01", "2024-12-31"), ("10-K", "2026-02-02", "2024-12-31"))
    assert one(c)["off"] == "2026-02-02" and not judge(c, {}, "2027-02-03"), "a closed one for 12 months after it closed"

    # do not rely: a later 10-K or a restating amendment ends it, an amendment that only adds Part III does not
    c = co(("8-K", "2026-02-25", "2026-02-20", "4.02"), ("10-K/A", "2026-04-30", "2025-12-31"), ("10-K", "2026-05-19", "2025-12-31"), ("8-K", "2026-11-03", "", "4.02,9.01"))
    R = {acc(c, 0): {"4.02": {"q": "a"}}, acc(c, 1): {"restates": False}, acc(c, 3): {"4.02": {"q": "b"}}}
    assert [say(e, "st", "on", "off") for e in judge(c, R, T)] == [("open", "2026-11-03", None), ("closed", "2026-02-25", "2026-05-19")]
    R[acc(c, 1)] = {"restates": True}
    assert one(c, R, 1)["off"] == "2026-04-30"
    R[acc(c, 3)] = {"4.02": None}
    assert len(judge(c, R, T)) == 1, "an item number that is only on the cover is not shown"

    # the corrected report can come a few days before the notice; not one filed before the company's decision
    c = co(("10-Q/A", "2026-09-06", "2026-03-31"), ("8-K", "2026-09-08", "2026-09-05", "4.02"))
    R = {acc(c, 1): {"4.02": {"q": "a"}}}
    assert [r.filed for r, _ in need(c, R, T)] == ["2026-09-06"] and one(c, R)["st"] == "open"
    R[acc(c, 0)] = {"restates": True}
    assert say(one(c, R), "st", "off", "by") == ("closed", "2026-09-08", "10-Q/A")
    c["rows"][1] = c["rows"][1]._replace(period="2026-09-07")
    assert one(c, R)["st"] == "open"

    # auditor: until the next annual report
    c = co(("8-K", "2026-01-15", "", "4.01"), ("8-K", "2026-02-01", "", "4.01"), ("10-K", "2026-03-10", "2025-12-31"))
    assert say(one(c), "st", "n", "off") == ("closed", 2, "2026-03-10")

    # exchange notices
    w = lambda *whys, **m: {"3.01": {"warn": [[y.strip("!"), "!" in y, y] for y in whys], **m}}
    c = co(("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-05-01", "", "8.01"), ("8-K", "2026-06-01", "", "8.01"), ("8-K", "2026-09-01", "", "3.01"))
    R = {acc(c, 0): w("price"), acc(c, 1): {"cures": [["2026-04-29", "size", ""]]}, acc(c, 2): {"cures": [["2026-05-29", "price", ""]]}, acc(c, 3): w("price!")}
    assert [say(e, "st", "on", "off", "x") for e in judge(c, R, T)] == [("open", "2026-09-01", None, "2026-09-01"), ("closed", "2026-03-02", "2026-05-29", None)]
    assert one({**c, "exchanges": ["OTC"]}, R)["st"] == "gone"
    R[acc(c, 2)] = {"cures": [["2026-02-01", "any", ""]]}
    assert say(one(c, R), "n", "on", "last", "x") == (2, "2026-03-02", "2026-09-01", "2026-09-01"), "a statement about an earlier matter closes nothing"
    # a letter that no filing told under item 3.01 before starts a matter where it is first retold, unless it is older than a year
    c = co(("8-K", "2026-06-13", "", "3.01"))
    R = lambda day: {acc(c, 0): w("size", back=[["price", False, day, "told"]])}
    assert sorted(say(e, "r", "st", "on", "q") for e in judge(c, R("2026-05-13"), T)) == [("price", "open", "2026-06-13", "told"), ("size", "open", "2026-06-13", "size")]
    assert [e["r"] for e in judge(c, R("2025-05-13"), T)] == ["size"]
    # unpaid fees and voting rights are matters of their own; a letter that names no rule is a step of the one already open
    c = co(("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-04-01", "", "3.01"), ("8-K", "2026-05-01", "", "8.01"), ("8-K", "2026-06-01", "", "8.01"))
    R = {acc(c, 0): w("price"), acc(c, 1): w("other", own=True), acc(c, 2): {"cures": [["2026-05-01", "price", ""]]}, acc(c, 3): {"cures": [["2026-06-01", "other", ""]]}}
    assert {say(e, "r", "n", "off", "own") for e in judge(c, R, T)} == {("price", 1, "2026-05-01", None), ("other", 1, "2026-06-01", None)}
    assert say(one(c, {**R, acc(c, 1): w("other")}), "r", "n", "off") == ("price", 2, "2026-05-01")
    # the closing day: the one the company gives; without an exact day after the notice, the day of the filing that says so
    c = co(("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-05-01", "", "8.01"), ("10-Q", "2026-08-10", "2026-06-30"))
    ends = lambda day, n: say(one(c, {acc(c, 0): w("price"), acc(c, n): {"cures": [[day, "price", ""]]}}), "st", "off", "by")
    assert ends("2026-04-28", 1) == ("closed", "2026-04-28", "8-K") and ends("2026-04", 1) == ("closed", "2026-05-01", "8-K") and ends(None, 1) == ("closed", "2026-05-01", "8-K")
    assert ends("2026-02-27", 1) == ("closed", "2026-05-01", "8-K") and ends("2026-07", 2) == ("closed", "2026-08-10", "10-Q")
    assert ends(None, 2)[0] == ends("2025-12", 2)[0] == ends("2026-01-05", 1)[0] == "open", "a quarterly report without a day may be telling history"
    c = co(("NT 10-K", "2026-02-26", "2025-12-31"), ("8-K", "2026-04-21", "", "3.01"), ("10-Q", "2026-05-11", "2026-03-31"), ("10-K", "2026-05-19", "2025-12-31"), ("8-K", "2026-06-05", "", "3.01"), ("8-K", "2026-07-01", "", "3.01"))
    R = {acc(c, 1): w("late"), acc(c, 4): w("board"), acc(c, 5): {"3.01": {"leave": True, "q": ""}}}
    got = {(e["k"], e.get("r")): say(e, "st", "off", "by") for e in judge(c, R, T)}
    assert got == {("late_10k", None): ("closed", "2026-05-19", "10-K"), ("listing", "late"): ("closed", "2026-05-19", "10-K"), ("listing", "board"): ("dated", None, None), ("listing", "leave"): ("dated", None, None)}
    # the exchange's warning about a missing report goes on while the next one is overdue too, with or without a late notice for it
    c = co(("NT 10-K", "2026-04-01", "2025-12-31"), ("8-K", "2026-04-24", "", "3.01"), ("10-K", "2026-06-11", "2025-12-31"), ("8-K", "2026-06-16", "", "3.01"), ("10-Q", "2026-07-08", "2026-03-31"), ("8-K", "2026-07-10", "", "8.01"))
    R = {acc(c, 1): w("late"), acc(c, 3): w("late"), acc(c, 5): {"cures": [["2026-07-09", "late", ""]]}}
    assert [say(e, "on", "n", "last", "off", "by") for e in judge(c, R, T) if e["k"] == "listing"] == [("2026-04-24", 2, "2026-06-16", "2026-07-08", "10-Q")]
    assert say(judge(c, R, "2026-07-01")[0], "k", "st") == ("listing", "open")
    # a letter of the very day of the first notice ends nothing (a slip in the later report); one of the day of a later filing does
    c = co(("8-K", "2026-04-07", "2026-04-02", "3.01"), ("8-K", "2026-06-17", "2026-06-17", "3.01"), ("8-K", "2026-06-22", "2026-06-17", "8.01"))
    R = lambda day: {acc(c, 0): w("size"), acc(c, 1): w("size"), acc(c, 2): {"cures": [[day, "size", ""]]}}
    assert say(one(c, R("2026-06-17")), "st", "off") == ("closed", "2026-06-17") and one(c, {k: v for k, v in R("2026-04-02").items() if k != acc(c, 1)})["st"] == "open"
    # a notice about the board is a dated fact, until the exchange decides to remove the shares: then it is open until that is over
    c = co(("8-K", "2026-01-07", "", "3.01"), ("8-K", "2026-06-25", "", "3.01"), ("8-K", "2026-09-04", "", "8.01"))
    R = {acc(c, 0): w("board"), acc(c, 1): w("board!"), acc(c, 2): {"cures": [["2026-09-02", "board", ""]]}}
    assert [say(judge(c, R, day)[0], "st", "x", "off") for day in ("2026-06-01", "2026-07-01", T)] == [("dated", None, None), ("open", "2026-06-25", None), ("closed", "2026-06-25", "2026-09-02")]

    c = co(("NT 10-K", "2026-03-31", "2025-12-31"), ("8-K", "2026-04-22", "", "3.01"), ("NT 10-Q", "2026-05-15", "2026-03-31"), ("8-K", "2026-05-22", "", "3.01"), ("10-K", "2026-06-04", "2025-12-31"), ("8-K", "2026-06-12", "", "3.01"), ("10-Q", "2026-07-31", "2026-03-31"))
    R = {acc(c, 1): w("late"), acc(c, 3): w("late"), acc(c, 5): {**w("size"), "cures": [["2026-06-10", "late", ""]]}}
    assert ("late", 2, "2026-07-31") in [say(e, "r", "n", "off") for e in judge(c, R, T)], "a statement about one of two missing reports is not the end"
    # a report that fell behind while the first was still missing keeps the warning open, notice or not, unless the exchange says that it is over
    c = co(("NT 10-K", "2026-03-31", "2025-12-31"), ("8-K", "2026-04-22", "", "3.01"), ("NT 10-Q", "2026-05-15", "2026-03-31"), ("10-K", "2026-06-04", "2025-12-31"), ("8-K", "2026-06-12", "", "8.01"), ("10-Q", "2026-07-31", "2026-03-31"))
    late = lambda R: next(say(e, "st", "off", "by") for e in judge(c, R, T) if e["k"] == "listing")
    assert late({acc(c, 1): w("late")}) == ("closed", "2026-07-31", "10-Q")
    assert late({acc(c, 1): w("late"), acc(c, 4): {"cures": [["2026-06-10", "late", ""]]}}) == ("closed", "2026-06-10", "8-K")
    c = co(("8-K", "2026-09-22", "", "3.01"))
    R = {acc(c, 0): {**w("size"), "cures": [["2026-09-16", "any", ""]]}}
    assert one(c, R)["st"] == "open", "a notice that also reports the end of another matter does not close itself"
    # "all listing standards are met" ends no rule for which a later report still counts time, unless a new notice came in between
    c = co(("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-05-01", "", "8.01"), ("10-Q", "2026-05-12", "2026-03-31"), ("8-K", "2026-08-01", "", "3.01"), ("10-Q", "2026-08-10", "2026-06-30"))
    R = {acc(c, 0): w("size"), acc(c, 1): {"cures": [["2026-05-01", "any", ""]]}, acc(c, 3): {"3.01": {}}}
    assert say(one(c, R), "st", "off", "all") == ("closed", "2026-05-01", None) and [r.form for r, _ in need(c, R, T)] == ["10-Q", "10-Q"]
    assert one(c, {**R, acc(c, 2): {"runs": ["price"]}})["st"] == "closed" and one(c, {**R, acc(c, 2): {"runs": ["size"]}})["st"] == "open"
    assert one(c, {**R, acc(c, 1): {"cures": [["2026-05-01", "size", ""]]}, acc(c, 2): {"runs": ["size"]}})["st"] == "closed", "the rule itself is named"
    assert [(e["on"], e["st"]) for e in judge(c, {**R, acc(c, 2): {}, acc(c, 3): w("size"), acc(c, 4): {"runs": ["size"]}}, T)] == [("2026-08-01", "open"), ("2026-03-02", "closed")]
    # a warning that began more than a year ago keeps its first day
    c = co(("8-K", "2025-09-09", "", "3.01"), ("8-K", "2026-03-08", "", "3.01"), ("8-K", "2026-09-06", "", "3.01"))
    assert len(need(c, {}, T)) == 3 and say(one(c, {acc(c, 0): w("price"), acc(c, 1): w("price"), acc(c, 2): w("price!")}), "on", "n", "x") == ("2025-09-09", 3, "2026-09-06")
    # Form 25 ends the listing when it names the shares, whatever the SEC's list of exchanges still says; a report filed later changes nothing
    c = co(("NT 10-K", "2026-03-31", "2025-12-31"), ("8-K", "2026-04-22", "", "3.01"), ("10-Q", "2026-05-11", "2026-03-31"), ("25-NSE", "2026-06-01", ""), ("10-Q", "2026-08-10", "2026-06-30"), ("25-NSE", "2026-10-01", ""), ("10-K", "2026-11-02", "2025-12-31"))
    R = {acc(c, 1): w("late!"), acc(c, 3): {"shares": False}}
    assert [r.form for r, _ in need(c, {acc(c, 0): {}, **R}, T)] == ["25-NSE"] and [e["st"] for e in judge(c, R, T)] == ["closed", "closed"]
    R[acc(c, 5)] = {"shares": True}
    assert say(one(c, R), "k", "st", "off", "by") == ("listing", "gone", "2026-10-01", "25-NSE")
    c = co(("8-K", "2026-07-01", "", "3.01"), ("25", "2026-07-31", ""))
    R = {acc(c, 0): {"3.01": {"leave": True, "q": "q"}}}
    assert say(one(c, R), "st", "off") == ("dated", None) and [r.form for r, _ in need(c, R, T)] == ["25"]
    R[acc(c, 1)] = {"shares": True}
    assert say(one(c, R), "r", "st", "off", "by") == ("leave", "gone", "2026-07-31", "25"), "its own decision to leave ends with Form 25"
    # its own move to another US exchange, or new shares listed after a bankruptcy: the Form 25 ends the old warning, not the trading
    c = co(("8-K", "2026-04-22", "", "3.01"), ("8-K", "2026-10-10", "", "3.01"), ("25-NSE", "2026-10-20", ""))
    R = {acc(c, 0): w("size"), acc(c, 1): {"3.01": {"move": True}}, acc(c, 2): {"shares": True}}
    assert say(one(c, R), "st", "off", "by", "mv") == ("closed", "2026-10-20", "Form 25", True)
    assert say(one(c, {**R, acc(c, 1): {"3.01": {}}}), "st", "mv") == ("gone", None)
    c = co(("8-K", "2026-04-22", "", "3.01"), ("10-Q", "2026-08-05", "2026-06-30"), ("8-K", "2026-10-10", "", "3.01"), ("25", "2026-10-20", ""))
    R = {acc(c, 0): w("price"), acc(c, 2): {"3.01": {"move": True}}, acc(c, 3): {"shares": True}}
    assert [r.form for r, _ in need(c, R, T)] == ["10-Q"], "a report before the move may tell of an earlier end"
    R[acc(c, 1)] = {"cures": [["2026-06-08", "price", "s"]]}
    assert say(one(c, R), "st", "off", "by", "mv") == ("closed", "2026-06-08", "10-Q", None)
    c = co(("8-K", "2026-04-22", "", "3.01"), ("25-NSE", "2026-05-20", ""))
    R = {acc(c, 0): w("other!"), acc(c, 1): {"shares": True}}
    assert say(one(c, R), "st", "mv") == ("closed", True) and one({**c, "exchanges": ["OTC", "NYSE"]}, R)["st"] == "gone", "its notes may still be on an exchange"
    # the form can be a few days older than the first filing about the decision, but not older than a mere warning
    c = co(("25-NSE", "2026-04-20", ""), ("8-K", "2026-04-23", "", "3.01"))
    R = lambda why: {acc(c, 0): {"shares": True}, acc(c, 1): w(why)}
    otc = {**c, "exchanges": []}
    assert say(one(otc, R("size!")), "st", "off", "by") == ("gone", "2026-04-23", "25-NSE") and one(otc, R("size"))["st"] == "open"
    # a new listing ends the older matters: after a blank-check company's merger or a decision to remove the shares, not after a mere warning
    c = co(("8-K", "2026-03-02", "", "3.01"), ("25-NSE", "2026-04-01", ""), ("8-K", "2026-06-05", "", "2.01,5.06"), ("8-K", "2026-10-10", "", "3.01"))
    R = lambda why, news=False: {acc(c, 0): w(why), acc(c, 1): {"shares": False}, acc(c, 2): {"listed": ["2026-06-02", news, "s"]}, acc(c, 3): w("size")}
    assert [say(e, "on", "st", "off", "by", "mv") for e in judge(c, R("size"), T)] == [("2026-10-10", "open", None, None, None), ("2026-03-02", "closed", "2026-06-02", "8-K", True)]
    c["rows"][2] = c["rows"][2]._replace(items="8.01")
    assert [e["n"] for e in judge(c, R("size", True), T)] == [2] and [e["st"] for e in judge(c, R("size!"), T)] == ["open"]
    assert [say(e, "on", "st", "off") for e in judge(c, R("size!", True), T)] == [("2026-10-10", "open", None), ("2026-03-02", "closed", "2026-06-02")]
    assert say(one(c, {**R("price!", True), acc(c, 1): {"shares": True}, acc(c, 3): {}}), "st", "off", "mv") == ("closed", "2026-06-02", True), "also after its Form 25"
    # a report that was filed without a valid audit or review: the corrected one ends the warning, not the next quarter's
    c = co(("8-K", "2026-05-21", "", "3.01"), ("10-Q", "2026-08-12", "2026-06-30"), ("10-K/A", "2026-09-04", "2025-12-31"))
    assert [say(one(c, {acc(c, 0): {"3.01": {**w("late")["3.01"], **more}}}), "off", "by") for more in ({"redo": True}, {})] == [("2026-09-04", "10-K/A"), ("2026-08-12", "10-Q")]
    c = co(("8-K", "2026-01-12", "", "3.01"), ("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-06-05", "", "8.01"))
    R = lambda day, why: {acc(c, 0): w("price"), acc(c, 1): w(why), acc(c, 2): {"listed": [day, True, "s"]}}
    assert {(e["r"], e["st"], e.get("off")) for e in judge(c, R("2026-06-02", "size!"), T)} == {("price", "closed", "2026-06-02"), ("size", "closed", "2026-06-02")}
    assert {e["st"] for e in judge(c, R("2026-06-02", "size"), T)} == {e["st"] for e in judge(c, R("2026-03-01", "size!"), T)} == {"open"}, "a listing before the decision ends nothing"
    # the item 3.01 of a filing about a merger or a sale: a notice about a listing rule counts, the end of the old listing does not
    c = co(("8-K", "2026-03-02", "", "2.01,3.01"))
    assert say(one(c, {acc(c, 0): w("price")}), "r", "st") == ("price", "open") and not judge(c, {acc(c, 0): w("other!")}, T) and not judge(c, {acc(c, 0): {"3.01": {"leave": True, "q": ""}}}, T)
    # the conditions of the panel's decision are met: all that was before it is over
    c = co(("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-04-10", "", "3.01"), ("10-Q", "2026-08-10", "2026-06-30"))
    R = {acc(c, 0): w("price"), acc(c, 1): w("other!", own=True), acc(c, 2): {"cures": [["2026-07-29", "price", "s"], ["2026-07-29", "panel", "s"]]}}
    assert {say(e, "r", "st", "off") for e in judge(c, R, T)} == {("price", "closed", "2026-07-29"), ("other", "closed", "2026-07-29")}
    assert one(c, {**R, acc(c, 1): w("other", own=True)})["st"] == "open"
    # a decision about a new shortfall (a letter that gives no time to recover) is a matter of its own; so is a new count of 30 days long after the 180 days
    c = co(("8-K", "2026-01-05", "", "3.01"), ("8-K", "2026-07-22", "2026-07-20", "3.01"))
    on = lambda R: [e["on"] for e in judge(c, R, T, past=True)]
    news = lambda key, day: {acc(c, 0): w("price"), acc(c, 1): {"3.01": {**w("price!")["3.01"], key: {"price": day}}}}
    assert on(news("new", "2026-07-20")) == on(news("again", "2026-07-20")) == ["2026-07-22", "2026-01-05"] and on(news("none", "")) == ["2026-01-05"]
    c["rows"][1] = c["rows"][1]._replace(filed="2026-04-03")
    assert on(news("again", "2026-04-02")) == ["2026-01-05"], "the 180 days are not over"
    # twice 180 days and the days for the letter: a decision still belongs to the older notice, a mere warning does not
    c = co(("8-K", "2025-06-09", "2025-06-05", "3.01"), ("8-K", "2026-06-12", "", "3.01"))
    assert [e["on"] for e in judge(c, {acc(c, 0): w("price"), acc(c, 1): w("price!")}, T)] == ["2025-06-09"] and [e["on"] for e in judge(c, {acc(c, 0): w("price"), acc(c, 1): w("price")}, T)][0] == "2026-06-12"
    # two board matters: a notice more than 60 days later, or after the older one was told as over; a missed vote does not end with a missed meeting
    c = co(("8-K", "2026-01-12", "", "3.01"), ("8-K", "2026-02-20", "", "8.01"), ("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-07-06", "", "3.01"))
    b = lambda day: {"3.01": {**w("board")["3.01"], "new": {"board": day}}}
    R = {acc(c, 0): b("2026-01-08"), acc(c, 2): b("2026-02-27"), acc(c, 3): b("2026-07-02")}
    assert [say(e, "on", "n") for e in judge(c, R, T)] == [("2026-07-06", 1), ("2026-01-12", 2)]
    assert [say(e, "on", "n") for e in judge(c, {**R, acc(c, 1): {"cures": [["2026-02-19", "board", "s"]]}}, T)] == [("2026-07-06", 1), ("2026-03-02", 1), ("2026-01-12", 1)]
    c = co(("8-K", "2026-01-12", "", "3.01"), ("8-K", "2026-05-20", "", "8.01"))
    R = lambda q, x: {acc(c, 0): {"3.01": {"warn": [["board", True, q]]}}, acc(c, 1): {"cures": [["2026-05-19", "board", x]]}}
    assert one(c, R("Rule 5620(a), no annual meeting", "complies with Rule 5635(d)"))["st"] == "open" and one(c, R("Rule 5635(d)", "complies with Rule 5635(d)"))["st"] == one(c, R("Rule 5620(a)", "held its annual meeting"))["st"] == "closed"
    # a Form 25 long before the last notice took only an older class of shares off the list; a notice long after one opens a new matter
    c = co(("8-K", "2026-01-12", "", "3.01"), ("25-NSE", "2026-02-02", ""), ("8-K", "2026-06-20", "", "3.01"))
    R = {acc(c, 0): w("price"), acc(c, 1): {"shares": True}, acc(c, 2): w("price")}
    assert [say(e, "on", "n", "st") for e in judge(c, R, T)] == [("2026-01-12", 2, "open")]
    R[acc(c, 2)] = {"3.01": {**w("price")["3.01"], "new": {"price": "2026-06-18"}}}
    assert [say(e, "on", "st", "off") for e in judge(c, R, T)] == [("2026-06-20", "open", None), ("2026-01-12", "gone", "2026-02-02")]
    # the panel's word, or a decision, told under another item or in a quarterly report: not one from before the decision, not the same one told again
    c = co(("8-K", "2026-03-02", "2026-02-27", "3.01"), ("8-K", "2026-05-01", "", "8.01"), ("10-Q", "2026-05-12", "2026-03-31"), ("10-Q", "2026-08-10", "2026-06-30"))
    told = lambda k, *v: {acc(c, k): {"word": [list(v)]}}
    fate = lambda why, *more: say(one(c, {acc(c, 0): w(why), **{a: v for m in more for a, v in m.items()}}), "x", "g")
    assert fate("price!", told(1, "2026-04-29", True, [], "q")) == (None, "2026-05-01") and fate("price!", told(1, "2026-02-01", True, [], "q")) == ("2026-03-02", None)
    assert fate("price", told(1, "2026-04-29", True, [], "q")) == (None, None) and fate("price", told(1, "2026-04-29", True, ["price"], "q")) == (None, "2026-05-01"), "of a matter not decided it must name the rule"
    assert fate("price!", told(1, "2026-04-29", True, [], "q"), told(2, "2026-04-29", True, [], "q")) == (None, "2026-05-01")
    assert fate("price", told(2, "2026-05-06", False, ["price"], "q")) == ("2026-05-12", None) and fate("price", told(2, "2026-05-06", False, ["size"], "q")) == (None, None)
    assert fate("price!", told(1, "2026-04-29", True, [], "q"), told(3, "2026-07-20", False, ["price"], "q")) == ("2026-08-10", None)
    # one filing, two rules; a panel that lets the company stay lifts the decision, a later decision counts again
    c = co(("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-04-01", "", "3.01"), ("8-K", "2026-06-01", "", "3.01"), ("8-K", "2026-09-01", "", "3.01"), ("8-K", "2026-10-01", "", "3.01"))
    show = lambda R: [say(e, "r", "n", "on", "x", "g", "q") for e in judge(c, R, T)]
    R = {acc(c, 0): w("price"), acc(c, 1): w("price!", "size")}
    assert show(R) == [("price", 2, "2026-03-02", "2026-04-01", None, "price!"), ("size", 1, "2026-04-01", None, None, "size")]
    R[acc(c, 2)] = w("size", stay=True)
    assert show(R) == [("size", 2, "2026-04-01", None, "2026-06-01", "size"), ("price", 2, "2026-03-02", None, "2026-06-01", "size")]
    R[acc(c, 3)] = w("price!")
    assert show(R)[0] == ("price", 3, "2026-03-02", "2026-09-01", None, "price!") and show(R)[1][3:5] == (None, "2026-06-01")
    # the panel's word told together with a newer notice lifts only what was decided before its day
    R = {acc(c, 0): w("price!"), acc(c, 1): w("size"), acc(c, 2): {"3.01": {**w("size")["3.01"], "lift": "2026-05-20", "q": "p"}}}
    assert show(R) == [("size", 2, "2026-04-01", None, None, "size"), ("price", 1, "2026-03-02", None, "2026-06-01", "p")]
    R[acc(c, 2)] = {"3.01": {**w("price!")["3.01"], "lift": "2026-05-20", "q": "p"}}
    assert show(R)[0] == ("price", 2, "2026-03-02", "2026-06-01", None, "price!"), "decided anew after the panel's word"
    R[acc(c, 2)] = {"3.01": {**w("size")["3.01"], "lift": "2026-02-20", "q": "p"}}
    assert show(R)[1] == ("price", 1, "2026-03-02", "2026-03-02", None, "price!")
    # the panel's word alone, with no rule named: about the decided matters, else about whatever is open
    R = {acc(c, 0): w("price"), acc(c, 1): w("size!"), acc(c, 2): {"3.01": {"stay": True, "q": "p"}}}
    assert show(R) == [("size", 2, "2026-04-01", None, "2026-06-01", "p"), ("price", 1, "2026-03-02", None, None, "price")]
    R[acc(c, 1)] = {"3.01": {}}
    assert show(R) == [("price", 2, "2026-03-02", None, "2026-06-01", "p")]
    # a first notice starts a matter of its own: the older one had ended without a filing that says so
    R = {acc(c, 0): w("price"), acc(c, 1): w("price"), acc(c, 2): {"3.01": {**w("price")["3.01"], "new": {"price": "2026-05-28"}}}, acc(c, 3): w("price!")}
    assert [e[:4] for e in show(R)] == [("price", 2, "2026-06-01", "2026-09-01")], show(R)
    assert [(e["on"], e["st"]) for e in judge(c, R, T, past=True)] == [("2026-06-01", "open"), ("2026-03-02", "past")]
    R[acc(c, 2)]["cures"] = [["2026-05-04", "price", ""]]
    assert [e[2] for e in show(R)] == ["2026-06-01", "2026-03-02"], "its end is told after all: both are shown"
    del R[acc(c, 2)]["cures"]
    R[acc(c, 2)]["3.01"]["new"] = {"price": "2026-04-15"}
    assert show(R)[0][:3] == ("price", 4, "2026-03-02"), "a letter told long after its day starts nothing"
    # a filing that names no rule belongs to the matter that is open; a first decision without a rule is a matter of its own
    R = {acc(c, 0): w("price"), acc(c, 1): w("other")}
    assert show(R) == [("price", 2, "2026-03-02", None, None, "price")]
    R[acc(c, 2)] = w("other!")
    assert [e[:4] for e in show(R)] == [("other", 1, "2026-06-01", "2026-06-01"), ("price", 2, "2026-03-02", None)]
    R[acc(c, 3)] = w("other!")
    assert [e[:4] for e in show(R)] == [("other", 2, "2026-06-01", "2026-06-01"), ("price", 2, "2026-03-02", None)]
    R[acc(c, 4)] = w("other", stay=True)
    assert [(e[0], e[4]) for e in show(R)] == [("other", "2026-10-01"), ("price", None)]

    # dated facts: one line per kind, the heavier one when a filing carries two
    c = co(("8-K", "2026-04-07", "", "2.05,2.06"), ("8-K", "2026-08-01", "", "2.05"), ("8-K", "2026-09-01", "", "1.03,2.04"), ("8-K", "2026-10-01", "", "2.04"))
    R = {acc(c, 0): {"2.05": {"q": "a"}, "2.06": {"q": "b"}}, acc(c, 1): {"2.05": {"q": "c"}}, acc(c, 2): {"1.03": {"q": "d"}, "2.04": {"debt": "default"}}, acc(c, 3): {"2.04": {"debt": "own"}}}
    assert [say(e, "k", "on", "n", "first") for e in judge(c, R, T)] == [("bankruptcy", "2026-09-01", 1, None), ("restructuring", "2026-08-01", 2, "2026-04-07")]

    c = co(("8-K", "2025-11-28", "", "1.03"), ("8-K", "2026-02-02", "", "1.03,2.05"), ("8-K", "2026-11-17", "", "1.03"))
    R = {acc(c, k): {"1.03": {"q": q}, "2.05": {"q": q}} for k, q in enumerate("abc")}
    assert [say(e, "k", "on", "n", "last", "q", "lq") for e in judge(c, R, T)] == [("bankruptcy", "2025-11-28", 3, "2026-11-17", "a", "c"), ("restructuring", "2026-11-17", 2, None, "c", None)], "a bankruptcy is dated by its first filing"

    # amended 8-Ks: named by day and link beside the event they amend, never judged
    c, R = co(("8-K", "2026-03-02", "", "4.01"), ("10-K", "2026-03-20", "2025-12-31"), ("8-K", "2026-05-01", "", "2.05"), ("8-K", "2026-06-01", "", "4.01")), {}
    R = {acc(c, 0): {"4.01": {"q": "a"}}, acc(c, 2): {"2.05": {"q": "b"}}, acc(c, 3): {"4.01": {"q": "c"}}}
    c["amended"] = co(*(("8-K/A", f, "", i) for f, i in (("2026-03-09", "4.01,9.01"), ("2026-04-01", "2.05"), ("2026-06-08", "2.05,4.01"), ("2026-12-23", "2.05"))))["rows"]
    assert [(e["k"], e["on"], [d for d, _ in e.get("am", [])]) for e in with_amendments(judge(c, R, T), c, T)] == [
        ("auditor", "2026-06-01", ["2026-06-08"]), ("restructuring", "2026-05-01", ["2026-06-08"]), ("auditor", "2026-03-02", ["2026-03-09"])]

    # an outage of the SEC: quiet for two days, then in four hours of each day a run fails
    assert [bearable("2026-12-23T06:11Z", t) for t in ("2026-12-23T08:41Z", "2026-12-25T06:11Z", "2026-12-25T06:41Z", "2026-12-25T08:41Z", "2026-12-25T10:41Z", "2026-12-26T04:41Z", "2026-12-26T06:41Z")] \
        == [True, True, False, False, True, True, False]

    # what is read next, and that reading ends
    c = co(("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-05-01", "", "8.01"), ("10-Q", "2026-05-08", "2026-03-31"), ("8-K", "2026-06-01", "", "5.01"))
    R, seen = {}, []
    for got in ({**w("price")}, {}, {}, {"cures": []}):
        todo = need(c, R, T)
        seen.append([r.filed for r, _ in todo])
        R.update({r.acc: got for r, _ in todo})
    assert seen == [["2026-03-02"], ["2026-05-01", "2026-06-01"], ["2026-05-08"], []], seen

    # the kinds that failed the test: no filing is read for them alone, one that is read anyway is read in full, and none is shown
    c = co(("8-K", "2024-12-30", "", "3.01,2.05"), ("8-K", "2026-03-02", "", "3.01"), ("8-K", "2026-04-01", "", "4.02,4.01"), ("10-Q/A", "2026-04-20", "2025-12-31"), ("8-K", "2026-05-01", "", "2.04,1.03"))
    assert [(r.filed, i) for r, i in need(c, {}, T, held=HELD)] == [("2026-04-01", ["4.02", "4.01"]), ("2026-05-01", ["2.04", "1.03"])] and len(need(c, {}, T)) == 4
    R = {acc(c, 2): {"4.02": {"q": "a"}, "4.01": {"q": "b"}}, acc(c, 4): {"2.04": {"debt": "default"}, "1.03": {"q": "c"}}}
    assert need(c, R, T, held=HELD) == [] and [e["k"] for e in judge(c, R, T) if e["k"] in SHOWN] == ["auditor", "bankruptcy"]
    assert len(SHOWN) == 7 and not set(SHOWN) & set(HELD)

    # due dates and the next report
    assert due_date("10-K", "2025-12-31", "Large accelerated filer") == "2026-03-02" and due_date("10-Q", "2026-09-30", "Non-accelerated filer") == "2026-11-16"
    assert due_date("10-Q", "2026-09-30", "Accelerated filer") == "2026-11-09" and workday(o("2026-07-03")) == "2026-07-06" and workday(o("2027-12-31")) == "2028-01-03"
    assert year_on("2023-02-28") == "2024-02-29" and year_on("2025-12-31") == "2026-12-31" and year_on("2025-09-27") == "2026-09-26"
    c = co(("10-Q", "2025-11-05", "2025-09-30"), ("10-K", "2026-02-20", "2025-12-31"), ("10-Q", "2026-05-05", "2026-03-31"), ("10-Q", "2026-08-05", "2026-06-30"), ("10-Q", "2026-11-05", "2026-09-30"))
    assert next_report(c, T) == {"form": "10-K", "per": "2026-12-31", "due": "2027-03-01"} and next_report(c, "2026-03-01") == {"form": "10-Q", "per": "2026-03-31", "due": "2026-05-11"}
    assert next_report(co(("10-Q", "2026-11-05", "2026-09-27")), T) is None and next_report(co(("10-K", "2026-02-20", "2025-12-31"), fye="0630"), T)["form"] == "10-Q"
    assert with_extension({"k": "late_10q", "st": "open", "per": "2026-09-30"}, c)["ext"] == "2026-11-16"

    # the next report on the page: due, overdue without a notice, explained by an open late report, or ended by Form 15
    up = lambda c: (lambda x: [x[0]] + [iso(v + BASE) if v else 0 for v in x[1:]])(upcoming(c, judge(c, {}, T), T, "2026-12-21"))
    assert up(c) == ["K", "2026-12-31", "2027-03-01"]
    year = [("10-Q", "2025-08-05", "2025-06-30"), ("10-Q", "2025-11-05", "2025-09-30"), ("10-K", "2026-02-20", "2025-12-31"), ("10-Q", "2026-05-05", "2026-03-31"), ("10-Q", "2026-08-05", "2026-06-30")]
    assert up(co(*year)) == ["Q", "2026-09-30", "2026-11-16"] and up(co(*year, ("NT 10-Q", "2026-11-10", "2026-09-30"))) == ["", 0, 0]
    assert up(co(*year, ("15-12G", "2026-10-02", ""))) == ["X", 0, "2026-10-02"] and up(co(("15-15D", "2025-09-01", ""), *year))[0] == "Q"

    on = lambda c, day: (lambda x: [x[0]] + [iso(v + BASE) if v else 0 for v in x[1:]])(upcoming(c, judge(c, {}, day), day, iso(o(day) - 1)))
    assert on(co(*year, ("NT 10-Q", "2026-11-10", "2026-09-30")), "2026-11-12") == ["", 0, 0], "the open late report says it already"
    assert on(co(*year, ("15-12G", "2026-10-02", "")), "2026-11-12") == ["X", 0, "2026-10-02"]
    assert on(co(*year), "2026-11-10") == ["Q", "2026-09-30", "2026-11-09"] and on(co(*year), "2026-11-12") == ["q", "2026-09-30", "2026-11-16", "2026-11-09"], "the group with more time first"
    assert on(co(*year), "2026-11-18") == ["Q", "2026-09-30", "2026-11-16"], "then overdue"
    assert on(co(*year, ("6-K", "2026-10-02", "")), "2026-11-18") == ["", 0, 0], "a company that became a foreign filer owes no 10-Q"
    assert on(co(*year, ("10-KT", "2026-10-30", "2026-08-31")), "2026-11-18") == ["", 0, 0], "nor one that changed its fiscal year and filed a transition report"
    assert on(co(*year, ("10-Q/A", "2026-11-12", "2026-09-30")), "2026-11-18") == ["", 0, 0], "an amended report proves the first one"

    # a broken download goes on where it stopped, one that ends early too, and a file replaced in the meantime is read from the start
    old, new, asked, real = b"the first file of the night", b"the file that took its place", [], urllib.request.urlopen

    class Answer(io.BytesIO):
        def __init__(self, req, timeout):
            body, tag = (old, "Wed, 23 Dec 2026 06:11:43 GMT") if len(asked) < 3 else (new, "Thu, 24 Dec 2026 06:07:00 GMT")
            at = int(req.headers["Range"][6:-1]) if req.headers.get("If-range") == tag else 0
            asked.append(at)
            super().__init__(body[at:])
            self.status, self.headers = 206 if at else 200, {"Content-Length": str(len(body) - at), "Last-Modified": tag}

        def read(self, n):
            if len(asked) < 4 and self.tell():
                if len(asked) == 2:
                    return b""
                raise BrokenPipeError(32, "Broken pipe")
            return super().read(5 if len(asked) < 4 else n)
    with tempfile.TemporaryDirectory() as t:
        try:
            urllib.request.urlopen = Answer
            with contextlib.redirect_stdout(io.StringIO()):
                assert download("https://example.invalid", Path(t) / "x", wait=0) == "2026-12-24T06:07Z" and asked == [0, 5, 10, 0], asked
                assert (Path(t) / "x").read_bytes() == new
                try:
                    del asked[:]
                    download("https://example.invalid", Path(t) / "x", tries=2, wait=0)
                    raise AssertionError("two broken connections are the end when two are allowed")
                except ConnectionError:
                    pass
        finally:
            urllib.request.urlopen = real

    # what the bulk file lacks, by the SEC's index of all filings
    c = co(("8-K", "2026-12-03", ""), ("10-Q", "2026-12-10", "2026-10-31"))
    line = lambda k, form, day, a: f"{k}|X|{form}|{day}|edgar/data/{k}/{a}.txt"
    idx = ["CIK|Company Name|Form Type|Date Filed|Filename", "-----", line(1, "10-Q", "2026-12-10", acc(c, 1)), line(1, "4", "2026-12-11", "x"), line(1, "8-K", "2026-12-11", "new"), line(1, "8-K", "2026-12-22", "today"),
           line(1, "8-K", "2026-11-01", "before the record begins"), line(2, "8-K", "2026-12-11", "not ours"), line(1, "8-K/A", "2026-12-11", "new, amended")]
    assert dict(lacking(idx, {1: c}, "2026-12-21")) == {1: 2} and not lacking(idx[:3], {1: c}, "2026-12-21")
    page = lambda *rows: {"filings": {"recent": dict(zip(("form", "filingDate", "reportDate", "items", "accessionNumber", "acceptanceDateTime", "primaryDocument", "fileNumber"), map(list, zip(*rows))))}}
    row = lambda form, day, a: (form, day, "", "", a, day, "a.htm", "001-1")

    class Z:
        read = staticmethod(lambda n: json.dumps({"name": "OLD", **page(row("8-K", "2026-12-03", "a1"), row("8-K/A", "2026-12-04", "b1"))}))
    got = company(Z, {"CIK0000000001.json"}, 1, "2026-01-01", {"name": "NEW", **page(row("10-Q", "2026-12-10", "a2"), row("8-K", "2026-12-22", "a3"))}, "2026-12-21")
    assert got["name"] == "NEW" and [r.acc for r in got["rows"]] == ["a1", "a2"], "both records, up to the last whole day"
    assert [r.acc for r in got["amended"]] == ["b1"], "amended 8-Ks apart"

    # the filings that are named but not judged
    c = co(("8-K", "2025-12-01", "", "3.01"), ("8-K", "2026-02-03", "", "3.01,9.01"), ("8-K", "2026-03-04", "", "2.04"), ("8-K", "2026-12-18", "", "2.02,3.01"), ("8-K", "2026-12-19", "", "13.01"))
    assert [(n, d, k, f) for n, d, a, k, f in unjudged(c, {}, T)] == [("3.01", "2026-12-18", 2, "8-K"), ("2.04", "2026-03-04", 1, "8-K")] and not unjudged(co(("10-Q", "2026-11-05", "2026-09-30")), {}, T)
    c["amended"] = co(("8-K/A", "2026-03-20", "", "2.04"), ("8-K/A", "2026-03-20", "", "4.01"))["rows"]
    assert [(n, d, k, f) for n, d, a, k, f in unjudged(c, {}, T)][1:] == [("2.04", "2026-03-20", 2, "8-K/A")]
    c = co(("25-NSE", "2025-11-01", ""), ("25-NSE", "2026-02-02", ""), ("25", "2026-05-01", ""), ("25-NSE", "2026-12-16", ""), exchanges=["OTC"])
    assert [r.filed for r, _ in need(c, {}, T, held=HELD)] == ["2026-02-02", "2026-05-01", "2026-12-16"] and need(c, {}, T) == [], "Form 25s are read for the page only"
    R = {acc(c, 1): {"shares": True}, acc(c, 2): {"shares": True}, acc(c, 3): {"shares": False}}
    assert [[x[0], x[1], *x[3:]] for x in unjudged(c, R, T)] == [["25", "2026-05-01", 2, "25", "OTC"]] and need(c, R, T, held=HELD) == [], "a Form 25 for warrants only is not named"

    # who is covered
    c = co(("10-Q", "2026-11-05", "2026-09-30"))
    assert covered(c, T) and not covered({**c, "sic": "6770"}, T) and not covered({**c, "type": "other"}, T) and not covered(c, "2028-01-01")
    assert covered({**c, "exchanges": ["OTC"]}, T) and not covered({**co(("10-Q", "2026-11-05", "2026-09-30", "", "333-1")), "exchanges": ["OTC"]}, T)
    assert foreign(co(("20-F", "2026-04-05", "2025-12-31"), ("6-K", "2026-11-05", "")), T) and not foreign(c, T)
    assert [size_of(v, T) for v in ([700e6, "2026-06-30"], [75e6, "2026-06-30"], [1e6, "2026-06-30"], [1e9, "2020-06-30"], None, [None, "2026-06-30", 5e10])] == ["L", "M", "S", "", "", ""]

    # floats typed in the wrong scale, the latest first, a year apart; shares and assets the same in each year unless told by day
    def f(v, shares=50e6, assets=500e6):
        days = range(1500, 0, -365)[:len(v)]
        got = scaled(dict(zip(days, v)), *(k if isinstance(k, dict) else dict.fromkeys(days, k) if k else {} for k in (shares, assets)))
        return [got[d] for d in days]
    assert f([400e9, 380e6]) == [400e6, 380e6] and f([400e12]) == [400e6], "a thousand and a million times too large: 8,000 dollars a share, 800 times total assets"
    assert f([400e9, 380e6], shares=None) == [400e6, 380e6] and f([41e9, 9e9, 5e9], shares=None, assets=1e9) == [41e9, 9e9, 5e9], "assets and other years; dear beside its assets but not beside its other years"
    assert f([40e9, 30e9], shares=5e6, assets=9e9) == [40e9, 30e9] and f([5e9], shares=100, assets=4e9) == [5e9], "8,000 dollars a share and right; a subsidiary's 100 shares"
    assert f([20e9, 18e9, 22e6], shares=400e6, assets=40e6) == [20e6, 18e6, 22e6], "a 5 cent share: 50 dollars looks ordinary, assets and the one right year do not agree with it"
    assert f([665e6, 2e6], shares=60e6, assets={1135: 2e6, 1500: 3e6, 1590: 450e6, 1680: 3e9}) == [665e6, 2e6], "bought much more within a year"
    assert f([2.6e9, 2e6], shares=60e6, assets={1135: 2e6, 1200: 2e6, 1500: 3e6, 1590: 1.8e9, 1680: 3e9}) == [2.6e9, 2e6], "two figures that fit are enough"
    assert f([12e9], assets={400: 2e6, 600: 2e6}) == [12e9] and f([680e6], shares=0.5e6, assets=1e6) == [680e6], "figures of other years are not asked; under a billion nothing is divided"
    assert scaled({0: 80e9, 800: 57e9}, {0: 9.8e9, 800: 10e6}, {0: 114e6, 800: 114e6}) == {0: 80e6, 800: 57e6}, "a year that was put right helps the one before it"
    assert f([3.3e6, 1.7e9], shares={1410: 79e6, 1500: 79e6, 1590: 8e6}, assets=2.6e9) == [None, 1.7e9], "typed in thousands, or a price that has collapsed: not told; one share count is mistyped"
    assert f([45e9], shares=411e6, assets=12.7e6) == [None] and f([350e6], shares=30e6, assets=100e3) == [350e6], "no other year to ask"

    # the log: nothing twice, a closing adds a row, an event that vanishes is marked withdrawn, a merged one is not
    e = {"k": "late_10q", "st": "open", "on": "2026-11-09", "a": "1/a.htm"}
    a = log_new({1: ("X", [e])}, [], T)
    b = log_new({1: ("X", [dict(e, st="closed", off="2026-12-01", by="10-Q")])}, a, T)
    assert [r["what"] for r in a + b] == ["open", "closed"] and not log_new({1: ("X", [e])}, a, T) and [r["what"] for r in log_new({}, a, T)] == ["withdrawn"]
    f = {"k": "restructuring", "st": "dated", "on": "2026-04-07", "a": "2/a.htm"}
    assert [r["what"] for r in log_new({1: ("X", [dict(f, on="2026-08-01", a="3/a.htm", first="2026-04-07", n=2)])}, log_new({1: ("X", [f])}, [], T), T)] == ["shown"]
    print("company events selftest passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", nargs="?", choices=["fetch", "build"])
    ap.add_argument("--zip", help="a bulk file already on disk")
    ap.add_argument("--stamp", help="when the SEC wrote it, e.g. 2026-12-22T06:05Z")
    ap.add_argument("--again", action="store_true", help="with fetch: a full run even when this file of the SEC was read before")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--guard", metavar="BASE")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    elif a.check:
        check()
    elif a.guard:
        guard(a.guard)
    elif a.do == "fetch":
        fetch(a.again)
    elif a.do == "build" and a.zip and a.stamp:
        run(a.zip, a.stamp, *days_of(a.stamp))
    else:
        ap.error("say what to do: fetch, build --zip FILE --stamp TIME, --selftest, --check or --guard BASE")


if __name__ == "__main__":
    main()
