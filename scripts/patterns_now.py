#!/usr/bin/env python3
"""Refresh the "now" line of the overlap pattern (Cases tab) without recomputing the pattern itself.

scripts/patterns.py computes the overlap pattern from history once and stores, in patterns/patterns.json, the
thresholds (the top 5% of 20-trading-day changes since 1990) and which of the four inputs passed them on the latest
day it saw. That run is not repeated on a schedule, so the "now" line went stale (2026-11-27 on 2026-12-30).
This script reads the stored thresholds, fetches the last months of the same four FRED series, and writes the same
"now" block for the latest VIX day to patterns/now.json. The pattern's history, thresholds and figures are not
touched. scripts/build_site.py shows now.json when it is newer than the block in patterns.json.

Same steps as patterns.py: the latest VIX day and the VIX day 20 trading days earlier; each input read on or
before those days, at most 7 calendar days back; oil as a % change, the others as a change in points; an input is
active when its change is at or above its threshold. Two differences: where an input cannot be read on the latest
VIX day (Brent is often late), the reading steps back to the latest of the last 10 VIX days on which all four can be
read, and fails, writing nothing, if there is none, because an input not read is not a quiet input; and for a series
listed in rights/withhold.json (the VIX) only whether it is active is written, no number made from its values. The thresholds in patterns.json are rounded to 2 decimals, so
a change within 0.005 of a threshold can read differently from the full run.

  python scripts/patterns_now.py              fetch from FRED (needs FRED_API_KEY) and write patterns/now.json
  python scripts/patterns_now.py --selftest
Standard library only.
"""
import bisect, datetime as dt, json, pathlib, sys, tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from collect import ROOT, fetch_series  # noqa: E402

INPUTS = {"oil": ("DCOILBRENTEU", True), "rates": ("DGS10", False), "credit": ("BAA10Y", False), "vol": ("VIXCLS", False)}
LOOKBACK_DAYS = 120  # calendar days fetched: well over 21 VIX days plus the 7-day gap allowed
MAX_GAP = 7
STEP_BACK = 10  # VIX days the reading may step back when an input (Brent, most often) is late
r2 = lambda x: None if x is None else round(x, 2)


def now_block(series, cuts, withheld=()):
    """series: {sid: [(date, value)] ascending}; cuts: {key: threshold}; withheld: FRED ids whose values may not be
    republished (rights/withhold.json). Returns the "now" block patterns.py writes, for the latest VIX day on which all
    four inputs can be read. For a withheld series only whether it is active is written, not its change or threshold."""
    def asof(sid, day):
        ds = [d for d, _ in series[sid]]
        k = bisect.bisect_right(ds, day) - 1
        if k < 0 or (dt.date.fromisoformat(day) - dt.date.fromisoformat(ds[k])).days > MAX_GAP:
            return None
        return series[sid][k][1]
    vd = [d for d, _ in series["VIXCLS"]]
    if len(vd) < 21:
        raise RuntimeError(f"only {len(vd)} VIX days fetched; need 21")
    # an input that cannot be read is not a quiet input: step back to the latest day on which all four can be read
    for i in range(len(vd) - 1, max(19, len(vd) - 1 - STEP_BACK), -1):
        last, back, now = vd[i], vd[i - 20], {}
        for key, (sid, pct) in INPUTS.items():
            a, b = asof(sid, last), asof(sid, back)
            if a is None or b is None or (pct and b <= 0):
                break
            chg = 100 * (a / b - 1) if pct else a - b
            now[key] = {"active": chg >= cuts[key]} if sid in withheld else {"change_20_days": r2(chg), "threshold": cuts[key], "active": chg >= cuts[key]}
        else:
            return {"as_of": last, "states": now, "active": sorted(k for k, v in now.items() if v["active"])}
    raise RuntimeError(f"no day in the last {STEP_BACK} VIX days on which all four inputs can be read: nothing written")


