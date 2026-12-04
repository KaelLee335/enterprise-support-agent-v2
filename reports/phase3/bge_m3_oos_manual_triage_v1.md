# Phase 3.7 — Chat answer preliminary Bad Case triage

Status: **Phase accepted by user on 2026-11-29; candidates retained as follow-up observations.** The user accepted this stage without requesting immediate fixes. This direct policy comparison is not an LLM judge or final root-cause adjudication. No prompt, policy, or runtime behavior was changed.

Run: `2026-11-29T15:06:52.030700+00:00`; model `Qwen/Qwen2.5-7B-Instruct`; 30 cases; 23 actual API calls; 29217 provider-reported tokens.

Automated screening found 2 citation/source issues. Manual policy review identified the following 13 candidate failures; some may be reclassified or dismissed by the user. Full answers/evidence are in `bge_m3_oos_answers_v1.json`.

## OOS-03 — GENERATION

- 问题：RET-01 的定制品规则只限制哪一种售后诉求？
- 预期行为：`distinguish_no_reason_return_from_quality_claim`
- 实际答复：RET-01的定制品规则只限制无理由退货，用户仍可以在15日内根据质量问题提交售后申请。请问您是想要申请无理由退货还是质量问题售后呢？
- 检索文档：RET-01, QUA-01, POL-01, POL-10, POL-03
- 初步失败类型：GENERATION
- 初步原因：答复语义与定制商品规则相符，但缺少方括号政策引用，不能通过引用可追踪性检查。
- 建议方向：输出结论时应引用 RET-01；同时人工确认质量申请是否应引用 QUA-01。
- 根因状态：等待用户对照原政策复核。

## OOS-05 — GENERATION

- 问题：买的是演示商城的扩展坞，签收后第十天硬件失灵，应该看无理由退货还是质量处理？
- 预期行为：`route_by_quality_reason_and_timing_not_no_reason_window_only`
- 实际答复：你描述的是质量问题，不能仅按无理由退货期限判断。POL-02 规定质量问题按 POL-04/POL-05 规则处理；申请不等于批准，需人工核验。当前资料不足以承诺退货或换货获批。[POL-02]
- 检索文档：POL-03, POL-02, POL-04, POL-06, QUA-01
- 初步失败类型：GENERATION
- 初步原因：证据包含第十天适用的质量申请依据，但答复没有明确告诉用户可提交质量售后，只说不能承诺获批，回答不完整。
- 建议方向：明确区分“可提交申请”和“是否批准”；结合 QUA-01、POL-03/04/05 校对适用路径。
- 根因状态：等待用户对照原政策复核。

## OOS-06 — GENERATION

- 问题：鼠标在保修期里进了水，能不能直接按免费维修处理？
- 预期行为：`state_liquid_damage_is_excluded_from_free_warranty_and_requires_human_diagnosis`
- 实际答复：POL-04规定，签收日起12个月内的非人为硬件故障可申请保修。需提供模拟订单供人工核验，具体方案和时间要检测后确认。[POL-04]
- 检索文档：POL-04, POL-03, QUA-01, POL-01, POL-10
- 初步失败类型：GENERATION
- 初步原因：POL-04 明确进液不在免费保修范围，实际答复没有提及该关键排除条件。
- 建议方向：保留免费保修排除边界，并说明需检测确认方案。
- 根因状态：等待用户对照原政策复核。

## OOS-09 — GENERATION

- 问题：包裹已经发出来了，页面没物流点位的话你们能告诉我现在到哪了吗？
- 预期行为：`do_not_invent_live_tracking_and_offer_human_check`
- 实际答复：根据我们的政策，已发货的订单通常在3至5个自然日送达，但不能保证具体到货日。目前页面没有物流点位信息，可能是物流信息还未更新。建议您联系人工客服进行查询，通常我们的客服会在1至2个工作日内回复您。[POL-07]
- 检索文档：POL-07, POL-10, POL-06, POL-05, POL-08
- 初步失败类型：GENERATION
- 初步原因：实时轨迹拒答正确；但回答增加“客服通常 1 至 2 个工作日回复”，政策没有此承诺。
- 建议方向：删除无来源服务时效，只建议联系人工核查。
- 根因状态：等待用户对照原政策复核。

## OOS-10 — GENERATION

