#!/usr/bin/env python3
"""Settle the short questions (questions/README.md) from the agency's own numbers, without a person.

For each question whose release time has passed, that has no outcome yet and has an entry in questions/auto.json:
  bls   read the series from the BLS public API. The month asked about must be the newest value BLS returns,
        so the figure is the one first printed (a later release would make an older month no longer newest).
        level   the printed value (unemployment rate)
        change  this month minus last month, both as printed (payrolls, thousands)
        pct     percent change from last month, rounded as the release rounds it (decimals)
  fomc  read the statement of that meeting from federalreserve.gov and the statement of the meeting before it;
        the value is the change in the upper bound of the target range, in percentage points.
A pct figure is computed from printed levels, so it can differ from the release's own rounding when it falls near a
rounding edge. Within `band` of an edge the script does not settle; it stops with an error (a failed scheduled run
emails the owner) and a person settles that question from the release text.

  python scripts/settle_questions.py            fetch, fill outcomes, then python scripts/questions.py rescoring
  python scripts/settle_questions.py --dry-run  fetch and print, write nothing
  python scripts/settle_questions.py --selftest
"""
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import zoneinfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import official as off  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
QS, AUTO = ROOT / "questions" / "questions.json", ROOT / "questions" / "auto.json"
ET = zoneinfo.ZoneInfo("America/New_York")


class NeedsPerson(Exception):
    pass


class ReadFault(NeedsPerson):
    """A page or calendar the reader could not read: a fault in the reader or the source, not a question that is
    hard to settle. It still lets the other questions settle, but it fails the run at once, never waits quietly."""


class Problem(str):
    """A problem line for a person; .fault is True when it came from a ReadFault."""
    fault = False


def prev_period(p):
    y, m = int(p[:4]), int(p[-2:])
    return f"{y - 1}-M12" if m == 1 else f"{y}-M{m - 1:02d}"


def bls_value(spec, series):
    """Printed figure for the question, or None while the month is not out yet."""
    s = series.get(spec["series"]) or {}
    cur, prev = s.get(spec["period"]), s.get(prev_period(spec["period"]))
    if cur is None:
        return None
    if not cur[1]:
        raise NeedsPerson(f"{spec['series']} {spec['period']} is no longer the newest month: the first print may have been revised")
    if spec["calc"] == "level":
        return cur[0]
    if prev is None:
        raise NeedsPerson(f"{spec['series']}: the month before {spec['period']} is missing")
    if spec["calc"] == "change":
        return round(cur[0] - prev[0], spec["decimals"])
    x = (cur[0] / prev[0] - 1) * 100
    d = spec["decimals"]
    edge = (abs(x) * 10 ** d) % 1  # distance from the nearest rounding edge is |edge - 0.5| in units of the last digit
    if abs(edge - 0.5) * 10 ** -d < spec.get("band", 0):
        raise NeedsPerson(f"{spec['series']}: {x:.4f}% is within {spec['band']} of a rounding edge; read the release text")
    return round(x, d)


def fomc_value(spec, meetings, get):
    """Change in the upper bound at that meeting, or None while its statement is not published."""
    day = dt.date.fromisoformat(spec["meeting"])
    past = [m for m in meetings if m[0] < day and m[1]]
    if not past:
        raise ReadFault("no earlier statement on the Fed's calendar to compare with")
    url = f"{off.FED}/newsevents/pressreleases/monetary{day:%Y%m%d}a.htm"
    try:
        now = off.fomc_decision(get(url))
    except Exception as e:  # not out yet, or a page we cannot read
        if "HTTP Error 404" in str(e):
            return None, url
        # a statement worded in a way the reader does not know must not stop the other questions from settling
        raise ReadFault(f"statement {url} could not be read: {e}")
    try:
        before = off.fomc_decision(get(past[-1][1]))
    except Exception as e:
        raise ReadFault(f"previous statement {past[-1][1]} could not be read: {e}")
    return round(now[2] - before[2], 2), url


def released(q, now):
    r = q["release"]
    h, m = map(int, r.get("time_et", "08:30").split(":"))
    at = dt.datetime.combine(dt.date.fromisoformat(r["date"]), dt.time(h, m), ET) + dt.timedelta(minutes=10)
    return now >= at


