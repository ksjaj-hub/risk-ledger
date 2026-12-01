#!/usr/bin/env python3
"""Daily check that the waitlist and weekly-signup form still saves answers.

The page posts to the Google Form with mode "no-cors", so the browser cannot see whether the answer was
saved and always says it was. This check runs where the answer can be seen (GitHub Actions) and fails
loudly when the form is closed, gone, or no longer has the question the page writes to.

  python scripts/waitlist_check.py             # live: read the form, then send one marked test answer
  python scripts/waitlist_check.py --selftest  # offline: the form address and question id match the page

The test answer is "healthcheck@afmx.invalid | healthcheck | run=...". worry_index.py ignores it (the second
field is neither "waitlist" nor "remove"), and .invalid can never receive mail. Standard library only.
"""
import os, re, sys, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = [ROOT / "docs" / "alerts.html", ROOT / "docs" / "index.html"]
TEST_ROW = "healthcheck@afmx.invalid | healthcheck | run={run}"


def form_from_pages():
    """(form address, question id) that the pages post to; every page must agree."""
    found = set()
    for p in PAGES:
        s = p.read_text(encoding="utf-8")
        for u in re.findall(r'https://docs\.google\.com/forms/d/e/[\w-]+/formResponse', s):
            ids = set(re.findall(r'entry\.(\d+)', s))
            found |= {(u, i) for i in ids}
    if len(found) != 1:
        raise SystemExit(f"expected one form address and one question id across the pages, found {sorted(found)}")
    return found.pop()


def fetch(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "afmx-waitlist-check"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, r.geturl(), r.read().decode("utf-8", "replace")


def live():
    url, qid = form_from_pages()
    status, final, body = fetch(url.replace("/formResponse", "/viewform"))
    problems = []
    if status != 200:
        problems.append(f"form page answered {status}")
    if "closedform" in final or "closedform" in body:
        problems.append("the form is closed to new answers")
    if qid not in body:
        problems.append(f"question entry.{qid} that the pages write to is no longer on the form")
    if not problems:
        row = TEST_ROW.format(run=os.environ.get("GITHUB_RUN_ID", "local"))
        status, final, body = fetch(url, urllib.parse.urlencode({f"entry.{qid}": row}).encode())
        if status != 200 or "closedform" in final:
            problems.append(f"sending a test answer got {status} at {final}")
    if problems:
        print("WAITLIST NOT SAVING: " + "; ".join(problems))
        print("People who sign up see 'You are on the waitlist' but nothing is stored. Fix the form or the page now.")
        return 1
    print(f"form open, question entry.{qid} present, test answer accepted")
    return 0


def selftest():
    url, qid = form_from_pages()
    assert url.endswith("/formResponse") and qid.isdigit()
    sys.path.insert(0, str(ROOT / "scripts"))
    import worry_index
    assert worry_index.parse_answer(TEST_ROW.format(run="1")) is None, "the test answer must not count as a signup"
    print("selftest ok")
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else live())
