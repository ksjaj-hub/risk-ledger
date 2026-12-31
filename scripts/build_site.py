#!/usr/bin/env python3
"""Bundle records, alerts and event cards into docs/data.json for the public page."""
import json, pathlib, re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load(pattern):
    return [json.loads(p.read_text()) | {"_path": p.relative_to(ROOT).as_posix()} for p in sorted(ROOT.glob(pattern))]


records = load("records/us/*/*.json")
# the page describes the rule the latest record was made under, so a newer rule file shows only once it has a record
rule_path = (ROOT / "rules" / f"{records[-1]['rule_version']}.json") if records else \
    sorted((ROOT / "rules").glob("v*.json"), key=lambda p: int(p.stem[1:]))[-1]
rule = json.loads(rule_path.read_text())
V4 = bool(rule.get("score_from"))
WITHHOLD = set(json.loads((ROOT / "rights" / "withhold.json").read_text())["components"])


def shown(rec):
    """A record as the page shows it: values on the withhold list are left out, even in records written before it."""
    if not rec:
        return rec
    comps = {}
    for k, c in rec["components"].items():
        if k in WITHHOLD and "value" in c:
            c = {x: v for x, v in c.items() if x != "value"} | {"value_withheld": "source terms do not allow republishing"}
        comps[k] = c
    return rec | {"components": comps}


data = {
    "rule": {"version": rule["version"], "components": {c["id"]: c["name"] for c in rule["components"]},
             "labels": rule["level_labels"],
             "cuts": {c["id"]: c["thresholds"] for c in rule["components"]},
             # cells per component under every published rule version, so a history record reads against its own rule
             "cells": {r["version"]: {c["id"]: len(c["thresholds"]) for c in r["components"]}
                       for r in (json.loads(f.read_text()) for f in sorted((ROOT / "rules").glob("v*.json"), key=lambda p: int(p.stem[1:])))},
             "states": [{"name": x["name"], "min_score": x["min_score"]} for x in rule.get("states", [])],
             **({"score_from": rule["score_from"], "first_record": next(r["recorded_at_utc"][:10] for r in records if r["rule_version"] == rule["version"])}
                if V4 else {})},
    "latest": shown(records[-1]) if records else None,
    "history": [{"date": r["recorded_at_utc"][:10], "state": r["state"], "score": r["score"], "rule": r["rule_version"]} for r in records],
    "alerts": load("alerts/us/*/*.json"),
    "events": [e for e in load("events/*.json")],
    # reading aids and hindsight cases: editorial, not part of the record
    "aids": json.loads((ROOT / "aids" / "reading.json").read_text()),
    "hindsight": json.loads((ROOT / "hindsight" / "cases.json").read_text()) if (ROOT / "hindsight" / "cases.json").exists() else {"cases": []},
    # reading aid only: the English cards are the record
    "ko": json.loads((ROOT / "i18n" / "events.ko.json").read_text()),
}
# forecasts: the page shows deadline and odds only; the reasoning stays in the card file. Score summary from forecasts/scorecard.json
for _e in data["events"]:
    _e["forecasts"] = [{k: v for k, v in f.items() if k != "basis" and v is not None} for f in _e.get("forecasts", [])]
# selection criteria: a card that does not meet them carries a one-line mark (selection/criteria.json)
_sel = json.loads((ROOT / "selection" / "criteria.json").read_text())["audit"]["cards"]
for _e in data["events"]:
    if _sel.get(_e["id"], {}).get("mark"):
        _e["selection_mark"] = _sel[_e["id"]]["mark"]
_fs = json.loads((ROOT / "forecasts" / "scorecard.json").read_text()) if (ROOT / "forecasts" / "scorecard.json").exists() else {}
data["aids"]["forecast_score"] = {k: _fs.get(k) for k in ("settled", "brier", "yardstick_nothing_happens", "next_deadline")}
# how many cards those scored questions come from (a card has a resolved and a worsened question; the headline counts forecast 1 of each deadline)
data["aids"]["forecast_score"]["cards_settled"] = len({r["card"] for r in _fs.get("rows", []) if r.get("outcome") is not None and r.get("first_for_deadline")})
# each scored card's own score, for its opened card: the same arithmetic as the headline (and as settled_cards on the odds page), per card
_by = {}
for _r in _fs.get("rows", []):
    if _r.get("outcome") is not None and _r.get("first_for_deadline"):
        _by.setdefault(_r["card"], []).append(_r)
data["aids"]["forecast_score"]["cards"] = {c: {"afmx": round(sum(r["brier"] for r in rs) / len(rs), 4), "nothing_happens": round(sum(float(r["outcome"]) for r in rs) / len(rs), 4), "questions": len(rs)} for c, rs in sorted(_by.items())}
# short questions on official releases, scored in public (questions/scorecard.json, written by scripts/questions.py)
_qs = json.loads((ROOT / "questions" / "scorecard.json").read_text()) if (ROOT / "questions" / "scorecard.json").exists() else {}
data["aids"]["question_score"] = {k: _qs.get(k) for k in ("settled", "releases_settled", "brier", "always_50pct", "no_change")}
# card -> sector links with an evidence level, and a per-sector score. Reading aid, see sensitivity/README.md
def _j(name, default):
    p = ROOT / "sensitivity" / name
    return json.loads(p.read_text()) if p.exists() else default
