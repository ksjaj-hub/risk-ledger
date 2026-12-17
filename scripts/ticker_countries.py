"""Which listed foreign companies AFMX ties to a country's event card, by the country of the company's business address.

The home ticker box shows, for a ticker, the open cards that name it (aids/reading.json exposure). Cards about one
country's central bank or economy name that country's ETF but no company, so a Canadian bank or a Japanese carmaker
listed in New York got no card at all. This file adds one plain rule:

  a company that files with the SEC as a foreign issuer (its latest periodic report is a 20-F or 40-F) is tied to the cards
  that aids/country_cards.json lists for the country of its business address at the SEC.

What it reads: data.sec.gov/submissions for every company in aids/tickers.json (the business address and the forms
filed). What it writes: aids/ticker_countries.json. Nothing here is a grade, a score or a view on a stock: it says only
where the company's head office is. A US company with an address abroad that files 10-Ks (Accenture, Medtronic) is left
out on purpose: its business is not mainly in that country, and its SEC address often is a legal home only.

Known limits, also on the page: the head office country is not where a company earns its money (HSBC files from London
and earns most of its profit in Asia); a company listed in two countries (BHP, Rio Tinto) has one SEC address only.

  python scripts/ticker_countries.py            # read the SEC and write the file (Actions, monthly, after ticker_sectors.py)
  python scripts/ticker_countries.py --selftest # the rule on made-up records, no network
  python scripts/ticker_countries.py --check    # the saved file agrees with the saved tables, no network

SEC fair access: declared User-Agent, under 6 requests a second (the same get() as scripts/ticker_sectors.py).
"""
import json, re, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ticker_sectors import SEC_SUB, get  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "aids" / "ticker_countries.json"
CC = ROOT / "aids" / "country_cards.json"
FOREIGN_FORMS = ("20-F", "40-F", "6-K")


def country_of(sub):
    """The country of the business address, in the SEC's own words, or '' for a US address.
    Newer records set isForeignLocation and country ("Ontario, Canada"); older ones give only an EDGAR code
    (US states are two letters, other places carry a digit: M0 Japan, X0 United Kingdom) and its description."""
    b = (sub.get("addresses") or {}).get("business") or {}
    code = (b.get("countryCode") or b.get("stateOrCountry") or "").strip()
    if not (b.get("isForeignLocation") or re.search(r"\d", code)):
        return ""
    c = (b.get("country") or b.get("stateOrCountryDescription") or "").strip()
    c = re.sub(r"\s*\(.*\)$", "", c)                       # "Canada (Federal Level)"
    parts = [x.strip() for x in c.split(",") if x.strip()]
    if len(parts) > 1 and re.match(r"(Republic|Democratic|Islamic) ", parts[-1]):
        return parts[0]                                      # "Korea, Republic of"
    return parts[-1] if parts else ""


def is_foreign_issuer(sub):
    """True where the company's latest periodic report is a 20-F or 40-F (a foreign private issuer today).
    A company that once filed 6-Ks but now files 10-K and 10-Q (CRH, Shopify, Enbridge) is not. Where the recent list
    holds no periodic report at all (Royal Bank of Canada's is crowded out by note prospectuses), 6-Ks decide."""
    forms = [f.split("/")[0] for f in ((sub.get("filings") or {}).get("recent", {}).get("form") or [])]
    for f in forms:  # newest first, as the SEC lists them
        if f in ("10-K", "10-Q"):
            return False
        if f in ("20-F", "40-F"):
            return True
    return "6-K" in forms


def link(companies, table):
    """{ticker: {"country": name, "cards": [...]}} for foreign issuers whose country has cards.
    One ticker per company: the first the company carries in aids/tickers.json (the SEC lists the main listing first).
    Notes a bank issues under its own CIK (Bank of Montreal's leveraged ETNs, FNGU and the like) and second share classes
    stay out, as do the companies the table names under "except", each with its reason."""
    by_country = {c.lower(): v for c, v in table["countries"].items()}
    skip, out, seen = table.get("except") or {}, {}, set()
    for tk, x in companies.items():
        if x.get("cik") in seen:
            continue
        seen.add(x.get("cik"))
        if not x.get("foreign") or tk in skip:
            continue
        cards = by_country.get((x.get("country") or "").lower())
        if cards:
            out[tk] = {"country": x["country"], "cards": list(cards)}
    return dict(sorted(out.items()))


