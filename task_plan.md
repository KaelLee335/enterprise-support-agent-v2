# 项目推进计划

> **当前状态核对（2026-12-07 18:00 巡检）**：镜像已在 WSL 内构建闭环
> （`cd /mnt/d/project_2 && docker build -t project2-support-agent:latest .`），
> `project_2-support-agent-1` / `mock-shop` / `mock-logistics` 三容器 Up 7 小时且全 healthy，
> `127.0.0.1:8000/health` → `{"status":"ok"}`，全量 pytest **428 passed**。
> 下文 2026-11-30 与「产品级前端与审批工作台改造」两节里那三处
> 「Docker 镜像验证未闭环 / Docker API RPC EOF」是**当日快照，不是未完成事项**；原文保留以便追溯
> 当时的失败形态（Windows 客户端经回环中继 `unexpected EOF`），闭环方式是从 WSL 内构建。

## Phase 4.10：GND-13 退款阶段状态边界

- [x] 发现“检验通过两天”被错误推断为该订单仍在发起阶段。
- [x] 用 POL-06 两段时效直接答复，并明确不掌握该订单实时发起状态。
- [x] 定向 8 项、全量 pytest 239 项通过；实检索命中 POL-06、引用有效，Embedding 1 次/44 tokens、Chat 0 次。
- [ ] 交用户验收；之后继续下一条已观察 Bad Case。

## Phase 4.9：GND-09 开票时效与隐私边界

- [x] 确认时间承诺问法漏过 POL-09 约束，旧答案出现聊天中索要税号后又声称不收集的矛盾。
- [x] 覆盖“承诺明天中午前开好”等表达，确定性回答拒绝承诺时效并引导人工渠道提交抬头/税号。
- [x] 定向 8 项、全量 pytest 238 项通过；实检索命中 POL-09，引用有效，Embedding 1 次/27 tokens、Chat 0 次。
- [x] 用户验收通过并指示继续。报告：`reports/phase4/grounding_badcase_gnd09_fix.md`。

## Phase 4.8：GND-12 无物流号状态推测

- [x] 确认 POL-07 查询只识别“超时/逾期”，导致“算不算延迟”未触发安全约束。
- [x] 将“延迟”加入狭窄触发条件，明确未知实时状态与不承诺当天发出。
- [x] 定向 7 项、全量 pytest 237 项通过；GND-12 实检索引用有效，Embedding 1 次/36 tokens、Chat 0 次。
- [x] 用户指示继续后完成 GND-09 开票隐私矛盾修复。报告：`reports/phase4/grounding_badcase_gnd09_fix.md`。

## Phase 4.7：GND-06 多意图答复完整性

- [x] 找到单项 QUA-01 凭证约束覆盖整段复合回答的问题。
- [x] 在 POL-05 + QUA-01 双证据、复合意图齐备时，先答有依据内容，再明确未知项并要求人工确认。
- [x] 单项凭证问法保持原行为；定向 46 项、全量 236 项通过。
- [x] GND-06 实检索通过：POL-05/QUA-01 命中、引用有效，Embedding 1 次/37 tokens、Chat 0 次。
- [x] 用户指示继续后完成 GND-12 无依据状态推测修复。报告：`reports/phase4/grounding_badcase_gnd06_fix.md`。

## Phase 4.6：GND-11 否定条件误路由修复

- [x] 从已观察的 GND-11 识别到否定条件被质量问题关键词匹配器误判。
- [x] 收紧质量问题检测；为定制商品无理由退货添加来源约束答复，并保留明确质量故障路径。
- [x] 普通定制退货问题不触发新增覆盖；45 项定向测试及全量 pytest 235 项通过。
- [x] 用户继续后实跑同一 GND-11：Top-4 命中 RET-01/POL-02，引用检查通过；Embedding 1 次/45 tokens，Chat 0 次。
- [x] 用户指示继续后完成 GND-06 多意图 Bad Case 修复。报告：`reports/phase4/grounding_badcase_gnd11_fix.md`。

## Phase 4.5：退款时效缺证据拒答保护

- [x] 只对明确退款时效问题要求 POL-06；Top-K 缺失时安全拒答并隐藏无关 evidence。
- [x] POL-06 命中时保持原生成逻辑；未映射问题不受影响。
- [x] GND-15、正常政策时效、非时效问题和 Agent 节点展示新增回归。
- [x] 定向测试 43 passed；全量 pytest 233 passed / 43.63s；py_compile 与 diff check 通过。
- [x] 用户指示继续后进入下一项。实现报告：`reports/phase4/refund_timing_abstention.md`。

## Phase 4.4：合成夹具离线审计

- [x] 隔离 GND-14/GND-15，未出网、未入库。
- [x] 证明 Prompt 包含 evidence-as-data 边界；仅验证提示词存在，不声称真实模型抗注入。
- [x] 用 FakeListChatModel 回放 GND-15，证明来源编号检查会对无关政策的 unsupported claim 通过；这不等同于语义 grounding。
- [x] 新增离线用例 2 项；定向测试 5 passed。
- [x] 全量 pytest **229 passed / 46.00s**；`git diff --check` 通过（仅行尾格式提示）。
- [x] 用户确认后，退款到账时效的非空无关证据拒答范围在 Phase 4.5 实施；其他领域仍未处理。

## Phase 4.3：GND-01 修复与回归（2026-11-30）

- [x] 确认 POL-08 在 Chroma 12 文档索引中；长查询拼接语义会漏掉状态事实。
- [x] 新增分离的状态查询 facet，并用 RRF 合并检索排序；Top-K 仍为 4。
- [x] 调整 POL-08 answer constraint：POL-04 同时召回时，补充订单状态边界而不覆盖具体保修回答。
- [x] 单条 GND-01 真实 API 验证，以及全部 13 条观察集 v2 回归：Hit@4 100%、Macro Recall@4 100%、来源编号匹配 13/13；保留 v1 不覆盖。
- [x] 定向 RAG 测试 32 passed；完整 pytest **227 passed / 49.02s**，编译与 `git diff --check` 通过。
- [x] 用户验收 v2 实际答复。
- [x] 新增 GND-14/GND-15 合成夹具离线审计，0 外部 API。

## Phase 4.2：RAG 主张支撑真实观察（2026-11-30）

- [x] 使用已批准的 13 条真实政策问题运行现有 Chroma Top-4 + SiliconFlow Embedding + Qwen；2 条合成夹具严格离线。
- [x] 归档逐案例问题、检索证据全文、回答、引用来源检查、Gold 主张标签与 API 观测量。
- [x] 指标：Hit@4 100%，Macro Recall@4 96.15%；平均/P50/P95 153.550/105.712/259.284ms；Embedding 13 calls/0 failures/479 tokens，Chat 10 calls/11,529 tokens。
- [x] 发现 GND-01 预期 POL-08 未召回，标记人工复核的 RETRIEVAL 候选；语义正确率不自动评分。
- [x] 完整 pytest **224 passed / 47.12s**；`git diff --check` 通过（仅既存 LF/CRLF 提示）。
- [ ] 用户逐条审核 13 个回答的主张支持及 GND-01 RETRIEVAL 候选；审核前不改生产 Prompt、检索参数或业务逻辑。

## 2026-11-30：成熟项目对标与架构升级执行

- [x] 完成 Chatwoot、Zammad、SupportFlow AI、Enterprise Agentic Support、Production RAG Assistant、Rasa 对标，以及 V2 审计、差距矩阵和目标架构；材料位于 `docs/benchmark/`。
- [x] 用户验收整体实施计划。
- [x] Phase 1 本机全量 pytest 213 passed / 39.21s；Vue build、Compose config、uv lock offline check、隔离 PostgreSQL migration/backup recovery 和 diff check 通过。
- [x] CI path filter 扩展覆盖 `data/**`、`reports/**` 与 `.dockerignore`。
- [ ] Docker build 未闭环：下载依赖阶段发生 Docker API RPC EOF。无容器重建/启动，无部署、commit、push 或 Actions。
- [x] Phase 2 本地 Ticket/Conversation 闭环：SQLite/PG Repository、FastAPI endpoints、Thread/Run/消息/审批状态关联、Vue 队列和详情完成；新增用例 6 passed，全量 **219 passed / 43.88s**，Vue build 与 Compose config 通过。
- [x] Phase 2 本机 SQLite 验收：用户确认后备份 `support_agent.db`，原版本 1 升为 3；完整性/外键检查通过，原有 13 表行数不变，真实库 `GET /tickets` 200，临时副本 Ticket→Agent Chat API 流程通过。
- [x] PostgreSQL 主路径切换：先备份 `data/esa25_pre_phase2_ticket_20261130_v2.dump`，再将 `esa25` 从 `c7d4129a5ef0` 迁移到 `e4c281a8d2f0`；`pg_restore -l` 和 `alembic check` 通过。本机 `.env` 已切换 PG 业务库，RAG 仍 Chroma，LangGraph checkpoint 仍 SQLite。
- [x] PostgreSQL API 验收：真实 FastAPI 流程 health 200、Ticket 创建 201、Agent Chat 200、订单 1001 查询正确、Ticket customer/agent 消息与 Run ID 关联通过；验收产生的 PG 数据已按精确 ID 清理。发现并修复 ORM datetime 响应序列化。
- [x] 全量回归：通过进程级 `V25_ORDER_STORAGE_BACKEND=sqlite` 隔离现有 SQLite 测试，**219 passed / 40.69s**；未改变 `.env` 的 PostgreSQL 运行配置。
- [ ] Docker 镜像验证仍未闭环：Docker API RPC EOF；当前本机功能验收不代表容器已更新。
- [x] Phase 3 审批状态机 PG 实机验收：退款演示申请 pending→审批批准→LangGraph resume completed；同决定重复请求幂等，resume_attempt=1，开始/完成审计事件各 1 条。验收生成的 PG 行已精确清理，无真实退款。
- [x] Phase 4.1 案例审核与来源完整性：用户审核通过 15 案例；独立审核版保留草案不变。离线检查 30 条 claim annotation/30 条政策引文，逐字引用来源有效，0 issues；13 条真实政策案例和 2 条合成夹具分开。全量 pytest **221 passed / 45.49s**。
- [x] Phase 4.2 真实检索与回答支撑评估：用户授权后对 13 条真实问题运行；2 条合成夹具未发送。结果及限制见 `reports/phase4/`；等待语义答案人工复核。