sens = _j("sectors.json", {"table": {}, "factors": {}, "cases": {}})
mapping = _j("mapping.json", {"cards": {}, "score": {"points": {}, "top_groups": 5, "version": 0}})
case_names = {c["id"]: c for c in _j("cases.json", {"cases": []})["cases"]}
aids = data["aids"]
# what each state was followed by: hindsight from research/v4 (rule v3 on long series, test period only). Reading aid.
_rp = ROOT / "research" / "v4" / "results.json"
_ofr = ROOT / "research" / "ofr" / "results.json"
if V4 and _ofr.exists():
    # rule v4: published v4 states from the first scored day (research/ofr, checked against v3 before adoption)
    _oj = json.loads(_ofr.read_text())
    _o, _o20 = _oj["page"], _oj.get("since_2020")
    aids["state_ranges"] = {"first": _o["first"], "last": _o["last"], "horizon_trading_days": 63, "fall_pct": 10, "source": "research/ofr",
                            "states": [{"state": b["state"], "days": b["days"], "share": b["share_O1"], "worst5": b["fall63_5th_percentile"]}
                                       for b in _o["states"]],
                            # the same table from 2020 on, shown beside the long one: the long one is mostly 2008
                            "recent": {"first": _o20["first"], "last": _o20["last"],
                                       "states": [{"state": b["state"], "days": b["days"], "share": b["share_O1"]} for b in _o20["states"]]}
                            if _o20 else None}
    aids["state_durations"] = {"since": int(_o["first"][:4]) + (_o["first"][5:7] == "12"), "states": [{"state": b["state"], "spells": b["spells"], "median": b["median_spell_trading_days"],
                                                                         "upper_quartile": None, "moved_up_share": None} for b in _o["states"]]}
elif _rp.exists():
    _t = json.loads(_rp.read_text())["test"]
    aids["state_ranges"] = {"first": _t["first"], "last": _t["last"], "horizon_trading_days": 63, "fall_pct": 10,
                            "states": [{"state": b["state"], "days": b["days"], "share": b["share_O1"], "worst5": b["fall63_5th_percentile"]}
                                       for b in _t["states"]["v3_long"]["by_state"]]}
# how long each state has lasted: hindsight from research/v4 round 5 (rule v3 from 1990). Reading aid.
_r5 = ROOT / "research" / "v4" / "results5.json"
if _r5.exists() and not V4:
    _d = json.loads(_r5.read_text())["part_D_state_durations_since_1990"]
    aids["state_durations"] = {"since": 1990, "states": [{"state": k, "spells": v["spells"], "median": v["median_trading_days"],
                                                          "upper_quartile": v["upper_quartile"], "moved_up_share": v["share_ended_by_moving_up"]}
                                                         for k, v in _d.items()]}
# what followed past days at each ten-point band of the score (research/v4/score_bins.json). Reading aid.
_bn = ROOT / "research" / "v4" / "score_bins.json"
if _bn.exists() and not V4:  # ten-point bands are a v3 reading; v4 shows coarse states only
    _b = json.loads(_bn.read_text())
    _long = {x["from"]: x for x in _b["since_1990"]["bands"]}
    aids["score_bands"] = {"first": _b["since_2007"]["first"], "last": _b["since_2007"]["last"], "long_first": _b["since_1990"]["first"],
                           "bands": [{"from": x["from"], "to": x["to"], "days": x["days"], "share": x["share_fall10"], "worst5": x["p5_deepest"],
                                      "thin": x["thin"], "mix": x.get("mix_lt5_5to10_10to20_ge20"), "days_to_fall": x.get("median_days_to_fall10"), "long_share": _long.get(x["from"], {}).get("share_fall10")}
                                     for x in _b["since_2007"]["bands"]]}
# what followed past days at each step of each input, read alone (research/v4/component_stats.json). Reading aid.
_cs = ROOT / "research" / "v4" / "component_stats.json"
if _cs.exists() and not V4:
    _c = json.loads(_cs.read_text())
    aids["component_stats"] = {"last": _c["last"], "all": _c["share_fall10_all_days"], "c": {
        k: {"first": v["first"], "steps": [[x["share_of_days"], None if x["thin"] else x["share_fall10"], x["days"]] for x in v["steps"]]}
        for k, v in _c["components"].items()}}
# Market breadth (shadow/breadth.csv) is recorded every day but not shown: it rests on 200-day averages, and the
# standing rule keeps the 200-day trend off public pages. shadow/README.md says how the record will be judged.
POINTS, TOPN = mapping["score"]["points"], mapping["score"]["top_groups"]
links = {}
for e in data["events"]:
    cid, out_l = e["id"], {}
    m = mapping["cards"].get(cid, {})
    judged = aids.get("sectors", {}).get(cid, {})
    for s_id in aids.get("sector_names", {}):
        best = None
        for f in m.get("factors", []):
            v = sens["table"].get(f, {}).get(s_id)
            if v and v["evidence"] != "weak" and (best is None or abs(v["t"]) > abs(best["t"])):
                best = {"level": v["evidence"], "direction": v["direction"], "factor": f, "mean_excess_pct": v["mean_excess_pct"],
                        "t": v["t"], "n": v["n"], "since": sens["factors"][f]["first_day"][:4]}
        if best is None:
            for c in m.get("cases", []):
                cv = sens.get("cases", {}).get(c)
                if cv and cv["sectors"][s_id]["direction"] != "flat":
                    best = {"level": "case", "direction": cv["sectors"][s_id]["direction"], "case": c, "excess_pct": cv["sectors"][s_id]["excess_pct"],
                            "start": cv["start"], "end": cv["end"], "case_en": case_names[c]["en"], "case_ko": case_names[c]["ko"]}
        if s_id in m.get("about", []):
            best = (best or {}) | {"level": "direct", "direction": (best or {}).get("direction", "lagged")}
        elif best is None and s_id in judged.get("direct", []):
            best = {"level": "unconfirmed", "direction": "lagged"}
        if best:
            out_l[s_id] = best
    links[cid] = out_l
