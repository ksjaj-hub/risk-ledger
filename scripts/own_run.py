#!/usr/bin/env python3
"""Own-indicator search: build every candidate of research/own/catalog.json, then judge them stage by stage.

    python scripts/own_run.py build       fetch sources, write each candidate as a rank against its own past. Reads no outcome.
    python scripts/own_run.py references  thermometer clones and indicators we had already seen, all periods. They cannot pass.
    python scripts/own_run.py screen      first period of each candidate
    python scripts/own_run.py confirm     second period, only for those that passed the screen
    python scripts/own_run.py holdout     2020 on, only for those that passed the confirmation. Runs once.
    python scripts/own_run.py diagnose | diagnose2   harder looks at the one candidate that passed, after its holdout. They cannot add a pass.
    python scripts/own_run.py shadow      one reading of the two surviving candidates -> shadow.csv (not continued, see the README)
    python scripts/own_run.py screen text a later batch (text, stability, filings, addendum, blocked, flows): build_<batch>.json, own result files

The rules are in research/own/preregistration.json and were committed before the first candidate number existed.
"""
import bisect, datetime as dt, json, pathlib, sys, zlib

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import own_core as C  # noqa: E402
import own_data as D  # noqa: E402

OUT = D.ROOT / "research" / "own"
SER = OUT / "series"
PRE = json.loads((OUT / "preregistration.json").read_text())
TARGET = {k: tuple(v) for k, v in PRE["targets"].items()}  # clock -> (trading days, percent)
HOLD_FROM = PRE["periods"]["holdout_from"]
TYPES = PRE["periods"]["types"]  # [name, rank must start by, screen ends, confirm starts]
DRAWS = PRE["chance"]["shifts"]
SEED = PRE["chance"]["seed"]
nan = np.nan


# ------------------------------------------------------------------ the market and its thermometer
class Mk:
    def __init__(self):
        cols, days, X = D.french("F-F_Research_Data_Factors_daily")
        self.days, self.N = days, len(days)
        self.ret = (X[:, cols.index("mkt-rf")] + X[:, cols.index("rf")]) / 100
        self.P = np.exp(np.cumsum(np.log1p(self.ret)))
        N, P = self.N, self.P
        self.dd, self.rv = np.full(N, nan), np.full(N, nan)
        self.dd[251:] = 100 * (1 - P[251:] / windows(P, 252).max(axis=1))
        self.rv[20:] = windows(self.ret, 21).std(axis=1) * 100
        try:
            vix = D.cboe("VIX")
        except Exception:  # noqa: BLE001
            vix = D.fred("VIXCLS")
        self.vix = D.asof(vix, days, 0, 10)
        v = D.asof(vix, days, 0, None)  # carried over missing days, as in the calibration
        rvr, vxr = C.past_rank_fast(self.rv, C.WARM), C.past_rank_fast(v, C.WARM)
        self.volrank = np.where(np.isnan(vxr), rvr, vxr)
        ma = np.full(N, nan)
        ma[199:] = windows(P, 200).mean(axis=1)
        self.trend = 100 * (P / ma - 1)
        self.cells = C.cells_of(self.volrank, self.dd, self.trend)
        self.nh = self.dd < C.NEAR_HIGH_PCT

    def outcome(self, h, x):
        """1 when the lowest close of the next h trading days is x% or more below today's close."""
        lo = np.full(self.N, nan)
        w = windows(self.P[1:], h).min(axis=1)
        lo[: len(w)] = w / self.P[: len(w)] - 1
        return np.where(np.isnan(lo), nan, lo <= -x / 100)

    def ix(self, d):
        return bisect.bisect_left(self.days, d)


# ------------------------------------------------------------------ small tools
def rsum(x, n):
    """Sum of the last n values; NaN when any of them is missing."""
    out = np.full(len(x), nan)
    if len(x) >= n:
        bad = np.isnan(x)
        c, b = np.cumsum(np.where(bad, 0.0, x)), np.cumsum(bad)
        s = c[n - 1:] - np.concatenate([[0.0], c[:-n]])
        k = b[n - 1:] - np.concatenate([[0], b[:-n]])
        out[n - 1:] = np.where(k == 0, s, nan)
    return out


def lc(r_pct, n):
    """n-day cumulative log return from daily percent returns."""
    return rsum(np.log1p(r_pct / 100), n)


def rcorr(a, b, n):
    m = np.isnan(a) | np.isnan(b)
    a, b = np.where(m, nan, a), np.where(m, nan, b)
    sa, sb, sab, saa, sbb = rsum(a, n), rsum(b, n), rsum(a * b, n), rsum(a * a, n), rsum(b * b, n)
    den = np.sqrt(np.maximum(saa - sa * sa / n, 0) * np.maximum(sbb - sb * sb / n, 0))
    return np.where(den > 0, (sab - sa * sb / n) / np.where(den > 0, den, 1), nan)


def diff(x, n):
    out = np.full(len(x), nan)
    out[n:] = x[n:] - x[:-n]
    return out


def lag(x, n):
    return np.concatenate([np.full(n, nan), x[:-n]]) if n else x


