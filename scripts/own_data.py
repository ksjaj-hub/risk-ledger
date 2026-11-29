#!/usr/bin/env python3
"""Own-indicator search: where each number comes from. Every loader returns plain lists or arrays; nothing here
reads an outcome. Sources that refuse a script are reported, not worked around."""
import bisect, csv, datetime as dt, gzip, io, json, os, pathlib, re, sys, time, urllib.parse, urllib.request, zipfile

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from collect import ROOT, fetch_series  # noqa: E402

FRENCH = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
CBOE = "https://cdn.cboe.com/api/global/us_indices/daily_prices/"
UA_SEC = os.environ.get("SEC_USER_AGENT") or "AFMX risk-ledger AFMX.risk@gmail.com"
LOCAL = os.environ.get("OWN_LOCAL")  # folder with a few files, for dry runs without the network
_memo = {}


def memo(fn):
    def wrap(*a):
        k = (fn.__name__,) + a
        if k not in _memo:
            try:
                _memo[k] = (True, fn(*a))
            except Exception as e:  # noqa: BLE001  (never print a URL here: FRED URLs hold the key)
                _memo[k] = (False, RuntimeError(f"{fn.__name__}{a}: {type(e).__name__} {getattr(e, 'code', '')} {str(e)[:120] if 'api_key' not in str(e) else ''}"))
        ok, v = _memo[k]
        if not ok:
            raise v
        return v
    return wrap


def http(url, ua="Mozilla/5.0", timeout=120, tries=3):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            if getattr(e, "code", None) in (403, 404):
                break
            time.sleep(3 * 2 ** k)
    raise last


def iso(s):
    """'19260701' or '07/01/1926' or '1926-07-01' -> '1926-07-01'."""
    s = s.strip()
    if "/" in s:
        m, d, y = s.split("/")
        return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
    return s if "-" in s else f"{s[:4]}-{s[4:6]}-{s[6:8]}"


def add_months(d, k):
    y, m = int(d[:4]), int(d[5:7]) - 1 + k
    return f"{y + m // 12:04d}-{m % 12 + 1:02d}-01"


# ------------------------------------------------------------------ sources
@memo
def french(name):
    """First block of a Ken French file (value-weighted returns, percent). -> (column names, dates, array).
    Daily dates come back as YYYY-MM-DD, monthly as YYYY-MM-01. Missing values (-99.99, -999) become NaN."""
    if LOCAL and name == "F-F_Research_Data_Factors_daily":
        text = (pathlib.Path(LOCAL) / "FF_daily.csv").read_text()
    else:
        z = zipfile.ZipFile(io.BytesIO(http(FRENCH + name + "_CSV.zip")))
        text = z.read(z.namelist()[0]).decode("latin-1")
    header, dates, rows, width = None, [], [], None
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        first = parts[0]
        if first.isdigit() and len(first) in (6, 8) and len(parts) > 1 and (width is None or len(first) == width):
            width = len(first)
            dates.append(iso(first) if width == 8 else f"{first[:4]}-{first[4:6]}-01")
            rows.append([float(x) if x not in ("", "NA") else np.nan for x in parts[1:]])
        elif rows:
            break
        elif len(parts) > 1 and first == "":
            header = parts[1:]
    X = np.array(rows, float)
    X[(X <= -99.0)] = np.nan
    return [re.sub(r"\s+", "", h).lower() for h in header], dates, X


@memo
def fred(sid):
    return fetch_series(sid, "1900-01-01")


@memo
def yahoo(sym):
    """Daily closes (adjusted when Yahoo gives them). -> [(date, close)]"""
    if LOCAL and (pathlib.Path(LOCAL) / f"y_{urllib.parse.quote(sym)}.json").exists():
        r = json.loads((pathlib.Path(LOCAL) / f"y_{urllib.parse.quote(sym)}.json").read_text())["chart"]["result"][0]
    else:
        u = f"https://query2.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1=0&period2=1900000000&interval=1d"
        r = json.loads(http(u))["chart"]["result"][0]
        time.sleep(0.4)
    c = r["indicators"]["quote"][0]["close"]
    adj = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose")
    out = {}
    for i, t in enumerate(r["timestamp"]):
        x = adj[i] if adj and adj[i] else c[i]
        if x and x > 0:
            out[dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat()] = float(x)
    return sorted(out.items())