live = [e for e in data["events"] if e["status"] != "resolved"]
scores = {}
for s_id in aids.get("sector_names", {}):
    groups, cards = {}, 0
    for e in live:
        l = links[e["id"]].get(s_id)
        # score method 3: a card about the sector's companies does not count where the measured shock says the sector
        # did better than the market on such days (sensitivity/mapping.json changelog, 2026-11-29)
        if l and l["level"] == "direct" and l.get("factor") and l["direction"] == "led":
            l["lm"] = 1
        if l and not l.get("lm") and (l["direction"] == "lagged" or l["level"] == "direct"):
            lev = l["level"]; cards += 1
        elif not l and aids.get("sectors", {}).get(e["id"], {}).get("market_wide"):
            lev = "market_wide"
        else:
            continue
        g = mapping["cards"].get(e["id"], {}).get("group", e["id"])
        if g not in groups or POINTS[lev] > POINTS[groups[g][0]]:
            groups[g] = (lev, e["id"])
    ranked = sorted(groups.values(), key=lambda v: (-POINTS[v[0]], v[0] != "direct"))[:TOPN]
    top = [v[0] for v in ranked]
    pts = sum(POINTS[v] for v in top)
    sc = round(100 * pts / (3 * TOPN))
    bands = mapping["score"]["bands"]
    scores[s_id] = {"score": sc, "band": "high" if sc >= bands["high_from"] else "moderate" if sc >= bands["moderate_from"] else "low",
                    "reasons": [c for lev, c in ranked if lev != "market_wide"][:2], "points": pts, "max_points": 3 * TOPN, "open_cards": cards,
                    "groups": len(groups), "counted": {k: top.count(k) for k in POINTS if top.count(k)}}
aids["links"], aids["sector_scores"], aids["score_points"] = links, scores, POINTS
aids["score_version"], aids["mapping_version"] = mapping["score"]["version"], mapping.get("version")
aids["card_factors"] = {k: v.get("factors", []) for k, v in mapping["cards"].items()}
aids["sensitivity_generated"] = sens.get("meta", {}).get("generated_at_utc")
# past waves after similar shocks: reading aid, see waves/README.md
def _waves():
    import datetime as _dt
    wp, ep = ROOT / "waves" / "waves.json", ROOT / "waves" / "episodes.json"
    if not (wp.exists() and ep.exists()):
        return {}
    W, E = json.loads(wp.read_text()), json.loads(ep.read_text())
    names = {x["id"]: x for x in E["episodes"]}
    S, rule_eps, out = W["oil_rule_summary"], W["oil_rule_episodes"], {}
    past = [x for x in rule_eps if not x["current"]]
    cur = next((x for x in rule_eps if x["current"]), None)
    gap = lambda a, b: abs((_dt.date.fromisoformat(a) - _dt.date.fromisoformat(b)).days)
    for cid, ids in W["cards"].items():
        eps = [W["named"][i] | {"id": i} for i in ids if i in W["named"]]
        if not eps:
            continue
        if eps[0]["kind"] == "oil" and past:
            sx, n = S["sector_excess_at"], len(past)
            series = []
            if cur:
                series.append({"k": "now", "y": cur["day_0"][:4], "now": True, "p": cur["oil_path"]})
            for k, e in zip("ab", eps):
                r = min(past, key=lambda x: gap(x["day_0"], e["start"]))
                series.append({"k": k, "y": e["start"][:4], "en": names[e["id"]]["en"], "ko": names[e["id"]]["ko"], "p": r["oil_path"]})
            out[cid] = {"kind": "oil", "n": n, "series": series, "x0": 0,
                        "fall_med": S["market_largest_fall_pct"]["median"], "fall_min": S["market_largest_fall_pct"]["min"],
                        "fall_base": S["any_day_since_1990"]["market_largest_fall_pct"]["median"],
                        "hl": int(S["oil_half_life_days"]["median"]), "hl_min": int(S["oil_half_life_days"]["min"]),
                        "hl_max": int(S["oil_half_life_days"]["max"]),
                        "still": S["oil_still_above_pre_shock_at"]["252"], "oil_first": S["oil_peak_before_market_low"],
                        "util_led": n - sx["utilities"]["21"]["negative"], "stap_led": n - sx["consumer_staples"]["21"]["negative"],
                        "disc_lag": sx["consumer_discretionary"]["21"]["negative"],
                        "cur": cur and {"fall": cur.get("equity", {}).get("market", {}).get("largest_fall_pct"),
                                        "half": cur["half_life_days"], "now": cur["latest_rise_pct"], "day": cur["latest_day"]},
                        "last_equity": W["meta"]["last_equity_day"], "last_brent": W["meta"]["last_brent_day"]}
        elif eps[0]["kind"] == "tariff" and len(eps) >= 2:
            out[cid] = {"kind": "tariff", "x0": 1,
                        "series": [{"k": k, "y": e["start"][:4], "en": names[e["id"]]["en"], "ko": names[e["id"]]["ko"],
                                    "p": e["paths"]["market"][:126]} for k, e in zip("ab", eps)],
                        "eps": [{"y": e["start"][:4], "fall": e["market"]["largest_fall_pct"], "day": e["market"]["largest_fall_day"],
                                 "rec": e["market"]["days_to_recover_half"], "end": e["market"]["at"]["126"],
                                 "mat": e["sectors"]["materials"]["at"]["126"], "fin": e["sectors"]["financials"]["at"]["126"]}
                                for e in eps[:2]]}
    return out
aids["waves"] = _waves()
# past cases set beside a card (waves/episodes.json) and the market price check (market/README.md). Reading aids.
def _past():
    import datetime as _dt
    wp, ep = ROOT / "waves" / "waves.json", ROOT / "waves" / "episodes.json"
    if not (wp.exists() and ep.exists()):
        return {}
    W, E = json.loads(wp.read_text()), json.loads(ep.read_text())
    names, out = {x["id"]: x for x in E["episodes"]}, {"cards": {}, "none": E.get("no_past_case", {})}
    out["base_fall"] = W["oil_rule_summary"]["any_day_since_1990"]["market_largest_fall_pct"]["median"]
    for cid, ids in E["cards"].items():
        rows = []
        for i in ids:
            n, m = names[i], W["named"].get(i, {}).get("market")
            if not m:
                continue
            r = {"en": n["en"], "ko": n["ko"], "start": n["start"], "src": n["source"], "fall": m["largest_fall_pct"],
                 "day": m["largest_fall_day"], "rec": m["days_to_recover_half"], "end6": m["at"].get("126")}
            if n.get("end"):
                r["end"] = n["end"]
                r["days"] = n.get("lasted_days") or (_dt.date.fromisoformat(n["end"]) - _dt.date.fromisoformat(n["start"])).days  # the source's own count where it gives one
            rows.append(r)
        if rows:
            out["cards"][cid] = rows
    return out