def blank_before(x, days, d):
    x = x.copy()
    x[: bisect.bisect_left(days, d)] = nan
    return x


def fr(M, name):
    """A Ken French daily file on the market's days. -> {column: array of percent returns}"""
    cols, dates, X = D.french(name)
    pos = {d: i for i, d in enumerate(dates)}
    idx = np.array([pos.get(d, -1) for d in M.days])
    A = np.where((idx >= 0)[:, None], X[np.maximum(idx, 0)], nan)
    return {c: A[:, j] for j, c in enumerate(cols)}


def mkt_pct(M):
    return M.ret * 100


def yclose(M, sym, lag_days=0):
    return D.asof(D.yahoo(sym), M.days, lag_days, 7)


def hp_trend_last(y, lam):
    n = len(y)
    K = np.zeros((n - 2, n))
    for i in range(n - 2):
        K[i, i:i + 3] = (1, -2, 1)
    return float(np.linalg.solve(np.eye(n) + lam * K.T @ K, y)[-1])


def foreign(M):
    """Eighteen indices outside the US: for each, how far below its 252-day high and its own two-input score (0-100)."""
    out = []
    for sym in PRE["foreign_indices"]:
        try:
            obs = D.yahoo(sym)
        except Exception:  # noqa: BLE001
            continue
        d = [a for a, _ in obs]
        P = np.array([b for _, b in obs])
        if len(P) < 1300:
            continue
        r = np.concatenate([[0.0], P[1:] / P[:-1] - 1])
        dd, rv = np.full(len(P), nan), np.full(len(P), nan)
        dd[251:] = 100 * (1 - P[251:] / windows(P, 252).max(axis=1))
        rv[20:] = windows(r, 21).std(axis=1) * 100
        sc = 50 * (C.past_rank_fast(dd, C.WARM) + C.past_rank_fast(rv, C.WARM))
        out.append((D.asof(list(zip(d, dd)), M.days, 1, 7), D.asof(list(zip(d, sc)), M.days, 1, 7)))
    return out


def share(flags, min_n=8):
    """Row-wise share of True among columns that are not NaN; NaN when fewer than min_n columns have a value."""
    A = np.array(flags, float).T
    n = (~np.isnan(A)).sum(axis=1)
    return np.where(n >= min_n, np.nansum(A, axis=1) / np.maximum(n, 1), nan)


def edgar(M, group, n):
    """Filings of one group over the last n trading days, as known the next morning (one-day lag)."""
    counts, _ = D.edgar_counts()
    days = sorted(counts[group])
    cum = np.cumsum([counts[group][d] for d in days])
    at = np.array([cum[k - 1] if (k := bisect.bisect_right(days, d)) else 0.0 for d in M.days], float)
    return lag(diff(at, n), 1)


# ------------------------------------------------------------------ candidates (higher = riskier, as fixed in the catalog)
def S1(M):
    f = fr(M, "Portfolios_Formed_on_ME_Daily")
    return lc(f["hi30"], 126) - lc(f["lo30"], 126)


def S2(M):
    return -lc(fr(M, "F-F_Momentum_Factor_daily")["mom"], 21)


def S5(M):
    return -lc(fr(M, "F-F_Research_Data_Factors_daily")["hml"], 252)


def S6(M):
    return -lc(fr(M, "F-F_Research_Data_5_Factors_2x3_daily")["rmw"], 126)


def _ind(M):
    return fr(M, "49_Industry_Portfolios_daily")


def S7(M):
    hi, lo = [], []
    for r in _ind(M).values():
        ok = ~np.isnan(r)
        P = np.exp(np.cumsum(np.log1p(np.where(ok, r, 0.0) / 100)))
        h, l = np.full(M.N, nan), np.full(M.N, nan)
        h[251:] = P[251:] >= windows(P, 252).max(axis=1) - 1e-12
        l[251:] = P[251:] <= windows(P, 252).min(axis=1) + 1e-12
        valid = rsum(np.where(ok, 1.0, nan), 273) == 273  # a full year of the industry's own history, plus the 21 days
        hi.append(np.where(valid, rsum(h, 21) > 0, nan))
        lo.append(np.where(valid, rsum(l, 21) > 0, nan))
    return np.minimum(share(hi, 20), share(lo, 20))


def S8(M):
    X = np.array(list(fr(M, "6_Portfolios_2x3_daily").values())).T
    d = np.full(M.N, nan)
    for t in range(252, M.N):
        W = X[t - 252:t]
        if np.isnan(W).any() or np.isnan(X[t]).any():
            continue
        e = X[t] - W.mean(axis=0)
        d[t] = e @ np.linalg.solve(np.cov(W.T), e)
    return rsum(d, 21) / 21


def S9(M):
    return share([np.where(np.isnan(c := lc(r, 504)), nan, c >= np.log(2)) for r in _ind(M).values()], 20)


def _rel(M, names, n):
    f = _ind(M)
    return np.mean([lc(f[k], n) for k in names], axis=0) - lc(mkt_pct(M), n)


def S11(M):
    return -_rel(M, ["banks", "insur", "fin"], 126)


