#!/usr/bin/env python3
"""US government series read from the publishing agency itself, not through FRED.

FRED's terms are for personal, non-commercial use and forbid putting FRED content into another database or
selling it (rights/README.md). The market check uses only government series, so it reads them where they are
published. Each function returns [(YYYY-MM-DD, float)] ascending, skipping missing days, like collect.fetch_series.

  Treasury yields (par curve and real curve)  U.S. Department of the Treasury, home.treasury.gov
  Federal funds target range                  Federal Reserve Bank of New York, markets.newyorkfed.org (EFFR file)
  Exchange rates (H.10)                       Board of Governors of the Federal Reserve System, federalreserve.gov
  Brent spot price                            U.S. Energy Information Administration, eia.gov

The series ids are FRED's names for the same numbers, kept so that market/config.json does not change meaning.
Standard library only.

  python scripts/gov_sources.py --compare     # set each series against FRED (needs FRED_API_KEY); exits 1 on a mismatch
"""
import datetime as dt, html, json, re, sys, time, urllib.request

UA = {"User-Agent": "AFMX risk ledger (https://github.com/ksjaj-hub/risk-ledger)"}
MON = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
YEARS = 6  # the market check ranks against the last 1,260 observations, about five years


def _get(url, timeout=30):
    last = None
    for attempt in range(3):
        t0 = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                body = r.read().decode("utf-8", "replace")
            print(f"  fetched {url.split('?')[0]} in {time.time() - t0:.1f}s, {len(body)} chars", flush=True)
            return body
        except Exception as e:  # network errors: retry with backoff
            last = type(e).__name__ + (f" {e.code}" if hasattr(e, "code") else f" {e}"[:80])
            print(f"  failed {url.split('?')[0]} after {time.time() - t0:.1f}s: {last}", flush=True)
            time.sleep(5 * 2 ** attempt)
    raise RuntimeError(f"could not fetch {url.split('?')[0]}: {last}")


def _num(s):
    s = html.unescape(s).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


_tcache = {}


def treasury(kind, column):
    """kind: 'daily_treasury_yield_curve' (nominal par yields) or 'daily_treasury_real_yield_curve'."""
    if kind not in _tcache:
        rows = {}
        for y in range(dt.date.today().year - YEARS + 1, dt.date.today().year + 1):
            text = _get("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
                        f"{y}/all?type={kind}&field_tdr_date_value={y}&page&_format=csv")
            lines = [l for l in text.splitlines() if l.strip()]
            head = [h.strip().strip('"').lower() for h in lines[0].split(",")]
            for l in lines[1:]:
                cells = [c.strip().strip('"') for c in l.split(",")]
                m, d, yy = cells[0].split("/")
                rows[f"{yy}-{int(m):02d}-{int(d):02d}"] = dict(zip(head, cells))
        _tcache[kind] = rows
    col = column.lower()
    out = [(d, _num(r.get(col, ""))) for d, r in sorted(_tcache[kind].items())]
    out = [(d, v) for d, v in out if v is not None]
    if not out:
        raise RuntimeError(f"Treasury file has no column {column!r}")
    return out


def fed_target_upper():
    start = dt.date.today().replace(year=dt.date.today().year - YEARS).isoformat()
    data = json.loads(_get("https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json"
                           f"?startDate={start}&endDate={dt.date.today().isoformat()}"))
    out = sorted({(r["effectiveDate"], float(r["targetRateTo"])) for r in data["refRates"] if r.get("targetRateTo") is not None})
    if not out:
        raise RuntimeError("New York Fed EFFR file has no target range")
    return out


def _date(s):
    """D-MON-YY or D-Mon-YYYY, YYYY-MM-DD, or MM/DD/YYYY; None for anything else."""
    s = html.unescape(s).strip()
    m = re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})-(\d{2}|\d{4})", s)  # the H.10 pages write 3-JAN-00
    if m and m.group(2).title() in MON:
        y = int(m.group(3))
        y += 0 if y >= 100 else 2000 if y < 70 else 1900
        return f"{y}-{MON[m.group(2).title()]:02d}-{int(m.group(1)):02d}"
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return s
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return None


def h10(code):
    """code: the H.10 historical page suffix, 'ja' for yen per dollar, 'ch' for yuan per dollar.
    The page is a table of date and rate; 'ND' marks a day with no rate."""
    page = _get(f"https://www.federalreserve.gov/releases/h10/hist/dat00_{code}.htm")
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S | re.I)]
        if len(cells) >= 2 and _date(cells[0]) and _num(cells[1]) is not None:
            out.append((_date(cells[0]), _num(cells[1])))
    if not out:
        if "--diagnose" in sys.argv:  # what the page looks like, for fixing the parser
            print("  rows:", len(re.findall(r"<tr", page, re.I)), "tables:", len(re.findall(r"<table", page, re.I)))
            for word in ("Japan", "JAPAN", "yen", "China", "<table", "<tr"):
                i = page.find(word)
                print(f"  first {word!r} at {i}:", repr(page[max(i - 200, 0):i + 900]) if i >= 0 else "-", flush=True)
            try:
                z = _get("https://www.federalreserve.gov/datadownload/Output.aspx?rel=H10&filetype=zip")
                print("  package starts:", repr(z[:300]))
            except Exception as e:
                print("  package:", e)
        raise RuntimeError(f"H.10 page dat00_{code} has no rows of date and rate")
    return sorted(set(out))


