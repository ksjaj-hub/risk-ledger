#!/usr/bin/env python3
"""Score scale research, round 3: does news-counted geopolitical risk (threats / acts) order later market falls?

Hindsight; not part of the ledger; not a forecast. Plan fixed in research/scale/preregistration3.json
before this script produced any number. Data: Caldara and Iacoviello (2022), daily recent index, CC BY.

  python scripts/research_scale3.py                 # live (needs xlrd)
  python scripts/research_scale3.py --fixture DIR   # smoke test: GPR.csv with date,GPRD_THREAT,GPRD_ACT
"""
import argparse, bisect, csv, datetime as dt, io, json, pathlib, sys, urllib.request

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import research_v4 as R  # noqa: E402
import research_scale as S  # noqa: E402

URLS = ["https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.xls",
        "https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.xlsx"]
SEED, BLOCK, DRAWS = 20261201, 63, 2000
r3 = R.r3


def load_gpr(fixture):
    if fixture:
        rows = list(csv.DictReader(open(pathlib.Path(fixture) / "GPR.csv")))
        return list(rows[0].keys()), [(r["date"], float(r["GPRD_THREAT"]), float(r["GPRD_ACT"])) for r in rows], "fixture"
    last = None
    for url in URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                raw = r.read()
            if url.endswith(".xls"):
                import xlrd
                sh = xlrd.open_workbook(file_contents=raw).sheet_by_index(0)
                head = [str(c).strip() for c in sh.row_values(0)]
                data = [sh.row_values(i) for i in range(1, sh.nrows)]
                todate = lambda v: (dt.datetime(*xlrd.xldate_as_tuple(v, 0)[:3]).date().isoformat()
                                    if isinstance(v, float) else str(v)[:10])
            else:
                import openpyxl
                ws = openpyxl.load_workbook(io.BytesIO(raw), read_only=True).worksheets[0]
                it = ws.iter_rows(values_only=True)
                head = [str(c).strip() for c in next(it)]
                data = [list(r) for r in it]
                todate = lambda v: v.date().isoformat() if hasattr(v, "date") else str(v)[:10]
            up = [h.upper() for h in head]
            ti, ai = up.index("GPRD_THREAT"), up.index("GPRD_ACT")
            di = next(i for i, h in enumerate(up) if h in ("DATE", "DAY") and data and not isinstance(data[0][i], str)) \
                if any(h in ("DATE", "DAY") for h in up) else 0
            out = []
            for row in data:
                try:
                    d = todate(row[di])
                    if len(d) == 8 and d.isdigit():
                        d = f"{d[:4]}-{d[4:6]}-{d[6:]}"
                    out.append((d, float(row[ti]), float(row[ai])))
                except (TypeError, ValueError):
                    continue
            if len(out) < 2000:
                raise RuntimeError(f"only {len(out)} rows; head {head}")
            return head, sorted(out), url
        except Exception as e:  # noqa: BLE001
            last = f"{url}: {type(e).__name__}: {e}"
            print(last)
    raise RuntimeError(last)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--out", default=str(S.OUT))
    a = ap.parse_args()
    out_dir = pathlib.Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = {"generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "warning": "Hindsight. Not part of the ledger. Not a forecast. Plan: preregistration3.json.", "fixture": bool(a.fixture)}
    try:
        head, gpr, src = load_gpr(a.fixture)
    except Exception as e:  # noqa: BLE001
        doc["unavailable"] = str(e)
        (out_dir / "results3.json").write_text(json.dumps(doc, indent=1) + "\n")
        print("GPR unavailable:", e)
        return
    D = R.Data(a.fixture)
    days, N = D.days, D.N
    h0 = bisect.bisect_left(days, S.HIST_FROM)
    cut = lambda x: np.where(np.arange(N) >= h0, x, np.nan)
    inputs = [cut(D.vol), cut(D.baa), cut(-D.t10y3m), cut(D.nfci), cut(D.dd)]
    P, plain = S.score_from(inputs)
    y, _ = S.forward(D.P, D.ret)
    fall = D.fall63

    def series(k):
        obs = [(d, row) for d, *rest in gpr for row in [rest[k]]]
        x = R.asof(obs, days, lag=5)
        x[: bisect.bisect_left(days, gpr[0][0]) + 5] = np.nan
        m = np.full(N, np.nan)
        for i in range(20, N):
            w = x[i - 20: i + 1]
            if not np.isnan(w).any():
                m[i] = w.mean()
        rk = 100 * S.past_rank(m)
        rk[np.cumsum(~np.isnan(m)) <= S.WARM] = np.nan
        return rk

    cands = {"G_threats": series(0), "G_acts": series(1)}
    combo = {}
    for n, g in cands.items():
        avg = (plain + g) / 2
        c = np.round(100 * S.past_rank(avg))
        c[np.isnan(P) | np.isnan(g)] = np.nan
        combo[n] = c
    rng = np.random.default_rng(SEED)
    periods = {"A": D.mask(*S.A), "B": D.mask(S.B_FROM)}
    res = {"source": src, "columns": head, "file_first": gpr[0][0], "file_last": gpr[-1][0], "candidates": {}}
    for n, g in cands.items():
        e = {"periods": {}}
        for pn, pm in periods.items():
            m = pm & ~np.isnan(g) & ~np.isnan(P) & ~np.isnan(y)
            idx = np.flatnonzero(m)
            if len(idx) < 500:
                e["periods"][pn] = {"days": int(len(idx))}
                continue
            n_ = len(idx)
            nb = -(-n_ // BLOCK)
            va, vd = [], []
            for _ in range(DRAWS):
                st = rng.integers(0, n_ - BLOCK + 1, nb)
                tk = idx[(st[:, None] + np.arange(BLOCK)[None, :]).ravel()[:n_]]
                yy = y[tk]
                va.append(R.auroc_fast(g[tk], yy))
                vd.append(R.auroc_fast(combo[n][tk], yy) - R.auroc_fast(P[tk], yy))
            q = lambda v: [r3(np.nanpercentile(v, 2.5)), r3(np.nanpercentile(v, 97.5))]
            s = g[idx]
            fifths = [r3(y[idx][(s >= np.percentile(s, 20 * k)) & (s <= np.percentile(s, 20 * (k + 1)))].mean()) for k in range(5)]
            top = idx[s >= np.percentile(s, 80)]
            au, auP, auC = R.auroc(g[m], y[m]), R.auroc(P[m], y[m]), R.auroc(combo[n][m], y[m])
            e["periods"][pn] = {"first": days[idx[0]], "last": days[idx[-1]], "days": int(n_),
                                "auroc_alone": r3(au), "auroc_alone_interval_95": q(va), "auroc_P_same_days": r3(auP),
                                "auroc_combined": r3(auC), "combined_minus_P": r3(auC - auP),
                                "combined_minus_P_interval_95": q(vd), "share_O1_by_fifth": fifths,
                                "median_worst_63d_fall_after_top_fifth": r3(np.nanmedian(fall[top])),
                                "correlation_with_P": r3(np.corrcoef(g[m], P[m])[0, 1])}
        pa, pb = e["periods"].get("A", {}), e["periods"].get("B", {})
        e["E1"] = bool(all(p.get("auroc_alone_interval_95") and p["auroc_alone_interval_95"][0] > 0.5 for p in (pa, pb)))
        e["E2"] = bool(pa.get("combined_minus_P") is not None and pa["combined_minus_P"] >= 0
                       and pb.get("combined_minus_P_interval_95") and pb["combined_minus_P_interval_95"][0] > 0)
        e["verdict"] = ("E1 and E2 pass" if e["E1"] and e["E2"] else "E1 passes, E2 fails" if e["E1"] else "E1 fails")
        res["candidates"][n] = e
    doc.update(res)
    (out_dir / "results3.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