aids["past"] = _past()
# official release dates read from the agencies' calendars (calendar/official.json) join the hand-written ones
_oc = ROOT / "calendar" / "official.json"
# the page needs only these fields; decides and source are for scripts/theme_rule.py
aids["dates"] = [{k: d[k] for k in ("event", "date", "en", "ko")} for d in aids.get("dates", [])]
if _oc.exists():
    _seen = {(d["event"], d["date"]) for d in aids.get("dates", [])}
    aids["dates"] = aids.get("dates", []) + [{k: d[k] for k in ("event", "date", "en", "ko")} for d in json.loads(_oc.read_text())["items"]
                                             if (d["event"], d["date"]) not in _seen]
# how old a check may get before the home page says so (checks/cards.json, scripts/card_age.py)
_ck = json.loads((ROOT / "checks" / "cards.json").read_text())
aids["check_days"] = {"cards": _ck["max_days"], "theme": _ck["theme_max_days"]}
if aids.get("theme", {}).get("main"):
    aids["theme"] = {k: v for k, v in aids["theme"].items() if k not in ("note", "log")}
    aids["theme"]["reviewed"] = max(aids["theme"].get("since", ""), (_ck.get("theme") or "")[:10])
_mk = ROOT / "market" / "check.json"
if _mk.exists():
    _m = json.loads(_mk.read_text())
    aids["market"] = {"as_of": _m["meta"]["generated_at_utc"][:10], "at": _m["meta"]["generated_at_utc"][11:16], "cards": {
        k: {"verdict": v["verdict"], "none": v.get("none"),
            "readings": [{x: r[x] for x in ("en", "ko", "unit", "value", "as_of", "percentile_5y", "steps", "shows", "rule") if x in r}
                         for r in v["readings"] if "shows" in r]} for k, v in _m["cards"].items()}}
# patterns that passed the scoring rule fixed in advance: reading aid, see patterns/README.md
def _newer_now(stored, path):
    """The overlap pattern's present state: patterns/now.json (scripts/patterns_now.py, refreshed on weekdays) when it
    is for a later day than the block patterns.py stored, else that block."""
    if path.exists():
        n = json.loads(path.read_text())
        if n.get("as_of", "") > stored["as_of"] and isinstance(n.get("active"), list):
            return n
    return stored


def _patterns():
    d = ROOT / "patterns"
    if not all((d / f).exists() for f in ("patterns.json", "criteria.json", "judgment.json")):
        return {}
    S2 = json.loads((d / "second_look.json").read_text()) if (d / "second_look.json").exists() else {}
    P, J = json.loads((d / "patterns.json").read_text()), json.loads((d / "judgment.json").read_text())["scores"]
    out = {"as_of_equity": P["meta"]["last_equity_day"], "scorecard": {}, "shown": {}}
    for k, j in J.items():
        e = P[k]["headline"]["evidence_score"]
        total = e + j["usefulness"] + j["fit"] + j["upkeep"]
        out["scorecard"][k] = {"evidence": e, "usefulness": j["usefulness"], "fit": j["fit"], "upkeep": j["upkeep"],
                               "total": total, "shown": e >= 3 and total >= 14}  # pass rule in patterns/criteria.json
    if out["scorecard"].get("overlap", {}).get("shown"):
        o = P["overlap"]
        n = _newer_now(o["now"], d / "now.json")
        out["shown"]["overlap"] = {"now": {"as_of": n["as_of"], "active": n["active"]},
                                   "falls": [o["none_active"]["largest_fall_63_median"], o["one_active"]["largest_fall_63_median"],
                                             o["two_or_more_active"]["largest_fall_63_median"]],
                                   "stretches": o["two_or_more_separate_stretches"]}
        if "overlap_2" in S2:  # robustness variants, see patterns/criteria2.json
            v2 = S2["overlap_2"]
            rs = [v2[k]["ratio_two_or_more_over_one"] for k in ("top_10pct", "every_5th_day")] + [x["ratio_two_or_more_over_one"] for x in v2["leave_one_out"].values()]
            out["shown"]["overlap"]["more"] = [min(rs), max(rs)]
    if out["scorecard"].get("aftershocks", {}).get("shown"):
        a = P["aftershocks"]
        out["shown"]["aftershocks"] = {"n": a["with_full_window"], "ratios": [a["headline"]["value"], a["ratio_to_background"]["22-63"],
                                                                               a["ratio_to_background"]["64-126"]],
                                       "again": a["another_3pct_fall_within_21_days"]}
        if "aftershocks_2" in S2 and "aftershocks_nikkei" in S2:  # untouched period and another market
            out["shown"]["aftershocks"]["more"] = {"pre": S2["aftershocks_2"]["headline"]["value"], "pre_n": S2["aftershocks_2"]["with_full_window"],
                                                   "nk": S2["aftershocks_nikkei"]["headline"]["value"], "nk_n": S2["aftershocks_nikkei"]["with_full_window"]}
    return out