def eia_brent():
    """EIA's daily Brent table: one row per week, a label like '2026 Nov-24 to Nov-28', then Monday to Friday."""
    page = _get("https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=RBRTE&f=D")
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(cells) < 6:
            continue
        m = re.match(r"\s*(\d{4})\s+([A-Z][a-z]{2})-\s*(\d{1,2})\s+to", html.unescape(cells[0]))
        if not m:
            continue
        monday = dt.date(int(m.group(1)), MON[m.group(2)], int(m.group(3)))
        for i, c in enumerate(cells[1:6]):
            v = _num(c)
            if v is not None:
                out.append(((monday + dt.timedelta(days=i)).isoformat(), v))
    if not out:
        raise RuntimeError("EIA Brent table has no prices")
    return sorted(out)


def _diff(a, b):
    bd = dict(b)
    return [(d, round(v - bd[d], 2)) for d, v in a if d in bd]


SOURCES = {
    "DGS1MO": ("U.S. Treasury, daily par yield curve (1 Mo)", lambda: treasury("daily_treasury_yield_curve", "1 Mo")),
    "DGS3MO": ("U.S. Treasury, daily par yield curve (3 Mo)", lambda: treasury("daily_treasury_yield_curve", "3 Mo")),
    "DGS2": ("U.S. Treasury, daily par yield curve (2 Yr)", lambda: treasury("daily_treasury_yield_curve", "2 Yr")),
    "DGS5": ("U.S. Treasury, daily par yield curve (5 Yr)", lambda: treasury("daily_treasury_yield_curve", "5 Yr")),
    "DFII5": ("U.S. Treasury, daily real yield curve (5 Yr)", lambda: treasury("daily_treasury_real_yield_curve", "5 YR")),
    "T5YIE": ("Computed here: 5-year par yield minus 5-year real yield, both U.S. Treasury",
              lambda: _diff(get("DGS5"), get("DFII5"))),
    "DFEDTARU": ("Federal Reserve Bank of New York, EFFR file (top of the target range)", fed_target_upper),
    "DEXJPUS": ("Federal Reserve Board, H.10 (yen per dollar)", lambda: h10("ja")),
    "DEXCHUS": ("Federal Reserve Board, H.10 (yuan per dollar)", lambda: h10("ch")),
    "DCOILBRENTEU": ("U.S. Energy Information Administration, Brent spot (RBRTE)", eia_brent),
}
_cache = {}


def get(sid):
    if sid not in SOURCES:
        raise RuntimeError(f"{sid} is not a government series read here")
    if sid not in _cache:
        _cache[sid] = SOURCES[sid][1]()
    return _cache[sid]


def compare():
    """Each series against FRED's copy on the dates both have, over the last 250 of them."""
    sys.path.insert(0, __import__("os").path.dirname(__file__))
    from collect import fetch_series
    start = (dt.date.today() - dt.timedelta(days=500)).isoformat()
    bad = 0
    only = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--only=")), None)
    for sid, (label, _) in SOURCES.items():
        if only and sid not in only:
            continue
        try:
            mine, fred = dict(get(sid)), dict(fetch_series(sid, start))
        except Exception as e:
            print(f"{sid:13} ERROR {e}", flush=True)
            bad += 1
            continue
        both = sorted(set(mine) & set(fred))[-250:]
        gap = max(abs(mine[d] - fred[d]) for d in both) if both else None
        # weekdays FRED has and the agency file does not; FRED keeps the target range on holidays, the EFFR file does not
        only_fred = [d for d in sorted(fred) if d >= (both[0] if both else start) and d not in mine
                     and dt.date.fromisoformat(d).weekday() < 5]
        last_m, last_f = max(mine), max(fred)
        # FRED carries the target range to every calendar day; the EFFR file is one business day behind
        allowed, lag = (12, 6) if sid == "DFEDTARU" else (3, 0)
        ok = (bool(both) and len(both) >= 200 and gap <= 0.011 and len(only_fred) <= allowed
              and dt.date.fromisoformat(last_m) >= dt.date.fromisoformat(last_f) - dt.timedelta(days=lag))
        bad += not ok
        print(f"{sid:13} {'ok' if ok else 'MISMATCH'}  {len(both)} common days, largest gap {gap}, "
              f"days only FRED has {len(only_fred)} {only_fred[:3]}, last here {last_m} ({mine[last_m]}), "
              f"last FRED {last_f} ({fred[last_f]})  [{label}]", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    if "--compare" in sys.argv:
        sys.exit(compare())
    for sid in SOURCES:
        s = get(sid)
        print(sid, len(s), s[0], s[-1])
