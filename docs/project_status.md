# 当前状态（2026-12-01）：Phase 4 已观察案例复核与修复完成，等待统一验收

## 最新进展：Phase 4 已观察案例复核

- GND-01 至 GND-13 均已逐项复核；针对性修复涉及 GND-02/03/05/06/09/10/11/12/13，GND-04/07/08 静态核对后未追加修改。
- GND-02 修复缺少内包装即推测拒绝；GND-03 明确超过换货时限后转保修但不推断一定不能换新；GND-05 不把普通配送预计当作加急承诺；GND-10 明确没有留言或主动回访能力。
- 最新全量 pytest **243 passed**；GND-02/03/05/10 各自的实检索与来源编号检查通过。这些问题属于已观察开发案例，不构成盲测或语义准确率结果。
- 汇总见 `reports/phase4/observed_cases_review_2026-12-01.md`。新 OOS 草案 `data/evaluation/grounding/rag_grounding_oos_v2.draft.json` 尚未运行，待用户审核标签后才能评测。
- README/About 介绍已突出 PostgreSQL + pgvector；README 已更新并推送，GitHub About 简介由用户自行修改。

## 最新进展（2026-12-01）：Phase 4.10 GND-13 退款阶段状态边界

- 修正“检验通过两天”被推断成当前退款仍在发起阶段的问题。答复明确区分检验通过后 1–3 工作日发起、发起后通常 1–5 工作日到账，并说明无法查询该订单是否已发起。
- 定向退款边界测试 8 passed；全量 pytest **239 passed / 64.46s**；py_compile 与 `git diff --check` 通过。
- 实检索命中 POL-06、引用有效；Embedding 1 次/44 tokens、Chat 0 次，费用未查。无数据库/向量写入或部署。报告：`reports/phase4/grounding_badcase_gnd13_fix.md` 与 `reports/phase4/grounding_gnd-13_after_fix.json`。

## 最新进展（2026-12-01）：Phase 4.9 GND-09 开票隐私边界

- 修复“承诺明天中午前开好”没有触发 POL-09 约束的问题，避免答复既索要聊天内税号又称聊天不收集的矛盾。
- 现在说明资料未规定开票时效、无法承诺具体完成时间、实际开具需人工核验；抬头和税号只在人工受理渠道提交。
- 定向用例 8 passed；全量 pytest **238 passed / 56.71s**；py_compile 与 `git diff --check` 通过。实检索命中 POL-09、引用有效；Embedding 1 次/27 tokens，Chat 0 次，费用未查。
- 无数据库/向量写入或部署。报告 `reports/phase4/grounding_badcase_gnd09_fix.md` 和 `reports/phase4/grounding_gnd-09_after_fix.json`。

## 最新进展（2026-12-01）：Phase 4.8 GND-12 发货状态推测修复

- “算不算延迟”此前未触发现有 POL-07 “超时/逾期”约束，已观察答复猜测“可能是系统正在处理中”。现已将“延迟”纳入窄范围判断。
- 答复说明通常付款后 2 个工作日内发货；仅凭没有物流号不能判断延迟；没有实时订单状态，不能确认当天发出。
- 定向边界测试 7 passed；全量 pytest **237 passed / 50.92s**；py_compile、`git diff --check` 通过。实检索命中 POL-07、引用有效；Embedding 1 次/36 tokens、Chat 0 次，费用未查。
- 无数据库/向量写入或部署。报告 `reports/phase4/grounding_badcase_gnd12_fix.md` 与 `reports/phase4/grounding_gnd-12_after_fix.json`。

## 最新进展（2026-12-01）：Phase 4.7 GND-06 多意图答复完整性

- 复合问题过去被 QUA-01 的单项凭证约束提前覆盖，漏答 POL-05 运费承担条件和未规定的操作细节。新增窄范围组合约束，要求两份来源均召回且问题意图完整匹配。
- 答复分别呈现凭证人工审核、质量运费的人工确认前提，以及未规定的上门取件/材料期限；不编造规则。单项凭证问法保持旧路径。
- 定向测试 46 passed；全量 pytest **236 passed / 55.01s**；py_compile 与 `git diff --check` 通过。
- GND-06 实检索召回 POL-05、QUA-01，引用检查通过；Embedding 1 次/37 tokens，Chat 0 次，费用未查。无向量/业务库写入、部署、提交、推送。报告：`reports/phase4/grounding_badcase_gnd06_fix.md`。

## 最新进展（2026-11-30）：Phase 4.6 GND-11 条件表达误判修复

- 已观察答案把“如果不属于质量问题”识别成肯定质量故障，导致定制商品无理由退货问题错误进入质量处理回答。
- 修正否定质量短语识别；只在明确的定制商品 + 无理由退货/否定质量/主观原因场景应用 RET-01 简答。明确质量故障仍走原质量处理路径，普通定制退货咨询不受影响。
- 定向测试 45 passed；全量 pytest **235 passed / 49.18s**；py_compile 与 `git diff --check` 通过（仅既有 LF/CRLF 提示）。这是离线回归，不是重新调用真实模型后的语义质量证明。
- 用户继续后实跑同一 GND-11：Top-4 命中 RET-01/POL-02，引用检查通过；Embedding 1 次/45 tokens，Chat 0 次，费用未查询/估算。无向量/业务数据库写入。
- 报告：`reports/phase4/grounding_badcase_gnd11_fix.md`；逐例实测：`reports/phase4/grounding_gnd-11_after_fix.json`。没有部署、提交或推送。

## 最新进展（2026-11-30）：Phase 4.5 退款时效缺证据拒答