def main(fixture=None, out=ROOT / "patterns" / "now.json"):
    P = json.loads((ROOT / "patterns" / "patterns.json").read_text())
    cuts = P["overlap"]["thresholds_top_5pct_of_20_day_change"]
    start = (dt.date.today() - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    series = {sid: [(d, v) for d, v in fetch_series(sid, start, fixture) if d >= start] for sid, _ in INPUTS.values()}
    withheld = json.loads((ROOT / "rights" / "withhold.json").read_text())["series"]
    block = now_block(series, cuts, withheld)
    doc = {"note": "The overlap pattern's present state only, refreshed by scripts/patterns_now.py with the thresholds stored in "
                   "patterns/patterns.json. Not a forecast.", **block}
    out.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"now: {block['as_of']}, active: {', '.join(block['active']) or 'none'}")


def selftest():
    cuts = {"oil": 18.38, "rates": 0.43, "credit": 0.27, "vol": 7.54}
    days = [(dt.date(2026, 9, 1) + dt.timedelta(days=i)) for i in range(60)]
    days = [d.isoformat() for d in days if d.weekday() < 5]
    flat = lambda v: [(d, v) for d in days]
    # 20 trading days before the last day, each input sits at its base; on the last day, oil is up 20% (active),
    # rates up 0.50 (active), credit up 0.26 (not active), VIX up 7 (not active)
    def step(base, end):
        return [(d, base) for d in days[:-1]] + [(days[-1], end)]
    s = {"DCOILBRENTEU": step(80.0, 96.0), "DGS10": step(4.0, 4.5), "BAA10Y": step(2.0, 2.26), "VIXCLS": step(15.0, 22.0)}
    b = now_block(s, cuts)
    assert b["as_of"] == days[-1], b
    assert b["active"] == ["oil", "rates"], b
    assert b["states"]["oil"]["change_20_days"] == 20.0 and b["states"]["credit"]["active"] is False, b
    # a withheld series (rights/withhold.json) gives only whether it is active, no number made from its values
    w = now_block(s, cuts, ["VIXCLS"])["states"]["vol"]
    assert w == {"active": False}, w
    assert "VIXCLS" in json.loads((ROOT / "rights" / "withhold.json").read_text())["series"]
    # an input with no reading within 7 days is never counted as quiet: the reading steps back to the latest day on
    # which all four can be read (Brent missing its last 7 trading days, more than 7 calendar days, so the oil rise
    # on the last day is not seen and the reading is for an earlier day)
    late = now_block(dict(s, DCOILBRENTEU=[x for x in step(80.0, 96.0) if x[0] <= days[-8]]), cuts)
    assert days[-8] <= late["as_of"] < days[-1] and late["states"]["oil"]["change_20_days"] == 0.0, late
    # ... and fails, writing nothing, when no recent day has all four
    try:
        now_block(dict(s, BAA10Y=[(days[0], 2.0)]), cuts)
        raise AssertionError("an unreadable input was taken as quiet")
    except RuntimeError:
        pass
    # oil falling sharply is not the risk direction: not active
    assert "oil" not in now_block(dict(s, DCOILBRENTEU=step(80.0, 60.0)), cuts)["active"]
    # too short a series is an error, never a quiet "none"
    try:
        now_block(dict(s, VIXCLS=flat(15.0)[:10]), cuts)
        raise AssertionError("short VIX series accepted")
    except RuntimeError:
        pass
    # end to end through the fixture path of collect.fetch_series, written to a temporary file
    with tempfile.TemporaryDirectory() as t:
        tp = pathlib.Path(t)
        for sid, rows in s.items():
            (tp / f"{sid}.csv").write_text("DATE," + sid + "\n" + "".join(f"{d},{v}\n" for d, v in rows))
        global LOOKBACK_DAYS
        keep, LOOKBACK_DAYS = LOOKBACK_DAYS, (dt.date.today() - dt.date(2026, 8, 1)).days
        try:
            main(fixture=t, out=tp / "now.json")
        finally:
            LOOKBACK_DAYS = keep
        got = json.loads((tp / "now.json").read_text())
        assert got["as_of"] == days[-1] and got["active"] == ["oil", "rates"], got
        assert got["states"]["vol"] == {"active": False}, got                      # VIX is withheld in rights/withhold.json
    print("selftest passed")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
