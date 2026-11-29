#!/usr/bin/env python3
"""Own-indicator search, addendum candidate H1 (household equity share).

    python scripts/own_addendum.py build    the candidate series -> research/own/build_addendum.json

The catalog listed it under "cannot be tested now ... to add as an addendum if located". The definition is fixed in
research/own/catalog.json (later_batches, H1) before anything is scored. It is judged with
"own_run.py screen|confirm|holdout addendum" by the same rules as every other candidate.
"""
import json, sys

import numpy as np

import own_core as C
import own_data as D

OUT = D.ROOT / "research" / "own"
CAT = next(x for x in json.loads((OUT / "catalog.json").read_text())["later_batches"] if x["id"] == "H1")


def build():
    import own_run as R
    M = R.Mk()
    try:
        num, den = dict(D.fred(CAT["numerator"])), dict(D.fred(CAT["denominator"]))
        obs = [(d, num[d] / den[d]) for d in sorted(num) if d in den and den[d] > 0]
        raw = np.asarray(D.quarterly(obs, M.days), float)  # usable two quarters after the quarter ends, as the other quarterly candidates
        rk = C.past_rank_fast(raw, C.WARM)
        log = {"H1": {"name": CAT["name"], "clock": CAT["clock"], "quarters": len(obs), "first_quarter": obs[0][0], "last_quarter": obs[-1][0],
                      "last_value": round(obs[-1][1], 4), **R.describe(M, raw, rk)}}
        if log["H1"]["ok"]:
            R.save_series("H1", M, rk)
    except Exception as e:  # noqa: BLE001
        log = {"H1": {"name": CAT["name"], "clock": CAT["clock"], "ok": False, "error": repr(e)[:300]}}
    (OUT / "build_addendum.json").write_text(json.dumps(log, indent=1))
    print(json.dumps(log))


if __name__ == "__main__":
    {"build": build}[sys.argv[1]]()
