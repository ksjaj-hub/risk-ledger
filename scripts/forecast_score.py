#!/usr/bin/env python3
"""Score the forecasts on event cards (forecasts/README.md). Standard library only. Writes forecasts/scorecard.json.
Then scores the short questions on scheduled releases the same way (questions/README.md, scripts/questions.py).

A forecast's `outcome` is filled in by hand when a question is settled:
  {"resolved": 0 or 1, "worsened": 0 or 1, "settled_on": "YYYY-MM-DD"}   (a key may be missing while still open)

  python scripts/forecast_score.py                  exit 1 on any problem, a passed deadline included
  python scripts/forecast_score.py --waiting FILE   a passed deadline only waits for a person: it is written to
                                                    FILE for scripts/waiting.py and does not fail the run
"""
import datetime as dt, glob, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main():
    today = dt.date.today().isoformat()
    rows, problems, waiting = [], [], []
    for f in sorted(glob.glob(str(ROOT / "events" / "*.json"))):
        c = json.loads(pathlib.Path(f).read_text())
        seen = set()
        for fc in c.get("forecasts", []):
            first = fc["deadline"] not in seen
            seen.add(fc["deadline"])
            out = fc.get("outcome") or {}
            for q in ("resolved", "worsened"):
                p, o = fc[f"p_{q}"], out.get(q)
                if not 0 <= p <= 1:
                    problems.append(f"{c['id']} forecast {fc['n']}: p_{q} out of range")
                if o is None and fc["deadline"] < today:
                    problems.append(f"{c['id']} forecast {fc['n']}: deadline {fc['deadline']} has passed, '{q}' not settled")
                    waiting.append((c["id"], fc["n"], fc["deadline"], q))
                rows.append({"card": c["id"], "n": fc["n"], "question": q, "written_on": fc["written_on"], "deadline": fc["deadline"],
                             "p": p, "outcome": o, "first_for_deadline": first,
                             "brier": None if o is None else round((p - o) ** 2, 4)})
    done = [r for r in rows if r["outcome"] is not None and r["first_for_deadline"]]
    mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else None
    nxt = min((r["deadline"] for r in rows if r["outcome"] is None), default=None)
    card = {"note": "Brier score, lower is better. Headline uses forecast 1 of each deadline only. Fewer than about 30 settled questions say very little.",
            "questions": len(rows), "settled": len(done), "next_deadline": nxt,
            "brier": mean([r["brier"] for r in done]),
            "yardstick_always_50pct": 0.25 if done else None,
            "yardstick_nothing_happens": mean([float(r["outcome"]) for r in done]),
            "problems": problems, "rows": rows}
    (ROOT / "forecasts" / "scorecard.json").write_text(json.dumps(card, indent=1) + "\n")
    print(f"{len(rows)} questions, {len(done)} settled, Brier {card['brier']}, next deadline {nxt}; {len(problems)} problems")
    sys.path.insert(0, str(ROOT / "scripts"))
    import questions
    bad = len(problems)
    if "--waiting" in sys.argv:
        items = {}
        for cid, n, deadline, q in waiting:
            x = items.setdefault((cid, n), {"id": f"{cid} forecast {n}", "since": deadline, "qs": []})
            x["qs"].append(q)
        out = [{"id": x["id"], "since": x["since"],
                "what": f"Card {x['id']}: deadline {x['since']} has passed and the outcome ({', '.join(x['qs'])}) is not filled in.",
                "fix": f"Fill in the outcome in events/{x['id'].split(' forecast ')[0]}.json from a primary source "
                       "(forecasts/README.md); the next odds run redraws the pages."} for x in items.values()]
        pathlib.Path(sys.argv[sys.argv.index("--waiting") + 1]).write_text(json.dumps(out, indent=1) + "\n")
        bad -= len(waiting)
    return 1 if questions.build() or bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