aids["patterns"] = _patterns()
sc_path = ROOT / "sector_scores" / "scorecard.json"
aids["scorecard"] = json.loads(sc_path.read_text()) if sc_path.exists() else None
# risk map (coverage/g20.json): which region and route each open card sits in, and what was read where there is no card.
# The grid's marks go in data.json; the notes and the member list are fetched when a cell is opened (tabs/map.<lang>.json).
MAP_COLS = ("US", "EU", "CN", "JP", "AP", "AM", "XX")
# aids/map_regions.json says which region each market code belongs to; scripts/world_map.js draws the map from the same file
_regions = json.loads((ROOT / "aids" / "map_regions.json").read_text(encoding="utf-8"))
_REG = {m: g for g, ms in _regions.items() if g in MAP_COLS for m in ms if m != g}
_map_col = lambda m: m if m in MAP_COLS else _REG.get(m, "XX")
_cp, _cov = ROOT / "coverage" / "g20.json", None
if _cp.exists():
    _cov = json.loads(_cp.read_text(encoding="utf-8"))
    _rank, _mk = ("rule", "calm", "unread", "watch"), {}
    for _x in _cov["cells"]:
        _k = _x["category"] + "|" + _map_col(_x["market"])
        _mk[_k] = max(_mk.get(_k, "rule"), _x["kind"], key=_rank.index)
    for _x in _cov.get("rules", []):
        for _g in _x["regions"]:
            _mk.setdefault(_x["category"] + "|" + _g, "rule")
    # only the codes that cards or the G20 reading use go to the page, so the first download stays small
    _used = {m for e in data["events"] for m in e["markets"]} | {m["member"] for m in _cov["members"]}
    aids["map"] = {"g": {m: _map_col(m) for m in sorted(_used) if m not in MAP_COLS}, "k": _mk, "checked": _cov.get("checked_on")}

# residual risk index (residual/preregistration.json): a sum of AFMX's own judgment, shown with its limits
_rp = ROOT / "residual" / "index.json"
if _rp.exists():
    _r = json.loads(_rp.read_text())
    aids["residual"] = {**{k: _r["latest"][k] for k in ("date", "index", "open_cards", "equal_reach")}, "max": _r["max_if_all_worsened"],
                        "cards": [[c["card"], c["share"]] for c in _r["cards"][:5]], "history": [[h["date"], h["index"]] for h in _r["history"]]}
    if "v2" in _r:  # version 2 (residual/preregistration2.json): shared causes counted once; shown next to version 1
        aids["residual"]["v2"] = {"index": _r["v2"]["latest"]["index"], "causes": _r["v2"]["latest"]["causes"],
                                  "dropped": sum(g["cards"] - 1 for g in _r["v2"]["groups"])}
# Page weight: the page file carries only what the page shows. Everything dropped here stays in the source files
# (events/*.json and hindsight/cases.json), which are the record; docs/data.json is a copy for the screen.
for _e in data["events"]:
    for _k in ("superseded_sources", "conditions_as_first_written", "_path", "schema", "note", "first_recorded"):
        _e.pop(_k, None)
    for _k in ("numeric_criteria", "counter_view", "condition_reading_notes"):
        if isinstance(_e.get(_k), dict):
            _e[_k].pop("note", None)
for _k in ("withdrawn", "source_rule", "note"):
    data["hindsight"].pop(_k, None)
# Page weight, second step (2026-11-28): the first screen carries only what a closed card and the lighter tabs show.
#   docs/data.json             every tab's numbers and one summary per card (what a closed row shows)
#   docs/ko.json               Korean summary per card, fetched only in Korean
#   docs/cards/<id>.json       the rest of a card, fetched when the reader opens it (and <id>.ko.json in Korean)
#   docs/tabs/past.<lang>.json    hindsight cases, fetched with the Past tab
#   docs/tabs/method.<lang>.json  glossary and change log, fetched with the Method tab
# Nothing is dropped: full() below puts the pieces back together, and scripts that need a whole card read it from there.
import hashlib, shutil
DOCS = ROOT / "docs"
CHECKS = json.loads((ROOT / "checks" / "cards.json").read_text())
SUMMARY = ("id", "title", "category", "markets", "event_started", "status", "forecasts", "selection_mark", "relief_headlines_that_do_not_resolve_it")
KO_SUMMARY = ("title", "relief", "resolved")


def first_sentence(text, cap=240):
    """The opening sentence of a history note, cut at a word near cap characters (the full note is on the card)."""
    m = re.search(r"\.\s+(?=[A-Z])", text[40:])
    t = text[:40 + m.start() + 1] if m else text
    return t if len(t) <= cap else t[:cap].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def mail_changes(history):
    """What a member following a card would have been emailed about (scripts/build_site.py chg, home ticker box)."""
    # what a member following this card would have been emailed about (home ticker box, "emails you would have had"):
    # a change of status, or a measure whose state changed. The first line is the starting point; notes that change
    # neither stay quiet. [date, status before, status after, measure index or -1, state before, state after, source]
    chg = []
    for b, h in zip(history, history[1:]):
        c = h.get("criteria_change") or {}
        # a first reading that only confirms nothing happened yet (no figure -> not met) is not news
        moved = (isinstance(c.get("item"), int) and c.get("from") != c.get("to")
                 and not (c.get("from") == "not_measurable_yet" and c.get("to") in ("not_met", "not_reached")))
        if b.get("status") != h.get("status") or moved:
            chg.append([h["date"], b.get("status", ""), h.get("status", ""), c["item"] if moved else -1,
                        c.get("from", "") if moved else "", c.get("to", "") if moved else "",
                        c.get("doc") or (h.get("sources") or [""])[0]])
    # a new fact with its own source (a central bank decision, a filing, a statistics release) is news even when no
    # condition moves: one email per card and day, [date, status, status, -2, "", "", source, the note's first sentence].
    # A day that already has a change above keeps that one; a line that only renames the card is housekeeping.
    done = {c[0] for c in chg}
    for h in history[1:]:
        src = [u for u in (h.get("sources") or []) if isinstance(u, str) and u.startswith("https://")]
        if not src or h["date"] in done or (h.get("note") or "").startswith("Title was"):
            continue
        done.add(h["date"])
        chg.append([h["date"], h.get("status", ""), h.get("status", ""), -2, "", "", src[0], first_sentence(h.get("note") or "")])
    chg.sort(key=lambda c: c[0])
    return chg


