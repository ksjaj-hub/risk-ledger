#!/usr/bin/env python3
"""Shadow record of the ECB's Composite Indicator of Systemic Stress (CISS). Outside the rule and the ledger chain.

Why: the owner asked (2026-12-01) to start keeping our own dated copy of official stress indices while AFMX is
not commercial. CISS is not shown on the page and not mixed into the score: the ECB's reuse terms ask that
statistics are not modified, and whether a rank counts as modifying them is not settled (rules/v4.md).
So this writes the ECB's values exactly as published, with the source, and nothing derived from them.

Appends to shadow/ciss.csv, never rewrites a line. A series starts at its latest day (nothing earlier is
written as if it had been read live); after that each run adds the days published since the last line. The
value kept is the one first read for that day; a later ECB revision of a day already written is not recorded.
Each read asks for the last 30 observations, so a gap of more than 30 business days could not be filled later:
the run fails (red in Actions) when a series is not read or its latest day is more than 5 business days old.

Source: ECB Data Portal, dataset CISS (https://data.ecb.europa.eu/data/datasets/CISS). Reuse with the source
quoted (ECB statistics reuse policy).

  python scripts/shadow_ciss.py
  python scripts/shadow_ciss.py --fixture DIR --today YYYY-MM-DD   # DIR/<series key>.csv, ECB csvdata format
  python scripts/shadow_ciss.py --selftest       # made-up files in tests/fixture/ciss
  python scripts/shadow_ciss.py --guard BASE     # fail if an earlier line of shadow/ciss.csv changed since BASE
"""
import argparse, csv, datetime as dt, io, pathlib, subprocess, sys, tempfile, time, urllib.request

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


STALE_BUSINESS_DAYS = 5


def business_days_between(a, b):
    """Weekdays after a up to and including b."""
    d, n = dt.date.fromisoformat(a), 0
    end = dt.date.fromisoformat(b)
    while d < end:
        d += dt.timedelta(days=1)
        n += d.weekday() < 5
    return n


def guard(base):
    """Lines of shadow/ciss.csv may only be added."""
    rel = OUT.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"{base}:{rel}"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        return 0  # not there at BASE: nothing to protect yet
    old, new = r.stdout, OUT.read_text() if OUT.exists() else ""
    if not new.startswith(old):
        print(f"{rel}: an earlier line was changed or removed")
        return 1
    return 0


def selftest():
    fx = ROOT / "tests" / "fixture" / "ciss"
    with tempfile.TemporaryDirectory() as t:
        out = pathlib.Path(t) / "ciss.csv"
        assert run(str(fx), out, "2026-11-27") == 0
        rows = list(csv.DictReader(out.open()))
        assert len(rows) == len(SERIES) and all(r["as_of"] == "2026-11-26" and r["value"] == "0.0698" for r in rows), rows
        assert run(str(fx), out, "2026-11-27") == 0
        assert len(list(csv.DictReader(out.open()))) == len(SERIES)
        assert run(str(fx), out, "2026-12-07") == 1  # 7 business days later: stale, red
    print("shadow_ciss selftest ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--today", help="fixture runs only")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--guard")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.guard:
        sys.exit(guard(a.guard))
    sys.exit(run(a.fixture, pathlib.Path(a.out), a.today))


def run(fixture, out, today=None):
    """Append new lines; return 1 when a series was not read or is stale (lines read are still written)."""
    today = today or dt.datetime.now(dt.timezone.utc).date().isoformat()
    problems = []
    last = {}
    if out.exists():
        for r in csv.DictReader(out.open()):
            last[r["series"]] = max(last.get(r["series"], ""), r["as_of"])
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    new = []
    for key in SERIES:
        text = fetch(key, fixture)
        obs = parse(text) if text else []
        if not obs:
            problems.append(f"{key}: no observations")
            continue
        if business_days_between(obs[-1][0], today) > STALE_BUSINESS_DAYS:
            problems.append(f"{key}: latest day {obs[-1][0]} is more than {STALE_BUSINESS_DAYS} business days old")
        rows = [o for o in obs if o[0] > last[key]] if key in last else obs[-1:]
        new += [{"recorded_at_utc": now, "as_of": d, "series": key, "value": v} for d, v in rows]
        print(f"{key}: latest {obs[-1][0]} {obs[-1][1]}, {len(rows)} new")
    for p in problems:
        print("PROBLEM", p)
    if not new:
        print("nothing new")
        return 1 if problems else 0
    first = not out.exists()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEAD)
        if first:
            w.writeheader()
        w.writerows(new)
    return 1 if problems else 0


if __name__ == "__main__":
    main()
