"""Offline checks for the frozen pilot. No network, approvals or delivery."""
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
EVENT_SOURCES = {
    "2026-us-ai-chip-export-rules": ("bis", "www.govinfo.gov"),
    "2026-ai-buildout-financing": ("fed", "www.federalreserve.gov"),
    "2026-us-excess-capacity-tariffs": ("ustr", "ustr.gov"),
    "2026-nvidia-sec-and-leadership": ("NVDA", "www.sec.gov"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"Repeated key {key}")
        obj[key] = value
    return obj


def read(path):
    return Path(path).read_text(encoding="utf-8-sig")


def load(path):
    return json.loads(read(path), object_pairs_hook=unique)


def check_text(obj, *fields):
    for key in fields:
        require(isinstance(obj.get(key), str) and obj[key].strip(), f"Missing {key}")


def day(value):
    parsed = date.fromisoformat(value)
    require(parsed.isoformat() == value, f"Invalid date {value}")
    return parsed


def pairs(universe):
    companies = universe["companies"]
    symbols = {c["symbol"] for c in companies}
    ciks = {c["cik"] for c in companies}
    require(len(symbols) == len(ciks) == len(companies) == 10, "Check pilot companies")
    require(all(re.fullmatch(r"[0-9]{10}", c) for c in ciks), "Invalid CIK")
    events = universe["events"]
    require(len(events) == 4 and set(events) == set(EVENT_SOURCES), "Check card IDs")
    reserved = universe["reserved"]
    require(len(set(reserved)) == len(reserved) == 10 and not symbols.intersection(reserved),
            "Invalid reserved sample")
    return [(c["symbol"], e) for c in companies for e in events]


def index(rows, expected):
    mapping = {}
    for row in rows:
        pair = row["symbol"], row["event"]
        require(pair in expected and pair not in mapping, f"Unexpected or duplicate pair {pair}")
        mapping[pair] = row
    require(len(mapping) == len(expected), "Missing pairs")
    return mapping


def validate(universe, sources, candidates):
    expected = pairs(universe)
    rows = index(candidates, expected)
    cutoff = day(universe["as_of"])
    issuers = {c["symbol"]: int(c["cik"]) for c in universe["companies"]}
    hosts = {k: h for k, h in EVENT_SOURCES.values()}
    hosts.update({k: "www.sec.gov" for k in issuers})
    hosts.update(aws="www.aboutamazon.com", apple25="www.sec.gov")
    for key, source in sources.items():
        check_text(source, "url", "locator", "fact", "date")
        url = urlsplit(source["url"])
        require(url.scheme == "https" and url.netloc == hosts.get(key) and url.path.strip("/"),
                f"Unrecognized source {key}")
        require(day(source["date"]) <= cutoff, f"Source after cutoff {key}")
        if url.netloc == "www.sec.gov":
            cik = issuers["AAPL" if key == "apple25" else key]
            require(re.fullmatch(rf"/Archives/edgar/data/0*{cik}/[0-9]{{18}}/[^/]+\.htm", url.path),
                    f"SEC issuer mismatch {key}")
    for (symbol, event), row in rows.items():
        check_text(row, "reason", "limitation", "recheck", "reviewed")
        require(row["grade"] in ("A", "B", "C", "D"), "Unknown grade")
        require(row["status"] == "pending", "Candidates cannot approve themselves")
        require(type(row["previously_named"]) is bool, "Baseline must be boolean")
        require(day(row["reviewed"]) == cutoff, "Wrong pilot date")
        keys = row["sources"]
        require(isinstance(keys, list) and len(keys) == len(set(keys))
                and {symbol, EVENT_SOURCES[event][0]} <= set(keys) <= sources.keys(),
                f"Missing issuer or event source for {symbol} / {event}")
        if row["grade"] == "B":
            require(len({sources[k]["url"] for k in keys}) >= 2, "B needs two documents")
    return rows


def pilot():
    universe = load(ROOT / "universe.json")
    sources = load(ROOT / "sources.json")
    return universe, sources, validate(universe, sources, load(ROOT / "candidates.json"))


if __name__ == "__main__":
    u, docs, rows = pilot()
    print(f"{len(rows)} pending pairs, {len(docs)} documents. Structural checks passed.")
