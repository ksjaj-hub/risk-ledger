#!/usr/bin/env python3
"""Score scale research: is a number defined by one yardstick (rank against the past) right in an orderly way?

Hindsight on revised data; not part of the ledger; not a forecast. Everything tested here and every
pass criterion is fixed in research/scale/preregistration.json, committed before this script produced
any number. The rule in force does not change.

  python scripts/research_scale.py                      # live (FRED_API_KEY, French library, Yahoo)
  python scripts/research_scale.py --fixture DIR        # smoke test on made-up data
  python scripts/research_scale.py --yahoo-dir DIR      # read y_<symbol>.json chart files instead of fetching
"""
import argparse, bisect, datetime as dt, json, pathlib, sys, urllib.parse, urllib.request

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from collect import ROOT  # noqa: E402
import research_v4 as R  # noqa: E402

OUT = ROOT / "research" / "scale"
A = ("1990-01-02", "2006-12-29")
B_FROM = "2007-01-03"
HIST_FROM = "1986-01-02"
WARM = 1000
SEED = 20261129
BANDS5 = [(0, 19), (20, 39), (40, 59), (60, 79), (80, 100)]
BANDS10 = [(a, a + 9 if a < 90 else 100) for a in range(0, 100, 10)]
INTL = {"^N225": "Nikkei 225", "^FTSE": "FTSE 100", "^GDAXI": "DAX", "^FCHI": "CAC 40", "^HSI": "Hang Seng",
        "^KS11": "KOSPI", "^AXJO": "S&P/ASX 200", "^GSPTSE": "S&P/TSX Composite", "^BSESN": "BSE Sensex",
        "^SSMI": "SMI"}
r3 = R.r3


# ---------------------------------------------------------------- the score
def past_rank(x, window=None):
    """Rank of x[t] among x[s], s <= t (non-NaN), as a share: (below + half of equal) / count."""
    out = np.full(len(x), np.nan)
    for t in range(len(x)):
        if np.isnan(x[t]):
            continue
        h = x[max(0, t - window + 1): t + 1] if window else x[: t + 1]
        h = h[~np.isnan(h)]
        out[t] = ((h < x[t]).sum() + 0.5 * (h == x[t]).sum()) / len(h)
    return out


def score_from(inputs, window=None):
    """Steps 1 to 3. Returns (score 0-100 whole numbers with the warm-up blanked, plain average x100)."""
    ranks = [past_rank(x, window) for x in inputs]
    avg = np.mean(ranks, axis=0)  # NaN when any input is missing
    sc = np.round(100 * past_rank(avg, window))
    seen = np.cumsum(~np.isnan(avg))
    sc[seen <= WARM] = np.nan
    plain = 100 * avg
    plain[seen <= WARM] = np.nan
    return sc, plain


# ---------------------------------------------------------------- measures
def band_table(score, y, v, bands):
    rows = []
    for a, b in bands:
        m = (score >= a) & (score <= b)
        my, mv = m & ~np.isnan(y), m & ~np.isnan(v)
        rows.append({"from": a, "to": b, "days": int(my.sum()),
                     "share_O1": r3(y[my].mean()) if my.any() else None,
                     "median_V1": r3(np.median(v[mv])) if mv.any() else None})
    return rows


def k1(rows):
    s = [r["share_O1"] for r in rows]
    if any(x is None for x in s):
        return False
    dips = [s[i] - s[i + 1] for i in range(len(s) - 1) if s[i + 1] < s[i]]
    return len(dips) <= 1 and all(d <= 0.010 + 1e-12 for d in dips) and s[-1] >= 2 * s[0] and s[-1] > 0


def k2(rows):
    v = [r["median_V1"] for r in rows]
    return all(x is not None for x in v) and all(v[i + 1] > v[i] for i in range(len(v) - 1))


def spearman(rows):
    use = [(i, r["share_O1"]) for i, r in enumerate(rows) if r["days"] >= 50 and r["share_O1"] is not None]
    if len(use) < 3:
        return None, len(use)
    a = np.array([u[0] for u in use], float)
    b = np.array([u[1] for u in use], float)
    rk = lambda z: np.array([(z < q).sum() + 0.5 * ((z == q).sum() - 1) for q in z])
    ra, rb = rk(a), rk(b)
    if ra.std() == 0 or rb.std() == 0:
        return None, len(use)
    return float(np.corrcoef(ra, rb)[0, 1]), len(use)


