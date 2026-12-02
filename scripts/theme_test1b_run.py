#!/usr/bin/env python3
"""Test 1b (theme/preregistration2.json), in two steps that are committed apart.

  --conditions   From the files in theme/test1/series/ (scripts/theme_test1b_fetch.py), build each past card's
                 measure, v0, s, thresholds, condition changes and deciding dates exactly as
                 theme/test1/conditions-method.md fixes them, for Table A and Table B and for every sensitivity
                 variant. Writes theme/test1/conditions.json. No pick is computed.
  --run          From theme/test1/conditions.json only, run the rule (scripts/theme_rule.py) every day from
                 2019-05-01 to 2025-12-31, the baselines and the pass bars. Writes theme/test1/result-1b.json.
  --selftest     Checks of the arithmetic on made-up numbers.

Standard library only.
"""
import datetime as dt
import json
import pathlib
import statistics
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import theme_rule  # noqa: E402
import theme_test1b_series as series  # noqa: E402

COND = ROOT / "theme" / "test1" / "conditions.json"
RESULT = ROOT / "theme" / "test1" / "result-1b.json"
START, END = dt.date(2019, 5, 1), dt.date(2025, 12, 31)
BY = "test1b-reconstruction"
K, H, WINDOW_MONTHS, MIN_CHANGES = 1.5, 3, 60, 8          # fixed in conditions-method.md
VARIANTS = {"main": (1.5, 3), "k1.0": (1.0, 3), "k2.0": (2.0, 3), "h6": (1.5, 6)}

# Card measures, in the order of theme/test1/fsr_cards.json; matched by label and opening date, because the method's
# table numbers the two cards opened on 2023-10-20 the other way round. (series key, risk direction) or an event key.
TABLE_A = {
    ("Trade frictions", "2019-05-06"): ("customs_12m", +1),
    ("Fed policy risks", "2019-05-06"): ("fomc_upper", +1),
    ("China sharp slowdown", "2019-05-06"): ("nbs_iva", -1),
    ("Global monetary policy efficacy", "2019-11-15"): ("fomc_upper", -1),
    ("Market liquidity", "2019-11-15"): ("ofr_fsi", +1),
    ("COVID-19", "2020-05-15"): ("cdc_cases", +1),
    ("Efficacy of global policy response", "2020-05-15"): None,
    ("Corporate debt/credit cycle turn", "2020-05-15"): ("ofr_fsi", +1),
    ("U.S. political uncertainty", "2020-11-09"): "event_electoral_count",
    ("Corporate & SME stress/defaults", "2020-11-09"): ("ofr_fsi", +1),
    ("Insufficient fiscal stimulus", "2020-11-09"): ("deficit_12m", -1),
    ("Vaccine-resistant variants", "2021-05-06"): ("cdc_cases", +1),
    ("Sharp rise in real interest rates", "2021-05-06"): ("par10", +1),
    ("Inflation surge", "2021-05-06"): ("cpi_12m", +1),
    ("Persistent inflation; monetary tightening", "2021-11-08"): ("cpi_12m", +1),
    ("China regulatory/property risks", "2021-11-08"): None,
    ("Russian invasion of Ukraine", "2022-05-09"): ("brent", +1),
    ("Risk asset valuations/correction", "2022-05-09"): ("ofr_fsi", +1),
    ("Market liquidity strains and volatility", "2022-11-04"): ("ofr_fsi", +1),
    ("Higher energy prices", "2022-11-04"): ("cpi_energy_12m", +1),
    ("Banking-sector stress", "2023-05-08"): ("h8_deposits", -1),
    ("U.S.-China tensions", "2023-05-08"): ("brent", +1),
    ("Commercial and residential real estate", "2023-10-20"): ("fhfa_12m", -1),
    ("Market liquidity strains and volatility", "2023-10-20"): ("ofr_fsi", +1),
    ("Policy uncertainty", "2024-04-19"): None,
    ("Fiscal debt sustainability", "2024-11-22"): ("deficit_12m", +1),
    ("Middle East tensions", "2024-11-22"): ("brent", +1),
    ("Risks to global trade", "2025-04-25"): ("customs_12m", +1),
    ("Geopolitical risks", "2025-11-07"): ("brent", +1),
    ("Higher long-term rates", "2025-11-07"): ("par10", +1),
    ("Persistent inflation", "2025-11-07"): ("cpi_12m", +1),
}
TABLE_B = dict(TABLE_A)
TABLE_B.update({
    ("Market liquidity", "2019-11-15"): ("ofr_volatility", +1),
    ("Efficacy of global policy response", "2020-05-15"): ("fed_assets", -1),
    ("Corporate debt/credit cycle turn", "2020-05-15"): ("ofr_credit", +1),
    ("Corporate & SME stress/defaults", "2020-11-09"): ("ofr_credit", +1),
    ("Insufficient fiscal stimulus", "2020-11-09"): "event_relief_law",
    ("Sharp rise in real interest rates", "2021-05-06"): ("real10", +1),
    ("China regulatory/property risks", "2021-11-08"): ("nbs_70city_falling", +1),
    ("Risk asset valuations/correction", "2022-05-09"): ("ofr_equity", +1),
    ("Market liquidity strains and volatility", "2022-11-04"): ("ofr_volatility", +1),
    ("U.S.-China tensions", "2023-05-08"): "event_china_rule",
    ("Market liquidity strains and volatility", "2023-10-20"): ("ofr_volatility", +1),
    ("Fiscal debt sustainability", "2024-11-22"): "event_debt_limit",
})
OUTSIDE_US = {("China sharp slowdown", "2019-05-06"), ("China regulatory/property risks", "2021-11-08")}


