# 公开资料 RAG 本地检索评测

**批次：**`public-ebay-us-v1-zh`  
**运行日期：**2026-11-30  
**实验空间：**`public-ebay-us-v1-zh-bge-m3`  
**向量数据库：**PostgreSQL 16 + pgvector 0.8.7  
**Embedding 模型：**`BAAI/bge-m3`，本机 CPU 计算、1024 维归一化 dense `[CLS]` 向量  
**外部模型 API 调用：**0

模型权重保存在 `D:\AI-Tools\model-cache\huggingface\bge-m3-local`；2,271,145,830 字节权重通过上游 LFS SHA-256 校验，校验值为 `b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38`。

## 范围与治理

- 语料包含 8 条从 eBay.com 美国站帮助页独立整理的中文摘要，不是政策原文全文，也不宣称原网页具有开放许可。
- 8 条资料只获准用于本机隔离检索，`allowed_for_external_api=false`。
- 用户已审核通过 10 条查询的 `expected_documents` 与预期行为标签；案例状态为 `user_approved_local_only`。本地复核是已观察的评估结果，不是盲测。
- 新中文实验写入 8 份文档、8 个 chunks。上一轮英文摘要保留在独立实验 `public-ebay-us-v1-bge-m3`（8 份文档、10 个 chunks）；原 Phase 3 实验仍是 12 份文档、12 个 chunks。三组结果不合并。
- 使用项目原有的 400 字符、0 overlap 切分器。中文摘要此次各为单块。

## 检索指标

8 条有预期证据标签的问题参与 Hit/Recall/MRR/nDCG；2 条无答案问题不参与这些召回分数。

| 指标 | 结果 | 说明 |
|---|---:|---|
| Hit@5 | 100%（8/8） | 至少一个预期来源出现在前 5 个检索块中。 |
| Macro Recall@5 | 93.75% | 按问题宏平均计算，统计命中的不同来源文档数。 |
| MRR | 91.67% | 每个有标签问题第一个相关来源排名倒数的平均值。 |
| nDCG@5 | 86.96% | 按相关来源排序位置计算的初步指标。 |
| 查询延迟 P50 | 292.1 ms | 本机查询向量计算 + pgvector 检索，单次运行，不含模型启动和下载。 |
| 查询延迟 P95 | 438.0 ms | 同上；单次运行，不是性能基准。 |
| 跨平台泄漏 | 0/10 | 返回来源的平台与查询过滤条件不符的数量。 |
| SiliconFlow / 聊天 API 调用 | 0 | 查询和资料没有发送给外部模型服务。 |

## 每条查询的检索结果

| 案例 | 预期来源 | 实际来源（按排名） | Hit@5 | Recall@5 |
|---|---|---|---:|---:|
| PUB-EBAY-01 | RET-01、MBG-02、RET-03 | RET-03、RET-01、MBG-02、CAN-05、MISS-07 | 是 | 100% |
| PUB-EBAY-02 | SHIP-06、RET-03 | SHIP-06、RET-03、RET-01、MBG-02、CAN-05 | 是 | 100% |
| PUB-EBAY-03 | REF-04、RET-03 | REF-04、SHIP-06、CAN-05、RET-03、MISS-07 | 是 | 100% |
| PUB-EBAY-04 | CAN-05、RET-03 | CAN-05、RET-03、SHIP-06、RET-01、MISS-07 | 是 | 100% |
| PUB-EBAY-05 | MISS-07、ESC-08 | MISS-07、CAN-05、ESC-08、REF-04、SHIP-06 | 是 | 100% |
| PUB-EBAY-06 | RET-03、SHIP-06、ESC-08 | RET-03、RET-01、CAN-05、SHIP-06、ESC-08 | 是 | 100% |
| PUB-EBAY-07 | 无（本批没有换货政策） | CAN-05、MBG-02、RET-03、RET-01、ESC-08 | 不计 | 不计 |
| PUB-EBAY-08 | ESC-08 | ESC-08、RET-01、MISS-07、MBG-02、REF-04 | 是 | 100% |
| PUB-EBAY-09 | MBG-02、ESC-08 | RET-03、CAN-05、MBG-02、RET-01、MISS-07 | 是 | 50% |
| PUB-EBAY-10 | 无（Shopify 查询） | Shopify 元数据过滤后无结果 | 不计 | 不计 |

表中简写省略了编号前缀 `EBY-POL-` / `EBY-SOP-`。完整 chunk ID、距离、来源 URL 和每条延迟见[机器可读结果](../reports/phase3/public_rag_evaluation_zh.json)。

## 候选问题与限制

1. **PUB-EBAY-09：**检索到退款保障摘要，但没有在前 5 位找到申诉证据摘要，Recall@5 为 50%。这说明证据不足场景可能需要组合多份资料；本次没有生成答案，所以无法判断系统是否会正确澄清或拒答。
2. **PUB-EBAY-07：**本批资料没有换货专门规则，Top-5 仍返回了相近的退货/订单资料。当前没有经验证的相关性阈值，检索到近邻不代表证据支持了换货结论，也不能据此声称答案会拒答。
3. **PUB-EBAY-10：**本批只有 eBay 资料，Shopify 过滤返回空集。这验证了本次无结果行为，不代表项目已覆盖 Shopify 政策。

SQLite 适配器的单元测试还使用带有 Shopify 标签的夹具验证平台过滤能排除其他平台记录；它是单元测试，不是包含多平台真实资料的 PostgreSQL 集成测试。

## 复现与验证

- 离线 JSONL 预检：8 条、0 项问题。检查器不联网，不回显资料正文。
- 干运行切分：8 份中文摘要 → 8 个 chunks；干运行无数据库写入。
- 本地索引：使用 CPU 生成 8 个向量，写入独立中文实验空间。
- 检索评估：10 条中文问题；按 `applicable_platform` 和 `batch_id` 过滤；无聊天模型调用。
- 试点专项 pytest：24 passed；全量 pytest：198 passed。
- 锁文件检查、Python 编译、`git diff --check` 均通过。

这是一组小规模、已审核的本地检索评估集，可作为后续回归对照，但不是盲测，也不代表广泛的业务覆盖。未测生成答案正确率、拒答正确率或整体业务效果；也没有据此调 Prompt、召回阈值或政策规则。