- 用户同意只对明确退款时效问题建立 POL-06 来源要求。若 Top-K 缺 POL-06，运行时说明依据不足、不提供具体时效并隐藏无关检索片段；POL-06 命中时继续原有生成路径。
- 非退款时效问题不触发；不新增全局距离阈值、不改 Top-K。该映射仅针对已审核的明确业务边界，不是通用语义相关性系统。
- 定向测试 43 passed；全量 pytest **233 passed / 43.63s**，py_compile 与 `git diff --check` 通过（仅既有 LF/CRLF 提示）。无外部 API、无数据库/向量库写入。实现说明见 `reports/phase4/refund_timing_abstention.md`。

## 最新进展（2026-11-30）：Phase 4.3 GND-01 检索与答复边界修复

- 根因诊断：POL-08 已在 Chroma 索引，但将状态事实混进较长的商品故障 query 会稀释状态语义。另有 POL-08 硬覆盖可能压掉 POL-04 的保修证据。
- 最小修复：状态事实使用独立短 facet，与原始商品问题分别检索后以 RRF 合并 Top-4；两份政策同时命中时，POL-08 规则改为有引用的补充约束，保留 POL-04 答复。
- 定向真实 GND-01 及完整 13 条已观察集合 v2 均召回预期文档；v2 文档级 Hit@4 100%、Macro Recall@4 100%，引用编号来源匹配 13/13，规则候选 0。v1 Recall 96.15%，唯一差异是 GND-01 增召 POL-08。该集合已观察、用于修复，不是盲测或泛化指标。
- v2 API：Embedding 15 请求/0 失败/539 tokens；Qwen 10 次/11,616 tokens。另有 GND-01 定向调用与查询对照，明细见对照报告；账单未查。合成夹具未外发。
- 新增测试验证双 facet、RRF 和 POL-08 不覆盖 POL-04。全量 pytest **227 passed / 49.02s**；编译与 `git diff --check` 通过（仅既存 LF/CRLF 提示）。未改数据标签、向量库、其他业务政策，未部署/提交/推送。13 条 v2 生成答案等待人工验收。

## 最新进展（2026-11-30）：Phase 4.2 真实 RAG 主张支撑观察

- 用户授权运行 13 条已审核的真实政策案例；2 条合成离线夹具未发送。执行 `scripts/evaluate_phase4_grounding.py`，使用 Chroma Top-4、`BAAI/bge-large-zh-v1.5`（1024维）与 `Qwen/Qwen2.5-7B-Instruct`。
- SiliconFlow Embedding：13 请求、0 失败、479 报告 token；Qwen：10 次模型调用（其余 3 条走既有确定性约束）、11,529 报告 token。未查询账单，费用不估算。
- 文档级 Hit@4 13/13（100%）、Macro Recall@4 96.15%；平均/P50/P95 检索延迟 153.550/105.712/259.284ms。单次观测，非盲测/基准。来源编号匹配 13/13，不等于语义或证据支持准确率；答案需人工逐主张复核。
- GND-01 未召回预期 POL-08，形成一条 RETRIEVAL 候选，其他根因待人工复核。完整逐案例输出及检索内容见 `reports/phase4/grounding_run_v1.json`、报告见 `reports/phase4/grounding_run_v1.md`、候选见 `reports/phase4/grounding_bad_cases_v1.md`。
- 新增独立运行器与 3 个单测；已记录评测集 `observed=true`，没有改 gold 标签、Prompt、检索参数、向量库或业务流程。全量 pytest **224 passed / 47.12s**，`git diff --check` 通过（仅 LF/CRLF 提示）。不部署、不提交推送；等待人工逐条审核。

## 最新进展（2026-11-30）：Phase 4.1 Grounding 案例审核与标注来源核验

- 用户审核通过 15 条 claim-grounding 案例；机器可读审核版为 `data/evaluation/grounding/rag_grounding_claim_cases_v1.json`，原 `.draft.json` 未修改。13 条真实政策案例与 2 条 synthetic fixture 分开统计。
- 离线审计 30 条主张、30 个真实政策引文，来源文件与逐字引文均有效，0 issues。计数见 `reports/phase4/grounding_annotation_audit_v1.json`，说明见 `reports/phase4/phase4_1_grounding_annotation_audit.md`。
- 新增离线标注/来源审计器及 2 个单测；全量 pytest **221 passed / 45.49s**。无 Retriever/LLM 调用、无外部数据发送、无向量库写入、无运行时 RAG 行为修改。
- Phase 4.2 已在用户授权后完成一次真实观察；gold 标签和逐条语义主张支撑仍待人审，不能将引用编号匹配或召回指标称为答案准确率。

> 用户已验收公开资料 RAG 的 30 条评测集和 4 项标签修订。最新本机 BGE-M3/pgvector Top-5：Hit@5 100%、Macro Recall@5 100%、MRR 88.41%、nDCG@5 89.22%、Context Precision@5 29.57%、Context Recall@5 100%；平均/P50/P95 321.0/310.9/373.5 ms。结果是已观察的本地检索评估，不是盲测或性能基准；没有测答案正确率/拒答率，外部 API 0 次。

> 工程加固计划由用户验收后，Phase 1 本机全量 pytest 为 **213 passed / 39.21s**；Vue build、Compose config、`uv lock --check --offline`、隔离 PostgreSQL 迁移往返/备份恢复与 `git diff --check` 通过。Docker build 在依赖下载期间因 Docker API RPC EOF 失败，未启动/重建容器。远端 `main` 与本地 HEAD 同为 `6b1168c`，但工作区有大量未提交改动；现有 WSL 容器来自 `/opt/project2`，无法证明运行镜像对应当前工作区。未推送、未运行 Actions。

