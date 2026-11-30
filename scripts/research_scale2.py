#!/usr/bin/env python3
"""Score scale research, round 2: the past-rank score against published indices, same test for all.

Hindsight comparison on revised data; not part of the ledger; not a forecast. Plan and readings fixed in
research/scale/preregistration2.json before this script produced any number. No rule change.

  python scripts/research_scale2.py
  python scripts/research_scale2.py --fixture DIR   # smoke test on made-up data
"""
import argparse, bisect, datetime as dt, json, pathlib, sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import research_v4 as R  # noqa: E402
import research_v4d as V  # noqa: E402
import research_scale as S  # noqa: E402
from collect import ROOT, fetch_series  # noqa: E402

SEED, BLOCK, DRAWS = 20261130, 63, 2000
ENTRANTS = ["P", "Z", "OFR_rank"]
OFFICIAL = ["ofr_fsi", "ciss_us", "stlfsi", "kcfsi", "nfci"]
r3 = R.r3


def past_z(x):
    """(x - mean) / sd with both taken over the non-missing values up to and including the day."""
    out = np.full(len(x), np.nan)
    ok = ~np.isnan(x)
    v = np.where(ok, x, 0.0)
    n, s1, s2 = np.cumsum(ok), np.cumsum(v), np.cumsum(v * v)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = s1 / n
        sd = np.sqrt(np.maximum(s2 / n - mean ** 2, 0))
        z = (x - mean) / sd
    out[ok & (n >= 250) & (sd > 0)] = z[ok & (n >= 250) & (sd > 0)]
    return out