def moves(score):
    s = score[~np.isnan(score)]
    d = np.abs(np.diff(s))
    return {"distinct_values": int(len(np.unique(s))), "median_abs_daily_change": r3(np.median(d)),
            "mean_abs_daily_change": r3(d.mean()), "share_of_days_unchanged": r3((d == 0).mean()),
            "share_of_days_moving_10_or_more": r3((d >= 10).mean())}


def episodes(P, days, i0):
    """Falls of 15% or more from a running high to the following low, running high starting at i0."""
    out, pk, lo = [], i0, i0
    for i in range(i0 + 1, len(P)):
        if P[i] > P[pk]:
            if P[lo] / P[pk] - 1 <= -0.15:
                out.append((pk, lo))
            pk = lo = i
        elif P[i] < P[lo]:
            lo = i
    if P[lo] / P[pk] - 1 <= -0.15:
        out.append((pk, lo))
    return out


def forward(P, ret):
    N = len(P)
    y, v = np.full(N, np.nan), np.full(N, np.nan)
    for i in range(N):
        if i + 63 < N:
            y[i] = float(P[i + 1: i + 64].min() / P[i] - 1 <= -0.10)
        if i + 21 < N:
            v[i] = ret[i + 1: i + 22].std() * 100
    return y, v


# ---------------------------------------------------------------- US part
def us(fixture):
    D = R.Data(fixture)
    rule = json.loads((ROOT / "rules" / "v3.json").read_text())
    h0 = bisect.bisect_left(D.days, HIST_FROM)
    cut = lambda x: np.where(np.arange(D.N) >= h0, x, np.nan)
    inputs = [cut(D.vol), cut(D.baa), cut(-D.t10y3m), cut(D.nfci), cut(D.dd)]
    P, plain = score_from(inputs)
    S1, _ = score_from(inputs, window=2520)
    vixrank = np.round(100 * past_rank(cut(D.vol)))
    vixrank[np.isnan(P)] = np.nan
    v3, _ = R.v3_scores(D, rule)
    y, v = forward(D.P, D.ret)
    mA = D.mask(*A) & ~np.isnan(P)
    mB = D.mask(B_FROM) & ~np.isnan(P) & ~np.isnan(y)
    rng = np.random.default_rng(SEED)
    res = {"first_scored_day": D.days[int(np.flatnonzero(~np.isnan(P))[0])], "market_last": D.days[-1], "periods": {}}
    crit = {"K1": {}, "K2": {}, "K3": {}, "K4": {}}
    for name, m in (("A", mA), ("B", mB)):
        idx = np.flatnonzero(m)
        t5, t10 = band_table(P[m], y[m], v[m], BANDS5), band_table(P[m], y[m], v[m], BANDS10)
        v3b = [(a, a + 9 if a < 90 else 100) for a in range(0, 100, 10)]
        t10v3 = band_table(v3[m], y[m], v[m], v3b)
        au = {k: r3(R.auroc(s[m], y[m])) for k, s in (("P", P), ("v3_long", v3), ("vix_rank_alone", vixrank),
                                                       ("S1_rolling_10y", S1), ("S2_plain_average", plain))}
        ci, diff, n = R.boot({"P": P[m], "v3_long": v3[m], "vix_rank_alone": vixrank[m]}, y[m], "v3_long", rng)
        _, diff_vix, _ = R.boot({"P": P[m], "vix_rank_alone": vixrank[m]}, y[m], "vix_rank_alone", rng)
        sp, nb = spearman(t10)
        spv, nbv = spearman(t10v3)
        res["periods"][name] = {
            "first": D.days[idx[0]], "last": D.days[idx[-1]], "days": int(m.sum()),
            "share_of_days_with_O1": r3(np.nanmean(y[m])), "five_bands": t5, "ten_bands": t10,
            "ten_bands_v3_long": t10v3, "auroc_O1": au, "auroc_interval_90": ci,
            "difference_to_v3_long_interval_90": diff, "P_minus_vix_rank_interval_90": diff_vix.get("P"),
            "spearman_ten_bands": {"P": r3(sp), "bands_used": nb, "v3_long": r3(spv), "v3_bands_used": nbv}}
        d = (au["P"] or 0) - (au["v3_long"] or 0)
        crit["K1"][name] = bool(k1(t5))
        crit["K2"][name] = bool(k2(t5))
        crit["K3"][name] = bool(d >= -0.01 - 1e-9 and (name == "A" or (diff.get("P") and diff["P"][0] >= -0.05)))
        crit["K4"][name] = bool(sp is not None and sp >= 0.80)
    # K5 episodes
    i90 = bisect.bisect_left(D.days, "1990-01-02")
    eps, hot, counted = [], 0, 0
    for pk, lo in episodes(D.P, D.days, i90):
        first10 = next((i for i in range(pk + 1, lo + 1) if D.P[i] / D.P[pk] - 1 <= -0.10), None)
        to80 = next((i - pk for i in range(pk, min(D.N, lo + 1)) if not np.isnan(P[i]) and P[i] >= 80), None)
        e = {"high": D.days[pk], "low": D.days[lo], "fall_pct": r3(100 * (D.P[lo] / D.P[pk] - 1)),
             "score_on_high": r3(P[pk]), "v3_long_on_high": r3(v3[pk]),
             "first_day_10pct_down": D.days[first10] if first10 else None,
             "score_that_day": r3(P[first10]) if first10 else None,
             "trading_days_high_to_10pct_down": first10 - pk if first10 else None,
             "trading_days_high_to_score_80": to80}
        if first10 and not np.isnan(P[first10]):
            counted += 1
            hot += P[first10] >= 60
        eps.append(e)
    res["episodes"] = eps
    crit["K5"] = {"episodes_counted": counted, "score_60_or_more": int(hot),
                  "share": r3(hot / counted) if counted else None, "pass": bool(counted and hot / counted >= 0.75)}
    scored = D.mask("1990-01-02") & ~np.isnan(P)
    res["how_it_moves"] = {"P": moves(P[scored]), "v3_long": moves(v3[scored])}
    ok = scored & ~np.isnan(vixrank)
    res["correlation_P_with_vix_rank"] = r3(np.corrcoef(P[ok], vixrank[ok])[0, 1])
    last = int(np.flatnonzero(~np.isnan(P))[-1])
    res["latest"] = {"day": D.days[last], "P": r3(P[last]), "v3_long": r3(v3[last]),
                     "input_ranks_x100": dict(zip(["vix", "baa_spread", "curve", "nfci", "drawdown"],
                                                  [r3(100 * past_rank(x)[last]) for x in inputs]))}
    for k in ("K1", "K2", "K3", "K4"):
        crit[k]["pass"] = bool(crit[k]["A"] and crit[k]["B"])
    rows = [(D.days[i], P[i], plain[i], v3[i]) for i in np.flatnonzero(scored)]
    return res, crit, rows