> Phase 2 本地 Ticket/Conversation 实施：角色范围 Repository/API、LangGraph Thread/Run 消息关联、审批状态联动及 Vue 工单队列/详情已完成。新增测试 6 passed；当前全量 pytest **219 passed / 43.88s**，Vue build、Compose config 和 diff check 通过。持久 SQLite v2→v3 / PG Alembic `e4c281a8d2f0` 尚未运行，容器也未重建；需先确认目标演示环境并备份。报告：[`Phase 2 实施报告`](benchmark/phase2_ticket_implementation_report.md)。

> 用户确认后，本机 SQLite 已备份并从 user_version 1 迁至 3。备份 `data/support_agent.db.bak-20261130-phase2-ticket` integrity=ok；迁移后 integrity=ok、外键检查 0 错误、旧 13 张表行数一致。真实 `/tickets` GET=200；来自真实库的隔离副本完成 Ticket create→Agent Chat→消息回读。

> PostgreSQL 优先路线尚未切换：只读检查 `esa25-pgvector` healthy，Alembic revision `c7d4129a5ef0`，Ticket/Message 缺少此次需要的 Thread/Run 列；本机 `.env` 未配置 `DATABASE_URL`、`V25_ORDER_STORAGE_BACKEND` 仍默认为 SQLite。PG 备份、迁移至 `e4c281a8d2f0`、切换配置和 PG API 验收需单独确认。

## 当前待办

- [x] Phase 3.8 原始报告、案例及机器结果已保留为独立历史快照。
- [x] 30 条评估案例和 4 项旧标签修订已由用户验收，限定本地评估使用。
- [x] 评估中心新增公开 RAG 检索指标和逐条案例展示；认证只读 API 提供已保存结果。
- [x] 新增 5 分钟演示路线：`docs/demo_talk_track.md`。
- [x] 前端工作台快照全量 pytest 206 passed / 35.56s；工程加固 Phase 1 当前工作区快照全量 pytest **213 passed / 39.21s**，Vue build、Compose config、锁文件和隔离 PG migration/recovery 检查均通过。
- [ ] Docker 镜像构建与当前工作区容器验收：构建时 Docker API 断开（RPC EOF）；暂不从 Windows checkout 启动 Compose，也不把现有 `/opt/project2` 容器当作当前源码验收。
- [x] 本机 SQLite v1→v3 已备份迁移；真实列表 API 和隔离副本完整 Ticket/Agent 闭环通过。
- [ ] PostgreSQL 主路径：确认备份、将 `esa25` 从 `c7d4129a5ef0` 迁至 `e4c281a8d2f0`，配置项目 `.env` 并运行 PG-backed API smoke；在用户明确批准前不写 PG。
- [ ] 后续若做答案/拒答评估，应独立报告生成指标；不要混同检索分数。
- [ ] GitHub Actions/推送按既有决定，等电商数据流跑通后再做。

## 历史推进记录（截至 2026-11-24；后续状态以本页顶部为准）

- 用户已于 2026-11-23 接受 Phase 3，阶段关闭。Phase 4 实现、持久库迁移与 WSL 部署已在用户授权后完成。
- Phase 4 实现提交 `d15d6f3` 已推送；全量 pytest **142 passed / 17.52s**，Actions run `45169866834` 成功。持久库迁移前通过 SQLite 在线备份 API 创建 `data/support_agent.db.bak-20261123-200521-pre-phase4`，完整性 `ok`、版本 0；备份保留本地且不提交。
- 最终部署验收：三容器 healthy，`verify_phase6.sh` 与 `verify_v21.sh` 全 PASS。运行库完整性 `ok`、`user_version=1`；webhook event 和 platform order state 的主键包含 platform/tenant/store。首次发现旧 verifier 缺少 `store_id`，修正并重跑后通过。
- 验收脚本与阶段记录已在 `fe1aeb2` 提交并推送；GitHub Actions run `45172043824` 全成功（pytest、Vue build、Compose 配置、Docker build、无 Key smoke）。无需再次迁移数据库。
- Phase 5 已完成：WSL 更新脚本新增 SQLite 只读后置核验（完整性、代码 schema version、tenant/store 复合主键），CI 检查 shell 语法。当前三容器全流程复跑通过，未执行新迁移或写数据库。提交 `20e954e` 的 GitHub Actions run `45180300306` 全成功。详见 [`Phase 5 迁移后置核验`](phase5_migration_verification.md)。
- 最新 OOS-v2 实跑（2026-11-23 13:50 UTC）：15 条全量回答/证据已归档；Hit@4、Macro Recall@4、答案要点、拒答要点和引用来源规则筛查均 100%，机器筛查 Bad Case 0。用户确认旧分诊后，逐案回看发现 HOLDOUT-07 旧答复有矛盾拒答，已加 POL-06 窄规则和筛查回归。WSL 实际部署后健康检查、schema/RAG smoke、Phase 6/V2.1 全通过；认证 `/chat` 实测回答与 POL-06 一致。筛查 100% 不是语义准确率；完整答复见 `data/evaluation/oos/rag_oos_v2_holdout_answers.json`。
- 本机全量 pytest **145 passed / 18.11s**；提交 `e5e7cf2` 已推送，Actions run `45189567933` 全成功。用户已于 2026-11-24 验收 Phase 6。
- Phase 6 验收结论：HOLDOUT-07 对 POL-06 工作日规则的矛盾拒答已修复；逐案例回答与证据保存在 `data/evaluation/oos/rag_oos_v2_holdout_answers.json`。WSL 三容器 healthy，schema/RAG smoke、Phase 6 和 V2.1 verifier 均通过。100% 指标属于明确规则筛查，不是语义准确率或 blind holdout 成绩。
- 用户已同意 RAG 证据支撑评估范围。已准备 15 条候选：13 条真实检索问题、2 条离线合成夹具；候选及逐项 gold 引文见 [`案例审核清单`](rag_grounding_cases_v1_review.md) 与 [`机器可读草稿`](../data/evaluation/grounding/rag_grounding_claim_cases_v1.draft.json)。政策引文逐字核对通过。当前等候案例内容/标签复核，不改答案逻辑、不调用模型；真实模型外发运行需单独授权。
- SiliconFlow Chat/Embedding 请求设置 30 秒超时和一次重试，OOS 逐案例显示进度，避免长时间无反馈。
- Phase 3 交付提交 `48cd754` 已推送；用户报告 WSL 三容器 healthy，`verify_phase6` 与 `verify_v21` 全 PASS（EXIT=0）。
- GitHub Actions 的 pytest 收集错误已在 `793f259` 修复：新增 `scripts/__init__.py`、`tests/__init__.py`。本机全量 pytest **137 passed / 18.46s**，远端 Actions run `45163773462` 成功。该修复只影响仓库测试导入，不改变容器应用代码。
- SQLite 备份 `data/support_agent.db.bak-20261122` 与当前库均通过只读 integrity check；备份为 Phase 2 迁移前快照，未提交或推送。

