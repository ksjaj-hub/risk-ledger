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


def first_business_day_after(month):
    """US federal business day: not a weekend, not New Year's Day (or its Monday observance), not Labor Day."""
    y, m = map(int, month.split("-"))
    d = dt.date(y, m, calendar.monthrange(y, m)[1]) + dt.timedelta(days=1)
    while True:
        new_year = d.month == 1 and (d.day == 1 or (d.day == 2 and d.weekday() == 0))
        labor_day = d.month == 9 and d.weekday() == 0 and d.day <= 7
        if d.weekday() < 5 and not new_year and not labor_day:
            return d.isoformat()
        d += dt.timedelta(days=1)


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
def treasury(tag, column):
    pts = []
    for p in sorted((SER / "treasury").glob(f"{tag}-*.csv")):
        rows = list(csv.reader(io.StringIO(p.read_text())))
        if not rows:
            continue
        head = [h.strip().lower() for h in rows[0]]
        if column not in head:
            continue
        j = head.index(column)
        for r in rows[1:]:
            if len(r) > j and r[j].strip():
                mm, dd, yy = r[0].split("/")
                pts.append((f"{yy}-{int(mm):02d}-{int(dd):02d}", float(r[j])))
    kind = "daily_treasury_yield_curve" if tag == "par" else "daily_treasury_real_yield_curve"
    doc = lambda mo: ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type="
                      f"{kind}&field_tdr_date_value_month={mo.replace('-', '')}")
    return daily_to_monthly(sorted(set(pts)), "mean", None, doc)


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
    rows = ddp("fed/h41-series.csv", r"(?i)^Total assets.*Wednesday level")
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
            if mo not in out:
                out[mo] = (rel, f"https://www.federalreserve.gov/releases/h8/{p.stem}/", v)
    return out


def h8_deposits():
    rows = ddp("fed/h8-series.csv", r"(?i)^Deposits, all commercial banks, seasonally adjusted")
    rows = [r for r in rows if re.fullmatch(r"\d{4}-\d{2}", r["date"])]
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
def mts_releases():
    """{YYYY-MM: (release date, statement URL)} read from page 1-3 text of each published statement."""
    idx = json.loads(read("index.json"))["files"]
    out = {}
    for name, rec in idx.items():
        m = re.fullmatch(r"mts/pdf/(\d{4}-\d{2})\.txt", name)
        if not m or rec.get("status") != 200:
            continue
        t = read(name)
        d = re.search(r"(?i)release\s+date[:\s]*(" + "|".join(MONTHS) + r")\s+(\d{1,2}),\s*(\d{4})", t)
        if d:
            out[m.group(1)] = (dt.date(int(d.group(3)), MONTHS.index(d.group(1)) + 1, int(d.group(2))).isoformat(), rec["url"])
    return out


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
    rel = mts_releases()
    monthly = mts_monthly(table)
    # months before the first statement read were published before it; they are used only for v0 and s
    if rel:
        first = min(rel)
        rel = dict(rel) | {mo: (rel[first][0], "https://fiscaldata.treasury.gov/datasets/monthly-treasury-statement/")
                           for mo in monthly if mo < first}
    return sum_12m(monthly, rel)


# ---------------- FHFA ----------------
def fhfa_releases():
    out = {}
    for p in sorted((SER / "fhfa" / "release").glob("*.txt")):
        t = p.read_text()
        m = re.search(r"(?i)(?:in|for|of)\s+(" + "|".join(MONTHS) + r")\b", t[:600])
        if not m:
            continue
        rel = p.stem
        y, mm = int(rel[:4]), MONTHS.index(m.group(1)) + 1
        mo = f"{y if mm < int(rel[5:7]) else y - 1}-{mm:02d}"
        url = json.loads(read("index.json"))["files"][f"fhfa/release/{p.name}"]["url"]
        if mo not in out or rel < out[mo][0]:
            out[mo] = (rel, url)
    return out


def fhfa_12m():
    lv = {}
    for r in csv.DictReader(io.StringIO(read("fhfa/hpi-0.csv"))):
        if r["hpi_flavor"] == "purchase-only" and r["frequency"] == "monthly" and r["place_id"] == "USA" and r["index_sa"]:
            lv[f"{int(r['yr']):04d}-{int(r['period']):02d}"] = float(r["index_sa"])
    rel = fhfa_releases()
    if rel:
        first = min(rel)
        rel = dict(rel) | {mo: (rel[first][0], "https://www.fhfa.gov/data/hpi") for mo in lv if mo < first}
    return change_12m(lv, rel)


# ---------------- all series ----------------
SOURCES = {
    "cpi_12m": ["https://www.bls.gov/cpi/"], "cpi_energy_12m": ["https://www.bls.gov/cpi/"],
    "par10": ["https://home.treasury.gov/"], "real10": ["https://home.treasury.gov/"],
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
    "fhfa_12m": ["https://www.fhfa.gov/data/hpi"],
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
