# Kickoff prompts for Claude Code

## Before Session 1
`powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` → `python scripts/doctor.py`. Confirm `make bench-oracle` prints **OVERALL: PASS**.
Get PostgreSQL 16 zip binaries + a llama-server build + 2–3 GGUF models (see `docs/ENVIRONMENT.md`). Fill `docs/09_HACKATHON_RULES.md` §E with the registration form text.

## Session 1 — paste this first
```
You are building InvestigationAI from this starter kit. Read CLAUDE.md, then every file in docs/ in numeric order,
then config/*.yaml and benchmarks/README.md. Do not write code yet. The benchmarks are the acceptance tests.

1. Summarise the product in 5 lines and list the 10 riskiest technical decisions.
2. List anything in docs/ that is contradictory, ambiguous or missing, and propose a fix for each.
   Apply fixes to the docs only after I approve.
3. Confirm the milestone order in docs/05_BUILD_PLAN.md and the critical path if we only have 10 days.
Then stop and wait.
```

## Session 2+ — the build loop
```
/next
```
Review, then `/next continue` or give corrections. End of milestone: `/milestone M<n>`. Weekly / before submission: `/trace` and `/eval`.

## Useful one-off prompts
- **Model selection (M3.0):** "Run every candidate in config/models.yaml through the gold_qa set via llama-server. Report value accuracy by language, fabrication, refusal, p95 latency on this machine. Recommend one per hardware tier and write ADR-0002."
- **Real layouts:** "Here is a real (redacted) CDR header row from <operator>: <paste>. Add a layout profile, a parser test and a synthetic sample."
- **Tamil review:** "Export 20 gold questions + our answers per language into a sheet for a native reviewer with a 1–5 rubric."
- **Before demo:** "Act as the TN Police judging panel. Use the requirements-auditor agent, then walk the app as an IO and list the top 10 things that would lose us points."
