#!/usr/bin/env python3
"""Keep research workflows from committing to a branch whose push did not touch their files.

Research workflows run on pushes to claude/** when their own files change, and commit their results
back to that branch. GitHub's paths filter cannot tell what a push changed when the push creates the
branch or is forced (a branch restarted from main), so every such workflow ran at once and stacked
unrelated data commits on the pull request (PR 74 on 2026-12-02, PR 79 on 2026-12-04).

Each of those workflows starts with a gate job that runs this script:
  - not a push (schedule, workflow_dispatch): run.
  - a push: run only if it changes a file listed under the workflow's push paths, leaving out
    files under .github/workflows/. An ordinary push is read from its before commit; a push that
    created the branch or was forced is read from the merge base with main.
Editing a workflow file alone no longer re-runs it from a push: a change to how a workflow commits
would otherwise make that very pull request collect data commits again. Run it by hand
(workflow_dispatch) when the workflow file itself must be tried.
The gate writes run=true or run=false to $GITHUB_OUTPUT; the work job needs it and runs only on true.

  python scripts/push_gate.py .github/workflows/x.yml   gate decision (inside GitHub Actions)
  python scripts/push_gate.py --check                   exit 1 if a workflow that commits on a
                                                        claude/** push lacks the gate
  python scripts/push_gate.py --selftest
Standard library only.
"""
import fnmatch
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
GATE_IF = "if: needs.gate.outputs.run == 'true'"


def push_block(text):
    """Lines of the `push:` trigger block under `on:` (indent 2), or [] if there is none."""
    lines, out, inside = text.splitlines(), [], False
    for line in lines:
        if re.match(r"^  push:\s*$", line):
            inside = True
            continue
        if inside:
            if line.strip() and len(line) - len(line.lstrip()) <= 2:
                break
            out.append(line)
    return out


def push_list(text, key):
    """The list under `key:` in the push block: paths: ["a", b] or a `- a` block list."""
    block = push_block(text)
    for i, line in enumerate(block):
        m = re.match(r"^\s+%s:\s*(.*?)\s*$" % key, line)
        if not m:
            continue
        if m.group(1).startswith("["):
            items = m.group(1).strip("[]").split(",")
        elif m.group(1):
            items = [m.group(1)]
        else:
            items = []
            for nxt in block[i + 1:]:
                item = re.match(r"^\s+-\s*(.+?)\s*$", nxt)
                if not item:
                    break
                items.append(item.group(1))
        return [s.strip().strip("'\"") for s in items if s.strip()]
    return []


def jobs(text):
    """{job name: [body lines]} for the top-level `jobs:` map."""
    out, name, inside = {}, None, False
    for line in text.splitlines():
        if re.match(r"^jobs:\s*$", line):
            inside = True
            continue
        if not inside:
            continue
        if line.strip() and not line.startswith(" "):
            break
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            name = m.group(1)
            out[name] = []
        elif name:
            out[name].append(line)
    return out


def kind(payload):
    if payload.get("created"):
        return "new branch"
    return "forced push" if payload.get("forced") else "push"


def decide(event, payload, workflow_paths, changed):
    """(run?, reason). changed: files the push changes (from the merge base with main for a new
    branch or a forced push, from the before commit otherwise)."""
    if event != "push":
        return True, "%s event: not a push, runs as before" % event
    watched = [p for p in workflow_paths if not p.startswith(".github/workflows/")]
    if not watched:
        return True, "workflow has no push paths outside .github/workflows to compare"
    hits = sorted(f for f in changed if any(fnmatch.fnmatchcase(f, p) for p in watched))
    if hits:
        return True, "%s that changes %s" % (kind(payload), ", ".join(hits))
    return False, "%s that changes none of %s: skipped" % (kind(payload), ", ".join(watched))


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def gate(workflow):
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    payload = {}
    if os.environ.get("GITHUB_EVENT_PATH"):
        payload = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    paths = push_list((ROOT / workflow).read_text(), "paths")
    changed = []
    if event == "push":
        if payload.get("created") or payload.get("forced"):
            main = (payload.get("repository") or {}).get("default_branch") or "main"
            base = git("merge-base", "origin/" + main, "HEAD")
        else:
            base = payload["before"]
        changed = git("diff", "--name-only", base, "HEAD").splitlines()
    run, reason = decide(event, payload, paths, changed)
    print("push gate:", reason)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write("run=%s\n" % ("true" if run else "false"))
    return 0


