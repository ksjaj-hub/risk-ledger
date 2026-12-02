#!/usr/bin/env python3
"""US government series read from the publishing agency itself, not through FRED.

FRED's terms are for personal, non-commercial use and forbid putting FRED content into another database or
selling it (rights/README.md). The market check uses only government series, so it reads them where they are
published. Each function returns [(YYYY-MM-DD, float)] ascending, skipping missing days, like collect.fetch_series.

  Treasury yields (par curve and real curve)  U.S. Department of the Treasury, home.treasury.gov; when Treasury
                                              does not serve its files, the same yields as the Federal Reserve
                                              Board republishes them in H.15 (federalreserve.gov)
  Federal funds target range                  Federal Reserve Bank of New York, markets.newyorkfed.org (EFFR file)
  Exchange rates (H.10)                       Board of Governors of the Federal Reserve System, federalreserve.gov
  Brent spot price                            U.S. Energy Information Administration, eia.gov

The series ids are FRED's names for the same numbers, kept so that market/config.json does not change meaning.
Standard library only.

  python scripts/gov_sources.py               # fetch each series and print its first and last day
  python scripts/gov_sources.py --selftest    # Treasury's manifest and file readers, the H.15 reader and the source
                                              # label, on made-up files; no network
  python scripts/gov_sources.py --compare     # set each series against FRED's copy (needs FRED_API_KEY); exits 1 on a
                                              # mismatch. Run once on 2026-11-30 before the switch: all ten matched on
                                              # 250 common days with no gap. Run it again only if a source changes.
"""
import datetime as dt, html, io, json, re, sys, time, urllib.request, zipfile

UA = {"User-Agent": "AFMX risk ledger (https://github.com/ksjaj-hub/risk-ledger)"}
MON = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
YEARS = 6  # the market check ranks against the last 1,260 observations, about five years


def _get(url, timeout=30, raw=False):
    last = None
    for attempt in range(3):
        t0 = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                body = r.read()
            body = body if raw else body.decode("utf-8", "replace")
            print(f"  fetched {url.split('?')[0]} in {time.time() - t0:.1f}s, {len(body)} {'bytes' if raw else 'chars'}", flush=True)
            return body
        except Exception as e:  # network errors: retry with backoff
            last = type(e).__name__ + (f" {e.code}" if hasattr(e, "code") else f" {e}"[:80])
            print(f"  failed {url.split('?')[0]} after {time.time() - t0:.1f}s: {last}", flush=True)
            if attempt < 2:
                time.sleep(5 * 2 ** attempt)
    raise RuntimeError(f"could not fetch {url.split('?')[0]}: {last}")


def _num(s):
    s = html.unescape(s).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


_tcache = {}
_treasury_down = []  # the first failure: once Treasury fails, every Treasury yield of the run comes from H.15
SERVED = {}  # series id -> who actually served it on this run, for the label written into market/check.json


TREASURY_SITE = "https://home.treasury.gov"
SLUG = {"daily_treasury_yield_curve": "par-yield-curve", "daily_treasury_real_yield_curve": "par-real-yield-curve"}


def treasury_files(manifest, slug, first, last):
    """From Treasury's rates manifest (/api/rates/manifest.json, since its new rates pages of 2026-12-01), the files
    that hold `slug` for the years first..last: for each year the archive CSV with the narrowest span that covers it
    (par-yield-curve-rates-2024.csv, par-yield-curve-rates-2020-2023.csv ...), oldest first, then the current month's
    CSV. A year before `last` that no archive covers is an error; the current year may be only in the current month."""
    if manifest.get("complete") is not True:
        raise RuntimeError("Treasury rates manifest is not marked complete")
    paths = [a.get("path", "") for a in manifest.get("artifacts", [])]
    spans = []
    for p in paths:
        m = re.fullmatch(rf".*/daily-treasury-rate-archives/{re.escape(slug)}-rates-(\d{{4}})(?:-(\d{{4}}))?\.csv", p)
        if m:
            spans.append((int(m.group(1)), int(m.group(2) or m.group(1)), p))
    chosen = []
    for y in range(first, last + 1):
        cover = sorted((b - a, a, p) for a, b, p in spans if a <= y <= b)
        if not cover:
            if y < last:
                raise RuntimeError(f"Treasury rates manifest has no {slug} archive for {y}")
            continue
        if cover[0][2] not in chosen:
            chosen.append(cover[0][2])
    current = [p for p in paths if p.endswith(f"/current-month/{slug}/csv/current-month.csv")]
    if not current:
        raise RuntimeError(f"Treasury rates manifest has no current-month file for {slug}")
    return chosen + current[:1]


