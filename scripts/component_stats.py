"""What followed past days at each step of each of the five inputs. A reading aid shown on the Record tab.

Same yardstick as scripts/score_bins.py: the deepest close in the next 63 trading days, and the share of days
where that was 10% or more below the day's close. Hindsight on revised data: past frequencies, not forecasts.
A step with fewer than 250 days or fewer than 10 separate spells is marked thin and its share is not shown.
The market series is the same as in score_bins.py (--fixture DIR reads DIR/MKT.csv instead of downloading it).
Usage: python scripts/component_stats.py [--fixture DIR [--write]]
"""
import argparse, csv, datetime as dt, json, pathlib, sys
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from score_bins import market  # noqa: E402

FIRST = "2007-01-03"  # same window as the per-state numbers on the page
RULE = json.loads((ROOT / "rules" / "v3.json").read_text())
DD_CUTS = next(c["thresholds"] for c in RULE["components"] if c["id"] == "equity_drawdown")
COMPS = ["equity_volatility", "credit_stress", "yield_curve", "financial_conditions", "equity_drawdown"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--write", action="store_true", help="write the result file even when the market series comes from --fixture")
    a = ap.parse_args()
    mkt = market(a.fixture)
    days = [d for d in sorted(mkt) if d >= "1985-01-01"]
    P = np.exp(np.cumsum(np.log1p(np.array([mkt[d] for d in days]) / 100)))
    pos = {d: i for i, d in enumerate(days)}
    rows = []
    for r in csv.DictReader(open(ROOT / "backtest" / "v3" / "daily.csv")):
        i = pos.get(r["date"])
        if i is None or r["date"] < FIRST or i + 63 >= len(days):
            continue
        # equity drawdown: the rule's own series is short here, so the whole-market index stands in, as it does for
        # the per-state numbers (research_v4.py): percent below the highest close of the last 252 trading days
        dd = 100 * (1 - P[i] / P[i - 251: i + 1].max())
        r["equity_drawdown_level"] = str(sum(dd >= t for t in DD_CUTS))
        rows.append((r, 100 * (P[i + 1: i + 64].min() / P[i] - 1) <= -10))
    out = {}
    for c in COMPS:
        steps = []
        got = [(k, int(r[c + "_level"]), f) for k, (r, f) in enumerate(rows) if r[c + "_level"] != ""]
        for lv in range(4):
            idx = [k for k, l, _ in got if l == lv]
            f = [x for _, l, x in got if l == lv]
            spells = (1 + sum(1 for x, y in zip(idx, idx[1:]) if y != x + 1)) if idx else 0
            thin = len(idx) < 250 or spells < 10
            steps.append({"step": lv, "days": len(idx), "spells": spells, "share_of_days": round(len(idx) / len(got), 3),
                          "share_fall10": None if not idx else round(float(np.mean(f)), 3), "thin": bool(thin)})
        out[c] = {"first": rows[got[0][0]][0]["date"], "days": len(got), "steps": steps}
    base = round(float(np.mean([f for _, f in rows])), 3)
    res = {"generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "warning": "Hindsight on revised data. Past frequencies, not forecasts. One input read alone; the five overlap in time.",
           "first": rows[0][0]["date"], "last": rows[-1][0]["date"], "horizon_trading_days": 63, "fall_pct": 10,
           "share_fall10_all_days": base,
           "stand_in": {"equity_drawdown": "whole US market index (Fama-French market return), not the S&P 500"}, "components": out}
    if a.write or not a.fixture:
        (ROOT / "research" / "v4" / "component_stats.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
