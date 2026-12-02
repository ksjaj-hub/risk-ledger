"""Test 1b: the event conditions of theme/test1/conditions-method.md ("Event cards"), read from the documents saved
in theme/test1/series/events/ by scripts/theme_test1b_fetch.py. Each returns
  items    [{side, state0}]
  changes  [{date, item, from, to, doc, doc_date}]   only the first document on each side counts
  dates    [{date, doc}]                               deciding dates published before the card opened
  sources  the hosts' pages, so the rule accepts the links
How each named document is recognised is written here, in code, before any pick is computed.
"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
EV = ROOT / "theme" / "test1" / "series" / "events"
GOVINFO = "https://www.govinfo.gov/"


def _mods(path):
    s = path.read_text(encoding="utf-8", errors="replace")
    d = re.search(r"<dateIssued[^>]*>(\d{4}-\d{2}-\d{2})", s)
    return s, d.group(1) if d else None


def _laws(congresses):
    out = []
    for p in EV.glob("plaw-*-mods.xml"):
        m = re.fullmatch(r"plaw-(\d+)-(\d+)-mods\.xml", p.name)
        if m and m.group(1) in congresses:
            s, d = _mods(p)
            if d:
                out.append({"congress": m.group(1), "number": int(m.group(2)), "date": d, "mods": s,
                            "doc": f"https://www.govinfo.gov/app/details/PLAW-{m.group(1)}publ{m.group(2)}"})
    return sorted(out, key=lambda x: (x["date"], x["number"]))


def electoral_count():
    """Card 9: resolved, met when Congress completes the count of electoral votes. The document: the House pages of
    the Congressional Record of 6 January 2021 for the joint session that counted them. Deciding date: 6 January,
    the day 3 U.S.C. 15 sets for the count (published long before the card opened)."""
    s, d = _mods(EV / "crec-2021-01-06-mods.xml")
    gran = re.search(r'ID="id-(CREC-2021-01-06-pt1-PgH\d+-\d+)"[^>]*>(?:(?!</relatedItem>).)*?<title>COUNTING ELECTORAL VOTES--JOINT SESSION', s, re.S)
    usc = (EV / "usc-3-15.html").read_text(encoding="utf-8", errors="replace")
    assert re.search(r"sixth day of January", usc), "3 U.S.C. 15 text does not name 6 January"
    doc = f"https://www.govinfo.gov/content/pkg/CREC-2021-01-06/html/{gran.group(1)}.htm"
    return {"items": [{"side": "resolved", "state0": "not_met"}],
            "changes": [{"date": d, "item": 0, "from": "not_met", "to": "met", "doc": doc, "doc_date": d,
                         "what": "Congressional Record: counting electoral votes, joint session"}],
            "dates": [{"date": "2021-01-06", "doc": "https://www.govinfo.gov/content/pkg/USCODE-2020-title3/html/USCODE-2020-title3-chap1-sec15.htm"}],
            "sources": [GOVINFO]}


def relief_law(opens="2020-11-09"):
    """Card 11 (Table B): resolved, met when the first federal relief law after opening is enacted. Read as: the first
    public law after opening that is an appropriations act (govinfo MODS isAppropriation true) and names the
    coronavirus. A law that only carries 'relief' in its name (Impact Aid Coronavirus Relief Act, a data rule for
    school aid, not an appropriation) does not count."""
    for law in _laws({"116", "117"}):
        if law["date"] >= opens and "<isAppropriation>true</isAppropriation>" in law["mods"] and re.search(r"coronavirus|covid", law["mods"], re.I):
            return {"items": [{"side": "resolved", "state0": "not_met"}],
                    "changes": [{"date": law["date"], "item": 0, "from": "not_met", "to": "met", "doc": law["doc"],
                                 "doc_date": law["date"], "what": f"Public Law {law['congress']}-{law['number']}"}],
                    "dates": [], "sources": [GOVINFO]}
    raise ValueError("no relief law found")


def china_rule(opens="2023-05-08"):
    """Card 22 (Table B): worsened, reached on the first final rule after opening from the export control or
    investment security office whose title or abstract names China (Federal Register). Later rules do not count."""
    rows = []
    for p in EV.glob("fr-rules-*-2023.json"):
        rows += json.loads(p.read_text()).get("results", [])
    rows = [r for r in rows if r.get("type") == "Rule" and r["publication_date"] >= opens
            and re.search(r"China|Chinese", (r.get("title") or "") + " " + (r.get("abstract") or ""))]
    r = min(rows, key=lambda r: (r["publication_date"], r["document_number"]))
    return {"items": [{"side": "worsened", "state0": "not_reached"}],
            "changes": [{"date": r["publication_date"], "item": 0, "from": "not_reached", "to": "reached", "doc": r["html_url"],
                         "doc_date": r["publication_date"], "what": r["title"]}],
            "dates": [], "sources": ["https://www.federalregister.gov/"]}


def debt_limit(opens="2024-11-22"):
    """Card 26 (Table B): worsened, reached on the first Treasury letter to Congress after opening that announces
    extraordinary measures (Treasury press release text); resolved, met on the first public law after opening that
    amends 31 U.S.C. 3101(b), the debt limit (govinfo MODS). Deciding date: 2 January 2025, the first day after the
    suspension in Public Law 118-5 (2023) ends."""
    changes = []
    letters = []
    for p in EV.glob("treasury-press-*.txt"):
        t = p.read_text(encoding="utf-8", errors="replace")
        rec = json.loads((ROOT / "theme" / "test1" / "series" / "index.json").read_text())["files"].get(f"events/{p.name}", {})
        m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (20\d\d)", t)
        if m and re.search(r"extraordinary measures", t, re.I) and re.search(r"letter", t, re.I) and rec.get("url"):
            import datetime as dt
            d = dt.datetime.strptime(m.group(0), "%B %d, %Y").date().isoformat()
            if d >= opens:
                letters.append((d, rec["url"]))
    if letters:
        d, url = min(letters)
        changes.append({"date": d, "item": 0, "from": "not_reached", "to": "reached", "doc": url, "doc_date": d,
                        "what": "Treasury letter to Congress: extraordinary measures"})
    for law in _laws({"118", "119"}):
        if law["date"] >= opens and re.search(r'<USCode title="31">(?:(?!</USCode>).)*detail="\(b\)" number="3101"', law["mods"], re.S):
            changes.append({"date": law["date"], "item": 1, "from": "not_met", "to": "met", "doc": law["doc"],
                            "doc_date": law["date"], "what": f"Public Law {law['congress']}-{law['number']}"})
            break
    return {"items": [{"side": "worsened", "state0": "not_reached"}, {"side": "resolved", "state0": "not_met"}],
            "changes": sorted(changes, key=lambda x: x["date"]),
            "dates": [{"date": "2025-01-02", "doc": "https://www.govinfo.gov/app/details/PLAW-118publ5"}],
            "sources": [GOVINFO, "https://home.treasury.gov/"]}


def all_events():
    return {"event_electoral_count": electoral_count(), "event_relief_law": relief_law(),
            "event_china_rule": china_rule(), "event_debt_limit": debt_limit()}


if __name__ == "__main__":
    print(json.dumps(all_events(), indent=1))