def problems(name, text):
    """What is missing for a workflow that commits back on a claude/** push."""
    branches = push_list(text, "branches")
    if not any(b != "main" for b in branches) or "git push" not in text:
        return []
    found, js = [], jobs(text)
    gate_job = js.get("gate")
    if gate_job is None:
        return ["%s: no gate job" % name]
    if not any("scripts/push_gate.py .github/workflows/%s" % name in l for l in gate_job):
        found.append("%s: gate job does not run scripts/push_gate.py .github/workflows/%s" % (name, name))
    if not any(l.strip() == "run: ${{ steps.gate.outputs.run }}" for l in gate_job):
        found.append("%s: gate job does not pass on its run output" % name)
    for job, body in js.items():
        if job == "gate":
            continue
        if not any(l.strip() == "needs: gate" for l in body):
            found.append("%s: job %s does not need the gate" % (name, job))
        if not any(l.strip() == GATE_IF for l in body):
            found.append("%s: job %s does not wait for run == 'true'" % (name, job))
    return found


def check():
    found = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        found += problems(path.name, path.read_text())
    for p in found:
        print("FAIL", p)
    if found:
        return 1
    print("push gate check passed: every workflow that commits on a claude/** push has the gate")
    return 0


SAMPLE = '''name: sample
on:
  workflow_dispatch:
  push:
    branches: ["claude/**"]
    paths: ["scripts/x.py", "research/*/stage.txt"]
permissions:
  contents: write
jobs:
  gate:
    runs-on: ubuntu-latest
    outputs:
      run: ${{ steps.gate.outputs.run }}
    steps:
      - id: gate
        run: python3 scripts/push_gate.py .github/workflows/sample.yml
  run:
    needs: gate
    if: needs.gate.outputs.run == 'true'
    runs-on: ubuntu-latest
    steps:
      - run: git push origin "HEAD:${{ github.ref_name }}"
'''


def selftest():
    paths = push_list(SAMPLE, "paths")
    assert paths == ["scripts/x.py", "research/*/stage.txt"], paths
    assert push_list(SAMPLE, "branches") == ["claude/**"]
    assert list(jobs(SAMPLE)) == ["gate", "run"]
    assert push_list("on:\n  push:\n    branches: [main]\n", "branches") == ["main"]
    assert push_list("on:\n  push:\n    branches:\n      - 'claude/**'\n      - main\n", "branches") == ["claude/**", "main"]
    # Not a push: unchanged behaviour.
    assert decide("schedule", {}, paths, [])[0]
    assert decide("workflow_dispatch", {}, paths, [])[0]
    # An ordinary push runs when it changes a watched file, not otherwise.
    assert decide("push", {"forced": False}, paths, ["scripts/x.py"])[0]
    assert not decide("push", {"forced": False}, paths, ["docs/index.html"])[0]
    # Editing only the workflow file does not run it (this pull request's own case).
    own = paths + [".github/workflows/sample.yml"]
    assert not decide("push", {}, own, [".github/workflows/sample.yml", "scripts/push_gate.py"])[0]
    assert decide("push", {}, [".github/workflows/sample.yml"], [])[0]
    # The PR 79 case: branch restarted from main, pushed with force, touches none of the paths.
    assert not decide("push", {"forced": True}, paths, ["scripts/settle_questions.py", "questions/questions.json"])[0]
    assert not decide("push", {"created": True}, paths, [])[0]
    # A research session's first push that really changes its stage file still runs.
    assert decide("push", {"created": True}, paths, ["research/own/stage.txt"])[0]
    assert decide("push", {"forced": True}, paths, ["scripts/x.py"])[0]
    # The check finds a gate that is missing or not wired.
    assert problems("sample.yml", SAMPLE) == []
    assert problems("sample.yml", SAMPLE.replace("    needs: gate\n", "")) == ["sample.yml: job run does not need the gate"]
    assert problems("sample.yml", SAMPLE.replace("    if: needs.gate.outputs.run == 'true'\n", "")) == [
        "sample.yml: job run does not wait for run == 'true'"]
    no_gate = SAMPLE.split("  gate:")[0] + "  run:" + SAMPLE.split("  run:\n", 1)[1]
    assert problems("sample.yml", no_gate) == ["sample.yml: no gate job"], problems("sample.yml", no_gate)
    assert problems("other.yml", SAMPLE) == [
        "other.yml: gate job does not run scripts/push_gate.py .github/workflows/other.yml"]
    # Workflows that push only on main, or never commit, are out of scope.
    assert problems("m.yml", SAMPLE.replace('"claude/**"', '"main"')) == []
    assert problems("n.yml", SAMPLE.replace("git push", "echo")) == []
    print("push_gate selftest passed")
    return 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    if "--check" in sys.argv:
        return check()
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    return gate(sys.argv[1])


if __name__ == "__main__":
    sys.exit(main())