def months_back(month, n):
    y, m = map(int, month.split("-"))
    k = y * 12 + m - 1 - n
    return f"{k // 12:04d}-{k % 12 + 1:02d}"


def condition_setup(obs, opens, k, h):
    """obs: [{month, value, decided, doc}] ascending by month. Returns v0, s and thresholds, or None (no condition)."""
    before = [o for o in obs if o["decided"] < opens]
    if not before:
        return None
    last = max(before, key=lambda o: o["month"])
    by_month = {o["month"]: o["value"] for o in before}
    window = {months_back(last["month"], i) for i in range(WINDOW_MONTHS)}
    changes = [by_month[m] - by_month[months_back(m, h)] for m in sorted(window)
               if m in by_month and months_back(m, h) in by_month]
    if len(changes) < MIN_CHANGES:
        return {"v0": last["value"], "v0_month": last["month"], "changes": len(changes), "none": "fewer than 8 changes"}
    s = statistics.stdev(changes)
    return {"v0": last["value"], "v0_month": last["month"], "v0_decided": last["decided"], "changes": len(changes),
            "s": s, "k": k, "h": h}


def run_states(obs, setup, direction, opens, closes):
    """Walk the months judged while the card is open. Returns condition changes and deciding dates."""
    v0, s, k = setup["v0"], setup["s"], setup["k"]
    worse_at, better_at = v0 + direction * k * s, v0 - direction * k * s
    state = {0: "not_reached", 1: "not_met"}
    changes, dates = [], []
    for o in obs:
        if not (opens <= o["decided"] and (closes is None or o["decided"] < closes)):
            continue
        dates.append({"date": o["decided"], "month": o["month"], "doc": o["doc"]} | ({"inferred_date": True} if o.get("inferred_date") else {}))
        x = direction * (o["value"] - v0)                 # > 0 means toward the risk
        new0 = "reached" if direction * (o["value"] - worse_at) >= 0 else ("not_reached" if x <= 0 else state[0])
        new1 = "met" if direction * (better_at - o["value"]) >= 0 else ("not_met" if x >= 0 else state[1])
        for i, new in ((0, new0), (1, new1)):
            if new != state[i]:
                changes.append({"date": o["decided"], "item": i, "from": state[i], "to": new, "doc": o["doc"],
                                "doc_date": o["decided"], "month": o["month"], "value": o["value"]}
                               | ({"inferred_date": True} if o.get("inferred_date") else {}))
                state[i] = new
    return changes, dates, {"worse_at": worse_at, "better_at": better_at}


