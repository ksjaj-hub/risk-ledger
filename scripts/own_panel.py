#!/usr/bin/env python3
"""Own-indicator search, country panel (catalog ids X12a-g): does a build-up of credit or prices come before a deep
fall in that country's stock market within three years? One row per country and quarter.

    python scripts/own_panel.py build      fetch, build candidates as ranks against the country's own past. Reads no outcome.
    python scripts/own_panel.py noise      the same test on made-up candidates (random walks with a common part): how often does noise pass?
    python scripts/own_panel.py screen | confirm | holdout

Chance distribution: the whole panel of the candidate is slid in time by the same number of quarters for every country
(at least 12, circular), so countries keep moving together as they do in the data. Every such slide is used.
"""
import json, sys, zlib

import numpy as np

import own_core as C
import own_data as D

OUT = D.ROOT / "research" / "own"
PRE = json.loads((OUT / "preregistration.json").read_text())["country_panel"]
CODES = PRE["country_codes_tried"]
Q0 = 1950
nan = np.nan
qi = lambda d: (int(d[:4]) - Q0) * 4 + (int(d[5:7]) - 1) // 3
qname = lambda i: f"{Q0 + i // 4}Q{i % 4 + 1}"


def qseries(obs, T):
    x = np.full(T, nan)
    for d, v in obs:
        if 0 <= qi(d) < T:
            x[qi(d)] = v
    return x


def rank_q(x):
    return C.past_rank_fast(x, PRE["warm_up_quarters"])


def lagq(x, k):
    return np.concatenate([np.full(k, nan), x[:-k]])


def gap(x):
    out, ok = np.full(len(x), nan), np.flatnonzero(~np.isnan(x))
    for n in range(40, len(ok) + 1):
        v = x[ok[:n]]
        K = np.zeros((n - 2, n))
        for i in range(n - 2):
            K[i, i:i + 3] = (1, -2, 1)
        out[ok[n - 1]] = v[-1] - np.linalg.solve(np.eye(n) + 400000.0 * K.T @ K, v)[-1]
    return out


def load():
    """-> countries, T, {candidate: K x T ranks}, share prices by month. Outcomes are computed elsewhere."""
    T = (2027 - Q0) * 4
    try:
        dsr_all = D.bis_dsr_all()
    except Exception:  # noqa: BLE001
        dsr_all = {}
    keep, cand, prices, notes = [], {k: [] for k in "abcdefg"}, {}, {}
    for cc in CODES:
        try:
            px = D.fred(f"SPASTT01{cc}M661N")
            cr = qseries(D.fred(f"Q{cc}PAM770A"), T)
        except Exception as e:  # noqa: BLE001
            notes[cc] = f"left out: {str(e)[:80]}"
            continue
        opt = {}
        for key, sid in (("hh", f"Q{cc}HAM770A"), ("prop", f"Q{cc}R628BIS")):
            try:
                opt[key] = qseries(D.fred(sid), T)
            except Exception:  # noqa: BLE001
                opt[key] = np.full(T, nan)
        pq = np.full(T, nan)
        for d, v in px:  # the quarter's last month
            if int(d[5:7]) % 3 == 0 and 0 <= qi(d) < T:
                pq[qi(d)] = v
        with np.errstate(invalid="ignore", divide="ignore"):
            a = lagq(cr - lagq(cr, 12), 2)
            d_ = lagq(np.log(opt["prop"] / lagq(opt["prop"], 12)), 2)
            e = np.log(pq / lagq(pq, 12))
            h = lagq(opt["hh"] - lagq(opt["hh"], 12), 2)
        raw = {"a": a, "b": lagq(gap(cr), 2), "c": lagq(qseries(dsr_all.get(cc, []), T), 2), "d": d_, "e": e}
        rk = {k: rank_q(v) for k, v in raw.items()}
        rk["f"] = rank_q(np.minimum(rk["a"], rk["e"]))
        rk["g"] = rank_q(np.minimum(rank_q(h), rk["d"]))
        keep.append(cc)
        prices[cc] = px
        for k in cand:
            cand[k].append(rk[k])
    return keep, T, {k: np.array(v) for k, v in cand.items()}, prices, notes


def outcome(keep, T, prices):
    """y: the monthly index falls 30% or more below this quarter's level within the next 36 months. near: within 10% of its 12-month high."""
    y, near = np.full((len(keep), T), nan), np.full((len(keep), T), nan)
    H, X = PRE["outcome"]["months"], PRE["outcome"]["fall_pct"] / 100
    for k, cc in enumerate(keep):
        d = [a for a, _ in prices[cc]]
        v = np.array([b for _, b in prices[cc]])
        for m in range(11, len(v)):
            if int(d[m][5:7]) % 3:
                continue
            q = qi(d[m])
            if not 0 <= q < T:
                continue
            near[k, q] = v[m] >= 0.9 * v[m - 11:m + 1].max()
            if m + H < len(v):
                y[k, q] = v[m + 1:m + H + 1].min() / v[m] - 1 <= -X
    return y, near


