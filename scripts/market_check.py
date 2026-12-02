#!/usr/bin/env python3
"""Set each open event card against market prices: do prices show the risk the card describes?

Reading aid, not part of the ledger, not a forecast and not a recommendation. The readings and rules are
fixed in market/config.json before the first run. Only series published by US government bodies are fetched
here (Energy Information Administration, Federal Reserve Board, Treasury yields); for third-party series the
check reuses the step already published in the latest AFMX record and fetches nothing new.
Government series are read from the agency that publishes them (scripts/gov_sources.py), not through FRED.
Standard library only. Writes market/check.json, and only when a reading has changed:
generated_at_utc is the time the values on file were read, so a scheduled run that finds nothing new writes nothing.
"""
import bisect, datetime as dt, json, sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from collect import ROOT, WITHHOLD  # noqa: E402
import gov_sources  # noqa: E402


def verdict(rs):
    """'shows' if any reading that answered shows; 'does_not_show' only if every reading answered and none shows;
    a reading the rule leaves unread ('unavailable') is not a missing one;
    otherwise 'not_checked' (2026-12-01: with the breakeven missing, the oil card said 'does not show' on Brent alone)."""
    ok = [x for x in rs if "shows" in x]
    if any(x["shows"] for x in ok):
        return "shows"
    return "does_not_show" if ok and not any("error" in x for x in rs) else "not_checked"


def selftest():
    y, n, e, u = {"shows": True}, {"shows": False}, {"error": "could not fetch"}, {"unavailable": "not read"}
    assert verdict([n, u]) == "does_not_show" and verdict([u]) == "not_checked" and verdict([n, u, e]) == "not_checked"
    assert verdict([n, e]) == "not_checked" and verdict([y, e]) == "shows" and verdict([n, n]) == "does_not_show"
    assert verdict([e]) == "not_checked" and verdict([]) == "not_checked" and verdict([y, n]) == "shows"
    print("market_check selftest ok")
    return 0


def main():
    cfg = json.loads((ROOT / "market" / "config.json").read_text())
    N, TOP = cfg["window_observations"], cfg["top_share"]
    start = (dt.date.today() - dt.timedelta(days=int(N * 1.6))).isoformat()
    rec_path = sorted((ROOT / "records" / "us").glob("*/*.json"))[-1]
    rec = json.loads(rec_path.read_text())
    cache, out = {}, {}

    def get(sid):
        if sid not in cache:
            cache[sid] = [(d, v) for d, v in gov_sources.get(sid) if d >= start]
        return cache[sid]

    for cid, c in cfg["cards"].items():
        if "none" in c:
            out[cid] = {"verdict": "not_checked", "none": c["none"], "readings": []}
            continue
        rs = []
        for r in c["readings"]:
            e = {k: r[k] for k in ("id", "rule", "en", "ko", "unit", "owner") if k in r}
            try:
                if "ledger" in r and r["ledger"] not in rec["components"]:
                    # the rule in force no longer reads this measure (rule v4 reads the OFR index only)
                    e |= {"unavailable": f"not read under rule {rec['rule_version']}"}
                elif "ledger" in r:
                    comp = rec["components"][r["ledger"]]
                    e |= {"steps": comp["level"], "as_of": comp["observation_date"], "shows": comp["level"] >= 2,
                          "record": rec_path.relative_to(ROOT).as_posix()}
                    if "value" in comp and r["ledger"] not in WITHHOLD:  # rights/withhold.json: step only
                        e["value"] = comp["value"]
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
            except Exception as ex:  # one missing series must not stop the others
                e |= {"error": str(ex)[:120]}
            rs.append(e)
        out[cid] = {"readings": rs, "verdict": verdict(rs)}
        print(cid, out[cid]["verdict"], [(x["id"], x.get("value"), x.get("percentile_5y"), x.get("steps"), x.get("shows"), x.get("error")) for x in rs])
    path = ROOT / "market" / "check.json"
    if path.exists() and json.loads(path.read_text()).get("cards") == json.loads(json.dumps(out)):
        print("no reading changed; file left as it is")
        return 0
    res = {"meta": {"generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "config_version": cfg["version"], "rules": cfg["rules"],
                    "warning": "A reading aid. Whether a price is high says nothing about what it will do next. Not a forecast and not a recommendation.",
                    "sources": {sid: gov_sources.label(sid) for sid in sorted(cache)}},
           "cards": out}
    path.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
