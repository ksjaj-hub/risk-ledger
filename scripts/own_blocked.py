#!/usr/bin/env python3
"""Own-indicator search, the batch from sources that refuse scripted downloads.

    python scripts/own_blocked.py build    B1, B4, B5 from files in a private folder -> research/own/build_blocked.json
    python scripts/own_blocked.py flows    B3 from Federal Reserve Z.1 on FRED      -> research/own/build_flows.json

Definitions are in research/own/catalog.json (later_batches), fixed before the files were read. `build` needs
OWN_PRIVATE to point at a folder holding aaii.csv (date,bull,bear) and SENTIMENT.xlsx. Neither file nor the rank
series made from them is committed; only the results are. To rebuild them:

    SENTIMENT.xlsx  fetched by `build` itself from the authors' repository (BW_URL) when it is not in the folder.
    aaii.csv        AAII does not serve scripts. Download https://www.aaii.com/files/surveys/sentiment.xls in a
                    browser, then: python scripts/own_blocked.py aaii path/to/sentiment.xls
                    (first sheet; date in column A, bullish in B, bearish in D; weeks with all three answers).

The files used on 2026-11-30 (sha256): aaii.csv 0663442c6bd6...a703ae, 2,050 weeks 1987-07-24 to 2026-11-19;
SENTIMENT.xlsx 786bb263ce58...ed68dc. Both sources add rows and the authors revise theirs, so a later download
will not match these hashes; build_blocked.json records the span that was read.
Judged with "own_run.py screen|confirm|holdout blocked" and "... flows".
"""
import csv, json, os, pathlib, sys

import numpy as np

import own_core as C
import own_data as D

OUT = D.ROOT / "research" / "own"
BW_URL = "https://raw.githubusercontent.com/BWInvestorSentimentIndex/BakerandWurglerInvestorSentimentIndex/main/SENTIMENT.xlsx"
CAT = {x["id"]: x for x in json.loads((OUT / "catalog.json").read_text())["later_batches"]}


def _log(R, M, cid, raw, extra=None):
    raw = np.asarray(raw, float)
    raw[~np.isfinite(raw)] = np.nan
    rk = C.past_rank_fast(raw, C.WARM)
    out = {"name": CAT[cid]["name"], "clock": CAT[cid]["clock"], **(extra or {}), **R.describe(M, raw, rk)}
    if out["ok"]:
        R.save_series(cid, M, rk)
    return out


def build():
    import openpyxl
    import own_run as R
    M, priv, log = R.Mk(), pathlib.Path(os.environ["OWN_PRIVATE"]), {}
    a = [(r["date"], float(r["bull"]) - float(r["bear"])) for r in csv.DictReader(open(priv / "aaii.csv"))]
    obs = [(a[i][0], float(np.mean([v for _, v in a[i - 3:i + 1]]))) for i in range(3, len(a))]  # mean of the last four surveys
    log["B1"] = _log(R, M, "B1", D.asof(obs, M.days, 1, 21), {"surveys": len(a), "data_first": a[0][0], "data_last": a[-1][0]})
    if not (priv / "SENTIMENT.xlsx").exists():
        (priv / "SENTIMENT.xlsx").write_bytes(D.http(BW_URL))
    ws = openpyxl.load_workbook(priv / "SENTIMENT.xlsx", read_only=True, data_only=True)["DATA"]
    rows = list(ws.iter_rows(values_only=True))
    col = {h: i for i, h in enumerate(rows[0]) if h}
    for cid, name in (("B4", "SENT_ORTH"), ("B5", "s")):
        o = [(f"{int(r[col['yearmo']]) // 100}-{int(r[col['yearmo']]) % 100:02d}-01", float(r[col[name]])) for r in rows[1:]
             if r[col["yearmo"]] and isinstance(r[col[name]], (int, float))]
        extra = {"months": len(o), "data_first": o[0][0], "data_last": o[-1][0]}
        if cid == "B4":
            extra["cap"] = "the index is estimated on the whole sample and its model was changed in 2026"
        log[cid] = _log(R, M, cid, D.monthly(o, M.days), extra)
    (OUT / "build_blocked.json").write_text(json.dumps(log, indent=1))
    print(json.dumps(log))


def flows():
    import own_run as R
    M = R.Mk()
    try:
        s = {k: dict(D.fred(k)) for k in CAT["B3"]["numerator"] + CAT["B3"]["denominator"]}
        q = sorted(s[CAT["B3"]["numerator"][0]])
        obs = []
        for prev, d in zip(q, q[1:]):
            held = sum(s[k].get(prev, 0.0) for k in CAT["B3"]["denominator"])  # holdings at the end of the previous quarter
            if held > 0 and (np.datetime64(d) - np.datetime64(prev)).astype(int) <= 100:
                obs.append((d, sum(s[k].get(d, 0.0) for k in CAT["B3"]["numerator"]) / held))
        log = {"B3": _log(R, M, "B3", D.quarterly(obs, M.days), {"quarters": len(obs), "data_first": obs[0][0], "data_last": obs[-1][0]})}
    except Exception as e:  # noqa: BLE001
        log = {"B3": {"name": CAT["B3"]["name"], "clock": CAT["B3"]["clock"], "ok": False, "error": repr(e)[:300]}}
    (OUT / "build_flows.json").write_text(json.dumps(log, indent=1))
    print(json.dumps(log))


def aaii(path):
    """sentiment.xls as downloaded -> aaii.csv in OWN_PRIVATE (shares of 1 with three decimals, as the screen read it)."""
    import datetime
    import xlrd
    sh, rows = xlrd.open_workbook(path).sheet_by_index(0), []
    for i in range(sh.nrows):
        d, bull, neutral, bear = (sh.cell_value(i, j) if j < sh.ncols else "" for j in range(4))
        if all(isinstance(v, float) for v in (d, bull, neutral, bear)) and 20000 < d < 80000 and bull + neutral + bear > 0:
            day = datetime.date(1899, 12, 30) + datetime.timedelta(days=int(d))
            k = 1 if max(bull, neutral, bear) <= 1 else 100  # the file holds shares of 1
            rows.append((day.isoformat(), "%.3f" % (bull / k), "%.3f" % (bear / k)))
    out = pathlib.Path(os.environ["OWN_PRIVATE"]) / "aaii.csv"
    with open(out, "w") as f:
        f.write("date,bull,bear\n")
        for r in rows:
            f.write("%s,%s,%s\n" % r)
    print(len(rows), rows[0], rows[-1])


if __name__ == "__main__":
    {"build": build, "flows": flows, "aaii": aaii}[sys.argv[1]](*sys.argv[2:])
