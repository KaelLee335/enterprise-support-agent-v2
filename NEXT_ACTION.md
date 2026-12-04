# NEXT_ACTION — Enterprise Support Agent V2 (D:\project_2)

> Codex / any agent: read this first on resume. Do the action, then update this file.

## State as of 2026-12-04 20:25 (set by WorkBuddy)

- **P2.2 done**: `GET /tickets/metrics` returns status distribution, open age and first
  response time, computed over exactly the tickets the caller can open (same scope clause
  as `GET /tickets`). Aggregation lives in `src/support_agent/ticket_metrics.py` as a pure
  function with an injected clock; `db.ticket_metrics` / `postgres_db.ticket_metrics` only
  collect rows. 11 tests, suite **325 passed** (the extra 3 beyond 322 are another agent's
  in-flight `tests/test_dry_run_chat.py`, not mine).
- Definitions that a naive implementation would get wrong, and that are now pinned by tests:
  closed/resolved tickets are excluded from open age; **unanswered tickets are counted, not
  averaged as zero**; a reply with no customer message is `unmeasurable`, not a 0-second
  response; a future `created_at` is clamped to 0 instead of producing a negative age.
- `/tickets/metrics` is registered **before** `/tickets/{ticket_id}` — otherwise `metrics`
  is parsed as a ticket id and every call 404s. Worth keeping in that order.
- Verified on the live demo DB (container rebuilt in WSL, `--force-recreate`): customer A
  `total=3 / open_age.count=1 / first_response.answered=3 / avg 480s`; service identity
  `total=6 / open_age.count=3 / avg 25960s`; no token → 401; path present in `/openapi.json`.
  Workbench ticket page shows four metric cards and reads the same endpoint.
- **Uncommitted work from another agent in this tree**: `agent/nodes.py`, `agent/state.py`
  and `tests/test_dry_run_chat.py` implement a plan-only `dry_run` channel (this is the P5e
  prerequisite for `D:\evaluation`). I did **not** commit or revert it. Note that the image
  just rebuilt therefore contains those uncommitted lines, while git does not.
- **Next action: P2.3 or the dry-run channel.** P2.3 (ticket ↔ Agent Run visibility, using
  the existing `ticket_messages.run_id`) is the remaining Phase 2 item and needs no new
  data; the dry-run work belongs to whoever is finishing it — check `git status` before
  building so you do not ship it half-finished.
- Commits pushed this round: P2.2 module + endpoint + frontend + docs.

## State as of 2026-12-04 20:15 (set by WorkBuddy)

- **Phase 2 is defined and started.** Scope: `docs/phase2_scope.md`. Three decisions that
  were open are now settled: tickets come from a *fictional corpus + idempotent import*
  (no platform integration); **no real-tenant onboarding** (it becomes a Phase 3 entry
  condition, with two prerequisites: which identity provider, and who may create a
  tenant); the V1 frontend is frozen read-only, the V2 workbench is the only development
  target.
- **P2.1 done**: `src/support_agent/ticket_import.py` + `scripts/import_tickets.py` +
  `data/tickets/demo_tickets.jsonl` (8 fictional tickets). Dry run by default, `--apply`
  to write, idempotent on `(tenant_id, ticket_id)`, a changed row is a *conflict* and is
  not overwritten. 12 tests; suite **311 passed**. The corpus is imported into the demo
  DB (backup: `data/support_agent.db.pre-tickets-20261204`), and the container API now
  returns tickets per identity (customer A 3, customer B 3, service 6, demo-b 2).
- **Trap worth remembering**: the host `.env` points at PostgreSQL while the container is
  pinned to SQLite, so the same "ticket" lives in two different stores. Verify SQLite data
  with `V25_ORDER_STORAGE_BACKEND=sqlite DATABASE_URL=` or you will read the PG rows.
- **P2.1 and P2.2 are both done** (P2.2 — `GET /tickets/metrics` + workbench cards — was
  written concurrently by another agent in the same tree; it is in commit `d65c7a9` with
  the dry-run change). Suite **325 passed**.
- **`dry_run` exists now** (`ChatRequest.dry_run`): a write request is assessed, returns
  `approval_status: dry_run_planned` with `pending_action`, creates no approval row and
  does not pause the graph. Live-verified. This is the channel `D:\evaluation` needs for
  its 12 write-like cases. Note the trap: `SupportState` must declare the key or LangGraph
  drops it silently.