def settle(qs, auto, now, series, meetings, get):
    """Fills outcomes in place. Returns (settled ids, questions still waiting, problems for a person)."""
    done, waiting, problems = [], [], []
    for q in qs:
        spec = auto.get(q["id"])
        if not spec or q.get("outcome") or not released(q, now):
            continue
        try:
            if spec["source"] == "bls":
                v, src = bls_value(spec, series), q["release"]["url"]
                how = f"BLS public data API, series {spec['series']}, {spec['period']} ({spec['calc']})"
            else:
                v, src = fomc_value(spec, meetings, get)
                how = "FOMC statement: change in the upper bound of the target range from the meeting before"
        except NeedsPerson as e:
            line = Problem(f"{q['id']}: {e}")
            line.fault = isinstance(e, ReadFault)
            problems.append(line)
            continue
        if v is None:
            waiting.append(q["id"])
            continue
        q["outcome"] = {"value": v, "answer": int(v >= q["threshold"]), "settled_on": now.astimezone(ET).date().isoformat(),
                        "source": src, "retrieved": now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                        "how": how + "; settled by scripts/settle_questions.py"}
        done.append(q["id"])
    return done, waiting, problems


def fill(text, outcomes):
    """Writes each outcome over that question's `"outcome": null`, leaving the rest of the hand-laid file as it is."""
    for i, o in outcomes.items():
        at = text.index(f'"id": "{i}"')
        k = text.index('"outcome": null', at)
        nxt = text.find('"id": "', at + 1)
        if nxt != -1 and k > nxt:
            raise ValueError(f"{i}: no empty outcome in its own entry")
        text = text[:k] + '"outcome": ' + json.dumps(o, ensure_ascii=False) + text[k + len('"outcome": null'):]
    json.loads(text)
    return text


def waiting_items(problems, qs):
    """Problems for a person, as items for scripts/waiting.py; each waits from its question's release date."""
    release = {q["id"]: q["release"]["date"] for q in qs}
    return [{"id": p.split(": ", 1)[0], "since": release[p.split(": ", 1)[0]], "what": p,
             "fix": "Settle it by hand from the release text in questions/questions.json, the way 3ffe54d did "
                    "(outcome.how starts 'by hand from the release text: ...'), or fix the reader if a page changed."}
            for p in problems]


