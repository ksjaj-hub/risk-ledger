#!/usr/bin/env python3
"""Score scale research, round 4: the deep backtest of the two-input score (F2).

Hindsight; not part of the ledger; not a forecast. Everything tested here and every criterion is fixed in
research/scale/preregistration4.json, committed before this script produced any number on real data.
The rule in force does not change.

Each section writes its own file under research/scale/deep/. A rerun skips sections that are already
there (use --force to redo), so a run that stops half way can be picked up.

  python scripts/research_scale4.py                      # live (FRED_API_KEY, French library, Yahoo, OFR, ECB)
  python scripts/research_scale4.py --fixture DIR        # smoke test on made-up data
  python scripts/research_scale4.py --yahoo-dir DIR      # read y_<symbol>.json chart files instead of fetching
"""
import argparse, bisect, datetime as dt, json, pathlib, sys

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from collect import ROOT  # noqa: E402
import research_v4 as R  # noqa: E402
import research_scale as S  # noqa: E402
import research_scale2 as S2  # noqa: E402

OUT = ROOT / "research" / "scale"
SEED, DRAWS = 20261202, 2000
PAIRS = [(5, 5), (21, 5), (21, 10), (63, 10), (63, 20), (126, 10), (126, 20), (252, 20)]
MAIN = (63, 10)
GROUPS = {63: [p for p in PAIRS if p[0] <= 63], 126: [p for p in PAIRS if p[0] == 126], 252: [p for p in PAIRS if p[0] == 252]}
US_ERAS = [("1930-1949", None, "1949-12-31"), ("1950-1969", "1950-01-01", "1969-12-31"),
           ("1970-1989", "1970-01-01", "1989-12-31"), ("1990-2006", "1990-01-02", "2006-12-29"),
           ("2007 on", "2007-01-03", None)]
VIX_ERAS = [("1990-2006", "1990-01-02", "2006-12-29"), ("2007-2019", "2007-01-03", "2019-12-31"), ("2020 on", "2020-01-01", None)]
RIVAL_PAIRS = [(21, 5), (63, 10), (126, 10)]
RIVALS = ["vix_rank_alone", "ofr_fsi", "ciss_us", "v3_long", "P"]
r3 = R.r3
key = lambda h, x: f"{h}d_{x}pct"


# ---------------------------------------------------------------- markets and scores
class Market:
    """One market: prices, the two price inputs, F2r, and everything that is measured afterwards."""

    def __init__(self, name, days, P, ret):
        self.name, self.days, self.P, self.ret, self.N = name, days, P, ret, len(P)
        N = self.N
        self.dd, self.rv = np.full(N, np.nan), np.full(N, np.nan)
        if N > 252:
            self.dd[251:] = 100 * (1 - P[251:] / windows(P, 252).max(axis=1))
            self.rv[20:] = windows(ret, 21).std(axis=1) * 100
        self.y, self.fvol, self.fret = {}, {}, {}
        for h in sorted({p[0] for p in PAIRS}):
            lo = np.full(N, np.nan)
            if N > h:
                w = windows(P[1:], h).min(axis=1)
                lo[: len(w)] = w / P[: len(w)] - 1
            for hh, x in PAIRS:
                if hh == h:
                    self.y[(h, x)] = np.where(np.isnan(lo), np.nan, lo <= -x / 100)
        for h in (21, 63):
            v, f = np.full(N, np.nan), np.full(N, np.nan)
            if N > h:
                w = windows(ret[1:], h).std(axis=1) * 100
                v[: len(w)] = w
                f[: N - h] = 100 * (P[h:] / P[: N - h] - 1)
            self.fvol[h], self.fret[h] = v, f
        self.score = {}

    def f2(self, name, a, b):
        """100 x plain average of two ranks against own past, whole numbers, first 1,000 scored days blanked."""
        _, plain = S.score_from([a, b])
        self.score[name] = np.round(plain)
        return self.score[name]

    def span(self, a=None, b=None):
        i0 = bisect.bisect_left(self.days, a) if a else 0
        i1 = bisect.bisect_right(self.days, b) if b else self.N
        m = np.zeros(self.N, bool)
        m[i0:i1] = True
        return m