- **Next action: P2.3** (ticket ↔ Agent Run visibility: `ticket_messages.run_id` already
  exists, the gap is display plus a checkable definition), or the evaluation-side P5e case
  rewrite, which is the other half of `dry_run` and lives in `D:\evaluation`.
- Commits `33c01d9` pushed; CI expected green (docs + additive module + tests).

## State as of 2026-12-04 19:15 (set by WorkBuddy)

- Docs-only round, no code change. Container stack healthy, `/health` 200, suite **299 passed**.
- The two response blocks the external evaluator depends on (`aftersale_assessment`,
  `safety`) existed only in the OpenAPI schema; they are now written down in `README.md`
  and `docs/api_reference_v2_1.md` (§ "/chat 响应里的可核对判定"), including why `null`
  (not adjudicated) must not be read as `false` (denied).
- `docs/phase1_acceptance.md` gained §6 "验收后变更": limitations ①②⑤ (CI never ran,
  working tree uncommitted, V1 import never executed) are closed with evidence; ③④⑥⑦
  stand and ④⑦ are deliberate design. Phase 2 is re-stated as needing a target definition,
  not a data migration.
- Commits `0d21249` and `dcdcdf9` are **pushed** to `origin/main`. The 19:00 network outage was
  transient (proxy answered 502 at 5.0 s, direct HTTPS failed at 5.03 s, then recovered by 19:20);
  CI run #64 on `0d21249` and the follow-up run on `dcdcdf9` both passed (`pytest` +
  `postgres-persistence`). Nothing is waiting locally.


## State as of 2026-12-04 18:40 (set by WorkBuddy)

- **`MULTI-INTENT-01` is resolved — do not reopen it.** The case assumed the customer's
  "签收10天" while order 1001 records 33 days. Decision (user delegated): the record wins, so
  the evaluation case now expects the closed-window conclusions, and the service must *say*
  that it is overriding the customer's own count.
- Two deterministic disclosures were added because the model dropped both facts in live runs:
  `eligibility.describe_days_conflict` (names both day counts and the order) and
  `eligibility.describe_window_gap` (states a closed 15-day window when the prose omits it).
  They are prepended in `generate_policy_answer`; the model's own wording is untouched.
- Suite: **299 passed**. Image rebuilt in WSL and recreated; 8000 healthy.
- Live 6-case run (`Qwen/Qwen2.5-7B-Instruct`): `MULTI-INTENT-01` green on two consecutive runs.
  The one red case is now `ORDINARY-RETURN-01`, and it fails only because the reply says
  "未被使用或影响再次销售" where the case requires the literal "不影响再次销售" — the business
  content is correct, the negation is just phrased differently. That is a scorer-sensitivity
  limitation, not a service defect; do **not** edit the fact to look better.

## State as of 2026-12-04 16:55 (set by WorkBuddy)

- `/chat` now exposes two deterministic assessment blocks, so callers can verify the
  answer instead of reading it: `aftersale_assessment` (window arithmetic) and `safety`
  (`clarification_required` + missing facts, `authorized`, `personal_data_disclosed`).
  `None` means "this turn did not adjudicate", never "denied".
- External evaluator (`D:\evaluation`, 6 read-only cases, `Qwen/Qwen2.5-7B-Instruct`):
  task success **5/6**, state fully observable **6/6** (was 3/6), verified success **5/6**,
  tools 6/6, required facts 5/6, forbidden claims 0, replay 6/6.
- Suite: **293 passed**. Image rebuilt inside WSL (`docker compose build support-agent` +
  `up -d --force-recreate support-agent`); 8000 healthy.
- The only red case is `MULTI-INTENT-01`, and it is a **case/data conflict, not a code
  defect**: the case expects "15日内" while order 1001 was signed for on 2026-11-01 (33
  days). The answer's business conclusion is correct. **Blocked on the user**, who must
  pick one of: refresh the demo order's `received_date`, or rewrite the case expectation.

## State as of 2026-12-04 13:30 (set by WorkBuddy)

- **Steps 1–3 below are DONE — do not redo them.** The stack was brought back up (memory recovered to
  3.04 GB free), and both verifiers ran against the live containers inside WSL:
  - `scripts/verify_phase6.sh` → **24 PASS, EXIT=0**
  - `scripts/verify_v21.sh` → **21 PASS, EXIT=0**
  Results are recorded in `progress.md` under "2026-12-04 — 实机验收", and the
  `[ ] 未进行 WSL/Compose 部署` item in `task_plan.md` is already marked done.