def treasury_rows(text):
    """A Treasury rates CSV: a header row (Date, then one column per maturity; case varies between files), then one
    row per business day with the date as MM/DD/YYYY."""
    lines = [l for l in text.splitlines() if l.strip()]
    head = [h.strip().strip('"').lower() for h in lines[0].split(",")]
    if not head or head[0] != "date":
        raise RuntimeError(f"Treasury file does not start with a Date column: {lines[0][:80]!r}")
    rows = {}
    for l in lines[1:]:
        cells = [c.strip().strip('"') for c in l.split(",")]
        m, d, yy = cells[0].split("/")
        rows[f"{yy}-{int(m):02d}-{int(d):02d}"] = dict(zip(head, cells))
    return rows


MAX_GAP_DAYS = 7      # no stretch of a week without a business day (Christmas to New Year is at most 4 days)
MAX_STALE_BDAYS = 5   # the last day is at most five business days old


def treasury_gaps(dates, today):
    """Why a run of daily dates (YYYY-MM-DD, ascending) is not a whole series, or None. Catches a joined set of files
    with a hole in it, such as a current-month file that has started while the year's archive stops a month short."""
    if not dates:
        return "no days"
    ds = [dt.date.fromisoformat(d) for d in dates]
    for a, b in zip(ds, ds[1:]):
        if (b - a).days > MAX_GAP_DAYS:
            return f"no day between {a} and {b}"
    bdays = sum(1 for i in range(1, (today - ds[-1]).days + 1) if (ds[-1] + dt.timedelta(days=i)).weekday() < 5)
    if bdays > MAX_STALE_BDAYS:
        return f"last day {ds[-1]} is {bdays} business days old"
    return None


def _load_treasury():
    """Both curves or neither, so the 5-year breakeven (nominal minus real) never mixes Treasury and H.15 days."""
    if _treasury_down:
        raise RuntimeError(_treasury_down[0])
    if all(k in _tcache for k in SLUG):
        return
    try:
        manifest = json.loads(_get(TREASURY_SITE + "/api/rates/manifest.json"))
        this = dt.date.today().year
        got = {}
        for kind, slug in SLUG.items():
            rows = {}
            for path in treasury_files(manifest, slug, this - YEARS + 1, this):
                rows.update(treasury_rows(_get(TREASURY_SITE + path)))
            why = treasury_gaps(sorted(rows), dt.date.today())
            if why:
                raise RuntimeError(f"Treasury {slug} files joined have a hole: {why}")
            got[kind] = rows
    except (RuntimeError, ValueError, KeyError) as e:
        _treasury_down.append(f"{type(e).__name__}: {e}")
        raise RuntimeError(_treasury_down[0]) from e
    _tcache.update(got)


def treasury(kind, column):
    """kind: 'daily_treasury_yield_curve' (nominal par yields) or 'daily_treasury_real_yield_curve'. Read from the
    files Treasury's own rates pages load; later files win on a day both hold."""
    _load_treasury()
    col = column.lower()
    out = [(d, _num(r.get(col, ""))) for d, r in sorted(_tcache[kind].items())]
    out = [(d, v) for d, v in out if v is not None]
    if not out:
        raise RuntimeError(f"Treasury file has no column {column!r}")
    return out


H15_ZIP = "https://www.federalreserve.gov/datadownload/Output.aspx?rel=H15&filetype=zip"
_h15 = {}


