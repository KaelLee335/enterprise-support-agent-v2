# 工程加固 Phase 1 执行记录

日期：2026-11-30。范围：冻结本机基线、核对仓库/运行环境状态、补齐 CI 变更触发路径。未运行 Compose up、未部署、未提交或推送。

## 版本与工作区

- 本地分支 `main` 的 HEAD：`6b1168c6396eff64eb5e2be68cc7188af0e5f9c1`。
- 只读查询 `origin/main` 的 HEAD 与本地已提交 HEAD 一致。
- 工作区已有大量未提交修改和未跟踪项目文件、SQLite 备份及 pytest 临时目录；均保留。Phase 1 仅新增本报告、修改 CI paths 与状态文档/README。
- 当前容器由 `/opt/project2/compose.yaml` 管理；Agent、MockShop、Mock Logistics 和专用 PG 容器均报告 healthy。没有镜像 revision 标签可将当前运行镜像确认为本地工作区版本；不将这组容器当作当前源码验收。

## 本机检查

| 检查 | 结果 | 证据范围 |
|---|---|---|
| 全量 pytest | 213 passed / 39.21s | 当前本地工作区，临时目录位于系统 Temp；未使用 pytest cache |
| Vue production build | PASS | Vite 6.4.6 |
| Compose 静态配置 | PASS | `docker compose config --quiet`；没有启动服务 |
| uv lock | PASS | `uv lock --check --offline` |
| PostgreSQL migration/recovery | PASS | 专用 `esa25` 上的随机临时数据库：upgrade、重复 seed、custom dump、downgrade/re-upgrade、Alembic drift check、drop/recreate/restore；脚本比对并确认专用库原有 schema/revision 未变 |
| `git diff --check` | PASS | 仅有既存 LF/CRLF 提示 |
| Docker image build | 未通过 | 多次在下载 uv wheel 期间报 Docker API `RPC ... EOF`；不是成功构建，不据此判定 Dockerfile 本身错误 |
| GitHub Actions / 部署 | 未运行 | 本地改动未提交；无 push/Compose up/WSL 同步 |

## 本次修正

`.github/workflows/tests.yml` 的 push 和 pull request path filter 增加 `data/**`、`reports/**` 与 `.dockerignore`。此前只追踪 policies/seed/evaluation 等部分数据目录，公开知识 JSONL 或报告单独变更时可能不触发 CI；Docker ignore 规则变化也可能影响构建而未触发 CI。迁移相关路径已在工作区配置中保留。

README 和 `docs/project_status.md` 已将当前本机回归更新为 213 项，并标出 Docker build、GitHub Actions 和 WSL 当前源码验收边界。历史结果继续保留为各自时间点的记录。

## 结论与下一步

本机 pytest、前端、Compose 静态解析、锁文件和隔离 PostgreSQL 往返检查通过，CI 触发范围已补齐。Phase 1 的镜像构建验证仍未闭环：Docker daemon RPC 在外部包下载阶段断开。现有四个容器在本次工作中未受影响。

下一步继续 Phase 2 Ticket/Conversation 业务闭环的代码审阅与实现。镜像构建待 Docker 通路恢复后补验；不为此更改宿主网络或停止当前容器。当前没有持久数据库迁移待执行。