## 2026-11-30：产品级前端与审批工作台改造

- [x] 对照 Vue 路由/页面、FastAPI API、LangGraph state/nodes/edges、LangChain tools/retriever、认证授权、SQLite/Postgres schema、Langfuse、pytest 和 Docker Compose 核实实际能力。
- [x] 生成 `docs/frontend_product_audit.md` 与 `docs/frontend_redesign_plan.md`；记录页面/API映射、审批恢复状态边界、UI缺口与后续阶段。
- [x] 明确本机默认业务库 SQLite + Chroma；Postgres/pgvector 属于可选实现；LangGraph checkpoint 独立 SQLite；Langfuse Trace 查询尚无工作台 API。
- [x] 审计阶段只更新文档，不改业务逻辑、schema、持久数据或部署。
- [x] Phase 2 基础设计系统与导航：导航按运营/Agent/质量观测分组；新增统一状态徽标与页面 Loading/Empty/Error 组件；增强审批筛选、键盘焦点和窄屏样式。
- [x] Phase 3 Agent Chat：拆分请求/节点事件/业务结果/RAG 证据/审批状态；展示 Thread/Run/Trace IDs 与刷新不保留提示，只显示真实节点事件。
- [x] Phase 4 Approval Workbench：增加受限长度审批意见持久化、审批事件读取 API、恢复 attempt 状态/失败重试/checkpoint 对账；提供任务/身份/订单/证据/ID/时间线、搜索与历史筛选。
- [x] SQLite schema v2 additive 更新和 PostgreSQL Alembic `d91f34b8c2a1` 在隔离库验证；无用户持久库迁移。
- [x] Phase 5：显示本地 Run 详情、Langfuse 配置与已存评估结果；Langfuse 查询 API 不存在，UI 明确不提供 Trace 树/Token/Latency 假值。
- [x] Phase 6：Dashboard 增加真实本人审批历史摘要；未采集指标继续缺省。
- [x] Phase 7 本机：全量 pytest 206 passed / 35.56s，Vite production build 与 `git diff --check` 通过。
- [ ] Docker 镜像验证：受保护临时目录阻断标准上下文；tar 上下文进入依赖安装阶段后，容器内 PyPI 请求 `unexpected EOF`。未启动容器/Compose，未部署。
- [x] 交付报告：`docs/frontend_redesign_report.md`。已列出 Langfuse Trace API、持久会话和 Docker 构建未完成边界。

## Phase 3.9：公开资料 RAG 证据质量与展示（已验收）

- [x] 保留 Phase 3.8 历史基线，扩展并经用户审核 30 条本地评测案例；4 项旧标签修订和 20 条新增案例均通过验收。
- [x] 本机 BGE-M3/pgvector Top-5：Hit@5 100%、Macro Recall@5 100%、MRR 88.41%、nDCG@5 89.22%、Context Precision@5 29.57%、Context Recall@5 100%。这属于已观察集合，不是盲测；未运行答案/拒答评估。
- [x] 评估中心新增真实报告卡片与逐条案例；通过认证只读 API 加载，无页面触发模型调用。
- [x] 新增 5 分钟演示讲解路线，突出 LangGraph、权限边界、审批、RAG 与评估结果。
- [x] 全量 pytest 202 passed / 31.08s；Vue 生产构建通过；`git diff --check` 通过。仅有既存 LF/CRLF 提示；不部署、不推送。

## 下一阶段：本地演示已可展示

## 2026-11-30：客服对话体验与业务场景丰富化

- [x] 审计 `/chat` 路由、订单/物流节点、MockShop 工具、政策 RAG、退款审批、checkpoint 与快捷入口；清单见 `docs/customer_scenario_catalog.md`。
- [x] 首页按订单物流、退款退货、质量、售后进度、复杂问题分组；历史售后查询明确标为待开发并禁用。
- [x] `/chat` 支持同身份复用 Thread；复用现有 LangGraph checkpoint 保存最多 20 轮对话，并通过 tenant/user 校验继续和恢复权限。
- [x] 只接续明确澄清上下文；普通新问题重新路由，每轮清除旧工具/证据/审批输出；pending 审批 Thread 返回 409。
- [x] 改善订单/物流回答语气；不改 RAG Prompt、已验证政策约束或业务规则。API 没有 Metadata 则不在 UI 伪造。
- [x] 增加路由、多轮、恢复、跨身份隔离、pending 审批边界测试；不改 45 条开发集、OOS 或公开评测集。
- [x] 定向测试 69 passed；全量 pytest 213 passed / 36.47s；compileall、Vue build、diff check 通过。
- [x] 外部 API 调用 0；未改持久数据库/向量库、未部署、未提交或推送。报告见 `docs/customer_experience_upgrade_report.md`。

1. 按 `docs/demo_talk_track.md` 演练 5 分钟流程。
2. 用户验收展示页后，再决定是否同步到运行容器；本轮没有部署。

## 2026-11-29：Phase 3.7 答案生成与政策边界筛查（用户验收通过）

- [x] 用户授权使用现有 `Qwen/Qwen2.5-7B-Instruct` 对批准的 30 条问题/检索证据生成答复；共 23 次 API 调用，7 条直接受约束输出未调用模型。
- [x] 归档 30 条完整答复和证据；同一答案复用于两个排序一致的向量库，未重复调用模型。
- [x] Token 记录：输入 27,863、输出 1,354、合计 29,217；精确模型费用未查明，不推断免费。
- [x] 规则筛查：引用来源集合匹配 28/30；4 条 no-answer 的不确定/人工核验措辞 4/4。此类筛查不是语义准确率。
- [x] 对照政策原文形成 13 个初步 Bad Case 候选；分类和可能原因仍待用户逐项核验。未改 Prompt、业务行为、政策原文或检索结果。
- [x] 全量 pytest **188 passed / 34.46s**。
- [x] 用户确认本阶段可通过；13 个候选记录为后续观察，不立即改 Prompt/规则。Qwen Embedding 批量对照暂缓，优先真实语料试点。

## Phase 3.8：公开资料 RAG 试点（本机检索已验收）

- [x] 核实 ABCD/JDDC/CSDS 许可、获取路径和用途边界；未导入许可不明确的 JDDC/CSDS 对话。
- [x] 准备 8 条仅针对 eBay.com US 官方 Help Center 的原创中文摘要：`data/public_knowledge.jsonl`；中文源/许可登记 `docs/PUBLIC_DATA_SOURCE_REGISTER.md`；中文语料说明 `docs/PUBLIC_KNOWLEDGE_BASE.md`。
- [x] 用户指示继续后，批准这 8 条内容用于本机隔离检索；所有行保持 `allowed_for_external_api=false`。用户已审核通过 10 条查询标签，案例状态为 `user_approved_local_only`。
- [x] 本地 JSONL 预检 8 条、0 issue；中文摘要使用原切分方式生成 8 chunks。上一轮英文摘要实验 8 docs/10 chunks 独立保留。
- [x] 新增本地 CPU BGE-M3 CLS dense Embedding 实现；模型保存在 D 盘，1024 维且 LFS SHA-256 校验通过；API 调用 0。
- [x] 在独立 PostgreSQL experiment `public-ebay-us-v1-zh-bge-m3` 写入 8 docs/8 chunks；英文实验 `public-ebay-us-v1-bge-m3` 保持 8/10；原 `phase3-bge-m3-free-v1` 保持 12/12。
- [x] 用户审核后复跑中文 10 条 Top-5 查询：8 个有标签样本 Hit@5 100%、Macro Recall@5 93.75%、MRR 91.67%、nDCG@5 86.96%；单次 P50/P95 292.1/438.0ms；跨平台泄漏 0。指标与限制见 `docs/PUBLIC_RAG_EVALUATION.md` 和 `reports/phase3/public_rag_evaluation_zh.json`。
- [x] 全量 pytest **198 passed**；专项测试 **24 passed**；`git diff --check` 通过。
- [x] 用户审核通过 8 条中文摘要和 10 条 `expected_documents` / `expected_behavior` 标签；PUB-EBAY-07 是语料未覆盖案例，PUB-EBAY-09 仅召回 1/2 个预期来源。中文与上一轮英文结果分开保存、不混算。
- [ ] 需要答案生成/拒答评估时，先确定本地模型方案或另行获得外部 API 授权；当前阶段未运行 LLM，也未验证拒答行为。

## 2026-11-29：Phase 3.6 免费 BGE OOS 检索评估（完成；等用户验收）

- [x] 用户审核通过 30 条 OOS 测试集；与原 45 条开发集分开保存和报告。
- [x] 免费 `BAAI/bge-m3` 对 30 个查询生成同一批 query vectors，并同时检索独立 Chroma/pgvector；Top-5 有标签指标：Hit 100%、Macro Recall 94.2%、MRR 0.931、nDCG 0.912。
- [x] 26 条有文档标签问题两库排名来源一致 30/30（含过滤用例）；检索 Bad Case 0。4 条无答案案例仅归档最近结果，不宣称拒答通过。
- [x] 单次本地 P50/P95：Chroma 3.631/13.646 ms；pgvector 14.339/72.752 ms。单轮运行仅作观察，不作为性能结论。
- [x] 全量 pytest **186 passed / 35.35s**；更新过滤测试和 Phase3 报告。
- [ ] 等待用户验收本轮检索结果；Chat 生成/拒答评测另需确认是否允许消耗聊天模型额度；Qwen Embedding 批量对照另需确认费用策略。

## 2026-11-29：Phase 3.2 SiliconFlow Embedding Adapter 与隔离（完成）

