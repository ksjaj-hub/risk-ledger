#!/usr/bin/env python3
"""v4 check: the OFR Financial Stress Index ranked against its own past, against v3_long.

Plan and pass rules fixed in research/ofr/preregistration.json before this script existed. Hindsight on
today's OFR vintage; not part of the ledger; not a forecast. Writes research/ofr/results.json.

  python scripts/research_ofr.py                 # in GitHub Actions (French data, FRED and OFR are reachable there)
  python scripts/research_ofr.py --fixture DIR   # smoke test on made-up data (MKT.csv, FRED csvs, ofr_fsi.csv)
"""
import argparse, bisect, datetime as dt, json, pathlib, sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import research_v4 as R  # noqa: E402
import research_v4d as V  # noqa: E402
from collect import ROOT  # noqa: E402

OUT = ROOT / "research" / "ofr"
PLAN = json.loads((OUT / "preregistration.json").read_text())
SEED, BLOCK, DRAWS, WARM, LAG = 20261201, 63, 2000, 1000, 2
STATES = PLAN["v4_score"]["states"]
MINS = [s["min_score"] for s in STATES]
CONF = {"confirmation": {"escalate_after_days": 1, "deescalate_after_days": 5}}
r3 = R.r3


def past_rank_score(obs):
    """[(date, value)] ascending -> [(date, score 0-100)] with the warm-up left out. Expanding rank, ties count half."""
    vals = np.array([v for _, v in obs])
    out = []
    for i in range(WARM - 1, len(vals)):
        h = vals[: i + 1]
        out.append((obs[i][0], round(100 * ((h < vals[i]).sum() + 0.5 * (h == vals[i]).sum()) / len(h))))
    return out


def state_index(score):
    idx = np.full(len(score), -1)
    ok = ~np.isnan(score)
    idx[ok] = np.sum(score[ok, None] >= np.array(MINS)[None, :], axis=1) - 1
    return idx


def spells(pub, idx):
    """Median length in trading days of uninterrupted runs of each state, over the days in idx."""
    out = {k: [] for k in range(len(STATES))}
    run_s, run_n = None, 0
    for i in idx:
        s = int(pub[i])
        if s == run_s:
            run_n += 1
        else:
            if run_s is not None:
                out[run_s].append(run_n)
            run_s, run_n = s, 1
    if run_s is not None:
        out[run_s].append(run_n)  # the last run is still open; counted as it stands
    return out


