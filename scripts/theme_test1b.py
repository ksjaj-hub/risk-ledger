"""Test 1b of theme/preregistration2.json: the cards, the monthly truth and what any pick could reach.

  python scripts/theme_test1b.py --cards   rewrite theme/test1/fsr_cards.json from the reports' top risks below
  python scripts/theme_test1b.py --truth   print the monthly truth and the months some open card could match
  python scripts/theme_test1b.py --selftest

No pick of the rule is computed here.
"""
import calendar, collections, datetime as dt, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
T1 = ROOT / "theme" / "test1"

# Top risks of each report's market outreach box, read from theme/test1/sources/fsr-pdf-*.txt, in the report's order.
# Where the third place is tied, every tied risk is kept (November 2022, October 2023, November 2025).
REPORTS = [
    ("2019-05", "2019-05-06", "chart 'Potential Shocks Cited in Market Outreach', bars by share; no values printed", ["Trade frictions", "Fed policy risks", "China sharp slowdown"]),
    ("2019-11", "2019-11-15", "chart 'Potential Shocks Cited in Market Outreach', bars by share; no values printed", ["Trade frictions", "Global monetary policy efficacy", "Market liquidity"]),
    ("2020-05", "2020-05-15", "chart 'Most Cited Potential Shocks over Next 12-18 months'; no values printed", ["COVID-19", "Efficacy of global policy response", "Corporate debt/credit cycle turn"]),
    ("2020-11", "2020-11-09", "chart 'Most Cited Potential Shocks over Next 12 to 18 months'; no values printed", ["U.S. political uncertainty", "Corporate & SME stress/defaults", "Insufficient fiscal stimulus"]),
    ("2021-05", "2021-05-06", "chart 'Spring 2021: Most Cited Potential Shocks'; no values printed", ["Vaccine-resistant variants", "Sharp rise in real interest rates", "Inflation surge"]),
    ("2021-11", "2021-11-08", "chart 'Fall 2021: Most Cited Potential Shocks'; no values printed", ["Persistent inflation; monetary tightening", "Vaccine-resistant variants", "China regulatory/property risks"]),
    ("2022-05", "2022-05-09", "overview figure, 77/68/50%", ["Russian invasion of Ukraine", "Persistent inflation; monetary tightening", "Risk asset valuations/correction"]),
    ("2022-11", "2022-11-04", "overview figure, 62/62/54/54%: tie for third", ["Persistent inflation; monetary tightening", "Russia's invasion of Ukraine", "Market liquidity strains and volatility", "Higher energy prices"]),
    ("2023-05", "2023-05-08", "overview figure, 56/56/56/52%", ["Persistent inflation; monetary tightening", "Banking-sector stress", "U.S.-China tensions"]),
    ("2023-10", "2023-10-20", "overview figure, 72/72/56/56%: tie for third", ["Persistent inflation; monetary tightening", "Commercial and residential real estate", "Banking-sector stress", "Market liquidity strains and volatility"]),
    ("2024-04", "2024-04-19", "overview figure, 72/60/56%", ["Persistent inflation; monetary tightening", "Policy uncertainty", "Commercial and residential real estate"]),
    ("2024-11", "2024-11-22", "overview figure, 54/46/46/38%", ["Fiscal debt sustainability", "Middle East tensions", "Policy uncertainty"]),
    ("2025-04", "2025-04-25", "overview figure, 73/50/50/41%", ["Risks to global trade", "U.S. fiscal debt sustainability", "Policy uncertainty"]),
    ("2025-11", "2025-11-07", "overview figure, 61/48/43/43%: tie for third", ["Policy uncertainty", "Geopolitical risks", "Higher long-term rates", "Persistent inflation"]),
]
SAME = {"Russia's invasion of Ukraine": "Russian invasion of Ukraine", "U.S. fiscal debt sustainability": "Fiscal debt sustainability"}

# Trackers left out of the truth: each is at least as large as another tracker on the same subject in every month of
# the file, so that tracker is part of it (checked by selftest).
LEFT_OUT = {
    "Overall": "Macroeconomic News and Outlook", "Policy-Related": "Government Spending, Deficits, and Debt",
    "Macroeconomic News and Outlook": "Macro – Inflation", "Fiscal Policy": "Government Spending, Deficits, and Debt",
    "Regulation": "Financial Regulation", "Commodity Markets": "Petroleum Markets", "Healthcare Matters": "Healthcare Policy",
    "Intellectual Property Matters": "Intellectual Property Policy", "Litigation Matters": "Lawsuit and Tort Reform, Supreme Court Decisions",
    "Macro – Labor Markets": "Labor Regulations", "Macro – Real Estate Markets": "Housing and Land Management",
    "Petroleum Markets": "Energy and Environmental Regulation",
}
# Pairs on one subject that were looked at and kept: the first is not at least as large as the second in every month.
KEPT_SAME_SUBJECT = [("Macro – Trade", "Trade Policy"), ("Trade Policy", "Macro – Trade"),
                     ("Macro – Interest Rates", "Monetary Policy"), ("Monetary Policy", "Macro – Interest Rates"),
                     ("Competition Matters", "Competition Policy"), ("Labor Disputes", "Labor Regulations"),
                     ("Taxes", "Government Spending, Deficits, and Debt")]
