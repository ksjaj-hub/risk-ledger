#!/usr/bin/env python3
"""Set each open event card against market prices: do prices show the risk the card describes?

Reading aid, not part of the ledger, not a forecast and not a recommendation. The readings and rules are
fixed in market/config.json before the first run. Only series published by US government bodies are fetched
here (Energy Information Administration, Federal Reserve Board, Treasury yields); for third-party series the
check reuses the step already published in the latest AFMX record and fetches nothing new.
Each reading also gets a week rank: the size of its move over the last five observations, set against every
five-observation move in its own last five years (0 to 100). The card with the highest rank at or above the bar
in config.json is the week's main theme on the home page; a change of main is appended to market/theme_log.json.
For third-party series only the rank and the direction are written, never the values.
Standard library only. Needs FRED_API_KEY (or --fixture DIR with <SERIES>.csv files, for tests). Writes market/check.json, and only when a reading has changed:
generated_at_utc is the time the values on file were read, so a scheduled run that finds nothing new writes nothing.
"""
import bisect, datetime as dt, json, sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from collect import ROOT, fetch_series  # noqa: E402


def week_rank(a, n, w, pct=False):
    """a: [(date, value)] ascending. Returns (rank 0-100, signed change, date the week is measured from) or None."""
    if len(a) < w + 30:
        return None
    v = [x for _, x in a]
    mv = (lambda i: (v[i] / v[i - w] - 1) * 100) if pct else (lambda i: v[i] - v[i - w])
    hist = [abs(mv(i)) for i in range(max(w, len(v) - n), len(v))]
    chg = mv(len(v) - 1)
    return round(100 * sum(h <= abs(chg) for h in hist) / len(hist)), chg, a[-1 - w][0]


def main():
    fixture = sys.argv[sys.argv.index("--fixture") + 1] if "--fixture" in sys.argv else None
    cfg = json.loads((ROOT / "market" / "config.json").read_text())
    N, TOP, W, BAR = cfg["window_observations"], cfg["top_share"], cfg["week_observations"], cfg["main_bar"]
    start = (dt.date.today() - dt.timedelta(days=int(N * 1.6))).isoformat()
    rec_path = sorted((ROOT / "records" / "us").glob("*/*.json"))[-1]
    rec = json.loads(rec_path.read_text())
    comps_rule = {c["id"]: c for c in json.loads((ROOT / "rules" / f"{rec['rule_version']}.json").read_text())["components"]}
    cache, out = {}, {}

    def get(sid):
        if sid not in cache:
            cache[sid] = fetch_series(sid, start, fixture)
        return cache[sid]

    for cid, c in cfg["cards"].items():
        if "none" in c:
            out[cid] = {"verdict": "not_checked", "none": c["none"], "readings": []}
            continue
        rs = []
        for r in c["readings"]:
            e = {k: r[k] for k in ("id", "rule", "en", "ko", "unit", "owner") if k in r}
            try:
                if "ledger" in r:
                    comp = rec["components"][r["ledger"]]
                    e |= {"steps": comp["level"], "as_of": comp["observation_date"], "shows": comp["level"] >= 2,
                          "record": rec_path.relative_to(ROOT).as_posix()}
                    if "value" in comp:
                        e["value"] = comp["value"]
                    rc = comps_rule[r["ledger"]]  # the series behind the step: rank and direction only, no values
                    wk = week_rank(get(rc["series"]), N, W, pct=rc["transform"] != "latest")
                    if wk:
                        up = wk[1] > 0 if rc["transform"] == "latest" else wk[1] < 0  # a falling index is a rising drawdown
                        e |= {"week_rank": wk[0], "week_dir": "up" if up else "down", "week_from": wk[2], "week_to": get(rc["series"])[-1][0]}
                else:
                    a = get(r["series"][0])
                    if len(r["series"]) == 2:  # difference of two series on the first one's dates
                        b = get(r["series"][1]); bd, bv = [d for d, _ in b], [v for _, v in b]
                        a = [(d, round(v - bv[bisect.bisect_right(bd, d) - 1], 4)) for d, v in a if bisect.bisect_right(bd, d) > 0]
                    win = [v for _, v in a[-N:]]
                    d, v = a[-1]
                    rank = round(100 * sum(x <= v for x in win) / len(win))
                    e |= {"value": round(v, 2), "as_of": d, "percentile_5y": rank, "observations": len(win),
                          "series": r["series"]}
                    e["shows"] = v > 0 if r["rule"] == "above_zero" else rank >= round(100 * (1 - TOP))
                    wk = week_rank(a, N, W)
                    if wk:
                        e |= {"week_rank": wk[0], "week_change": round(wk[1], 2), "week_dir": "up" if wk[1] > 0 else "down",
                              "week_from": wk[2], "week_to": d}
            except Exception as ex:  # one missing series must not stop the others
                e |= {"error": str(ex)[:120]}
            rs.append(e)
        ok = [x for x in rs if "shows" in x]
        out[cid] = {"readings": rs, "verdict": "not_checked" if not ok else "shows" if any(x["shows"] for x in ok) else "does_not_show"}
        wr = [x["week_rank"] for x in rs if "week_rank" in x]
        if wr:
            out[cid]["week_rank"] = max(wr)
        print(cid, out[cid]["verdict"], out[cid].get("week_rank"), [(x["id"], x.get("value"), x.get("percentile_5y"), x.get("steps"), x.get("shows"), x.get("week_rank"), x.get("error")) for x in rs])
    path = ROOT / "market" / "check.json"
    if path.exists() and json.loads(path.read_text()).get("cards") == json.loads(json.dumps(out)):
        print("no reading changed; file left as it is")
        return 0
    # the week's order: highest week rank first; ties go to the card that shows in prices, then to the id
    order = sorted((c for c in out if "week_rank" in out[c]), key=lambda c: (-out[c]["week_rank"], out[c]["verdict"] != "shows", c))
    main = order[0] if order and out[order[0]]["week_rank"] >= BAR else None
    theme = {"order": order, "main": main, "bar": BAR}
    lp = ROOT / "market" / "theme_log.json"
    log = json.loads(lp.read_text()) if lp.exists() else []
    if not log or log[-1]["main"] != main:
        log.append({"date": dt.date.today().isoformat(), "main": main, "week_rank": main and out[main]["week_rank"]})
        if not fixture:
            lp.write_text(json.dumps(log, indent=1) + "\n")
    theme["since"] = log[-1]["date"]
    print("theme", theme)
    res = {"meta": {"generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "config_version": cfg["version"], "rules": cfg["rules"],
                    "warning": "A reading aid. Whether a price is high says nothing about what it will do next. Not a forecast and not a recommendation.",
                    "sources": "FRED, Federal Reserve Bank of St. Louis. This product uses the FRED API but is not endorsed or certified by the Federal Reserve Bank of St. Louis."},
           "theme": theme, "cards": out}
    if fixture:
        print(json.dumps(res["theme"]))
        return 0
    path.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
