"""Test 1b: read the files in theme/test1/series/ (scripts/theme_test1b_fetch.py) into monthly values with their
decision dates, as theme/test1/conditions-method.md fixes them. Used by scripts/theme_test1b_run.py --conditions.

Every series is [{month, value, decided, doc}] ascending by month:
  month    YYYY-MM the value belongs to
  value    the monthly value (mean, sum, end of month, 12-month change or 12-month sum, as the method's table says)
  decided  the decision date: the release date of the agency's first publication of that month's value (monthly
           series), or the first business day after the month ends (daily and weekly series)
  doc      that release's page, or the agency's data page for daily and weekly series
Standard library only.
"""
import calendar
import csv
import datetime as dt
import html
import io
import json
import pathlib
import re
import statistics

ROOT = pathlib.Path(__file__).resolve().parent.parent
SER = ROOT / "theme" / "test1" / "series"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
MON3 = {m[:3]: i for i, m in enumerate(MONTHS, 1)}


def _nth_weekday(y, m, wd, n):
    d = dt.date(y, m, 1)
    d += dt.timedelta(days=(wd - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def _last_weekday(y, m, wd):
    d = dt.date(y, m, calendar.monthrange(y, m)[1])
    return d - dt.timedelta(days=(d.weekday() - wd) % 7)


def _observed(d):
    return d - dt.timedelta(days=1) if d.weekday() == 5 else d + dt.timedelta(days=1) if d.weekday() == 6 else d


# Federal offices closed by executive order or for a national day of mourning (OPM), 2013-2026
CLOSED = {"2014-12-26", "2015-12-24", "2018-12-05", "2018-12-24", "2019-12-24", "2020-12-24", "2024-12-24",
          "2025-01-09", "2025-12-24", "2025-12-26"}


def federal_holidays(y):
    h = {_observed(dt.date(y, 1, 1)), _nth_weekday(y, 1, 0, 3), _nth_weekday(y, 2, 0, 3), _last_weekday(y, 5, 0),
         _observed(dt.date(y, 7, 4)), _nth_weekday(y, 9, 0, 1), _nth_weekday(y, 10, 0, 2), _observed(dt.date(y, 11, 11)),
         _nth_weekday(y, 11, 3, 4), _observed(dt.date(y, 12, 25))}
    if y >= 2021:
        h.add(_observed(dt.date(y, 6, 19)))
    h.add(_observed(dt.date(y + 1, 1, 1)))      # New Year's Day of the next year can fall on 31 December
    return {d.isoformat() for d in h} | {d for d in CLOSED if d.startswith(str(y))}


def workday(d):
    return d.weekday() < 5 and d.isoformat() not in federal_holidays(d.year)


def nth_workday_after(month, n):
    """The n-th federal workday of the month after `month`."""
    y, m = map(int, month.split("-"))
    d = dt.date(y, m, calendar.monthrange(y, m)[1])
    k = 0
    while k < n:
        d += dt.timedelta(days=1)
        k += workday(d)
    return d.isoformat()


def first_business_day_after(month):
    """The first federal workday after the month ends."""
    return nth_workday_after(month, 1)


def months_back(month, n):
    y, m = map(int, month.split("-"))
    k = y * 12 + m - 1 - n
    return f"{k // 12:04d}-{k % 12 + 1:02d}"


def read(name, binary=False):
    p = SER / name
    return p.read_bytes() if binary else p.read_text(encoding="utf-8", errors="replace")


def daily_to_monthly(points, how, doc, doc_for_month=None):
    """points: [(YYYY-MM-DD, value)]. Monthly mean (or last value) decided on the first business day after."""
    by = {}
    for d, v in points:
        by.setdefault(d[:7], []).append((d, v))
    out = []
    for mo in sorted(by):
        vals = sorted(by[mo])
        v = statistics.fmean(x for _, x in vals) if how == "mean" else vals[-1][1]
        out.append({"month": mo, "value": round(v, 6), "decided": first_business_day_after(mo),
                    "doc": doc_for_month(mo) if doc_for_month else doc})
    return out


def change_12m(levels, decided_doc, digits=1):
    """levels: {month: index}. 12-month percent change, rounded as the agency publishes it."""
    out = []
    for mo in sorted(levels):
        prev = levels.get(months_back(mo, 12))
        if prev is None or mo not in decided_doc:
            continue
        d, doc = decided_doc[mo]
        out.append({"month": mo, "value": round((levels[mo] / prev - 1) * 100, digits), "decided": d, "doc": doc})
    return out


# ---------------- BLS CPI ----------------
def bls_levels(series_id):
    lv = {}
    for f in ("bls/cpi-2012-2019.json", "bls/cpi-2020-2025.json"):
        for s in json.loads(read(f))["Results"]["series"]:
            if s["seriesID"] != series_id:
                continue
            for x in s["data"]:
                if x["period"].startswith("M") and x["period"] != "M13" and x["value"] not in ("-", ""):
                    lv[f"{x['year']}-{x['period'][1:]}"] = float(x["value"])
    return lv


def bls_releases():
    """{YYYY-MM: (release date, archived release URL)} from the BLS CPI release archive page."""
    out = {}
    page = read("bls/cpi-archive.html")
    for href, label in re.findall(r'href="([^"]*cpi_(\d{8})\.htm)"[^>]*>([^<]*)</a>', page) and \
            [(m.group(1), m.group(3)) for m in re.finditer(r'href="([^"]*cpi_(\d{8})\.htm)"[^>]*>([^<]*)</a>', page)]:
        m = re.search(r"(" + "|".join(MONTHS) + r")\s+(\d{4})", html.unescape(label))
        dm = re.search(r"cpi_(\d{2})(\d{2})(\d{4})\.htm", href)
        if not m or not dm:
            continue
        mo = f"{m.group(2)}-{MONTHS.index(m.group(1)) + 1:02d}"
        rel = f"{dm.group(3)}-{dm.group(1)}-{dm.group(2)}"
        url = "https://www.bls.gov/news.release/archives/" + href.rsplit("/", 1)[1]
        if mo not in out or rel < out[mo][0]:
            out[mo] = (rel, url)
    return out


def cpi(series_id):
    return change_12m(bls_levels(series_id), bls_releases())


# ---------------- Treasury yields ----------------
def treasury(tag, column=None):
    """Treasury's 10-year par yield (constant maturity) and 10-year real yield, daily. Treasury did not serve its
    yearly files to the workflow on 2026-12-02 (CSV and XML both 404; the market check failed the same way), so the
    same daily values are read from the Federal Reserve's H.15, which republishes them from Treasury."""
    sid = {"par": "RIFLGFCY10_N.B", "real": "RIFLGFCY10_XII_N.B"}[tag]
    rows = [r for r in csv.DictReader(io.StringIO(read("fed/h15-series.csv"))) if r["series"] == sid]
    pts = sorted((r["date"], float(r["value"])) for r in rows
                 if re.fullmatch(r"-?\d+(\.\d+)?", r["value"]) and float(r["value"]) != -9999)   # -9999: no value that day
    return daily_to_monthly(pts, "mean", "https://www.federalreserve.gov/releases/h15/")


# ---------------- FOMC target range ----------------
def fomc_upper():
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", read("fed/openmarket.html"))
    changes, year = [], None
    for m in re.finditer(r"<h\d[^>]*>\s*(.*?)\s*</h\d>|<table.*?</table>", page, re.S):
        if m.group(0).startswith("<table"):
            if not year:
                continue
            for tr in re.findall(r"<tr.*?</tr>", m.group(0), re.S):
                c = [re.sub(r"<[^>]+>|\s+", " ", x).strip() for x in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)]
                dm = re.match(r"([A-Z][a-z]+)\s+(\d{1,2})", c[0]) if c else None
                if dm and dm.group(1) in MONTHS and len(c) >= 4:
                    upper = float(re.split(r"\s*[-–]\s*", c[3])[-1])
                    changes.append((f"{year}-{MONTHS.index(dm.group(1)) + 1:02d}-{int(dm.group(2)):02d}", upper))
            year = None
        else:
            t = re.sub(r"<[^>]+>", "", m.group(1)).strip()
            year = int(t) if re.fullmatch(r"\d{4}", t) else None
    changes.sort()
    out, mo = [], "2008-12"
    while mo <= "2025-12":
        y, m = map(int, mo.split("-"))
        end = dt.date(y, m, calendar.monthrange(y, m)[1]).isoformat()
        level = [u for d, u in changes if d <= end]
        if level:
            out.append({"month": mo, "value": level[-1], "decided": first_business_day_after(mo),
                        "doc": "https://www.federalreserve.gov/monetarypolicy/openmarket.htm"})
        mo = months_back(mo, -1)
    return out, changes


# ---------------- OFR FSI ----------------
def ofr(column):
    rows = list(csv.DictReader(io.StringIO(read("ofr/fsi.csv"))))
    pts = [(r["Date"], float(r[column])) for r in rows if r.get(column) not in (None, "")]
    return daily_to_monthly(pts, "mean", "https://www.financialresearch.gov/financial-stress-index/")


# ---------------- EIA Brent ----------------
def brent():
    page = read("eia/brent-daily.html")
    pts = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(cells) < 6:
            continue
        m = re.match(r"\s*(\d{4})\s+([A-Z][a-z]{2})-\s*(\d{1,2})\s+to", html.unescape(cells[0]))
        if not m:
            continue
        monday = dt.date(int(m.group(1)), MON3[m.group(2)], int(m.group(3)))
        for i, c in enumerate(cells[1:6]):
            c = html.unescape(c).replace(",", "").strip()
            try:
                pts.append(((monday + dt.timedelta(days=i)).isoformat(), float(c)))
            except ValueError:
                pass
    return daily_to_monthly(sorted(pts), "mean", "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=RBRTE&f=D")


# ---------------- CDC weekly cases ----------------
def cdc_cases():
    rows = list(csv.DictReader(io.StringIO(read("cdc/weekly-cases.csv"))))
    by = {}
    for r in rows:
        mo = r["end_date"][:7]            # a week across two months belongs to the month of its last day
        by[mo] = by.get(mo, 0.0) + float(r["new_cases"] or 0)
    return [{"month": mo, "value": v, "decided": first_business_day_after(mo), "doc": "https://data.cdc.gov/d/pwn4-m3yp"}
            for mo, v in sorted(by.items())]


# ---------------- Federal Reserve H.4.1 and H.8 ----------------
def ddp(name, pattern):
    rows = list(csv.DictReader(io.StringIO(read(name))))
    return [r for r in rows if re.search(pattern, r["description"])]


def fed_assets():
    rows = ddp("fed/h41-series.csv", r"^Assets: Total Assets: Total assets \(Less eliminations from consolidation\): Wednesday level$")
    pts = sorted((r["date"], float(r["value"])) for r in rows if r["value"] not in ("ND", "NA", ""))
    return daily_to_monthly(pts, "mean", "https://www.federalreserve.gov/releases/h41/")


def h8_first_releases():
    """{YYYY-MM: (release date, release URL, value as first published)} from the saved Table 2 extracts."""
    out = {}
    for p in sorted((SER / "fed" / "h8").glob("*.txt")):
        t = p.read_text()
        lines = t.splitlines()
        heads = re.findall(r"(\d{4})\n([A-Z][a-z]{2})\n", "\n".join(lines[:80]) + "\n")
        dep = t.split("\nDeposits\n", 1)
        if len(dep) < 2:
            continue
        vals = [float(x.replace(",", "")) for x in dep[1].splitlines()[:len(heads)]]
        rel = f"{p.stem[:4]}-{p.stem[4:6]}-{p.stem[6:]}"
        for (y, mon), v in zip(heads, vals):
            mo = f"{y}-{MON3[mon]:02d}"
            if mo < months_back(rel[:7], 2):
                continue        # the year-ago and older columns were first published long before this release
            if mo not in out:
                out[mo] = (rel, f"https://www.federalreserve.gov/releases/h8/{p.stem}/", v)
    return out


def h8_deposits():
    rows = [r for r in csv.DictReader(io.StringIO(read("fed/h8-series.csv"))) if r["series"] == "B1058NCBAM"]
    rows = [dict(r, date=r["date"][:7], value=float(r["value"]) / 1000) for r in rows]   # millions to billions, as Table 2
    first = h8_first_releases()
    earliest = min(first.values())[0] if first else None
    out = []
    for r in sorted(rows, key=lambda r: r["date"]):
        mo = r["date"]
        if mo in first:
            d, doc, _ = first[mo]
        elif earliest and mo < min(first):
            d, doc = earliest, "https://www.federalreserve.gov/releases/h8/"   # out before the first release read
        else:
            continue
        out.append({"month": mo, "value": float(r["value"]), "decided": d, "doc": doc})
    return out


# ---------------- Monthly Treasury Statement ----------------
MTS_PDF = "https://fiscaldata.treasury.gov/static-data/published-reports/mts/MonthlyTreasuryStatement_{}.pdf"


def mts_releases(months):
    """{YYYY-MM: (release date, statement URL)}. The statements as served today carry no release date; each says it
    'is normally released on the 8th workday of the month following the reporting month' (checked in every
    statement read), so that day is used."""
    idx = json.loads(read("index.json"))["files"]
    read_ok = [n for n, r in idx.items() if re.fullmatch(r"mts/pdf/\d{4}-\d{2}\.txt", n) and r.get("status") == 200]
    if not read_ok or not all("8th workday" in read(n) for n in read_ok):
        raise ValueError("an MTS read does not state the 8th workday rule")
    return {mo: (nth_workday_after(mo, 8), MTS_PDF.format(mo.replace("-", ""))) for mo in months}


def mts_monthly(table):
    """{YYYY-MM: amount} as first published: from the statement for that month, its own month's line."""
    rows = json.loads(read(f"mts/{table}.json"))["rows"]
    ids = {r["classification_id"]: r for r in rows}
    out = {}
    for r in rows:
        mo = r["record_date"][:7]
        y, m = map(int, mo.split("-"))
        if table == "mts_table_1":
            fy = y + (1 if m >= 10 else 0)
            parent = ids.get(r["parent_id"], {}).get("classification_desc")
            if r["classification_desc"] == MONTHS[m - 1] and parent == f"FY {fy}" and r["current_month_dfct_sur_amt"] != "null":
                out[mo] = float(r["current_month_dfct_sur_amt"]) / 1e9
        elif r["classification_desc"] == "Customs Duties" and r["current_month_net_rcpt_amt"] != "null":
            out[mo] = float(r["current_month_net_rcpt_amt"]) / 1e9
    return out


def sum_12m(monthly, releases):
    out = []
    for mo in sorted(monthly):
        span = [months_back(mo, i) for i in range(12)]
        if all(x in monthly for x in span) and mo in releases:
            d, doc = releases[mo]
            out.append({"month": mo, "value": round(sum(monthly[x] for x in span), 3), "decided": d, "doc": doc})
    return out


def mts_series(table):
    monthly = mts_monthly(table)
    return sum_12m(monthly, mts_releases(monthly))


# ---------------- FHFA ----------------
def fhfa_releases():
    """{YYYY-MM: (release date, address read)} from the monthly House Price Index releases saved in fhfa/release/
    (today's news pages) and fhfa/archived/ (the 2015-2024 pages, by their old addresses). The date is the release's
    own date line (MM/DD/YYYY); the month is two months before it, checked against the month the title names."""
    idx = json.loads(read("index.json"))["files"]
    out = {}
    for p in sorted(list((SER / "fhfa" / "release").glob("*.txt")) + list((SER / "fhfa" / "archived").glob("*.txt"))):
        t = p.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"House Price Index|House Prices Rise", t[:3000]) or "Manufactured" in t[:400]:
            continue
        m = re.search(r"FOR IMMEDIATE RELEASE\s*\n\s*(\d{1,2})/(\d{1,2})/(\d{4})", t) or re.search(r"\n(\d{2})/(\d{2})/(\d{4})\n", t)
        if not m:
            continue
        rel = f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
        mo = months_back(rel[:7], 2)
        named = re.search(r"(?:Percent|Pct|pct) in (" + "|".join(MONTHS) + r")", t[:4000])
        if named and MONTHS.index(named.group(1)) + 1 != int(mo[5:]):
            raise ValueError(f"{p.name}: release {rel} names {named.group(1)}, not {mo}")
        url = idx[str(p.relative_to(SER))]["url"]
        if mo not in out or rel < out[mo][0]:
            out[mo] = (rel, url)
    return out


