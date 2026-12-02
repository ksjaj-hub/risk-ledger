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
TREASURY_UA = {"User-Agent": "AFMX risk ledger (https://github.com/ksjaj-hub/risk-ledger)"}  # as scripts/gov_sources.py


def treasury():
    """The yearly CSV first; when Treasury does not serve it (the market check saw the same on 2026-12-02), the
    yearly XML feed of the same table."""
    for kind, tag in (("daily_treasury_yield_curve", "par"), ("daily_treasury_real_yield_curve", "real")):
        for y in range(2013, 2026):
            url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                   f"daily-treasury-rates.csv/{y}/all?type={kind}&field_tdr_date_value={y}&page&_format=csv")
            code, raw, lm = get(url, headers=TREASURY_UA)
            if code == 200 and raw:
                save(f"treasury/{tag}-{y}.csv", url, raw, status=code)
                continue
            url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
                   f"?data={kind}&field_tdr_date_value={y}")
            code, raw, lm = get(url, headers=TREASURY_UA)
            save(f"treasury/{tag}-{y}.xml", url, raw, status=code)


# ---------- Federal Reserve: FOMC target range changes; H.8 and H.4.1 packages ----------
def fed():
    fetch("fed/openmarket.html", "https://www.federalreserve.gov/monetarypolicy/openmarket.htm")
    for y in range(2014, 2026):
        fetch(f"fed/fomc-historical-{y}.html", f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm")
    fetch("fed/fomccalendars.html", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")
    for rel, want in (("H8", re.compile(r"^Deposits, all commercial banks", re.I)), ("H41", re.compile(r"^(?!Discontinued).*Total assets.*Wednesday level", re.I))):
        url = f"https://www.federalreserve.gov/datadownload/Output.aspx?rel={rel}&filetype=zip"
        code, raw, lm = get(url)
        ext = None
        if code == 200 and raw[:2] == b"PK":
            ext = ddp_extract(raw, rel, want)
        save(f"fed/{rel.lower()}-series.csv", url, raw, status=code, extract=ext,
             note="Data Download Program, the whole release as one zip; only the series whose description matches are kept")


def ddp_extract(raw, rel, want):
    """The DDP zip holds an SDMX XML file; keep the series whose short description matches `want`, as CSV rows
    series,description,frequency,date,value. The first 6,000 characters of each XML file are kept beside it."""
    rows = ["series,description,frequency,date,value"]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for n in z.namelist():
            x = z.read(n).decode("utf-8", "replace")
            (OUT / "fed").mkdir(parents=True, exist_ok=True)
            (OUT / "fed" / f"{rel.lower()}-head-{re.sub(r'[^A-Za-z0-9.]+', '_', n)}.txt").write_text(x[:6000], encoding="utf-8")
            if not n.lower().endswith(".xml") or "struct" in n.lower():
                continue
            for m in re.finditer(r"<(\w+:)?Series\b([^>]*)>(.*?)</(\w+:)?Series>", x, re.S):
                attrs, body = m.group(2), m.group(3)
                sid = re.search(r'SERIES_NAME="([^"]+)"', attrs)
                freq = re.search(r'FREQ="([^"]+)"', attrs)
                texts = [re.sub(r"\s+", " ", t).strip() for t in re.findall(r"<(?:\w+:)?AnnotationText[^>]*>(.*?)</(?:\w+:)?AnnotationText>", body, re.S)]
                d = texts[0] if texts else ""
                if not sid or not want.search(d):
                    continue
                for o in re.finditer(r"<(?:\w+:)?Obs\b([^>]*)/?>", body):
                    tp, ov = re.search(r'TIME_PERIOD="([^"]+)"', o.group(1)), re.search(r'OBS_VALUE="([^"]+)"', o.group(1))
                    if tp and ov:
                        rows.append(",".join([sid.group(1), '"' + d.replace('"', "'") + '"', freq.group(1) if freq else "", tp.group(1), ov.group(1)]))
    return "\n".join(rows) + "\n"


def h8_table2(raw):
    """Table 2 (all commercial banks, seasonally adjusted, billions of dollars): its column heads and the Deposits row."""
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text(raw))
    t = re.sub(r"[ \t\r]+", " ", re.sub(r"<[^>]+>", " ", t))
    t = "\n".join(l.strip() for l in t.splitlines() if l.strip())
    i = t.find("Table 2. Assets and Liabilities of Commercial Banks in the United States")
    j = t.find("\nDeposits\n", i)
    if i < 0 or j < 0:
        return None
    k = t.find("\nLarge time deposits", j)
    return t[i:k if k > 0 else j + 400] + "\n"


def h8_releases():
    """Each weekly H.8 release from April 2023 to May 2024 (card 'Banking-sector stress'): the first release that
    carries a month's value is that month's decision date. Releases are on Fridays; a holiday moves one.
    Only Table 2's heads and Deposits row are kept (the page is about 670 KB); the page's sha256 is recorded."""
    for p in (OUT / "fed" / "h8").glob("*.html"):
        p.unlink()
        INDEX.pop(f"fed/h8/{p.name}", None)
    d = dt.date(2023, 3, 31)
    while d <= dt.date(2024, 5, 31):
        for off in (0, -1, 1, 3):
            day = d + dt.timedelta(days=off)
            url = f"https://www.federalreserve.gov/releases/h8/{day:%Y%m%d}/"
            code, raw, lm = get(url)
            if code == 200:
                save(f"fed/h8/{day:%Y%m%d}.txt", url, raw, last_modified=lm, extract=h8_table2(raw) or "Table 2 not found\n",
                     note="Table 2 heads and the Deposits row only")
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
        days = [d for u, (d, _) in links.items() if "/PressRelease/" in u]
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


# ---------- Release dates the APIs do not carry ----------
MTS_MONTHS = [("2019-02", "2020-05"), ("2020-08", "2021-05"), ("2024-09", "2025-11")]


def pdf_text(raw):
    import subprocess, tempfile
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(raw); f.flush()
        r = subprocess.run(["pdftotext", "-layout", "-l", "3", f.name, "-"], capture_output=True, text=True)
    return r.stdout


def mts_pdfs():
    """Each Monthly Treasury Statement as published (PDF) for the months the deficit and customs cards need: the
    first three pages are kept as text; they carry the statement's release date."""
    for a, b in MTS_MONTHS:
        y, m = map(int, a.split("-"))
        while f"{y:04d}-{m:02d}" <= b:
            for url in (f"https://fiscaldata.treasury.gov/static-data/published-reports/mts/MonthlyTreasuryStatement_{y:04d}{m:02d}.pdf",
                        f"https://www.fiscal.treasury.gov/files/reports-statements/mts/mts{m:02d}{y % 100:02d}.pdf"):
                code, raw, lm = get(url)
                if code == 200 and raw[:4] == b"%PDF":
                    save(f"mts/pdf/{y:04d}-{m:02d}.txt", url, raw, last_modified=lm, extract=pdf_text(raw),
                         note="pages 1-3 as text (pdftotext -layout)")
                    break
            else:
                save(f"mts/pdf/{y:04d}-{m:02d}.txt", url, b"", status=code)
            m += 1
            if m == 13:
                y, m = y + 1, 1


def fhfa_news():
    """FHFA news releases list, pages until mid-2023: the monthly House Price Index releases and their dates."""
    out, misses = [], 0
    for p in range(0, 120):
        url = f"https://www.fhfa.gov/news/news-release?page={p}"
        code, raw, lm = get(url)
        print("  fhfa list page", p, code, flush=True)
        if code != 200:
            misses += 1
            if misses >= 4:
                break
            time.sleep(10)
            continue
        misses = 0
        body = text(raw)
        if p == 0:
            save("fhfa/news-release-0.html", url, raw)
        items = re.findall(r'href="(/news/news-release/[^"#?]+)"[^>]*>(.*?)</a>(.{0,1500})', body, re.S)
        dates = []
        for href, title, after in items:
            t = re.sub(r"<[^>]+>|\s+", " ", title).strip()
            dm = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 20\d\d", re.sub(r"<[^>]+>", " ", after))
            dd = dt.datetime.strptime(dm.group(0), "%B %d, %Y").date().isoformat() if dm else None
            out.append({"page": p, "url": "https://www.fhfa.gov" + href, "title": t, "date": dd})
            if dd:
                dates.append(dd)
        if dates and max(dates) < "2023-06-01":
            break
    body = json.dumps(out, indent=0).encode()
    save("fhfa/news-releases.json", "https://www.fhfa.gov/news/news-release?page=N", body,
         note="links, titles and dates read from the list pages; pages are not kept")
    for x in out:
        if re.search(r"house price", x["title"], re.I) and x["date"] and "2023-06-01" <= x["date"] <= "2024-12-31":
            code, raw, lm = get(x["url"])
            t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text(raw))
            t = re.sub(r"[ \t\r]+", " ", re.sub(r"<[^>]+>", " ", t))
            t = "\n".join(l.strip() for l in t.splitlines() if l.strip())
            i = t.find(x["title"][:40])
            save(f"fhfa/release/{x['date']}.txt", x["url"], raw, status=code, extract=t[max(i, 0):max(i, 0) + 4000] + "\n",
                 note="the release's text, first 4,000 characters")