def build(table, k, h, data, events, cards):
    out = []
    for n, c in enumerate(cards, 1):
        key = (c["risk"], c["opens"])
        m = table[key]
        card = {"id": f"t1b-{n:02d}", "risk": c["risk"], "opens": c["opens"], "closes": c.get("closes"),
                "outside_us": key in OUTSIDE_US}
        if m is None:
            card.update(measure=None, items=[], changes=[], dates=[], note="no condition (category has no default)")
        elif isinstance(m, str):
            ev = events[m]
            card.update(measure=m, items=ev["items"], sources=ev["sources"])
            card["changes"] = [x for x in ev["changes"] if c["opens"] <= x["date"] and (not c.get("closes") or x["date"] < c["closes"])]
            card["dates"] = [x for x in ev["dates"] if c["opens"] <= x["date"] and (not c.get("closes") or x["date"] < c["closes"])]
        else:
            key_s, direction = m
            obs = data[key_s]["obs"]
            setup = condition_setup(obs, c["opens"], k, h)
            card.update(measure=key_s, direction=direction, sources=data[key_s]["sources"], setup=setup)
            if setup is None or "none" in setup:
                card.update(items=[], changes=[], dates=[], note="no condition (short history)")
            else:
                changes, dates, th = run_states(obs, setup, direction, c["opens"], c.get("closes"))
                setup.update(th)
                card.update(items=[{"side": "worsened", "state0": "not_reached"}, {"side": "resolved", "state0": "not_met"}],
                            changes=changes, dates=dates)
        out.append(card)
    return out


def conditions():
    cards = json.loads((ROOT / "theme" / "test1" / "fsr_cards.json").read_text())
    cards = cards["cards"] if isinstance(cards, dict) else cards
    data = series.load_all()
    events = series.events()
    doc = {"note": "Written by scripts/theme_test1b_run.py --conditions from theme/test1/series/ before any pick was computed. "
                   "Method: theme/test1/conditions-method.md.",
           "series": {k: {kk: vv for kk, vv in v.items() if kk != "obs"} | {"obs": v["obs"]} for k, v in data.items()},
           "events": events, "tables": {}}
    for tname, table in (("A", TABLE_A), ("B", TABLE_B)):
        for vname, (k, h) in VARIANTS.items():
            doc["tables"][f"{tname}/{vname}"] = build(table, k, h, data, events, cards)
    for name, cards_ in doc["tables"].items():
        for c in cards_:
            hosts = {urllib.parse.urlparse(u).hostname for u in c.get("sources") or []}
            bad = [x["doc"] for x in c["changes"] + c["dates"] if urllib.parse.urlparse(x["doc"]).hostname not in hosts]
            if bad:
                raise SystemExit(f"{name} {c['id']}: a document's host is not among the card's sources: {bad[:2]}")
    COND.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print("wrote", COND.relative_to(ROOT))


# ---------------- the run ----------------
def day_cards(cards, today):
    """The cards as the rule would have seen them on `today`, in theme_rule's card format."""
    out = []
    for c in cards:
        if c["opens"] > today.isoformat():
            continue
        items = [{"side": it["side"], "state": it["state0"]} for it in c["items"]]
        hist = [{"date": c["opens"], "status": "open"}]
        for x in c["changes"]:
            if x["date"] <= today.isoformat():
                hist.append({"date": x["date"], "criteria_change": {"item": x["item"], "from": x["from"], "to": x["to"],
                                                                   "doc": x["doc"], "doc_date": x["doc_date"], "by": BY}})
                items[x["item"]]["state"] = x["to"]
        closed = c["closes"] and c["closes"] <= today.isoformat()
        if closed:
            hist.append({"date": c["closes"], "status": "closed"})
        out.append({"id": c["id"], "status": "closed" if closed else "open", "history": hist,
                    "numeric_criteria": {"items": items}, "sources": c.get("sources") or []})
    return out