# ---------------------------------------------------------------- fresh markets
def yahoo(sym, ydir):
    if ydir:
        return json.loads((pathlib.Path(ydir) / f"y_{urllib.parse.quote(sym)}.json").read_text())
    url = (f"https://query2.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}"
           "?period1=0&period2=1800000000&interval=1d")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def intl(ydir, fixture):
    rng = np.random.default_rng(SEED + 1)
    per, pool_s, pool_y, pool_v, blocks, notes = {}, [], [], [], [], {}
    for sym, label in INTL.items():
        try:
            if fixture:
                g = np.random.default_rng(abs(hash(sym)) % 2 ** 31)
                vol = np.exp(np.cumsum(g.normal(0, 0.05, 6000)) * 0.2) * 0.01
                c = 100 * np.exp(np.cumsum(g.normal(0.0002, 1, 6000) * vol))
                dates = [(dt.date(1995, 1, 2) + dt.timedelta(days=int(i))).isoformat() for i in range(6000)]
            else:
                r = yahoo(sym, ydir)["chart"]["result"][0]
                pairs = [(t, x) for t, x in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if x and x > 0]
                dates = [dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat() for t, _ in pairs]
                c = np.array([x for _, x in pairs], float)
        except Exception as e:  # noqa: BLE001
            notes[label] = f"unavailable: {type(e).__name__}"
            continue
        ret = np.concatenate([[0.0], c[1:] / c[:-1] - 1])
        n = len(c)
        dd, rv = np.full(n, np.nan), np.full(n, np.nan)
        for i in range(n):
            if i >= 251:
                dd[i] = 100 * (1 - c[i] / c[i - 251: i + 1].max())
            if i >= 21:
                rv[i] = ret[i - 20: i + 1].std() * 100
        sc, _ = score_from([dd, rv])
        y, v = forward(c, ret)
        m = ~np.isnan(sc) & ~np.isnan(y)
        t5 = band_table(sc[m], y[m], v[m], BANDS5)
        per[label] = {"first_scored": dates[int(np.flatnonzero(m)[0])], "last_scored": dates[int(np.flatnonzero(m)[-1])],
                      "days": int(m.sum()), "biggest_one_day_move_pct": r3(100 * np.abs(ret).max()),
                      "share_of_days_with_O1": r3(y[m].mean()), "auroc_O1": r3(R.auroc(sc[m], y[m])),
                      "five_bands": t5, "top_above_bottom": bool(t5[-1]["share_O1"] is not None and t5[0]["share_O1"] is not None
                                                                 and t5[-1]["share_O1"] > t5[0]["share_O1"])}
        pool_s.append(sc[m]); pool_y.append(y[m]); pool_v.append(v[m])
        blocks.append(int(m.sum()))
    if not per:
        return {"note": notes}, {"pass": None, "reason": "no index could be read"}
    S, Y, V = np.concatenate(pool_s), np.concatenate(pool_y), np.concatenate(pool_v)
    t5 = band_table(S, Y, V, BANDS5)
    au = R.auroc(S, Y)
    offs = np.concatenate([[0], np.cumsum(blocks)])
    vals = []
    for _ in range(R.DRAWS):
        take = []
        for k, nk in enumerate(blocks):
            nb = -(-nk // R.BLOCK)
            st = rng.integers(0, nk - R.BLOCK + 1, nb)
            take.append((offs[k] + (st[:, None] + np.arange(R.BLOCK)[None, :]).ravel()[:nk]))
        tk = np.concatenate(take)
        vals.append(R.auroc_fast(S[tk], Y[tk]))
    lo, hi = float(np.nanpercentile(vals, 5)), float(np.nanpercentile(vals, 95))
    n_top = sum(p["top_above_bottom"] for p in per.values())
    res = {"indices": per, "unavailable": notes, "pooled": {"days": int(len(S)), "share_of_days_with_O1": r3(Y.mean()),
           "five_bands": t5, "ten_bands": band_table(S, Y, V, BANDS10), "auroc_O1": r3(au), "auroc_interval_90": [r3(lo), r3(hi)]}}
    crit = {"indices_read": len(per), "pooled_ladder": bool(k1(t5)), "indices_top_above_bottom": int(n_top),
            "auroc_lower_end": r3(lo),
            "pass": bool(len(per) == len(INTL) and k1(t5) and n_top >= 8 and lo > 0.55)}
    return res, crit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--yahoo-dir")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    usres, crit, rows = us(a.fixture)
    ires, k6 = intl(a.yahoo_dir, a.fixture)
    crit["K6"] = k6
    first4 = all(crit[k]["pass"] for k in ("K1", "K2", "K3", "K4"))
    if not first4:
        verdict = "Not proposed. v3 stays."
    elif crit["K5"]["pass"] and k6["pass"]:
        verdict = "All six pass. P may be put to the owner as the number for a rule v4, shadow record first."
    elif crit["K5"]["pass"]:
        verdict = "Right on US history, not confirmed on fresh data. Not proposed as a rule. Shadow record only."
    else:
        verdict = "K1 to K4 pass, K5 fails. Not proposed as a rule."
    doc = {"generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "warning": "Hindsight on revised data. Past frequencies, not forecasts. Plan and criteria: preregistration.json.",
           "fixture": bool(a.fixture), "criteria": crit, "verdict": verdict, "us": usres, "fresh_markets": ires}
    (out / "results.json").write_text(json.dumps(doc, indent=1) + "\n")
    with open(out / "daily.csv", "w") as f:
        f.write("date,P,plain_average,v3_long_score\n")
        for d, p, pl, v in rows:
            f.write(f"{d},{int(p)},{pl:.1f},{'' if np.isnan(v) else int(v)}\n")
    print(json.dumps({"criteria": crit, "verdict": verdict}, indent=1))


if __name__ == "__main__":
    main()