def us_long(mkt):
    days = sorted(mkt)
    ret = np.array([mkt[d] for d in days]) / 100
    M = Market("US total market (Ken French)", days, np.exp(np.cumsum(np.log1p(ret))), ret)
    M.f2("F2r", M.dd, M.rv)
    return M


def us_vix(D):
    M = Market("US total market (Ken French), 1985 on", D.days, D.P, D.ret)
    h0 = bisect.bisect_left(D.days, S.HIST_FROM)
    cut = lambda x: np.where(np.arange(D.N) >= h0, x, np.nan)
    M.vol = cut(D.vol)
    M.f2("F2v", M.vol, cut(M.dd))
    M.vixrank = 100 * S.past_rank(M.vol)
    M.vixrank[np.isnan(M.score["F2v"])] = np.nan
    return M


def world(ydir, fixture):
    out, notes = [], {}
    for sym, label in S.INTL.items():
        try:
            if fixture:
                g = np.random.default_rng(sum(map(ord, sym)))
                vol = np.exp(np.cumsum(g.normal(0, 0.05, 6000)) * 0.2) * 0.01
                c = 100 * np.exp(np.cumsum(g.normal(0.0002, 1, 6000) * vol))
                dates = [(dt.date(1995, 1, 2) + dt.timedelta(days=int(i))).isoformat() for i in range(6000)]
            else:
                r = S.yahoo(sym, ydir)["chart"]["result"][0]
                pairs = [(t, x) for t, x in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if x and x > 0]
                dates = [dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat() for t, _ in pairs]
                c = np.array([x for _, x in pairs], float)
            M = Market(label, dates, c, np.concatenate([[0.0], c[1:] / c[:-1] - 1]))
            M.f2("F2r", M.dd, M.rv)
            out.append(M)
        except Exception as e:  # noqa: BLE001
            notes[label] = f"unavailable: {type(e).__name__}"
    return out, notes


# ---------------------------------------------------------------- statistics
def int_ranks(s):
    c = np.bincount(s, minlength=101)
    return (np.cumsum(c) - c + (c + 1) / 2)[s]


def avg_ranks(x):
    _, inv, cnt = np.unique(x, return_inverse=True, return_counts=True)
    return (np.cumsum(cnt) - cnt)[inv] + (cnt[inv] + 1) / 2


def auc(rk, y):
    npos = int(y.sum())
    nneg = len(y) - npos
    if not npos or not nneg:
        return np.nan
    return (rk[y].sum() - npos * (npos + 1) / 2) / (npos * nneg)


def corr(a, b):
    a, b = a - a.mean(), b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 0 else np.nan


def tail_diff(s, r):
    """Average of the worst 5% of r among the top fifth of s, minus the same among the bottom fifth."""
    hi, lo = np.percentile(s, 80), np.percentile(s, 20)

    def es(x):
        if len(x) < 20:
            return np.nan
        k = max(1, int(np.ceil(0.05 * len(x))))
        return np.partition(x, k - 1)[:k].mean()
    return es(r[s >= hi]) - es(r[s <= lo])