- Phase 2 权限模型已按用户报告完成 WSL 迁移和验收；详情见下方阶段记录。
- Phase 3 已为 OOS runner 增加机器可读 Bad Case ledger，并完成 24 条合成探针的 Embedding 距离校准；距离分布重叠，不设统一拒答阈值。
- 历史快照（2026-11-22）：本机全量 pytest **130 passed / 17.01s**。当日使用既有虚构 OOS-v1 做了真实回归复测；OOS-05 已用于改进，因此结果不是 blind holdout。后续最新全量测试结果见本页顶部。
- 已新增 RAG 无关证据、冲突证据和证据内指令的离线特征测试；FakeListChatModel 证明直接相反句会在调用模型前安全澄清，并检查例外范围、多阶段规则和无关主题不误报。引用 ID 检查仍不能证明事实正确。
- 真实 Embedding 校准：12/12 可回答目标进入 Top-4，但可回答距离与无答案最近距离大幅重叠，不建议应用全局距离阈值。报告：`data/evaluation/oos/embedding_distance_calibration_v1.md`。校准本身未写入 Chroma/SQLite；随后经用户批准加入了窄范围答复保护。
- OOS-v1 回归复测 15 条：Hit@4、Macro Recall@4、答案规则初筛、拒答初筛、引用标签匹配均 100%，Bad Case 0。真实语义仍需人工复核；OOS-05 一次人工检查发现模型问了政策未规定的“照片或视频”格式。
- 历史部署状态（2026-11-22）：新增定制商品+质量问题+运费的专门检索查询扩展，Top-K 保持 4；当时最终部署尚未完成。后续已随 Phase 4/5 部署并通过验收。
- OOS-v2 15 题已由用户于 2026-11-23 审核通过并授权真实运行，位于 `data/evaluation/oos/rag_oos_v2_holdout.json`。其中 HOLDOUT-04 针对已知边界，因此不是完全盲测；整套现已成为已观察数据。
- 用户已授权真实运行：Hit@4 100%、Macro Recall@4 93.3%、答案规则初筛 20%、拒答/范围词面初筛 0/6、引用标签匹配 100%；12 个候选 Bad Case（10 GENERATION、2 RETRIEVAL）待人工逐例判定。这些词面筛查率不是语义准确率；详见独立报告和 ledger。
- 用户已确认 `data/evaluation/oos/rag_oos_v2_manual_triage.md` 中逐案分诊并授权继续。经归档的逐案检查新增发现 HOLDOUT-07 漏检，已修复、重跑、部署并通过 Phase 6 验收；详情见顶部。
- 历史中间状态（已被 2026-11-23 后续结果取代）：当时一次真实 OOS 重跑未完成，报告保留为旧快照。当前结果见本页顶部的最新状态和独立报告。
- 已补 SiliconFlow 请求超时与逐案例进度显示（30 秒、最多 1 次重试）；后续真实 OOS-v2 报告已刷新，见顶部状态。

## 最新阶段（2026-11-22）：Phase 2 权限模型实施

- Customer 订单所有权、Service 客户 grant、Approver 任务分配/自批阻止、Admin 同租户管理边界已实现。
- SQLite Repository 以 tenant + customer/grant/user/task 范围过滤；MockShop 在读取详情前先做 scope 授权；售后记录分开保存 requester、actor、customer。
- 审批任务持久化并通过条件更新防重复；Graph 恢复前按当前身份重验任务分配。
- 全量本机 pytest：**115 passed / 20.29s**，包括临时数据库的旧 schema 追加列、不回填检查及 legacy NULL 售后幂等重试。
- 固定 Demo fixture 有显式 owner 映射；V1 owner 不明的历史订单默认拒绝。没有修改 D 盘/WSL 持久 DB/Chroma。
- 用户报告已备份持久 SQLite 并完成 WSL 实机验收：三容器 healthy，`verify_phase6` 与 `verify_v21` 全 PASS（EXIT=0）；2026-11-18 的 `actor_id/customer_id=NULL` 存量行重试返回原申请。Phase 2 闭环，按要求暂停。

## 工程质量审计（2026-11-22）

