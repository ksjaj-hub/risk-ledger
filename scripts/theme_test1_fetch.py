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
