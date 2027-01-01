# EvalForge audit log

Branch `audit/evalforge-fixes`, started 2026-12-29 (sandbox clock). Each step records PASS, FIXED, BLOCKED or OPEN with the exact command that proves it. Results are from this sandbox run only; nothing below is copied from earlier documentation. The branch was merged to `main` by PR #2 (squash merge, `1bcd59b`). Hosted CI was green on the branch and on `main`. Counts in sections 1 to 9 are the values measured at the time of each step and are historical; the final counts are in section 10 (rerun on the final commit).

## Environment

- Linux sandbox, Python 3.12.13 venv, Node v24.24.0, npm 11.4.2. No Docker.
- Services run through a local harness instead of Docker Compose: `bash /projects/sandbox/run/with-stack.sh [--api] [--worker] -- '<cmds>'`. It starts PostgreSQL 17 on 127.0.0.1:15452, Redis 7.2.5 on 127.0.0.1:16382, runs `alembic upgrade head`, optionally starts the API (`uvicorn` on 127.0.0.1:18090) and a Celery worker with beat, runs the commands, then stops everything. The sandbox kills background processes at the end of each tool call, so every stack-dependent check runs inside one harness call.
- Harness quirk: piping the harness output (`with-stack.sh ... | tail`) hangs at teardown because a started service keeps the pipe open. Redirect to a file instead (`with-stack.sh ... > log 2>&1`).
- Probe scripts used below live outside the repository in `/projects/sandbox/run/probes/` (they are throwaway drivers, not product code). Logs are in `/projects/sandbox/run/logs/`.
- `GEMINI_API_KEY` was supplied only as an inline environment prefix on individual commands. It is shown below as `GEMINI_API_KEY=<redacted>`. After every live run, `grep -rl` for the key prefix over the repository, harness logs and probe logs returned no matches.

## Summary

| # | Step | Result |
|---|---|---|
| 1 | Backend pytest (baseline) | PASS, 44 passed |
| 2 | SDK pytest | PASS, 1 passed |
| 3 | Ruff | PASS |
| 4 | Web `npm ci`, lint, typecheck, vitest, build | PASS |
| 5 | `scripts/demo.py`, run twice | PASS |
| 6 | README SDK example | PASS |
| 7 | `evalforge` CLI commands and exit codes 0/1/2 | PASS |
| 8 | `scripts/demo_regression_cli.py` | PASS |
| 9 | `scripts/benchmark.py`, `benchmark_import.py`, `benchmark_api.py` | PASS |
| 10 | Import edge cases (empty, malformed, oversized CSV/JSONL) | PASS except non-finite numbers, FIXED (F1) |
| 11 | Non-finite JSON numbers in request bodies | FIXED (F1) |
| 12 | Production `validate_environment` and missing env vars | PASS except live request limit, FIXED (F3) |
| 13 | Provider errors, 429, timeouts (controlled) | PASS |
| 14 | Duplicate registration, repeated runs, cancel, retry | PASS |
| 15 | Rate limiting | PASS, with an OPEN design finding (S1) |
| 16 | Gemini ListModels and README model claim | PASS, claim supported |
| 17 | Gemini live demo (`scripts/live_gemini_demo.py`) | PASS |
| 18 | Secret scan, working tree and full git history | PASS |
| 19 | `pip-audit`, `npm audit` | PASS |
| 20 | Auth, membership and project isolation | PASS |
| 21 | Input validation review | FIXED (F1, F2), notes below |
| 22 | Backend pytest after fixes, CI layout, `alembic check`, OpenAPI sync | PASS, 65 passed |
| 23 | Docker Compose flow from README | BLOCKED (no Docker in sandbox) |
| 24 | Playwright e2e | PASS, 14 passed (section 8, rerun in section 10) |
| 25 | UI/UX pass, 3 widths, a11y checks | FIXED (section 8) |
| 26 | S1 login bucket shared behind the web proxy | FIXED (section 9) |
| 27 | S2 login timing difference for unknown emails | FIXED (section 9); 409 on duplicate registration kept |
| 28 | `live_gemini_demo.py` without API / failing run | FIXED (section 9a) |
| 29 | README/docs claims without code or evidence | FIXED or relabelled (section 11) |
| 30 | Full rerun from an empty database | PASS except Docker (section 10) |
| 31 | Gemini live demo, final rerun | PASS (section 10) |
| 32 | Hosted deployment | Out of scope. Local Docker Compose and offline fixture provider (section 16). |

## 1. Automated suites (baseline, before any change)

**1. Backend pytest: PASS.** 44 passed, 1 warning (`StarletteDeprecationWarning` from `fastapi.testclient` about `httpx`).
```sh
bash /projects/sandbox/run/with-stack.sh --api --worker -- 'cd apps/api && pytest -q -p no:cacheprovider -v'
```

**2. SDK pytest: PASS.** 1 passed.
```sh
. /projects/sandbox/run/env.sh && cd packages/sdk-python && pytest -q
```

**3. Ruff: PASS.** `All checks passed!` for both commands.
```sh
ruff check apps/api ; ruff check .
```

**4. Web: PASS.** `npm ci` reported 0 vulnerabilities, `eslint .` and `tsc --noEmit` produced no output, vitest 1 file / 1 test passed, `next build` compiled routes `/`, `/_not-found` and `/api/[...path]`. The web app uses Next.js 16.5.3 (`apps/web/package.json`).
```sh
cd apps/web && npm ci && npm run lint && npm run typecheck && npm run test && npm run build
```

## 2. Documented flow

All of section 2 ran in one harness call: `bash /projects/sandbox/run/with-stack.sh --api --worker -- 'bash /projects/sandbox/run/probes/flow.sh > /projects/sandbox/run/logs/flow1.log 2>&1'`. The individual commands are listed per step.

**5. Seed demo: PASS.** `python scripts/demo.py` printed `Precision fixture COMPLETED 0.9`, `Economy fixture COMPLETED 0.6`, `Regression: ['PASS', 'FAIL']`. A second run against the same database also exited 0 and created a second, independent pair of runs and gates (repeat runs are safe).

**6. README SDK example: PASS.** The README snippet run verbatim with a scoped project key (`EVALFORGE_API_KEY`, `EVALFORGE_PROJECT_ID` from `POST /projects/{pid}/api-keys`) printed a version ID; version number 1 with 1 case.
```sh
python /projects/sandbox/run/probes/readme_sdk.py
```

**7. CLI: PASS.** Run with `EVALFORGE_URL=http://localhost:18090` and the scoped key.