def resample(segs, L, rng):
    """Moving blocks of length L, drawn within each segment (one segment per market)."""
    take = []
    for seg in segs:
        n = len(seg)
        if n <= L:
            take.append(seg)
            continue
        st = rng.integers(0, n - L + 1, -(-n // L))
        take.append(seg[(st[:, None] + np.arange(L)[None, :]).ravel()[:n]])
    return np.concatenate(take)


def summary(point, draws, null, higher_is_better=True):
    d = np.asarray(draws, float)
    bad = np.isnan(d) | ((d <= null) if higher_is_better else (d >= null))
    ok = d[~np.isnan(d)]
    return {"value": r3(point), "interval_95": [r3(np.percentile(ok, 2.5)), r3(np.percentile(ok, 97.5))] if len(ok) else None,
            "p_one_sided": round((1 + int(bad.sum())) / (len(d) + 1), 5)}


def bh(ps, q=0.10):
    m = len(ps)
    order = np.argsort(ps)
    k = 0
    for i, j in enumerate(order):
        if ps[j] <= q * (i + 1) / m:
            k = i + 1
    keep = np.zeros(m, bool)
    keep[order[:k]] = True
    return keep


class Sample:
    """Days from one or more markets, stacked. parts = [(Market, score name, mask)]."""

    def __init__(self, name, parts):
        self.name = name
        self.s = np.concatenate([M.score[sc] for M, sc, _ in parts])
        self.ok = np.concatenate([m & ~np.isnan(M.score[sc]) for M, sc, m in parts])
        self.y = {p: np.concatenate([M.y[p] for M, _, _ in parts]) for p in PAIRS}
        self.fvol = {h: np.concatenate([M.fvol[h] for M, _, _ in parts]) for h in (21, 63)}
        self.fret = {h: np.concatenate([M.fret[h] for M, _, _ in parts]) for h in (21, 63)}
        self.days = sum((M.days for M, _, _ in parts), [])
        self.offs = np.concatenate([[0], np.cumsum([M.N for M, _, _ in parts])])
        self.markets = [M.name for M, _, _ in parts]

    def segs(self, need):
        """Row numbers that are in the sample and have every array in `need`, one array per market."""
        ok = self.ok.copy()
        for a in need:
            ok &= ~np.isnan(a)
        return [s for s in (np.flatnonzero(ok[self.offs[k]: self.offs[k + 1]]) + self.offs[k] for k in range(len(self.offs) - 1)) if len(s)]


def test_sample(X, rng):
    """T1, T2, T3 on one sample, with block-bootstrap intervals and one-sided p-values."""
    out = {"markets": len(X.markets), "T1_falls": {}, "T2_swings": {}, "T3_tail": {}}
    for L, pairs in GROUPS.items():
        need = [X.y[next(p for p in pairs if p[0] == L)]] + ([X.fvol[63], X.fret[63]] if L == 63 else [])
        segs = X.segs(need)
        if not segs:
            continue
        idx = np.concatenate(segs)
        if L == 63:
            out["first_day"], out["last_day"], out["days"] = X.days[idx[0]], X.days[idx[-1]], int(len(idx))
        s = X.s[idx].astype(int)
        rk = int_ranks(s)
        point = {key(*p): auc(rk, X.y[p][idx].astype(bool)) for p in pairs}
        if L == 63:
            for h in (21, 63):
                point[f"vol{h}"] = corr(rk, avg_ranks(X.fvol[h][idx]))
                point[f"tail{h}"] = tail_diff(s, X.fret[h][idx])
        draws = {k: [] for k in point}
        for _ in range(DRAWS):
            tk = resample(segs, L, rng)
            sb = X.s[tk].astype(int)
            rb = int_ranks(sb)
            for p in pairs:
                draws[key(*p)].append(auc(rb, X.y[p][tk].astype(bool)))
            if L == 63:
                for h in (21, 63):
                    draws[f"vol{h}"].append(corr(rb, avg_ranks(X.fvol[h][tk])))
                    draws[f"tail{h}"].append(tail_diff(sb, X.fret[h][tk]))
        for p in pairs:
            c = summary(point[key(*p)], draws[key(*p)], 0.5)
            c.update(days=int(len(idx)), share_of_days_with_fall=r3(X.y[p][idx].mean()), block=L)
            out["T1_falls"][key(*p)] = c
        if L == 63:
            for h in (21, 63):
                out["T2_swings"][f"next_{h}d"] = summary(point[f"vol{h}"], draws[f"vol{h}"], 0.0)
                out["T3_tail"][f"next_{h}d"] = summary(point[f"tail{h}"], draws[f"tail{h}"], 0.0, higher_is_better=False)
            y, v = X.y[MAIN][idx], X.fvol[21][idx]
            out["five_bands"] = S.band_table(s, y, v, S.BANDS5)
            out["ten_bands"] = S.band_table(s, y, v, S.BANDS10)
            out["ladder_rises"] = bool(S.k1(out["five_bands"]))
    return out


def era_table(M, sc, eras, rng):
    rows = []
    for label, a, b in eras:
        X = Sample(label, [(M, sc, M.span(a, b))])
        segs = X.segs([X.y[MAIN], X.fvol[21]])
        if not segs:
            rows.append({"era": label, "score": sc, "days": 0})
            continue
        idx = segs[0]
        s, y = X.s[idx].astype(int), X.y[MAIN][idx].astype(bool)
        dr = []
        for _ in range(DRAWS):
            tk = resample(segs, 63, rng)
            dr.append(auc(int_ranks(X.s[tk].astype(int)), X.y[MAIN][tk].astype(bool)))
        c = summary(auc(int_ranks(s), y), dr, 0.5)
        bands = S.band_table(s, X.y[MAIN][idx], X.fvol[21][idx], S.BANDS5)
        rows.append({"era": label, "score": sc, "first_day": M.days[idx[0]], "last_day": M.days[idx[-1]], "days": int(len(idx)),
                     "share_of_days_with_fall": r3(y.mean()), "auroc_63d_10pct": c["value"], "interval_95": c["interval_95"],
                     "five_bands": bands, "ladder_rises": bool(S.k1(bands))})
    return rows


def crises(M, V):
    """Falls of 20% or more from a running high, found mechanically from the first scored day."""
    sc = M.score["F2r"]
    i0 = int(np.flatnonzero(~np.isnan(sc))[0])
    P, eps, pk, lo = M.P, [], i0, i0
    for i in range(i0 + 1, M.N):
        if P[i] > P[pk]:
            if P[lo] / P[pk] - 1 <= -0.20:
                eps.append((pk, lo))
            pk = lo = i
        elif P[i] < P[lo]:
            lo = i
    if P[lo] / P[pk] - 1 <= -0.20:
        eps.append((pk, lo))
    vmap = {d: v for d, v in zip(V.days, V.score["F2v"]) if not np.isnan(v)}
    rows = []
    for pk, lo in eps:
        f10 = next((i for i in range(pk + 1, lo + 1) if P[i] / P[pk] - 1 <= -0.10), None)
        t80 = next((i for i in range(pk, lo + 1) if sc[i] >= 80), None)
        rows.append({"high": M.days[pk], "low": M.days[lo], "fall_pct": r3(100 * (P[lo] / P[pk] - 1)),
                     "trading_days_high_to_low": lo - pk,
                     "F2r_on_high": r3(sc[pk]), "F2v_on_high": r3(vmap.get(M.days[pk], np.nan)),
                     "first_day_10pct_down": M.days[f10] if f10 else None,
                     "F2r_that_day": r3(sc[f10]) if f10 else None,
                     "F2v_that_day": r3(vmap.get(M.days[f10], np.nan)) if f10 else None,
                     "trading_days_high_to_10pct_down": f10 - pk if f10 else None,
                     "trading_days_high_to_F2r_80": t80 - pk if t80 is not None else None,
                     "fall_pct_already_when_F2r_80": r3(100 * (P[t80] / P[pk] - 1)) if t80 is not None else None})
    n = len(rows)
    onhigh = [r["F2r_on_high"] for r in rows]
    return {"episodes": rows, "count": n,
            "median_F2r_on_high": r3(np.median(onhigh)) if n else None,
            "highs_with_F2r_60_or_more": int(sum(x >= 60 for x in onhigh)),
            "median_F2r_on_first_10pct_down_day": r3(np.median([r["F2r_that_day"] for r in rows if r["F2r_that_day"] is not None])) if n else None,
            "reached_80_before_10pct_down": int(sum(1 for r in rows if r["trading_days_high_to_F2r_80"] is not None
                                                    and r["trading_days_high_to_10pct_down"] is not None
                                                    and r["trading_days_high_to_F2r_80"] < r["trading_days_high_to_10pct_down"]))}


def rivals(V, ind, rng, notes):
    sc = {"F2v": V.score["F2v"], "vix_rank_alone": V.vixrank}
    for n in RIVALS[1:]:
        if n in ind:
            sc[n] = ind[n]
        else:
            notes[n] = notes.get(n, "unavailable")
    names = [n for n in RIVALS if n in sc]
    base = V.span("2007-01-03")
    for n in ["F2v"] + names:
        base &= ~np.isnan(sc[n])
    out = {"compared": names, "pairs": {}}
    for h, x in RIVAL_PAIRS:
        y = V.y[(h, x)]
        idx = np.flatnonzero(base & ~np.isnan(y))
        L = max(63, h)
        yy = y[idx].astype(bool)
        point = {n: R.auroc_fast(sc[n][idx], yy) for n in ["F2v"] + names}
        dr = {n: [] for n in names}
        for _ in range(DRAWS):
            tk = resample([idx], L, rng)
            yb = y[tk].astype(bool)
            b = R.auroc_fast(sc["F2v"][tk], yb)
            for n in names:
                dr[n].append(b - R.auroc_fast(sc[n][tk], yb))
        cell = {"first_day": V.days[idx[0]], "last_day": V.days[idx[-1]], "days": int(len(idx)),
                "share_of_days_with_fall": r3(yy.mean()), "auroc": {n: r3(v) for n, v in point.items()}, "F2v_minus": {}}
        for n in names:
            d = np.array(dr[n])
            d = d[~np.isnan(d)]
            p = min(1.0, 2 * min((1 + (d <= 0).sum()), (1 + (d >= 0).sum())) / (len(d) + 1))
            cell["F2v_minus"][n] = {"value": r3(point["F2v"] - point[n]), "interval_95": [r3(np.percentile(d, 2.5)), r3(np.percentile(d, 97.5))],
                                    "p_two_sided": round(float(p), 5)}
        out["pairs"][key(h, x)] = cell
    ok = base
    out["correlation_F2v_with_vix_rank"] = r3(corr(sc["F2v"][ok], sc["vix_rank_alone"][ok]))
    return out


def walk_forward(parts, rng, start_year=None, min_band_days=30):
    """T7. Band frequencies taken from the past only, used as next year's forecast. parts = [(Market, score name)]."""
    E, E0, F, Y, B, segs, pos, yearly = [], [], [], [], [], [], 0, {}
    for M, scn in parts:
        s, y = M.score[scn], M.y[MAIN]
        scored = np.flatnonzero(~np.isnan(s))
        if not len(scored):
            continue
        y0 = start_year or int(M.days[scored[0]][:4]) + 10
        band = np.full(M.N, -1)
        for k, (a, b) in enumerate(S.BANDS5):
            band[(s >= a) & (s <= b)] = k
        n_here = 0
        for yr in range(y0, int(M.days[-1][:4]) + 1):
            i0, i1 = bisect.bisect_left(M.days, f"{yr}-01-01"), bisect.bisect_left(M.days, f"{yr + 1}-01-01")
            tr = np.arange(max(0, i0 - 63))
            tr = tr[(band[tr] >= 0) & ~np.isnan(y[tr])]
            te = np.arange(i0, i1)
            te = te[(band[te] >= 0) & ~np.isnan(y[te])]
            if len(tr) < 250 or not len(te):
                continue
            base = y[tr].mean()
            pb = [y[tr[band[tr] == k]].mean() if (band[tr] == k).sum() >= min_band_days else base for k in range(5)]
            f = np.array(pb)[band[te]]
            E.append((f - y[te]) ** 2); E0.append((base - y[te]) ** 2); F.append(f); Y.append(y[te]); B.append(band[te])
            n_here += len(te)
            a = yearly.setdefault(str(yr), [0.0, 0.0])
            a[0] += float(((f - y[te]) ** 2).sum()); a[1] += float(((base - y[te]) ** 2).sum())
        if n_here:
            segs.append(np.arange(pos, pos + n_here))
            pos += n_here
    if not E:
        return {"days": 0}
    E, E0, F, Y, B = (np.concatenate(z) for z in (E, E0, F, Y, B))
    skill = lambda e, e0: 1 - e.sum() / e0.sum() if e0.sum() > 0 else np.nan
    dr = []
    for _ in range(DRAWS):
        tk = resample(segs, 63, rng)
        dr.append(skill(E[tk], E0[tk]))
    c = summary(skill(E, E0), dr, 0.0)
    return {"days": int(len(E)), "markets": len(segs), "brier_bands": r3(E.mean()), "brier_base_rate": r3(E0.mean()),
            "skill": c["value"], "interval_95": c["interval_95"], "p_one_sided": c["p_one_sided"],
            "years_with_positive_skill": int(sum(1 for a in yearly.values() if a[1] > 0 and a[0] < a[1])), "years": len(yearly),
            "said_and_happened_by_band": [{"band": f"{a}-{b}", "days": int((B == k).sum()),
                                           "average_forecast": r3(F[B == k].mean()) if (B == k).any() else None,
                                           "happened": r3(Y[B == k].mean()) if (B == k).any() else None}
                                          for k, (a, b) in enumerate(S.BANDS5)]}


# ---------------------------------------------------------------- run
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--yahoo-dir")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    deep = out / "deep"
    deep.mkdir(parents=True, exist_ok=True)
    notes = {}

    def section(name, fn):
        f = deep / f"{name}.json"
        if f.exists() and not a.force:
            print("kept", name, flush=True)
            return json.loads(f.read_text())
        t0 = dt.datetime.now()
        res = fn()
        f.write_text(json.dumps(res, indent=1) + "\n")
        print("done", name, (dt.datetime.now() - t0).seconds, "s", flush=True)
        return res

    loaded = R.load(a.fixture)
    D = R.Data(a.fixture, loaded)
    U, V = us_long(loaded[0]), us_vix(D)
    W, wnotes = world(a.yahoo_dir, a.fixture)
    notes.update(wnotes)
    first_r = U.days[int(np.flatnonzero(~np.isnan(U.score["F2r"]))[0])]
    samples = {"US_long": [(U, "F2r", U.span(None, "1989-12-29"))], "US_recent": [(U, "F2r", U.span("1990-01-02"))],
               "VIX_A": [(V, "F2v", V.span("1990-01-02", "2006-12-29"))], "VIX_B": [(V, "F2v", V.span("2007-01-03"))],
               "World": [(M, "F2r", M.span()) for M in W]}
    res = {}
    for k, (name, parts) in enumerate(samples.items()):
        res[name] = section(f"sample_{name}", lambda: test_sample(Sample(name, parts), np.random.default_rng(SEED + k)))
    eras = section("eras", lambda: era_table(U, "F2r", US_ERAS, np.random.default_rng(SEED + 10))
                   + era_table(V, "F2v", VIX_ERAS, np.random.default_rng(SEED + 11)))
    cr = section("crises", lambda: crises(U, V))
    ind = S2.indicators(D, a.fixture, notes)
    rv = section("rivals", lambda: rivals(V, ind, np.random.default_rng(SEED + 20), notes))
    wf = section("walk_forward", lambda: {
        "US_F2r": walk_forward([(U, "F2r")], np.random.default_rng(SEED + 30)),
        "VIX_F2v": walk_forward([(V, "F2v")], np.random.default_rng(SEED + 31), start_year=2000),
        "World_F2r": walk_forward([(M, "F2r") for M in W], np.random.default_rng(SEED + 32))})

    def per_index():
        rows = {}
        for M in W:
            s, y = M.score["F2r"], M.y[MAIN]
            m = ~np.isnan(s) & ~np.isnan(y)
            if not m.any():
                continue
            bands = S.band_table(s[m], y[m], M.fvol[21][m], S.BANDS5)
            rows[M.name] = {"first_scored": M.days[int(np.flatnonzero(m)[0])], "days": int(m.sum()),
                            "biggest_one_day_move_pct": r3(100 * np.abs(M.ret).max()),
                            "share_of_days_with_fall": r3(y[m].mean()),
                            "auroc": {key(*p): r3(R.auroc(s, M.y[p])) for p in PAIRS}, "five_bands": bands}
        return rows
    wi = section("world_by_index", per_index)

    # ---- multiple testing
    fam1 = []
    for name in samples:
        for t in ("T1_falls", "T2_swings", "T3_tail"):
            for cell, c in res[name].get(t, {}).items():
                fam1.append((name, t, cell, c["p_one_sided"]))
    keep1 = bh(np.array([f[3] for f in fam1])) if fam1 else []
    surv = {(n, t, c): bool(k) for (n, t, c, _), k in zip(fam1, keep1)}
    for (n, t, c), k in surv.items():
        res[n][t][c]["survives_correction"] = k
    fam2 = [(pair, n, c["p_two_sided"]) for pair, cell in rv["pairs"].items() for n, c in cell["F2v_minus"].items()]
    keep2 = bh(np.array([f[2] for f in fam2])) if fam2 else []
    for (pair, n, _), k in zip(fam2, keep2):
        c = rv["pairs"][pair]["F2v_minus"][n]
        c["survives_correction"] = bool(k)
        c["reading"] = "not distinguishable" if not k else ("F2v ahead" if c["value"] > 0 else "F2v behind")

    # ---- criteria
    mk = key(*MAIN)
    all_read = len(W) == len(S.INTL)
    d1 = {n: bool(surv.get((n, "T1_falls", mk), False)) for n in samples}
    d2 = {n: bool(res[n].get("ladder_rises", False)) for n in samples}
    era_au = [e.get("auroc_63d_10pct") for e in eras]
    d3 = {"figures": era_au, "below_0_45": int(sum(1 for x in era_au if x is not None and x < 0.45)),
          "above_0_55": int(sum(1 for x in era_au if x is not None and x > 0.55))}
    d3["pass"] = bool(len(era_au) == 8 and all(x is not None for x in era_au) and d3["below_0_45"] == 0 and d3["above_0_55"] >= 6)
    t1surv = sum(1 for (n, t, c), k in surv.items() if t == "T1_falls" and k)
    gaps = []
    for n in samples:
        for h in sorted({p[0] for p in PAIRS}):
            cells = [(key(*p), res[n]["T1_falls"].get(key(*p))) for p in PAIRS if p[0] == h]
            cells = [(c, v) for c, v in cells if v and v["share_of_days_with_fall"] is not None and v["share_of_days_with_fall"] >= 0.01]
            if cells and not any(surv.get((n, "T1_falls", c), False) for c, _ in cells):
                gaps.append(f"{n} {h}d")
    d4 = {"T1_tests": sum(1 for f in fam1 if f[1] == "T1_falls"), "survivors": int(t1surv), "horizons_without_a_survivor": gaps,
          "pass": bool(t1surv >= 30 and not gaps)}
    behind = [f"{pair} {n}" for pair, cell in rv["pairs"].items() for n in ("vix_rank_alone", "ofr_fsi")
              if n in cell["F2v_minus"] and cell["F2v_minus"][n]["reading"] == "F2v behind"]
    have = all(n in rv["compared"] for n in ("vix_rank_alone", "ofr_fsi"))
    d5 = {"behind_on": behind, "both_rivals_available": have, "pass": bool(have and not behind)}
    vx = rv["pairs"].get(mk, {}).get("F2v_minus", {}).get("vix_rank_alone", {})
    d6 = {"F2v_minus_vix_rank": vx, "may_say_it_adds_to_the_VIX": bool(vx.get("reading") == "F2v ahead")}
    d7 = {k: {"skill": v.get("skill"), "interval_95": v.get("interval_95")} for k, v in wf.items()}
    d7["may_show_probabilities"] = bool(all(v.get("interval_95") and v["interval_95"][0] > 0 for v in wf.values()))
    crit = {"D1": {**d1, "pass": all(d1.values()) and all_read}, "D2": {**d2, "pass": all(d2.values()) and all_read}, "D3": d3, "D4": d4,
            "D5": d5, "D6_claim_better_than_VIX": d6, "D7_claim_probabilities": d7}
    first4 = all(crit[k]["pass"] for k in ("D1", "D2", "D3", "D4"))
    verdict = ("Not proposed." if not first4 else
               "It works but a free index does it better. Report that first." if not d5["pass"] else
               "F2 may be put to the owner as a score with reasons, to start as a shadow record. Claims limited by D6 and D7.")

    sv = V.score["F2v"]
    last_v = int(np.flatnonzero(~np.isnan(sv))[-1])
    last_r = int(np.flatnonzero(~np.isnan(U.score["F2r"]))[-1])
    since90 = U.span("1990-01-02")
    doc = {"generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "warning": "Hindsight. Past frequencies, not forecasts. Plan and criteria: preregistration4.json.",
           "fixture": bool(a.fixture), "unavailable": notes, "indices_read": len(W),
           "readings_of_the_plan": {
               "F2v_history": "Both ranks in F2v use history from 1986-01-02, as in rounds 1 and 2.",
               "whole_numbers": "F2 is rounded to a whole number before anything is measured.",
               "common_days": "Tests with horizons up to 63 days use the days on which the 63-day window is complete; 126 and 252-day tests use their own.",
               "top_and_bottom_fifth": "T3 takes the top and bottom fifth of the score within the sample.",
               "walk_forward": "A band with fewer than 30 past days gets the past share of all days. Non-US indices: each from its own past, from its eleventh scored year; then pooled.",
               "p_values": "Share of bootstrap draws on the wrong side of the null value, (1 + count) / (draws + 1)."},
           "criteria": crit, "verdict": verdict,
           "first_scored_day": {"F2r_US": first_r, "F2v": V.days[int(np.flatnonzero(~np.isnan(sv))[0])]},
           "samples": res, "T4_eras": eras, "T5_crises": cr, "T6_rivals": rv, "T7_walk_forward": wf, "world_by_index": wi,
           "how_it_moves": {"F2v": S.moves(sv[~np.isnan(sv)]), "F2r_US_since_1990": S.moves(U.score["F2r"][since90])},
           "latest": {"F2v": {"day": V.days[last_v], "score": r3(sv[last_v]), "vix_rank": r3(100 * S.past_rank(V.vol)[last_v]),
                              "drawdown_pct": r3(V.dd[last_v])},
                      "F2r_US": {"day": U.days[last_r], "score": r3(U.score["F2r"][last_r])}}}
    (out / "results4.json").write_text(json.dumps(doc, indent=1) + "\n")
    vmap = dict(zip(V.days, sv))
    cell = lambda m, d: "" if np.isnan(m.get(d, np.nan)) else int(m[d])
    with open(out / "daily4.csv", "w") as f:
        f.write("date,F2r,F2v\n")  # the VIX rank alone is not written out: it is a one-to-one copy of a Cboe series
        for d, x in zip(U.days, U.score["F2r"]):
            if not np.isnan(x):
                f.write(f"{d},{int(x)},{cell(vmap, d)}\n")
    print(json.dumps({"criteria": crit, "verdict": verdict}, indent=1))


if __name__ == "__main__":
    main()
