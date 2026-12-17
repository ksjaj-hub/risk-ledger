# Company exposure pilot

For a blind review, read only [criteria.md](criteria.md) and [universe.json](universe.json)
before recording judgments. Avoid the proposal files, later PR descriptions and reports.
Use Python 3.10+ from this directory. No third-party packages are required.

## Independent pass

Run `python -B evaluate.py --blank`. This prints the manifest's 40 pairs without
reading the proposals. Save the JSON as a private working copy with a UTF-8
editor. Keep private review notes and reviewer details out of the public repository.
Use a reviewer alias. Set `independent` to true only for an independent pass.

For each row, enter the reference grade, evidence with a primary URL and locator
where available, and the review date (YYYY-MM-DD). Leave uncertain grades blank.
Freeze this first pass before comparing it with the proposal. Preserve the original.

## Reconciliation

Use a second copy. For each pair, set `primary_support` to whether primary evidence
supports the proposed link and `material_error` to whether the proposal has a
material error. Use JSON booleans. When grades differ, record a final reference
grade in `adjudication` and explain the decision in `rationale` after resolving the
disagreement. An unresolved disagreement blocks final scoring.

```sh
python -B validate.py
python -B test_exposure.py
python -B evaluate.py
python -B evaluate.py --review reviewed.json
```

The validator checks the local snapshot, pair coverage, dates, issuer paths,
source references and pending status. It cannot check document meaning, later
amendments, counterevidence, reviewer independence or live URL availability.
The default evaluation shows only candidate counts and baseline differences.
The `reviewed` count includes only completed, reconciled pairs. Scores stay null
until every pair is reconciled. An undefined rate is null. Matrix rows are proposed
grades and columns are final reference grades. Report errors alongside scores.

Results do not authorize any mapping or delivery. Use the protocol's manual
gates. Never treat synthetic test labels as review data.
