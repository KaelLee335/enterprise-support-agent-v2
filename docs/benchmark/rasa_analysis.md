# Rasa / CALM 对标研究

审查日期：2026-11-30。这里区分 Rasa Open Source 仓库与当前 Rasa 产品文档，避免把 OSS 旧版能力和新产品能力混在一起。本轮没有运行 Rasa。

## 维护状态与产品演进

`RasaHQ/rasa` 仓库真实存在，有完整 Python 对话框架代码、测试、Docker/部署目录，但 README 明确标注 **Rasa Open Source maintenance mode**；OSS 最近发布为 3.6.21（2025-01-13）。因此它可作为历史 dialogue management/slot/context 设计参考，不应作为正在快速演进的 OSS 框架基线。[仓库 README](https://github.com/RasaHQ/rasa/blob/main/README.md) · [OSS releases](https://github.com/RasaHQ/rasa/releases) · [3.6.21 changelog](https://github.com/RasaHQ/rasa/blob/main/CHANGELOG.mdx)

Rasa 当前官方文档在本次审查时将 Mantle 描述为平台运行时，以 Skills、tool constraints、scoped instructions、context management、routing 和 simulation/evaluation 建立对话控制；文档强调自然语言理解可用 LLM，但需要确定性的业务保证时逐步加框架约束。历史 CALM 的关键思想是把语言理解与流程控制分开：语言模型识别用户意图/命令，业务 Flow 决定允许的下一步、必需 slot、确认和转移。新官网已不把 OSS 旧版本等同于当前产品能力；功能、许可和可获得性需按产品版本单独确认。[当前文档](https://rasa.com/docs) · [旧版 slot/story 文档](https://legacy-docs-oss.rasa.com/docs/rasa/next/writing-stories/)

## 对 V2 的架构启发

- 让 LLM 做自然语言理解、信息抽取、表达组织；由 LangGraph/业务服务控制允许执行的流程与状态转移。
- 将必要信息建模为显式状态/slot（订单号、售后原因、商品状态、客户补充信息），缺项则澄清；身份、金额、审批人不能由模型自由覆盖。
- 对高风险环节使用确认、资格校验、权限校验和专用业务节点，不以更长 Prompt 替代状态机。
- 对话流程必须用场景测试覆盖插话、纠正信息、意图改变、失败重试和人工接管。

不应在当前项目加入 Rasa 框架；现有 LangGraph 已承担图状态和暂停恢复。可借鉴控制边界，不复制另一套 NLU/Dialogue Manager。

## 证据链接

- [Rasa OSS README（maintenance mode）](https://github.com/RasaHQ/rasa/blob/main/README.md)
- [Rasa OSS changelog](https://github.com/RasaHQ/rasa/blob/main/CHANGELOG.mdx)
- [Rasa 当前官方文档：Mantle、Skills、progressive control、evaluation](https://rasa.com/docs)
- [历史 OSS story 与 slot 影响对话的说明](https://legacy-docs-oss.rasa.com/docs/rasa/next/writing-stories/)

