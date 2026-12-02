#!/usr/bin/env python3
"""Test 1b (theme/preregistration2.json): fetch the official series and documents that
theme/test1/conditions-method.md names, unchanged, into theme/test1/series/.

Each file is saved as the agency served it, with its URL, sha256 and the time read in theme/test1/series/index.json.
A file over 4 MB is not kept; the rows the method needs are cut from it and saved, with the whole file's sha256.
Nothing here computes a condition or a pick (scripts/theme_test1b_conditions.py does, from these files).

Run by .github/workflows/theme_test1b_data.yml: this container cannot reach the agencies. Standard library only.

  python scripts/theme_test1b_fetch.py              fetch everything
  python scripts/theme_test1b_fetch.py NAME ...     fetch only the named groups (see GROUPS)
"""
import datetime as dt, hashlib, io, json, pathlib, re, sys, time, urllib.error, urllib.parse, urllib.request, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "theme" / "test1" / "series"
UA = {"User-Agent": "AFMX research AFMX.risk@gmail.com"}
BIG = 4_000_000
NOW = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
INDEX = {}


def get(url, data=None, headers=None, tries=3):
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=UA | (headers or {}))
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.status, r.read(), r.headers.get("Last-Modified")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                return e.code, b"", None
            err = e
        except Exception as e:  # network errors are retried, then reported
            err = e
        time.sleep(4 * (i + 1))
    print(f"  failed {url[:120]}: {err}", flush=True)
    return None, b"", None


def save(name, url, raw, status=200, note=None, last_modified=None, extract=None):
    """Keep the file as served (or, over BIG, the extract) and record it."""
    rec = {"url": url, "status": status, "read_at_utc": NOW, "bytes": len(raw),
           "sha256": hashlib.sha256(raw).hexdigest() if raw else None}
    if last_modified:
        rec["last_modified"] = last_modified
    if note:
        rec["note"] = note
    if status == 200 and raw:
        path = OUT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if extract is not None:
            path.write_text(extract, encoding="utf-8")
            rec["kept"] = "extract"
        elif len(raw) > BIG:
            rec["kept"] = "nothing: over 4 MB and no extract"
        else:
            path.write_bytes(raw)
            rec["kept"] = "as served"
        rec["file"] = name
    INDEX[name] = rec
    print(f"  {status} {name} {len(raw)} bytes", flush=True)
    return rec


def fetch(name, url, **kw):
    code, raw, lm = get(url)
    save(name, url, raw, status=code, last_modified=lm, **kw)
    return code, raw


def text(raw):
    return raw.decode("utf-8", "replace")


# ---------- BLS: CPI-U all items and energy (not seasonally adjusted, never revised), and the release archive ----------
def bls():
    for a, b in ((2012, 2019), (2020, 2025)):
        body = json.dumps({"seriesid": ["CUUR0000SA0", "CUUR0000SA0E"], "startyear": str(a), "endyear": str(b)}).encode()
        url = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
        code, raw, lm = get(url, data=body, headers={"Content-Type": "application/json"})
        save(f"bls/cpi-{a}-{b}.json", url + f" (POST CUUR0000SA0, CUUR0000SA0E, {a}-{b})", raw, status=code)
    # every CPI release is kept under /news.release/archives/cpi_MMDDYYYY.htm; this page lists them
    fetch("bls/cpi-archive.html", "https://www.bls.gov/bls/news-release/cpi.htm")