- 阶段 1 审计报告：[`工程审计报告`](engineering_audit_2026-11-22.md)。审计时基线为 105 passed / 17.99s；不是权限修复后的结果。
- 用户随后批准了 Phase 2 权限模型实施。当前代码与测试结果见本页顶部及 [`Phase 2 权限模型与迁移提案`](phase2_permission_model_and_migration_proposal.md)。
- 审计报告保留为历史快照；其中“等待确认/未改核心代码”的状态已被后续实施取代。

## 工程质量审计（2026-11-22）

- 新需求阶段 1 只读审计完成：[`工程审计报告`](engineering_audit_2026-11-22.md)。本机全量 pytest **105 passed / 17.99s**。
- 用户报告新版 WSL 三容器 healthy，阶段 6/V2.1 verifier 全 PASS；本次审计没有操作容器。
- 核心权限和 SQL 当前只按租户做旧订单/运行记录范围；同租户用户所有权语义尚待确认。MockShop 用户映射测试通过，但读取 adapter 对象后才检查权限。
- OOS-v1 的 15 条在迭代过程中参与过回答/检查规则调优；应按回归集看待，未参与开发的新 holdout 尚未建立。
- GitHub Actions 最新公开 run 29 对 `43adc60` 成功；本地未提交改动不包含在该远端结果中。README 与架构阶段状态存在过期描述。
- 本轮未改核心业务代码/数据、未改数据库或向量库、未提交推送；下一步先由用户确认订单/运行记录的请求人和审批人访问规则。

## 最新进展（2026-11-21）：RAG 样本外评估

- 新增独立 15 条 OOS 集与可单独运行的评估器；原 45 条开发集未修改。完整报告：[`rag_oos_v1_report.md`](../data/evaluation/oos/rag_oos_v1_report.md)。
- 自然度加固后最新真实运行（11:42 UTC）：Hit@4 **100.0%**、Macro Recall@4 **95.6%**、答案规则项 **93.3%**、拒答/范围边界 **100%**、引用标签匹配 **100%**。这些是检查指标，不是语义准确率；检查规则和一项证据标注经修正，前后比例仅作方向参考。
- OOS 报告最近一次真实运行时记录 OOS-05 的 Top-4 证据缺口（RET-01/QUA-01）。当时全量 pytest **105 passed / 15.00s**。用户随后报告新版同步到 WSL：三容器重建且 healthy，`verify_phase6` 与 `verify_v21` 全 PASS（EXIT=0），OOS-05 修复在演示页生效。此为部署验收，与独立 OOS 指标分开记录。

- Phase 0 盘点完成；架构与阶段结果见根目录 [`ARCHITECTURE.md`](../ARCHITECTURE.md)。
- 本机实现已包括 MockShop API/Adapter、FastAPI 电商查询与明确确认申请、SQLite 幂等、LangGraph + 绑定身份的 LangChain Tools、HMAC Webhook inbox 与租户状态同步。
- 店铺 A/B 使用不同虚构 tenant、用户、客户映射。测试确认各自可访问自有订单，跨店铺/跨租户访问 404；Webhook tenant 从可信 shop_id 派生。
- Vue 展示平台订单/物流/资格结果，并提供先检查资格、再显式提交 `pending_demo` 的侧栏操作；申请不代表审批或退款。
- 本机全量 pytest **93 passed / 12.26 秒**；Vue production build、Compose 静态配置、Python compileall 和 CI YAML parse 通过。更新后重新评估 Agent route **35/35**、订单参数 **8/8**、工具 outcome **6/6**、业务订单子集 **5/5**；数据库保持不变。详见 [`evaluation_v2_1.md`](evaluation_v2_1.md)。
- API、评估、面试和电商 Integration Layer 学习文档已新增。用户报告提交 `43adc60` 后在 WSL 连续运行两次 `update_wsl_and_verify.sh`，均未重启 mock-shop、且已有 2003 售后记录；两次 phase 6 与 V2.1 验收全 PASS（EXIT=0）。可重跑状态验证通过。
- 边界：全是虚构数据和 MockShop，不接真实平台、真实客户或真实退款；不做生产化。

# 历史项目状态快照（2026-11-17；当前进展见本页顶部）

更新日期：2026-11-17

## 当前阶段：V2.1 本地演示加固（已完成）

- 新增同租户独立 requester/approver 演示身份；requester 自批 403、跨租户审批读取 404、独立 approver 可记录 `approved_demo`。仍是公开 Demo token，不是真实认证。
- 新增 LangGraph 物流查询分支；先按 tenant 从 SQLite 确认订单，再经带演示服务标记的 HTTP client 请求静态 mock 服务。只含虚构单号与轨迹，不访问商业快递 API。
- 新增 `uv.lock`；CI 用 `uv sync --locked` 检查锁文件一致性，Dockerfile 用 `uv sync --frozen` 按锁文件安装，避免构建时受 Aliyun 索引元数据重新解析影响。CI 触发路径已包含政策、seed、前端、脚本和文档，并添加 Vue 构建及 Compose 内物流 API smoke。
- V2.1 初始本机验收：65 项 pytest 通过；Vue build、Compose 静态配置和 Python 编译通过。后续退款路由修复的定向回归通过，审批 UI 改动的 Vue build 通过。
- WSL 部署由用户报告已完成：更新脚本同步 `uv.lock` 与源码到 `/opt/project2`，两容器 healthy，阶段 6 与 V2.1 新增 verifier 用例全部 PASS。此为用户提供的实机结果，本会话没有操作 WSL。
- GitHub Actions run `44077476920`（代码提交 `12aaf4d`）已通过，涵盖 Python 测试、Vue 构建、Compose 配置、Docker 镜像构建和无 Key 容器 smoke。看板校准提交 `d703155` 的 run `44084457126` 也已通过。
- 请求人与审批人分开显示各自历史；待审批任务和决策按钮只在审批人页面显示；申请人只在本方对话看到待审批状态。用户已确认浏览器验收通过。
- `帮我申请订单 1001 退款` 已改为创建 `pending` 审批，而不是进入 `order_lookup`；19 项 router 测试和新增 API 审批回归通过。用户报告同步脚本执行后双容器 healthy、扩展 verifier 全 PASS（EXIT=0）。
- 最新浏览器验收确认请求人/审批人各自显示独立对话，待审批卡与决定按钮只显示在审批人页面。代码提交 `12aaf4d`，后续项目状态记录已推送。
- Dockerfile 使用 `uv sync --frozen` 避免构建时按 Aliyun 源重新解析；CI 使用 `uv sync --locked` 验证锁文件一致性。