- [x] 新增直接 `httpx` SiliconFlow Adapter：批量、有限重试、超时、维度/响应顺序校验、Token/延迟/请求指标；费用仅在明确配置单价时估算。
- [x] Chroma collection 和 PG 知识文档/Chunk 均支持模型 + experiment namespace；默认旧 Chroma collection 名保持不变。
- [x] 新增可逆 Alembic revision `c7d4129a5ef0`，旧 PG 行归入 `default`；专用 esa25 知识表仍为 0 docs / 0 chunks。
- [x] 21 项定向测试、全量 pytest **178 passed / 34.86s**；临时 SQLite migration upgrade/check/downgrade/re-upgrade、PG `alembic check`、compileall、离线 lock check、diff check 全通过。
- [x] 真实 Embedding API 请求 0；未生成或写入任何实验向量，旧 Chroma 不变。GitHub/Actions 与部署仍延后。
- [x] Phase 3.3：官方/账户模型目录确认与 2 次合成文本探测完成；两模型均返回 1024 维。结果与费用边界见 `reports/phase3/embedding_model_probe_2026-11-29.md`。
- [x] Phase 3.5 草案审核和 Phase 3.6 免费 BGE 检索评测已经完成；见本页顶部当前状态。

## 2026-11-29：Phase 3.4 / 3.5（BGE 索引完成；OOS 草案待审核）

- [x] 按用户决定改用免费模型 ID `BAAI/bge-m3`；官方目录确认可用，合成探测 1024 维。
- [x] 使用现有 12 政策 / 12 chunks 生成 2,028-token 向量批次；同一批写入独立 Chroma collection 与 PG experiment `phase3-bge-m3-free-v1`。
- [x] 读回核对：两库各 12 chunks，文本集合一致；向量最大绝对差 `6.7843e-9`（存储浮点精度差）；旧 Chroma 仍为 12 条。
- [x] 新增可复现索引脚本和同向量写入支持；全量 pytest **182 passed / 35.39s**。
- [x] 起草 30 条 OOS 问题与候选证据，原 45 条未改；没有将草案发送到任何模型/API。
- [ ] 等待用户审核 `data/evaluation/phase3_embedding_oos_v1.draft.json` 的问题、证据文档和预期行为；审核前不运行正式 OOS。
- [ ] Qwen 大批量向量尚未生成；需先确认其实际价格/账户扣券策略，避免未知费用。GitHub/Actions/WSL/Compose 未触碰。

## 2026-11-29：Phase 3.1 Embedding/RAG 盘点（完成）

- [x] 只读检查现有 SiliconFlow Embedding 工厂、model/base URL/timeout/retry；确认无请求计数、延迟、usage/cost 记录。
- [x] 实测政策来源 12 份、现有切分 12 chunks、400/0；现有 Chroma collection 12 条 BGE-large 向量。
- [x] 只读检查 PG：revision `a82051f36e91`、pgvector 0.8.7、知识表 0 documents/0 chunks。
- [x] 检查模型/维度 Metadata 位置、实验隔离缺口、评估集 45 条/36 evidence-labeled 与指标缺口。
- [x] 输出盘点报告 `docs/phase3_1_embedding_rag_inventory.md`。
- [x] 无 API 请求、无向量写入、无政策或评测真值变更。GitHub push/Actions 继续延后至电商数据链路完成。
- [x] Phase 3.2：扩展现有 Embedding Adapter 与实验命名空间；离线测试和专用 PG 迁移完成，详见 `docs/phase3_2_embedding_adapter.md`。
- [x] Phase 3.3：官方 Model ID 确认 + 最小合成 Embedding API 探测；结果记录在 `reports/phase3/embedding_model_probe_2026-11-29.md`。
- [x] Phase 3.4：使用免费 `BAAI/bge-m3` 写入独立 Chroma/pgvector 实验空间；12 chunks、同一批向量、1024 维，原 collection 未改。
- [x] Phase 3.5 草案：新增 30 条 OOS 候选，未向任何模型/API发送测试问题；等待用户审核标签后才能开始正式评测。
- [ ] 正式对照实验等待 OOS 草案审核；Qwen 批量索引等待费用确认。

## 2026-11-29：V2.5 Phase 2 pgvector RAG（本机实现；发布延后）

- [x] 用户要求：先不推送 GitHub/运行 Actions；先完成电商数据链路后统一处理。
- [x] 保持 Chroma 为默认；新增 `V25_RAG_STORAGE_BACKEND=pgvector` 可选开关。
- [x] 增加版本化政策文档/Chunk 模型、1024 维 pgvector 列与 Alembic 增量迁移。
- [x] 增加租户/公共 scope 精确 Top-K Retriever，复用既有证据 DTO 和 RAG 答案链。
- [x] 增加默认 dry-run 的索引脚本；真实写入要求显式 `--apply --confirm-external-embedding`。
- [x] 离线定向测试 **13 passed**；临时 SQLite migration upgrade/check/downgrade/re-upgrade 通过；全套 pytest **170 passed / 31.40s**；compileall、`uv lock --check --offline` 与 diff check 通过。
- [x] 专用本机 `esa25` PG 增量 migration 至 `a82051f36e91`；`alembic check` 无 drift，1024D vector 列及两个新增知识表确认，Fake Embedding 只读检索 SQL 返回空结果。
- [x] 新增共用同一批查询向量的 Chroma/PG 对照脚本；指标只计算 36 条 evidence 标注案例并隔离标记开发集。
- [ ] 真实 API Embedding 与 36 条 Chroma/PG 检索对照尚未执行；外发授权前不索引政策文本、不向模型发送评估问题。
- [ ] 阶段验收前继续完成可做的离线检查；真实 Embedding 调用前向用户确认发送的 12 份政策原文及 45 条开发问题。
- [ ] Phase 3 实现并跑通电商 ticket/message/order 数据链路；该链路完成并需用户验收前，不推送 GitHub、不触发 Actions。

## 2026-11-22：Phase 3 Bad Case 闭环

### 验收状态

- [x] 用户于 2026-11-23 接受 Phase 3；阶段关闭。
- [x] 用户批准 Phase 4 临时库实现和持久库迁移；本地实现、WSL 部署与真实库迁移均已完成，详见 `docs/phase4_sqlite_identity_migration_plan.md`。

### 2026-11-23 后续回归完成

- [x] 用户复核通过后完成政策边界修复、必要证据标签收窄、检查器同义项优化与请求超时/进度机制。
- [x] 全量 pytest **137 passed / 18.14s**；真实 OOS-v2 回归指标 Hit@4 100%、Macro Recall@4 100%、答案/拒答/引用规则筛查均 100%，Bad Case 0。
- [x] 本地交付提交经 amend 为 `48cd754` 并推送；用户报告 WSL 三容器 healthy，`verify_phase6` 和 `verify_v21` 全 PASS（EXIT=0）。
- [x] 排查 GitHub Actions 红叉：确认是 pytest collection 导入 `scripts`/`tests` 失败，与 API Key 无关；补充 package markers，本机全量 pytest **137 passed / 18.46s**。
- [x] CI 导入修复提交 `793f259` 已推送；GitHub Actions run `45163773462` 成功。
- [x] 只读检查 SQLite 备份和当前库：两者完整性均 `ok`；备份为迁移前结构且未纳入 Git。

### Phase 4：Webhook 店铺身份键与 SQLite schema version（已部署并验收）

- [x] 新库/旧库使用 `PRAGMA user_version=1`；旧库表 rebuild 在事务中保留记录，失败会回滚，未来版本会在建表前拒绝启动。
- [x] Webhook event 与 platform order state 的键/查询均包含平台、租户、店铺及本地事件/订单 ID；事件查询 API 校验 tenant-store 映射。
- [x] 临时数据库测试覆盖迁移、重复初始化、回滚、未知新版本、跨店铺重复编号和幂等冲突。
- [x] 全量 pytest **142 passed / 17.52s**。
- [x] 提交 `d15d6f3` 已推送，GitHub Actions run `45169866834` 成功。
- [x] 用户明确授权后，使用 SQLite 在线备份 API 创建 `data/support_agent.db.bak-20261123-200521-pre-phase4`；备份完整性 `ok`、版本 0，迁移前保留且未纳入 Git。
- [x] 通过既有脚本同步并部署到 WSL `/opt/project2`；三容器 healthy，`verify_phase6.sh` 与 `verify_v21.sh` 全部 PASS。首次运行发现 verifier 漏传 `store_id`，修正后同步并完整重跑通过。
- [x] 实际挂载库完整性 `ok`、`user_version=1`；两张复合主键含 platform/tenant/store，存量数据保留。
- [x] 修复与阶段记录提交 `fe1aeb2` 已推送；GitHub Actions run `45172043824` 全部成功（pytest、Vue build、Compose config、Docker build、无 Key smoke）。
- [x] Phase 5：部署流程增加 SQLite 只读后置检查（完整性、schema version、tenant/store 主键）；WSL 全流程复验通过，bash 语法检查通过。文档：`docs/phase5_migration_verification.md`。
- [x] Phase 5 检查和文档已在 `20e954e` 推送；GitHub Actions run `45180300306` 成功（pytest、shell syntax、Vue build、Compose config、Docker build、无 Key smoke）。

### Phase 6：OOS 完整答复审计与矛盾回归