def S12(M):
    return _rel(M, ["util", "food", "drugs"], 63)


def S13(M):
    return -_rel(M, ["trans"], 126)


def S14(M):
    return rsum(fr(M, "F-F_ST_Reversal_Factor_daily")["st_rev"], 21)


def S3(M):
    cols, dates, X = D.french("Portfolios_Formed_on_BETA")
    g = np.log1p(X[:, cols.index("hi20")] / 100) - np.log1p(X[:, cols.index("lo20")] / 100)
    return D.monthly(list(zip(dates, rsum(g, 12))), M.days)


def M3(M):
    y = D.asof(D.fred("DGS10"), M.days, 0, 5)
    return rcorr(M.ret * 100, -diff(y, 1), 63)


def M9(M):
    return -(diff(np.log(yclose(M, "^SOX")), 63) - diff(np.log(yclose(M, "^GSPC")), 63))


def M1(M):
    return -diff(np.log(yclose(M, "HG=F") / yclose(M, "GC=F")), 63)


def O3(M):
    return -((M.vix / 100) ** 2 - 252 * rsum(M.ret ** 2, 21) / 21)


def O4(M):
    return yclose(M, "^VVIX")


def O6(M):
    return -D.asof(D.cboe("COR3M"), M.days, 0, 7)


def O7(M):
    return D.asof(D.fred("VXNCLS"), M.days, 0, 7) / M.vix


def O8(M):
    return yclose(M, "^MOVE")


def C3(M):
    return D.asof(D.fred("CPFF"), M.days, 0, 10)


def _ofr(col):
    return lambda M: D.asof(D.ofr()[col], M.days, 2, 10)


def _weekly(sid, lag_days):
    return lambda M: D.asof(D.fred(sid), M.days, lag_days, 21)


def C9(M):
    o = D.fred("TOTBKCR")
    return D.asof([(o[i][0], np.log(o[i][1] / o[i - 52][1])) for i in range(52, len(o))], M.days, 10, 30)


def C10(M):
    o = D.fred("QUSPAM770A")
    v = np.array([x for _, x in o])
    return D.quarterly([(o[i][0], v[i] - hp_trend_last(v[: i + 1], 400000.0)) for i in range(39, len(o))], M.days)


def C11(M):
    return D.quarterly(D.bis_dsr_us(), M.days)


def _red(M, credit_sid, other):
    o = D.fred(credit_sid)
    a = D.quarterly([(o[i][0], o[i][1] - o[i - 12][1]) for i in range(12, len(o))], M.days)
    return np.minimum(C.past_rank_fast(a, C.WARM), C.past_rank_fast(other, C.WARM))


def C12a(M):
    return _red(M, "QUSNAM770A", diff(np.log(M.P), 756))


def C12b(M):
    o = D.fred("QUSR628BIS")
    return _red(M, "QUSHAM770A", D.quarterly([(o[i][0], np.log(o[i][1] / o[i - 12][1])) for i in range(12, len(o))], M.days))


def P1(M):
    c = D.cftc()
    big, mini = {d: v for d, *v in c["138741"]}, {d: v for d, *v in c["13874A"]}
    obs = []
    for d in sorted(set(big) | set(mini)):
        b, m = big.get(d, (0, 0, 0)), mini.get(d, (0, 0, 0))
        oi = 5 * b[0] + m[0]
        if oi > 0:
            obs.append((d, (5 * (b[1] - b[2]) + (m[1] - m[2])) / oi))
    return D.asof(obs, M.days, 4, 45)


def P2(M):
    return D.asof([(d, -(l - s) / oi) for d, oi, l, s in D.cftc()["1170E1"] if oi > 0], M.days, 4, 21)


def P7(M):
    o = D.ritter_ipos()
    v = np.array([x for _, x in o])
    return D.monthly(list(zip([d for d, _ in o], rsum(v, 12))), M.days)


def P5(M):
    return blank_before(D.monthly(D.fred("UMCSENT"), M.days), M.days, "1978-03-01")


def P8(M):
    return -diff(D.asof(D.sffed_news(), M.days, 5, 14), 63)


def P11(M):
    o = D.wikipedia_views()
    v = np.array([x for _, x in o])
    r = rsum(v, 28) / (lag(rsum(v, 365), 28) * 28 / 365)
    return D.asof([(o[i][0], r[i]) for i in range(len(o)) if r[i] == r[i]], M.days, 1, 7)


def P13(M):
    return diff(np.log(yclose(M, "BTC-USD")), 126)


def V1(M):
    return D.monthly(D.shiller_cape(), M.days)


def X1(M):
    return share([np.where(np.isnan(sc), nan, sc >= 80) for _, sc in foreign(M)])


def X2(M):
    return share([np.where(np.isnan(dd), nan, dd >= 10) for dd, _ in foreign(M)])