def split(data):
    """Returns {relative path: object} for every file the page reads."""
    files, aids, ko = {}, dict(data["aids"]), data["ko"]
    A = {k: aids.get(k) or {} for k in ("links", "waves", "exposure", "card_factors")}
    market, past = aids.get("market") or {}, aids.get("past") or {}
    events = []
    for e in data["events"]:
        cid = e["id"]
        its = [x for x in (e.get("numeric_criteria") or {}).get("items", []) if x["side"] == "resolved"]
        rc = e["resolution_conditions"]
        s = {k: e[k] for k in SUMMARY if k in e}
        s["last_date"] = e["history"][-1]["date"]
        # the date the card reached its present status: the first history line of the run that ends in it (later notes keep last_date moving)
        if e["status"] != "open":
            for h in reversed(e["history"]):
                if h.get("status") not in (None, e["status"]):
                    break
                if h.get("status") == e["status"]:
                    s["status_since"] = h["date"]
        # last check, including checks that recorded nothing (checks/cards.json, scripts/card_age.py)
        s["checked"] = max(s["last_date"], (CHECKS.get("cards") or {}).get(cid, "")[:10])
        s["resolution_conditions"] = {k: v for k, v in rc.items() if k != "worsened_when_any"}
        s["nres"] = [sum(x["state"] == "met" for x in its), len(its)]
        chg = mail_changes(e["history"])
        if chg:
            s["chg"] = chg
        events.append(s)
        det = {k: v for k, v in e.items() if k not in SUMMARY and k != "resolution_conditions"}
        det["worsened_when_any"] = rc.get("worsened_when_any", [])
        ca = {k: A[k][cid] for k in A if cid in A[k]}
        if cid in market.get("cards", {}):
            ca["market"] = market["cards"][cid]
        if cid in past.get("cards", {}):
            ca["past"] = past["cards"][cid]
        if cid in past.get("none", {}):
            ca["past_none"] = past["none"][cid]
        files[f"cards/{cid}.json"] = {"event": det, "aids": ca}
        if cid in ko:
            files[f"cards/{cid}.ko.json"] = ko[cid]
    # the sector tab shows, for each sector's main reasons, what the link to that card rests on
    aids["why"] = {s_id: {c: {k: v for k, v in A["links"][c][s_id].items() if k != "t"} for c in sc["reasons"] if s_id in A["links"].get(c, {})}
                   for s_id, sc in (aids.get("sector_scores") or {}).items()}
    # one confirmed fact per sector and card where the card's own sources name the sector (aids/reading.json sector_facts)
    _ev = {e["id"]: e for e in data["events"]}
    for s_id, cards in (aids.pop("sector_facts", None) or {}).items():
        if s_id == "note":
            continue
        for c, f in cards.items():
            src = _ev[c]["sourced_facts"][f["fact"]]  # fails loudly if the card's fact list no longer has it
            for lang in ("en", "ko"):
                if _undated(f[lang]):
                    raise SystemExit(f"aids/reading.json sector_facts {s_id}/{c} ({lang}): {_undated(f[lang])}. The page stays up past New Year, so give the year")
            if c in aids["why"].get(s_id, {}):
                aids["why"][s_id][c]["fact"] = {"en": f["en"], "ko": f["ko"], "url": src["url"]}
    aids["links"] = {c: {s: {k: l[k] for k in ("level", "direction", "lm") if k in l} for s, l in v.items()} for c, v in A["links"].items()}
    aids["waves"] = {c: {k: v for k, v in w.items() if k != "series"} for c, w in A["waves"].items()}
    aids["exposure"], aids["card_factors"] = {}, {}
    if market:
        aids["market"] = {**market, "cards": {c: {"verdict": v["verdict"]} | ({"top": next(r for r in v["readings"] if r["shows"]), "k": [sum(bool(r["shows"]) for r in v["readings"]), len(v["readings"])]}
                                                                                  if v["verdict"] == "shows" else {})
                                              for c, v in market["cards"].items()}}
    if past:
        aids["past"] = {"base_fall": past.get("base_fall")}
    one = lambda x, lang: {k: v for k, v in x.items() if k not in ("en", "ko")} | {(lang if lang in x else "en"): x.get(lang, x.get("en"))}
    for lang in ("en", "ko"):
        files[f"tabs/past.{lang}.json"] = {"cases": [one(c, lang) for c in data["hindsight"].get("cases", [])]}
        files[f"tabs/method.{lang}.json"] = {"glossary": {k: one(g, lang) for k, g in (aids.get("glossary") or {}).items()},
                                             "history": [one(h, lang) for h in aids.get("history") or []]}
        if _cov:
            nm = {m["member"]: m["name"][lang] for m in _cov["members"]}
            files[f"tabs/map.{lang}.json"] = {
                "notes": [{"c": x["category"], "g": _map_col(x["market"]), "k": x["kind"], "n": nm.get(x["market"], ""), "t": x[lang], "u": x["url"]} for x in _cov["cells"]]
                         + [{"c": x["category"], "g": g, "k": "rule", "n": "", "t": x[lang], "u": x["url"]} for x in _cov.get("rules", []) for g in x["regions"]],
                "members": [{"m": m["member"], "n": m["name"][lang], "o": m["outcome"], "r": m["read"][lang]} for m in _cov["members"]]}
    _wp = ROOT / "aids" / "world_map.json"
    if _wp.exists():  # the world outline for the risk map (scripts/world_map.js), one file for both languages
        files["tabs/world.json"] = json.loads(_wp.read_text(encoding="utf-8"))
    # the ticker box on the home page: which cards name a ticker (aids/reading.json exposure) and each company's name,
    # sector and SEC industry (aids/tickers.json, written by scripts/ticker_sectors.py). Fetched when the box is first used.
    # A fifth entry, "c" (by company) or "i" (by industry), marks a sector AFMX chose (aids/industry_sectors.json).
    _tp = ROOT / "aids" / "tickers.json"
    _tk = json.loads(_tp.read_text(encoding="utf-8")) if _tp.exists() else {"companies": {}}
    _x = {}
    for c, ts in A["exposure"].items():
        for tk in ts:
            _x.setdefault(tk, []).append(c)
    # ordinary shares only: a ticker with a longer suffix (JPM-PC, a preferred; -WT, a warrant) stays out unless a card names it
    _plain = lambda k: bool(re.fullmatch(r"[A-Z]+(-[A-Z])?", k)) or k in _x
    # "y": foreign companies tied to their head-office country's cards (aids/ticker_countries.json, scripts/ticker_countries.py):
    # [country as the SEC writes it, [card ids]]. Kept apart from "x" so the page can say why the card is there.
    _cp = ROOT / "aids" / "ticker_countries.json"
    # "f": every ticker of a foreign private issuer (latest periodic report a 20-F or 40-F), with or without a country card,
    # so the whole-US-market fold is kept for US companies only
    _cd = json.loads(_cp.read_text(encoding="utf-8")) if _cp.exists() else {"links": {}, "companies": {}}
    _y = {k: [v["country"], v["cards"]] for k, v in _cd["links"].items()}
    _f = sorted(k for k, v in _cd["companies"].items() if v.get("foreign"))
    # "z": index funds that no card names (aids/index_funds.json): [name, the fund whose cards they are shown]
    _zp = ROOT / "aids" / "index_funds.json"
    _z = {k: [v["name"], v["as"]] for k, v in (json.loads(_zp.read_text(encoding="utf-8"))["funds"] if _zp.exists() else {}).items() if v["as"] in _x and k not in _x}
    files["tabs/tickers.json"] = {"asof": _tk.get("read_on"), "x": _x, "y": _y, "z": _z, "f": _f, "c": {k: [v["name"], v["sector"] or (v.get("afmx") or {}).get("sector") or "", v["sic_name"], (_tk.get("french_names") or {}).get(v["ind"], v["ind"] or "")]
                                         + ([v["afmx"]["by"][0]] if v.get("afmx") else []) for k, v in _tk["companies"].items() if _plain(k)},
                                   "top": 500}
    # which cards belong to a saved ticker (docs/my.js): named on the card, by head-office country, or through the fund that holds much the same stocks
    files["tabs/named.json"] = {"x": _x, "y": {k: v[1] for k, v in _y.items()}, "z": {k: v[1] for k, v in _z.items()}}
    aids.pop("glossary", None); aids.pop("history", None)
    files["ko.json"] = {c: {k: v[k] for k in KO_SUMMARY if k in v} for c, v in ko.items()}
    core = {k: v for k, v in data.items() if k not in ("ko", "hindsight", "events", "aids")} | {"events": events, "aids": aids}
    files["data.json"] = core
    return files