def events2():
    fetch("events/usc-3-15.html", "https://www.govinfo.gov/content/pkg/USCODE-2020-title3/html/USCODE-2020-title3-chap1-sec15.htm")
    for p in range(0, 6):
        fetch(f"events/treasury-press-debt-limit-{p}.html",
              f"https://home.treasury.gov/news/press-releases?title=debt+limit&publication-start-date=2024-11-22&publication-end-date=2025-12-31&page={p}")


def nbs_archive():
    """The NBS English list pages go back only to mid-2024. Older press release addresses are found in the Internet
    Archive's index of www.stats.gov.cn/english/PressRelease/ (used only to find addresses); each release is then
    read from www.stats.gov.cn itself and kept if its title is industrial production or 70-city prices."""
    cdx = ("https://web.archive.org/cdx/search/cdx?url=www.stats.gov.cn/english/PressRelease/&matchType=prefix"
           "&from=2014&to=2023&output=json&fl=original&filter=statuscode:200&collapse=urlkey&limit=200000")
    code, raw, lm = get(cdx)
    urls = set()
    if code == 200:
        for row in json.loads(raw)[1:]:
            m = re.search(r"/english/PressRelease/(\d{6})/t(\d{8})_(\d+)\.html?$", row[0], re.I)
            if m:
                urls.add((m.group(2), f"https://www.stats.gov.cn/english/PressRelease/{m.group(1)}/t{m.group(2)}_{m.group(3)}.html"))
    save("nbs/archive-index.json", cdx, json.dumps(sorted(urls), indent=0).encode(), status=200 if urls else code,
         note="addresses only, from the Internet Archive index; every release is read from www.stats.gov.cn")
    want = re.compile(r"industrial production|value[- ]added of (the )?industr|70 (medium|large)", re.I)
    for day, url in sorted(urls):
        if not ("20140101" <= day <= "20220630" and 9 <= int(day[6:]) <= 22):
            continue
        code, raw, lm = get(url)
        if code != 200:
            continue
        t = re.search(r"<title>(.*?)</title>", text(raw), re.S)
        title = html_unescape(re.sub(r"\s+", " ", t.group(1))).strip() if t else ""
        if want.search(title):
            body = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text(raw))
            body = re.sub(r"(?i)</t[dh]>", " | ", body)
            body = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|h\d|table)>", "\n", body)
            body = html_unescape(re.sub(r"<[^>]+>", " ", body))
            body = "\n".join(re.sub(r"[ \t\xa0]+", " ", l).strip() for l in body.splitlines() if l.strip())
            save(f"nbs/release/{day}-{re.sub(r'[^a-z0-9]+', '-', title.lower())[:60]}.txt", url, raw, extract=title + "\n" + body + "\n",
                 note="the page as text")