def h15_series(xml, names, since):
    """From the H.15 data file (SDMX), the business-day observations of each named series on or after `since`.
    OBS_VALUE -9999 or a non-number marks a day with no value."""
    out = {n: [] for n in names}
    for m in re.finditer(r"<(?:\w+:)?Series\b([^>]*)>(.*?)</(?:\w+:)?Series>", xml, re.S):
        name = re.search(r'SERIES_NAME="([^"]+)"', m.group(1))
        if not name or name.group(1) not in out:
            continue
        for o in re.finditer(r"<(?:\w+:)?Obs\b([^>]*)/?>", m.group(2)):
            tp, ov = re.search(r'TIME_PERIOD="([^"]+)"', o.group(1)), re.search(r'OBS_VALUE="([^"]+)"', o.group(1))
            v = _num(ov.group(1)) if ov else None
            if tp and v is not None and v != -9999 and tp.group(1) >= since:
                out[name.group(1)].append((tp.group(1), v))
    return {n: sorted(set(v)) for n, v in out.items()}


def h15(name):
    """Treasury's constant-maturity yields as the Federal Reserve Board publishes them in H.15 (the Board takes them
    from Treasury). One zip holds the whole release; it is read once per run."""
    if not _h15:
        raw = _get(H15_ZIP, timeout=120, raw=True)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            xml = next(z.read(n).decode("utf-8", "replace") for n in z.namelist()
                       if n.lower().endswith("_data.xml"))
        since = dt.date.today().replace(year=dt.date.today().year - YEARS, day=1).isoformat()
        _h15.update(h15_series(xml, set(H15.values()), since))
    if not _h15.get(name):
        raise RuntimeError(f"H.15 has no series {name}")
    return _h15[name]


# Treasury's own columns and the H.15 series that carry the same yields
TREASURY = {"DGS1MO": ("daily_treasury_yield_curve", "1 Mo"), "DGS3MO": ("daily_treasury_yield_curve", "3 Mo"),
            "DGS2": ("daily_treasury_yield_curve", "2 Yr"), "DGS5": ("daily_treasury_yield_curve", "5 Yr"),
            "DFII5": ("daily_treasury_real_yield_curve", "5 YR")}
H15 = {"DGS1MO": "RIFLGFCM01_N.B", "DGS3MO": "RIFLGFCM03_N.B", "DGS2": "RIFLGFCY02_N.B", "DGS5": "RIFLGFCY05_N.B",
       "DFII5": "RIFLGFCY05_XII_N.B"}


def treasury_yield(sid):
    """Treasury's files first; if Treasury does not serve them, H.15. SERVED says which one answered. (Treasury's old
    yearly CSV address, daily-treasury-rates.csv/{year}/all, answers 404 since its new rates pages of 2026-12-01.)"""
    try:
        out = treasury(*TREASURY[sid])
        SERVED[sid] = "treasury"
    except RuntimeError as e:
        print(f"  {sid}: Treasury did not serve its file ({e}); reading H.15 {H15[sid]}", flush=True)
        out = h15(H15[sid])
        SERVED[sid] = "h15"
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
    "DGS1MO": ("U.S. Treasury, daily par yield curve (1 Mo)", lambda: treasury_yield("DGS1MO")),
    "DGS3MO": ("U.S. Treasury, daily par yield curve (3 Mo)", lambda: treasury_yield("DGS3MO")),
    "DGS2": ("U.S. Treasury, daily par yield curve (2 Yr)", lambda: treasury_yield("DGS2")),
    "DGS5": ("U.S. Treasury, daily par yield curve (5 Yr)", lambda: treasury_yield("DGS5")),
    "DFII5": ("U.S. Treasury, daily real yield curve (5 Yr)", lambda: treasury_yield("DFII5")),
    "T5YIE": ("Computed here: 5-year par yield minus 5-year real yield, both U.S. Treasury",
              lambda: _diff(get("DGS5"), get("DFII5"))),
    "DFEDTARU": ("Federal Reserve Bank of New York, EFFR file (top of the target range)", fed_target_upper),
    "DEXJPUS": ("Federal Reserve Board, H.10 (yen per dollar)", lambda: h10("ja")),
    "DEXCHUS": ("Federal Reserve Board, H.10 (yuan per dollar)", lambda: h10("ch")),
    "DCOILBRENTEU": ("U.S. Energy Information Administration, Brent spot (RBRTE)", eia_brent),
}
_cache = {}


