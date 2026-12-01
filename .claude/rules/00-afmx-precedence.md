# AFMX project rules win over ECC

This repository carries the full ECC setup (`.claude/rules/ecc/`, `skills/`, `agents/`, `commands/`, hooks in
`settings.json`). ECC was written for general app codebases. Where an ECC rule, skill, agent or hook message
conflicts with the AFMX project rules below, the AFMX rule wins. Everything else in ECC applies as written.

Naming: the top-level `rules/` folder of this repository holds AFMX's published judgment rules (v1, v2, v3...).
`.claude/rules/` holds instructions for Claude. They are different things; never edit `rules/v*` to follow an ECC
coding rule.

## Conflicts and what to do

| ECC says | AFMX rule | Do this |
|---|---|---|
| "ALWAYS use parallel Task execution", use agents "PROACTIVELY", run the code-reviewer agent right after writing code (`rules/ecc/common/agents.md`, `development-workflow.md`, `testing.md`) | One-person project; subagents and workflows cost time and tokens | Do not start subagents, parallel agents or workflows on ECC's say-so. Start them only when the person asks, or when this file or a project skill asks. |
| Code review checklist decides merge readiness (`code-review.md`) | Before asking to merge, review the whole change yourself, fix what can be fixed, then send it to the project's standing pre-merge verification thread for an independent check | Use ECC checklists as input only. The merge question waits for the self-review and the independent verification. |
| No `Co-Authored-By` trailer; conventional-commit format (`git-workflow.md`) | Commits and PRs carry the attribution lines the session gives; existing commit style is short plain subjects such as `market check: ...`, `record: ...` | Always add the session's attribution lines. Conventional-commit prefixes are optional, not required. |
| 80% coverage, TDD first (`testing.md`) | This repository checks itself with `--selftest` / `--check` scripts run by `.github/workflows/guard.yml` | Keep those self-tests passing and add a self-test when changing arithmetic. Do not block work on a coverage number. |
| Immutability, refactor freely | Published records, alerts, rule versions and forecasts are append-only (`guard.yml` fails any change or removal under `records/`, `alerts/`, `rules/v*`, residual preregistrations, forecasts). `shadow/`, `research/` results and `docs/data.json` are written by scripts and workflows | Never modify or delete the append-only files, even to "clean up". Never hand-edit values in `shadow/`, `research/` results or `docs/data.json`; change the script and let it rewrite them. |
| Search for open-source projects to fork (`development-workflow.md`) | Scores and indicators rest on published papers and official indexes (Fed, ECB, OFR, BIS, BOJ...), checked by preregistered backtests | Do not adopt an outside indicator or score without that evidence. |

## Hooks in this repository

- The hooks write only outside the repository (`~/.claude/`, `~/.gateguard/`, `~/.local/share/ecc-homunculus/`).
  Never copy those logs into the repository: it is public.
- The format hooks (`post-edit-format`, `stop-format-typecheck`) rewrite edited JS/TS files with Prettier or Biome
  only when a formatter config exists. This repository has none. Do not add `.prettierrc`, `biome.json` or similar:
  the hooks would then rewrite page files such as `docs/*.js` at the end of each turn.
- GateGuard (`gateguard-fact-force`) denies the first edit of each file and any destructive shell command until
  facts are stated. State them and retry. It is not a reason to stop a scheduled job.
- Off switches, set in the environment or under `env` in `.claude/settings.json`:
  `ECC_HOOK_PROFILE=minimal` (lighter set), `ECC_GATEGUARD=off` (GateGuard only),
  `ECC_DISABLED_HOOKS=<id,id>` (named hooks).
