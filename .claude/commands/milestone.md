---
description: Close a milestone — audit, review, real run
argument-hint: <milestone id e.g. M3>
---
Milestone: $ARGUMENTS
1. Every task of the milestone is ticked in `docs/05_BUILD_PLAN.md` and its AC has a passing test.
2. Run `/verify`.
3. Use the **code-reviewer** subagent on the diff since the previous milestone tag.
4. Use the **requirements-auditor** subagent for the FR IDs this milestone covers.
5. Fix every important finding; list nits.
6. Real run: `make dev`, use the synthetic `case_A` folder, confirm the milestone feature end-to-end through the UI/API. Paste the observed output summary.
7. `git tag $ARGUMENTS-done`; add a summary to `docs/PROGRESS.md`.