@memo
def cboe(name):
    """Cboe index history file: first column date, last column close."""
    if LOCAL and name == "VIX":
        text = (pathlib.Path(LOCAL) / "VIX.csv").read_text()
    else:
        text = http(CBOE + name + "_History.csv").decode("utf-8", "replace")
    out = []
    for row in list(csv.reader(io.StringIO(text)))[1:]:
        try:
            out.append((iso(row[0]), float(row[-1])))
        except (ValueError, IndexError):
            continue
    return sorted(out)


@memo
def ofr():
    rows = list(csv.DictReader(io.StringIO(http("https://www.financialresearch.gov/financial-stress-index/data/fsi.csv").decode("utf-8-sig"))))
    out = {}
    for k in rows[0]:
        if k != "Date":
            out[k] = [(r["Date"], float(r[k])) for r in rows if r[k] not in ("", None)]
    return out


@memo
def cftc():
    """Legacy futures-only Commitments of Traders, all years. -> {contract code: [(as-of date, open interest, noncommercial long, short)]}"""
    want = {"138741", "13874A", "1170E1"}
    out = {k: {} for k in want}
    for year in range(1986, dt.date.today().year + 1):
        try:
            z = zipfile.ZipFile(io.BytesIO(http(f"https://www.cftc.gov/files/dea/history/deacot{year}.zip")))
        except Exception:  # noqa: BLE001
            continue
        rd = csv.reader(io.StringIO(z.read(z.namelist()[0]).decode("latin-1")))
        head = [h.strip() for h in next(rd)]
        find = lambda *w: next(i for i, h in enumerate(head) if all(x.lower() in h.lower() for x in w))
        ic, idate = find("Contract Market Code"), find("YYYY-MM-DD")
        ioi, il, is_ = find("Open Interest", "(All)"), find("Noncommercial", "Long", "(All)"), find("Noncommercial", "Short", "(All)")
        for row in rd:
            try:
                code = row[ic].strip()
                if code in want:
                    out[code][row[idate].strip()[:10]] = (float(row[ioi]), float(row[il]), float(row[is_]))
            except (ValueError, IndexError):
                continue
    return {k: sorted((d,) + v for d, v in rows.items()) for k, rows in out.items()}


@memo
def sffed_news():
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(http("https://www.frbsf.org/wp-content/uploads/news_sentiment_data.xlsx")), read_only=True, data_only=True)
    best = []
    for ws in wb.worksheets:
        rows = [(r[0].date().isoformat(), float(r[1])) for r in ws.iter_rows(values_only=True)
                if r and len(r) > 1 and isinstance(r[0], dt.datetime) and isinstance(r[1], (int, float))]
        if len(rows) > len(best):
            best = rows
    return sorted(best)


@memo
def shiller_cape():
    import xlrd
    wb = xlrd.open_workbook(file_contents=http("http://www.econ.yale.edu/~shiller/data/ie_data.xls"))
    sh = wb.sheet_by_name("Data")
    col = None
    for r in range(0, 12):
        for c in range(sh.ncols):
            v = str(sh.cell_value(r, c)).strip().upper()
            if v in ("CAPE", "P/E10") and col is None:
                col = c
    out = []
    for r in range(sh.nrows):
        d, v = sh.cell_value(r, 0), sh.cell_value(r, col)
        if isinstance(d, float) and 1800 < d < 2100 and isinstance(v, float):
            y, m = f"{d:.2f}".split(".")
            out.append((f"{y}-{m}-01", v))
    return sorted(out)