def last_tuesday(month):
    y, m = map(int, month.split("-"))
    return _last_weekday(y, m, 1).isoformat()


def fhfa_12m():
    """FHFA purchase-only index, seasonally adjusted, United States: 12-month change. Release dates from the saved
    releases; every one found from 2021 on falls on the last Tuesday of the second month after the data month, so a
    month whose release was not found is given that day, marked inferred (before 2021 the day varied, but those
    months only enter v0 and s, years before the card opened)."""
    lv = {}
    for r in csv.DictReader(io.StringIO(read("fhfa/hpi-0.csv"))):
        if r["hpi_flavor"] == "purchase-only" and r["frequency"] == "monthly" and r["place_id"] == "USA" and r["index_sa"]:
            lv[f"{int(r['yr']):04d}-{int(r['period']):02d}"] = float(r["index_sa"])
    rel = fhfa_releases()
    off = [mo for mo, (d, _) in rel.items() if d >= "2021-01-01" and d != last_tuesday(months_back(mo, -2))]
    if off:
        raise ValueError(f"FHFA releases off the last-Tuesday rule: {off}")
    full = {mo: rel.get(mo, (last_tuesday(months_back(mo, -2)), "https://www.fhfa.gov/data/hpi/datasets?tab=master-hpi-data"))
            for mo in lv}
    out = change_12m(lv, full)
    for o in out:
        o["inferred_date"] = o["month"] not in rel
    return out