def is_open(c, today):
    return c["opens"] <= today.isoformat() and not (c["closes"] and c["closes"] <= today.isoformat())


def daily(cards):
    theme_rule.BY = BY      # the rule accepts reconstruction lines in this test run only
    cal = [{"date": d["date"], "event": c["id"], "decides": [0, 1] if c["items"] else []}
           for c in cards for d in c["dates"]]
    days, d = [], START
    while d <= END:
        p = theme_rule.pick(day_cards(cards, d), cal, [], {}, d)
        op = [c for c in cards if is_open(c, d)]
        ahead = sorted((dd["date"], c["id"]) for c in op for dd in c["dates"] if dd["date"] >= d.isoformat())
        lo = (d - dt.timedelta(days=6)).isoformat()
        docs = sorted(((-sum(lo <= dd["date"] <= d.isoformat() for dd in c["dates"])
                        - sum(lo <= x["doc_date"] <= d.isoformat() for x in c["changes"] if c["measure"] and c["measure"].startswith("event")), c["id"])
                       for c in op))
        days.append({"date": d.isoformat(), "label": p["label"], "card": p["card"],
                     "a": ahead[0][1] if ahead else None,
                     "b": docs[0][1] if docs and docs[0][0] < 0 else None,
                     "open": [c["id"] for c in op]})
        d += dt.timedelta(days=1)
    return days


def month_pick(days, field, want=None):
    """The card picked on the most days of each month (ties: earlier card id)."""
    out = {}
    for row in days:
        mo = row["date"][:7]
        cid = row[field] if want is None or row["label"] == want else None
        if cid:
            out.setdefault(mo, {}).setdefault(cid, 0)
            out[mo][cid] += 1
    return {mo: sorted(v.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] for mo, v in out.items()}


def judge(cards, days, truth, mapping, shift=0):
    cat = {c["id"]: mapping.get(c["risk"]) for c in cards}
    outside = {c["id"] for c in cards if c["outside_us"]}
    mm = month_pick(days, "card", "main")
    ma, mb = month_pick(days, "a"), month_pick(days, "b")
    months = sorted(mm)

    def tr(mo):
        return truth.get(months_back(mo, shift) if shift else mo, set())

    def hit(cid, mo):
        return bool(cid) and cat.get(cid) in tr(mo)

    rate = lambda pick: sum(hit(pick.get(mo), mo) for mo in months) / len(months) if months else None
    rc = []
    for mo in months:
        fr = []
        for row in days:
            if row["date"][:7] == mo and row["open"]:
                fr.append(sum(cat.get(x) in tr(mo) for x in row["open"]) / len(row["open"]))
        rc.append(sum(fr) / len(fr) if fr else 0)
    r = {"months_with_main": len(months), "matched": sum(hit(mm[mo], mo) for mo in months),
         "rate": rate(mm), "baseline_a": rate(ma), "baseline_b": rate(mb),
         "baseline_c": sum(rc) / len(rc) if rc else None,
         "first_half": _half(mm, months, hit, "2019-05", "2021-12"),
         "second_half": _half(mm, months, hit, "2022-01", "2025-12"),
         "none_days": sum(r_["label"] == "none" for r_ in days) / len(days),
         "no_main_days": sum(r_["label"] != "main" for r_ in days) / len(days),
         "month_main": {mo: {"card": mm[mo], "category": cat.get(mm[mo]), "truth": sorted(tr(mo)), "match": hit(mm[mo], mo),
                             "outside_us": mm[mo] in outside} for mo in months}}
    by = {}
    for mo in months:
        if hit(mm[mo], mo):
            by[mm[mo]] = by.get(mm[mo], 0) + 1
    r["matched_by_card"] = by
    r["top_card_share"] = max(by.values()) / r["matched"] if r["matched"] else None
    if by:
        top = max(by, key=by.get)
        rest = [mo for mo in months if mm[mo] != top]
        r["without_top_card"] = {"card": top, "months": len(rest),
                                 "rate": sum(hit(mm[mo], mo) for mo in rest) / len(rest) if rest else None}
    r["outside_us_months"] = sum(mm[mo] in outside for mo in months)
    r["bars"] = bars(r)
    return r


