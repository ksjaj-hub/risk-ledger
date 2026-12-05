#!/usr/bin/env python3
"""Which of the page's sectors a company belongs to, for the ticker box on the home page. Writes aids/tickers.json.

Nothing here is AFMX's judgment. Two public definitions are joined:
  - the industry code (SIC) the SEC lists for each company (data.sec.gov/submissions), and
  - Kenneth R. French's SIC ranges for his 49 industries (Siccodes49), the same industries the page's sectors are
    averages of (sensitivity/sectors.json meta.sectors).
A company whose French industry is in none of the page's 11 sectors gets no sector, and the page says so.

Companies: the first TOP entries of the SEC's company list; the FLOAT_TOP US-listed companies (NYSE, Nasdaq, Cboe, Texas Stock Exchange) with
the largest public float, the market value of non-affiliate shares each domestic filer states on its 10-K cover
(XBRL dei:EntityPublicFloat, read from the SEC's frames API); every other share class of those companies (same CIK);
every ticker a card names (aids/reading.json exposure) and the tickers listed by hand in aids/tickers_extra.json
(large foreign names the SEC list ranks low), where the SEC list knows them. A fund has no SIC: it is kept with an
empty code and the page says it has no industry.

The SEC list's own order mixes in foreign ADRs and is not a size ranking, so it alone left out about 160 large US
companies (2026-12-04). The float figure is the company's own, up to 18 months old, and a few filers tag it in the
wrong unit (a $7 billion company stating $6.8 trillion). plausible() drops a float that the company's place on the SEC
list cannot support; the dropped ones are written to the file so they can be read.

  python scripts/ticker_sectors.py              # fetch and rewrite aids/tickers.json
  python scripts/ticker_sectors.py --saved-french   # the same, reusing the French ranges already in the file
  python scripts/ticker_sectors.py --assign     # only re-apply aids/industry_sectors.json to the saved file, no network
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
SEC_EXCH = "https://www.sec.gov/files/company_tickers_exchange.json"
SEC_FLOAT = "https://data.sec.gov/api/xbrl/frames/dei/EntityPublicFloat/USD/CY{}Q{}I.json"
TOP = 500
FLOAT_TOP = 500
FLOAT_MAX_AGE = 550   # days: a 10-K states the float at the end of its second fiscal quarter, so a current one can be ~15 months old
US_EXCH = ("NYSE", "Nasdaq", "CBOE", "TXSE")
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


def plausible(val, rank):
    """A public float the company's place on the SEC list can support. rank is its first position on that list (0 = first),
    None when it is not listed. The cut-offs are loose: every true float over $100 billion belongs to a company the list
    puts in its first few hundred, and the unit errors seen (2026-12-04) sit at ranks beyond 900."""
    if rank is None or rank >= 2000:
        return False
    if val >= 1e12 and rank >= 50:
        return False
    if val >= 1e11 and rank >= 1000:
        return False
    return True


def float_pick(frames, lst, exch, today, n=FLOAT_TOP):
    """frames: [[{cik, end, val, entityName}, ...], ...] from the frames API; lst: the SEC company list in its order;
    exch: ticker -> exchange. Returns (CIKs of the n largest plausible floats among US-listed companies, dropped rows)."""
    latest = {}
    for rows in frames:
        for r in rows:
            if r["cik"] not in latest or r["end"] > latest[r["cik"]]["end"]:
                latest[r["cik"]] = r
    rank, listed = {}, set()
    for i, x in enumerate(lst):
        rank.setdefault(x["cik_str"], i)
        if exch.get(x["ticker"]) in US_EXCH:
            listed.add(x["cik_str"])
    old = time.strftime("%Y-%m-%d", time.gmtime(time.mktime(time.strptime(today, "%Y-%m-%d")) - FLOAT_MAX_AGE * 86400))
    # some filers tag this year's float with last year's date (AMD's 10-K of 2026-02 says 2024-06-28), so a float also counts
    # as current when its filing is from this or last calendar year; the accession number's middle part is that year
    filed_y = lambda r: 2000 + int(str(r.get("accn", "0-00-0")).split("-")[1])
    fresh = lambda r: r["end"] >= old or filed_y(r) >= int(today[:4]) - 1
    rows = sorted((r for c, r in latest.items() if c in listed and fresh(r)), key=lambda r: -r["val"])
    keep, dropped = [], []
    for r in rows:
        if len(keep) == n:
            break
        (keep if plausible(r["val"], rank.get(r["cik"])) else dropped).append(r)
    return [r["cik"] for r in keep], [{"cik": r["cik"], "name": r["entityName"], "float": r["val"], "end": r["end"], "sec_rank": rank.get(r["cik"])} for r in dropped]


def assign(companies, rules, sector_ids):
    """AFMX's own sector for companies whose French industry is in none of the page's sectors (aids/industry_sectors.json):
    a company listed there by ticker (any share class of it) first, then its industry's default. Sets "afmx" to
    {"sector", "by": "company" | "industry"} or None; "sector" itself stays the SEC-and-French one."""
    bad = sorted({v[0] if isinstance(v, list) else v for v in list(rules["companies"].values()) + list(rules["defaults"].values())} - set(sector_ids))
    if bad:
        sys.exit("aids/industry_sectors.json names sectors the page does not have: " + ", ".join(bad))
    by_cik = {companies[t]["cik"]: v[0] for t, v in rules["companies"].items() if t in companies}
    for c in companies.values():
        c["afmx"] = None
        if c["sector"]:
            continue
        if c["cik"] in by_cik:
            c["afmx"] = {"sector": by_cik[c["cik"]], "by": "company"}
        elif c["ind"] in rules["defaults"]:
            c["afmx"] = {"sector": rules["defaults"][c["ind"]], "by": "industry"}
    return companies


def rules_and_ids():
    return (json.loads((ROOT / "aids" / "industry_sectors.json").read_text()),
            json.loads((ROOT / "aids" / "reading.json").read_text())["sector_names"])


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
    # float pick: the unit error, a fund the SEC list ranks low, a foreign ADR, an old float and a fresh one
    lst = [{"cik_str": c, "ticker": t} for c, t in [(1, "BIG"), (2, "ADR"), (3, "MID"), (4, "OLD"), (5, "GLD"), (6, "ERR")]]
    lst += [{"cik_str": 100 + i, "ticker": f"Z{i}"} for i in range(60)] + [{"cik_str": 9, "ticker": "R66"}]
    lst += [{"cik_str": 200 + i, "ticker": f"Y{i}"} for i in range(3000)] + [{"cik_str": 7, "ticker": "FAR"}, {"cik_str": 8, "ticker": "GLDX"}]
    exch = {"BIG": "Nasdaq", "ADR": "OTC", "MID": "NYSE", "OLD": "NYSE", "GLD": "NYSE", "ERR": "Nasdaq", "FAR": "NYSE", "GLDX": "NYSE", "R66": "NYSE"}
    fr = [[{"cik": 1, "end": "2025-06-30", "val": 3e12, "entityName": "Big"}, {"cik": 2, "end": "2025-06-30", "val": 9e11, "entityName": "Adr"},
           {"cik": 3, "end": "2025-06-30", "val": 4e10, "entityName": "Mid"}, {"cik": 4, "end": "2024-03-31", "val": 5e10, "entityName": "Old", "accn": "0000000004-24-000001"},
           {"cik": 5, "end": "2024-03-31", "val": 4.2e10, "entityName": "Old date, filed this year", "accn": "0000000005-26-000001"},
           {"cik": 7, "end": "2025-06-30", "val": 6.8e12, "entityName": "Unit error, ranked low"},
           {"cik": 8, "end": "2025-06-30", "val": 1.5e11, "entityName": "Trust ranked low"}],
          [{"cik": 3, "end": "2026-03-31", "val": 4.5e10, "entityName": "Mid"}, {"cik": 6, "end": "2026-03-31", "val": 2e12, "entityName": "Rank 5, as large as it says"},
           {"cik": 9, "end": "2026-03-31", "val": 1.2e12, "entityName": "Unit error, rank 66"}]]
    keep, drop = float_pick(fr, lst, exch, "2026-12-04", n=5)
    assert keep == [1, 6, 3, 5], keep                                # ADR not US-listed, OLD too old, the two unit errors and the trust dropped
    assert [d["cik"] for d in drop] == [7, 9, 8], drop
    assert plausible(2.5e11, 15) and plausible(3e10, 1352) and not plausible(4.8e12, 974) and not plausible(9.6e11, 1929)
    assert not plausible(4.5e10, 4831) and not plausible(1e10, None)
    # AFMX's own sector: a listed company beats its industry default, other share classes follow, a measured sector is kept
    cs = {"V": {"cik": 1, "sector": None, "ind": "BusSv"}, "VB": {"cik": 1, "sector": None, "ind": "BusSv"},
          "ACME": {"cik": 2, "sector": None, "ind": "BusSv"}, "WM": {"cik": 3, "sector": None, "ind": "Other"},
          "ODD": {"cik": 4, "sector": None, "ind": "Other"}, "NVDA": {"cik": 5, "sector": "technology", "ind": "Chips"}}
    rl = {"defaults": {"BusSv": "industrials"}, "companies": {"V": ["financials", "payments"], "WM": ["industrials", "waste"]}}
    out = assign(cs, rl, ["financials", "industrials", "technology"])
    assert out["V"]["afmx"] == out["VB"]["afmx"] == {"sector": "financials", "by": "company"}
    assert out["ACME"]["afmx"] == {"sector": "industrials", "by": "industry"} and out["WM"]["afmx"]["sector"] == "industrials"
    assert out["ODD"]["afmx"] is None and out["NVDA"]["afmx"] is None
    r2, ids = rules_and_ids()
    assign({}, r2, ids)   # the saved rules name only real page sectors
    print("ticker_sectors selftest passed")


def check():
    d = json.loads(OUT.read_text())
    so, rg = sectors_of(), d["french_ranges"]
    bad = [t for t, c in d["companies"].items() if tuple(join(c["sic"], rg, so)) != (c["ind"], c["sector"])]
    want = assign(json.loads(json.dumps(d["companies"])), *rules_and_ids())
    bad += [t for t, c in d["companies"].items() if c.get("afmx") != want[t]["afmx"]]
    if bad:
        sys.exit("aids/tickers.json does not follow from its own definitions: " + ", ".join(bad[:8]))
    print(f"aids/tickers.json: {len(d['companies'])} companies agree with the saved SIC ranges and sectors")


def main():
    if "--saved-french" in sys.argv:  # where Dartmouth's site is not reachable (cloud sessions): the ranges this file last read
        old = json.loads(OUT.read_text())
        ranges, names = old["french_ranges"], old["french_names"]
    else:
        with zipfile.ZipFile(io.BytesIO(get(FRENCH))) as z:
            ranges, names = parse_french(z.read(z.namelist()[0]).decode("latin-1"))
    if len({r[2] for r in ranges}) not in (48, 49):  # 49 industries; the last, Other, has ranges in some editions only
        sys.exit(f"Siccodes49 read as {len({r[2] for r in ranges})} industries, not 49")
    so = sectors_of()
    missing = sorted(set(so) - {r[2] for r in ranges})
    if missing:
        sys.exit("industries the page's sectors use but the French file does not name: " + ", ".join(missing))
    lst = list(json.loads(get(SEC_LIST)).values())
    exch = {t: e for _, _, t, e in json.loads(get(SEC_EXCH))["data"]}
    today = time.strftime("%Y-%m-%d", time.gmtime())
    y = int(today[:4])
    frames = []
    for yy in range(y - 2, y + 1):
        for q in range(1, 5):
            try:
                frames.append(json.loads(get(SEC_FLOAT.format(yy, q), tries=2))["data"])
            except Exception:  # noqa: BLE001  a quarter not yet published answers 404
                if (yy, q) < (y - 1, 1):
                    raise
    by_float, dropped = float_pick(frames, lst, exch, today)
    if len(by_float) < FLOAT_TOP:
        sys.exit(f"only {len(by_float)} US-listed companies with a plausible public float; the frames API may have changed")
    named = {t for v in json.loads((ROOT / "aids" / "reading.json").read_text())["exposure"].values() for t in v}
    named |= set(json.loads((ROOT / "aids" / "tickers_extra.json").read_text())["tickers"])
    top_ciks = {x["cik_str"] for x in lst[:TOP]} | set(by_float)
    pick = lst[:TOP] + [x for x in lst[TOP:] if x["ticker"] in named or x["cik_str"] in top_ciks]
    sic_of, companies = {}, {}
    for x in pick:
        cik = int(x["cik_str"])
        if cik not in sic_of:
            sub = json.loads(get(SEC_SUB.format(cik)))
            sic_of[cik] = (str(sub.get("sic") or ""), sub.get("sicDescription") or "")
        sic, desc = sic_of[cik]
        ind, sector = join(sic, ranges, so)
        companies[x["ticker"]] = {"name": x["title"], "cik": cik, "sic": sic, "sic_name": desc, "ind": ind, "sector": sector,
                                  "us_large": cik in set(by_float)}
    assign(companies, *rules_and_ids())
    out = {
        "note": "Written by scripts/ticker_sectors.py; do not edit by hand. afmx is AFMX's own sector from aids/industry_sectors.json where sector is null. sector is null where French's industry for the SEC's code is in none of the page's sectors.",
        "read_on": time.strftime("%Y-%m-%d", time.gmtime()),
        "sources": [SEC_LIST, SEC_EXCH, "https://data.sec.gov/api/xbrl/frames/dei/EntityPublicFloat/USD/", "https://data.sec.gov/submissions/", FRENCH],
        "float_top": FLOAT_TOP,
        "float_dropped": dropped,
        "french_ranges": ranges,
        "french_names": names,
        "companies": companies,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    n = sum(1 for c in companies.values() if c["sector"])
    print(f"wrote aids/tickers.json: {len(companies)} tickers, {n} with a sector, {len(set(by_float))} US companies by float, {len(dropped)} floats dropped")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--check" in sys.argv:
        check()
    elif "--assign" in sys.argv:
        d = json.loads(OUT.read_text())
        assign(d["companies"], *rules_and_ids())
        d["note"] = d["note"].replace("do not edit by hand. sector", "do not edit by hand. afmx is AFMX's own sector from aids/industry_sectors.json where sector is null. sector", 1) if "afmx is" not in d["note"] else d["note"]
        OUT.write_text(json.dumps(d, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
        print(sum(1 for c in d["companies"].values() if c["afmx"]), "tickers given AFMX's own sector")
    else:
        main()