def html_unescape(s):
    import html
    return html.unescape(s)


def treasury_letters():
    """Treasury press releases since 22 November 2024 whose title names the debt limit (the Secretary's letters to
    Congress are published there). The press release list is built in the page from a JSON manifest; that manifest
    and the files it names are read, and the list pages are the fallback."""
    found = []
    murl = "https://home.treasury.gov/news-data/press-releases/manifest.json"
    code, raw, lm = get(murl, headers=TREASURY_UA)
    save("events/treasury-press-manifest.json", murl, raw[:BIG] if code == 200 else raw, status=code)
    items = []

    def walk(o):
        if isinstance(o, dict):
            t = next((o[k] for k in o if "title" in k.lower() and isinstance(o[k], str)), None)
            u = next((o[k] for k in o if k.lower() in ("url", "path", "link", "href") and isinstance(o[k], str)), None)
            d = next((o[k] for k in o if "date" in k.lower() and isinstance(o[k], str)), None)
            if t and u:
                items.append((d or "", u, t))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    if code == 200:
        m = json.loads(raw)
        walk(m)
        parts = sorted(set(re.findall(r'"([^"]+\.json)"', raw.decode("utf-8", "replace"))))
        for part in parts[:80]:
            purl = urllib.parse.urljoin(murl, part)
            c2, r2, _ = get(purl, headers=TREASURY_UA)
            if c2 == 200:
                try:
                    walk(json.loads(r2))
                except ValueError:
                    pass
    if not items:
        for p in range(0, 200):
            c3, r3, _ = get(f"https://home.treasury.gov/news/press-releases?page={p}", headers=TREASURY_UA)
            if c3 != 200:
                break
            body = text(r3)
            for d, href, t in re.findall(r'<time datetime="?(\d{4}-\d{2}-\d{2})[^>]*>.*?<a href="?(/news/press-releases/[a-z]{2}\d+)/?"?[^>]*>(.*?)</a>', body, re.S):
                items.append((d, href, re.sub(r"<[^>]+>", "", t)))
            ds = re.findall(r'<time datetime="?(\d{4}-\d{2}-\d{2})', body)
            if ds and max(ds) < "2024-11-15":
                break
    for d, u, t in items:
        if re.search(r"debt limit|debt ceiling|extraordinary measures", t, re.I) and (not d or d[:10] >= "2024-11-15"):
            found.append((urllib.parse.urljoin("https://home.treasury.gov/", u), t, d[:10]))
    save("events/treasury-press-list.json", murl, json.dumps(sorted(set(found)), indent=0).encode(),
         note=f"debt limit press releases among {len(items)} listed")
    for url, t, d in sorted(set(found)):
        code, raw, lm = get(url, headers=TREASURY_UA)
        body = re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", text(raw))
        body = html_unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<br\s*/?>|</(p|div|h\d)>", "\n", body)))
        body = "\n".join(re.sub(r"[ \t\xa0]+", " ", l).strip() for l in body.splitlines() if l.strip())
        i = body.find(t[:30])
        links = sorted(set(re.findall(r'href="?([^" >]+\.pdf)', text(raw))))
        save(f"events/treasury-press-{url.rstrip('/').rsplit('/', 1)[1]}.txt", url, raw, status=code,
             extract=body[max(i, 0):max(i, 0) + 5000] + "\nPDF links: " + " ".join(links) + "\n", note="text of the press release")