# ---------------- all series ----------------
SOURCES = {
    "cpi_12m": ["https://www.bls.gov/cpi/"], "cpi_energy_12m": ["https://www.bls.gov/cpi/"],
    "par10": ["https://www.federalreserve.gov/releases/h15/"], "real10": ["https://www.federalreserve.gov/releases/h15/"],
    "fomc_upper": ["https://www.federalreserve.gov/monetarypolicy/openmarket.htm"],
    "ofr_fsi": ["https://www.financialresearch.gov/financial-stress-index/"],
    "ofr_volatility": ["https://www.financialresearch.gov/financial-stress-index/"],
    "ofr_credit": ["https://www.financialresearch.gov/financial-stress-index/"],
    "ofr_equity": ["https://www.financialresearch.gov/financial-stress-index/"],
    "brent": ["https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=RBRTE&f=D"],
    "cdc_cases": ["https://data.cdc.gov/d/pwn4-m3yp"],
    "fed_assets": ["https://www.federalreserve.gov/releases/h41/"],
    "h8_deposits": ["https://www.federalreserve.gov/releases/h8/"],
    "customs_12m": ["https://fiscaldata.treasury.gov/datasets/monthly-treasury-statement/", "https://www.fiscal.treasury.gov/"],
    "deficit_12m": ["https://fiscaldata.treasury.gov/datasets/monthly-treasury-statement/", "https://www.fiscal.treasury.gov/"],
    "fhfa_12m": ["https://www.fhfa.gov/data/hpi", "https://web.archive.org/"],
    "nbs_iva": ["https://www.stats.gov.cn/english/PressRelease/"],
    "nbs_70city_falling": ["https://www.stats.gov.cn/english/PressRelease/"],
}