## 已完成并验收

- GitHub About、README、项目故事和面试材料已按最新项目定位更新：强调从 Dify 向代码级 Python Agent 工程学习、端到端链路及模拟数据边界。协作模式现按新版提示词为 Codex 技术负责人/主力开发者、用户学习理解者。
- 阶段 0–6：V1 资产盘点、API/SQLite、云端 Embedding 与 Chroma RAG、LangGraph 路由、退款审批中断/恢复、评估与追踪、Docker 部署。
- 用户在 WSL Docker 实测：`/health` 200；订单号查询（含无空格形式）；异常/多订单号澄清；隐私和提示注入拒答；退款审批 `pending`；POL-06 政策回答引用有效；日志无 ERROR。
- 最新扩充版 `scripts/verify_phase6.sh` 已同步至 `the WSL project directory` 并重跑：健康检查通过，11 个用例全部 PASS，EXIT=0。新增退款两阶段时限、进液保修排除、质量故障退货分流和发票隐私边界均通过。D 盘 `data/` 通过绝对路径 bind mount 持久化。
- 本机 Agent 路由评估：35/35；标注订单参数 8/8；工具调用 9/9；标注 outcome 6/6；订单字段 5/5。历史记录中早期版本 pytest 为 47 项；后续干净克隆公开版本为 53 项通过，两者对应不同代码版本，不合并为同一轮结果。此处为已记录结果，本轮没有重跑测试。
- RAG 召回对照（36 条有证据标签的案例）：Top-2/4/6/8 平均 Recall 分别为 77.3%/86.6%/89.4%/99.1%；完整证据率为 58.3%/72.2%/77.8%/97.2%。报告位于 `data/evaluation/`。
- Top-4/Top-8 对 14 条政策问题的生成与同模型 LLM 评分已执行；答案与来源记录在 `data/evaluation/v2_rag_answers.json`。
- 上述 28 条回答已逐例人工核查；发现 Top-4 的若干条件遗漏，以及 Top-8 的 POL-04 事实冲突。逐条记录在 `docs/rag_answer_manual_review.md`。
- 用户确认继续后已实现本地政策约束层，覆盖 POL-04 进液排除、POL-02 质量故障分流/退货条件、POL-05 退货指引、POL-06 分阶段退款时限、POL-09 发票隐私和未知范围。Top-4/Top-8 14 案例报告：`data/evaluation/v2_rag_answers_constraints_v3.json`；28/28 引用 ID 校验有效，重点回答已逐条核查。

## 当前配置和已知限制

- 阶段 15 可靠性加固已完成。阶段 17 Vue 前端首版完成；用户报告安装、页面和真实 `/api/chat` 链路通过，本机 production build 通过。
- 用户已明确无需生产化，阶段 16 暂停。V2.1 实现、WSL 集成和浏览器验收均已完成；代码与文档已推送至公开 `main`。完整方案见 [`docs/v2_1_demo_reinforcement_plan.md`](v2_1_demo_reinforcement_plan.md)。

- 用户最新 WSL 验收报告：同步 `Dockerfile`、Compose、`main.py`、API 回归测试和 verifier 后，镜像重建、容器重建启动成功，health 200；`verify_phase6.sh` 12/12 PASS，EXIT=0。该项包括此前新增的 auth/clarify/refund/policy 用例。结果来自用户截图，本会话未直接操作 WSL。

- 用户选择保持 `RAG_TOP_K=4`。Top-8 提升证据召回，但基线评估未证明最终回答更好；约束层评估也没有因 Top-8 而切换默认值。
- LLM judge 指标仅作探索性筛查，不能当作答案准确率。引用 ID 有效也不代表回答的事实都被证据支持。
- systemd 的 `docker` unit 未报告 active（enabled 标记存在）。用户已实测 Ubuntu WSL 为 `Stopped` 时触发任务后 `dockerd ready`、容器 healthy、health 200。2026-11-16 本机只读检查发现 `the existing scheduled task` 任务是当前用户的交互式 Logon 触发器，不是 Startup 触发器；因此不能保证用户登录前恢复。没有修改计划任务或虚拟网卡。
- 学习/面试问答按用户要求暂存。

## 暂缓项与明确边界

- 阶段 16 真实生产化按用户要求暂停，不属于当前交付；不接真实身份服务、真实客户数据、商业物流 API、真实退款或生产数据库。
- 真实模型供应商 429/timeout 尚未实测；没有明确演示需求时，不额外发送请求或触发额度消耗。
- 独立语义裁判、成熟事实级 grounding 自动指标、延迟 P50/P95 基线不在当前演示验收范围；保留人工 Bad Case 复核与明确的证据边界。
- 学习互动按用户时间安排；五章材料已完成，不主动开始测验。

