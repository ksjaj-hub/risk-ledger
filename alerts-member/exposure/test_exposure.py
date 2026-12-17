import unittest

from evaluate import binary, blank, evaluate
from validate import ROOT, load, validate


class ExposureTests(unittest.TestCase):
    def setUp(self):
        self.u = load(ROOT / "universe.json")
        self.docs = load(ROOT / "sources.json")
        self.candidates = load(ROOT / "candidates.json")
        self.rows = validate(self.u, self.docs, self.candidates)
        self.review = blank(self.u)

    def invalid(self):
        with self.assertRaises(ValueError):
            validate(self.u, self.docs, self.candidates)

    def synthetic_review(self):
        # Synthetic labels exercise arithmetic only.
        self.review.update(reviewer="fixture", independent=True)
        for row in self.review["labels"]:
            row.update(reference="D", evidence="fixture", reviewed_on=self.u["as_of"],
                       primary_support=False, material_error=False,
                       adjudication="D", rationale="fixture")

    def test_grades_stay_offline(self):
        # Unreviewed grades must not feed the site, alerts or any script outside this folder.
        repo = ROOT.parents[1]
        users = []
        for path in repo.rglob("*"):
            if (path.suffix in (".py", ".js", ".html", ".yml", ".json") and ".git" not in path.parts
                    and "node_modules" not in path.parts and ROOT not in path.parents
                    and path.is_file() and "candidates.json" in path.read_text(errors="ignore")):
                users.append(str(path.relative_to(repo)))
        self.assertEqual(users, [])

    def test_unreviewed(self):
        self.assertEqual(len(self.rows), 40)
        self.assertIsNone(evaluate(self.u, self.rows)["scores"])
        self.assertTrue(all(not r["reference"] for r in self.review["labels"]))
        with self.assertRaises(ValueError):
            evaluate(self.u, self.rows, self.review)

    def test_missing_pair(self):
        self.candidates.pop()
        self.invalid()

    def test_duplicate(self):
        self.candidates[-1] = self.candidates[0]
        self.invalid()

    def test_reserved(self):
        self.u["reserved"][0] = "AMD"
        self.invalid()

    def test_wrong_issuer(self):
        self.docs["AMD"]["url"] = self.docs["MSFT"]["url"]
        self.invalid()

    def test_invalid_host(self):
        self.docs["fed"]["url"] = "https://www.federalreserve.gov.invalid/doc"
        self.invalid()

    def test_cutoff(self):
        self.docs["fed"]["date"] = "2026-12-16"
        self.invalid()

    def test_missing_anchor(self):
        self.candidates[0]["sources"] = ["NVDA"]
        self.invalid()

    def test_no_self_approval(self):
        self.candidates[0]["status"] = "approved"
        self.invalid()

    def test_review_incomplete(self):
        self.synthetic_review()
        self.review["labels"][1]["reference"] = ""
        self.review["labels"][0]["adjudication"] = ""
        report = evaluate(self.u, self.rows, self.review)
        self.assertIsNone(report["scores"])
        self.assertEqual(len(report["unresolved"]), 2)

    def test_adjudication_requires_explanation(self):
        self.synthetic_review()
        self.review["labels"][0]["rationale"] = ""
        with self.assertRaises(ValueError):
            evaluate(self.u, self.rows, self.review)

    def test_empty_denominators(self):
        self.assertIsNone(binary(set(), set(), 1)["precision"]["rate"])
        self.synthetic_review()
        report = evaluate(self.u, self.rows, self.review)
        self.assertIsNone(report["scores"]["candidate"]["recall"]["rate"])
        self.assertEqual(report["scores"]["baseline"]["fp"], 5)

    def test_confusion_and_errors(self):
        self.synthetic_review()
        self.review["labels"][0].update(adjudication="B", primary_support=True)
        self.review["labels"][2].update(adjudication="A", material_error=True)
        report = evaluate(self.u, self.rows, self.review)
        scores = report["scores"]
        self.assertEqual(scores["candidate_by_reference"]["A"]["B"], 1)
        self.assertEqual(scores["primary_support"]["count"], 1)
        self.assertEqual(len(report["material_errors"]), 1)
        self.assertEqual(scores["candidate"]["recall"]["rate"], 0.5)
        self.assertEqual([scores["candidate"][k] for k in ("tp", "fp", "fn", "tn")],
                         [1, 8, 1, 30])


if __name__ == "__main__":
    unittest.main()
