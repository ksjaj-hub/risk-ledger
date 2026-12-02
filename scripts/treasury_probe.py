#!/usr/bin/env python3
"""Find out why home.treasury.gov answers 404 to the market check's yield file requests (since 2026-12-01).
Tries each address and user agent, prints status, final URL, content type and the first bytes. Reads nothing else."""
import json, re, sys, urllib.error, urllib.request

AGENTS = {"repo": "AFMX risk ledger (https://github.com/ksjaj-hub/risk-ledger)",
          "email": "AFMX research AFMX.risk@gmail.com",
          "none": None,
          "browser": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"}
B = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
URLS = [
    B + "daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv",
    B + "daily-treasury-rates.csv/2021/all?type=daily_treasury_yield_curve&field_tdr_date_value=2021&page&_format=csv",
    B + "daily-treasury-rates.csv/all/2026?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv",
    B + "daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&_format=csv",
    B + "pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=2026",
    B + "pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month=202611",
    B + "TextView?type=daily_treasury_yield_curve&field_tdr_date_value=2026",
    B,
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_real_yield_curve&field_tdr_date_value=2026",
    "https://home.treasury.gov/",
]


def probe(url, ua):
    h = {"User-Agent": ua} if ua else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r:
            body = r.read()
            return r.status, r.geturl(), r.headers.get("Content-Type"), body
    except urllib.error.HTTPError as e:
        return e.code, url, e.headers.get("Content-Type"), e.read(1500)
    except Exception as e:  # network errors are reported, not retried
        return None, url, None, str(e).encode()


def main():
    links = set()
    for url in URLS:
        for name, ua in AGENTS.items():
            if url != URLS[0] and name not in ("repo", "browser"):
                continue
            code, final, ctype, body = probe(url, ua)
            print(f"{code} [{name}] {url}\n    -> {final} {ctype}\n    {body[:300]!r}\n", flush=True)
            if code == 200 and b"<html" in body.lower():
                links |= set(re.findall(rb'href=["\']?([^"\' >]*(?:csv|xml|CSV|XML|download|_format|data-chart-center)[^"\' >]*)', body))
                print(f"    {len(body)} bytes, {body.lower().count(b'<tr')} table rows, first row:",
                      re.sub(rb"<[^>]+>|\s+", b" ", (re.findall(rb"<tr.*?</tr>", body, re.S) or [b""])[1 if body.count(b"<tr") > 1 else 0])[:300])
    code, final, ctype, body = probe(URLS[6], AGENTS["repo"])
    t = body.decode("utf-8", "replace")
    print("TextView scripts:", *sorted(set(re.findall(r"<script[^>]*src=[\"']?([^\"' >]+)", t))), sep="\n  ")
    print("TextView urls:", *sorted(set(re.findall(r"(?:https?:)?//[A-Za-z0-9.-]+/[^\"' <>)]*|/[A-Za-z0-9_-]+/[^\"' <>)]*(?:api|json|csv|xml|data)[^\"' <>)]*", t)))[:120], sep="\n  ")
    for m in re.finditer(r"(?i)yield|par curve|download|fetch\(|api", t):
        print("  ctx:", re.sub(r"\s+", " ", t[max(0, m.start() - 150):m.start() + 150]))
        if m.start() > 0 and len(t) and m.start() > 70000:
            break
    for m in re.finditer(r"data-dfu[\w-]*=(\"[^\"]*\"|'[^']*'|[^\s>]+)", t):
        print("  attr:", m.group(0)[:600])
    for m in re.finditer(r"<script(?![^>]*src)[^>]*>(.*?)</script>", t, re.S):
        if "dfu" in m.group(1) or "archive" in m.group(1).lower():
            print("  inline:", m.group(1)[:3000])
    base = re.search(r"data-dfu-textview-api-base=[\"']?([^\"' >]+)", t)
    if base:
        b = base.group(1)
        b = b if b.startswith("http") else "https://home.treasury.gov" + ("" if b.startswith("/") else "/") + b
        for path in ("manifest.json", "daily_treasury_yield_curve/current.json", "daily_treasury_real_yield_curve/current.json"):
            code, final, ctype, mb = probe(b.rstrip("/") + "/" + path, AGENTS["repo"])
            print("API", code, final, ctype, len(mb), mb[:400])
            if path == "manifest.json" and code == 200:
                man = json.loads(mb)
                paths = [a["path"] for a in man["artifacts"]]
                print("MANIFEST", len(paths), "artifacts:", *[x for x in paths if "yield" in x or "all" in x][:200], sep="\n  ")
                for x in [x for x in paths if x.endswith(".csv") and ("par-yield" in x or "par-real" in x or "yield" in x)][:4] + \
                         [x for x in paths if x.endswith((".csv",)) and "2021" in x][:2]:
                    code2, _, ct2, cb = probe("https://home.treasury.gov" + x, AGENTS["repo"])
                    print("CSV", code2, x, ct2, len(cb), cb[:300])
    for js in re.findall(r"<script[^>]*src=[\"']?(/resource-center/[^\"' >]+\.js)", t):
        code, final, ctype, jb = probe("https://home.treasury.gov" + js, AGENTS["repo"])
        j = jb.decode("utf-8", "replace")
        print("JS", code, len(j))
        print("JS strings:", *sorted(set(re.findall(r"[\"'`]([^\"'`]*(?:/|\.csv|\.xml|\.json|api|_format)[^\"'`]*)[\"'`]", j)))[:150], sep="\n  ")
        for m in re.finditer(r"fetch\(|XMLHttpRequest|\.csv|\.json|_format", j):
            print("  jsctx:", j[max(0, m.start() - 200):m.start() + 200].replace("\n", " "))
    code, final, ctype, xb = probe("https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/interest-rate-xml-files", AGENTS["repo"])
    x = xb.decode("utf-8", "replace")
    print("XML page", code, len(x))
    for m in re.finditer(r"(?i)href=[\"']?([^\"' >]*(?:xml|csv|feed|odata|data)[^\"' >]*)", x):
        print("  xmlpage link:", m.group(1))
    i = x.find("<main")
    print("  xmlpage text:", re.sub(r"<[^>]+>|\s+", " ", x[i:i + 6000])[:2500])
    print("links seen:", *sorted(links)[:80], sep="\n  ")
    import io, zipfile
    code, final, ctype, body = probe("https://www.federalreserve.gov/datadownload/Output.aspx?rel=H15&filetype=zip", AGENTS["repo"])
    print("H.15 zip", code, ctype, len(body))


if __name__ == "__main__":
    sys.exit(main())