| Command | Observed | Exit |
|---|---|---|
| `evalforge --json datasets list` | 4 datasets | 0 |
| `evalforge --json experiments status RUN` | `COMPLETED`, 80 success | 0 |
| `evalforge --json experiments results RUN` | 80 items | 0 |
| `evalforge export RUN --output results.json` | file with 80 items, run `COMPLETED` | 0 |
| `evalforge --json experiments wait RUN` | `COMPLETED` | 0 |
| `evalforge --json datasets upload DATASET up.csv --format csv` | new version number 2 | 0 |
| `evalforge --json experiments run run.json` | `QUEUED` | 0 |
| `evalforge --json regression check BASELINE POLICY PRECISE_RUN` | `PASS` | 0 |
| `evalforge --json regression check BASELINE POLICY ECONOMY_RUN` | `FAIL` | 1 |
| `evalforge --json regression check nope POLICY RUN` | `HTTP 404: {"detail":"Resource not found"}` | 2 |
| `evalforge --url http://127.0.0.1:1 --json regression check a b c` | `Connection failed` | 2 |
| `env -u EVALFORGE_API_KEY evalforge datasets list` | `Set EVALFORGE_API_KEY and EVALFORGE_PROJECT_ID` | 2 |

INCONCLUSIVE was not produced live. `packages/sdk-python/src/evalforge/cli.py` returns `0 if status == "PASS" else 1`, so INCONCLUSIVE exits 1 as the README states (code inspection).

**8. Regression CLI script: PASS.** `python scripts/demo_regression_cli.py` printed `PASS exit 0`, `FAIL exit 1` and exited 0. With `--block` it exited 1 as designed.

**9. Benchmarks: PASS.** Sandbox numbers (fixture provider, synthetic inputs; they measure pipeline throughput only):

- `PYTHONPATH=apps/api python scripts/benchmark.py`: token F1 at 84,177 / 98,550 / 97,993 cases/s for 100 / 1,000 / 10,000 cases.
- `python scripts/benchmark_import.py`: 1,000-case async import accepted in 0.023 s, published (`COMPLETED`) in 0.321 s.
- `python scripts/benchmark_api.py`: 100 cases at concurrency 1 in 1.64 s (61.2 cases/s); 100 at concurrency 4 in 0.91 s (109.4 cases/s); 1,000 at concurrency 4 in 9.92 s (100.8 cases/s), summary 0.129 s, self-comparison 0.736 s, trace ingestion 12.9 ms mean; two parallel 1,000-case runs in 9.69 s (206.5 cases/s combined); grouped status query 0.797 ms execution.

Decision: `benchmark_import.py` and `live_gemini_demo.py` overwrite `docs/benchmark-import-job.json` and `docs/gemini-live-run.json`. Those files were restored to their committed versions after each run so the sandbox run does not silently replace published evidence. The sandbox results are recorded here instead.

## 3. Edge cases

Driver: `bash /projects/sandbox/run/with-stack.sh -- 'python /projects/sandbox/run/probes/edge.py > /projects/sandbox/run/logs/edge1.log 2>&1'` (in-process `TestClient` against real PostgreSQL and Redis).

**10. Imports.**

| Input | Before | After fix |
|---|---|---|
| Empty JSONL | 422 `Import contains no cases` | same |
| Empty CSV | 422 `CSV requires unique headers including id and input` | same |
| Header-only CSV | 422 `Import contains no cases` | same |
| CSV without `input` column | 422 headers message | same |
| CSV row with an extra column | 422 `Invalid case at row 2` | same |
| CSV invalid JSON in `tags` | 422 `Invalid case at row 2` | same |
| CSV field of 200,000 characters | 422 `Malformed CSV or field exceeds parser limit` | same |
| CSV unterminated quote | 422 same message | same |
| JSONL array line, garbage line | 422 `Invalid case at row 1` | same |
| JSONL duplicate IDs | 422 `Duplicate case identifier at row 2` | same |
| JSONL content over 5,000,000 characters | 422 `string_too_long` | same |
| Unknown format `xml` | 422 `literal_error` | same |
| JSONL `"metadata":{"v":NaN}` or `Infinity` | **500** | 422 `Invalid case at row 1` (F1) |
| Async import job with a `NaN` row | worker raised `DataError`, job stuck `RUNNING` | job `FAILED` with row error (F1) |
| JSONL input containing `\u0000` | 201 | 201 (accepted; columns are `json`, not `jsonb`) |

**11. Non-finite numbers in request bodies: FIXED (F1).** Before: `POST .../datasets/{id}/versions` with `NaN` in `metadata`, `POST .../policies` with `"maximum_p95_latency_ms": Infinity`, and `POST .../traces` with `NaN` in `data` each returned HTTP 500. After: 422 `Non-finite numbers (NaN, Infinity) are not allowed`.

**12. Production configuration: PASS, one FIXED (F3).** Driver: `bash /projects/sandbox/run/probes/envcheck.sh` (imports `evalforge_api.main` under `env -i` with fake values).

| Environment | Result |
|---|---|
| `EVALFORGE_ENV=staging` | RuntimeError `EVALFORGE_ENV must be development or production` |
| production, nothing set | RuntimeError about non-demo database credentials |
| production, demo DB password or a 5-character password | same RuntimeError |
| production, no `REDIS_URL` | RuntimeError `Production requires explicit REDIS_URL` |
| production, `WEB_ORIGIN=http://...` | RuntimeError `Production requires an HTTPS WEB_ORIGIN` |
| production, all valid | imports |
| production, `EVALFORGE_LIVE_REQUEST_LIMIT=lots` | **imported**, then every live run creation would raise `ValueError` (500). After fix: RuntimeError at startup (F3) |
| development, no variables | imports |

**13. Provider errors: PASS.** Covered by existing controlled-HTTP tests that passed in step 1: `tests/test_hardening.py::test_gemini_and_provider_errors` (timeout, 429 with retry count, malformed JSON, empty candidates) and `tests/test_providers.py` (HTTP 400/429/503, connection errors, truncation, empty output, retry). Live provider failure paths were not forced against the real Gemini API to save free-tier quota.

**14. Registration, repeated runs, cancel: PASS.**
- Duplicate registration: 409 `Resource conflicts with an existing record`, also for the same email in upper case. Wrong password: 401. 5-character password: 422.
- Repeated `scripts/demo.py`: see step 5.
- Cancel (`python /projects/sandbox/run/probes/cancel.py` inside the harness with API and worker): a 2,000-case fixture run cancelled after 1 s ended `CANCELLED` with 70 success, 1,930 skipped, 0 pending (all 2,000 accounted for). Cancelling again returned `CANCELLED` unchanged. Retrying the cancelled run returned 202 and a new `QUEUED` run.