def _half(mm, months, hit, a, b):
    ms = [mo for mo in months if a <= mo <= b]
    return {"months": len(ms), "rate": sum(hit(mm[mo], mo) for mo in ms) / len(ms) if ms else None}


def bars(r):
    ok = lambda x: x is not None
    b = {
        "rate_at_least_60": ok(r["rate"]) and r["rate"] >= 0.60,
        "10_points_above_each_baseline": ok(r["rate"]) and all(ok(r[k]) and r["rate"] - r[k] >= 0.10 - 1e-12
                                                               for k in ("baseline_a", "baseline_b", "baseline_c")),
        "each_half_at_least_55": all(ok(h["rate"]) and h["rate"] >= 0.55 for h in (r["first_half"], r["second_half"])),
        "none_days_10_to_50": 0.10 <= r["none_days"] <= 0.50,
        "no_card_over_40_of_matched": ok(r["top_card_share"]) and r["top_card_share"] <= 0.40,
    }
    b["all"] = all(b.values())
    return b


def run():
    sys.path.insert(0, str(ROOT / "scripts"))
    import theme_test1b
    cond = json.loads(COND.read_text())
    truth = {mo: set(v) for mo, v in theme_test1b.truth(theme_test1b.emv()[1]).items()}
    mapping = json.loads((ROOT / "theme" / "preregistration2.json").read_text())["card_to_category"]["map"]
    res = {"note": "Written by scripts/theme_test1b_run.py --run from theme/test1/conditions.json.", "tables": {}}
    for name, cards in cond["tables"].items():
        days = daily(cards)
        res["tables"][name] = judge(cards, days, truth, mapping)
        if name.endswith("/main"):
            res["tables"][name]["truth_one_month_earlier"] = {
                k: v for k, v in judge(cards, days, truth, mapping, shift=1).items() if k in ("months_with_main", "matched", "rate")}
            res["tables"][name]["days"] = days
    a, b = res["tables"]["A/main"]["bars"]["all"], res["tables"]["B/main"]["bars"]["all"]
    res["passed"] = a and b
    stable = all(res["tables"][f"{t}/{v}"]["bars"]["all"] for t in "AB" for v in ("k1.0", "k2.0"))
    res["verdict"] = ("passed" if res["passed"] and stable else "passed, unstable" if res["passed"] else "failed")
    RESULT.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=sorted) + "\n")
    for name, r in res["tables"].items():
        print(name, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()
                     if k in ("months_with_main", "matched", "rate", "baseline_a", "baseline_b", "baseline_c", "none_days")},
              r["bars"])
    print("verdict:", res["verdict"])


