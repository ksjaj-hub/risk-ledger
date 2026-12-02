#!/usr/bin/env python3
"""Which of the page's sectors a company belongs to, for the ticker box on the home page. Writes aids/tickers.json.

Nothing here is AFMX's judgment. Two public definitions are joined:
  - the industry code (SIC) the SEC lists for each company (data.sec.gov/submissions), and
  - Kenneth R. French's SIC ranges for his 49 industries (Siccodes49), the same industries the page's sectors are
    averages of (sensitivity/sectors.json meta.sectors).
A company whose French industry is in none of the page's 11 sectors gets no sector, and the page says so.

Companies: the first TOP entries of the SEC's company list, every other share class of those companies (same CIK),
every ticker a card names (aids/reading.json exposure) and the tickers listed by hand in aids/tickers_extra.json
(large foreign names the SEC list ranks low), where the SEC list knows them. A fund has no SIC: it is kept with an
empty code and the page says it has no industry.

  python scripts/ticker_sectors.py              # fetch and rewrite aids/tickers.json
  python scripts/ticker_sectors.py --selftest   # parsing and joining, no network
  python scripts/ticker_sectors.py --check      # the saved file agrees with the saved definitions, no network

SEC fair access: declared User-Agent, under 6 requests a second.
"""
import gzip, io, json, os, re, sys, time, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "aids" / "tickers.json"
UA = os.environ.get("SEC_USER_AGENT") or "AFMX risk-ledger AFMX.risk@gmail.com"
FRENCH = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Siccodes49.zip"
SEC_LIST = "https://www.sec.gov/files/company_tickers.json"
SEC_SUB = "https://data.sec.gov/submissions/CIK{:010d}.json"
TOP = 500
GAP = 0.2
_last = [0.0]


def get(url, tries=4):
    for k in range(tries):
        wait = GAP - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                raw = r.read()
                return gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw
        except Exception:  # noqa: BLE001
            if k == tries - 1:
                raise
            time.sleep(2 ** k * 2)


def parse_french(text):
    """Siccodes49.txt -> ([[first, last, short name], ...] in file order, {short name: French's long name})."""
    out, name, names = [], None, {}
    for line in text.splitlines():
        h = re.match(r"^\s*(\d{1,2})\s+([A-Za-z]+)\s+\S", line)
        r = re.match(r"^\s+(\d{4})-(\d{4})\b", line)
        if h:
            name = h.group(2)
            names[name] = line.split(None, 2)[2].strip()
        elif r and name:
            out.append([int(r.group(1)), int(r.group(2)), name])
    return out, names


def sectors_of():
    """French industry short name -> the page's sector id."""
    m = json.loads((ROOT / "sensitivity" / "sectors.json").read_text())["meta"]["sectors"]
    return {ind: s for s, inds in m.items() for ind in inds}


def industry(sic, ranges):
    for a, b, name in ranges:
        if a <= sic <= b:
            return name
    return "Other"  # French's last industry is everything his ranges do not name


def join(sic, ranges, sec_of):
    ind = industry(int(sic), ranges) if str(sic).isdigit() else None
    return ind, sec_of.get(ind)


def selftest():
    sample = """ 1 Agric  Agriculture
          0100-0199 Agricultural production - crops
          0200-0299 Agricultural production - livestock

37 Chips  Electronic Equipment
          3622-3622 Industrial controls
          3661-3666 Communications equipment
          3669-3679 Electronic components

45 Banks  Banking
          6000-6000 Depository institutions
          6020-6029 Commercial banks

49 Other  Almost Nothing
          4950-4959 Sanitary services
"""
    rg, nm = parse_french(sample)
    assert nm["Chips"] == "Electronic Equipment" and nm["Other"] == "Almost Nothing", nm
    assert len(rg) == 8 and rg[0] == [100, 199, "Agric"] and rg[-1] == [4950, 4959, "Other"], rg
    so = sectors_of()
    assert set(so.values()) == set(json.loads((ROOT / "aids" / "reading.json").read_text())["sector_names"]), "sector ids differ from the page's"
    assert join("6021", rg, so) == ("Banks", "financials")
    assert join("3674", rg, so) == ("Chips", "technology")
    assert join("0111", rg, so) == ("Agric", None)       # a French industry outside the page's 11 sectors
    assert join("9999", rg, so) == ("Other", None)       # no range names it
    assert join("", rg, so) == (None, None)              # funds and filers without a code
    print("ticker_sectors selftest passed")


def check():
    d = json.loads(OUT.read_text())
    so, rg = sectors_of(), d["french_ranges"]
    bad = [t for t, c in d["companies"].items() if tuple(join(c["sic"], rg, so)) != (c["ind"], c["sector"])]
    if bad:
        sys.exit("aids/tickers.json does not follow from its own definitions: " + ", ".join(bad[:8]))
    print(f"aids/tickers.json: {len(d['companies'])} companies agree with the saved SIC ranges and sectors")


def main():
    with zipfile.ZipFile(io.BytesIO(get(FRENCH))) as z:
        ranges, names = parse_french(z.read(z.namelist()[0]).decode("latin-1"))
    if len({r[2] for r in ranges}) not in (48, 49):  # 49 industries; the last, Other, has ranges in some editions only
        sys.exit(f"Siccodes49 read as {len({r[2] for r in ranges})} industries, not 49")
    so = sectors_of()
    missing = sorted(set(so) - {r[2] for r in ranges})
    if missing:
        sys.exit("industries the page's sectors use but the French file does not name: " + ", ".join(missing))
    lst = list(json.loads(get(SEC_LIST)).values())
    named = {t for v in json.loads((ROOT / "aids" / "reading.json").read_text())["exposure"].values() for t in v}
    named |= set(json.loads((ROOT / "aids" / "tickers_extra.json").read_text())["tickers"])
    top_ciks = {x["cik_str"] for x in lst[:TOP]}
    pick = lst[:TOP] + [x for x in lst[TOP:] if x["ticker"] in named or x["cik_str"] in top_ciks]
    sic_of, companies = {}, {}
    for x in pick:
        cik = int(x["cik_str"])
        if cik not in sic_of:
            sub = json.loads(get(SEC_SUB.format(cik)))
            sic_of[cik] = (str(sub.get("sic") or ""), sub.get("sicDescription") or "")
        sic, desc = sic_of[cik]
        ind, sector = join(sic, ranges, so)
        companies[x["ticker"]] = {"name": x["title"], "cik": cik, "sic": sic, "sic_name": desc, "ind": ind, "sector": sector}
    out = {
        "note": "Written by scripts/ticker_sectors.py; do not edit by hand. sector is null where French's industry for the SEC's code is in none of the page's sectors.",
        "read_on": time.strftime("%Y-%m-%d", time.gmtime()),
        "sources": [SEC_LIST, "https://data.sec.gov/submissions/", FRENCH],
        "french_ranges": ranges,
        "french_names": names,
        "companies": companies,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    n = sum(1 for c in companies.values() if c["sector"])
    print(f"wrote aids/tickers.json: {len(companies)} companies, {n} with a sector")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--check" in sys.argv:
        check()
    else:
        main()
