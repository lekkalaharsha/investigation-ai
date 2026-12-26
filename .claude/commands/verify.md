---
description: Run quality gates and guardrail checks before marking work done
---
Run each step; report a pass/fail table. Never mark a task done if a step fails.
1. `make lint` and `make test`.
2. Outbound-network check — any hit outside tests is a FAIL (only loopback calls to llama-server, in `app/llm/`):
   `grep -rnE "requests\.|aiohttp|urllib\.request|httpx" backend/app --include=*.py | grep -v "app/llm/" || true`
   `grep -rnE "https?://" backend/app frontend/src --include=*.py --include=*.ts --include=*.tsx | grep -vE "127\.0\.0\.1|localhost|w3\.org" || true`
3. Bind check: `grep -rnE "0\.0\.0\.0" backend/app || true` must be empty.
4. Evidence write check — review every hit: `grep -rnE "os\.(remove|rename|unlink)|shutil\.(move|rmtree)" backend/app || true`
5. Audit immutability: `UPDATE audit_log`, `DELETE FROM audit_log`, `TRUNCATE` may appear only in the blocking trigger/migration.
6. Case content in logs: inspect logging calls for question/answer/row variables.
7. Policy: `make bench-oracle` must PASS; once the product exists run `make eval-qa`.
8. Every FR touched has a test listed in `docs/06_TEST_PLAN.md`.
9. No `.env`, `data/`, `models/` or real files staged: `git status --porcelain`.
10. Summarise PASS/FAIL per step with file:line for failures.
