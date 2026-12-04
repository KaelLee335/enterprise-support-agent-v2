# V3.1 Phase 0：项目现状审计与升级规划

审计基线：2026-12-03 的当前工作区；本文件整理为 V3.1 主入口。详细证据、数据库检查与测试安全记录见 [V3 Phase 0 详细审计](V3_PHASE_0_AUDIT_2026-12-03.md)。

## 结论

当前仓库不是空白项目。它已经包含可工作的售后 Agent 主链路：FastAPI、Bearer 演示身份和租户授权、SQLite/PostgreSQL Repository、工单与审批、LangGraph、政策 RAG、Vue 工作台、pytest、Docker Compose，以及 Langfuse 接入。V3.1 应在现有系统上增量建设 Evaluation、Harness、ETL 和传统 ML，不应重建现有业务模块。

用户的执行偏好：**优先完成项目交付；基础知识由 Codex 结合正在做的模块讲清楚；到必须由用户掌握的业务判断、SQL、数据标注或核心设计时，再安排短而明确的实操。** 不要求每个编码任务都变成教学练习。

## 当前能力盘点

| 能力 | 当前判断 | 审计依据与边界 |
|---|---|---|
| API、身份与租户权限 | 已实现，需持续回归 | FastAPI、Bearer identity、tenant/role/customer scope 已存在；演示 token 是固定映射，不是真实身份系统 |
| 业务数据库 | 已实现 | SQLite Schema v3；PostgreSQL `esa25` revision `e4c281a8d2f0`；PG 主业务存储可用，需隔离测试配置 |
| RAG | 已实现并有评测 | Chroma 默认、pgvector 可选；既有政策约束和评测材料可复用；引用编号校验不等于结论语义受证据支持 |
| Agent / LangGraph | 已实现 | StateGraph、规则路由、订单/政策/物流/模拟电商及审批路径、checkpoint/resume 已存在 |
| Harness / Trace | 部分实现 | 有 Run、节点事件、恢复/幂等边界及可选 Langfuse；仍需统一任务级成功定义、失败分类与可复现 Trace 诊断 |
| Langfuse | 已接入 | Callback/脱敏实现存在；历史上真实合成 Trace 验证成功。本次审计未发送 Trace |
| Vue 工作台 | 已实现 | Chat、Dashboard、Orders、Approvals、Knowledge、Evaluation、Observability；本地工作树还含 Tickets。应扩展，不重建 |
| Evaluation | 有组件，缺统一基线 | 有 RAG、Agent/路由、grounding 评估和报告；尚未形成 V3 标准 Dataset、统一 rubric、Task Success 等跨模块基线 |
| Applied ML | 尚未实现 | 当前依赖和源码中无正式 TF-IDF / Naive Bayes / Logistic Regression 分类训练评估流程 |
| ETL / 业务数据导入 | 尚未实现通用流程 | 有 seed、政策索引和公开语料预检；没有通用 CSV/JSON 导入、质量报告、幂等批次管理 |
| BM25 / Hybrid / Reranker | 尚未实现系统对照 | 当前是 dense 检索及已有扩展/评测；需先冻结可比基线再单变量实验 |
| FDE 交付 | 部分实现 | API、架构、演示、故障与评估文档存在；BRD、Data Dictionary、Mapping、UAT 等需按最终业务流程补齐 |

## 可复用模块

- 数据与权限：`src/support_agent/persistence/`、`postgres_db.py`、`db.py`、`integrations/permissions.py`、Alembic migrations。
- Agent/Harness：`src/support_agent/agent/state.py`、`graph.py`、`nodes.py`、Checkpoint 与 Run/Trace 记录。
- RAG/Evaluation：`src/support_agent/rag/`、`scripts/evaluate_*.py`、`data/evaluation/`、`reports/phase3/` 与 `reports/phase4/`。
- API/界面：`src/support_agent/main.py`、`schemas.py`、`frontend/src/`、现有 API client 与路由。
- 工程验证：pytest、GitHub Actions、Dockerfile/Compose、演示及运维文档。

## 必须先处理的风险

1. 本地工作树含大量尚未提交的 V2.5/Phase 2/Phase 4 变更；GitHub `main` 为 `7a1cf9d`，两者不是同一版本。不能把本地测试结果说成公开仓库结果，也不能在未整理前重置或清理工作树。
2. 当前容器后端曾处于 restart loop：容器镜像只认 Schema 1，而挂载 SQLite 是 Schema 3；Windows Docker 构建遇到 RPC EOF。数据库本身检查正常；没有运行迁移或替换容器。部署闭环需要另行处理构建通道。
3. 先前有一次未隔离的 pytest 连到 PG，测试窗口内多张表出现疑似夹具记录。没有运行前快照，无法准确归因；记录未清理。后续测试必须强制隔离或用一次性数据库。
4. 13 条已观察 RAG 答复的最终语义审核仍待业务所有者确认；引用来源存在不是语义正确性的证明。
5. 代码测试、外部模型实测、用户人工判断必须分开记录；不得混报为同一项“准确率”。

