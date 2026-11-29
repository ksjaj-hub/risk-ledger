#!/usr/bin/env python3
"""Own-indicator search: the one statistic every candidate is judged by, and its chance distribution.

The price-based scores failed because they repeat the thermometer (volatility and the fall from the high).
So a candidate is asked one question:

    Comparing only days on which the thermometer read the same, were the candidate's higher readings
    followed by falls more often than its lower ones?

E = stratified AUROC: a pairs-weighted Mann-Whitney statistic inside cells of (volatility-rank tenth x how far
the market is below its 252-day high x where it stands against its 200-day average). The third part was added after
measuring that price-only series still told days apart inside the first two (up to 0.73 in 2007-2019).
0.5 = no information beyond what the price and the VIX already show. E_nh is the same on the
cells within 5% of the high only: does it say anything before a fall has begun.

Chance distribution: the candidate is slid in time against the market, which keeps the persistence of both and
breaks only their alignment.
"""
import bisect

import numpy as np

VOL_BINS = 10
DD_EDGES = [2.0, 5.0, 10.0, 20.0]  # percent below the 252-day high; the first two cells are "near the high"
TREND_EDGES = [-5.0, 0.0, 5.0]  # percent above or below the 200-day average
NEAR_HIGH_PCT = 5.0
WARM = 1000
MIN_SHIFT = 252


def past_rank_fast(x, warm=0):
    """Rank of x[t] among x[s], s <= t (non-NaN), as a share with ties at half. Same as research_scale.past_rank."""
    out = np.full(len(x), np.nan)
    seen = []
    for t, v in enumerate(x):
        if v != v:
            continue
        bisect.insort(seen, v)
        lo, hi = bisect.bisect_left(seen, v), bisect.bisect_right(seen, v)
        if len(seen) > warm:
            out[t] = (lo + 0.5 * (hi - lo)) / len(seen)
    return out


def cells_of(vol_rank, drawdown_pct, trend_pct):
    v = np.minimum(VOL_BINS - 1, np.floor(vol_rank * VOL_BINS))
    d = np.digitize(drawdown_pct, DD_EDGES).astype(float)
    t = np.digitize(trend_pct, TREND_EDGES).astype(float)
    s = v + VOL_BINS * d + 100 * t
    s[np.isnan(vol_rank) | np.isnan(drawdown_pct) | np.isnan(trend_pct)] = np.nan
    return s


