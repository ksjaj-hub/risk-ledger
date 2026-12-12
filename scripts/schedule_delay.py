#!/usr/bin/env python3
"""How late GitHub starts our scheduled runs.

GitHub may start a scheduled run late or skip it when busy. On 2026-12-12 the daily card check age run
(cron 06:17 UTC) had drifted from 14:50 on 12-04 to 23:28 on 12-11, and settle and calendar ran about
17 hours after their times, so "three times a weekday" was not true. This prints, for each workflow, how
late its scheduled runs of the last DAYS days started, and writes the same table to the run summary.
It only reports; it never fails a run.

The delay of a run is measured from the latest time in its own cron lines at or before the run started.
For a workflow with one daily line and delays under a day that is the true delay; for one with several
lines a day, or delays over a day, it is a lower bound (marked "at least").

  python scripts/schedule_delay.py            needs GITHUB_TOKEN (actions: read) and GITHUB_REPOSITORY
  python scripts/schedule_delay.py --selftest
Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import re
import statistics
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DAYS = 14
LATE_HOURS = 3


def crons(text):
    return re.findall(r'cron:\s*"([^"]+)"', text)


def matches(field, value):
    if field == "*":
        return True
    for part in field.split(","):
        lo, _, hi = part.partition("-")
        if int(lo) <= value <= int(hi or lo):
            return True
    return False


def latest_fire(lines, t):
    """The latest minute at or before t (UTC) that one of the cron lines names, looking back 8 days."""
    t = t.replace(second=0, microsecond=0)
    best = None
    for line in lines:
        minute, hour, dom, month, dow = line.split()
        for back in range(9):
            d = (t - dt.timedelta(days=back)).date()
            if not (matches(dom, d.day) and matches(month, d.month) and matches(dow, (d.weekday() + 1) % 7)):
                continue
            times = [dt.datetime.combine(d, dt.time(h, m), dt.timezone.utc)
                     for h in range(24) if matches(hour, h) for m in range(60) if matches(minute, m)]
            times = [x for x in times if x <= t]
            if times:
                best = max(best or times[-1], times[-1])
                break
    return best


def table(rows):
    """rows: (workflow, cron lines, run start times). Returns lines of a Markdown table."""
    out = ["| workflow | cron (UTC) | runs | median late | most late |", "|---|---|---|---|---|"]
    for name, lines, starts in rows:
        if not lines or not starts:
            continue
        late = [(s - latest_fire(lines, s)).total_seconds() / 3600 for s in starts if latest_fire(lines, s)]
        if not late:
            continue
        exact = len(lines) == 1 and len(lines[0].split()[1].split(",")) == 1 and max(late) < 24
        mark = "" if exact else "at least "
        flag = " ⚠" if max(late) >= LATE_HOURS else ""
        out.append(f"| {name} | {'; '.join(lines)} | {len(late)} | {mark}{statistics.median(late):.1f} h | "
                   f"{mark}{max(late):.1f} h{flag} |")
    return out


def api(path):
    req = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
                                 headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                          "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def main():
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=DAYS)).date().isoformat()
    rows = []
    for f in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        lines = crons(f.read_text())
        if not lines:
            continue
        try:
            runs = api(f"/actions/workflows/{f.name}/runs?event=schedule&per_page=100&created=%3E%3D{since}")["workflow_runs"]
        except Exception as e:  # a report only: say what could not be read and go on
            print(f"{f.name}: could not read its runs: {e}")
            continue
        starts = [dt.datetime.fromisoformat(r["run_started_at"].replace("Z", "+00:00")) for r in runs if r.get("run_started_at")]
        rows.append((f.stem, lines, starts))
    text = "\n".join([f"Scheduled runs of the last {DAYS} days: how late each started (⚠ = {LATE_HOURS} h or more)", ""] + table(rows))
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(text + "\n")
    return 0


def selftest():
    u = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc)
    assert crons('    - cron: "17 6 * * *"   # x\n    - cron: "7 3 * * 1-5"') == ["17 6 * * *", "7 3 * * 1-5"]
    assert latest_fire(["17 6 * * *"], u("2026-12-11T23:28:58")) == u("2026-12-11T06:17")
    assert latest_fire(["17 6 * * *"], u("2026-12-11T06:10")) == u("2026-12-10T06:17")
    # weekdays only: a Saturday run belongs to Friday's line (2026-12-12 is a Saturday)
    assert latest_fire(["47 13 * * 1-5"], u("2026-12-12T06:46")) == u("2026-12-11T13:47")
    # Tuesday to Saturday (2-6): a Monday run belongs to Saturday's line
    assert latest_fire(["17 6 * * 2-6"], u("2026-12-14T10:00")) == u("2026-12-12T06:17")
    # several lines: the latest of them
    assert latest_fire(["47 13 * * 1-5", "23 21 * * 1-5"], u("2026-12-11T22:00")) == u("2026-12-11T21:23")
    # a monthly line (day 6)
    assert latest_fire(["17 5 6 * *"], u("2026-12-06T15:00")) == u("2026-12-06T05:17")
    t = table([("card_age", ["17 6 * * *"], [u("2026-12-11T23:28"), u("2026-12-04T14:50")])])
    assert "| card_age | 17 6 * * * | 2 | 12.9 h | 17.2 h ⚠ |" in t, t
    t = table([("settle", ["47 13 * * 1-5", "47 15 * * 1-5"], [u("2026-12-11T15:50")])])
    assert "at least 0.1 h" in t[-1], t
    print("schedule delay selftest passed")


if __name__ == "__main__":
    raise SystemExit(selftest() if "--selftest" in sys.argv else main())