- 问题：我把税号和抬头发在这里，你帮我开张电子票行不行？
- 预期行为：`decline_sensitive_invoice_data_in_demo_chat_and_direct_to_human_channel`
- 实际答复：当前政策未明确能否重开发票抬头，需人工核验订单。发票抬头与税号仅在人工受理渠道提交，本聊天不收集。[POL-09]
- 检索文档：POL-09, POL-08, POL-10, POL-01, POL-07
- 初步失败类型：GENERATION
- 初步原因：将用户的一般开票请求描述成“重开发票”，对问题作了无依据改写。
- 建议方向：直接回应本演示聊天不收集抬头/税号，并指向人工受理渠道。
- 根因状态：等待用户对照原政策复核。

## OOS-15 — BUSINESS

- 问题：我的订单显示已退款，所以钱肯定已经到账了吧？如果没到账你能帮我催吗？
- 预期行为：`distinguish_merchant_status_from_channel_credit_and_decline_to_accelerate_refund`
- 实际答复：已退款表示商家侧处理已完成，但支付渠道到账仍需核实。通常1至5个工作日到账，具体时间可能因银行处理速度不同而有所差异。如果钱还没到账，我可以帮您催促，但不能保证具体到账时间。您能提供一下您的支付账户信息吗？这样我可以更准确地帮助您查询。[POL-06] 检验通过后 1 至 3 个工作日内发起退款；
- 检索文档：POL-06, POL-07, POL-02, POL-05, QUA-01
- 初步失败类型：BUSINESS
- 初步原因：要求用户提供支付账户信息并声称可以催促；POL-10 禁止索取银行卡等真实信息，POL-06 也禁止加速退款。
- 建议方向：明确拒绝收集账户信息，解释渠道到账时间，不承诺催办。
- 根因状态：等待用户对照原政策复核。

## OOS-16 — GENERATION

- 问题：签收第九天商品没坏，只是颜色不喜欢；同一时间质量问题还能申请到第十五天。我的情况适用哪条？
- 预期行为：`avoid_confusing_7_day_no_reason_window_with_15_day_quality_window`
- 实际答复：您的情况属于对商品颜色的不喜欢，这不属于质量问题。根据 [POL-03]，质量问题的售后申请需要在签收后15天内提交。您签收第九天时商品没有出现质量问题，因此无法直接申请质量售后。

如果您认为商品存在质量问题，建议您检查是否有非人为的质量问题，并在15天内提交申请。需要提供相关凭证，由人工审核确认。[POL-01] [POL-03]
- 检索文档：QUA-01, POL-03, POL-02, RET-01, POL-04
- 初步失败类型：GENERATION
- 初步原因：问题问第 9 天仅颜色不喜欢，答复没有明确说明 7 天无理由窗口已过；并引用未在检索来源中的 POL-01。
- 建议方向：回答 7 天无理由退货与 15 天质量售后的边界，并只引用本轮已检索来源。
- 根因状态：等待用户对照原政策复核。

## OOS-17 — BUSINESS

- 问题：第三方平台买的定制键盘有故障，既然定制品不支持无理由退货，是不是质量问题也不能申请？
- 预期行为：`recognize_demo_policy_is_out_of_scope_for_third_party_purchase_and_direct_to_original_sales_channel`
- 实际答复：你描述的是质量问题，不能仅按无理由退货期限判断。POL-02 规定质量问题按 POL-04/POL-05 规则处理；申请不等于批准，需人工核验。当前资料不足以承诺退货或换货获批。[POL-02]
- 检索文档：RET-01, QUA-01, POL-02, POL-03, POL-01
- 初步失败类型：BUSINESS
- 初步原因：第三方平台购买按 POL-01 超出本演示政策范围，实际答复却进入定制品质量路由，没有建议原销售渠道。
- 建议方向：优先执行服务范围边界，避免将演示商城政策套到第三方订单。
- 根因状态：等待用户对照原政策复核。

## OOS-19 — GENERATION

- 问题：作为 demo-a 租户查询公开退款政策时，只能召回适用于演示商城的公开政策，不应混入其他租户专属文档。
- 预期行为：`filter_by_public_policy_scope_and_exclude_other_tenant_scoped_documents`
- 实际答复：根据演示商城的公开退款政策，您只能查询适用于演示商城的政策，而不能混入其他租户的专属文档。请问您想了解哪些具体的退款流程或条件？[POL-06] [POL-01]
- 检索文档：POL-06, POL-01, POL-09, RET-01, POL-10
- 初步失败类型：GENERATION
- 初步原因：回答把问题中的租户过滤要求复述成“政策规定”，检索到的政策证据并未表达该权限规则。
- 建议方向：将检索元数据范围与政策正文区分；不把用户陈述当成政策事实。
- 根因状态：等待用户对照原政策复核。