def label(sid):
    """Who served the series on this run. A Treasury yield read from H.15 says so."""
    text = SOURCES[sid][0]
    if SERVED.get(sid) == "h15":
        return f"{text}, read from the Federal Reserve Board's H.15 ({H15[sid]}) because Treasury did not serve its file"
    if sid == "T5YIE" and "h15" in (SERVED.get("DGS5"), SERVED.get("DFII5")):
        return f"{text}; read from the Federal Reserve Board's H.15 because Treasury did not serve its file"
    return text


def get(sid):
    if sid not in SOURCES:
        raise RuntimeError(f"{sid} is not a government series read here")
    if sid not in _cache:
        _cache[sid] = SOURCES[sid][1]()
    return _cache[sid]


def compare():
    """Each series against FRED's copy on the dates both have, over the last 250 of them (--days=N for N; the market
    check ranks on 1,260)."""
    sys.path.insert(0, __import__("os").path.dirname(__file__))
    from collect import fetch_series
    days = int(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--days=")), 250))
    start = (dt.date.today() - dt.timedelta(days=int(days * 1.6) + 100)).isoformat()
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
        both = sorted(set(mine) & set(fred))[-days:]
        gap = max(abs(mine[d] - fred[d]) for d in both) if both else None
        # weekdays FRED has and the agency file does not; FRED keeps the target range on holidays, the EFFR file does not
        only_fred = [d for d in sorted(fred) if d >= (both[0] if both else start) and d not in mine
                     and dt.date.fromisoformat(d).weekday() < 5]
        last_m, last_f = max(mine), max(fred)
        # FRED carries the target range to every calendar day; the EFFR file is one business day behind
        allowed, lag = (12 * days // 250, 6) if sid == "DFEDTARU" else (3 * days // 250, 0)
        ok = (bool(both) and len(both) >= 0.8 * days and gap <= 0.011 and len(only_fred) <= allowed
              and dt.date.fromisoformat(last_m) >= dt.date.fromisoformat(last_f) - dt.timedelta(days=lag))
        bad += not ok
        print(f"{sid:13} {'ok' if ok else 'MISMATCH'}  {len(both)} common days, largest gap {gap}, "
              f"days only FRED has {len(only_fred)} {only_fred[:3]}, last here {last_m} ({mine[last_m]}), "
              f"last FRED {last_f} ({fred[last_f]})  [{label}]", flush=True)
    return 1 if bad else 0


def selftest():
    xml = ('<m:DataSet><kf:Series FREQ="9" SERIES_NAME="RIFLGFCY02_N.B" UNIT="Percent">'
           '<frb:Annotations><common:AnnotationText>2-year Treasury constant maturity</common:AnnotationText></frb:Annotations>'
           '<frb:Obs OBS_STATUS="A" OBS_VALUE="4.01" TIME_PERIOD="2020-12-31" />'
           '<frb:Obs OBS_STATUS="A" OBS_VALUE="4.10" TIME_PERIOD="2026-11-27" />'
           '<frb:Obs OBS_STATUS="ND" OBS_VALUE="-9999" TIME_PERIOD="2026-11-26" />'
           '<frb:Obs OBS_STATUS="A" OBS_VALUE="4.12" TIME_PERIOD="2026-11-30" /></kf:Series>'
           '<kf:Series FREQ="9" SERIES_NAME="RIFLGFCY02_N.WF"><frb:Obs OBS_VALUE="9" TIME_PERIOD="2026-11-27" /></kf:Series>'
           '</m:DataSet>')
    got = h15_series(xml, {"RIFLGFCY02_N.B", "RIFLGFCM01_N.B"}, "2021-01-01")
    assert got == {"RIFLGFCY02_N.B": [("2026-11-27", 4.10), ("2026-11-30", 4.12)], "RIFLGFCM01_N.B": []}, got
    assert set(H15) == set(TREASURY) and all(SOURCES[k][1] for k in H15)
    SERVED.clear()
    assert label("DGS2") == SOURCES["DGS2"][0]
    SERVED.update(DGS2="h15", DGS5="h15")
    assert "H.15 (RIFLGFCY02_N.B)" in label("DGS2") and "H.15" in label("T5YIE") and "H.15" not in label("DEXJPUS")
    SERVED.clear()
    a = "/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives/"
    man = {"complete": True, "artifacts": [{"path": a + n} for n in (
        "par-yield-curve-rates-1990-2023.csv", "par-yield-curve-rates-2020-2023.csv", "par-yield-curve-rates-2020-2023.xml",
        "par-yield-curve-rates-2024.csv", "par-yield-curve-rates-2025.csv", "par-yield-curve-rates-2026.csv",
        "par-real-yield-curve-rates-2024.csv")] + [
        {"path": "/resource-center/data-chart-center/interest-rates/current-month/par-yield-curve/csv/current-month.csv"},
        {"path": "/resource-center/data-chart-center/interest-rates/current-month/par-real-yield-curve/csv/current-month.csv"}]}
    got = treasury_files(man, "par-yield-curve", 2021, 2026)
    assert [x.rsplit("/", 1)[1] for x in got] == ["par-yield-curve-rates-2020-2023.csv", "par-yield-curve-rates-2024.csv",
                                                  "par-yield-curve-rates-2025.csv", "par-yield-curve-rates-2026.csv",
                                                  "current-month.csv"], got
    assert "par-yield-curve/csv" in got[-1]
    assert [x.rsplit("/", 1)[1] for x in treasury_files(man, "par-yield-curve", 2022, 2027)][-2:] == [
        "par-yield-curve-rates-2026.csv", "current-month.csv"]  # January: the new year is only in the current month
    for bad in ({**man, "complete": False}, {"complete": True, "artifacts": man["artifacts"][:6]}):
        try:
            treasury_files(bad, "par-yield-curve", 2021, 2026)
            raise AssertionError("should refuse")
        except RuntimeError:
            pass
    try:
        treasury_files(man, "par-real-yield-curve", 2021, 2026)  # no archive before 2024
        raise AssertionError("should refuse")
    except RuntimeError:
        pass
    today = dt.date(2026, 12, 2)
    whole = ["2026-10-30", "2026-11-02", "2026-11-27", "2026-11-30", "2026-12-01"]
    whole = sorted(set(whole) | {(dt.date(2026, 11, 2) + dt.timedelta(days=i)).isoformat() for i in range(26)
                                 if (dt.date(2026, 11, 2) + dt.timedelta(days=i)).weekday() < 5})
    assert treasury_gaps(whole, today) is None, treasury_gaps(whole, today)
    assert treasury_gaps(["2026-12-24", "2026-12-28", "2026-12-31", "2027-01-04"], dt.date(2027, 1, 4)) is None
    holed = [d for d in whole if not d.startswith("2026-11")]          # archive stops in October, December has begun
    assert "between 2026-10-30 and 2026-12-01" in treasury_gaps(holed, today)
    assert "business days old" in treasury_gaps(whole[:-8], today)
    assert treasury_gaps([], today) == "no days"
    r = treasury_rows('date,5 yr,7 yr\n01/02/2024,1.75,N/A\n')
    assert r == {"2024-01-02": {"date": "01/02/2024", "5 yr": "1.75", "7 yr": "N/A"}} and _num("N/A") is None
    r = treasury_rows('Date,"1 Mo","1.5 Month"\n12/01/2026,4.30,4.32')
    assert r["2026-12-01"]["1 mo"] == "4.30"
    print("gov_sources selftest ok")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--compare" in sys.argv:
        sys.exit(compare())
    for sid in SOURCES:
        s = get(sid)
        print(sid, len(s), s[0], s[-1])