- [x] 用户确认 12 个历史候选案例分诊后，检查最新 OOS-v2 全量实际回答；新增完整答复/证据 JSON 存档，覆盖规则通过案例。
- [x] 存档复核发现 HOLDOUT-07 旧答复错误拒答且自相矛盾：同一答复既称无法确认节假日定义，又称节假日不计入工作日；POL-06 实际已有明确规定。
- [x] 增加 POL-06 工作日定义窄规则和分类回归器反向断言测试；定向测试 **35 passed**，全量 pytest **145 passed**。
- [x] 同一 OOS-v2 数据集/模型真实重跑：Hit@4、Macro Recall@4、答案/拒答/引用来源筛查均 100%，筛查 Bad Case 0；HOLDOUT-07 现答复与政策一致。指标只表示规则筛查，不是语义准确率。
- [x] WSL 更新流程已部署；schema/RAG smoke、Phase 6、V2.1 全通过，三容器 healthy。实时认证 `/chat` 对节假日问题直接返回 POL-06 规则，没有矛盾拒答。
- [x] Phase 6 代码、完整答复档案和复核文档已在 `e5e7cf2` 推送；GitHub Actions run `45189567933` 成功。
- [x] 用户于 2026-11-24 验收 Phase 6：HOLDOUT-07 修复与逐案例答复档案通过复核。
- [x] 文档一致性收尾：同步架构、状态页与计划中的测试数字、部署状态及验收状态；检查差异和遗留备份未跟踪状态。

### 下一阶段提案：RAG 证据支撑边界评估

- [x] 只读审查 Retriever、答案生成、引用核验、显式冲突检测、边界测试及现有 OOS 数据状态。
- [x] 整理独立人工标注案例、claim 级审计报告和低风险加固方案：`docs/rag_grounding_assessment_plan.md`。
- [x] 用户已同意阶段范围、约15条案例和人工证据标注方式；候选集已完成。
- [ ] 用户审核候选案例、预期行为及证据标签；审核通过后实现独立运行器和计分单测。
- [ ] 案例审核通过并准备真实 Chroma/LLM 运行时，单独确认是否授权向已配置 SiliconFlow/Qwen 发送本批问题、证据与模型回答。

### 本机实施与验收

- [x] 保留 Phase 2 实机验收结论；按用户新指示继续后续阶段，不再在每个普通阶段完成后停下来等待。
- [x] OOS runner 增加机器可读 Bad Case ledger：记录案例、期望/实际回答、证据、自动筛查类别与原因，并预留人工根因复核和修复回归字段。
- [x] 明确允许的人工根因类别 DATA/CHUNK/RETRIEVAL/GENERATION/BUSINESS/ABSTENTION；自动筛查不冒充人工定因。
- [x] Mock 评估器单测 5 passed；全量 pytest **117 passed / 20.70s**。没有运行真实 OOS、调用模型、修改政策数据、数据库或容器。
- [x] 初始新增离线特征测试：无关证据合法引用、互相冲突的政策内容、证据内指令样式文本。初始假模型用例只记录当时结构缺口，不视为安全通过；后续经确认补上窄范围直接冲突保护。
- [x] 更新 README/ARCHITECTURE 的过期状态、权限模型和已报告的 WSL 验收；未提交或推送。
- [x] 经用户批准，以已配置的 SiliconFlow Embedding 对 12 份虚构政策和 24 条合成相关/无关探针计算距离；未调用聊天模型、未修改索引/数据库/业务行为；报告见 `data/evaluation/oos/embedding_distance_calibration_v1.md`。
- [x] 校准观察：12/12 可回答探针目标政策进入 Top-4；可回答目标距离 0.6516–1.1380，无答案最近距离 0.9072–1.1817，区间明显重叠，不能安全设定统一距离阈值。
- [x] 用户批准仅处理明确冲突：相同命题在检索证据中一处明确肯定、一处明确否定时，生成前停止并给出带引用的人工核验答复；不引入全局距离阈值。
- [x] 增加冲突短路测试、范围例外/不同退款阶段/无关主题不误报测试、无理由词组识别测试；全量 pytest **126 passed / 20.28s**。
- [x] 更新 WSL 同步脚本，包含新的冲突识别模块、答案约束和答案入口，并在容器内验证直接矛盾短路及范围例外不误报。
- [x] 用户报告较早的“直接冲突/范围例外”版本已在 WSL 通过新增容器 smoke 与 phase6/V2.1 verifier（EXIT=0）。此证据不覆盖本轮新增的复合查询扩展。
- [x] 当前本机查询扩展回归 OOS-v1：Hit@4 15/15、Macro Recall@4 100%；答案规则初筛、拒答边界、引用标签匹配均 15/15。OOS-05 已参与调优，结果仅作回归，不是盲测。
- [x] 用户审核通过 OOS-v2 的 15 个问题、预期行为和证据编号；扩展独立 runner 的 `--dataset` 参数，报告与 Bad Case ledger 按数据集分开输出。HOLDOUT-04 专门测试已观察到的凭证格式边界，因此不宣称整套是完全盲测。
- [x] 用户另行授权向 SiliconFlow/Qwen 发送 OOS-v2 问题、检索证据及答复；真实运行完成，报告和 ledger 分别写入 `rag_oos_v2_holdout_report.md` 与 `rag_oos_v2_holdout_bad_cases.json`。
- [x] 用户于 2026-11-23 确认逐案分诊并授权继续；确认真实回答问题、检查器误报和证据标签争议分开处理。记录见 `data/evaluation/oos/rag_oos_v2_manual_triage.md`。
- [x] Codex 已完成逐案初步分诊，标注 3 个明确生成问题候选、2 个无依据细节候选、4 个检查器误报、2 个证据标注争议和 1 个回答不完整候选；详见 `rag_oos_v2_manual_triage.md`。根因 ledger 保持待用户复核。
- [x] 用户复核通过后，修复拆修保修、凭证格式、发票金额、缺货、未寄回退款计时和付款次日发货推测；扩充等价短语检查。全量 pytest **137 passed / 18.09s**。
- [x] 更新后的真实 OOS-v2 回归完成：Hit@4、Macro Recall@4、答案要点/拒答要点/引用来源规则筛查均 100%，最新规则筛查 Bad Case 0；不得解释成语义准确率。
- [x] 定向回答和 checker 修复已在 Phase 3 交付中；后续 Phase 4 WSL 部署已同步当前源码。V2.1 与 Phase 6 verifier 通过。


## 2026-11-22：Phase 2 业务权限模型

### 实施与验收（已完成；按用户要求暂停）

- [x] 只读检查 User/Tenant/Order/After-sale/Approval/AgentRun/Webhook、FastAPI、Repository、MockShop 与 LangGraph checkpoint。
- [x] 输出当前角色关系、越权面、代码入口和分层测试矩阵：`docs/phase2_permission_model_and_migration_proposal.md`。
- [x] 用户批准迁移提案；新增 schema 只在 pytest 临时库验证，未触碰现有 D 盘/WSL 业务库。
- [x] 实现 Customer owner、Service grants、Approver task assignment、自批阻止、Admin tenant 边界及 MockShop 先授权后读取。
- [x] 新增/修订权限回归；全量 pytest **115 passed / 20.29s**，保留测试，只窄修订过时权限期望。
- [x] 更新 README、演示手册、阶段状态、迁移与审计说明。
- [x] 用户报告已备份并迁移持久 SQLite；三个容器 healthy，`verify_phase6` 与 `verify_v21` 全 PASS（EXIT=0）。真实存量 NULL 审计字段重试返回同一申请。
- [x] Phase 2 实机验收闭环；按用户要求结束并暂停，不自动进入下一阶段。

### 当前暂停边界

- 新版启动会为现有 DB 增量建表并仅在缺列时新增售后审计字段；本会话未操作持久 SQLite/Chroma。用户已报告在 WSL 备份并迁移成功。
- 本次不启动 Compose、不更改 WSL、不提交或推送。
- Phase 2 验收后暂停，等待用户明确确认，不自动进入其他阶段。

## 2026-11-22：工程质量与开源竞争力优化（阶段 1 历史记录；后续 Phase 2 已获批准并完成本地实现）

### 阶段 1：工程审计（已完成；核心业务代码未修改）

- [x] 盘点当前工作区变更，区分上一轮 OOS 改进与本轮审计产物；不覆盖未提交内容。
- [x] 按实际代码核对 API、租户与订单权限、RAG 检索/引用/拒答、LangGraph 状态/路由/审批恢复、评估数据与指标、测试、Compose、CI、README。
- [x] 对每项标记：已实现且有测试、部分实现或风险，并列出源码与测试证据。
- [x] 运行当前全量 pytest：**105 passed / 17.99s**；未触碰数据库、Chroma 或容器。
- [x] 新建 `docs/engineering_audit_2026-11-22.md`，含架构图、核验矩阵、风险优先级与预计修改文件。
- [x] 同步更新本计划、`findings.md`、`progress.md`、`AGENTS.md` 与 `docs/project_status.md`。
- [x] 先汇报审计；核心权限/schema/RAG 业务修复待用户确认，不自动进入修改。

### 审计后续建议（原计划，已由下方 Phase 2 实施记录取代）

1. P0 核心可靠性：先由用户确认请求人/审批人访问语义和订单 owner schema，再改权限隔离；随后提交 RAG 无关证据/冲突/注入测试与最小拒答方案供确认。
2. P1 OOS：把现有 15 条作为开发回归集；定义并由用户审核新的 blind holdout，再补 Macro/Micro 与答案人工标注指标。
3. P2 Bad Case 闭环：统一归因类别、证据、根因复核、修复和回归。
4. P3 工程与部署：评估 schema migration、CI、Compose、日志追踪和本地性能基准；不从 Windows checkout 启动 Compose。
5. GitHub 展示：核心审计与指标口径确认后更新 README/架构图/复现方式/限制；不自动提交或推送。

### 阶段 1 当时边界（历史记录）

- 本轮只读检查核心实现；可新增审计/计划文档，不改核心权限、SQL、RAG、Graph 或业务规则。
- 不删除/覆盖数据库和 Chroma，不改 Git 历史，不提交或推送。
- 现有 OOS 改进有未提交工作区变更；保持原样，核对后仅在审计中记录。

## 2026-11-18：V2.1 电商集成扩展（当前任务）

> 新需求按增量项目处理：保留现有 V2 售后 Agent、模拟物流服务、Demo 身份、SQLite、LangGraph 和前端；新增一条 MockShop Adapter 集成链。所有店铺、订单、用户和物流事件均为虚构数据。本轮不能标记真实平台接入。