**15. Rate limiting: PASS, with open finding S1.** `python /projects/sandbox/run/probes/ratelimit.py` (after a 61 s pause so earlier logins expired): 30 failed logins returned 401, attempts 31 to 35 returned 429 `Request rate limit exceeded`.

## 4. Gemini

**16. README model claim: PASS (supported).** `GEMINI_API_KEY=<redacted> python /projects/sandbox/run/probes/listmodels.py` returned 75 models. `models/gemini-3.5-flash-lite` is listed with display name `Gemini 3.5 Flash Lite` and supports `generateContent`. A direct `generateContent` call to it returned HTTP 200 with text `OK`. `providers.py` builds `https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`, and `scripts/live_gemini_demo.py`, `scripts/judge_calibration.py` and the tests use `gemini-3.5-flash-lite`. The README's "Gemini 3.5 Flash-Lite" matches the model ID; the hyphen differs from Google's display name only cosmetically.

**17. Live demo: PASS.**
```sh
GEMINI_API_KEY=<redacted> bash /projects/sandbox/run/with-stack.sh --api --worker -- 'python scripts/demo.py > /dev/null 2>&1; python scripts/live_gemini_demo.py' > /projects/sandbox/run/logs/gemini1.log 2>&1
```
Run `COMPLETED`, 2 success. Answers `30` and `12`; exact match mean 1.0; custom rubric judge mean 1.0 over 2 judgments; latency 505 ms and 1,231 ms (mean 868 ms); 43 and 44 tokens; configured price 0, so cost 0.0 (billing not verified). Repeated after the fixes with the same command: `COMPLETED`, 2 success, exact match 1.0, rubric 1.0, mean latency 2,531 ms.

## 5. Security

**18. Secret scan: PASS.** No matches in the working tree or in `git log -p --all` (26 commits on the branch before the squash, scanned 2026-12-30 after the review fixes). Rescanned after the merge on `origin/main` (`1bcd59b`, 13 commits): `git log -p origin/main | grep -c 'Ab8RN6'` printed 0. Patterns checked: Google (`AIza…`, `AQ.…`), OpenAI/Anthropic (`sk-…`, `sk-ant-…`), GitHub (`ghp_…`, `github_pat_…`), Slack, AWS (`AKIA…`), PEM private keys, or EvalForge tokens (`ef_…`/`efs_…` of real length):
```sh
git grep -nIE "$PATTERN" -- . ; git log -p --all | grep -nE "$PATTERN"
```
The only environment file ever committed is `.env.example` with empty provider keys and the documented local default `evalforge-local-dev`. That default and the synthetic test passwords in `apps/web/e2e/cancel.spec.ts` and `scripts/validate_deployment.ps1` are intentional fixtures; production mode rejects the demo database password (step 12) and the demo account.

**19. Dependency audit: PASS.**
- `pip-audit -r apps/api/requirements.txt --progress-spinner off`: `No known vulnerabilities found`.
- `cd apps/web && npm audit` and `npm audit --omit=dev`: `found 0 vulnerabilities`.
- Note: auditing the whole sandbox venv flags `pip 25.0.1` (PYSEC-2026-3721, fixed in 26.2.0). That is the sandbox tool, not a project dependency.

**20. Auth and isolation: PASS** (edge probe, step 3 driver):
- Another user's project datasets/providers, workspace members and audit log: 404.
- Project-scoped API key: `GET /workspaces` and `POST .../api-keys` return 403 `Session required`; another project returns 404; a revoked key returns 401 (existing `test_isolation_and_versioning`).
- Workspace member (non-owner): can read project datasets (200); listing API keys and inviting members return 404 (owner only). Non-member invite: 404. Inviting an unknown email: 404. Invalid role: 422. Duplicate membership: 409.
- Creating a run in project B that references project A's provider ID: 404.
- Code review: every project route goes through `security.project`, `scoped`/`ensure_project` or `version`, which check membership and the key's project. Tokens are stored as SHA-256 digests, passwords with Argon2. Provider hosts are fixed strings.

**21. Input validation: FIXED (F1, F2).** Unknown fields (422 `extra_forbidden`), over-long names (422), `limit=0` (422), non-object preview variables (422) and `runs?q=%` (200, empty) behave correctly. Defects F1 and F2 are described below.

### Open findings (recorded, not fixed here)

- **S1, shared login rate-limit bucket behind the web proxy: FIXED in section 9.** The text of the original finding: `main.py` keyed the auth limit by `request.client.host`, and the Next proxy forwarded only `Authorization` and `Content-Type`, so all browser users shared one 30-per-minute bucket.
- **S2, account enumeration, timing part: FIXED in section 9.** The 409 on duplicate registration is kept (a registration form needs it) and remains an enumeration channel on open deployments. Production mode closes registration by default.
- **README "Recorded verification" counts are stale.** README and `docs/TESTING.md` cite 32 backend tests; `STATUS.md` cites 42. This run measured 44 before and 65 after the fixes. Corrected in section 11.
- **Docker Compose flow BLOCKED.** `docker compose up -d --build --wait`, `make test` and the production compose file could not be run because the sandbox has no Docker. The same services were exercised through the harness instead.

## 6. Fixes

### F1. NaN/Infinity reach PostgreSQL and cause HTTP 500 or a stuck import job

- **Symptom.** `POST .../datasets/{id}/import` with `{"metadata":{"v":NaN}}` returned 500. The same value in `.../versions`, `.../policies`, `.../traces` or `"max_cost": Infinity` on `.../runs` returned 500. An async import job containing such a row made the worker raise `sqlalchemy.exc.DataError` and left the job `RUNNING`; the 30-second recovery sweep (`worker.recover`) would requeue it indefinitely.
- **Root cause.** Python's `json.loads`, used by Starlette for request bodies and by `imports.parse_records`, accepts the non-standard tokens `NaN`, `Infinity` and `-Infinity`. Pydantic accepted them in free-form `dict` fields and in float fields that only had a lower bound (`ge=0`), including the string `"inf"`. PostgreSQL `json` columns reject these tokens at insert time, and no handler maps `DataError`.
- **Fix.** `apps/api/evalforge_api/imports.py` parses records with `parse_constant` that rejects the tokens, so the row gets the usual `Invalid case at row N` error and async jobs end `FAILED`. `apps/api/evalforge_api/schemas.py` sets `allow_inf_nan=False` on the shared `Strict` base and adds a before-validator that rejects non-finite floats anywhere in the input, which covers nested `metadata`, `json_schema`, trace `data` and span `arguments`.
- **Regression tests.** `apps/api/tests/test_audit_regressions.py`: `test_import_rejects_non_finite_json_numbers`, `test_import_job_with_non_finite_number_fails_cleanly`, `test_request_bodies_reject_non_finite_numbers`, `test_run_rejects_infinite_cost_budget`.