@memo
def bis_dsr_all():
    """BIS debt service ratios, private non-financial sector. -> {country code: [(quarter start, percent)]}"""
    z = zipfile.ZipFile(io.BytesIO(http("https://data.bis.org/static/bulk/WS_DSR_csv_flat.zip")))
    rd = csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode("utf-8-sig")))
    key = lambda row, w: next((v for k, v in row.items() if k and w in k.upper()), "")
    out = {}
    for row in rd:
        if key(row, "DSR_BORROWERS").startswith("P"):
            t, v = key(row, "TIME_PERIOD"), key(row, "OBS_VALUE")
            try:
                out.setdefault(key(row, "BORROWERS_CTY")[:2], []).append((f"{t[:4]}-{3 * int(t[-1]) - 2:02d}-01", float(v)))
            except ValueError:
                continue
    if not out:
        raise RuntimeError("no private non-financial rows; columns: " + ",".join(list(rd.fieldnames or [])[:12]))
    return {k: sorted(v) for k, v in out.items()}


def bis_dsr_us():
    return bis_dsr_all()["US"]


@memo
def wikipedia_views():
    arts, tot = ["Recession", "Stock_market_crash", "Market_trend"], {}
    end = dt.date.today().strftime("%Y%m%d")
    for a in arts:
        u = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{a}/daily/20150701/{end}"
        for it in json.loads(http(u, ua="AFMX-risk-ledger-research/1.0 (AFMX.risk@gmail.com)"))["items"]:
            d = it["timestamp"]
            tot.setdefault(f"{d[:4]}-{d[4:6]}-{d[6:8]}", []).append(it["views"])
    return sorted((d, float(sum(v))) for d, v in tot.items() if len(v) == len(arts))


EDGAR_GROUPS = {
    "annual": re.compile(r"^10-?K(405|SB|SB40|T|T405)?$"), "quarterly": re.compile(r"^10-?Q(SB|T)?$"),
    "late": re.compile(r"^(NT 10-[KQ]|NTN 10[KQ])$"), "ipo": re.compile(r"^(S-1|SB-2|F-1)$"), "event": re.compile(r"^8-K$"),
    "dark": re.compile(r"^15-(12G|12B|15D)$"), "deal": re.compile(r"^(SC TO-T|SC 14D1|SC 14D9|DEFM14A|PREM14A)$"), "formd": re.compile(r"^D$")}