def X3(M):
    syms = PRE["spillover_markets"]
    series = [dict(D.yahoo(s)) for s in syms]
    weeks = {}
    for s in series:
        for d in s:
            y, w, _ = dt.date.fromisoformat(d).isocalendar()
            weeks[(y, w)] = max(weeks.get((y, w), d), d)
    ends = [weeks[k] for k in sorted(weeks)]
    L = np.full((len(ends), len(syms)), nan)
    for j, s in enumerate(series):
        ds = sorted(s)
        for i, e in enumerate(ends):
            k = bisect.bisect_right(ds, e)
            if k and (dt.date.fromisoformat(e) - dt.date.fromisoformat(ds[k - 1])).days <= 14:
                L[i, j] = np.log(s[ds[k - 1]])
    R = np.diff(L, axis=0)
    obs, n, W, H, p = [], len(syms), 200, 10, 2
    for t in range(W, len(R) + 1):
        Y = R[t - W:t]
        if np.isnan(Y).any():
            continue
        Z = np.hstack([np.ones((W - p, 1))] + [Y[p - k - 1:W - k - 1] for k in range(p)])
        B, *_ = np.linalg.lstsq(Z, Y[p:], rcond=None)
        A = [B[1 + k * n:1 + (k + 1) * n].T for k in range(p)]
        U = Y[p:] - Z @ B
        S = U.T @ U / (W - p - Z.shape[1])
        psi = [np.eye(n)]
        for h in range(1, H):
            psi.append(sum(A[k] @ psi[h - k - 1] for k in range(min(p, h))))
        num = sum((ps @ S) ** 2 for ps in psi) / np.diag(S)[None, :]
        den = sum(np.diag(ps @ S @ ps.T) for ps in psi)[:, None]
        th = num / den
        th = th / th.sum(axis=1, keepdims=True)
        obs.append((ends[t], 100 * (1 - np.trace(th) / n)))
    return D.asof(obs, M.days, 1, 21)


def X4(M):
    reg = lambda name: (lambda f: f["mkt-rf"] + f["rf"])(fr(M, name + "_3_Factors_Daily"))
    ab = np.mean([lc(reg(k), 63) for k in ("Europe", "Japan", "Asia_Pacific_ex_Japan")], axis=0)
    return lag(-(ab - lc(reg("North_America"), 63)), 1)


def X5(M):
    return -(diff(np.log(yclose(M, "EEM")), 126) - diff(np.log(yclose(M, "SPY")), 126))


def X8(M):
    it, de = dict(D.fred("IRLTLT01ITM156N")), dict(D.fred("IRLTLT01DEM156N"))
    ds = sorted(set(it) & set(de))
    return D.monthly([(ds[i], (it[ds[i]] - de[ds[i]]) - (it[ds[i - 3]] - de[ds[i - 3]])) for i in range(3, len(ds))], M.days)


def X10(M):
    o = D.fred("XTEXVA01KRM667S")
    return D.monthly([(o[i][0], -np.log(o[i][1] / o[i - 12][1])) for i in range(12, len(o))], M.days)


def _ratio(num, n_num, den, n_den, since):
    def f(M):
        d = edgar(M, den, n_den) if isinstance(den, str) else sum(edgar(M, g, n_den) for g in den)
        x = edgar(M, num, n_num) / np.where(d > 0, d, nan)
        i = min(M.N, bisect.bisect_left(M.days, since) + max(n_num, n_den) + 1)
        return blank_before(x, M.days, M.days[i] if i < M.N else "9999")
    return f


def F7(M):
    a = edgar(M, "formd", 126)
    x = np.log(np.where(a > 0, a, nan) / np.where(lag(a, 252) > 0, lag(a, 252), nan))
    return blank_before(x, M.days, "2010-10-01")


CAND = {"S1": S1, "S2": S2, "S5": S5, "S6": S6, "S7": S7, "S8": S8, "S9": S9, "S11": S11, "S12": S12, "S13": S13, "S14": S14, "S3": S3,
        "M3": M3, "M9": M9, "M1": M1, "O3": O3, "O4": O4, "O6": O6, "O7": O7, "O8": O8, "C3": C3,
        "C5a": _ofr("Funding"), "C5b": _ofr("Other advanced economies"), "C5c": _ofr("Emerging markets"),
        "C6a": _weekly("NFCILEVERAGE", 5), "C6b": _weekly("NFCICREDIT", 5), "C9": C9, "C10": C10, "C11": C11, "C12a": C12a, "C12b": C12b,
        "P1": P1, "P2": P2, "P7": P7, "P5": P5, "P8": P8, "P11": P11, "P13": P13, "V1": V1,
        "X1": X1, "X2": X2, "X3": X3, "X4": X4, "X5": X5, "X8": X8, "X10": X10,
        "F1": _ratio("late", 252, ("annual", "quarterly"), 252, "1997-01-01"), "F2": _ratio("ipo", 252, "annual", 252, "1997-01-01"),
        "F4": _ratio("event", 63, "quarterly", 252, "2005-01-01"), "F5": _ratio("dark", 252, "annual", 252, "1997-01-01"),
        "F6": _ratio("deal", 252, "annual", 252, "1997-01-01"), "F7": F7}
NEEDS_FILE = {}


