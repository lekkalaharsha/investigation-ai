---
description: Pick and implement the next unchecked task from the build plan
---
1. Read `CLAUDE.md`, `docs/05_BUILD_PLAN.md`, and the latest entry in `docs/PROGRESS.md`.
2. Find the **first unchecked task** (`- [ ]`) in the earliest incomplete milestone. Do not skip ahead.
3. Read the FR IDs it lists in `docs/00_REQUIREMENTS.md` and the relevant parts of `02_ARCHITECTURE.md`, `03_DATA_MODEL.md`, `04_ANSWER_POLICY.md`, `07_GUARDRAILS.md`.
4. State a short plan: files, tests, how the AC will be proven.
5. Tests first for `app/core` (pure logic). Integrations get an interface + fake.
6. `make lint` and `make test` until green. Then the `/verify` checks.
7. Tick the task in `05_BUILD_PLAN.md`, update the traceability matrix in `06_TEST_PLAN.md`, add a PROGRESS.md entry.
8. Commit `<type>(<scope>): <task id> <summary>`.
9. Report: done, test results, next task ID. Stop unless `$ARGUMENTS` contains "continue".