def dump(obj):
    return json.dumps(obj, indent=0, ensure_ascii=False) + "\n"  # no indent: keeps one value per line for diffs, smaller file


def full(docs=DOCS):
    """Puts the split files back together: the whole of what the page can show, in the shape the page file had before the split."""
    rd = lambda f: json.loads((docs / f).read_text(encoding="utf-8"))
    D = rd("data.json"); D.pop("v", None)
    A, D["ko"] = D["aids"], {}
    A["market"] = A.get("market") or {"cards": {}}
    A["past"] = (A.get("past") or {}) | {"cards": {}, "none": {}}
    for e in D["events"]:
        cid = e["id"]; c = rd(f"cards/{cid}.json")
        e.update(c["event"]); e["resolution_conditions"]["worsened_when_any"] = e.pop("worsened_when_any")
        for k, v in c["aids"].items():
            if k == "market": A["market"]["cards"][cid] = v
            elif k == "past": A["past"]["cards"][cid] = v
            elif k == "past_none": A["past"]["none"][cid] = v
            else: A[k][cid] = v
        if (docs / f"cards/{cid}.ko.json").exists():
            D["ko"][cid] = rd(f"cards/{cid}.ko.json")
    P, M = {l: rd(f"tabs/past.{l}.json") for l in ("en", "ko")}, {l: rd(f"tabs/method.{l}.json") for l in ("en", "ko")}
    D["hindsight"] = {"cases": [a | b for a, b in zip(P["en"]["cases"], P["ko"]["cases"])]}
    A["glossary"] = {k: g | M["ko"]["glossary"][k] for k, g in M["en"]["glossary"].items()}
    A["history"] = [a | b for a, b in zip(M["en"]["history"], M["ko"]["history"])]
    return D


def strings_version():
    """A short mark of the two screen-text files and of my.js; the page asks for them by this mark so an old copy is never paired with a new page."""
    return hashlib.sha256(b"".join((DOCS / f).read_bytes() for f in ("t.en.js", "t.ko.js", "my.js"))).hexdigest()[:8]


def stamp_strings(check=False):
    page = DOCS / "index.html"; src = page.read_text(encoding="utf-8")
    # matches "const T={},TV=..." too; an unmatched pattern left the mark empty and the cache check silently off
    new, n = re.subn(r'\bTV="[0-9a-f]*"', f'TV="{strings_version()}"', src, count=1)
    if n != 1:
        raise SystemExit('docs/index.html: no TV="..." mark found for the screen text files')
    if check:
        if new != src:
            raise SystemExit("docs/t.en.js, docs/t.ko.js or docs/my.js changed: run python3 scripts/build_site.py so the page asks for the new copy")
        return
    if new != src:
        page.write_text(new, encoding="utf-8")


_MON = (r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?"
        r"|Dec(?:ember)?|Q[1-4]|(?:first|second|third|fourth) quarter|(?:first|second) half)\b")
_REL = (r"작년|지난해|올해|금년|내년|이듬해|연말|연초|연내|지난달|이번 ?달|다음 ?달|지난 ?분기|이번 ?분기|"
        r"(?i:this year|last year|next year|year'?s end|year[- ]end|end of the year|last month|this month|next month|"
        r"last quarter|this quarter|next quarter)")
_YEAR = r"\b(?:19|20)\d\d\b"