# thermometer clones (the bar a candidate has to clear) and indicators we had already looked at (shown, never eligible)
def clones(M):
    P, r = M.P, M.ret
    ma = np.full(M.N, nan)
    ma[199:] = windows(P, 200).mean(axis=1)
    dd126 = np.full(M.N, nan)
    dd126[125:] = 1 - P[125:] / windows(P, 126).max(axis=1)
    rv = lambda n: np.concatenate([np.full(n - 1, nan), windows(r, n).std(axis=1)])
    return {"clone_vol_5d": rv(5), "clone_vol_63d": rv(63), "clone_below_126d_high": dd126, "clone_below_200d_average": -(P / ma - 1),
            "clone_21d_loss": -diff(np.log(P), 21)}


def references(M):
    f = _ind(M)
    below = []
    for r in f.values():
        ok = ~np.isnan(r)
        P = np.exp(np.cumsum(np.log1p(np.where(ok, r, 0.0) / 100)))
        ma = np.full(M.N, nan)
        ma[199:] = windows(P, 200).mean(axis=1)
        below.append(np.where(rsum(np.where(ok, 1.0, nan), 200) == 200, P < ma, nan))
    out = {"ref_breadth_industries_below_200d": lambda: share(below, 20),
           "ref_credit_spread_63d_change": lambda: diff(D.asof(D.fred("BAA10Y"), M.days, 0, 10), 63),
           "ref_credit_spread_level": lambda: D.asof(D.fred("BAA10Y"), M.days, 0, 10),
           "ref_yield_curve_inverted": lambda: -D.asof(D.fred("T10Y3M"), M.days, 0, 10),
           "ref_nfci": lambda: D.asof(D.fred("NFCI"), M.days, 5, 21),
           "ref_ofr_fsi": lambda: D.asof(D.ofr()["OFR FSI"], M.days, 2, 10),
           "ref_skew": lambda: yclose(M, "^SKEW"),
           "ref_vix_over_3m": lambda: M.vix / yclose(M, "^VIX3M"),
           "ref_two_input_score": lambda: C.past_rank_fast(M.dd, 0) + C.past_rank_fast(M.rv, 0)}
    res = {}
    for k, fn in out.items():
        try:
            res[k] = fn()
        except Exception as e:  # noqa: BLE001
            res[k] = e
    return res


# ------------------------------------------------------------------ stages
def catalog():
    cat = json.loads((OUT / "catalog.json").read_text())
    return {c["id"]: c for c in cat["new_candidates"]}


def save_series(name, M, rk):
    SER.mkdir(parents=True, exist_ok=True)
    with open(SER / f"{name}.csv", "w") as f:
        f.write("date,rank\n")
        for i in np.flatnonzero(~np.isnan(rk)):
            f.write(f"{M.days[i]},{rk[i]:.4f}\n")


def load_series(name, M):
    rk = np.full(M.N, nan)
    if not (SER / f"{name}.csv").exists():  # the series are not committed (see research/own/README.md, "How it is run")
        raise SystemExit(f"research/own/series/{name}.csv is missing: run the build command of its batch first, in the same job")
    for line in (SER / f"{name}.csv").read_text().splitlines()[1:]:
        d, v = line.split(",")
        i = M.ix(d)
        if i < M.N and M.days[i] == d:
            rk[i] = float(v)
    return rk


def describe(M, raw, rk):
    ok, okr = np.flatnonzero(~np.isnan(raw)), np.flatnonzero(~np.isnan(rk))
    if not len(okr):
        return {"ok": False, "error": "no ranked day (too little history)", "raw_days": int(len(ok))}
    typ = next((t[0] for t in TYPES if M.days[okr[0]] <= t[1]), "D")
    span = rk[okr[0]:okr[-1] + 1]
    return {"ok": True, "raw_first": M.days[ok[0]], "rank_first": M.days[okr[0]], "last": M.days[okr[-1]], "ranked_days": int(len(okr)),
            "missing_inside": int(np.isnan(span).sum()), "distinct_values": int(len(np.unique(raw[ok]))), "type": typ,
            "covers_holdout": bool(M.days[okr[-1]] >= PRE["periods"]["holdout_must_reach"])}


