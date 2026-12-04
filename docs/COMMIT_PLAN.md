# COMMIT PLAN — Enterprise Support Agent V2

状态：**仅方案，未执行任何 `git commit` / `git push`**。当前工作区相对 `7a1cf9d` 有 30 项已修改、95 项未跟踪（`git status --porcelain`，2026-12-04）。

目标：把一次约 6 周的功能堆积拆成可评审、可回滚、按依赖顺序排列的提交。每个提交都应能单独 `pytest` 通过。

## 0. 先做：不要让产物进库

`data/support_agent.db.bak-20261122`、`data/support_agent.db.bak-20261123-200521-pre-phase4`、`data/support_agent.db.bak-20261130-phase2-ticket`、`data/esa25_pre_phase2_ticket_20261130_v2.dump` 目前是未跟踪状态（`.gitignore` 只覆盖 `data/*.db` 与根级 `/*.db.bak-*`）。建议先补两条忽略规则再提交：

```
data/*.db.bak-*
data/*.dump
```

`data/evaluation/*.jsonl`、`data/public_knowledge.jsonl` 属于可复现语料，保留入库；`.pytest-tmp*/`、`*.egg-info/`、`frontend/node_modules/` 已忽略，无需处理。

## 提交顺序（依赖在前）

| # | 提交 | 主要内容 | 理由 |
|---|---|---|---|
| 1 | `chore(repo): ignore sqlite backups, pytest tmp and tooling noise` | `.gitignore`、`.dockerignore`、`fix_pytest_tmp_acl.bat` | 先修忽略规则，否则后续 `git add -A` 会把 db 备份与临时目录带进历史。 |
| 2 | `feat(db): PostgreSQL foundation with alembic migrations` | `src/support_agent/db.py`、`postgres_db.py`、`persistence/repositories.py`、`config.py`、`migrations/`、`alembic.ini`、`scripts/seed_v25_demo.py` | Phase 1 数据层主体：21 表、8 个迁移、双后端开关与租户范围仓储。其他提交都依赖这里。 |
| 3 | `test(db): isolate tests on sqlite and cover persistence` | `tests/conftest.py`、`tests/test_persistence.py`、`tests/test_db.py` | `conftest.py` 固定 SQLite 后端是让 243 项测试可稳定复跑的前提，宜紧跟数据层。 |
| 4 | `feat(api): tenant-scoped routes, tickets and webhooks` | `src/support_agent/main.py`、`schemas.py`、`integrations/permissions.py`、`tests/test_api.py`、`.env.example` | API 层建立在数据层之上；`.env.example` 同步新的 PG/SQLite 开关说明。 |
| 5 | `feat(agent): resume tracking and policy routing in graph` | `src/support_agent/agent/nodes.py`、`agent/state.py`、`rag/policies.py`、`tests/test_agent.py` | LangGraph 节点/状态与审批恢复生命周期；依赖 API 的 run 记录。 |
| 6 | `feat(rag): pgvector retrieval, local embeddings and grounding evals` | `rag/local_embeddings.py`、`scripts/index_*.py`、`scripts/compare_policy_retrievers.py`、`scripts/evaluate_*.py`、`scripts/verify_phase4_grounding_case.py`、`tests/test_local_embeddings.py`、`tests/test_public_rag_evaluation.py`、`tests/test_grounding_annotations.py`、`tests/test_phase3_oos_*.py`、`tests/test_phase4_grounding.py`、`tests/test_real_corpus_validator.py`、`data/public_knowledge.jsonl`、`data/public_eval_cases*.jsonl`、`data/evaluation/` | 检索与评估是一组独立能力，自带脚本、语料与测试，可单独回滚。 |
| 7 | `feat(frontend): enterprise workbench pages` | `frontend/src/**`（App.vue、ChatWorkspace、Approvals/Dashboard/Evaluation/Observability/Tickets、router.js、workbench.css、`components/`） | 只消费 API，不改后端；放后便于把 UI 回归单独定位。 |
| 8 | `build: rebuild image with schema v3 and fix compose backend` | `Dockerfile`、`compose.yaml`、`.github/workflows/tests.yml` | 镜像与 compose 的 sqlite 固定策略、CI path filter 属于部署面，单独一提交便于对照 `docker compose up -d` 验收。 |
| 9 | `docs: phase 0-4 audits, rag evaluation and handoff notes` | `docs/ARCHITECTURE.md`、`PROJECT_AUDIT.md`、`REFACTOR_PLAN.md`、`PHASE_3_9_REPORT.md`、`V3_PHASE_0_AUDIT_2026-12-03.md`、`phase-0-audit.md`、`phase1_postgres_foundation.md`、`phase2_pgvector_rag_plan.md`、`phase3_*.md`、`phase4_2_grounding_remediation.md`、`PUBLIC_*.md`、`customer_*.md`、`demo_talk_track.md`、`frontend_*.md`、`rag_grounding_cases_v1_review.md`、`docs/benchmark/`、`docs/learning/`、`docs/api_reference_v2_1.md`、`docs/phase1_acceptance.md`、`docs/COMMIT_PLAN.md` | 文档量大且互相引用，集中成一个提交，避免与代码提交混杂 diff。 |
| 10 | `chore(reports): grounding and phase evaluation artifacts` | `reports/phase3/`、`reports/phase4/`、`data/evaluation/grounding/` | 报告是证据而非运行时代码；若仓库不欢迎大 JSON，可改为只提交 `.md` 摘要并忽略 `.json`。 |

## 提交前检查清单

1. `\.venv\Scripts\python.exe -m pytest -q` → 期望 **243 passed**（本轮实测 40.05s）。
2. `git diff --check` 无空白错误。
3. `docker compose config --quiet` 通过（WSL 内）。
4. 确认 `data/support_agent.db`（v3 持久库）**未**进入暂存区。
5. 每个提交只 `git add` 上表列出的路径，不用 `git add -A`。

## 未包含在本次提交计划内

- `NEXT_ACTION.md`（`.gitignore` 已忽略，属 agent 交接状态）。
- 未执行的远端推送、GitHub Actions 运行、Phase 1 验收——均需用户明确授权。