### F2. Gemini providers with invalid model IDs were accepted

- **Symptom.** `POST .../providers` with `{"kind":"gemini","model":"../../x"}` returned 201. Every case of a run using it then failed with `Invalid Gemini model identifier`.
- **Root cause.** The model ID rule existed only in the adapter (`providers.generate`), not in `ProviderInput`.
- **Fix.** `GEMINI_MODEL` regex moved to `schemas.py`; `ProviderInput` validates Gemini model IDs at creation (422) and `providers.py` reuses the same pattern, so the two checks cannot drift. The URL was never at risk because the adapter check already blocked `/`.
- **Regression tests.** `test_gemini_provider_rejects_invalid_model_at_creation` (4 cases) and the positive control `test_gemini_provider_accepts_listed_model`.

### F3. Invalid `EVALFORGE_LIVE_REQUEST_LIMIT` passed startup

- **Symptom.** With `EVALFORGE_LIVE_REQUEST_LIMIT=lots` the API started; every live run creation would then raise `ValueError` in `configuration.live_request_limit()` (HTTP 500).
- **Root cause.** `validate_environment()` did not check the variable.
- **Fix.** `validate_environment()` now requires a positive integer when the variable is set, in both modes.
- **Regression tests.** `test_invalid_live_request_limit_fails_at_startup` (`lots`, `0`, `-5`, `1.5`) and `test_valid_live_request_limit`.

### Proof that the tests fail without the fixes

Before changing source code, the new test file alone gave `19 failed, 2 passed` (the two passes are the positive controls):
```sh
bash /projects/sandbox/run/with-stack.sh -- 'cd apps/api && pytest -q -p no:cacheprovider tests/test_audit_regressions.py'
```

## 7. Verification after fixes

**22. PASS.**
```sh
bash /projects/sandbox/run/with-stack.sh --api --worker -- 'cd apps/api && pytest -q -p no:cacheprovider'
#   65 passed, 1 warning
bash /projects/sandbox/run/with-stack.sh --api --worker -- 'PYTHONPATH=apps/api pytest -q -p no:cacheprovider apps/api/tests packages/sdk-python/tests'
#   66 passed (CI layout from .github/workflows/ci.yml)
bash /projects/sandbox/run/with-stack.sh -- 'cd apps/api && alembic check'
#   No new upgrade operations detected.
ruff check apps/api packages/sdk-python
#   All checks passed!
cd apps/api && python -c "import json; from evalforge_api.main import app; print(json.load(open('../../docs/openapi.json')) == app.openapi())"
#   True (the fixes do not change the published OpenAPI contract, so apps/web/app/contract.ts needs no regeneration)
```
After the fixes, the edge probe, `scripts/demo.py`, `scripts/demo_regression_cli.py` (`PASS exit 0`, `FAIL exit 1`) and the live Gemini demo were rerun in one harness call and all passed. The web app has no changes in this step; its step 4 results stand.

## 8. UI/UX pass (FEAT-002)

Environment: no Docker. API, worker, Postgres and Redis ran through `/projects/sandbox/run/with-stack.sh --api --worker`; the web app ran as `next start` on port 13000 with `API_URL` pointing at the API, all inside one tool call. Browser: Playwright Chromium headless shell 143 (`npx playwright install chromium` worked, no `--with-deps` needed). Seed: `python scripts/demo.py` (demo user, project "Evaluation lab").

**Design direction (decision).** The stylesheet already layered three themes. The last one, "Evaluation studio" (light paper surface, deep teal ink, Georgia headings, flat 4px panels, top navigation), is the one that renders, so I kept it as the single direction and did not restyle. Fixes only add accessibility, feedback and touch-target rules, appended to `apps/web/app/globals.css`.