def build():
    M, log = Mk(), {}
    cat = catalog()
    for cid, fn in CAND.items():
        try:
            raw = np.asarray(fn(M), float)
            raw[~np.isfinite(raw)] = nan
            rk = C.past_rank_fast(raw, C.WARM)
            log[cid] = {"name": cat[cid]["name"], "clock": cat[cid]["clock"], **describe(M, raw, rk)}
            if log[cid]["ok"]:
                save_series(cid, M, rk)
        except Exception as e:  # noqa: BLE001
            log[cid] = {"name": cat.get(cid, {}).get("name"), "ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
        print(cid, json.dumps(log[cid]), flush=True)
    for cid, url in NEEDS_FILE.items():
        try:
            log[cid] = {"name": cat[cid]["name"], "ok": False, "error": "file location to be confirmed", "links_on_page": D.page_links(url)}
        except Exception as e:  # noqa: BLE001
            log[cid] = {"name": cat[cid]["name"], "ok": False, "error": f"page not reachable: {type(e).__name__} {getattr(e, 'code', '')}"}
    for name, raw in clones(M).items():
        save_series(name, M, C.past_rank_fast(raw, C.WARM))
    for name, raw in references(M).items():
        if isinstance(raw, Exception):
            log[name] = {"ok": False, "error": f"{type(raw).__name__}: {str(raw)[:200]}"}
            continue
        raw = np.asarray(raw, float)
        rk = C.past_rank_fast(raw, C.WARM)
        log[name] = describe(M, raw, rk)
        if log[name]["ok"]:
            save_series(name, M, rk)
    try:
        log["_edgar_quarters"] = D.edgar_counts()[1]
    except Exception as e:  # noqa: BLE001
        log["_edgar_quarters"] = str(e)[:200]
    log["_market"] = {"first": M.days[0], "last": M.days[-1], "days": M.N, "vix_first": M.days[int(np.flatnonzero(~np.isnan(M.vix))[0])]}
    (OUT / "build.json").write_text(json.dumps(log, indent=1))
    n = sum(1 for k, v in log.items() if k in CAND and v.get("ok"))
    print(f"built {n} of {len(CAND)} candidates; {len(NEEDS_FILE)} wait for a file")


def window(M, a, b, h):
    """Index range of the days from a to b whose h-day outcome window also ends on or before b."""
    i, j = M.ix(a), bisect.bisect_right(M.days, b)
    return i, max(i, j - h)


def episodes(y, i, j, h):
    pos = np.flatnonzero(np.nan_to_num(y[i:j]) > 0)
    return int(1 + (np.diff(pos) > h).sum()) if len(pos) else 0


def judge(M, y, rk, i, j, h, rng, draws=None):
    """E and E near the high on the days i..j, against circular shifts of the candidate along its whole record
    (the least lenient of the three ways compared in the calibration)."""
    ok = np.flatnonzero(~np.isnan(rk))
    seg = [(int(ok[0]), int(ok[-1]) + 1)]
    el = np.zeros(M.N, bool)
    el[i:j] = True
    el &= ~np.isnan(rk)
    out = {"from": M.days[i] if i < M.N else None, "to": M.days[j - 1] if j > i else None, "fall_episodes": episodes(y, i, j, h)}
    for tag, extra in (("", None), ("_near_high", M.nh)):
        f = C.Frame(y, M.cells, eligible=el if extra is None else el & extra, segments=seg)
        r = f.test(rk, draws or DRAWS, rng, wrap=True) if f.pairs else {"E": None, "p": None, "days": 0, "falls": 0, "pairs": 0}
        out.update({"E" + tag: r["E"], "p" + tag: r["p"], "days" + tag: r["days"], "fall_days" + tag: r["falls"]})
    return out


def paths(M, info, h):
    """The periods a candidate is judged on. A long-history candidate (type A) that fails its screen gets one second
    chance as if it had begun in 1990 (the periods of type B); the result is then labelled 'since 1990 only'."""
    hold = window(M, HOLD_FROM, M.days[-1], h)
    last, first = PRE["periods"]["last_day_before_holdout"], info["rank_first"]
    spec = {t[0]: t for t in TYPES}
    def three(t, start):
        return {"screen": window(M, start, spec[t][2], h), "confirm": window(M, spec[t][3], last, h), "holdout": hold}
    if info["type"] == "D":
        return {"only": {"screen": window(M, first, last, h), "confirm": None, "holdout": hold}}
    out = {"full": three(info["type"], first)}
    if info["type"] == "A":
        out["since_1990"] = three("B", PRE["periods"]["second_chance_from"])
    return out


def rng_for(stage, name):
    return np.random.default_rng([SEED, stage, zlib.crc32(name.encode())])


def run_references():
    M = Mk()
    log = json.loads((OUT / "build.json").read_text())
    res = {}
    for name in sorted(p.stem for p in SER.glob("*.csv") if p.stem.startswith(("clone_", "ref_"))):
        rk = load_series(name, M)
        res[name] = {}
        for clock, (h, x) in TARGET.items():
            y = M.outcome(h, x)
            for label, a, b in PRE["reference_periods"]:
                i, j = window(M, a, b or M.days[-1], h)
                res[name][f"{clock} {label}"] = judge(M, y, rk, i, j, h, rng_for(0, name + clock + label), draws=PRE["chance"]["shifts_references"])
        print(name, json.dumps({k: (v["E"], v["p"]) for k, v in res[name].items()}), flush=True)
    (OUT / "results_references.json").write_text(json.dumps({"note": "Clones of the thermometer and indicators seen in earlier rounds. Shown to check the criteria; none is eligible.",
                                                             "build": {k: v for k, v in log.items() if k.startswith("ref_")}, "results": res}, indent=1))


def bar(M, y, clone_rk, i, j, h):
    """The best E any thermometer clone reaches on the same days."""
    return max((judge(M, y, rk, i, j, h, rng_for(9, k), draws=1)["E"] or 0.5) for k, rk in clone_rk.items())


def run_stage(stage, batch=""):
    """batch "" = the 52 candidates of build.json; "text" = the later batch built by own_text.py (build_text.json),
    judged by the same rules and written to its own files."""
    M, R = Mk(), PRE["rules"]
    sfx = "_" + batch if batch else ""
    log = json.loads((OUT / f"build{sfx}.json").read_text())
    path = OUT / f"results_{stage}{sfx}.json"
    if stage == "holdout" and path.exists():
        sys.exit("The holdout has been used. It runs once.")
    prev = {"confirm": "screen", "holdout": "confirm"}.get(stage)
    before = json.loads((OUT / f"results_{prev}{sfx}.json").read_text())["candidates"] if prev and (OUT / f"results_{prev}{sfx}.json").exists() else {}  # a batch of two-period candidates has no confirmation file
    screened = json.loads((OUT / f"results_screen{sfx}.json").read_text())["candidates"] if stage == "holdout" else {}
    ys = {clock: M.outcome(h, x) for clock, (h, x) in TARGET.items()}
    clone_rk = {p.stem: load_series(p.stem, M) for p in SER.glob("clone_*.csv")}
    res, n_stage = {}, {"screen": 1, "confirm": 2, "holdout": 3}[stage]
    for cid, info in log.items():
        if cid.startswith(("_", "ref_", "clone_")) or not info.get("ok"):
            continue
        h, _ = TARGET[info["clock"]]
        y, rk, ps = ys[info["clock"]], load_series(cid, M), paths(M, info, h)
        base = {"name": info["name"], "clock": info["clock"], "type": info["type"]}
        if stage == "screen":
            r = None
            for label, fr_ in ps.items():  # the second path is opened only when the first fails
                r = {**base, "path": label, **judge(M, y, rk, *fr_["screen"], h, rng_for(1, cid + label))}
                r["pass"] = bool(r["p"] is not None and r["p"] <= R["screen_p"])
                if label != "full" and "full" in ps:
                    r["first_path"] = res[cid]
                res[cid] = r
                if r["pass"]:
                    break
        elif stage == "confirm":
            b = before.get(cid)
            if not b or not b["pass"] or ps[b["path"]]["confirm"] is None:
                continue
            i, j = ps[b["path"]]["confirm"]
            r = {**base, "path": b["path"], **judge(M, y, rk, i, j, h, rng_for(2, cid))}
            r["best_clone_E"] = bar(M, y, clone_rk, i, j, h)
            r["above_clones"] = bool(r["E"] is not None and r["E"] > r["best_clone_E"])
            r["pass"] = bool(r["p"] is not None and r["p"] <= R["confirm_p"])  # the clones are reported, they decide nothing
            res[cid] = r
        else:
            b, s = before.get(cid), screened.get(cid)
            two_stage = info["type"] == "D" and s and s["pass"]
            if not (b and b["pass"]) and not two_stage:
                continue
            label = b["path"] if b and b["pass"] else "only"
            i, j = ps[label]["holdout"]
            r = {**base, "path": label, **judge(M, y, rk, i, j, h, rng_for(3, cid))}
            r["best_clone_E"] = bar(M, y, clone_rk, i, j, h)
            r["above_clones"] = bool(r["E"] is not None and r["E"] > r["best_clone_E"])
            ok = bool(r["p"] is not None and r["p"] <= R["holdout_p"])
            r["verdict"] = ("shadow record" if two_stage else "publishable") if ok else "shadow record" if (not two_stage and r["E"] is not None and r["E"] > 0.5) else "not confirmed"
            if r["verdict"] == "publishable" and not info.get("covers_holdout"):  # its record stops before holdout_must_reach
                r["verdict"], r["note"] = "shadow record", "record ends before " + PRE["periods"]["holdout_must_reach"]
            if r["verdict"] == "publishable" and info.get("cap"):  # capped in the catalog before scoring
                r["verdict"], r["note"] = "shadow record", info["cap"]
            earlier = b["E"] if b and b["pass"] else s["E"]
            r["strong_enough_to_act_on"] = bool(ok and min(r["E"], earlier) >= R["timing_E"][info["clock"]])
            res[cid] = r
        print(stage, cid, json.dumps(res[cid]), flush=True)
    if stage == "holdout" and not batch:  # the average of those that passed the confirmation, fixed before the holdout is read
        for clock, (h, x) in TARGET.items():
            ids = sorted(k for k, v in before.items() if v["pass"] and v["clock"] == clock)
            if len(ids) >= 2:
                avg = np.mean([load_series(k, M) for k in ids], axis=0)
                i, j = window(M, HOLD_FROM, M.days[-1], h)
                r = {"members": ids, "clock": clock, **judge(M, ys[clock], avg, i, j, h, rng_for(3, "average" + clock))}
                r["best_clone_E"] = bar(M, ys[clock], clone_rk, i, j, h)
                r["verdict"] = "publishable" if r["p"] is not None and r["p"] <= R["holdout_p"] else "not confirmed"
                res[f"average_{clock}"] = r
                print(stage, "average", clock, json.dumps(r), flush=True)
    path.write_text(json.dumps({"stage": stage, **({"batch": batch} if batch else {}), "candidates": res}, indent=1))


def run_diagnose():
    """After the holdout, for the one candidate that passed all three periods (C12a): is one of its two parts enough
    alone, and does the result rest on one stretch of years? Nothing here can make a pass; it can only take away from one."""
    M = Mk()
    h, x = TARGET["slow"]
    y = M.outcome(h, x)
    o = D.fred("QUSNAM770A")
    credit = C.past_rank_fast(D.quarterly([(o[i][0], o[i][1] - o[i - 12][1]) for i in range(12, len(o))], M.days), C.WARM)
    price = C.past_rank_fast(diff(np.log(M.P), 756), C.WARM)
    parts = {"both_parts_smaller_rank (the candidate)": np.minimum(credit, price), "credit_growth_alone": credit, "market_growth_alone": price,
             "both_parts_average_rank": (credit + price) / 2}
    info = json.loads((OUT / "build.json").read_text())["C12a"]
    wins = {"screen " + info["rank_first"][:4] + "-1989": paths(M, info, h)["full"]["screen"], "confirm 1990-2019": paths(M, info, h)["full"]["confirm"],
            "holdout 2020 on": paths(M, info, h)["full"]["holdout"]}
    for label, a, b_ in PRE["reference_periods"]:
        if label in ("1990-2006", "2007-2019"):
            wins["inside the confirmation: " + label] = window(M, a, b_ or M.days[-1], h)
    res = {}
    for name, raw in parts.items():
        rk = C.past_rank_fast(raw, C.WARM)  # the same second ranking the candidate went through, so the same days are judged
        res[name] = {w: judge(M, y, rk, i, j, h, rng_for(7, name + w), draws=1000) for w, (i, j) in wins.items()}
        print(name, json.dumps({w: (v["E"], v["p"], v["fall_episodes"]) for w, v in res[name].items()}), flush=True)
    (OUT / "results_diagnose.json").write_text(json.dumps({"note": "Run after the holdout was read. A harder look at the one candidate that passed; it cannot add a pass.",
                                                           "results": res}, indent=1))


def run_diagnose2():
    """A second harder look at C12a, after the holdout: does the result survive a two- or four-year window instead of
    the paper's three, one more quarter of publication delay, and the fast outcome? Nothing here can make a pass."""
    M = Mk()
    o = D.fred("QUSNAM770A")
    info = json.loads((OUT / "build.json").read_text())["C12a"]

    def made(q, lag_months=9):
        credit = C.past_rank_fast(D.quarterly([(o[i][0], o[i][1] - o[i - q][1]) for i in range(q, len(o))], M.days, lag_months), C.WARM)
        return C.past_rank_fast(np.minimum(credit, C.past_rank_fast(diff(np.log(M.P), 63 * q), C.WARM)), C.WARM)

    variants = {"three years (the candidate)": made(12), "two years": made(8), "four years": made(16), "three years, one more quarter of delay": made(12, 12)}
    res = {}
    for clock in ("slow", "fast"):
        h, x = TARGET[clock]
        y, ps = M.outcome(h, x), paths(M, info, h)["full"]
        for name, rk in variants.items():
            if clock == "fast" and name != "three years (the candidate)":
                continue
            key = name + (" on the fast outcome (10% within 63 days)" if clock == "fast" else "")
            res[key] = {w: judge(M, y, rk, i, j, h, rng_for(8, key + w), draws=1000) for w, (i, j) in ps.items()}
            print(key, json.dumps({w: (v["E"], v["p"], v["fall_episodes"]) for w, v in res[key].items()}), flush=True)
    (OUT / "results_diagnose2.json").write_text(json.dumps({"note": "Run after the holdout was read. Variations of the one candidate that passed; none of them can add a pass.",
                                                            "results": res}, indent=1))


def run_shadow():
    """Shadow record: today's reading of the two candidates that survived (C12a publishable, X5 shadow record),
    appended to research/own/shadow.csv. Nothing on the public page reads this file. One row per candidate and data day."""
    M, path = Mk(), OUT / "shadow.csv"
    seen = set(tuple(l.split(",")[1:3]) for l in path.read_text().splitlines()[1:]) if path.exists() else set()
    with open(path, "a") as f:
        if not seen and (not path.exists() or path.stat().st_size == 0):
            f.write("written,candidate,data_day,rank\n")
        for cid in ("C12a", "X5"):
            raw = np.asarray(CAND[cid](M), float)
            raw[~np.isfinite(raw)] = nan
            rk = C.past_rank_fast(raw, C.WARM)
            i = np.flatnonzero(~np.isnan(rk))[-1]
            if (cid, M.days[i]) not in seen:
                f.write(f"{dt.date.today().isoformat()},{cid},{M.days[i]},{rk[i]:.4f}\n")
            print("shadow", cid, M.days[i], round(float(rk[i]), 4), flush=True)


if __name__ == "__main__":
    what = sys.argv[1]
    {"build": build, "references": run_references, "diagnose": run_diagnose, "diagnose2": run_diagnose2, "shadow": run_shadow}.get(what, lambda: run_stage(what, *sys.argv[2:3]))()
