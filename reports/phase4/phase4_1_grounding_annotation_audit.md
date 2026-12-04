# Phase 4.1：RAG 证据归属标注审计

日期：2026-11-30

## 结果

- 用户已审核并批准本地评估使用 15 条案例，其中 13 条基于项目售后政策，2 条为 synthetic fixture，仅用于离线特征测试。
- 30 条主张标注、30 条真实政策引文引用完成格式与来源完整性检查，所有引用文本都能在指定政策原文中逐字找到，0 issues。
- 标签分布：supported 7、supported_with_conditions 3、supported_as_estimate 2、unsupported 7、unsupported_and_contradicted 8、not_specified 1；synthetic fixture 专用标签 unsupported_by_cited_source 1、unsupported_by_fixture_fact 1。
- 全量 pytest：**221 passed / 45.49s**。新增离线审计器定向测试 2 passed。

## 解释边界

这是案例标注与来源引用完整性的离线审计，不是检索评估，也没有实际评估模型答案。没有运行 Retriever 或 LLM；外部 API 调用 0，向量写入 0。不能据此宣称 RAG 答案准确率、语义蕴含、拒答质量或盲测表现。

已审核数据集：`data/evaluation/grounding/rag_grounding_claim_cases_v1.json`。机器结果：`reports/phase4/grounding_annotation_audit_v1.json`。原 `.draft.json` 和既有 45 条/OOS/公开 RAG 数据保持不变。

## 后续步骤

运行真实检索需对 13 条问题生成查询向量；答案支撑评估需将问题及检索证据发送至配置的外部 LLM。此数据外发范围尚未获得单独授权，所以本轮停在该门槛。获得授权后，使用隔离的输出目录记录逐案例检索结果、实际答复与人工 claim review，不覆盖旧报告、不自动改 Prompt 或检索参数。
