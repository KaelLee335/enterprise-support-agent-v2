# 公开客服与售后资料来源登记

**整理日期：**2026-11-30  
**用途：**Phase 3.8 隔离的公开资料 RAG 试点。本文记录来源与复用边界，不构成法律意见。网页可公开访问，不代表内容允许不受限制地复制或交给外部模型处理。

## 候选对话数据集

| 数据集 | 来源与结构 | 许可与获取情况 | 本项目用途判断 |
|---|---|---|---|
| ABCD（Action-Based Conversations Dataset） | 发布方仓库介绍了约 10,042 段人机客服对话、55 种意图、动作/轮次标注，以及独立的 Agent Guidelines 和知识库文件。 | 发布方 GitHub 仓库标注 MIT；如未来使用，应保留 ASAPP Research 署名和上游许可。 | 适合研究动作序列与指南约束；内容是英文虚构情景，不能作为 eBay 政策或本项目业务真值。本批未导入对话。 |
| JDDC | 中文电商售后多轮对话语料。JDDC 2.1 仓库说明了申请获取流程；另有 10K 会话的 GitHub 基线镜像。 | JDDC 2.1 需要申请；基线镜像的仓库元数据没有声明许可，镜像数据的官方复用条款未核实。未下载或导入。 | 中文客服表达与业务场景相关，但不是政策权威来源。取得授权并核实条款前，不复制或使用对话。 |
| CSDS | 研究仓库介绍了中文客服对话，以及总体摘要、用户侧摘要、客服侧主题摘要；下载链接指向外部网盘。 | 仓库元数据没有声明数据许可，未核实对话数据的复用权利。未下载或导入。 | 可用于未来研究会话摘要与交接，不代表官方政策。本批不使用。 |

### 数据集原始来源

- ABCD 发布方仓库：[github.com/asappresearch/abcd](https://github.com/asappresearch/abcd)，论文：[NAACL 2021](https://aclanthology.org/2021.naacl-main.239/)。
- JDDC 论文：[LREC 2020](https://aclanthology.org/2020.lrec-1.58/)；JDDC 2.1 项目与申请说明：[github.com/hrlinlp/jddc2.1](https://github.com/hrlinlp/jddc2.1)；结构镜像：[github.com/SimonJYang/JDDC-Baseline-Seq2Seq](https://github.com/SimonJYang/JDDC-Baseline-Seq2Seq)。
- CSDS 项目及下载说明：[github.com/xiaolinAndy/CSDS](https://github.com/xiaolinAndy/CSDS)，论文：[EMNLP 2021](https://aclanthology.org/2021.emnlp-main.365/)。

## 本次使用的政策来源

本批只整理 **eBay.com 美国站帮助中心** 的 8 条资料，不混用 Amazon、Shopify、JDDC、ABCD 或 CSDS 的规则。以下是独立撰写的简要摘要，不是网页全文；来源网页没有统一的公开开放许可声明。适用范围记录为美国站，具体交易、站点与案件仍需核实。网页没有稳定标注发布日期时，`source_date` 保留 `null`，`retrieved_at` 记录采集快照日期。

| 文档编号 | 官方页面 | 摘要主题 |
|---|---|---|
| EBY-POL-RET-01 | [设置卖家退货政策](https://www.ebay.com/help/selling/managing-returns-refunds/x?id=4368) | 卖家刊登页的退货条件；“不接受退货”不当然排除符合条件的商品不符申诉。 |
| EBY-POL-MBG-02 | [eBay 退款保障政策](https://www.ebay.com/help/policies/ebay/ebay?id=4210) | 买家保障范围与案件处理条件。 |
| EBY-SOP-RET-03 | [卖家处理退货申请](https://www.ebay.com/help/selling/managing-returns-refunds/handle-return-request-seller?id=4115) | 卖家查看申请并选择案件可用处理方式。 |
| EBY-SOP-REF-04 | [退货流程中的卖家退款](https://www.ebay.com/help/selling/managing-returns-refunds/handle-return-request-seller?id=4115) | 卖家发起退款的期限与支付渠道入账时间的区别。 |
| EBY-SOP-CAN-05 | [买家如何取消订单](https://www.ebay.com/help/buying/paying-items/canceling-transaction?id=4004) | 发货前取消申请及卖家处理。 |
| EBY-SOP-SHIP-06 | [买家退货运费](https://www.ebay.com/help/returns-refunds/returning-item-purchased/return-postage?id=4066&ra=true) | 退货标签、寄送要求与运费责任。 |
| EBY-SOP-MISS-07 | [申报未收到商品](https://www.ebay.com/help/returns-refunds/item-not-delivered/item-not-received?id=4042&ra=true) | 物流核对、提交未收到货申请及后续升级。 |
| EBY-SOP-ESC-08 | [请求 eBay 介入](https://www.ebay.com/help/buying/returns-refunds/ask-ebay-to-step-in?id=4701) 与[申诉案件决定](https://www.ebay.com/help/buying/returns-refunds/appeal-ebays-decision-return-missing-item-buyers?id=4039) | 案件升级、申诉时限与证据。 |

## 数据使用边界

- 本机实际使用的原始 JDDC/CSDS 对话：**0 条**。
- 本次已索引的资料：8 条 eBay.com 美国站原创摘要；检索仅限独立本机实验空间。
- 所有数据行 `allowed_for_external_api=false`；SiliconFlow、聊天模型及其他外部模型调用均为 **0**。
- 网页帮助内容没有被宣称为开放许可。公开演示或更广泛复用前，应重新核实来源、范围与使用权。
- 公开帮助页可能更新；用于演示或实际判断前应重新核对当前页面。