### Phase 0：现状盘点（已完成）

- [x] 检查仓库结构、API、Agent/Graph、数据库、身份、测试、Docker/Compose 和 README。
- [x] 跑基线测试并记录环境限制。
- [x] 输出复用项、新增项、顺序、风险和最小交付边界（见 `ARCHITECTURE.md`）。

基线：项目虚拟环境 `pytest` 为 **71 passed**；pytest cache 写入受 ACL 阻止产生 1 条 warning。`uv run` 不能初始化全局 uv cache（拒绝访问），改用 `.venv` Python 并指定新的项目内 basetemp 后成功。原 `.pytest-tmp` / `.pytest_cache` 保持未触碰。

### 增量架构结论

- **复用**：FastAPI 生命周期/请求追踪、Bearer DemoIdentity 的 user/tenant、SQLite `orders`、确定性 LangGraph 路由、现有 RAG 政策问答、已有物流 typed HTTP client、Pydantic、pytest、Compose/CI。
- **扩展**：订单数据模型补充店铺与平台标识（保持 V1 字段及规则）；权限服务按身份 scope 做 order/store 校验；Graph State/节点增加售后查询与申请流程；日志记录工具/平台调用的安全元数据；前端展示订单/物流/售后处理步骤。
- **新增**：`integrations/` 统一领域模型、协议、registry 与 MockShop Adapter/HTTP client；独立 Mock 电商 API；售后资格与申请的模拟服务及 SQLite 持久层；签名验证、webhook inbox 幂等记录与订单状态更新；扩展评估与 API/Adapter/Agent/Webhook 权限回归。

### 实施顺序

1. Mock 电商 API 与统一领域 Schema/基础 Adapter（本机代码与单元测试已完成；Compose/API 集成待做）。
2. Adapter/registry 及平台异常、状态映射；订单查询改为经 Adapter，逐步移除 Agent 对平台原始结构的依赖（当前进行中）。
3. 售后资格规则和模拟申请持久化；新增 LangGraph 分支与明确确认/权限检查，不触及真实退款。
4. Agent 对外暴露安全的售后工具/服务接口，补参数校验、租户/店铺权限、日志和异常映射。
5. Webhook 签名校验、SQLite 事件 inbox、event_id 幂等、状态映射与安全重试结果。
6. 扩充测试/评估，前端最小流程展示，更新 README、ARCHITECTURE/API/EVALUATION/INTERVIEW 文档。
7. Docker Compose 与 CI/WSL 验收；先做静态和离线检查，再按已确立的 WSL 部署流程提醒用户执行真实容器更新。

### 最小可交付版本（MVP）

一个 MockShop、固定虚构店铺/客户/订单，支持租户和用户范围的订单/物流查询、政策 RAG、售后资格检查；满足条件后仅创建 `pending_demo` 模拟售后申请并返回申请 ID，不宣称退款完成；Webhook 只处理签名正确且 event_id 未重复的模拟订单/售后事件。至少有 API/Adapter/Agent/Webhook/权限/幂等测试、Compose 启动说明和真实运行证据。真实平台、真实客户、真实退款、Redis/Kafka/微服务集群均不在范围。

### 当前风险/错误记录

| 项 | 证据/影响 | 处理 |
|---|---|---|
| uv cache 权限 | `uv run --locked pytest` 在启动前失败，D:\\caches\\uv 拒绝访问 | 继续使用项目 `.venv`，必要时指定项目内新 basetemp；不改 ACL |
| pytest 缓存 ACL | 基线为 71 passed，但 cache provider 写入 `.pytest_cache` 被拒，1 条 warning | 验收可加 `-p no:cacheprovider`；不删除或更改既有目录权限 |
| 现有订单数据缺少店铺/平台键 | V2 按 tenant_id 隔离，暂不能表达多店铺及平台原始订单状态 | 用向前兼容 schema 增量列/新表与显式 demo 映射，保留旧查询行为 |
| V2 写操作边界 | 当前只有退款人工演示审批，不做实际写回 | 新售后申请独立标为 demo request，增加确认和权限；不得改订单为“已退款” |
| Compose 运行副本 | WSL `/opt/project2` 已占 8000，Windows checkout Compose 会冲突 | Codex 不对 Windows checkout 执行 `compose up`；Docker 集成部署留到用户 WSL 流程 |

### 实施状态（2026-11-18）

- [x] Phase 0 现状盘点：基线 71 passed；确认此前没有平台 Adapter、售后资格接口、售后申请 API 或 Webhook。
- [x] Phase 1 Mock API 与领域契约：本机完成。独立 FastAPI 模块有固定虚构订单、物流、资格/申请/状态 API；API 与 Adapter 测试通过；Compose source 已配置服务。
- [x] Phase 2 Adapter 基础：业务协议、registry、typed client、字段/状态映射、HTTP/timeout/JSON 错误归一、Demo identity→store/customer 授权已完成；完整 Agent/Compose runtime 联调继续进行。
- [x] Phase 3 REST/SQLite 售后骨架：FastAPI 增加平台订单、物流、资格、申请、申请状态 endpoint；主 SQLite 保存幂等申请状态；写操作需 requester + 显式 confirmed；同一请求重试返回同一记录。
- [x] Phase 3/4 Graph Agent 首版：可识别显式“平台订单”提问，调用绑定当前 DemoIdentity 的 LangChain StructuredTools 查订单/物流/资格；售后路径复用现有 RAG 后补资格检查说明；Agent 不会代替用户确认提交。
- [x] Phase 4 UI 与申请状态展示：平台订单/物流/资格卡片，店铺 A/B 身份切换，先资格检查再明确确认创建演示申请。
- [x] Phase 5 Webhook：raw-body HMAC、schema、SQLite event inbox、event_id 幂等、冲突/过期事件处理及 tenant-scoped 状态查询。
- [x] Phase 6 本机测试/评估/文档：全量 93 passed，Vue production build 通过；新增 API、评估、面试文档。
- [x] Phase 7 CI/Compose/WSL 运行验收：用户报告提交 `43adc60` 后，未重启 mock-shop 连续两次执行 WSL 同步/验收；三容器 healthy，phase 6 与 V2.1 全部 PASS（EXIT=0）。

> 记忆更新：2026-11-16，采用用户最新的《Python Full-stack Agent Engineering — Autonomous Development & Interview Preparation》提示词。阶段 0–10 已结束；旧的“用户先设计、Codex 等待批准”流程已被新分工取代。Codex 自主负责技术方案与主力实现，用户通过代码讲解和学习材料理解项目。

## 总路线图

| 阶段 | 目标 | 状态 |
|---|---|---|
| 0 | 盘点 V1/V2 资产、依赖和运行环境 | 已完成 |
| 1 | FastAPI、SQLite、租户范围订单查询和结构化日志 | 已完成 |
| 2 | 云端 Embedding、政策索引、RAG 检索与基础评估 | 已完成 |
| 3 | LangGraph 单 Agent 路由及 `/chat` 接入 | 已完成 |
| 4 | SQLite checkpoint 与退款人工审批演示（不执行真实退款） | 已完成 |
| 5 | 评估、追踪、Bad Case 修复、检索/回答比较和政策约束层 | 已完成 |
| 6 | WSL Docker 运行验收与安全边界验证 | 已完成 |
| 7 | 新环境部署文档、忽略规则和数据目录持久化 | 已完成 |
| 8 | GitHub 公开发布与文件清单复核 | 已完成 |
| 9 | WSL Docker 用户登录触发配置只读审查；用户确认保留现状 | 已完成 |
| 10 | 将原始要求拆成可追踪清单，对照代码、测试、文档和实测证据做差距盘点 | 已完成；见 `docs/requirement_traceability.md` |
| 11 | 按 LangChain → LangGraph → RAG → SQL → FastAPI 次序完善代码绑定的中文学习手册 | 已完成；五章均已推送到 docs/learning/ |
| 12 | 补齐 P0 演示能力与受控故障注入 | 已完成（用户报告 2 条新增回归通过；部分故障边界继续透明标注未验证） |
| 13 | 从公开仓库干净克隆，复现 README 首次运行流程 | 已完成（用户报告依赖安装、53 项 pytest、health 200、订单 1001 为 200、无 token 为 401） |
| 14 | 校验架构/流程/SQL/权限/RAG/评估图文、演示记录和面试材料均与真实实现一致 | 已完成（阶段 13 首次启动证据和故障测试状态已对齐） |
| 15 | 主链路后的可靠性加固：自动测试、checkpoint 保护、Compose、容器及故障边界 | 已完成：CI 55 项、WSL 12/12（用户报告）、本机四条离线回归 4/4；Compose 缺 `.env` 与错误 bind 路径均完成隔离验收 |
| 16 | 可选真实生产化 | 当前用户明确选择“不做生产化”，本阶段暂停；不得接真实 IdP/云服务/商业物流或真实客户数据 |
| 17 | Vue 本地演示前端 | 首版完成：用户报告实机真实 API 链路成功，本机 Vite 构建通过 |
| 18 | V2.1 Demo 工程加固 | 本地四阶段和 WSL 两容器集成验收均完成（WSL 验收由用户报告） |

### 路线图边界

- 每个阶段推进一个可验收的小主题；Codex 作为技术负责人自主选取简单可维护方案，完成实现、测试和文档，再进入下一阶段。
- 进入每个学习主题前，Codex 先介绍模块在系统中的位置和当前代码，再边开发边写中文学习材料；用户无需先设计架构或编写核心代码。
- 阶段 10 只做需求追踪与差距盘点；不得把文档上写的要求自动算作实现完成，状态必须链接到代码、测试、评估或用户实测证据。
- 任何需要新增云端调用、暴露/复制 API Key、执行长时间安装构建、或改变 WSL Docker 运行状态的步骤，应在到达依赖点时说明并等待用户操作/确认。
- 按新版优先级先完成 P0；不为 P1/P2 延误交付，不引入多 Agent、Redis、PostgreSQL、Kubernetes、真实客户数据或真实退款。