def h15():
    """Treasury's 10-year par (constant maturity) and 10-year real (inflation-indexed) yields as the Federal Reserve
    republishes them in H.15, for when Treasury's own files are not served."""
    url = "https://www.federalreserve.gov/datadownload/Output.aspx?rel=H15&filetype=zip"
    code, raw, lm = get(url)
    ext = ddp_extract(raw, "H15", re.compile(r"10-year", re.I)) if code == 200 and raw[:2] == b"PK" else None
    save("fed/h15-series.csv", url, raw, status=code, extract=ext,
         note="Data Download Program, the whole release as one zip; only the 10-year series are kept")


def links():
    """Open every link that theme/test1/conditions.json uses as a condition change's document or a deciding date's
    source, and check that it is served and, for a dated document, that the document shows that date."""
    cond = json.loads((ROOT / "theme" / "test1" / "conditions.json").read_text())
    want = {}
    for cards in cond["tables"].values():
        for c in cards:
            for x in c.get("changes", []):
                want.setdefault(x["doc"], set()).add(x["doc_date"])
            for x in c.get("dates", []):
                want.setdefault(x["doc"], set()).add(x["date"])
    data_pages = {u for k in cond["series"].values() for u in k.get("sources", [])}
    out = {}
    for url in sorted(want):
        fetch_url = url
        m = re.match(r"https://www.govinfo.gov/app/details/(PLAW-[^/]+)$", url)
        if m:
            fetch_url = f"https://www.govinfo.gov/metadata/pkg/{m.group(1)}/mods.xml"
        code, raw, lm = get(fetch_url, headers=TREASURY_UA if "treasury.gov" in url else None)
        body = pdf_text(raw) if raw[:4] == b"%PDF" else text(raw)
        flat = re.sub(r"\s+", " ", html_unescape(re.sub(r"<[^>]+>", " ", body)))
        found = {}
        for d in sorted(want[url]):
            y, mo, dd = map(int, d.split("-"))
            forms = [d, f"{MONTHS_EN[mo - 1]} {dd}, {y}", f"{MONTHS_EN[mo - 1]} {dd:02d}, {y}", f"{dd} {MONTHS_EN[mo - 1]} {y}",
                     f"{MONTHS_EN[mo - 1][:3]}. {dd}, {y}", f"{MONTHS_EN[mo - 1][:3]} {dd}, {y}", f"{y}/{mo:02d}/{dd:02d}"]
            found[d] = next((f for f in forms if f in flat), None)
        is_data_page = any(url.startswith(u) for u in data_pages) and not re.search(r"archives/cpi_|/h8/\d{8}/|\.pdf$", url)
        out[url] = {"opened": fetch_url, "status": code, "dates": sorted(want[url]),
                    "date_shown": found, "data_page": is_data_page}
        print("  link", code, url[:100], found, flush=True)
    # kept beside conditions.json, not in series/ (series/ is append-only once merged)
    (ROOT / "theme" / "test1" / "link-check.json").write_text(json.dumps(
        {"note": "Written by scripts/theme_test1b_fetch.py links in GitHub Actions: every document link in "
                 "theme/test1/conditions.json opened, with its status and whether it shows its date. A data page for a "
                 "daily or weekly series carries no date.", "checked_at_utc": NOW, "links": out}, indent=1) + "\n")


MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]


def fhfa_archive():
    """FHFA's news list today shows only some of the 2023-2024 monthly House Price Index releases. The releases of
    that time were published under www.fhfa.gov/Media/PublicAffairs/Pages/; their addresses are found in the Internet
    Archive's index, each is opened at fhfa.gov, and where fhfa.gov no longer serves it the Archive's copy is read.
    The release's own date line is kept."""
    cdx = ("https://web.archive.org/cdx/search/cdx?url=www.fhfa.gov/Media/PublicAffairs/Pages/&matchType=prefix"
           "&from=2023&to=2025&output=json&fl=original,timestamp&filter=statuscode:200&collapse=urlkey&limit=50000")
    code, raw, lm = get(cdx)
    rows = json.loads(raw)[1:] if code == 200 else []
    rows = [r for r in rows if re.search(r"HPI|House-Price", r[0], re.I) and not re.search(r"Quarter|Q[1-4]", r[0])]
    save("fhfa/archive-index.json", cdx, json.dumps(rows, indent=0).encode(), status=code if code != 200 else 200,
         note="addresses only, monthly House Price Index releases")
    for original, ts in rows:
        live = "https://" + re.sub(r"^https?://", "", original)
        c1, r1, _ = get(live)
        src, body = (live, r1) if c1 == 200 and b"House Price" in r1 else (f"https://web.archive.org/web/{ts}id_/{original}", None)
        if body is None:
            c1, body, _ = get(src)
            if c1 != 200:
                continue
        t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text(body))
        t = html_unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<br\s*/?>|</(p|div|h\d|span)>", "\n", t)))
        t = "\n".join(re.sub(r"[ \t\xa0]+", " ", l).strip() for l in t.splitlines() if l.strip())
        i = t.find("Washington, D.C.")
        name = re.sub(r"[^a-z0-9]+", "-", original.rsplit("/", 1)[1].lower())[:80]
        save(f"fhfa/archived/{name}.txt", src, body, extract=f"original: {live}\nlive_status: {c1}\n" + t[max(0, i - 600):max(0, i - 600) + 3000] + "\n",
             note="the release text around its date line")


GROUPS = {"bls": bls, "treasury": treasury, "fed": fed, "h8": h8_releases, "ofr": ofr, "eia": eia, "mts": mts,
          "fhfa": fhfa, "cdc": cdc, "nbs": nbs, "events": events,
          "mts_pdfs": mts_pdfs, "fhfa_news": fhfa_news, "events2": events2, "nbs_archive": nbs_archive,
          "treasury_letters": treasury_letters, "links": links, "h15": h15, "fhfa_archive": fhfa_archive}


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
    if list(names) == ["links"]:
        return
    (OUT / "index.json").write_text(json.dumps({"note": "Written by scripts/theme_test1b_fetch.py in GitHub Actions.",
                                                "files": dict(sorted(INDEX.items()))}, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