def _undated(text):
    """What makes a dated fact read wrong once the year turns: a word for 'this/last year (month, quarter)', or a month,
    quarter or half with no year. English: a year within 25 characters after it, or just before it ('2026 Q3'); Korean:
    'YYYY년' right before 'M월', 'M~M월', 'N분기', '상반기' or '하반기'. '' if none."""
    m = re.search(_REL, text)
    if m:
        return f"'{m.group(0)}' depends on the year it is read in"
    for m in re.finditer(_MON, text):
        if not re.search(_YEAR, text[m.end():m.end() + 25]) and not re.search(_YEAR + r"\s*$", text[max(0, m.start() - 6):m.start()]):
            return f"'{text[m.start():m.end() + 12]}' has no year"
    for m in re.finditer(r"(?:(\d{4})년 ?)?(?:(?:\d{1,2}~)?\d{1,2}월|[1-4]분기|상반기|하반기)", text):
        if not m.group(1):
            return f"'{m.group(0)}' has no year"
    return ""


def selftest():
    assert _undated("Fed Governor Barr, Nov 16, 2026: before the end of 2026.") == ""
    assert _undated("China, January to October 2026: down 21.6%.") == "" and _undated("on Sep 30, 2026, up from 1.8% at the end of 2025.") == ""
    assert _undated("연준(2026년 11월 16일): 2026년 말 전에") == "" and _undated("중국 2026년 1~10월 투자") == "" and _undated("3개월 뒤") == ""
    assert "no year" in _undated("Fed Governor Barr, Nov 16: the debt") and "no year" in _undated("China, January to October: down")
    assert "no year" in _undated("연준 바 이사(11월 16일)") and "no year" in _undated("중국 1~10월 투자") and "no year" in _undated("9월 30일 기준")
    assert "depends on the year" in _undated("작년 말 1.8%에서") and "depends on the year" in _undated("before year's end.")
    for x in ("지난해 말 1.8%에서", "지난달 발표", "연내 발표", "last month's data", "by year end", "Year-end debt"):
        assert "depends on the year" in _undated(x), x
    for x in ("3분기 실적", "상반기 투자", "Q3 results", "third quarter results", "the first half of"):
        assert "no year" in _undated(x), x
    for x in ("2026년 3분기 실적", "2026년 상반기", "Q3 2026 results", "2026 Q3 results", "third quarter of 2026", "Decline of 3%", "Marches on"):
        assert _undated(x) == "", (x, _undated(x))
    bad = [(s_id, c, lang, _undated(f[lang])) for s_id, cards in json.loads((ROOT / "aids" / "reading.json").read_text())["sector_facts"].items()
           if s_id != "note" for c, f in cards.items() for lang in ("en", "ko") if _undated(f[lang])]
    assert not bad, f"aids/reading.json sector_facts without a year (guard runs this, the build stops on it too): {bad}"
    h = [{"date": "2026-12-01", "status": "open", "note": "Card opened."},
         {"date": "2026-12-02", "status": "open", "note": "Title was 'X'. Changed.", "sources": ["https://a.gov/1"]},
         {"date": "2026-12-03", "status": "open", "note": "Press release of 2026-12-03: the bank raised its rate by 0.25. More text here.", "sources": ["https://a.gov/2"]},
         {"date": "2026-12-03", "status": "open", "note": "Second fact the same day.", "sources": ["https://a.gov/3"]},
         {"date": "2026-12-04", "status": "open", "note": "First reading.", "criteria_change": {"item": 0, "from": "not_measurable_yet", "to": "not_met"}},
         {"date": "2026-12-05", "status": "worsened", "note": "Worsened.", "sources": ["https://a.gov/4"]},
         {"date": "2026-12-06", "status": "worsened", "note": "No source, a plain note."}]
    c = mail_changes(h)
    assert [x[0] for x in c] == ["2026-12-03", "2026-12-05"], c                     # renames, first readings and plain notes stay quiet
    assert c[0][3] == -2 and c[0][6] == "https://a.gov/2" and c[0][7].endswith("by 0.25."), c[0]   # one email for the day, first sentence
    assert c[1][1:3] == ["open", "worsened"] and c[1][3] == -1, c[1]                # a status change is not counted twice as a fact
    assert len(first_sentence("word " * 100)) <= 241
    import tempfile                                                                # the overlap pattern's present state
    st = {"as_of": "2026-11-27", "active": []}
    with tempfile.TemporaryDirectory() as t:
        p = pathlib.Path(t) / "now.json"
        assert _newer_now(st, p) is st                                             # no refresh yet: the stored block
        p.write_text(json.dumps({"as_of": "2026-12-29", "active": ["oil"]}))
        assert _newer_now(st, p)["active"] == ["oil"]                              # a later day wins
        p.write_text(json.dumps({"as_of": "2026-11-20", "active": ["oil"]}))
        assert _newer_now(st, p) is st                                             # an older file never replaces it
    print("selftest passed")


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        selftest(); raise SystemExit
    if "--check-strings" in sys.argv:
        stamp_strings(check=True); print("screen text mark matches"); raise SystemExit
    if "--full" in sys.argv:  # the files already in docs/, put back together, for scripts that check whole cards
        print(json.dumps(full(), ensure_ascii=False)); raise SystemExit
    files = split(data)
    body = {f: dump(o) for f, o in files.items() if f != "data.json"}
    # each lazily fetched file is asked for by a mark of its content, so a cached old copy is never paired with new data
    files["data.json"]["v"] = {f: hashlib.sha256(b.encode()).hexdigest()[:6] for f, b in sorted(body.items())}
    body["data.json"] = dump(files["data.json"])
    for d in ("cards", "tabs"):
        shutil.rmtree(DOCS / d, ignore_errors=True); (DOCS / d).mkdir(parents=True)
    for f, b in body.items():
        (DOCS / f).write_text(b, encoding="utf-8")
    stamp_strings()
    first = lambda *fs: round(sum((DOCS / f).stat().st_size for f in fs) / 1024)
    print(f"wrote docs/data.json and {len(body) - 1} more files: {len(records)} records, {len(data['alerts'])} alerts, {len(data['events'])} events")
    print(f"first screen: {first('index.html', 't.en.js', 'data.json')} KB in English, {first('index.html', 't.ko.js', 'data.json', 'ko.json')} KB in Korean")