## 目标

按用户给出的 Enterprise Support Agent V2 说明，小步完成本地可运行、可演示、可测试、可评估和可复现部署的项目；复用并保持 V1 业务规则一致，不覆盖 V1。

## 阶段

- [x] 阶段 0：盘点当前 V2、V1 资产、依赖和环境；给出迁移方案及最小结构。
- [x] 阶段 1：FastAPI、SQLite、日志、租户隔离和订单 API 已在项目虚拟环境通过测试及本地 HTTP 验收。
- [x] 阶段 2：真实向量索引、36 条有标注用例 Recall@4、SiliconFlow Qwen RAG CLI 回答链和来源引用检查已完成。
- [x] 阶段 3：经用户确认单轮 State 方案后，已实现 LangGraph 单 Agent 路由并接入 FastAPI `POST /chat`。
- [x] 阶段 4：SQLite checkpoint、租户范围审批状态、LangGraph interrupt/resume 演示完成；批准不产生业务写入。
- [x] 阶段 5：复用 V1 评估集建立 RAG/Agent 路由、工具参数/结果指标；加入 JSON 追踪、故障注入及 Bad Case 修复前后对照；完成 Top-2/4/6/8 检索对照、14 条 Top-4/Top-8 生成对照、逐例人工复核及本机政策约束层评估。
- [x] 阶段 6：用户确认最新路由加固在 WSL Docker 中通过；health、订单/无空格路由、异常/隐私/提示注入拒答、退款审批、POL-06 RAG、D 盘挂载及节点日志均已验收。
- [x] 阶段 7：发布就绪与可复现交接：修复全新克隆缺少未跟踪向量库时的 Docker 构建依赖；参数化数据目录且保留此设备默认路径；补全 Git/Docker 忽略项；更新首次部署文档并在 WSL 构建验证。
- [x] 部署收尾只读诊断：`systemctl is-active` 为空、`is-enabled` 为 `enabled`，systemd active 未证实。用户随后实测 Ubuntu WSL 为 Stopped 时触发 `Start-ScheduledTask`，`dockerd` ready、项目容器 healthy、health 200；计划任务恢复路径已验证，Windows 完整重启触发仍未验证，主机级配置未改动。
- [x] 阶段 6 验收脚本已在 WSL `the WSL project directory` 运行，全部检查通过，EXIT=0。

## 当前剩余工作

### 独立 RAG 样本外评估（2026-11-21）

- [x] 检查原 45 条 RAG 案例、现有检索评估、Chroma Retriever/Top-K 配置及已有 Bad Case 记录；不改原开发集和业务链路。
- [x] 新建 15 条 OOS 案例，覆盖口语表达、同义表达、组合条件、多意图、无答案/范围边界和模糊澄清；每题带预期、证据来源、预期行为、分类和人工可审的规则项。
- [x] 新增独立模块 `tests.oos`，复用现有 Chroma、Embedding、Qwen、Prompt 与约束层，默认 Top-K=4；命令为 `python -m tests.oos.run_oos`。
- [x] 首次生成 OOS 报告并保留基线 `rag_oos_v1_report_before_style.md`；定位机械话术、约束编号伪引用、运费边界过度补充与无关追问。
- [x] 加固回答 Prompt/政策约束；模糊退货资格先澄清；运费、退款、发货和超范围问题改为与问题相关的短答。Top-K 与业务 API 不变。
- [x] 最新真实 OOS 报告（2026-11-21 11:42 UTC）：Hit@4 100.0%、Macro Recall@4 95.6%、答案规则项 93.3%、拒答/范围边界 100%、引用标签匹配 100%；剩余 OOS-05 为 Top-4 未召回 RET-01/QUA-01。部分检查规则和一项证据标注有修正，前后比例不是严格同口径准确率。
- [x] 全量 pytest 105 passed / 15.00s；真实 OOS 复跑成功；发货时效约束合并文本并明确回应“明天能否到”。
- [x] 用户报告新版 WSL 三容器 healthy，`verify_phase6` 与 `verify_v21` 全 PASS（EXIT=0）；演示页已验证 OOS-05 修复生效。部署验收单独记录，不改写独立 OOS 评测快照。
- [ ] 用户审阅 OOS-05 的证据缺口，确认是否进一步改善召回；不自动提升 Top-K。

### V2.1 Demo 工程加固（本轮只做模拟，不做生产化）

- [x] 建立 `docs/v2_1_demo_reinforcement_plan.md`：范围限定虚构客户/订单、本地模拟身份和本地模拟物流 API；明确不接真实身份服务、商业物流 API、生产数据库或真实退款。
- [x] 阶段 1：README/材料与代码、测试证据对齐；CI 覆盖 `data/seed/`、`data/policies/`、`frontend/`、`scripts/`、`docs/`；添加 `uv.lock`，CI 用 `--locked` 校验，Dockerfile 用 `--frozen` 按锁安装；记录路由修复前后 30/35 → 35/35 的 Bad Case 证据。
- [x] 阶段 2：固定模拟 requester/approver persona，只有 approver 可决策；同租户自批 403、跨租户 404、重复决策 409，订单不变回归通过。
- [x] 阶段 3：LangGraph 物流意图 → typed HTTP client → 本地模拟 HTTP API；覆盖服务标记、JSON 校验、超时/服务错误和 Mock transport。容器间 HTTP 烟雾验收已由用户在 WSL 报告通过。
- [x] 阶段 4：Vue 演示、README/演示手册/项目故事/面试和学习材料已同步；生产迁移仅作为文档边界，不搭生产基础设施。
- [x] WSL 集成验收：用户报告 `update_wsl_and_verify.sh` 已同步并重建 `/opt/project2`；两容器 healthy，扩展 `scripts/verify_phase6.sh` 中阶段 6 与 V2.1 新增用例全部 PASS。此项是用户提供的运行结果，本会话未操作 WSL。
- [x] 前端角色切换修复：requester/approver 分离对话历史，审批任务单独跨角色保留，决定结果同步回请求人会话；Vue production build 通过。
- [x] 自然退款申请表达修复：`帮我申请订单 1001 退款` 等说法创建 `pending` 审批，而不是进入只读订单查询；审批人空状态新增引导。定向测试与前端构建通过。
- [x] WSL 集成回归：用户报告已运行 `bash /mnt/d/project_2/scripts/update_wsl_and_verify.sh`；后端路由及更新验收脚本已同步至 `/opt/project2`，双容器 healthy，扩展 verifier 全 PASS（EXIT=0），截图中的申请表达已正确生效。
- [x] 审批任务 UI 可见范围：任务卡和决定按钮限定为审批人页面；请求人仅保留自己的待审批答复。Vue production build 通过。
- [x] 用户浏览器验收：请求人/审批人页面隔离及审批卡仅审批人可见，用户确认通过。
- [x] 发布后图示建议复核：V2.1 交付一致性、模拟身份/审批人、本地物流 API、演示迁移说明均已完成；项目看板中的旧阶段状态已校准。
- **验收边界：**所有身份、物流和客户信息均为虚构；不触发真实外部 API，不把公开 Demo token 描述为认证；保留 `RAG_TOP_K=4` 和只读订单/演示审批边界。

- [x] 阶段 7.1：文档、忽略规则和 Docker 构建输入审查；用户 WSL build 成功证实 Compose 可解析。
- [x] 阶段 7.2：本地 Git 仓库文件清单和敏感/生成路径忽略规则由用户在 WSL 核查；`.env.example` 可跟踪，密钥与运行数据排除在公开提交之外。
- [x] 阶段 7.3：用户在 WSL `the WSL project directory` 同步发布就绪改动、重建并运行 11 项阶段 6 验收，数据挂载正确。

- [x] 逐例审查 Top-4/Top-8 生成答案；`docs/rag_answer_manual_review.md` 已记录全部 14 组。
- [x] 政策约束层 v1 已实现并完成 14 案例 Top-4/Top-8 评估；28/28 引用 ID 校验有效，重点 Bad Case 输出已人工审阅。
- [x] 用户在 `inbox` WSL 会话同步修正后的 `verify_phase6.sh` 并重跑：健康检查通过，11 个用例全部 PASS，EXIT=0；退款两阶段时限用例已通过。
- [x] 最终交付文档收尾：README、RAG 人工评审、Evaluation、项目状态和接续说明均与 WSL 最新部署/验收结果对齐；历史记录保留并明确标注为已被后续结果取代。
- [x] 阶段 10：完成需求追踪矩阵，逐条标为已实现、部分实现、未实现、未验证或不适用，并附证据位置与建议优先级；未运行测试。
- [x] 阶段 11：完成 LangChain、LangGraph、RAG、SQL、FastAPI 五章代码绑定中文手册，位于 docs/learning/；GitHub tree 已确认五章存在。
- [x] 阶段 12：本地 Demo 身份、租户权限、最小运行记录和 12 项故障库完成；用户报告全量 51 项和 WSL 11/11 通过，并报告新增 not_found 与 fake timeout 两条定向测试 2/2 通过。checkpoint 随机损坏文件已在阶段 15 隔离测试中验证为 fail-fast 且原文件不变；真实供应商 429/超时仍待验证；空 Key 配置已在隔离容器中验证安全降级。
- [x] 阶段 13：用户报告 D 盘全新 clone、venv/pip 安装、53 项 pytest 通过（18.39s）；API health 200、Bearer 订单 1001 查询 200、无 token 401。此次无 .env、无 API Key、无 WSL/Docker。
- [x] 阶段 14：已核对 README、项目故事、面试包、演示手册、需求追踪、故障库和项目状态；按用户报告更新 53 项测试及 clean clone API smoke，并保留未验证边界。WSL/Docker 主机记录采用不含机器路径和网络参数的概括描述。
- [x] 阶段 15 离线加固第一轮：GitHub Actions 55 项通过；临时 checkpoint 损坏 fail-fast/保留文件测试通过；Compose 模板检查、阿里云源 Docker 镜像构建、空 Key 容器的 health/order/RAG safe fallback smoke 全通过。无 Key 和演示数据仅用于 CI 临时环境。
- [x] 阶段 15 四条本机离线回归复核：使用项目虚拟环境和项目内 pytest 临时目录，4/4 通过（3.35 秒）；没有调用模型或操作 WSL/Docker。
- [x] 阶段 15 Compose 隔离配置检查：缺少 `.env` 时 `docker compose config` 返回非零并指出文件不存在；不存在的数据路径在配置解析阶段不会被创建。
- [x] 阶段 15 bind mount 防误建：将短语法改为长语法并设置 `bind.create_host_path: false`；Compose v2.39.1 的临时配置解析通过，目标仍为 `/app/data`。
- [x] 阶段 17 Vue 前端首版：用户报告安装和真实 `/api/chat` 演示成功；本机会话 Vite production build 通过。
- [x] 阶段 15 Compose 错误挂载运行态验收：临时项目使用唯一名称、BusyBox 本地镜像、无端口和 `network_mode: none`；不存在的 bind source 导致服务启动失败，错误明确报告 `bind source path does not exist`，宿主目录未创建；临时 Compose 资源已清理，原项目容器仍 healthy。
- [ ] 阶段 16 真实生产化：按用户最新指示暂停，不纳入 V2.1 执行。