def judge(rk, y, near, a, b):
    """E inside (country, near its high or not) cells on quarters a..b, against every common slide of the candidate."""
    K, T = rk.shape
    cells = (np.arange(K)[:, None] * 2 + np.nan_to_num(near, nan=0)).astype(float)
    cells[np.isnan(near)] = nan
    el = np.zeros((K, T), bool)
    el[:, a:b] = True
    f = C.Frame(y.ravel(), cells.ravel(), eligible=(el & ~np.isnan(rk)).ravel())
    if not f.pairs:
        return {"E": None, "p": None}
    e = f.E(rk.ravel()[f.rows])
    used = np.flatnonzero((~np.isnan(rk)).any(axis=0))
    t0, t1 = used[0], used[-1] + 1
    L, ge, done = t1 - t0, 0, 0
    for sh in range(12, L - 11):
        s = np.full((K, T), nan)
        s[:, t0:t1] = np.roll(rk[:, t0:t1], sh, axis=1)
        v = f.E(s.ravel()[f.rows])
        if v == v:
            done += 1
            ge += v >= e - 1e-12
    return {"E": round(float(e), 4), "p": round((1 + ge) / (1 + done), 4) if done else None, "slides": done, "country_quarters": int(len(f.rows)),
            "fall_quarters": int(f.y.sum()), "countries_with_a_fall": int(len({r // T for r in f.rows[f.y]}))}


def frames(T):
    P, h = PRE["periods"], PRE["outcome"]["months"] // 3
    return {"screen": (0, qi(P["screen_to"]) + 1 - h), "confirm": (qi(P["confirm_from"]), qi(P["confirm_to"]) + 1 - h), "holdout": (qi(P["holdout_from"]), T)}


def main(stage):
    keep, T, cand, prices, notes = load()
    if stage == "build":
        info = {"countries": keep, "left_out": notes, "candidates": {}}
        for k, M in cand.items():
            ok = ~np.isnan(M)
            cols = np.flatnonzero(ok.any(axis=0))
            info["candidates"]["X12" + k] = {"countries_with_data": int(ok.any(axis=1).sum()), "country_quarters": int(ok.sum()),
                                             "first": qname(cols[0]) if len(cols) else None, "last": qname(cols[-1]) if len(cols) else None}
        (OUT / "panel_build.json").write_text(json.dumps(info, indent=1))
        print(json.dumps(info)[:3000])
        return
    y, near = outcome(keep, T, prices)
    fr = frames(T)
    if stage == "noise":
        rng, K = np.random.default_rng(PRE["noise_seed"]), len(keep)
        shape = cand["a"]
        ps = {s: [] for s in fr}
        for _ in range(PRE["noise_candidates"]):
            common = np.cumsum(rng.standard_normal(T))
            M = np.array([rank_q(np.where(np.isnan(shape[k]), nan, 0.7 * common + 0.7 * np.cumsum(rng.standard_normal(T)))) for k in range(K)])
            for s, (a, b) in fr.items():
                ps[s].append(judge(M, y, near, a, b)["p"])
        res = {s: {f"share_p_le_{a}": round(float(np.mean([p is not None and p <= a for p in v])), 4) for a in (0.10, 0.05, 0.02, 0.01)} for s, v in ps.items()}
        pipe = np.mean([all(p is not None for p in (a, b, c)) and a <= 0.10 and b <= 0.02 and c <= 0.10 for a, b, c in zip(ps["screen"], ps["confirm"], ps["holdout"])])
        res["passes_screen_0.10_then_confirm_0.02_then_holdout_0.10"] = round(float(pipe), 4)
        res["country_quarters_and_falls"] = {s: {k: v for k, v in judge(shape, y, near, a, b).items() if k not in ("E", "p")} for s, (a, b) in fr.items()}
        res["made_up_candidates"] = PRE["noise_candidates"]
        (OUT / "panel_noise.json").write_text(json.dumps(res, indent=1))
        print(json.dumps(res))
        return
    path = OUT / f"panel_{stage}.json"
    if stage == "holdout" and path.exists():
        sys.exit("The panel holdout has been used. It runs once.")
    prev = {"confirm": "screen", "holdout": "confirm"}.get(stage)
    before = json.loads((OUT / f"panel_{prev}.json").read_text()) if prev else None
    res, R = {}, PRE["rules"]
    screened = json.loads((OUT / "panel_screen.json").read_text()) if stage == "holdout" else {}
    for k, M in cand.items():
        cid = "X12" + k
        if stage == "screen":
            r = {"path": "three periods", **judge(M, y, near, *fr["screen"])}
            if r["p"] is None:  # no ranked value before 2000: judged on 2000-2012, then on the last period
                r = {"path": "two periods", **judge(M, y, near, *fr["confirm"])}
            r["pass"] = bool(r["p"] is not None and r["p"] <= R["screen_p"])
        elif stage == "confirm":
            b_ = before.get(cid, {})
            if not b_.get("pass") or b_.get("path") != "three periods":
                continue
            r = {"path": "three periods", **judge(M, y, near, *fr["confirm"])}
            r["pass"] = bool(r["p"] is not None and r["p"] <= R["confirm_p"])
        else:
            b_, s_ = before.get(cid, {}), screened.get(cid, {})
            two = s_.get("path") == "two periods" and s_.get("pass")
            if not b_.get("pass") and not two:
                continue
            r = {"path": s_.get("path"), **judge(M, y, near, *fr["holdout"])}
            ok = bool(r["p"] is not None and r["p"] <= R["holdout_p"])
            r["verdict"] = ("shadow record" if two else "publishable") if ok else "shadow record" if (not two and r["E"] is not None and r["E"] > 0.5) else "not confirmed"
        res[cid] = r
        print(stage, cid, json.dumps(r), flush=True)
    path.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