# Pairs where the first is at least as large in every month but the subjects differ, so the first is kept.
KEPT_OTHER_SUBJECT = [("Macro – Broad Quantity Indicators", "Macro – Business Investment and Sentiment")]
START, END = (2019, 5), (2025, 12)


def build_cards():
    cards, open_ = [], {}
    for rep, pub, _, top in REPORTS:
        keys = [SAME.get(t, t) for t in top]
        for k in list(open_):
            if k not in keys:
                open_.pop(k)["closes"] = pub
        for k in keys:
            if k in open_:
                open_[k]["reports"].append(rep)
            else:
                open_[k] = {"risk": k, "opens": pub, "closes": None, "reports": [rep]}
                cards.append(open_[k])
    return cards


def emv():
    import openpyxl
    ws = openpyxl.load_workbook(T1 / "sources" / "emv" / "EMV_Data.xlsx", read_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    names = [x.strip().replace(" EMV Tracker", "").replace(" EMV Indicator", "") for x in rows[0][2:]]
    data = [(r[0], r[1], dict(zip(names, r[2:]))) for r in rows[1:] if isinstance(r[0], int)]
    return names, data


def truth(data):
    """Month -> set of winning trackers (every tracker tied for the largest value counts)."""
    out = {}
    for y, m, v in data:
        if not (START <= (y, m) <= END):
            continue
        vals = {k: x for k, x in v.items() if k not in LEFT_OUT and x is not None}
        top = max(vals.values())
        out[f"{y}-{m:02d}"] = sorted(k for k, x in vals.items() if x == top)
    return out


def open_in(cards, month):
    y, m = map(int, month.split("-"))
    a, b = f"{month}-01", f"{month}-{calendar.monthrange(y, m)[1]:02d}"
    return [c for c in cards if c["opens"] <= b and (c["closes"] is None or c["closes"] > a)]


def reach(cards, mapping, tr):
    """Months that some open card could match, and per card the months it alone could match."""
    hit, by_card = [], collections.defaultdict(list)
    for month, win in tr.items():
        ok = [c["risk"] for c in open_in(cards, month) if mapping.get(c["risk"]) in win]
        if ok:
            hit.append(month)
            for r in ok:
                by_card[r].append(month)
    return hit, dict(by_card)


def selftest():
    names, data = emv()
    for t, s in LEFT_OUT.items():
        assert t in names, t
        if s:
            assert all(v[t] >= v[s] for _, _, v in data), (t, s)
    assert all(v["Overall"] >= v["Macroeconomic News and Outlook"] for _, _, v in data)
    assert all(v["Macro – Labor Markets"] >= v["Labor Disputes"] for _, _, v in data)
    for a, b in KEPT_SAME_SUBJECT:
        assert not all(v[a] >= v[b] for _, _, v in data), (a, b)
    for a, b in KEPT_OTHER_SUBJECT:
        assert a not in LEFT_OUT and all(v[a] >= v[b] for _, _, v in data), (a, b)
    cards = build_cards()
    assert len({c["risk"] for c in cards if c["closes"] is None}) == 4
    pre = json.loads((ROOT / "theme" / "preregistration2.json").read_text())
    assert set(pre["card_to_category"]["map"]) == {c["risk"] for c in cards}
    assert all(v is None or v in names for v in pre["card_to_category"]["map"].values())
    assert sorted(pre["truth"]["left_out"]) == sorted(LEFT_OUT)
    saved = json.loads((T1 / "fsr_cards.json").read_text())
    assert saved["cards"] == cards, "theme/test1/fsr_cards.json differs from REPORTS"
    tr = truth(data)
    assert len(tr) == 80 and tr["2023-05"] == ["Infectious Disease", "Macro – Interest Rates"]
    print("theme test 1b selftest passed")


def main():
    if "--cards" in sys.argv:
        out = {"from": "theme/preregistration2.json cards; built by scripts/theme_test1b.py --cards",
               "note": "Top risks of each report's market outreach box (from May 2022 'Survey of Salient Risks to Financial Stability'), read from theme/test1/sources/fsr-pdf-*.txt. Ties for third place: every tied risk is a card. A card opens on the publication date and closes on the first later report where it is not among them; closes null means open past 2025-12-31. Publication dates from the PDF file names, except May 2019 (no day in the file name; 2019-05-06, to be checked).",
               "same_risk": SAME, "reports": [{"report": r, "published": p, "read_from": w, "top": t} for r, p, w, t in REPORTS],
               "cards": build_cards()}
        (T1 / "fsr_cards.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if "--truth" in sys.argv:
        _, data = emv(); tr = truth(data); cards = build_cards()
        mapping = json.loads((ROOT / "theme" / "preregistration2.json").read_text())["card_to_category"]["map"]
        print(collections.Counter(w for v in tr.values() for w in v).most_common())
        hit, by = reach(cards, mapping, tr)
        print(len(hit), "of", len(tr), "months reachable"); print({k: len(v) for k, v in sorted(by.items(), key=lambda x: -len(x[1]))})
    if "--selftest" in sys.argv:
        selftest()


if __name__ == "__main__":
    main()