def indicators(D, fixture, notes):
    days, N, P = D.days, D.N, D.P
    rule = json.loads((ROOT / "rules" / "v3.json").read_text())
    ind = {"v3_long": R.v3_scores(D, rule)[0]}

    def fred(sid):
        try:
            return fetch_series(sid, "1970-01-01", fixture)
        except Exception as e:  # noqa: BLE001
            notes[sid] = f"unavailable: {e}"
            return []

    ind["vix"] = np.where(np.array(days) >= "1990-01-02", D.vol, np.nan)
    v3m = fred("VXVCLS")
    if v3m:
        ind["vix_term"] = ind["vix"] / R.asof(v3m, days)
        ind["vix_term"][: bisect.bisect_left(days, v3m[0][0])] = np.nan
    ind["nfci"] = D.nfci
    for name, sid in (("anfci", "ANFCI"), ("stlfsi", "STLFSI4")):
        s = fred(sid)
        if s:
            ind[name] = R.asof(s, days, lag=5)
    s = fred("KCFSI")
    if s:
        last = {}
        for i, d in enumerate(days):
            last[d[:7]] = i
        x = np.full(N, np.nan)
        for d, v in s:
            if d[:7] in last and last[d[:7]] + 10 < N:
                x[last[d[:7]] + 10:] = v
        ind["kcfsi"] = x
    for name, url, lag, cols in (("ofr_fsi", V.OFR_URL, 2, ("Date", "OFR FSI")),
                                 ("ciss_us", V.CISS_URL, 1, ("TIME_PERIOD", "OBS_VALUE"))):
        try:
            text = (pathlib.Path(fixture) / f"{name}.csv").read_text() if fixture else V.get(url)
            s = V.table(text, *cols)
            if len(s) < 500:
                raise RuntimeError(f"only {len(s)} rows")
            x = R.asof(s, days, lag=lag)
            x[: bisect.bisect_left(days, s[0][0])] = np.nan
            ind[name] = x
        except Exception as e:  # noqa: BLE001
            notes[name] = f"unavailable: {type(e).__name__}: {e}"
    ind["credit_spread"] = D.baa
    ind["yield_curve"] = -D.t10y3m
    ind["drawdown"] = D.dd
    ma = np.full(N, np.nan)
    cs = np.concatenate([[0], np.cumsum(P)])
    ma[199:] = (cs[200:] - cs[:-200]) / 200
    ind["below_200dma"] = 100 * (1 - P / ma)
    ind["realized_vol"] = D.rv
    # entrants
    h0 = bisect.bisect_left(days, S.HIST_FROM)
    cut = lambda x: np.where(np.arange(N) >= h0, x, np.nan)
    inputs = [cut(D.vol), cut(D.baa), cut(-D.t10y3m), cut(D.nfci), cut(D.dd)]
    ind["P"], _ = S.score_from(inputs)
    z = np.mean([past_z(x) for x in inputs], axis=0)
    z[np.cumsum(~np.isnan(z)) <= S.WARM] = np.nan
    ind["Z"] = z
    if "ofr_fsi" in ind:
        r = np.round(100 * S.past_rank(ind["ofr_fsi"]))
        r[np.cumsum(~np.isnan(ind["ofr_fsi"])) <= S.WARM] = np.nan
        ind["OFR_rank"] = r
    return ind


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--out", default=str(S.OUT))
    a = ap.parse_args()
    D = R.Data(a.fixture)
    days = D.days
    notes = {}
    ind = indicators(D, a.fixture, notes)
    names = list(ind)
    y1, y2, fall = D.O["O1"], D.O["O2"], D.fall63
    near_high = D.dd < 5

    def m8(s, y):
        order = np.argsort(s, kind="mergesort")
        groups = np.array_split(order, 10)
        shares = np.array([y[g].mean() for g in groups])
        return V.spearman(np.arange(10.0), shares), [r3(x) for x in shares]

    def measures(Sx, idx):
        s, a1, a2, f, nh = Sx[idx], y1[idx], y2[idx], fall[idx], near_high[idx]
        lo, hi = np.percentile(s, 100 / 3), np.percentile(s, 80)
        sp, shares = m8(s, a1)
        return {"M1": R.auroc_fast(s, a1), "M2": R.auroc_fast(s, a2),
                "M3": R.auroc_fast(s[nh], a1[nh]) if nh.sum() > 50 else np.nan,
                "M4": V.spearman(s, -f), "M5": float(a1[s <= lo].mean()), "M6": float(a1[s >= hi].mean()),
                "M8": sp, "tenths": shares}

    ok = D.mask(R.TEST_FROM) & ~np.isnan(y1) & ~np.isnan(y2)
    for n in names:
        ok &= ~np.isnan(ind[n])
    idx = np.flatnonzero(ok)
    M = {n: measures(ind[n], idx) for n in names}
    better_high = {"M1": 1, "M2": 1, "M3": 1, "M4": 1, "M5": -1, "M6": 1}
    pts = {n: {} for n in names}
    for m, sign in better_high.items():
        for n in names:
            v = M[n][m]
            others = [M[o][m] for o in names if o != n]
            pts[n][m] = 100 * sum(1 for o in others if np.isnan(o) or (not np.isnan(v) and sign * v >= sign * o)) / len(others)
    overall = {n: float(np.mean(list(pts[n].values()))) for n in names}
    # bootstrap of M1 differences to P
    rng = np.random.default_rng(SEED)
    n_ = len(idx)
    nb = -(-n_ // BLOCK)
    diffs = {n: [] for n in names if n != "P"}
    for _ in range(DRAWS):
        st = rng.integers(0, n_ - BLOCK + 1, nb)
        take = idx[(st[:, None] + np.arange(BLOCK)[None, :]).ravel()[:n_]]
        yy = y1[take]
        b = R.auroc_fast(ind["P"][take], yy)
        for n in diffs:
            diffs[n].append(R.auroc_fast(ind[n][take], yy) - b)
    lo_q, hi_q = 100 * (0.10 / 3) / 2, 100 * (1 - (0.10 / 3) / 2)
    iv = {n: [r3(np.nanpercentile(v, lo_q)), r3(np.nanpercentile(v, hi_q))] for n, v in diffs.items()}

    def reading(n):  # of (n minus P)
        lo, hi = iv[n]
        return "ahead of P" if lo > 0 else "behind P" if hi < 0 else "not distinguishable"

    order = sorted(names, key=lambda n: -overall[n])
    out = {"generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "warning": "Hindsight comparison on revised data. Not part of the ledger. Not a forecast. Plan: preregistration2.json.",
           "fixture": bool(a.fixture), "unavailable": notes,
           "sample": {"from": days[idx[0]], "to": days[idx[-1]], "days": int(n_), "base_rate_10pct_fall": r3(y1[idx].mean()),
                      "days_near_high": int(near_high[idx].sum())},
           "scorecard": [{"indicator": n, "rank": k + 1, "overall": round(overall[n], 1),
                          "measures": {m: r3(v) for m, v in M[n].items() if m != "tenths"},
                          "share_followed_by_10pct_fall_by_tenth": M[n]["tenths"],
                          "spearman_with_P": r3(V.spearman(ind[n][idx], ind["P"][idx])),
                          **({} if n == "P" else {"M1_minus_P_interval_96_7": iv[n], "reading": reading(n)})}
                         for k, n in enumerate(order)],
           "answers": {
               "Q1_official_indices_against_P": {n: {"M1": r3(M[n]["M1"]), "M1_minus_P": iv[n], "reading": reading(n)}
                                                  for n in OFFICIAL if n in ind},
               "Q2_Z_against_P": {"M1_Z": r3(M["Z"]["M1"]), "M1_P": r3(M["P"]["M1"]), "Z_minus_P": iv["Z"], "reading": reading("Z"),
                                  "M8_Z": r3(M["Z"]["M8"]), "M8_P": r3(M["P"]["M8"])},
               "Q3_OFR_rank_against_P": ({"M1_OFR_rank": r3(M["OFR_rank"]["M1"]), "OFR_rank_minus_P": iv["OFR_rank"],
                                          "reading": reading("OFR_rank"), "M8_OFR_rank": r3(M["OFR_rank"]["M8"]),
                                          "M8_P": r3(M["P"]["M8"])} if "OFR_rank" in ind else None),
               "Q4_ranks": {n: {"rank": order.index(n) + 1, "of": len(names), "overall": round(overall[n], 1)}
                            for n in ENTRANTS + ["v3_long"] if n in ind}}}
    pathlib.Path(a.out).mkdir(parents=True, exist_ok=True)
    (pathlib.Path(a.out) / "results2.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["answers"], indent=1))
    for row in out["scorecard"]:
        print(row["rank"], row["indicator"], row["overall"], row["measures"])


if __name__ == "__main__":
    main()