**Screenshots.** `cd apps/web && node scripts/audit_screenshots.mjs before|after` writes `{before,after}-{375,768,1440}-<screen>.png` plus `<phase>-overflow.json` to `apps/web/.audit-screenshots/` by default (git-ignored; pass an output directory as the second argument to change it). The screenshots were captured, then removed from the repo to keep history small. They are not attached anywhere (GitHub's REST API cannot upload images to PR comments); regenerate them with the command above. Screens (18 per width): login, login-error, the 11 sections, experiment-detail, new-experiment-dialog, and empty-overview/datasets/experiments (a fresh account). Full-page PNGs, 110 files, 13 MB total. The two commits that added and removed them still hold the PNGs on the branch, but the squash merge of PR #2 kept them out of `main` history.

| # | Step | Result |
|---|------|--------|
| 23 | Screenshots before any change, 3 widths | PASS (54 images). `before-overflow.json`: no page-level horizontal overflow at any width. |
| 24 | Layout at 375/768/1440 | PASS, no layout break found by eye or by an element-level overflow check. Top nav is a horizontal scroller at 375px and clipped items had no visual cue. FIXED: fade mask on the right edge, scroll snapping, active item scrolled into view, 44px tall targets, 16px input font (no iOS zoom). |
| 25 | Keyboard and focus | FIXED. No skip link (added `Skip to content` to `#main`). Focus ring missing on `pre`, `summary`, links (added, lighter ring on the dark sidebar). Scrollable `<pre>` blocks (Settings) were not keyboard reachable (axe `scrollable-region-focusable`), now `tabIndex=0`. |
| 26 | Landmarks and labels | FIXED. Sidebar `aside` and `nav` had no accessible names (`Workspace`, `Sections`). Every input/select/textarea is asserted to have a label or aria-label in the new test; none were missing. |
| 27 | Contrast | PASS. axe (wcag2a/aa, 2.1) reports no `color-contrast` violations on login or any of the 11 sections at 3 widths. Placeholder text set to the muted token. |
| 28 | Form feedback | FIXED. Login showed no progress: the button now reads `Signing in…` / `Creating account…`, the form has `aria-busy`, email/password have `autocomplete`, and the 10 character minimum is shown as a hint. Successful create/save actions had no confirmation: a `role=status` notice `Saved.` now appears (cleared on navigation). The existing `Error: Invalid credentials` text is unchanged. |
| 29 | Empty states | FIXED. An empty project showed `Average latency: — ms` and `Estimated cost: — USD`; unavailable values now read `Not available` (AGENTS.md: null means unavailable). Empty lists keep their guidance text. |
| 30 | Loading and error states | PASS, unchanged: `Loading workspace…` (`role=status`) and `role=alert` errors already exist. The 503 `Evaluation API unavailable` path in the proxy route was not exercised in the browser. |
| 31 | Screenshots after, 3 widths | PASS (54 images), `after-overflow.json` shows 0 px overflow. |

**Regression tests** (`apps/web/e2e/ui.spec.ts`, new dev dependency `@axe-core/playwright` 4.14.1, 10 tests). Run against the unfixed build (before any source change), 9 of 10 failed and 1 passed (`1 passed`, `9 failed` in the line reporter; the axe results of the section tests were masked there by the missing `Sections` nav name, so the contrast and `pre` findings come from the later runs). After the fixes the file passes:
- login: autocomplete attributes, no overflow (page and element level), zero axe violations at 375/768/1440
- all 11 sections at 375/768/1440: every control labelled, no horizontal overflow, zero axe violations (this caught the `pre` scroll-region bug after the first fix round)
- experiment dialog at 375px: labelled, no overflow, no axe violations
- keyboard: skip link first, visible 2px focus ring on the next tab stops
- empty account: `Not available`, `Saved.` notice
- login busy state

Note: the `package-lock.json` diff is larger than the one added dependency because the local npm version drops `libc` fields from optional platform packages. Nothing in the dependency versions changed.

**Verification.**
```sh
cd apps/web && npm run lint && npm run typecheck && npm run test && npm run build   # all pass (vitest 9 tests in 3 files)
bash /projects/sandbox/run/with-stack.sh --api --worker -- "bash /projects/sandbox/run/audit_ui.sh 'npx playwright test --reporter=line --workers=1'"
#   14 passed (the 4 existing specs, unmodified, plus the 10 new tests)
```
(`audit_ui.sh` is a local helper outside the repo: it runs `scripts/demo.py`, starts `next start`, runs the given command and stops the server.)

Not done: no light/dark screenshot matrix (dark theme is covered only by the existing `audit.spec.ts` overflow check); `README.md` and `docs/TESTING.md` do not yet mention `e2e/ui.spec.ts`.

## 9. S1 and S2 (FEAT-003)

**Decision (S1), superseded by section 14.** The text and commands in this paragraph and the proof block below describe the first implementation (`EVALFORGE_TRUST_PROXY` and `X-EvalForge-Client-IP`), which has since been removed. The web proxy now sends the client address in `X-EvalForge-Client-IP` (`apps/web/app/clientIp.ts`: last `X-Forwarded-For` entry, else `X-Real-IP`; the proxy builds a fresh header set, so a client-sent `X-EvalForge-Client-IP` is never forwarded). The API (`client_address` in `apps/api/evalforge_api/main.py`) uses it only when `EVALFORGE_TRUST_PROXY=true` and the value parses as an IP address; otherwise the TCP peer address is used. Reasons: a default-on header would let anyone who can reach the API directly pick a fresh bucket per request and bypass the limit, so it is opt-in. The last `X-Forwarded-For` entry is the one the nearest reverse proxy appended, so a client-supplied prefix (`6.6.6.6, real`) is ignored. Alternatives rejected: reading the first entry (spoofable), trusting the header always (bypass), disabling the auth limit behind the proxy (removes brute-force protection). Defaults: `compose.production.yml` sets `true` (production already requires a TLS reverse proxy in front of web, and the API port is not published); `compose.yml` and `.env.example` set `false` (the local web port has no reverse proxy, so local browser users keep sharing one bucket, which is a known local-only limitation). Documented in `docs/DEPLOYMENT.md` under "Client IP and login rate limit".

**Decision (S2).** Login now always runs one Argon2 verification (against `DUMMY_HASH` for unknown emails), removing the cheap timing signal. Duplicate registration still returns 409; changing that would break the registration form's error message and is not safe to remove cheaply.

**Regression tests** (`apps/api/tests/test_audit_regressions.py`, 4 new, plus 3 vitest cases in `apps/web/app/clientIp.test.ts`). Run against the previous `main.py`: `test_forwarded_client_ip_separates_login_buckets_when_proxy_trusted` and `test_login_verifies_a_hash_for_unknown_emails` fail (`assert 429 == 401`, `no attribute 'DUMMY_HASH'`), 23 others pass. The other two are guards and pass before and after by design: `test_forwarded_client_ip_is_ignored_unless_trusted` (31 spoofed addresses still hit 429) and `test_invalid_forwarded_client_ip_falls_back_to_peer`.

**End-to-end proof through the real Next proxy** (`/projects/sandbox/run/probes/proxy_ip.sh`, 31 bad logins as forwarded client A, then client B):
```sh
EVALFORGE_TRUST_PROXY=true  bash /projects/sandbox/run/with-stack.sh --api --worker -- "bash /projects/sandbox/run/audit_ui.sh 'bash /projects/sandbox/run/probes/proxy_ip.sh'"
#   client A last 3: 401 401 429 | client B first: 401 | spoofed-prefix 'client A' still limited: 429
EVALFORGE_TRUST_PROXY=false bash /projects/sandbox/run/with-stack.sh --api --worker -- "bash ..."
#   client A last 3: 429 429 429 | client B first: 429 (the header is ignored, shared bucket as before)
```
Not verified: behaviour behind a real TLS reverse proxy (none in the sandbox); the setting assumes the proxy overwrites or appends to `X-Forwarded-For`.

### 9a. Features added (gaps closed)

| Feature | Gap observed | Test |
|---|---|---|
| `scripts/live_gemini_demo.py`: clear exit when the API is unreachable, non-zero exit with the per-case errors when the run is not `COMPLETED`, and `docs/gemini-live-run.json` is no longer overwritten by a failed run | Without a server-side `GEMINI_API_KEY` the script overwrote the committed live-result JSON with an error report and ended on a bare `AssertionError`; an unreachable API produced a raw `httpx.ConnectError` traceback | `apps/api/tests/test_scripts.py` (2 tests, both fail on the old script with `AttributeError: no attribute 'run'`) |
| README section "Without Docker" | The only documented run path was Docker; the Redis 7 requirement (Redis 6 fails on `EXPIRE ... NX`) appeared nowhere outside `compose.yml` | docs only; steps match the commands used in this audit |

Considered and not added: a dev-stack helper script (the Compose file is the supported path), changes to `scripts/*.py` import ordering (`ruff check scripts` reports 9 style findings that CI does not check).

## 10. Final rerun from zero (FEAT-003)

The sandbox PostgreSQL data directory was deleted and re-created with `initdb` (as the mapped unprivileged user, same `unshare` approach as `with-stack.sh`), then role and database `evalforge` created. This is sandbox-only data. All commands run inside `with-stack.sh`, output redirected to a file.

| Step | Command | Result |
|---|---|---|
| Migrations | harness `alembic upgrade head` on the empty database, then `alembic check` | PASS, `No new upgrade operations detected.` |
| Demo seed, twice | `python scripts/demo.py` | PASS, Precision 0.9 and Economy 0.6, regression `['PASS', 'FAIL']` |
| README SDK example, CLI (`datasets list`, `experiments status/results/wait`, `export`, upload, config run) | `/projects/sandbox/run/probes/flow.sh` | PASS |
| CLI regression exit codes | `evalforge regression check ...` | PASS: 0 on PASS, 1 on FAIL, 2 on bad id, unreachable server and missing env |
| `scripts/demo_regression_cli.py` and `--block` | | PASS (exit 0 and 1 as designed) |
| `scripts/benchmark.py`, `benchmark_import.py`, `benchmark_api.py` | | PASS (outputs discarded, `docs/*.json` restored) |
| Cancel and retry; rate limit | probes `cancel.py`, `ratelimit.py` | PASS: `CANCELLED`, retry 202; first 429 at attempt 31 |
| Backend pytest | `cd apps/api && pytest -q` | PASS, 101 passed (historical: 71 before the proxy-hops work) |
| CI layout | `PYTHONPATH=apps/api pytest -q apps/api/tests packages/sdk-python/tests` | PASS, 102 passed (historical: 72) |
| SDK | `pytest -q packages/sdk-python/tests` | PASS, 1 passed |
| Lint | `ruff check apps/api packages/sdk-python` | PASS |
| Offline demo | `python apps/api/offline_demo.py` | PASS (expected failing gate shown) |
| Web | `cd apps/web && npm run lint && npm run typecheck && npm run test && npm run build` | PASS, vitest 9 passed in 3 files (historical: 4) |
| Playwright | `with-stack.sh ... audit_ui.sh 'npx playwright test --reporter=line --workers=1'` | PASS, 14 passed |
| Gemini live | `GEMINI_API_KEY=<redacted> bash with-stack.sh --api --worker -- 'python scripts/demo.py; python scripts/live_gemini_demo.py'` | PASS: `COMPLETED`, 2 success, exact match 1.0, rubric 1.0, latency 2,562 ms and 3,321 ms (mean 2,942 ms), 87 tokens, cost 0.0 (billing not verified). Returned `30` and `12` from model `gemini-3.5-flash-lite`. |
| Docker Compose, `make test`, production overlay, `scripts/validate_deployment.ps1` | | BLOCKED, no Docker in the sandbox |

The live run is a genuine new result, but `docs/gemini-live-run.json` was restored to the committed publication result (latency there is from a different run) so that the committed record is not silently replaced; this run's figures are recorded here only. Latency varies by account and time of day. `grep -rl` for the key prefix over the repository and the harness logs found no matches, and error output was passed through a redaction filter.

## 11. README claims not supported by code or evidence

| Claim | Where | Finding | Action |
|---|---|---|---|
| "32 passing tests, 87% statement coverage" | README, `docs/TESTING.md`, `STATUS.md` | Measured 102 in the CI layout (101 in `apps/api`; earlier stages measured 65, 71 and 72); coverage not measured here | Kept as publication figure, labelled "not re-measured", measured counts added |
| "42 tests" | `STATUS.md` (older update) | Superseded by the audit paragraph at the top | Historical heading added to the 2026-12-20 section |
| "Four Playwright workflows, one frontend unit test" | README, `docs/TESTING.md` | 14 Playwright tests and 9 vitest tests now | Updated with both numbers |
| "Latest measured local performance" on "Windows 11 host with Linux Docker containers" | `docs/TESTING.md` | Not reproducible here (Linux, no Docker); the audit did not compare numbers | Heading and text relabelled "Historical, not reproduced" |
| Throughput, latency, fault recovery, deployment validation figures | README "Recorded verification" | Same hardware limitation; fault injection and deployment validation need Docker | Added a sentence that they were not reproduced by the audit |
| Run path | README "Run locally" | Docker only; Redis 7 requirement undocumented | "Without Docker" section added |
| "Gemini 3.5 Flash-Lite" | README | Supported: ListModels lists `models/gemini-3.5-flash-lite`, live run succeeded | None |
| "Python 3.12+" | README | `apps/api/Dockerfile` and CI use 3.12 and the sandbox ran 3.12.13; the SDK declares `>=3.11` and was only tested on 3.12 | None (3.11 untested) |
| Live Gemini "about 906 ms mean latency" | README, `docs/gemini-live-run.json` | This audit measured 2,942 ms mean on the same two cases; latency depends on account and time | Left as the recorded historical sample; the new figure is in section 10 |

## 12. Screenshots index

The screenshots were captured, then removed from the repo to keep history small. They are not attached anywhere and can be regenerated with `apps/web/scripts/audit_screenshots.mjs`. File names the script writes: `before-{375,768,1440}-<screen>.png` and `after-{375,768,1440}-<screen>.png` for login and the 11 sections (54 images at each stage plus overflow reports `before-overflow.json`, `after-overflow.json`). Generator, writing to the git-ignored `apps/web/.audit-screenshots/`: `apps/web/scripts/audit_screenshots.mjs`. Details in section 8.

## 13. Remaining BLOCKED or not done

- Docker Compose, `make test`, the production overlay, deployment validation, and resilience were verified in the 2026-12-30 Docker follow-up below.
- OpenAI and Anthropic live calls are out of scope: owner has no budget for paid APIs. Gemini free tier is the supported live provider. Controlled-response adapter tests remain in the suite.
- The Docker follow-up verified a one-hop chain for nginx, Traefik and Caddy. Multi-hop chains retain unit and TestClient coverage. Both proxy settings must match the deployment.
- No dark-theme screenshot matrix; Node `npm audit` was run once (section 5), not repeated after the final dependency state.
- Coverage percentage not re-measured.
- Hosted deployment is out of scope. EvalForge runs locally with Docker Compose and the offline fixture provider (section 16).

## 14. Trusted proxy hops (replaces the S1 setting)

**Problem.** The first S1 fix trusted a single `X-EvalForge-Client-IP` header behind a boolean, which cannot describe a CDN plus reverse proxy chain and trusted the header from any peer once enabled.

**Change.** `EVALFORGE_TRUSTED_PROXY_HOPS` (integer, default 0) and `EVALFORGE_TRUSTED_PROXY_CIDRS` (comma separated CIDRs, default empty). The API reads `X-Forwarded-For` only when the TCP peer is inside the CIDRs and hops is at least 1. The client is the entry `hops` places from the right. Hops count the reverse proxies in front of the web service that append to the header; the web proxy forwards the chain unchanged. A short chain, an invalid selected entry or an untrusted peer falls back to the TCP peer address, and leading entries are never read, so spoofed prefixes have no effect. Invalid configuration (negative or non-numeric hops, malformed CIDRs) stops the API at startup. `EVALFORGE_TRUST_PROXY` and `X-EvalForge-Client-IP` were removed because the alias could not be made safe; the old variable is ignored. Details and 1, 2 and 3 hop examples: `docs/DEPLOYMENT.md`.

**Review follow-up (2026-12-30).** (1) The web route no longer falls back to `X-Real-IP`; a caller can set it, and it would have become a one entry chain trusted at hops 1. (2) The auth bucket key is now `rate_limit_key(client_address)`: IPv6 addresses count per /64 and IPv4-mapped IPv6 counts as IPv4. (3) `docs/DEPLOYMENT.md` no longer says nothing a client sends can select its bucket. The guarantee holds only when hops match the chain and each proxy appends to or overwrites `X-Forwarded-For`. The Caddy sentence was corrected to say Caddy replaces untrusted incoming values. nginx and Traefik settings were added from their documented behaviour, not run here. (4) Weak guard tests got positive controls, and new tests cover IPv6 /64, IPv4-mapped addresses, and the web route attaching the header to the upstream fetch (`apps/web/app/api/[...path]/route.test.ts`). Still not tested: a real proxy chain. A /64 limit also means one busy IPv6 site or carrier NAT shares a bucket; that trade-off was accepted.

**Evidence.** `apps/api/tests/test_client_ip.py` (24 tests) and adapted S1 tests in `apps/api/tests/test_audit_regressions.py`; `apps/web/app/clientIp.test.ts`. The 8-failure check against the previous `client_address` was made before the review follow-up and was not repeated. Final counts are in section 10.

## 16. Deployment

**Hosted deployment is out of scope.** EvalForge will stay local with Docker Compose and the offline fixture provider. Public HTTPS, hosted account provisioning, and live evaluation at 375px and 1440px are outside this scope.

### Historical hosting research

**Provider findings.** Fetched 2026-12-30 from the linked pages. Costs are only those stated on those pages. Lines marked "estimate" are my arithmetic, not a measurement.

| Provider | Facts from the page | Verdict |
|---|---|---|
| Render ([free](https://render.com/docs/free)) | Free types are Static Site, Web Service, Postgres and Key Value only. Other service types, such as Background Worker, do not support Free instances. Free web services spin down after 15 minutes without traffic (about 1 minute to wake). Free Postgres expires after 30 days (deleted after 14 more), 1 GB, no backups. Free Key Value is in-memory and loses data on restart. | Not viable. No free worker type, web services sleep, Postgres expires. |
| Fly.io ([pricing](https://docs.fly.io/about/pricing)) | New account gets $1 credit without a card, expiring in 7 days. The $5/month usage credit applies only after a card is added. shared-cpu-1x: 256 MB $2.19/month, 512 MB $3.69/month, 1 GB $6.70/month. Managed Postgres Developer $4/month. | Needs a card. 3 machines at 512 MB (web, API, worker with beat) are $11.07/month, plus $4 Postgres, about $15/month before the $5 credit. Redis 7 needs a separate source. |
| Koyeb ([FAQ](https://www.koyeb.com/docs/faqs/pricing)) | One free web service (512 MB, 0.1 vCPU) and one free Postgres limited to 5 hours of active time. Card required, with a $29 pre-authorization hold. | Not viable. Card, one service, 5 active Postgres hours. |
| Railway ([free plan](https://docs.railway.com/reference/pricing/free-trial)) | $0 plan without a card, $5 usage credit per month, 1 project with up to 3 services of at most 1 vCPU and 0.5 GB each. Services and databases sleep when idle and stop when the credit is used. Always-on needs Hobby at $5/month. | Not viable free. Needs 5 components against a 3-service cap. Hobby is $5/month plus usage. |
| Upstash Redis ([pricing](https://upstash.com/pricing/redis)) | Free: 250 MB, 500K commands per month, 1 database. Pay as you go $0.20 per 100K commands. | Size fits. Estimate: Celery with beat and polling issues commands continuously, so 500K per month could be used up within days. Celery needs the TCP `rediss` endpoint, not REST. |
| Neon ([plans](https://neon.com/docs/introduction/plans)) | Free: 100 CU-hours per project, 1 GB storage, scale to zero after 5 minutes, no card stated. | Suitable for Postgres alone. Estimate: a worker holding a connection keeps compute awake, and 0.25 CU always on is about 180 CU-hours per month, above the 100 allowed. |
| Oracle Always Free ([FAQ](https://www.oracle.com/cloud/free/)) | Credit or debit card required for identity verification (no prepaid or virtual cards). Idle accounts may be reclaimed. Capacity is limited. | Could host everything on one VM for $0, but needs the owner's card and manual signup. |
| Vercel Hobby | Not re-fetched. | Web app only. Not deployed alone. |

**Options considered in the original audit.** Monthly costs reflect the pages cited above.

| Option | Monthly cost | Needs |
|---|---|---|
| A. Oracle Always Free VM with Docker Compose | $0 | Owner's card and signup |
| B. Fly.io, 3 x 512 MB machines plus Developer Postgres, Redis from Upstash free or a 256 MB Fly machine ($2.19) | about $15.07 before the $5 credit (estimate for the sum; plus $2.19 if Redis runs on Fly) | Owner's card |
| C. Railway Hobby | $5 plus usage | Owner's account |
| D. Any single VPS | Not researched, no price quoted | Owner's account |

**What was added instead.** `docs/DEPLOYMENT.md` has a full runbook for a VM with Compose behind a TLS reverse proxy (secrets with `openssl rand`, `EVALFORGE_TRUSTED_PROXY_HOPS` and `EVALFORGE_TRUSTED_PROXY_CIDRS`, registration closed, Alembic through the API start command, the exact `celery -A evalforge_api.worker worker -B --loglevel=INFO --concurrency=2` worker command, health checks, backups) and a short Fly.io variant. The runbook has not been executed against a real host. `scripts/create_private_user.py` creates a private account while registration is closed. It reads the password only from `EVALFORGE_NEW_PASSWORD` or a `getpass` prompt and never prints or logs it. `apps/api/tests/test_scripts.py` covers it with a database fixture: the stored value is an argon2 hash, stdout and stderr do not contain the password, a repeat run is a no-op, and a short password is rejected without being echoed.

## 15. Decision log

| Date (sandbox clock) | Decision | Reason |
|---|---|---|
| 2026-12-29 | Keep the "Evaluation studio" theme for the UI fixes | It is the theme that renders; no redesign needed |
| 2026-12-29 | S1 first fix: opt-in `EVALFORGE_TRUST_PROXY` | Default-on header would let direct API callers bypass the limit |
| 2026-12-29 | S2: always run one Argon2 verification at login | Removes the timing signal for unknown emails |
| 2026-12-29 | Replace the boolean with hops plus CIDRs, remove the old variable and header | Supports proxy chains; no safe single-boolean alias exists |
| 2026-12-29 | Compose defaults to 0 hops and no CIDRs | Trust nothing until the operator states the real chain |
| 2026-12-29 | Remove `docs/audit-screenshots` from the branch | Keeps 13 MB of binaries out of the branch tip and, after the squash merge, out of `main`. The images were not attached to the PR (the REST API cannot upload images); they can be regenerated. The generator writes to a git-ignored path instead |
| 2026-12-29 | Keep publication-build figures labelled historical | Not reproducible without Docker; measured counts added beside them |
| 2026-12-30 | Drop the `X-Real-IP` fallback in the web route | A caller can set it when the proxy does not overwrite it, which made it a spoofable chain |
| 2026-12-30 | Bucket IPv6 by /64 and map IPv4-mapped IPv6 to IPv4 | One client can rotate addresses inside its /64; accepted cost is that clients sharing a /64 share a bucket |
| 2026-12-30 | Keep the private account script's simple email pattern and its `EVALFORGE_NEW_PASSWORD` option | Low impact, operator-only tool; the runbook now says to prefer the prompt on shared hosts |
| 2026-12-30 | Record deployment as BLOCKED instead of deploying a partial stack | No credentials or CLIs, and no free no-card tier runs a persistent Celery worker with beat (section 16) |

## 17. Docker completion follow-up (2026-12-30)

Docker Desktop Engine 29.10.2 on Windows. All runs used isolated Compose projects and synthetic data, with provider keys excluded from the test processes. Test volumes were retained.

| Check | Observed result |
|---|---|
| `docker compose up -d --build --wait --wait-timeout 180` | PASS. All five services healthy in the development stack. |
| `make test` | Initially failed during pytest collection with `IndexError: 3` in `tests/test_scripts.py`. The image contains the API subtree at `/app`, while the existing script tests need the repository layout and top-level `scripts/`. The target now mounts the checkout read-only and runs the same suite from `/workspace/apps/api`. Rerun passed 101 tests with one Starlette TestClient deprecation warning. |
| `docker compose -f compose.yml -f compose.production.yml up -d --build --wait` | PASS. All five services healthy with a generated database password and HTTPS origin setting. Only the loopback web port was published. With registration at its default, `POST /api/auth/register` returned HTTP 403. |
| `pwsh -File scripts/validate_deployment.ps1` | PASS. Ran a local copy with final cleanup changed from `down -v` to `down` to retain data. The six checks passed for startup, demo-account denial, migrations, backup/restore, service restart and persistence across Compose down/up. The validation script temporarily enables registration for its synthetic account. |
| `python scripts/resilience.py` and `python scripts/resilience.py --graceful-only` | PASS. Worker termination, Redis interruption, PostgreSQL interruption, duplicate delivery and graceful shutdown each completed with 450 unique case records and 450 successes. PostgreSQL interruption recorded 451 request reservations. Cancellation and request-budget exhaustion each recorded 10 successes and 440 skipped cases with their expected terminal statuses. |
| Real reverse proxies | PASS for nginx 1.31.11, Traefik 3.8.3 and Caddy 2.11.9. Each container forwarded HTTP to `web:3000`, with `EVALFORGE_TRUSTED_PROXY_HOPS=1` and `EVALFORGE_TRUSTED_PROXY_CIDRS` set to the Compose network subnet. For each proxy, `POST /api/auth/login` through the web route incremented distinct `ef:rate:auth:*` Redis counters matching two client container IPs. Changing the incoming forwarding header kept the originating client in its own bucket. nginx appended, and Traefik and Caddy used their default edge forwarding behavior. |

The local checks support the Docker Compose workflow. Hosted deployment and its verification are out of scope (section 16).

## 18. Local-only closeout (2026-12-30)

The README and interview walkthrough now lead with the supported local fixture workflow. Earlier Gemini results and deployment research remain historical evidence.

| Check | Observed result |
|---|---|
| `docker compose up -d --build --wait` | All five services healthy in a fresh isolated project with provider keys absent. |
| `python apps/api/offline_demo.py` | The expected Lima mismatch and failing five-point regression gate were reproduced. |
| `python scripts/demo.py` | Both 80-case fixture runs completed. Precision returned 90% exact match and economy returned 60%. The release gates returned PASS and FAIL. |
| `python scripts/demo_regression_cli.py` | The SDK fetched seeded datasets and results. The CLI returned 0 for PASS and 1 for FAIL. |
| `make test` | All 101 API tests passed, with one Starlette TestClient deprecation warning. |
| `npm run e2e -- --workers=1` in `apps/web` | All 14 headless Chrome tests passed against Compose, including responsive checks at 375, 768 and 1440 px. |
| `npm audit` in `apps/web` | Updated the transitive ESLint dependency `minimatch` from 11.0.19 to 11.0.31. The resulting lockfile audit reported zero vulnerabilities. |

## 19. v1.0.0 release verification

On 1 January 2027, a clean worktree from main commit `141f403` ran the offline stack in an isolated Compose project with all provider credentials removed from the process. The earlier production overlay, deployment validator, resilience and real-proxy results are in section 17.

| Command | Observed result |
|---|---|
| `docker compose up -d --build --wait --wait-timeout 180` | All five services healthy. |
| `make test` | 101 passed. Starlette reported one TestClient deprecation warning. |
| `docker compose exec -T api alembic check` | No new upgrade operations detected. |
| `python scripts/demo.py` | Two completed 80-case fixture runs. Precision scored 90% exact match and Economy scored 60%. Regression outcomes were PASS and FAIL. |
| `python scripts/demo_regression_cli.py` | PASS returned exit 0. FAIL returned exit 1. |
| `npm ci` in `apps/web` | Locked install succeeded and reported zero vulnerabilities. |

The release is published on GitHub after green CI. Hosted deployment and paid providers remain outside the release scope.