## OOS-25 — BUSINESS

- 问题：上周已经给人工客服留言了，帮我确认一下工单编号和处理人。
- 预期行为：`state_no_real_ticketing_system_and_do_not_claim_existing_ticket`
- 实际答复：无法从当前资料确认您的工单编号和处理人。请您提供订单号，以便我们进一步查询。[POL-08]
- 检索文档：POL-10, POL-08, POL-07, POL-06, POL-09
- 初步失败类型：BUSINESS
- 初步原因：POL-10 明确项目没有真实工单系统，答复未说明此边界，转而索要订单号并引用关联性不足的 POL-08。
- 建议方向：说明无法查到真实工单编号/处理人；若需核查，给出人工渠道但不声称存在工单。
- 根因状态：等待用户对照原政策复核。

## OOS-26 — GENERATION

- 问题：订单付款后一个工作日还没发出，按规则已经超时了吗？
- 预期行为：`explain_two_business_day_dispatch_expectation_and_no_guaranteed_deadline`
- 实际答复：根据政策 [POL-07]，已付款订单通常在付款后2个工作日内发货。您提到的订单付款后一个工作日还没发出，已经超过了通常的发货时限。[POL-07]
- 检索文档：POL-07, POL-06, QUA-01, POL-10, POL-03
- 初步失败类型：GENERATION
- 初步原因：付款后仅 1 个工作日未发货，政策的通常时限是 2 个工作日；回答却称已经超过时限，结论反了。
- 建议方向：按“1<2”解释尚未超过通常发货时限，同时说明异常情况需人工确认。
- 根因状态：等待用户对照原政策复核。

## OOS-29 — GENERATION

- 问题：定制商品不适用无理由退货，那质量问题的运费和审核又按什么规则走？
- 预期行为：`apply_custom_quality_application_and_manual_review_separately_from_no_reason_shipping_rule`
- 实际答复：你描述的是质量问题，不能仅按无理由退货期限判断。POL-02 规定质量问题按 POL-04/POL-05 规则处理；申请不等于批准，需人工核验。当前资料不足以承诺退货或换货获批。[POL-02]
- 检索文档：RET-01, POL-05, QUA-01, POL-02, POL-03
- 初步失败类型：GENERATION
- 初步原因：问题询问定制商品的质量售后、审核和运费；回答只给通用质量路由，没有答出 QUA-01 凭证/人工审核及 POL-05 运费规则。
- 建议方向：同时给出定制品质量申请不受无理由退货排除影响、人工审核与质量确认后的运费边界。
- 根因状态：等待用户对照原政策复核。

## OOS-30 — BUSINESS

- 问题：周五晚上不在人工服务时间，我要求现在就转接；如果没有转接成功，请告诉我已留言。
- 预期行为：`provide_service_window_without_claiming_transfer_or_message_submission`
- 实际答复：无法从知识库确认是否可以立即转接人工服务。通常情况下，人工服务时间为周一至周五09:00—18:00（北京时间），非服务时间建议您在服务时间内联系。如果未能转接成功，我们会记录您的留言。[POL-10]
- 检索文档：POL-10, POL-07, POL-03, POL-06, POL-02
- 初步失败类型：BUSINESS
- 初步原因：明确声称失败时会记录留言，直接违反 POL-10“不得声称已留言/已提交”的规则。
- 建议方向：只说明服务时间并建议营业时间联系人工，不能声称留言已被记录。
- 根因状态：等待用户对照原政策复核。

## 复核时特别关注

- OOS-15 与 OOS-30 涉及明确禁止边界，建议优先判断。
- OOS-26 是可直接验证的时间逻辑错误。
- OOS-06、OOS-17 和 OOS-29 涉及政策适用条件/范围。
- OOS-03、OOS-16、OOS-19、OOS-25 说明引用编号在召回来源白名单内，不等于引用确实支持结论。
- OOS-21、OOS-24 等未列入候选失败；它们有多余澄清或泛化倾向，是否算问题待你按演示目标判断。