# ---------- Treasury: daily par yield curve and real yield curve ----------
def treasury():
    for kind, tag in (("daily_treasury_yield_curve", "par"), ("daily_treasury_real_yield_curve", "real")):
        for y in range(2013, 2026):
            fetch(f"treasury/{tag}-{y}.csv", "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                  f"daily-treasury-rates.csv/{y}/all?type={kind}&field_tdr_date_value={y}&page&_format=csv")


# ---------- Federal Reserve: FOMC target range changes; H.8 and H.4.1 packages ----------
def fed():
    fetch("fed/openmarket.html", "https://www.federalreserve.gov/monetarypolicy/openmarket.htm")
    for y in range(2014, 2026):
        fetch(f"fed/fomc-historical-{y}.html", f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm")
    fetch("fed/fomccalendars.html", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")
    for rel, want in (("H8", re.compile(r"Deposits", re.I)), ("H41", re.compile(r"Total assets", re.I))):
        url = f"https://www.federalreserve.gov/datadownload/Output.aspx?rel={rel}&filetype=zip"
        code, raw, lm = get(url)
        ext = None
        if code == 200 and raw[:2] == b"PK":
            ext = ddp_extract(raw, rel, want)
        save(f"fed/{rel.lower()}-series.csv", url, raw, status=code, extract=ext,
             note="Data Download Program, the whole release as one zip; only the series whose description matches are kept")


def ddp_extract(raw, rel, want):
    """The DDP zip holds an SDMX XML file; keep series whose descriptions match `want`, as CSV rows
    series,description,unit,frequency,date,value."""
    rows = ["series,description,frequency,date,value"]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for n in z.namelist():
            if not n.lower().endswith(".xml") or "struct" in n.lower():
                continue
            x = z.read(n).decode("utf-8", "replace")
            for m in re.finditer(r"<kf:Series\b([^>]*)>(.*?)</kf:Series>", x, re.S):
                attrs, body = m.group(1), m.group(2)
                sid = re.search(r'SERIES_NAME="([^"]+)"', attrs)
                desc = re.search(r'<common:Description[^>]*>(.*?)</common:Description>', body, re.S)
                freq = re.search(r'FREQ="([^"]+)"', attrs)
                d = (desc.group(1) if desc else "").replace("\n", " ").strip()
                if not sid or not want.search(d):
                    continue
                for o in re.finditer(r'<frb:Obs\b[^>]*?TIME_PERIOD="([^"]+)"[^>]*?OBS_VALUE="([^"]+)"', body):
                    rows.append(",".join([sid.group(1), '"' + d.replace('"', "'") + '"', freq.group(1) if freq else "", o.group(1), o.group(2)]))
                for o in re.finditer(r'<frb:Obs\b[^>]*?OBS_VALUE="([^"]+)"[^>]*?TIME_PERIOD="([^"]+)"', body):
                    rows.append(",".join([sid.group(1), '"' + d.replace('"', "'") + '"', freq.group(1) if freq else "", o.group(2), o.group(1)]))
    return "\n".join(rows) + "\n"


def h8_releases():
    """Each weekly H.8 release from April 2023 to May 2024 (card 'Banking-sector stress'): the first release that
    carries a month's value is that month's decision date. Releases are on Fridays; a holiday moves one."""
    d = dt.date(2023, 3, 31)
    while d <= dt.date(2024, 5, 31):
        for off in (0, -1, 1, 3):
            day = d + dt.timedelta(days=off)
            code, raw, lm = get(f"https://www.federalreserve.gov/releases/h8/{day:%Y%m%d}/")
            if code == 200:
                save(f"fed/h8/{day:%Y%m%d}.html", f"https://www.federalreserve.gov/releases/h8/{day:%Y%m%d}/", raw, last_modified=lm)
                break
        d += dt.timedelta(days=7)


# ---------- OFR Financial Stress Index (daily, with its five categories) ----------
def ofr():
    fetch("ofr/fsi.csv", "https://www.financialresearch.gov/financial-stress-index/data/fsi.csv")


# ---------- EIA Brent spot, daily ----------
def eia():
    fetch("eia/brent-daily.html", "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=RBRTE&f=D")


# ---------- Monthly Treasury Statement (Fiscal Data): deficit and customs duties; release calendar ----------
def mts():
    base = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/mts/"
    for table, keep in (("mts_table_1", None), ("mts_table_4", re.compile(r"customs", re.I))):
        rows, urls, shas = [], [], []
        for page in range(1, 20):
            url = (base + table + "?filter=record_date:gte:2012-01-01&sort=record_date&format=json"
                   f"&page[size]=10000&page[number]={page}")
            code, raw, lm = get(url)
            if code != 200:
                break
            urls.append(url); shas.append(hashlib.sha256(raw).hexdigest())
            d = json.loads(raw)
            rows += [r for r in d["data"] if keep is None or keep.search(r.get("classification_desc") or "")]
            if page >= int(d.get("meta", {}).get("total-pages", 1)):
                break
        body = json.dumps({"urls": urls, "sha256_of_pages": shas, "rows": rows}, indent=0).encode()
        save(f"mts/{table}.json", urls[0] if urls else base + table, body, status=200 if rows else None,
             note=None if keep is None else "only rows whose classification names customs duties")
    # Fiscal Data's own release calendar (dates each dataset was or will be published)
    fetch("mts/release-calendar.json", "https://api.fiscaldata.treasury.gov/services/calendar/release")


# ---------- FHFA House Price Index, monthly; release dates ----------
def fhfa():
    for i, url in enumerate(["https://www.fhfa.gov/hpi/download/monthly/hpi_master.csv",
                             "https://www.fhfa.gov/hpi/download/monthly/hpi_po_monthly_hist.xls",
                             "https://www.fhfa.gov/DataTools/Downloads/Documents/HPI/HPI_PO_monthly_hist.xls"]):
        code, raw, lm = get(url)
        ext = None
        if code == 200 and url.endswith(".csv") and len(raw) > BIG:
            lines = text(raw).splitlines()
            ext = "\n".join([lines[0]] + [l for l in lines[1:] if ",USA or Census Division," in l or "United States" in l]) + "\n"
        save(f"fhfa/hpi-{i}" + (".csv" if url.endswith(".csv") else ".xls"), url, raw, status=code, last_modified=lm, extract=ext)
        if code == 200:
            break
    for url in ["https://www.fhfa.gov/data/hpi/release-schedule", "https://www.fhfa.gov/hpi/release-schedule",
                "https://www.fhfa.gov/news?f%5B0%5D=news_type%3ANews%20Release&search_api_fulltext=house%20price%20index"]:
        name = "fhfa/" + re.sub(r"[^a-z0-9]+", "-", urllib.parse.urlparse(url).path.strip("/").lower()) + ".html"
        fetch(name, url)


# ---------- CDC weekly COVID-19 cases by state ----------
def cdc():
    fetch("cdc/weekly-cases.csv", "https://data.cdc.gov/resource/pwn4-m3yp.csv?$select=state,start_date,end_date,new_cases"
          "&$limit=100000&$order=end_date")


# ---------- NBS (China): English press releases for industrial value added and 70-city prices ----------
NBS = "https://www.stats.gov.cn/english/PressRelease/"


def nbs():
    links = {}
    for p in range(0, 200):
        url = NBS + ("index.html" if p == 0 else f"index_{p}.html")
        code, raw, lm = get(url)
        if code != 200:
            print("  nbs list stops at", p)
            break
        body = text(raw)
        found = re.findall(r'<a[^>]+href="([^"]+t(20\d{6})_\d+\.html)"[^>]*>(.*?)</a>', body, re.S)
        if p < 3 or p % 10 == 0:
            save(f"nbs/list-{p}.html", url, raw)
        for href, day, title in found:
            t = re.sub(r"<[^>]+>|\s+", " ", title).strip()
            links[urllib.parse.urljoin(url, href)] = (day, t)
        days = [d for d, _ in links.values()]
        if days and min(days) < "20140101":
            break
    keep = {u: v for u, v in links.items()
            if re.search(r"industrial production|value[- ]added of (the )?industr|70 (medium|large)|70 large", v[1], re.I)
            and "20140101" <= v[0] <= "20220630"}
    (OUT / "nbs").mkdir(parents=True, exist_ok=True)
    INDEX["nbs/list.json"] = {"note": "every press release link read from the NBS English press release list", "read_at_utc": NOW,
                             "links": len(links)}
    (OUT / "nbs" / "list.json").write_text(json.dumps(sorted([[v[0], v[1], u] for u, v in links.items()]), indent=0) + "\n")
    for u, (day, t) in sorted(keep.items(), key=lambda x: x[1][0]):
        fetch(f"nbs/release/{day}-{re.sub(r'[^a-z0-9]+', '-', t.lower())[:60]}.html", u)


# ---------- Event documents (Table B cards 9, 11, 22, 26 and card 9 in Table A) ----------
def events():
    # card 9: the joint session that counted the electoral votes (Congressional Record, 6 January 2021)
    fetch("events/crec-2021-01-06-mods.xml", "https://www.govinfo.gov/metadata/pkg/CREC-2021-01-06/mods.xml")
    fetch("events/usc-3-15.html", "https://uscode.house.gov/view.xhtml?req=granuleid:USC-prelim-title3-section15&num=0&edition=prelim")
    # card 11: public laws of the 116th Congress after 9 November 2020
    for n in range(200, 284):
        fetch(f"events/plaw-116-{n}-mods.xml", f"https://www.govinfo.gov/metadata/pkg/PLAW-116publ{n}/mods.xml")
    # card 22: Federal Register final rules naming China, 8 May to 20 October 2023 (BIS export controls; Treasury investment)
    for ag in ("industry-and-security-bureau", "investment-security-office", "treasury-department"):
        fetch(f"events/fr-rules-{ag}-2023.json", "https://www.federalregister.gov/api/v1/documents.json?per_page=1000&order=oldest"
              f"&conditions[type][]=RULE&conditions[agencies][]={ag}&conditions[term]=China"
              "&conditions[publication_date][gte]=2023-05-08&conditions[publication_date][lte]=2023-10-20"
              "&fields[]=title&fields[]=publication_date&fields[]=html_url&fields[]=document_number&fields[]=abstract&fields[]=type")
    # card 26: Treasury debt limit page (letters to Congress) and public laws of the 119th Congress
    fetch("events/treasury-debt-limit.html", "https://home.treasury.gov/policy-issues/financial-markets-financial-institutions-and-fiscal-service/debt-limit")
    for n in range(1, 60):
        fetch(f"events/plaw-119-{n}-mods.xml", f"https://www.govinfo.gov/metadata/pkg/PLAW-119publ{n}/mods.xml")
    for n in range(100, 160):
        fetch(f"events/plaw-118-{n}-mods.xml", f"https://www.govinfo.gov/metadata/pkg/PLAW-118publ{n}/mods.xml")


GROUPS = {"bls": bls, "treasury": treasury, "fed": fed, "h8": h8_releases, "ofr": ofr, "eia": eia, "mts": mts,
          "fhfa": fhfa, "cdc": cdc, "nbs": nbs, "events": events}


def main(names):
    OUT.mkdir(parents=True, exist_ok=True)
    old = json.loads((OUT / "index.json").read_text()) if (OUT / "index.json").exists() else {}
    INDEX.update(old.get("files", {}))
    for n in names or GROUPS:
        print("==", n, flush=True)
        try:
            GROUPS[n]()
        except Exception as e:  # one group failing must not stop the others; it is recorded
            print(f"  group {n} failed: {type(e).__name__} {e}", flush=True)
            INDEX[f"_failed/{n}"] = {"error": f"{type(e).__name__} {e}"[:300], "read_at_utc": NOW}
        else:
            INDEX.pop(f"_failed/{n}", None)
    (OUT / "index.json").write_text(json.dumps({"note": "Written by scripts/theme_test1b_fetch.py in GitHub Actions.",
                                                "files": dict(sorted(INDEX.items()))}, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
