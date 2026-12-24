#!/usr/bin/env bash
# Append-only guard: published records, alerts, rule versions, residual, theme, disclosure and Risk Factors preregistrations and reading marks, the disclosure mentions the page has shown, theme days, shadow/ciss.csv,
# theme test 1 sources, past cards, result and conditions method, test 1b data, conditions, link check and result,
# the company events' preregistration, test sample, marks and result, the log of company events the page has shown,
# the late reports' preregistration, past cases, test cases and result, the officer rules' preregistration, test sample, marks and result,
# forecasts and questions may be added but never changed or removed since BASE.
#   bash scripts/guard.sh BASE
# Run by guard.yml on pushes and pull requests, and by every workflow that commits, just before
# its push: a push made with the workflow token does not start guard.yml, so the check runs there.
set -euo pipefail
base="${1:-}"
cd "$(dirname "$0")/.."
if [ -z "$base" ] || ! git cat-file -e "$base^{commit}" 2>/dev/null; then echo "no base commit; skipping"; exit 0; fi
changed=$(git diff --name-only --diff-filter=MDRT "$base" HEAD -- records alerts 'rules/v*' 'residual/preregistration*.json' 'theme/preregistration*.json' 'research/riskdiff/preregistration*.json' 'research/disclosure/preregistration*.json' research/disclosure/reading_sample4.json research/disclosure/reading_marks4.json research/disclosure/universe4.json research/disclosure/results4.json 'research/riskdiff/addendum-*.json' research/riskdiff/reading_marks.json research/riskdiff/reading_sample.json research/riskdiff/diff.json research/riskdiff/results.json research/riskdiff/reading_marks2.json research/riskdiff/reading_sample2.json research/riskdiff/diff2.json research/riskdiff/results2.json theme/test1/sources theme/test1/fsr_cards.json theme/test1/result.json theme/test1/conditions-method.md theme/test1/series theme/test1/conditions.json theme/test1/link-check.json theme/test1/result-1b.json theme/test1/result-1b.md 'research/company/preregistration*.json' 'research/company/late_*.json' research/company/late_cases.csv research/company/late_test_cases.csv 'research/company/test*_*.json' 'research/company/officers_*.json' | grep -v '\.ots$' || true)
if [ -n "$changed" ]; then echo "Changed or removed:"; echo "$changed"; exit 1; fi
python scripts/forecast_math.py --guard "$base"
python scripts/questions.py --guard "$base"
python scripts/theme_rule.py --guard "$base"
python scripts/shadow_ciss.py --guard "$base"
python scripts/ticker_filings.py --guard "$base"
python scripts/company_events.py --guard "$base"
python scripts/company_odds.py --guard "$base"
echo "append-only guard passed against $(git rev-parse --short "$base")"