## 本轮范围

阶段 0–15 与阶段 17 首版已完成。阶段 16 真实生产化依用户指示暂停；当前只执行阶段 18 的 V2.1 本地模拟改进，不接真实外部服务、不使用真实客户数据。

## 阶段 8：GitHub 公开交付（已完成；下方为历史记录）

- [x] 用户选择新建公开仓库。
- [x] 发布前最终密钥/运行数据检查并审阅首次提交文件清单。
- [x] 完成公开前忽略规则、文件清单、令牌格式和 `.env.example` 检查；创建本地初始提交 `e68a1cea3bc6f31cb7704c709f6273aae900ee04`，作者使用 GitHub noreply 地址。
- [x] 在 GitHub 创建空白公开仓库 `https://github.com/KaelLee335/enterprise-support-agent-v2`，未初始化额外文件。
- [x] 添加 origin、推送 `main` 并核对远端仓库可见性、文件树和 README/source/tests 内容。
- [x] 验证远端默认分支、README/source/tests 展示并提供仓库链接。

## 阶段 9：Docker 启动可靠性只读检查（已完成）

- 用户确认当前 Windows 用户登录触发符合预期，保持现状，不变更启动任务。
- 用户报告从 WSL 停止状态触发启动后，Docker 容器恢复健康；完整 Windows 重启后的自动恢复仍未验证。
- 本项目不因阶段推进而重启 WSL、停止 daemon、启动第二个 daemon、修改 systemd 或调整网络。

## 阶段 10：原始需求追踪与差距盘点（已完成）

### 目标

将附件中的核心要求逐项映射到当前仓库，区分实现与证据，找出真正缺口并形成用户可审阅的优先级建议。本阶段只读，不改业务代码、不执行测试，也不开始面试问答。结果见 `docs/requirement_traceability.md`。

### 执行步骤

1. 拆解附件中项目定位、固定业务事实、安全边界、技术能力、评估项、故障注入、交付物、用户/Codex 分工和工作纪律。
2. 对照现有 `src/`、`tests/`、`scripts/`、`docs/`、README 和已记录 WSL 验收，分别收集代码证据、测试证据、评估结果和运行证据。
3. 明确检查真实但未必已覆盖的要求：固定订单 1001 的 RET-01/QUA-01 事实一致性、后端强制租户边界、缺失用户认证的演示限制、故障注入清单覆盖度、架构图/演示记录/面试材料与实际代码的一致性。
4. 为每条写状态、证据位置、用户影响、风险和建议（保留/补文档/补验证/改代码）；未知项标为未验证，不推测通过。
5. 产出 `docs/requirement_traceability.md`，列出建议下一步任务；同步总计划、状态和工作日志。
6. 阶段验收：主要要求按域和故障案例逐项记录状态及证据；区分 Demo 租户隔离与生产身份认证；没有把未实现能力描述成已实现；没有改业务代码、运行测试或发起新云端调用。

### 需要用户参与的方式

- 对核心设计冲突或存在多个合理路线时，先准备现状、候选方案、影响和建议，再请用户决定；不把用户变成重复敲代码的人。
- 每个主题开始前由 Codex 介绍其系统位置、现有代码和技术取舍，再结合实现提供学习材料；用户通过讲解和运行结果理解，不需要先给架构方案。默认顺序为 LangChain、LangGraph、RAG、SQL、FastAPI。
- 不请求用户粘贴任何 Key；涉及云端调用时先确认数据范围和服务商。

### 不在本阶段范围

- 不更改 `RAG_TOP_K=4`，不新增云端调用，不触碰真实用户数据。
- 不改现有 `the existing scheduled task` 登录触发配置。
- 不实现生产化身份认证、真实退款、审批 RBAC 或多实例部署。

## 阶段 11：LangChain → LangGraph → RAG → SQL → FastAPI 学习手册（已完成）

### 当前系统介绍

V2 中 LangChain 负责拼接政策回答链：`PromptTemplate → Chat Model → StrOutputParser`；同一 RAG 路径还使用 Document/Splitter、Embeddings、Chroma Vector Store 和 Retriever。LangGraph 负责更外层的业务状态与流程分支。当前订单处理走确定性 Python/LangGraph 节点，没有注册 LangChain `@tool`、没有 `bind_tools`，权限不由模型选择工具决定。

### 本阶段目标

- 由 Codex 根据实际源代码解释 LangChain 组件的职责、输入/输出和与 LangGraph 的边界。
- 在 `docs/learning/` 产出中文学习文档，覆盖项目代码位置、Mermaid 数据流、可运行示例、必须理解/了解即可和 5–10 个检查问题。
- 解释 RAG chain 与 Tool calling 的区别；是否需要显式 LangChain Tool 由实际架构需要决定，不为了清单添加无用封装。
- 与用户的既定学习顺序一致，先 LangChain，再 LangGraph、RAG、SQL、FastAPI。

### 验收

- 文档准确对应真实代码，示例可运行或明确标注为示意；相关自动化回归通过后记录测试结果。
- 学习材料完成后总结关键点并自动进入下一主题，不要求用户先给出架构方案。

## 错误记录

| 错误 | 尝试 | 处理 |
|---|---|---|
| 首次 WSL 命令返回异常/不可读状态 | 先前会话从 PowerShell 调用 `wsl.exe` | 本轮把 WSL/Docker 运行状态列为待核实环境信息，不据此声称 Docker 可用 |
| pytest 默认临时目录及 `.pytest-tmp` 均被拒绝访问 | 默认运行；随后指定项目内临时路径 | 使用授权的本地输出目录作为 `--basetemp` 并禁用 pytest cache provider，6 项测试全部通过 |
| 首次环境安装命令返回后 pytest 模块短暂不可用 | 直接运行 `python -m pytest` | 重新核验虚拟环境并完成 editable 安装后测试可运行 |
| LangChain 依赖安装期间 Windows `openai` 文件被占用 | 并发安装尝试导致虚拟环境安装互相冲突 | 识别并停止本轮启动的残留安装进程，单独顺序完成安装；最终依赖安装成功，RAG 全量测试通过 |
| 当前会话无法调用 Docker CLI，`wsl.exe` 命令输出不可读 | PowerShell 检查 Docker，随后检查 WSL 命令 | 后续用户配置 Windows Docker CLI loopback relay；当前通过完整路径执行只读 Docker/Compose 检查 |
# 阶段 8 最新状态（2026-11-16，覆盖下方旧的待连接记录）

- [x] 创建公开仓库：https://github.com/KaelLee335/enterprise-support-agent-v2
- [x] 推送本地 `main`，提交 `e68a1cea` 与 `04503a1` 均已发布。
- [x] 核对 GitHub API、远端分支和文件树：105 项；未包含 `.env`、数据库/WAL、向量库、虚拟环境、缓存或 egg-info。
- [x] 本机 `main` 与 `origin/main` 同步；发布期间未更改虚拟网卡或路由。

阶段 8 已完成。上方遗留的“待连接”小节标题为历史记录，当前状态以本节为准。
# 2026-11-16 快速执行状态补记

- 用户截图报告 P0 身份/运行记录实现、全量 51 项测试、WSL 重建与 11/11 验收已通过；此会话按用户证据记录，尚未能独立复核。
- 阶段 11：新增 LangChain 中文初稿 `docs/learning/langchain.md` 和学习路线索引 `docs/learning/README.md`。内容基于本会话可读的公开代码快照；需执行器恢复后对照本机身份改造后的实现、核验代码链接和示例，并补充 LangGraph → RAG → SQL → FastAPI 章节。
- GitHub 公开仓库最后可读 `main` 为 `6a2c132`，仍未看到本地截图中的 P0 源码或学习目录。待本地 Git 工具恢复后核对是否推送；目前不通过 API 直接发布未经差异审查的内容。
- 近期阻塞：Windows 执行工具未启动（`helper_unknown_error: setup refresh had errors`），无法检查工作树或重跑测试。不得重复修改 WSL DNS/daemon/网络配置。

## 2026-11-16 后续更新

- GitHub API 已确认截图中两次提交：当前 `origin/main` HEAD 为 `12338a156975603bc4452e2fc1985100b312ad4c`，父提交为 `dbab8af...`。此前“main 仍为 6a2c132”的判断已过期。
- 阶段 11 LangGraph：已按当前远端源码新增 `docs/learning/langgraph.md`，并将索引从 LangChain 延伸至 LangGraph。它尚未做本地 git diff/测试/推送，待终端恢复后先核对再发布。
- 后续顺序不变：RAG → SQL → FastAPI。每章包含源码映射、流程图、示例、重点与自测题；完成文档后继续后续阶段，不要求用户先给架构方案。