def table(D, pub, idx):
    y, f = D.O["O1"][idx], D.fall63[idx]
    p = pub[idx]
    sp = spells(pub, idx)
    rows = []
    for s, st in enumerate(STATES):
        sel = (p == s) & ~np.isnan(y)
        rows.append({"state": st["name"], "days": int((p == s).sum()), "days_with_outcome": int(sel.sum()),
                     "share_O1": r3(y[sel].mean()) if sel.any() else None,
                     "fall63_5th_percentile": r3(np.percentile(f[sel], 5)) if sel.any() else None,
                     "spells": len(sp[s]), "median_spell_trading_days": int(np.median(sp[s])) if sp[s] else None})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    D = R.Data(a.fixture)
    days = D.days
    text = (pathlib.Path(a.fixture) / "ofr_fsi.csv").read_text() if a.fixture else V.get(V.OFR_URL)
    ofr = V.table(text, "Date", "OFR FSI")
    if len(ofr) < WARM + 500:
        raise SystemExit(f"OFR file too short: {len(ofr)} rows")
    # the score is computed on OFR's own dates, then put on market days with the 2-day lag
    v4 = R.asof(past_rank_score(ofr), days, lag=LAG)
    v4[: bisect.bisect_left(days, ofr[WARM - 1][0])] = np.nan
    rule3 = json.loads((ROOT / "rules" / "v3.json").read_text())
    v3, v3i = R.v3_scores(D, rule3)
    v4i = state_index(v4)
    y1 = D.O["O1"]
    first_scored = int(np.flatnonzero(~np.isnan(v4))[0])
    full = np.zeros(D.N, bool)
    full[first_scored:] = True
    pub4 = R.publish(v4i, CONF, full)
    pub3 = R.publish(v3i, rule3, D.mask("1990-01-02"))

    # judged sample: 2007-01-03 on, both scores and O1 present
    m = D.mask(R.TEST_FROM) & ~np.isnan(v4) & ~np.isnan(v3) & ~np.isnan(y1) & (pub4 >= 0) & (pub3 >= 0)
    idx = np.flatnonzero(m)
    a4, a3 = R.auroc(v4[idx], y1[idx]), R.auroc(v3[idx], y1[idx])
    rng = np.random.default_rng(SEED)
    n, nb = len(idx), -(-len(idx) // BLOCK)
    diffs = []
    for _ in range(DRAWS):
        st = rng.integers(0, n - BLOCK + 1, nb)
        take = idx[(st[:, None] + np.arange(BLOCK)[None, :]).ravel()[:n]]
        diffs.append(R.auroc_fast(v4[take], y1[take]) - R.auroc_fast(v3[take], y1[take]))
    ci = [r3(np.nanpercentile(diffs, 2.5)), r3(np.nanpercentile(diffs, 97.5))]
    by = table(D, pub4, idx)
    ladder = [r["share_O1"] for r in by]
    n2 = all(r["days_with_outcome"] >= 60 for r in by) and all(b > a for a, b in zip(ladder, ladder[1:]))
    years = n / 252
    ch4 = int((np.diff(pub4[idx]) != 0).sum())
    ch3 = int((np.diff(pub3[idx]) != 0).sum())
    crit = {"N1": {"v4": r3(a4), "v3_long": r3(a3), "difference": r3(a4 - a3), "interval_95": ci,
                   "pass": bool(a4 - a3 >= -0.01)},
            "N2": {"share_O1_by_state": dict(zip([s["name"] for s in STATES], ladder)), "pass": bool(n2)},
            "N3": {"v4_changes_per_year": r3(ch4 / years), "v3_long_changes_per_year": r3(ch3 / years),
                   "pass": bool(ch4 <= 1.25 * ch3)}}
    other = {}
    for o in ("O2", "O3"):
        yo = D.O[o]
        mo = m & ~np.isnan(yo)
        other[o] = {"v4": r3(R.auroc(v4[mo], yo[mo])), "v3_long": r3(R.auroc(v3[mo], yo[mo]))}
    # page table: from the first scored day to the last day with a known outcome, published v4 states
    page_idx = np.flatnonzero(full & ~np.isnan(y1) & (pub4 >= 0))
    recent_idx = page_idx[np.array(days)[page_idx] >= "2020-01-02"]
    out = {"generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "warning": "Hindsight on today's OFR vintage. Not part of the ledger. Not a forecast. Plan: preregistration.json.",
           "fixture": bool(a.fixture),
           "ofr_file": {"rows": len(ofr), "first": ofr[0][0], "last": ofr[-1][0]},
           "judged_sample": {"from": days[idx[0]], "to": days[idx[-1]], "days": n, "share_O1": r3(y1[idx].mean())},
           "criteria": crit,
           "verdict": "pass" if all(c["pass"] for c in crit.values()) else "fail",
           "also": {"auroc_other_outcomes": other, "v4_by_state_judged_sample": by},
           "page": {"first": days[page_idx[0]], "last": days[page_idx[-1]], "horizon_trading_days": 63, "fall_pct": 10,
                    "share_O1_all_days": r3(y1[page_idx].mean()), "states": table(D, pub4, page_idx)},
           "since_2020": {"first": days[recent_idx[0]], "last": days[recent_idx[-1]], "states": table(D, pub4, recent_idx)}
           if len(recent_idx) else None}
    pathlib.Path(a.out).mkdir(parents=True, exist_ok=True)
    (pathlib.Path(a.out) / "results.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("judged_sample", "criteria", "verdict")}, indent=1))


if __name__ == "__main__":
    main()
