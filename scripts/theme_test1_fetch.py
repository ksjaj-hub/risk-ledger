"""Test 1 of theme/preregistration1.json: fetch the primary sources it names, unchanged, so the past cards and the
truth can be built from files anyone can check.

- Federal Reserve Financial Stability Reports, the 'Near-Term Risks' page of each report from May 2019 to the end of
  2025 (the page that carries the box 'Salient Shocks to Financial Stability Cited in Market Outreach'). US government
  work, public domain. Saved as text with the URL and the time read.
- The Equity Market Volatility tracker and its category trackers (Baker, Bloom, Davis and Kost 2019) from
  policyuncertainty.com, CC BY 4.0. Every EMV data file linked from the EMV page is saved as it was served.

Run by .github/workflows/theme_test1.yml (this container cannot reach these sites). Nothing here computes a pick.
"""
import datetime as dt, html, json, pathlib, re, sys, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "theme" / "test1" / "sources"
UA = {"User-Agent": "AFMX research (AFMX.risk@gmail.com)"}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
FSR = "https://www.federalreserve.gov/publications/{y}-{m}-financial-stability-report-near-term-risks.htm"
EMV_PAGES = ["https://www.policyuncertainty.com/EMV_monthly.html", "https://www.policyuncertainty.com/index.html"]


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, b""
            err = e
        except Exception as e:  # network errors are retried, then reported
            err = e
        time.sleep(3 * (i + 1))
    print(f"failed: {url}: {err}", file=sys.stderr)
    return None, b""


def text_of(raw):
    s = raw.decode("utf-8", "replace")
    s = re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|h[1-6]|table|caption)>", "\n", s)
    s = re.sub(r"(?i)</t[dh]>", " | ", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    lines = [re.sub(r"[ \t\xa0]+", " ", l).strip() for l in s.splitlines()]
    return "\n".join(l for l in lines if l)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    index = {"read_at_utc": now, "fsr": [], "emv": []}
    for y in range(2019, 2026):
        for mi, m in enumerate(MONTHS):
            url = FSR.format(y=y, m=m)
            if y == 2019 and mi < 4:
                continue
            code, raw = get(url)
            if code != 200:
                continue
            name = f"fsr-{y}-{mi + 1:02d}.txt"
            (OUT / name).write_text(f"source: {url}\nread_at_utc: {now}\n\n" + text_of(raw) + "\n", encoding="utf-8")
            index["fsr"].append({"report": f"{y}-{mi + 1:02d}", "url": url, "file": name})
            print("fsr", y, m)
    # later reports moved to other addresses: follow the report list and each report's own link to its near-term risks page
    seen = {x["url"] for x in index["fsr"]}
    code, raw = get("https://www.federalreserve.gov/publications/financial-stability-report.htm")
    reports = sorted({urllib.request.urljoin("https://www.federalreserve.gov/", h) for h in re.findall(r'href="([^"]+)"', raw.decode("utf-8", "replace"))
                      if re.search(r"financial-stability-report", h, re.I) and re.search(r"20(19|2[0-5])", h)}) if code == 200 else []
    for rep in reports:
        c2, r2 = get(rep)
        if c2 != 200:
            continue
        body = r2.decode("utf-8", "replace")
        cands = [rep] if re.search(r"near-term", rep, re.I) else [urllib.request.urljoin(rep, h) for h in re.findall(r'href="([^"]+)"', body) if re.search(r"near-term", h, re.I)]
        for url in dict.fromkeys(cands):
            if url in seen:
                continue
            c3, r3 = (c2, r2) if url == rep else get(url)
            if c3 != 200 or b"Salient Shocks" not in r3:
                continue
            m = re.search(r"(20\d\d)[-_/]?(" + "|".join(MONTHS) + ")", url, re.I) or re.search(r"(" + "|".join(MONTHS) + r")[-_ ]?(20\d\d)", url + " " + text_of(r3)[:400], re.I)
            if not m:
                print("no date for", url); continue
            g = [x.lower() for x in m.groups()]
            y, mon = (g[0], g[1]) if g[0].isdigit() else (g[1], g[0])
            key = f"{y}-{MONTHS.index(mon) + 1:02d}"
            if key < "2019-05" or any(x["report"] == key for x in index["fsr"]):
                continue
            name = f"fsr-{key}.txt"
            (OUT / name).write_text(f"source: {url}\nread_at_utc: {now}\n\n" + text_of(r3) + "\n", encoding="utf-8")
            index["fsr"].append({"report": key, "url": url, "file": name}); seen.add(url)
            print("fsr", key, url)
    # the full report as published (PDF): its file name carries the publication date; saved as text with the PDF's sha256
    import hashlib, subprocess, tempfile
    index["fsr_pdf"] = []
    for url in reports:
        m = re.search(r"financial-stability-report-(\d{4})(\d{2})(\d{2})?\.pdf$", url)
        if not m or f"{m[1]}-{m[2]}" < "2019-05":
            continue
        c4, r4 = get(url)
        if c4 != 200:
            continue
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(r4); f.flush()
            txt = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True, check=True).stdout
        name = f"fsr-pdf-{m[1]}-{m[2]}.txt"
        (OUT / name).write_text(f"source: {url}\nsha256: {hashlib.sha256(r4).hexdigest()}\nread_at_utc: {now}\n\n{txt}", encoding="utf-8")
        index["fsr_pdf"].append({"report": f"{m[1]}-{m[2]}", "published": f"{m[1]}-{m[2]}-{m[3]}" if m[3] else None, "url": url, "file": name})
        print("fsr pdf", name)
    index["fsr"].sort(key=lambda x: x["report"])
    index["fsr_list_pages"] = reports
    links = set()
    for page in EMV_PAGES:
        code, raw = get(page)
        if code != 200:
            continue
        for href in re.findall(r'href="([^"]+)"', raw.decode("utf-8", "replace")):
            if re.search(r"EMV", href, re.I) and re.search(r"\.(xlsx?|csv)$", href, re.I):
                links.add(urllib.request.urljoin(page, href))
    (OUT / "emv").mkdir(exist_ok=True)
    for url in sorted(links):
        code, raw = get(url)
        if code != 200:
            continue
        name = url.rsplit("/", 1)[1]
        (OUT / "emv" / name).write_bytes(raw)
        index["emv"].append({"url": url, "file": "emv/" + name, "bytes": len(raw)})
        print("emv", name, len(raw))
    (OUT / "index.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    if not index["fsr"] or not index["emv"]:
        raise SystemExit("a source could not be read; see the log")


if __name__ == "__main__":
    main()
