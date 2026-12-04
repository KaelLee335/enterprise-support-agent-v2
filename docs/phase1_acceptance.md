# Phase 1 验收交接单（Enterprise Support Agent V2）

**验收状态：已通过（2026-12-04，用户口头同意）**。push 已在同日完成，剩余动作只有 Phase 2 的范围确认（见第 6 节）。

用途：让验收人不必重读代码即可判断 Phase 1（V2.5 数据层 + 企业工作台）是否达标。所有数字均标注来源与观测时间，未验证项单独列出。

生成：2026-12-04，由巡检代理整理；证据来自 `progress.md`、`task_plan.md`、`findings.md` 中已有记录与本轮复跑。

## 1. 交付范围

| 层 | 内容 | 位置 |
|---|---|---|
| 数据模型 | 21 张表（租户、用户/成员、订单、Ticket/Message、审批任务与事件、AgentRun、售后申请、Webhook 事件、策略向量等） | `src/support_agent/db.py`、`src/support_agent/persistence/repositories.py` |
| 迁移 | 8 个 Alembic 版本，head = `a82051f36e91`；含租户成员绑定约束与 pgvector 策略表 | `migrations/versions/`、`alembic.ini` |
| 双后端 | PostgreSQL（显式开关）+ SQLite 默认回退；SQLite schema `user_version = 3` | `src/support_agent/config.py`、`postgres_db.py` |
| 仓储 | 全量租户范围 Repository，跨租户查询返回 404 而非 403 泄漏 | `persistence/repositories.py` |
| API | 46 个路由（订单、物流、售后资格/申请、Ticket、审批、Webhook、Dashboard、Agent Run、评估资产） | `src/support_agent/main.py` |
| RAG | 策略 Retriever、pgvector 索引脚本、本地 embedding 适配器与实验命名空间 | `src/support_agent/rag/`、`scripts/index_*.py` |
| 工作台 | Vue 工作台：Dashboard、订单、审批、政策库、评估、可观测性、Ticket 页 | `frontend/src/` |

## 2. 证据（本轮 2026-12-04 复跑）

| 项 | 结果 | 方式 |
|---|---|---|
| 全量单测（验收当时） | **243 passed / 40.05s** | `D:\project_2\.venv\Scripts\python.exe -m pytest -q`（宿主，非容器） |
| 全量单测（19:00 复核） | **299 passed / 40.04s** | 同上；增量来自 P5a–P5d 的 5 个新测试文件 |
| 端到端验收 v2.1 | **21 PASS / EXIT=0** | `scripts/verify_v21.sh`（WSL，对 8000 端口真实 HTTP；2026-12-04 上午记录） |
| 端到端验收 Phase 6 | **24 PASS / EXIT=0** | `scripts/verify_phase6.sh`（同上） |
| 容器健康 | support-agent / mock-shop / mock-logistics 三容器 healthy，`/health` → `{"status":"ok"}` | `docker ps`、`curl 127.0.0.1:8000/health` |
| 镜像一致性 | 镜像内 `SCHEMA_VERSION = 3`，与库 `user_version = 3` 匹配 | 一次性容器内校验（2026-12-04 重建） |

说明：两个 verify 脚本发真实 HTTP，使用挂载的持久 SQLite 库（v3），未重置、未迁移、未删除数据。

## 3. 已知限制（验收时请一并确认）

1. **GitHub Actions 未远端运行**：工作区未 commit/push，CI 仅本地等价复跑过（pytest、PG 迁移/恢复校验、Compose config、Vue build）。
2. **工作区未提交**：125 项变更未入库，分组方案见 `docs/COMMIT_PLAN.md`。
3. **PG 测试需显式开启**：默认测试走 SQLite；整库跑 PG 需设 `SUPPORT_AGENT_TEST_BACKEND=postgres`（`tests/conftest.py` 会固定 SQLite 后端与空 `DATABASE_URL`，避免污染共享 dev 库）。
4. **LangGraph checkpoint 仍在 SQLite**，未迁 PG（有意保留，未做双写）。
5. **V1 SQLite 数据导入未执行**：需单独只读盘点 + dry-run + 批准，Phase 1 不含。
6. **演示数据为虚构**：订单、物流、审批均为 demo 数据与固定演示身份，不代表真实业务写操作能力。
7. **容器内不连宿主 PG**：`compose.yaml` 对 support-agent 固定 `V25_ORDER_STORAGE_BACKEND=sqlite`、`DATABASE_URL=""`，宿主 `.env` 的 PG 配置仅供本机 V2.5 验证。

## 4. 复现命令

```powershell
# 单测（宿主）
cd D:\project_2
.\.venv\Scripts\python.exe -m pytest -q

# 容器栈（必须走 WSL，Windows 客户端经回环中继会 unexpected EOF）
wsl.exe -e sh -c "cd /mnt/d/project_2 && docker compose up -d"
curl http://127.0.0.1:8000/health

# 端到端验收（WSL 内）
wsl.exe -e sh -c "cd /mnt/d/project_2 && bash scripts/verify_phase6.sh"
wsl.exe -e sh -c "cd /mnt/d/project_2 && bash scripts/verify_v21.sh"
```

## 5. 需要验收人决策的三件事

1. 是否批准 `docs/COMMIT_PLAN.md` 的分组并授权 commit（push 需单独授权）。
2. 是否现在触发 GitHub Actions 远端运行（依赖上一条 push）。
3. Phase 1 是否通过——通过后才启动 Phase 2；V1 SQLite 导入需另立只读盘点任务。

## 6. 验收后变更（2026-12-04 19:00 复核，供后来者不要按旧限制判断）

验收当时列出的 7 项限制，有 3 项已在本日内关闭。原文保留不改，避免把验收时刻的事实抹掉；此节只补状态。

| 原限制 | 现状 | 证据 |
|---|---|---|
| ① GitHub Actions 未远端运行 | **已关闭**：`Tests` 工作流在 `8318c03` 上两个作业（`pytest`、`postgres-persistence`）均 success | push 记录见 `progress.md` |
| ② 工作区未提交 | **已关闭**：12 个分组提交（`c9f020d`…`42e672c`）入库并推送；后续代码提交 `26b3c39` / `66f0a40` / `1ae0bc5` / `8318c03` / `703f8b2` / `99ef492` 陆续入库，工作区干净 | `git status -sb` 与 `origin/main` 同步 |
| ⑤ V1 SQLite 导入未执行 | **已关闭，结论与预期相反**：三份备份逐表计数与当前 v3 库一致（`orders` 21 等），`support_tickets` 为 0 行，**没有需要导入的业务数据** | `docs/phase2_v1_inventory.md` |

第 ④ 项（LangGraph checkpoint 仍在 SQLite）与第 ⑦ 项（容器内不连宿主 PG）是有意保留的设计，不是待办。第 ③ 项（PG 需显式开关）与第 ⑥ 项（演示数据虚构）仍然成立。

**Phase 2 现在缺的不是数据搬迁，是目标定义**：票据数据的来源、真实租户是否接入、V1 前端是否下线。这三件需要用户给范围，代码侧无法自行假设。

另一个跨项目的未决项记在这里以免丢失：外部评测项目（`D:\evaluation`）唯一的红案例 `ORDINARY-RETURN-01`，失败原因是答复把「不影响再次销售」写成了「未被使用或影响再次销售」，业务内容正确、否定式措辞不同。不放宽必含事实是刻意的——那等于让基准迁就模型这一次的写法。
