#!/usr/bin/env python3
"""Shadow record of the ECB's Composite Indicator of Systemic Stress (CISS). Outside the rule and the ledger chain.

Why: the owner asked (2026-12-01) to start keeping our own dated copy of official stress indices while AFMX is
not commercial. CISS is not shown on the page and not mixed into the score: the ECB's reuse terms ask that
statistics are not modified, and whether a rank counts as modifying them is not settled (rules/v4.md).
So this writes the ECB's values exactly as published, with the source, and nothing derived from them.

Appends to shadow/ciss.csv, never rewrites a line. A series starts at its latest day (nothing earlier is
written as if it had been read live); after that each run adds the days published since the last line, and
keeps the value as it was read that day, so later ECB revisions stay visible.

Source: ECB Data Portal, dataset CISS (https://data.ecb.europa.eu/data/datasets/CISS). Reuse with the source
quoted (ECB statistics reuse policy).

  python scripts/shadow_ciss.py
  python scripts/shadow_ciss.py --fixture DIR     # DIR/<series key>.csv in the ECB csvdata format
"""
import argparse, csv, datetime as dt, io, pathlib, sys, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from collect import ROOT  # noqa: E402

OUT = ROOT / "shadow" / "ciss.csv"
HEAD = ["recorded_at_utc", "as_of", "series", "value"]
API = "https://data-api.ecb.europa.eu/service/data/CISS/{key}?format=csvdata&lastNObservations=30"
# New CISS (Chavleishvili and Kremer) for the euro area, and the same method for the US, the UK and China.
# A key the ECB does not serve is reported and skipped; it never stops the others.
SERIES = {
    "D.U2.Z0Z.4F.EC.SS_CIN.IDX": "euro area, new CISS",
    "D.US.Z0Z.4F.EC.SS_CIN.IDX": "United States, new CISS",
    "D.GB.Z0Z.4F.EC.SS_CIN.IDX": "United Kingdom, new CISS",
    "D.CN.Z0Z.4F.EC.SS_CIN.IDX": "China, new CISS",
}


def fetch(key, fixture):
    if fixture:
        p = pathlib.Path(fixture) / f"{key}.csv"
        return p.read_text() if p.exists() else None
    for attempt in range(3):
        try:
            req = urllib.request.Request(API.format(key=key), headers={"User-Agent": "AFMX risk-ledger collector"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            err = e
        except Exception as e:  # network trouble: retry, then report
            err = e
        time.sleep(5 * (attempt + 1))
    print(f"{key}: not read ({err})")
    return None


def parse(text):
    """ECB csvdata -> [(date, value text)] ascending, value kept exactly as published."""
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        d, v = (row.get("TIME_PERIOD") or "").strip(), (row.get("OBS_VALUE") or "").strip()
        if len(d) == 10 and v:
            out.append((d, v))
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    last = {}
    if out.exists():
        for r in csv.DictReader(out.open()):
            last[r["series"]] = max(last.get(r["series"], ""), r["as_of"])
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    new = []
    for key in SERIES:
        text = fetch(key, a.fixture)
        obs = parse(text) if text else []
        if not obs:
            print(f"{key}: no observations")
            continue
        rows = [o for o in obs if o[0] > last[key]] if key in last else obs[-1:]
        new += [{"recorded_at_utc": now, "as_of": d, "series": key, "value": v} for d, v in rows]
        print(f"{key}: latest {obs[-1][0]} {obs[-1][1]}, {len(rows)} new")
    if not new:
        print("nothing new")
        return
    first = not out.exists()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEAD)
        if first:
            w.writeheader()
        w.writerows(new)


if __name__ == "__main__":
    main()