def load_all():
    makers = {
        "cpi_12m": lambda: cpi("CUUR0000SA0"), "cpi_energy_12m": lambda: cpi("CUUR0000SA0E"),
        "par10": lambda: treasury("par", "10 yr"), "real10": lambda: treasury("real", "10 yr"),
        "fomc_upper": lambda: fomc_upper()[0],
        "ofr_fsi": lambda: ofr("OFR FSI"), "ofr_volatility": lambda: ofr("Volatility"),
        "ofr_credit": lambda: ofr("Credit"), "ofr_equity": lambda: ofr("Equity valuation"),
        "brent": brent, "cdc_cases": cdc_cases, "fed_assets": fed_assets, "h8_deposits": h8_deposits,
        "customs_12m": lambda: mts_series("mts_table_4"), "deficit_12m": lambda: mts_series("mts_table_1"),
        "fhfa_12m": fhfa_12m,
    }
    try:
        import theme_test1b_nbs as nbs
        makers["nbs_iva"], makers["nbs_70city_falling"] = nbs.iva, nbs.city70_falling
    except ImportError:
        pass
    out = {}
    for k, f in makers.items():
        try:
            obs = f()
        except (FileNotFoundError, KeyError, ValueError) as e:
            obs, err = [], f"{type(e).__name__}: {e}"
        else:
            err = None
        out[k] = {"sources": SOURCES[k], "obs": obs} | ({"error": err} if err else {})
    return out


def events():
    """Event conditions (Table B cards 9, 11, 22, 26; Table A card 9), read from the saved documents."""
    import theme_test1b_events as ev
    return ev.all_events()


if __name__ == "__main__":
    for k, v in load_all().items():
        o = v["obs"]
        print(f"{k:20s} {len(o):4d}", (o[0]["month"], o[-1]["month"], o[-1]["value"], o[-1]["decided"]) if o else v.get("error"))
