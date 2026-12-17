"""Produce a blank independent review or compare adjudicated labels offline."""
import argparse
import json
from pathlib import Path

from validate import ROOT, check_text, day, index, load, pairs, pilot, require

GRADES = ("A", "B", "C", "D")
POSITIVE = ("A", "B")


def blank(universe):
    return {
        "ledger_commit": universe["ledger_commit"],
        "reviewer": "", "independent": False,
        "labels": [
            dict(symbol=s, event=e, reference="", evidence="", reviewed_on="",
                 primary_support=None, material_error=None, adjudication="", rationale="")
            for s, e in pairs(universe)
        ],
    }


def ratio(numerator, denominator):
    return {"count": numerator, "total": denominator,
            "rate": numerator / denominator if denominator else None}


def binary(predicted, truth, size):
    tp = len(predicted & truth)
    return {"tp": tp, "fp": len(predicted - truth), "fn": len(truth - predicted),
            "tn": size - len(predicted | truth),
            "precision": ratio(tp, len(predicted)), "recall": ratio(tp, len(truth))}


def evaluate(universe, rows, review=None):
    keys = pairs(universe)
    proposed = {k for k in keys if rows[k]["grade"] in POSITIVE}
    baseline = {k for k in keys if rows[k]["previously_named"]}
    result = {
        "pairs": len(keys),
        "grade_counts": {g: sum(r["grade"] == g for r in rows.values()) for g in GRADES},
        "candidate_issuers": ratio(len({s for s, e in proposed}), len(universe["companies"])),
        "added_candidates": sorted(proposed - baseline),
        "recheck_baseline": sorted(baseline - proposed),
        "reviewed": ratio(0, len(keys)), "scores": None,
    }
    if review is None:
        return result

    require(review["ledger_commit"] == universe["ledger_commit"], "Different ledger snapshot")
    require(review["independent"] is True, "Independent review required")
    check_text(review, "reviewer")
    labels = index(review["labels"], keys)
    final = {}
    open_issues = []
    errors = []
    for key, row in labels.items():
        reference = row["reference"]
        if reference == "":
            open_issues.append(key)
            continue
        require(reference in GRADES, f"Invalid reference {key}")
        check_text(row, "evidence", "reviewed_on")
        require(day(row["reviewed_on"]) >= day(universe["as_of"]), "Review predates pilot")
        require(type(row["material_error"]) is bool, f"Assess material error for {key}")
        require(type(row["primary_support"]) is bool, f"Check primary support for {key}")
        if row["material_error"]:
            errors.append(key)
        decision = row["adjudication"]
        if decision:
            require(decision in GRADES, f"Invalid adjudication {key}")
            check_text(row, "rationale")
        elif rows[key]["grade"] != reference:
            open_issues.append(key)
            continue
        final[key] = decision or reference
    result.update(reviewed=ratio(len(final), len(keys)), unresolved=sorted(open_issues),
                  material_errors=sorted(errors))
    if open_issues:
        return result

    truth = {k for k in keys if final[k] in POSITIVE}
    matrix = {pred: {actual: 0 for actual in GRADES} for pred in GRADES}
    for k in keys:
        matrix[rows[k]["grade"]][final[k]] += 1
    result["scores"] = {
        "primary_support": ratio(sum(labels[k]["primary_support"] for k in proposed), len(proposed)),
        "candidate_by_reference": matrix,
        "candidate": binary(proposed, truth, len(keys)),
        "baseline": binary(baseline, truth, len(keys)),
        "false_positives": sorted(proposed - truth),
        "false_negatives": sorted(truth - proposed),
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--blank", action="store_true")
    group.add_argument("--review", type=Path)
    args = parser.parse_args()
    if args.blank:
        # Read only the manifest so the reviewer sees no candidate grades.
        result = blank(load(ROOT / "universe.json"))
    else:
        universe, _, rows = pilot()
        result = evaluate(universe, rows, load(args.review) if args.review else None)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