@memo
def edgar_counts(first_year=1996):
    """Number of filings per calendar day in each form group, from the quarterly form indexes (amendments not counted).
    -> ({group: {date: count}}, {quarter: {group: count}})"""
    form_re = re.compile(r"(\S+(?: \S+)*)\s{2,}")
    date_re = re.compile(r"\s(\d{4})-?(\d{2})-?(\d{2})\s+edgar/")
    out, seen, today = {g: {} for g in EDGAR_GROUPS}, {}, dt.date.today()
    last_y, last_q = (today.year, (today.month - 1) // 3 + 1) if not LOCAL else (first_year, 2)
    for y in range(first_year, last_y + 1):
        for q in range(1, 5):
            if (y, q) > (last_y, last_q):
                break
            try:
                text = gzip.decompress(http(f"https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/form.gz", ua=UA_SEC)).decode("latin-1")
            except Exception as e:  # noqa: BLE001
                seen[f"{y}Q{q}"] = f"missing: {type(e).__name__} {getattr(e, 'code', '')}"
                continue
            time.sleep(0.15)
            lines = text.splitlines()
            h = next(i for i, l in enumerate(lines[:40]) if l.startswith("Form Type"))
            tally = dict.fromkeys(EDGAR_GROUPS, 0)
            for l in lines[h + 2:]:
                f = form_re.match(l)
                grp = f and next((g for g, rx in EDGAR_GROUPS.items() if rx.match(f.group(1))), None)
                if not grp:
                    continue
                m = date_re.search(l)
                if m:
                    d = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
                    out[grp][d] = out[grp].get(d, 0) + 1
                    tally[grp] += 1
            seen[f"{y}Q{q}"] = tally
    return out, seen


@memo
def page_links(url):
    html = http(url).decode("utf-8", "replace")
    return sorted(set(re.findall(r"""[\w:/.~%-]+\.(?:xlsx|xls|csv|zip)""", html, flags=re.I)))[:60]


@memo
def ritter_ipos():
    """Jay Ritter's monthly IPO table. -> [(month start, number of IPOs)]"""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(http("https://site.warrington.ufl.edu/ritter/files/IPOALL.xlsx")), read_only=True, data_only=True)
    best, heads = [], []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        col = None
        for r in rows[:15]:
            cells = [str(c).lower() if c is not None else "" for c in r]
            heads.append(cells[:8])
            for want in ("net", "gross", "number"):
                hit = [i for i, c in enumerate(cells) if want in c and ("ipo" in c or "#" in c or "number" in c)]
                if hit and col is None:
                    col = hit[0]
        if col is None:
            continue
        out = []
        for r in rows:
            try:
                y, m, v = int(r[0]), int(r[1]), float(r[col])
            except (TypeError, ValueError, IndexError):
                continue
            if 1950 < y < 2100 and 1 <= m <= 12:
                out.append((f"{y:04d}-{m:02d}-01", v))
        if len(out) > len(best):
            best = out
    if len(best) < 200:
        raise RuntimeError("table not recognised; first rows: " + json.dumps(heads[:10])[:900])
    return sorted(best)


@memo
def naaim():
    """NAAIM exposure index (weekly). The file name changes every week, so the link is read from the page."""
    html = http("https://www.naaim.org/programs/naaim-exposure-index/").decode("utf-8", "replace")
    links = sorted(set(re.findall(r"""https?://[\w./%-]+\.xlsx?""", html)))
    link = next((l for l in links if "data" in l.lower() or "inception" in l.lower()), None)
    if not link:
        raise RuntimeError("no data file linked on the page; links: " + ",".join(links)[:500])
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(http(link)), read_only=True, data_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    head = [str(c).lower() if c is not None else "" for c in rows[0]]
    col = next((i for i, c in enumerate(head) if "naaim" in c or "mean" in c or "average" in c), None)
    if col is None:
        raise RuntimeError("columns not recognised: " + ",".join(head)[:300])
    out = [(r[0].date().isoformat(), float(r[col])) for r in rows[1:] if isinstance(r[0], dt.datetime) and isinstance(r[col], (int, float))]
    if len(out) < 200:
        raise RuntimeError("too few rows: " + str(len(out)) + " " + ",".join(head)[:300])
    return sorted(out)


# ------------------------------------------------------------------ putting series on the market's trading days
def asof(obs, days, lag=0, stale=None):
    """Latest observation dated on or before the trading day `lag` days earlier. NaN when there is none, or when the
    latest one is more than `stale` calendar days old (a source that stopped must not be carried forever)."""
    od, ov = [d for d, _ in obs], [v for _, v in obs]
    out = np.full(len(days), np.nan)
    for i in range(lag, len(days)):
        k = bisect.bisect_right(od, days[i - lag])
        if k:
            if stale is not None and (dt.date.fromisoformat(days[i - lag]) - dt.date.fromisoformat(od[k - 1])).days > stale:
                continue
            out[i] = ov[k - 1]
    return out


def monthly(obs, days, lag_months=2, stale=75):
    """Monthly figure dated the first of its month, usable `lag_months` after that date (2 = one full month after month end)."""
    return asof([(add_months(d, lag_months), v) for d, v in obs], days, 0, stale)


def quarterly(obs, days, lag_months=9, stale=200):
    """Quarterly figure dated the first day of its quarter, usable two quarters after the quarter ends."""
    return asof([(add_months(d, lag_months), v) for d, v in obs], days, 0, stale)