class Frame:
    """The days of one period (one or more markets stacked) on which E is computed."""

    def __init__(self, y, cells, eligible=None, segments=None):
        n = len(y)
        ok = ~np.isnan(y) & ~np.isnan(cells)
        if eligible is not None:
            ok &= eligible
        rows = np.flatnonzero(ok)
        c = cells[rows].astype(int)
        yb = y[rows].astype(bool)
        if segments and len(segments) > 1:  # never compare days of different markets
            seg = np.zeros(n, int)
            for k, (a, b) in enumerate(segments):
                seg[a:b] = k
            c = c + 1000 * seg[rows]
        # keep cells that hold both kinds of day
        u, inv = np.unique(c, return_inverse=True)
        npos = np.bincount(inv, weights=yb, minlength=len(u))
        ntot = np.bincount(inv, minlength=len(u))
        good = (npos > 0) & (npos < ntot)
        keep = good[inv]
        self.n, self.rows, self.y = n, rows[keep], yb[keep]
        _, self.cell = np.unique(c[keep], return_inverse=True)
        self.ncell = int(self.cell.max()) + 1 if len(self.cell) else 0
        self.segments = segments or [(0, n)]
        self.pairs = int((np.bincount(self.cell, weights=self.y, minlength=self.ncell)
                          * np.bincount(self.cell, weights=~self.y, minlength=self.ncell)).sum()) if self.ncell else 0

    def E(self, v):
        """v: candidate values at self.rows. NaN days drop out. Ties share the rank."""
        cell, y = self.cell, self.y
        m = ~np.isnan(v)
        if not m.all():
            v, cell, y = v[m], cell[m], y[m]
        if not len(v):
            return np.nan
        order = np.lexsort((v, cell))
        cs, vs, ys = cell[order], v[order], y[order]
        new = np.empty(len(vs), bool)
        new[0] = True
        new[1:] = (cs[1:] != cs[:-1]) | (vs[1:] != vs[:-1])
        gid = np.cumsum(new) - 1
        first = np.flatnonzero(new)
        cnt = np.diff(np.append(first, len(vs)))
        rank = (first + (cnt + 1) / 2)[gid]  # 1-based average rank in the whole sorted array
        ntot = np.bincount(cs, minlength=self.ncell)
        start = np.cumsum(ntot) - ntot
        npos = np.bincount(cs, weights=ys, minlength=self.ncell)
        rsum = np.bincount(cs, weights=ys * (rank - start[cs]), minlength=self.ncell)
        den = (npos * (ntot - npos)).sum()
        return float((rsum - npos * (npos + 1) / 2).sum() / den) if den else np.nan

    def test(self, cand, draws, rng, stop_above=None, wrap=False):
        """E and its one-sided chance probability. The chance distribution slides the candidate along its own record
        (segment = the stretch of the record that may be used), by at least MIN_SHIFT days, earlier or later.
        wrap=False (the rule): only slides that keep the candidate's path in one piece over the tested days, so a
        slowly moving candidate is compared with equally smooth stretches of itself. Every such slide is used once
        when there are fewer than `draws` of them. wrap=True: circular shift (kept for comparison; too lenient for
        slow series, see the calibration).
        stop_above: give up once the probability can no longer fall to this level (saves time on clear failures)."""
        e = self.E(cand[self.rows])
        res = {"E": None, "p": None, "days": int(len(self.rows)), "falls": int(self.y.sum()), "pairs": self.pairs}
        if e != e:
            return res
        seg_of = np.zeros(self.n, int)
        for k, (a, b) in enumerate(self.segments):
            seg_of[a:b] = k
        rs = seg_of[self.rows]
        parts = []
        for k, (a, b) in enumerate(self.segments):
            m = rs == k
            if not m.any():
                continue
            r = self.rows[m]
            L = b - a
            if wrap:
                lo = min(MIN_SHIFT, L // 4)
                pool = np.arange(lo, max(lo + 1, L - lo))
            else:
                pool = np.concatenate([np.arange(MIN_SHIFT, r.min() - a + 1), -np.arange(MIN_SHIFT, b - 1 - r.max() + 1)])
            parts.append((m, r, a, L, pool))
        if any(len(p[4]) == 0 for p in parts):
            res.update(E=round(float(e), 4), slides=0)
            return res
        exhaust = len(parts) == 1 and len(parts[0][4]) <= draws
        order = rng.permutation(parts[0][4]) if exhaust else None
        n_draws = len(order) if exhaust else draws
        ge = done = 0
        limit = None if stop_above is None else stop_above * (n_draws + 1) - 1
        for d in range(n_draws):
            shifted = np.empty(len(self.rows))
            for m, r, a, L, pool in parts:
                sh = int(order[d]) if exhaust else int(pool[rng.integers(len(pool))])
                shifted[m] = cand[a + (r - a - sh) % L]
            v = self.E(shifted)
            if v == v:
                done += 1
                ge += v >= e - 1e-12
            if limit is not None and ge > limit:
                break
        res.update(E=round(float(e), 4), p=round((1 + ge) / (1 + done), 5) if done else None, draws_done=done,
                   slides=int(min(len(p[4]) for p in parts)))
        return res


def holm(ps, alpha):
    """Holm step-down. Returns a list of booleans in the order given."""
    order = np.argsort(ps)
    keep = [False] * len(ps)
    for i, j in enumerate(order):
        if ps[j] <= alpha / (len(ps) - i):
            keep[j] = True
        else:
            break
    return keep