def selftest():
    t = {"countries": {"Canada": ["ca-card"], "Japan": ["jp-card"]}}
    sub = lambda c, forms, foreign=1: {"addresses": {"business": {"isForeignLocation": foreign, "country": c}}, "filings": {"recent": {"form": forms}}}
    assert country_of(sub("Ontario, Canada", [])) == "Canada"
    assert country_of(sub("", [], 0)) == ""
    assert country_of(sub("Korea, Republic of", [])) == "Korea" and country_of(sub("Canada (Federal Level)", [])) == "Canada"
    old = {"addresses": {"business": {"isForeignLocation": None, "stateOrCountry": "M0", "stateOrCountryDescription": "Japan"}}}
    assert country_of(old) == "Japan"
    assert country_of({"addresses": {"business": {"stateOrCountry": "MA", "stateOrCountryDescription": "MA"}}}) == ""
    assert is_foreign_issuer(sub("Japan", ["6-K", "424B2"])) and is_foreign_issuer(sub("Japan", ["40-F/A"]))
    assert not is_foreign_issuer(sub("Ireland", ["10-K", "10-Q", "8-K"]))
    assert not is_foreign_issuer(sub("Ireland", ["8-K", "10-Q", "6-K", "20-F"]))      # moved to US forms: the newest report wins
    assert is_foreign_issuer(sub("Canada", ["6-K", "40-F", "10-K"]))
    cos = {"RY": {"cik": 1, "country": "Canada", "foreign": True}, "ACN": {"cik": 2, "country": "Ireland", "foreign": False},
           "TM": {"cik": 3, "country": "japan", "foreign": True}, "SAP": {"cik": 4, "country": "Germany", "foreign": True},
           "X": {"cik": 5, "country": "Canada", "foreign": False}, "RYETN": {"cik": 1, "country": "Canada", "foreign": True},
           "PDD": {"cik": 6, "country": "Canada", "foreign": True}}
    got = link(cos, dict(t, **{"except": {"PDD": "test"}}))
    assert got == {"RY": {"country": "Canada", "cards": ["ca-card"]}, "TM": {"country": "japan", "cards": ["jp-card"]}}, got
    print("selftest passed")


def check():
    d, t = json.loads(OUT.read_text()), json.loads(CC.read_text())
    cards = {p.stem for p in (ROOT / "events").glob("*.json")}
    bad = [c for v in t["countries"].values() for c in v if c not in cards]
    if bad:
        sys.exit("aids/country_cards.json names cards that do not exist: " + ", ".join(bad))
    if link(d["companies"], t) != d["links"]:
        sys.exit("aids/ticker_countries.json links do not follow aids/country_cards.json; run with --relink")
    tk = json.loads((ROOT / "aids" / "tickers.json").read_text())["companies"]
    extra = sorted(set(d["companies"]) - set(tk))
    if extra:
        sys.exit("tickers not in aids/tickers.json: " + ", ".join(extra[:10]))
    print(f"check passed: {len(d['links'])} companies tied to a country card")


def main():
    tk = json.loads((ROOT / "aids" / "tickers.json").read_text())["companies"]
    table = json.loads(CC.read_text())
    seen, cos = {}, {}
    for t, x in tk.items():
        cik = x["cik"]
        if cik not in seen:
            sub = json.loads(get(SEC_SUB.format(cik)))
            seen[cik] = {"cik": cik, "country": country_of(sub), "foreign": is_foreign_issuer(sub)}
        if seen[cik]["country"]:
            cos[t] = dict(seen[cik])
    out = {"note": "Written by scripts/ticker_countries.py; do not edit by hand. country is the business address the SEC lists; "
                   "foreign is true where its latest periodic report is a 20-F or 40-F (6-Ks where the recent list has none). links follows aids/country_cards.json.",
           "read_on": time.strftime("%Y-%m-%d", time.gmtime()),
           "sources": ["https://data.sec.gov/submissions/"],
           "companies": cos, "links": link(cos, table)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(cos)} companies with an address abroad, {len(out['links'])} tied to a country card")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--check" in sys.argv:
        check()
    elif "--relink" in sys.argv:
        d = json.loads(OUT.read_text())
        d["links"] = link(d["companies"], json.loads(CC.read_text()))
        OUT.write_text(json.dumps(d, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
        print(len(d["links"]), "linked")
    else:
        main()