## 阶段 7：发布就绪与可复现交接（已完成）

- Dockerfile、Compose、`.gitignore`、`.dockerignore`、`.env.example` 和 README 已按全新克隆场景调整；本地 Git 仓库已初始化。
- 历史阶段 7 验收时，用户核查 `git status` 和忽略规则：7 个密钥/生成路径均被忽略，`.env.example` 保持可跟踪，待跟踪列表为预期项目文件。
- 用户在 WSL 成功重建镜像，容器 `healthy`；`docker inspect` 确认 `the local persistent data directory -> /app/data`；11 个阶段 6 验收用例全部 PASS，EXIT=0。以上是 GitHub 发布前的历史状态；仓库之后已公开发布。

## 阶段 8：GitHub 公开交付（已完成）

- 用户已选择新建公开仓库，建议名称 `enterprise-support-agent-v2`。
- 发布前曾执行待提交清单与凭据扫描；该条为过时历史提示，后续已完成仓库创建和推送。
- 阶段 8 发布完成：[KaelLee335/enterprise-support-agent-v2](https://github.com/KaelLee335/enterprise-support-agent-v2)，公开 `main` 分支。远端文件树 105 项，README、源代码和测试可见；`.env`、数据库/WAL、向量库、虚拟环境、缓存和 egg-info 均未发布。本地 Git 状态已推送并与 `origin/main` 同步。

## 主要记录入口

- 总计划：`task_plan.md`
- 工作日志：`progress.md`
- 实施发现：`findings.md`
- RAG/Agent 指标与限制：`docs/evaluation_and_observability.md`
- RAG 答案逐例审阅：`docs/rag_answer_manual_review.md`
- 建议的 RAG grounding 加固方案：`docs/rag_grounding_hardening_plan.md`
- Docker/WSL 运行说明：`docs/wsl_docker_lifecycle.md`
- 演示步骤：`docs/demo_runbook.md`
- 项目执行约束和接续说明：`AGENTS.md`

## 2026-11-16 执行通道交接恢复记录

- Codex 执行通道故障期间，交接步骤（git 审查 → 认证/租户审查 → 全量测试 → 文档 → WSL 验收）由 WorkBuddy 代执行完成。
- 全量 pytest 51 passed；WSL 侧容器重建后 health 200，verify_phase6.sh 11 用例全 PASS。
- 当前 API 认证为 Demo Bearer token（demo-a-local-token / legacy-demo-local-token），非生产凭据。
## 最新验收与学习手册状态（2026-11-16）

- 用户截图报告本地身份/租户边界审查通过、全量 pytest 51 passed（267 秒），以及 WSL 重建后 health 200、`verify_phase6.sh` 11/11 PASS；本项目状态文件据此记录，本会话没有重跑业务测试。
- WSL 重启后出现 Docker NAT 网段冲突；用户截图称通过备份 daemon 配置、调整 Docker bridge CIDR 和启动等待逻辑修复。主机网络改动以用户报告为准，不在本会话继续更改。
- 用户截图报告 LangChain 源码映射已核对、四章学习材料与索引已推送；本会话读取 GitHub tree 确认 `docs/learning/` 有 README 与 LangChain、LangGraph、RAG、SQL、FastAPI 五章。
- README、状态、需求追踪、计划、代理说明、进度和发现文档已随公开仓库更新；本轮只改文档，没有变更业务代码或运行测试。
- 阶段 13 干净克隆复现已完成（用户报告）；阶段 14 最终材料一致性核查已完成。


## Clean clone 与 pip 镜像记录（2026-11-16）

- 用户报告 D 盘干净克隆后同步到最新 main，pytest 53 passed / 18.39s / exit 0；这是用户提供的结果，本会话未复跑。
- 用户遇到全局 TUNA pip simple 返回 403（pip User-Agent 请求），临时加阿里云 `-i https://mirrors.aliyun.com/pypi/simple` 后安装成功。README 已加入单次安装的镜像 fallback。
- Dockerfile 的 TUNA 源风险记录为下次 Dockerfile 调整事项；本轮未改 Dockerfile，也未触碰 WSL/Docker。
- 用户随后报告该 clean clone 的 health 返回 {"status":"ok"}，带 Bearer 的 GET /orders/1001 返回 200 且租户/虚构数据正确，无 token 返回 401。至此首次启动链路已由用户验收；health 200、带 Bearer 的订单查询 200、无 token 401 均来自用户截图。本会话没有自行运行本地进程。阶段 14 文档一致性复核已完成。

## 当前推进

图中列出的 V2.1 演示改进与用户验收均已完成。下一步若继续项目工作，应进入用户安排的 LangChain/LangGraph 学习复盘，或另行确定新的 Demo 改进目标；不把暂停的生产化事项自动纳入当前范围。

## 2026-11-25 — 企业工作台与 Langfuse 集成进度

- 完成项目审计：`docs/enterprise_workbench_audit.md`。本地基线 pytest 145 passed / 22.26s。
- 已实现工作台路由和七个页面；后端新增调用者范围内的仪表盘/订单/运行/审批历史查询、只读政策和评估资产读取、节点事件响应、Langfuse 状态及所有权校验反馈。
- 新的订单列表在 SQL 中要求 tenant 与客户拥有权/客服 grant/审批人分配；Admin 没有隐式订单访问权。未迁移 SQLite，不改任何持久数据。
- Langfuse Python SDK 5.2.0 锁定；默认关闭、配置不全则降级，LangChain callback 与 Graph node spans 被同一 HTTP request trace 包裹。导出 mask 删除原始 input/output/prompt 内容并遮蔽常见凭据、邮箱、手机号。用户于 2026-11-25 确认 Langfuse Cloud v4.86.0 和项目 Key 配置，并授权真实 Trace 验收；一个虚构政策问题成功产生请求根 Span、Graph 节点 Span、`ChatOpenAI` GENERATION。该结果只验证连接和 Trace 结构。
- Evaluation UI 显示仓库实际样本/报告；OOS-v2 标为已观察回归，未执行新模型评估。未显示 schema 不含的平均时延、Token 数。
- 最终本机 pytest 157 passed / 25.94s；Vue production build、Python compileall、`docker compose config --quiet` 均通过。真实 Trace 验收脚本现会等待根观察、Graph 节点和 Generation 均可读后再判定，避免摄取延迟造成误报。WSL Compose 尚未同步/重建；不将本地结果描述为部署验收。
# Phase 3.2 update — 2026-11-29

- SiliconFlow Embedding Adapter and per-experiment model namespaces implemented. It supports batches, bounded retries, dimension/order validation, request and latency counters, returned token usage, and optional price-based cost estimates.
- Chroma's legacy collection name is preserved by default. PG migration `c7d4129a5ef0` adds `experiment_id`, model and dimension metadata without rewriting vectors; `esa25` knowledge tables remain empty and `alembic check` is clean.
- Full local pytest: **178 passed / 34.86s**; targeted tests 21 passed. Temporary SQLite migration round trip, offline lock check, compile, and diff checks passed.
- No Embedding API requests were made and no policy/evaluation text was sent. No experiment vectors were generated. Phase 3.3 model-ID/dimension probe is next; no indexing until later approval gates.
# 2026-11-30：产品级前端与审批工作台 Phase 1 审计

- 已对照当前源码核实前端七个页面、FastAPI API、LangGraph 工作流、LangChain 工具/RAG、审批任务、身份与租户授权、SQLite/Postgres、Langfuse、测试和 Compose。审计结论见 [`产品前端审计`](frontend_product_audit.md)，后续实施方案见 [`前端改造计划`](frontend_redesign_plan.md)。
- 重要边界：默认业务数据为 SQLite，Chroma 为默认政策库；Postgres/pgvector 是可选路径，LangGraph checkpoint 仍为独立 SQLiteSaver。审批决定事务与 Graph resume 分两步，resume 失败没有持久状态/重试端点；审批意见尚未持久化；Langfuse Trace 没有应用内查询 API。
- 前端已有七个工作区页面和真实 API 数据；执行时间线为本次响应事件、非持久审计流水。评估页面读取静态报告，不提供在线运行历史。
- Phase 1 只做审计和计划，没有改业务实现、数据库数据、向量索引、外部服务或部署。后续 Phase 2 等待用户验收方案。
- Phase 2 已完成本地基础 UI：导航按工作流分组，新增统一 `StatusBadge` / `PageState` 组件并接入审批页，添加键盘焦点与窄屏样式。Vite production build 通过，浏览器审批页 smoke 正常。没有新增依赖或修改业务接口。
- Phase 3 Chat、Phase 4 审批工作台、Phase 5 可观测与评估、Phase 6 Dashboard 和 Phase 7 本机回归现已完成，结果如下。

## 2026-11-30：产品级前端与审批工作台实施结果

- Chat 展示真实请求、Graph 节点事件、业务结果、RAG 证据和审批状态；审批台支持任务搜索/筛选、意见持久化、任务/身份/证据上下文、Action/Thread/Run/Trace 标识、审批事件及恢复失败重试。
- SQLite schema v2 与 PostgreSQL Alembic `d91f34b8c2a1` 加入审批恢复状态和尝试记录；仅在隔离数据库验证，没有迁移用户持久库或修改 Chroma。
- 可观测性页只显示当前身份有权查看的本地 Run 详情和 Langfuse 配置。应用没有 Langfuse Trace 查询 API，因此不展示假 Trace 树、Token 或延迟。
- 本机 pytest **206 passed / 35.56s**；Python compileall、Vue production build、`git diff --check` 通过。
- Docker 镜像未验收：默认 Windows context 被受保护临时目录阻断；最小 tar context 进入依赖安装后容器内 PyPI 请求 `unexpected EOF`。未运行容器/Compose/WSL、未部署。
- Chat 会话刷新后不保留；审批 timeline 仅包含持久存在的任务分配/决定/恢复记录。没有外部 API 调用、commit 或 push。

## 2026-11-30：客服对话体验与有限多轮

- 首页场景分为订单与物流、退款与退货、质量、售后进度、复杂问题。代码能力/边界见 `docs/customer_scenario_catalog.md`；历史售后查询、真实退款、改址/取消和真实平台接入仍未支持。
- `/chat` 支持同一 Demo 身份恢复和继续最近 Thread，checkpoint 保存最多 20 轮。每次读取/续聊都核对 tenant/user；审批 pending Thread 不接收聊天续接。每身份仅有浏览器中的最近 Thread ID，无会话列表。
- 仅为明确澄清续问保留问题上下文；每轮清空旧业务输出并重新路由普通新问题。不是通用对话记忆。
- Agent 执行事件和证据展示只显示后端返回字段；因 Chat API 不提供完整 Metadata，不做虚构展示。RAG Prompt 和业务规则未修改。
- 全量 pytest 213 passed / 36.47s；Vite production build、compileall、diff check 通过。外部调用 0；未部署/提交/推送。详细报告见 `docs/customer_experience_upgrade_report.md`。

\r\n
