# Phase 4.2 — GND-01 漏召回修复记录

## 基线观察

GND-01 的期望文档为 POL-08 与 POL-04。基线 Top-4 为 POL-04、POL-03、POL-02、POL-01，漏掉 POL-08。该文档已在 Chroma 的 12 条索引中，因此问题不是缺少索引数据。

诊断对照显示：把长原问题和政策状态补充语合成一个查询会稀释 POL-08 的语义；单独使用政策原句风格的短状态查询，则 POL-08 排名第一。两类查询分别覆盖商品/保修与订单状态。

## 最小修复

- `build_policy_retrieval_queries()` 只对“订单已完成 + 售后意图”这类组合返回原问题和一个独立状态查询。
- `retrieve_policies()` 对两个 Top-K 列表使用 Reciprocal Rank Fusion，避免跨查询比较距离值，最终仍限制为配置的 Top-K。
- 当 POL-08 和 POL-04 同时召回时，不用 POL-08 的固定答复覆盖其他证据；若模型答复漏掉订单完成的边界，则补入有 POL-08 引用的短句。

普通单主题查询与其他已实现的定向扩展保持原路径。未调整 Top-K、Embedding 模型或向量库，也未写入向量。

## 验证

离线定向测试：`tests/test_rag_query_expansion.py` 与 `tests/test_rag.py`，32 项通过。

真实 GND-01 定向观察：Chroma Top-4 同时召回 POL-04、POL-08；回答包含两项来源引用，POL-08 补充约束生效。该单条观察用了 2 次 Embedding 请求（合计报告 76 tokens）和 1 次 Qwen 调用（报告 1,182 tokens），费用未查询。结果保存在 `reports/phase4/grounding_gnd01_after_fix.json`。

## 边界

此问题使用已观察过的测试案例，不是盲测，也不能代表整体 Recall 已改善。完整 13 条基线仍保存在 `grounding_run_v1.*`，未被覆盖。后续应由人工核对最终答复是否自然且充分，再决定是否把同类双意图检索规则扩展到更多场景。
