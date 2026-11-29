#!/usr/bin/env python3
"""Own-indicator search, candidate F11 (manager tone in 10-K and 10-Q text).

    python scripts/own_filings.py fetch    re-reads the filings already listed by the disclosure research and counts
                                           upbeat and downbeat words. Resumes. Reads no outcome.
    python scripts/own_filings.py build    the candidate series -> research/own/build_filings.json

Word lists and the definition are fixed in research/own/catalog.json. SEC fair access: declared User-Agent, under 6 requests a second.
"""
import bisect, csv, json, re, sys, time

import numpy as np

import disclosure_index as X
import own_core as C
import own_data as D

OUT = D.ROOT / "research" / "own"
CAT = next(x for x in json.loads((OUT / "catalog.json").read_text())["later_batches"] if x["id"] == "F11")
TONE = OUT / "filing_tone.csv"
FIELDS = ["cik", "form", "filed", "acc", "words", "upbeat", "downbeat"]


def pattern(spec):
    return re.compile(r"\b(?:" + "|".join(w[:-1] + r"[a-z]*" if w.endswith("*") else w for w in spec.split()) + r")\b")


UP, DOWN = pattern(CAT["upbeat_words"]), pattern(CAT["downbeat_words"])


def count_one(job):
    cik, form, filed, acc, doc = job
    try:
        t = X.clean(X.get(X.doc_url(cik, acc, doc)))
    except Exception as e:  # noqa: BLE001
        return job, f"{type(e).__name__} {getattr(e, 'code', '')}"
    return job, {"cik": cik, "form": form, "filed": filed, "acc": acc, "words": t.count(" ") + 1, "upbeat": len(UP.findall(t)), "downbeat": len(DOWN.findall(t))}


def fetch():
    from concurrent.futures import ProcessPoolExecutor
    jobs, seen = [], set()
    if TONE.exists():
        seen = {r["acc"] for r in csv.DictReader(open(TONE))}
    for name in ("filings.csv", "filings3.csv"):
        for r in csv.DictReader(open(D.ROOT / "research" / "disclosure" / name)):
            if r["acc"] not in seen and r["doc"]:
                seen.add(r["acc"])
                jobs.append((r["cik"], r["form"], r["filed"], r["acc"], r["doc"]))
    print("filings to read:", len(jobs), flush=True)
    new, fails, t0 = not TONE.exists(), [], time.time()
    with open(TONE, "a", newline="") as fh, ProcessPoolExecutor(X.WORKERS) as ex:
        w = csv.DictWriter(fh, FIELDS)
        if new:
            w.writeheader()
        for n, (job, res) in enumerate(ex.map(count_one, jobs, chunksize=4)):
            if isinstance(res, dict):
                w.writerow(res)
            else:
                fails.append([job[3], res])
            if n % 500 == 0:
                fh.flush()
                print(n, "of", len(jobs), "failed", len(fails), f"{time.time() - t0:.0f}s", flush=True)
            if time.time() - t0 > 300 * 60:
                print("time budget reached; run again to continue")
                ex.shutdown(cancel_futures=True)
                break
    (OUT / "filing_tone_log.json").write_text(json.dumps({"failed": len(fails), "sample": fails[:30]}, indent=1))
    print("done. failed:", len(fails))


def build():
    import own_run as R
    M = R.Mk()
    rows = sorted(csv.DictReader(open(TONE)), key=lambda r: r["filed"])
    last, changes = {}, []  # (company, form) -> [(filed, tone)]
    for r in rows:
        w = int(r["words"])
        if w < 2000:
            continue
        tone, key = 1000 * (int(r["upbeat"]) - int(r["downbeat"])) / w, (r["cik"], r["form"])
        gaps = [(abs((np.datetime64(r["filed"]) - np.datetime64(d)).astype(int) - 365), t) for d, t in last.get(key, [])]
        if gaps and min(gaps)[0] <= 45:  # the same form filed a year earlier, give or take 45 days (for a 10-Q: the same quarter)
            changes.append((r["filed"], tone - min(gaps)[1]))
        last.setdefault(key, []).append((r["filed"], tone))
    days = [d for d, _ in changes]
    cum = np.concatenate([[0.0], np.cumsum([v for _, v in changes])])
    raw = np.full(M.N, np.nan)
    for i in range(253, M.N):
        a, b = bisect.bisect_right(days, M.days[i - 253]), bisect.bisect_right(days, M.days[i - 1])
        if b - a >= 200:
            raw[i] = (cum[b] - cum[a]) / (b - a)
    rk = C.past_rank_fast(raw, C.WARM)
    log = {"F11": {"name": CAT["name"], "clock": CAT["clock"], "filings_read": len(rows), "year_over_year_changes": len(changes), **R.describe(M, raw, rk)}}
    if log["F11"]["ok"]:
        R.save_series("F11", M, rk)
    (OUT / "build_filings.json").write_text(json.dumps(log, indent=1))
    print(json.dumps(log))


if __name__ == "__main__":
    {"fetch": fetch, "build": build}[sys.argv[1]]()