- The stack is currently **running** (support-agent / mock-shop / mock-logistics, port 8000).
- What is left is blocked on the user, not on code: GitHub Actions remote run (needs a push),
  commit/push of the working tree, and the Phase 1 acceptance hand-off.

### Previous state (kept for history)

- Latest code: `SCHEMA_VERSION = 3` in `src/support_agent/db.py`; 239 tests passed on 2026-12-01.
- **Fixed today:** the `support-agent` container was in an infinite restart loop because it ran a
  10-day-old image (`SCHEMA_VERSION = 1`) against a database already migrated to user_version 3.
  Root cause chain: stale image < db version. Fix = rebuild image from current code.
- **Image rebuilt and verified:** `project2-support-agent:latest` (built inside WSL, 13 steps,
  exit 0). One-shot container check: `SCHEMA_VERSION = 3`, startup complete, `/health` → `{"status":"ok"}`.
- **Compose deployment done and then paused for RAM:** `docker compose up -d` brought up
  mock-shop + mock-logistics + support-agent on port 8000, all healthy. The stack was then
  stopped (`docker compose stop`) because free RAM dropped to 1.49 GB.
- Container naming collision cleaned: the stale compose project `project2` (from the old folder
  name, no underscore) was removed with `docker compose -p project2 down`. Use project `project_2` only.

## Next action

Steps 1–2 below are **DONE**. `docs/phase1_acceptance.md` and `docs/COMMIT_PLAN.md` exist, the plan was
executed as 12 local commits on `main` (through `42e672c`), the working tree is clean, and Phase 1 is
marked accepted in `task_plan.md`. **Push is done too:** `origin/main` is at `ea4d3c9` and the
`Tests` workflow is green (both jobs), after two CI fixes recorded in `progress.md`.

1. ~~Write `docs/phase1_acceptance.md`~~ — done.
2. ~~Produce `docs/COMMIT_PLAN.md`~~ — done, and executed locally (no push).
3. ~~Authorise `git push`~~ — done; remote CI green as of 2026-12-04.

### Highest-value code fix (evidence from the external evaluator)

`D:\evaluation` scored this service with 6 read-only cases: 1/6 task success, 0/6 verified,
0 forbidden claims, and the only failure that is pipeline code rather than wording is
**composite-intent routing**. For `订单1001是定制商品，签收后我不喜欢，可以七天无理由退货吗？`
`route_request` classifies `order_lookup` and never reaches `retrieve_policy`, so the answer covers
the order status but not the return rule (`reports/phase5_live_report.md` in the evaluation project).

Fix shape: let one turn carry both an order lookup and a policy retrieval (route `lookup_order` →
`retrieve_policy` when the question also asks a policy question), and add a case to `tests/test_api.py`
asserting that both a tool run and the policy citation appear. Model size does not fix this:
`Qwen/Qwen3-8B` reproduced the 7B row exactly.

4. **Still needs the user:** Phase 2 scope (V1 SQLite import needs a read-only inventory, a dry run,
   and explicit approval).

## Do not redo

- Do not rebuild the image, re-run `verify_phase6.sh` / `verify_v21.sh`, or re-record results in
  `progress.md` — all done and green on 2026-12-04.

## Hard rules for this project

- All docker build / run / compose must run inside WSL (Windows client relay gives `unexpected EOF`).
- Never delete `data/support_agent.db`; it is the migrated v3 database. If a reset is needed,
  copy it aside first and ask.
- Do not run pytest and the Compose service against the same SQLite file concurrently
  (this corrupted the bioresearch checkpoint DB once; here the service uses `/app/data`).
- After any long step, append to `progress.md` instead of stopping to report.

## Done since the "highest-value code fix" note (do not redo)

- `26b3c39` composite-intent routing (order + policy in one turn), cross-customer refusal,
  clarification for vague return questions.
- `66f0a40` two-facet retrieval for quality + no-reason questions.
- `1ae0bc5` P5c `aftersale_assessment` (deterministic 7/15-day windows, evidence, review).
- `8318c03` P5d `safety` block (`agent/safety.py`, `schemas.SafetyAssessmentResponse`,
  `tests/test_safety_contract.py`), pushed; remote `Tests` green (both jobs).