详细的只读 SQLite/PG 状态、243 项隔离测试结果、前端构建、Compose 解析和首次错误测试记录见详细审计。**首次连接 PG 的失败测试不是有效回归；有效本地结果为 SQLite/Chroma 隔离配置下 243 passed。**

## V3.1 建议实施顺序

| 阶段 | 目标与范围 | 主要交付物 | 用户需要参与的部分 |
|---|---|---|---|
| 0 项目审计 | 冻结 V2 真实架构、风险、版本边界与路线 | 本文件、详细审计、Phase 00 学习资料 | 审核项目范围和基线 |
| 1 Evaluation Baseline | 建立独立 30–50 条标准业务集、确定性评估器、真实 V2 基线 | `data/evaluation/v3/`、评估脚本、JSON/Markdown 报告、回归测试 | 审核业务期望、风险级别和评分口径；这是第一项必要业务实操 |
| 2 Harness 补强 | 盘点并补齐任务状态/失败分类/超时重试/幂等/Trace 关联 | Run 状态契约、Harness 测试、Trace 诊断报告 | 审批副作用和重试策略由用户确认 |
| 3 数据工程与 ETL | 建立数据字典、映射、dry-run 导入、质量与幂等报告；复用 PG | ETL 模块、导入契约、数据质量报告、隔离测试库验收 | 用户审核字段含义和模拟数据映射；亲手完成一条 SQL Join 练习 |
| 4 传统 ML 分类 | 选许可清楚数据集，清洗、划分、TF-IDF 基线、朴素贝叶斯/逻辑回归对照 | 数据卡、训练脚本、指标/混淆矩阵、模型记录和报告 | 用户实操数据检查、标签映射和错误案例解释 |
| 5 RAG 对照评测 | 同集对照 BM25、Dense、Hybrid、按需 Reranker | 可复现实验脚本、延迟/Recall/MRR/nDCG 和 bad-case 报告 | 用户审核 relevance 标签与跨平台/无答案判定 |
| 6 Hybrid Agent | 将 ML 建议、RAG 证据、规则和 LangGraph 编排；保留权限/审批边界 | 可测节点与流程、审计记录、故障回归 | 用户实操路由/状态设计和高风险决策验收 |
| 7 持续评测 | 版本比较、rubric/Judge 校准、回归与适用时的统计分析 | 比较报告、回归入口、人工抽审记录 | 用户复核 rubric 和抽样样本；不把 Judge 当真值 |
| 8 运营工作台与交付 | 复用 Vue 增加口径明确的运营/ML/Agent 视图，完成 FDE 交付包 | 指标页面、BRD、ERD、数据字典、API Mapping、UAT、演示路线 | 用户最终 UAT 和项目验收 |

## 真实开发顺序的约束

- Phase 1 是主线门槛：在基线可重复运行之前不优化模型、不接入新自动化决策。
- Phase 2/3 的基础工作可先做隔离设计与测试；持久数据库迁移、写入、删除或切换仍按批准流程执行。
- Phase 4 不将模型预测当权限或退款决定；先用许可明确的小数据集做可复现传统 ML 基线。
- Phase 5 不改默认 RAG 后端，不覆盖旧索引；只做独立、同数据同向量的检索对照。
- Phase 6 才把 ML、RAG、规则整合进 Agent；高风险操作保留审批与恢复约束。
- 每阶段先完成完整模块、自动化验证和材料，再进行聚焦教学；需要用户业务判断或核心技能时再安排实操，并在阶段验收点暂停。
- GitHub Actions/推送、Docker 部署和外部模型调用按现有授权及项目安全边界处理，不从审计阶段自动触发。

## Phase 0 交付与状态

- 详细审计：`docs/V3_PHASE_0_AUDIT_2026-12-03.md`。
- 学习导航：`docs/learning/index.html`。
- Phase 00 教程、代码讲解、练习、验收材料：`docs/learning/phase-00/`。
- 本文件是 V3.1 计划对应的审计入口，未改业务代码或数据库。
- 下一阶段应从 Phase 1 Evaluation Baseline 开始；开始前请先确认本审计与实施顺序。用户需先审核 Phase 1 的案例真值、状态期望和风险标签；其余脚手架、隔离测试、指标代码和报告由 Codex 完成。