def selftest():
    obs = [{"month": months_back("2020-01", 70 - i), "value": float(i % 4), "decided": "2000-01-01", "doc": "x"} for i in range(70)]
    st = condition_setup(obs, "2020-01-15", 1.5, 3)
    assert st["v0_month"] == "2019-12" and st["changes"] == 60, st                 # 60 months, each with its change
    assert abs(st["s"] - statistics.stdev([obs[i]["value"] - obs[i - 3]["value"] for i in range(10, 70)])) < 1e-12
    short = condition_setup(obs[-10:], "2020-01-15", 1.5, 3)
    assert "none" in short and short["changes"] == 7, short
    # hysteresis: reached at v0 + 1.5 s, held until back at v0
    setup = {"v0": 0.0, "s": 1.0, "k": 1.5}
    o = [{"month": f"2021-{i:02d}", "value": v, "decided": f"2021-{i:02d}-10", "doc": "d"} for i, v in
         enumerate([1.0, 1.5, 1.0, 0.1, 0.0, -1.6, -0.5, 0.0], 1)]
    ch, dates, _ = run_states(o, setup, +1, "2021-01-01", None)
    assert [(x["month"], x["item"], x["to"]) for x in ch] == [
        ("2021-02", 0, "reached"), ("2021-05", 0, "not_reached"), ("2021-06", 1, "met"), ("2021-08", 1, "not_met")], ch
    assert len(dates) == 8
    ch, _, _ = run_states(o, setup, -1, "2021-01-01", None)       # risk direction down: 1.5 above v0 is resolved
    assert (ch[0]["item"], ch[0]["to"]) == (1, "met") and (ch[1]["item"], ch[1]["to"]) == (1, "not_met"), ch
    assert months_back("2020-03", 3) == "2019-12" and months_back("2020-01", 60) == "2015-01"
    # the daily run on two made-up cards: card 1 changes on 2019-05-10 (Main 10-16 May), card 2 has dates only
    global START, END
    keep = (START, END)
    START, END = dt.date(2019, 5, 1), dt.date(2019, 6, 30)
    cards = [{"id": "t1b-01", "risk": "X", "opens": "2019-05-01", "closes": None, "outside_us": False, "measure": "m",
              "items": [{"side": "worsened", "state0": "not_reached"}, {"side": "resolved", "state0": "not_met"}],
              "changes": [{"date": "2019-05-10", "item": 0, "from": "not_reached", "to": "reached",
                           "doc": "https://a.gov/x", "doc_date": "2019-05-10"}],
              "dates": [{"date": "2019-05-10", "doc": "https://a.gov/x"}], "sources": ["https://a.gov/"]},
             {"id": "t1b-02", "risk": "Y", "opens": "2019-05-01", "closes": "2019-06-15", "outside_us": True, "measure": "m",
              "items": [{"side": "worsened", "state0": "not_reached"}], "changes": [],
              "dates": [{"date": "2019-05-20", "doc": "https://b.gov/y"}, {"date": "2019-06-03", "doc": "https://b.gov/y"}],
              "sources": ["https://b.gov/"]}]
    days = daily(cards)
    START, END = keep
    by = {r["date"]: r for r in days}
    assert [r["date"] for r in days if r["label"] == "main"] == [f"2019-05-{d}" for d in range(10, 17)]
    assert by["2019-05-17"]["label"] == "decision_ahead" and by["2019-05-17"]["card"] == "t1b-02"
    assert by["2019-06-20"]["label"] == "none" and by["2019-06-20"]["open"] == ["t1b-01"]
    assert by["2019-05-12"]["b"] == "t1b-01" and by["2019-05-12"]["a"] == "t1b-02"
    truth = {"2019-05": {"CatX"}, "2019-06": {"CatY"}}
    r = judge(cards, days, truth, {"X": "CatX", "Y": "CatY"})
    assert r["months_with_main"] == 1 and r["matched"] == 1 and r["rate"] == 1.0, r
    assert r["baseline_a"] == 0.0 and r["baseline_b"] == 1.0 and abs(r["baseline_c"] - 0.5) < 1e-12, r
    assert r["none_days"] == sum(x["label"] == "none" for x in days) / 61
    print("theme_test1b_run selftest passed")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "--selftest"
    {"--conditions": conditions, "--run": run, "--selftest": selftest}[arg]()