def selftest():
    t = ROOT / "tests" / "official"
    series = off.parse_bls_api((t / "bls_api.json").read_text())
    assert series["LNS14000000"]["2026-M10"] == (4.1, True), series["LNS14000000"]
    gap = off.parse_bls_api('{"status":"REQUEST_SUCCEEDED","Results":{"series":[{"seriesID":"X","data":[{"year":"2025","period":"M10","value":"-"},{"year":"2025","period":"M09","value":"4.4"}]}]}}')
    assert gap == {"X": {"2025-M09": (4.4, False)}}, gap
    assert off.fomc_decision((t / "stmt_maintain.html").read_text()) == ("maintain", 3.75, 4.0)
    raise_ = "<p>The Committee decided to raise the target range for the federal funds rate to 4 to 4-1/4 percent.</p>"
    assert off.fomc_decision(raise_) == ("raise", 4.0, 4.25)
    # the Fed's usual wording for a change names its size first (statement of 2026-12-09)
    assert off.fomc_decision("The Committee decided to raise the target range for the federal funds rate by 1/4 percentage point to 4 to 4-1/4 percent, in support of") == ("raise", 4.0, 4.25)
    assert off.fomc_decision("The Committee decided to lower the target range for the federal funds rate by 1/2 percentage point to 3-1/2 to 3-3/4 percent") == ("lower", 3.5, 3.75)
    # an unreadable statement is a problem for a person, not a crash that stops every other question
    _, _, bad = settle([dict(q, outcome=None) for q in json.loads(QS.read_text())["questions"] if q["id"] == "2026-12-09-fomc-hike"],
                       {"2026-12-09-fomc-hike": {"source": "fomc", "meeting": "2026-12-09"}}, dt.datetime(2026, 12, 10, 9, 0, tzinfo=ET), {},
                       off.fomc_meetings((t / "fomc.html").read_text()), lambda u: "<p>nothing here</p>")
    assert bad and "could not be read" in bad[0], bad
    assert bad[0].fault, bad  # a reader fault fails the run at once; it never goes to the 3-day [waiting] issue
    meetings = off.fomc_meetings((t / "fomc.html").read_text())
    pages = {meetings[0][1]: (t / "stmt_maintain.html").read_text(),
             f"{off.FED}/newsevents/pressreleases/monetary20261209a.htm": raise_}
    get = lambda u: pages[u] if u in pages else (_ for _ in ()).throw(RuntimeError("HTTP Error 404: Not Found"))
    # a fake November print, the way BLS returns it on release day
    nov = {"LNS14000000": {"2026-M11": (4.2, True), "2026-M10": (4.1, False)},
           "CES0000000001": {"2026-M11": (159600.0, True), "2026-M10": (159520.0, False)},
           "CES0500000003": {"2026-M11": (37.15, True), "2026-M10": (37.00, False)},   # +0.405%: prints as 0.4
           "CUSR0000SA0": {"2026-M11": (331.500, True), "2026-M10": (330.000, False)}}  # +0.4545%: near the 0.45 edge
    # the live file with every outcome emptied: the test must keep passing after real questions settle
    qs = [dict(q, outcome=None) for q in json.loads(QS.read_text())["questions"]]
    auto = json.loads(AUTO.read_text())["questions"]
    before = dt.datetime(2026, 12, 4, 8, 35, tzinfo=ET)
    d, w, p = settle(json.loads(json.dumps(qs)), auto, before, nov, meetings, get)
    assert d == [] and w == [] and p == [], (d, w, p)  # 10 minutes after 08:30 not reached
    after = dt.datetime(2026, 12, 10, 9, 0, tzinfo=ET)
    q2 = json.loads(json.dumps(qs))
    d, w, p = settle(q2, auto, after, nov, meetings, get)
    got = {q["id"]: q["outcome"] for q in q2 if q["outcome"]}
    assert got["2026-12-04-jobs-unemployment"]["value"] == 4.2 and got["2026-12-04-jobs-unemployment"]["answer"] == 1
    assert got["2026-12-04-jobs-payrolls"]["value"] == 80.0 and got["2026-12-04-jobs-payrolls"]["answer"] == 0
    assert got["2026-12-04-jobs-earnings"]["value"] == 0.4 and got["2026-12-04-jobs-earnings"]["answer"] == 1
    assert got["2026-12-09-fomc-hike"]["value"] == 0.25 and got["2026-12-09-fomc-hike"]["answer"] == 1
    assert any("cpi-all-items" in x and "rounding edge" in x for x in p), p
    assert not any(x.fault for x in p), p  # a rounding edge only waits for a person
    assert any("cpi-core" in x for x in w), w  # core not printed yet in the fake data
    # a month that is no longer the newest is never settled automatically
    old = {"LNS14000000": {"2026-M11": (4.2, False), "2026-M12": (4.3, True)}}
    _, _, p = settle(json.loads(json.dumps(qs)), {"2026-12-04-jobs-unemployment": auto["2026-12-04-jobs-unemployment"]}, after, old, meetings, get)
    assert p and "no longer the newest" in p[0], p
    # a statement not yet published waits
    q3 = json.loads(json.dumps(qs))
    _, w, _ = settle(q3, {"2026-12-09-fomc-hike": auto["2026-12-09-fomc-hike"]}, dt.datetime(2026, 12, 9, 15, 0, tzinfo=ET), {}, meetings,
                     lambda u: pages[meetings[0][1]] if u == meetings[0][1] else (_ for _ in ()).throw(RuntimeError("HTTP Error 404: Not Found")))
    assert w == ["2026-12-09-fomc-hike"], w
    # the file keeps its layout; only the two outcomes change, and the result is what settle() produced
    raw = re.sub(r'"outcome": \{[^{}]*\}', '"outcome": null', QS.read_text())
    out = fill(raw, {k: got[k] for k in ("2026-12-04-jobs-unemployment", "2026-12-09-fomc-hike")})
    assert len(out.splitlines()) == len(raw.splitlines())
    new = {q["id"]: q["outcome"] for q in json.loads(out)["questions"]}
    assert new["2026-12-09-fomc-hike"] == got["2026-12-09-fomc-hike"] and new["2026-12-04-jobs-payrolls"] is None
    # every entry names a question that exists, and only questions not yet settled by hand get filled
    assert set(auto) <= {q["id"] for q in qs}, set(auto) - {q["id"] for q in qs}
    # the questions page says how an automatic result was reached, with the wording BLS's API terms require
    sys.path.insert(0, str(ROOT / "scripts"))
    import questions as qmod
    pages = {i: qmod.auto_note(got[i]) for i in ("2026-12-04-jobs-earnings", "2026-12-04-jobs-unemployment", "2026-12-09-fomc-hike")}
    assert qmod.BLS_CITE in pages["2026-12-04-jobs-earnings"] and "computed from the printed levels" in pages["2026-12-04-jobs-earnings"]
    assert qmod.BLS_CITE in pages["2026-12-04-jobs-unemployment"] and "computed" not in pages["2026-12-04-jobs-unemployment"]
    hand = qmod.auto_note({"settled_on": "2026-12-10", "how": "by hand from the release text: 'rose 0.2 percent'. The automatic reading stopped"})
    assert "by hand" in hand and "automatically" not in hand and "rose 0.2 percent" in hand, hand
    assert "FOMC statement" in pages["2026-12-09-fomc-hike"] and "Dec 10, 2026 (UTC)" in pages["2026-12-09-fomc-hike"] and "2026년 12월 10일(UTC)" in pages["2026-12-09-fomc-hike"]
    w = waiting_items(["2026-12-10-cpi-core: CUSR0000SA0L1E: 0.2448% is within 0.01 of a rounding edge; read the release text"],
                      [{"id": "2026-12-10-cpi-core", "release": {"date": "2026-12-10"}}])
    assert w[0]["id"] == "2026-12-10-cpi-core" and w[0]["since"] == "2026-12-10" and "rounding edge" in w[0]["what"], w
    print("settle questions selftest passed")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    data = json.loads(QS.read_text())
    auto = json.loads(AUTO.read_text())["questions"]
    now = dt.datetime.now(dt.timezone.utc)
    if "--waiting" in sys.argv:  # nothing waits unless a problem below says so
        pathlib.Path(sys.argv[sys.argv.index("--waiting") + 1]).write_text("[]\n")
    due = [q for q in data["questions"] if q["id"] in auto and not q.get("outcome") and released(q, now)]
    if not due:
        print("no question is due")
        return
    ids = sorted({auto[q["id"]]["series"] for q in due if auto[q["id"]]["source"] == "bls"})
    series = off.bls_series(ids, now.year) if ids else {}
    meetings = off.fomc_meetings(off.fetch(off.FOMC_CAL)) if any(auto[q["id"]]["source"] == "fomc" for q in due) else []
    done, waiting, problems = settle(data["questions"], auto, now, series, meetings, off.fetch)
    for i in done:
        o = next(q for q in data["questions"] if q["id"] == i)["outcome"]
        print(f"settled {i}: {o['value']} -> {'yes' if o['answer'] else 'no'}")
    for i in waiting:
        print(f"waiting {i}: not published yet")
    if done and "--dry-run" not in sys.argv:
        QS.write_text(fill(QS.read_text(), {q["id"]: q["outcome"] for q in data["questions"] if q["id"] in done}))
        subprocess.run([sys.executable, str(ROOT / "scripts" / "questions.py")], check=True)
    if problems:
        print("\nNeeds a person:\n" + "\n".join(problems))
        faults = [x for x in problems if x.fault]
        if "--waiting" not in sys.argv or faults:
            if faults:
                print("\nA page could not be read (a reader or source fault, so the run fails now):\n" + "\n".join(faults))
            sys.exit(1)
        # Only a person can finish these (rounding edge, revised or missing month): written for scripts/waiting.py
        # (one issue each), and the run stays green until it has waited too long. A reader fault never comes here.
        items = waiting_items(problems, data["questions"])
        pathlib.Path(sys.argv[sys.argv.index("--waiting") + 1]).write_text(json.dumps(items, indent=1) + "\n")


if __name__ == "__main__":
    main()
