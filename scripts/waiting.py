#!/usr/bin/env python3
"""Things a scheduled run cannot finish without a person, kept as one open issue each.

A run that only waits for a person (a card forecast past its deadline with no outcome, a short
question whose number sits on a rounding edge) used to fail every time it ran, and every failed
scheduled run emails the owner: one task, five mails. Now the script that finds such an item writes
it to a file instead of failing, and this opens one issue per item (one mail), closes it once the
item is gone, and turns the run red again when an item has waited more than GRACE_DAYS since its
date. Real faults (a script error, a source that cannot be read, a bad number) still fail the run
at once; they never come here.

Item file (always written by that script, [] when nothing waits): a JSON list of {"id": "...", "what": "...", "since": "YYYY-MM-DD", "fix": "..."}.

  python scripts/waiting.py KIND FILE      sync the issues for KIND; exit 1 if one is overdue
                                           or the issues cannot be read or written
  python scripts/waiting.py --selftest
Needs GITHUB_TOKEN (issues: write) and GITHUB_REPOSITORY, as a workflow run has. Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import sys
import urllib.request

GRACE_DAYS = 3
PREFIX = "[waiting]"


def title(kind, item):
    return f"{PREFIX} {kind}: {item['id']}"


def overdue_on(item):
    return dt.date.fromisoformat(item["since"]) + dt.timedelta(days=GRACE_DAYS + 1)


def body(kind, item):
    return (f"{item['what']}\n\n**What to do:** {item['fix']}\n\n"
            f"Waiting since {item['since']}. The `{kind}` run stays green while this issue is open and turns red "
            f"from {overdue_on(item)} (UTC) if the item is still waiting. The run closes this issue by itself "
            f"once the item is done.\n\nOpened by `scripts/waiting.py`."
            + (f" cc @{os.environ['GITHUB_REPOSITORY_OWNER']}" if os.environ.get("GITHUB_REPOSITORY_OWNER") else ""))


def plan(kind, items, open_issues, today):
    """(items to open an issue for, issue numbers to close, overdue items) for one kind."""
    mine = {i["title"]: i["number"] for i in open_issues if i["title"].startswith(f"{PREFIX} {kind}: ")}
    wanted = {title(kind, x): x for x in items}
    to_open = [x for t, x in wanted.items() if t not in mine]
    to_close = sorted(n for t, n in mine.items() if t not in wanted)
    overdue = [x for x in items if today >= overdue_on(x)]
    return to_open, to_close, overdue


def api(method, path, data=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}", method=method,
                                 data=None if data is None else json.dumps(data).encode(),
                                 headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                          "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def sync(kind, items, today, call=api):
    issues = [i for i in call("GET", "/issues?state=open&per_page=100") if "pull_request" not in i]
    to_open, to_close, overdue = plan(kind, items, issues, today)
    for x in to_open:
        n = call("POST", "/issues", {"title": title(kind, x), "body": body(kind, x)})["number"]
        print(f"opened issue #{n}: {title(kind, x)}")
    for n in to_close:
        call("PATCH", f"/issues/{n}", {"state": "closed", "state_reason": "completed"})
        print(f"closed issue #{n}: no longer waiting")
    for x in items:
        print(f"waiting for a person since {x['since']}: {x['id']}: {x['what']}")
    for x in overdue:
        print(f"OVERDUE (more than {GRACE_DAYS} days): {x['id']}. {x['fix']}")
    return 1 if overdue else 0


def selftest():
    d = dt.date.fromisoformat
    a = {"id": "card-a forecast 1", "what": "deadline passed", "since": "2026-12-12", "fix": "fill in the outcome"}
    b = {"id": "q-b", "what": "rounding edge", "since": "2026-12-10", "fix": "settle by hand"}
    old = [{"title": f"{PREFIX} odds: gone", "number": 7}, {"title": f"{PREFIX} odds: card-a forecast 1", "number": 8},
           {"title": f"{PREFIX} settle: q-b", "number": 9}, {"title": "unrelated", "number": 10}]
    o, c, late = plan("odds", [a], old, d("2026-12-13"))
    assert o == [] and c == [7] and late == [], (o, c, late)          # already open: no second issue, no second mail
    o, c, late = plan("settle", [a, b], old, d("2026-12-13"))
    assert [x["id"] for x in o] == ["card-a forecast 1"] and c == [] and late == [], (o, c, late)
    assert plan("odds", [a], [], d("2026-12-15"))[2] == []           # three days after the date: still green
    assert plan("odds", [a], [], d("2026-12-16"))[2] == [a]          # the fourth day: red
    assert plan("odds", [], old, d("2026-12-16")) == ([], [7, 8], [])  # done: both odds issues close, settle's stay
    assert "2026-12-16" in body("odds", a) and "fill in the outcome" in body("odds", a)
    calls = []

    def fake(method, path, data=None):
        calls.append((method, path))
        if method == "GET":
            return old + [{"title": f"{PREFIX} odds: a pull request", "number": 11, "pull_request": {}}]
        return {"number": 12}
    assert sync("odds", [a], d("2026-12-13"), fake) == 0
    assert calls == [("GET", "/issues?state=open&per_page=100"), ("PATCH", "/issues/7")], calls  # a PR is never closed
    assert sync("odds", [a], d("2026-12-16"), fake) == 1
    print("waiting selftest passed")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    kind, path = sys.argv[1], pathlib.Path(sys.argv[2])
    if not path.exists():  # the script that writes it stopped early: say so rather than close open issues
        print(f"{path} was not written; the run that should list the waiting items did not finish")
        return 1
    items = json.loads(path.read_text())
    try:
        return sync(kind, items, dt.datetime.now(dt.timezone.utc).date())
    except Exception as e:  # cannot reach the issues: fail, so the waiting item is not silent
        print(f"could not read or write the waiting issues: {e}")
        for x in items:
            print(f"waiting for a person: {x['id']}: {x['what']}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