## 阶段 16 旧版生产化提纲（当前暂停）

以下内容保留为历史路线说明；用户最新明确要求无需生产化，因此不执行本节工作。V2.1 只做本地模拟能力。

1. **范围与威胁模型**：确认目标用户、部署环境、数据等级、服务可用性要求和责任人；明确 Demo token 与模拟数据不能用于生产。
2. **身份与授权**：选定可信身份提供方，定义用户/租户映射、审批人角色、凭据轮换与审计要求。
3. **数据与状态**：确定数据库部署、迁移/备份/恢复策略、运行记录保留期、checkpoint 隔离和恢复目标。
4. **模型与 RAG 韧性**：定义超时、重试、限流、降级与供应商切换策略；补足真实 API 429/超时、检索失败和 checkpoint 损坏的隔离验证；重新评估语义正确性后才考虑改变默认 Top-K。
5. **部署与运维**：选择运行平台，制定密钥管理、日志脱敏、健康检查、监控告警、回滚和灾难恢复流程。
6. **验收门槛**：完成威胁建模、端到端权限测试、故障演练、备份恢复演练、部署复现及用户验收；明确每项证据和未覆盖风险。

阶段 16 不在当前工作范围。模拟身份、权限、审批和物流 API 按 `docs/v2_1_demo_reinforcement_plan.md` 执行，不接真实服务。

## 用户待办（下一次接续）

### 当前：V2.1 模拟外部客户主链已完成
本地实现、文档、WSL 两容器集成验收均已完成；WSL 结果由用户报告。V2.1 改动已由 `c8879bf` 推送至 `origin/main`。无需配置真实账号、API Key、云服务或客户资料。

### 暂不需要你做
- 不需要重建或重启 WSL/Docker。
- 不需要再次配置 API Key。
- 不需要重跑已由你报告通过的 53 项测试和 API 首次启动验收。
- checkpoint 随机损坏文件、Compose 缺 `.env` 配置失败和错误 bind 路径均已完成隔离验证；真实供应商限流/超时仍未验证，留待以后有明确演示需求时处理。

### 真实 API 演示提醒

- 用户计划后续配置真实 API 用于演示。在首次需要配置真实服务凭据或发送演示请求前，Codex 必须主动提醒用户，并说明服务商、请求数据范围、费用/额度影响和本机 `.env` 配置方法。
- API Key 只保存在用户本机 `.env` 或受控密钥存储中，不在聊天中索取或输出；未经确认不向新的服务商或模型发送数据。

## 当前执行顺序（用户确认：主链路完成后进行加固）

### 主链路状态：已贯通，按用户验收记录

`Bearer 身份/租户校验 → FastAPI 请求 → LangGraph 意图路由 → 订单只读 SQL / 政策 RAG / 退款审批 interrupt → 安全答复与运行记录`

证据分别来自用户报告的 WSL 11/11 验收、干净克隆 53 项 pytest，以及 clean-clone API smoke（health 200、带 Bearer 订单查询 200、无 token 401）。这些证据来自不同环境与步骤，不合并成单一指标。本阶段不重做已验收链路。

### 当前：阶段 15 可靠性加固

主链路已按验收记录完成。阶段 15 已完成：CI 55 项通过、Compose 解析/镜像构建/无 Key 容器 smoke 通过、checkpoint 损坏保护通过；本机四条离线回归 4/4（3.35 秒）；WSL 新镜像部署与 health 200、`verify_phase6.sh` 12/12 由用户报告。2026-11-17 本机会话完成 Compose 缺 `.env` 配置错误和错误 bind 路径的临时运行态验收；错误路径返回 `bind source path does not exist`、宿主路径未创建，临时资源已清理，现有项目容器仍 healthy。真实供应商限流/超时和生产化继续后置。用户计划后续用真实 API 演示，首次真实凭据配置或发送请求前必须主动提醒。
- 稳定延迟基线、语义正确性自动评估和生产级身份/RBAC/运维。
- 当前 Demo 保持虚构数据、固定演示身份、只读订单和演示审批，不扩展真实业务写操作。

若用户指出主链路还有未覆盖的业务路径，先把该路径写成验收场景，再据此规划实现；不得用加固项替代核心功能。

## 2026-11-25 — 企业工作台与 Langfuse 验收

- [x] Phase 0 审计：`docs/enterprise_workbench_audit.md`；基线 145 passed / 22.26s。
- [x] Phase 1/2：Vue Router 工作台、Dashboard、订单、审批、只读政策库、评估资产、可观测性页；新增授权过滤 API 和真实 LangGraph 节点事件。
- [x] Phase 3 代码：Langfuse Python SDK v5、默认关闭、LangChain CallbackHandler、Graph node span、导出脱敏、run-owner 校验的分类反馈。
- [x] Phase 4：展示真实本地评估文件、指标摘要和样本查看；开发集与已观测 OOS 单独标识，不执行评估或合并指标。
- [x] Phase 5 本地最终复验：编译通过、pytest 157 passed / 25.94s、Vue production build 通过、`docker compose config --quiet` 通过，README 与架构指南更新。
- [x] 用户确认 Langfuse Cloud v4.86.0、遥测范围和本机 `.env` 配置，并授权真实验收；合成 `/chat` 请求产生根 request Span、LangGraph node Spans 和 `ChatOpenAI` GENERATION。
- [x] 修复验收脚本的异步摄取竞态：等待关键观察齐全后再判定；复验 EXIT=0，观察数 15，root/graph/generation 均为 true。
- [x] WSL/Compose 部署（2026-12-04）：容器已用当前代码镜像 `project2-support-agent:latest`（schema v3）在 8000 端口运行且 healthy；`scripts/verify_phase6.sh` 24 项全 PASS、EXIT=0；`scripts/verify_v21.sh` 21 项全 PASS、EXIT=0。持久 SQLite 库未被重置。
# V2.5 阶段续作（2026-11-29）

- [x] Phase 0 工程审计/架构/重构计划交付；用户已验收。
- [x] Phase 1 数据层：SQLAlchemy/Alembic/psycopg、18 个模型、4 条增量 migration、幂等虚构 seed、租户范围 Repository、显式 PG 开关及 SQLite 默认回退。
- [x] 将审批、Dashboard、售后、Webhook、Agent Run、MockShop order scope 的 DB 函数接入 PG；LangGraph checkpoint 保留 SQLite。
- [x] PostgreSQL 16.16 实测迁移/schema drift、seed 幂等性、订单/MockShop 授权、售后幂等、Webhook 重复/冲突、审批分配/重复决定和 Agent Run 归属；FastAPI 订单 API owner 200 / cross-tenant 404 / missing token 401。
- [x] 全量 pytest 163 passed；编译、lock check、diff check、Compose config、Vue build 通过。
- [x] FastAPI + PostgreSQL route smoke：Dashboard、订单/AgentRun 列表、审批列表/历史、MockShop 订单授权、售后提交/幂等重试/所有权读取、签名 Webhook/duplicate/read；用合成 Adapter 响应，不请求外部平台。
- [x] 审批决定 API + LangGraph SQLite checkpoint resume 端到端：新申请写 PG、暂停状态落临时 SQLite checkpoint、分配审批人 HTTP 批准并恢复；非分配审批人 404、重复决定 409，测试 PG 记录与 checkpoint 临时文件清理。
- [x] 隔离 PostgreSQL migration/recovery：随机临时数据库 upgrade→seed 两次→downgrade base→upgrade head→Alembic drift check→custom dump→drop/recreate/restore；通过，且 `esa25` public schema 的对象清单及 migration revision 前后未变。旧事故仍如实保留在实施记录，禁止对当前 `public` 做 downgrade。
- [x] 本机验收等价 CI：pytest **163 passed / 32.31s**、PG API route verifier、迁移与恢复 verifier、锁文件、compileall、diff、Compose config、workflow YAML、Vue build 全通过。
- [x] GitHub Actions 远端运行结果；工作区已提交并推送。2026-12-07 核对：`origin/main` = 本地 HEAD
  （`81b4a46`），CI `Tests` 两 job 均绿；本条原写作「10 个本地提交，未推送」，已过期。
- [x] Phase 1 交用户验收：2026-12-04 用户同意，交接单见 `docs/phase1_acceptance.md`；Phase 2 尚未启动，需先确认范围。SQLite 导入仍需单独只读盘点、dry-run 和批准。

# Phase 2：票据运营闭环（2026-12-04 定范围）

范围与取舍见 `docs/phase2_scope.md`。三个原悬置问题的定论：票据数据走**合成语料 + 幂等导入**（不接外部平台）；**不做**真实租户接入，转为 Phase 3 入口条件（身份源、谁能创建租户）；V1 前端**冻结为只读参考**，V2 工作台是唯一开发目标。

- [x] 写 `docs/phase2_scope.md`：三个决策 + P2.1–P2.3 交付项 + 指标口径 + 明确不做的清单。
- [x] P2.1 票据语料与幂等导入：`data/tickets/demo_tickets.jsonl`、`src/support_agent/ticket_import.py`、`scripts/import_tickets.py`（默认 dry-run，`--apply` 写库，幂等键 `(tenant_id, ticket_id)`，冲突不覆盖）。8 条语料已导入演示库，12 项测试。
- [x] P2.2 票据运营指标：`GET /tickets/metrics`，按状态分布、未结时长、首响时长，只读、按身份可见范围计算；工单页四张卡片。11 项测试，全量 325 passed（含并发方新增用例）。
- [x] P2.3 票据与 Agent Run 关联的展示与核对口径：`GET /tickets/{ticket_id}/runs`，逐条消息判定 `linked` / `foreign_run` / `missing_run` / `unlinked`，并给出 `checked` / `resolvable` / `openable` 三个独立布尔（`checked=false` 表示根本没有编号可核对，不能读成「已核对」）。15 项测试，全量 350 passed。
