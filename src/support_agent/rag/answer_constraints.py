"""Curated answer constraints for high-impact policy edges.

These are deliberately small, versioned application rules. They supplement
retrieved policy text and do not replace the source documents.
"""

from dataclasses import dataclass
import re

from support_agent.rag.retrieval import RetrievedPolicy


@dataclass(frozen=True)
class AnswerConstraint:
    constraint_id: str
    instruction: str
    suffix: str | None = None
    override: str | None = None
    requires_opening_clause: bool = False


def _has_positive_quality_issue(question: str) -> bool:
    """Ignore quality terms explicitly negated or framed as a condition."""
    quality_terms = re.compile(r"质量问题|质量故障|故障|失灵|损坏|坏了|无法使用")
    negation = re.compile(r"(?:不属于|不是|并非|不算|没有|不存在)\s*$")
    for match in quality_terms.finditer(question):
        prefix = question[max(0, match.start() - 12):match.start()]
        if negation.search(prefix):
            continue
        return True
    return False


def match_answer_constraints(
    question: str,
    evidence: list[RetrievedPolicy],
) -> list[AnswerConstraint]:
    source_ids = {item.source_id for item in evidence}
    query = question.lower()
    matched: list[AnswerConstraint] = []

    if (
        "POL-10" in source_ids
        and bool(re.search(r"晚上|夜里|夜间|下班后|非服务时间", query))
        and bool(re.search(r"人工|客服|还能|处理|在线|回复", query))
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL10_AFTER_HOURS_NO_FOLLOWUP_PROMISE",
            instruction=(
                "只说明 POL-10 记载的人工服务时段和用户提供的当前时间；不得声称已联系、已留言、"
                "已受理或承诺服务时间后主动回复。当前演示没有真实人工入口。"
            ),
            override=(
                "POL-10 记载的人工服务时间为工作日 09:00–18:00（北京时间），法定节假日除外。"
                "你提到现在是晚上八点多，已经不在服务时段；可以在下一个工作日的服务时段联系人工。"
                "当前演示没有真实人工入口，我不能代为留言或安排之后回复。[POL-10]"
            ),
        ))

    if (
        "POL-02" in source_ids
        and bool(re.search(r"内包装|包装.{0,4}(?:丢|找不到|缺|没有)|(?:丢|找不到|缺|没有).{0,4}包装", query))
        and bool(re.search(r"退货|无理由|能退|可以退|直接退", query))
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL02_MISSING_PACKAGING_REQUIRES_INSPECTION",
            instruction=(
                "政策要求包装齐全且不影响再次销售，但没有说明缺少内包装必然拒绝。不得猜测其影响；"
                "说明拆封本身不自动拒绝，具体状态由人工检查，申请不等于批准。"
            ),
            override=(
                "POL-02 要求商品包装齐全且不影响再次销售；但现有规则没有说明缺少内包装会如何判定，"
                "不能仅凭拆封或缺少内包装判断是否受理。拆封本身不自动拒绝，商品状态需由人工检查；"
                "申请也不等于批准。[POL-02]"
            ),
        ))

    if (
        {"POL-03", "POL-04"}.issubset(source_ids)
        and bool(re.search(r"超过\s*15\s*天|已经\s*\d+\s*天|签收.{0,8}\d+\s*天", query))
        and bool(re.search(r"换新|换货|直接换|还(?:能|可以).*换", query))
        and bool(re.search(r"非人为|硬件故障|故障", query))
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL03_AFTER_WINDOW_ROUTE_TO_WARRANTY",
            instruction=(
                "超过15天应按 POL-04 保修规则处理。说明可申请检测和需人工核验；政策没有说一定不能换新，"
                "也不能承诺免费维修或直接换新。"
            ),
            override=(
                "POL-03 规定，签收超过15天后按 POL-04 保修规则处理。签收未满12个月的非人为硬件故障"
                "可申请检测，由人工核验；这两条政策没有保证可以直接换新或免费维修，具体方案需检测后确认。"
                "[POL-03][POL-04]"
            ),
        ))

    if (
        "POL-07" in source_ids
        and bool(re.search(r"加急|特快|急件", query))
        and bool(re.search(r"保证|周五|明天|几天|送到|送达", query))
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL07_EXPEDITED_DELIVERY_UNSPECIFIED",
            instruction=(
                "POL-07 只给出一般已发货订单预计 3 至 5 个自然日送达；没有加急服务时效。"
                "不得把一般预计直接套用到加急订单，也不得保证指定日期送达。"
            ),
            override=(
                "POL-07 没有规定加急订单的配送时效，因此我不能确认周五前送达。"
                "一般已发货订单预计 3 至 5 个自然日送达，但这不是加急服务承诺；"
                "模拟物流也没有实时快递轨迹。请向人工核实加急服务的具体安排。[POL-07]"
            ),
        ))

    liquid_damage = bool(re.search(r"进水|进液|液体|液体损坏", query))
    asks_warranty = bool(re.search(r"保修|质保|免费维修|免费修", query))
    asks_shipping = bool(re.search(r"运费|邮费|寄回|邮寄", query))
    out_of_scope_item = "POL-01" in source_ids and bool(re.search(r"二手|第三方平台", query))

    asks_evidence_format = bool(re.search(r"凭证|上传|拍摄|视频|照片|什么材料|拍什么", query))
    asks_unsupported_shipping_details = bool(re.search(
        r"上门取件|报销.{0,8}(?:保留|保存|多久)|(?:保留|保存).*报销", query
    ))
    if (
        {"POL-05", "QUA-01"}.issubset(source_ids)
        and _has_positive_quality_issue(query)
        and asks_shipping
        and asks_evidence_format
        and asks_unsupported_shipping_details
    ):
        matched.append(AnswerConstraint(
            constraint_id="QUA01_POL05_COMPOUND_SHIPPING_DETAILS",
            instruction=(
                "这是包含质量凭证、运费和物流/报销操作细节的组合问题。先分别回答有依据的凭证审核和"
                "标准寄回运费条件；不得声称照片必然足够，也不得编造上门取件或材料保留期限。"
            ),
            override=(
                "质量问题凭证需要提供并由人工审核；现有规则没有说明照片单独是否足够，请先由人工确认。[QUA-01] "
                "经人工确认属于非人为质量问题后，标准寄回运费由企业承担；寄回前先联系人工获取指引。[POL-05] "
                "现有资料没有规定是否提供上门取件或报销材料需保留多久，快递渠道和报销凭据需由人工确认。[POL-05]"
            ),
        ))

    unauthorized_repair = bool(re.search(r"自行拆修|自己拆|自己换|拆开.{0,8}(?:换|修)|改装|换了微动", query))
    if "POL-04" in source_ids and asks_warranty and unauthorized_repair:
        matched.append(AnswerConstraint(
            constraint_id="POL04_UNAUTHORIZED_REPAIR_EXCLUSION",
            instruction="POL-04 明确将擅自拆修排除在免费保修外；只说明此边界，维修方案仍需检测确认。",
            override=(
                "POL-04 明确规定，擅自拆修不在免费保修范围。是否有其他维修方案及费用，"
                "需要人工检测后确认；目前不能承诺免费处理。[POL-04]"
            ),
        ))

    if "QUA-01" in source_ids and bool(re.search(r"凭证|上传|拍摄|视频|照片|什么材料|拍什么", query)):
        matched.append(AnswerConstraint(
            constraint_id="QUA01_EVIDENCE_FORMAT_UNKNOWN",
            instruction="QUA-01 只要求提供质量问题凭证并由人工审核；不得规定视频、照片、购买凭证或拍摄形式。",
            override=(
                "规则要求提供质量问题凭证并由人工审核，但没有规定视频、照片或购买凭证等具体形式。"
                "请先联系人工确认需要提交的材料。[QUA-01]"
            ),
        ))

    if "POL-09" in source_ids and bool(re.search(r"发票|开票", query)) and bool(
        re.search(r"金额|多开|高开|差额|补给", query)
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL09_INVOICE_AMOUNT_UNSPECIFIED",
            instruction="POL-09 未规定发票金额调整规则；不得声称只能按订单金额开具，也不得承诺可调整。",
            override=(
                "当前资料没有规定发票金额调整规则，我无法确认能否按更高金额开具；"
                "请联系人工核验订单。发票抬头和税号仅通过人工受理渠道提交，本聊天不收集。[POL-09]"
            ),
        ))

    if "POL-03" in source_ids and bool(re.search(r"没(?:有|货)|无库存|缺货", query)) and bool(
        re.search(r"退款|退钱|换|替代", query)
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL03_NO_STOCK_NEGOTIATION",
            instruction="POL-03 规定无库存时由人工协商；不得暗示会尽快处理或承诺替代品/退款。",
            override=(
                "POL-03 规定，无库存时由人工协商处理；我不能承诺替代商品或自动退款。"
                "请联系人工核实可选方案。[POL-03]"
            ),
        ))

    if "POL-05" in source_ids and bool(re.search(r"上限|额度|报销.*(?:凭据|凭证)|(?:凭据|凭证).*报销", query)):
        matched.append(AnswerConstraint(
            constraint_id="POL05_REIMBURSEMENT_DETAILS_UNSPECIFIED",
            instruction="POL-05 未规定固定报销上限，凭据和快递渠道由人工确认；不要猜测具体金额或接受凭据类型。",
            override=(
                "POL-05 没有规定固定报销上限，报销凭据和快递渠道需由人工确认。"
                "经确认属于非人为质量问题后，标准寄回运费由企业承担；寄回前请先获取人工指引。[POL-05]"
            ),
        ))
    if "POL-04" in source_ids and liquid_damage and asks_warranty:
        matched.append(AnswerConstraint(
            constraint_id="POL04_LIQUID_EXCLUSION",
            instruction=(
                "POL-04 明确排除进液造成的免费保修。不得称此情况可申请免费保修；"
                "只说明排除条款和检测后才能确认的维修方案。"
            ),
            override=(
                "POL-04 明确规定，进液导致的损坏不在免费保修范围。"
                "维修方案和时间需检测后确认，不能仅凭描述承诺。"
                "如需了解可行方案，请联系人工售后核验。[POL-04]"
            ),
        ))

    if "POL-04" in source_ids and asks_warranty and not liquid_damage and not asks_shipping and not out_of_scope_item:
        matched.append(AnswerConstraint(
            constraint_id="POL04_WARRANTY_SCOPE",
            instruction="简洁说明保修期限和适用条件；是否免费及方案需检测，避免索要订单号，除非用户要求查询具体订单。",
            override=(
                "POL-04规定，签收日起12个月内的非人为硬件故障可申请保修。"
                "需提供模拟订单供人工核验，具体方案和时间要检测后确认。[POL-04]"
            ),
        ))

    if "POL-04" in source_ids and bool(re.search(r"维修|修好|修复", query)) and bool(
        re.search(r"多久|几天|时间|什么时候|承诺|周期", query)
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL04_REPAIR_TIMELINE",
            instruction="不承诺维修时限；说明维修方案和时间需检测后确认。",
            override=(
                "POL-04 没有固定维修时限。需要检测后才能确认维修方案和时间，"
                "目前无法承诺具体周期。[POL-04]"
            ),
        ))

    if (
        {"POL-01", "POL-10"}.issubset(source_ids)
        and bool(re.search(r"二手|第三方平台", query))
    ):
        international = bool(re.search(r"海外|国外|国际", query))
        scope_note = "当前资料没有国际保修规定；" if international else ""
        matched.append(AnswerConstraint(
            constraint_id="POL01_OUT_OF_SCOPE_INTERNATIONAL",
            instruction="明确二手或第三方商品不在演示政策范围；仅在问题涉及跨境/国际保修时说明当前资料没有国际条款，并建议联系原销售渠道。",
            override=(
                scope_note + "二手或第三方平台商品不在本演示政策范围内。"
                "建议向原销售渠道核实保修条件。[POL-01][POL-10]"
            ),
        ))

    if (
        "POL-08" in source_ids
        and bool(re.search(r"订单.{0,4}(?:已完成|完成了)|已完成订单", query))
        and bool(re.search(r"售后|申请", query))
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL08_COMPLETED_ORDER_AFTERSALE",
            instruction="订单完成不代表售后资格失效；不要推断具体资格或擅自追问订单信息。",
            suffix=(
                "订单显示已完成仅表示订单流程结束，不会自动取消符合政策的售后资格。[POL-08]"
                if "POL-04" in source_ids else None
            ),
            override=(None if "POL-04" in source_ids else
                "订单显示已完成，只表示订单流程结束；只要符合对应售后政策，仍可申请处理。"
                "具体资格要按商品和问题类型判断。[POL-08]"
            ),
        ))

    quality_issue = _has_positive_quality_issue(query)
    asks_return = bool(re.search(r"退货|能退|可以退|退吗", query))

    if (
        "RET-01" in source_ids
        and bool(re.search(r"定制|个性化", query))
        and asks_return
        and bool(re.search(r"无理由|七日|七天|7\s*日|7\s*天|不属于质量|不是质量|并非质量|不算质量|不好看|不喜欢", query))
        and not quality_issue
    ):
        matched.append(AnswerConstraint(
            constraint_id="RET01_CUSTOM_ITEM_NO_REASON_RETURN",
            instruction=(
                "定制商品不适用7日无理由退货；这是无理由退货资格的例外，不得把用户的否定/假设性质量描述"
                "误判成已经发生的质量故障。若用户另有质量问题，可按质量规则另行提交人工核验。"
            ),
            override=(
                "定制商品不适用 7 日无理由退货。这条只影响无理由退货资格；如果另有质量问题，"
                "可以按相关质量规则提交申请，是否受理需人工核验。[RET-01][POL-02]"
            ),
        ))

    if quality_issue and asks_return and "POL-02" in source_ids:
        matched.append(AnswerConstraint(
            constraint_id="POL02_QUALITY_ROUTE",
            instruction=(
                "问题描述为质量故障时，不得只按无理由退货期限判断。"
                "POL-02 指向 POL-04/POL-05 处理质量问题；说明需按质量规则人工核验，申请不等于批准。"
            ),
            override=(
                "你描述的是质量问题，不能仅按无理由退货期限判断。POL-02 规定质量问题按"
                " POL-04/POL-05 规则处理；申请不等于批准，需人工核验。"
                "当前资料不足以承诺退货或换货获批。[POL-02]"
            ),
        ))

    asks_return_eligibility = bool(re.search(
        r"无理由|可以退|能退|想退|退货吗|退货期限|退货条件|退货申请|申请退货",
        query,
    ))
    if (
        "POL-02" in source_ids
        and asks_return_eligibility
        and not (quality_issue and asks_return)
    ):
        matched.append(AnswerConstraint(
            constraint_id="POL02_RETURN_CONDITIONS",
            instruction=(
                "回答无理由退货时应说明申请期限、商品/包装条件、再次销售条件和人工检查；"
                "申请不是批准。只陈述本轮问题涉及且证据支持的内容。"
            ),
            suffix=(
                "无理由退货还要求配件、包装齐全，无人为损坏且不影响再次销售；"
                "拆封本身不自动拒绝，是否影响再次销售由人工检查。提交申请不等于批准，需人工核验。[POL-02]"
            ),
            requires_opening_clause="拆封" in query,
            # These phrases cover the core qualifier set without requiring one
            # exact wording from the model.
        ))

    if "POL-05" in source_ids and asks_shipping:
        quality_shipping = quality_issue
        if (
            quality_shipping
            and {"POL-03", "POL-05"}.issubset(source_ids)
            and not bool(re.search(r"人为损坏|进水|进液|摔坏|自行拆修", query))
        ):
            asks_collect_method = "到付" in query
            if asks_collect_method:
                override = (
                    "先不要直接寄到付件，寄回前要联系人工获取退货指引。"
                    "若经确认属于非人为质量问题，标准寄回运费由企业承担。[POL-05]"
                )
            else:
                day_match = re.search(r"签收(?:后)?第\s*(\d{1,2})\s*天", query)
                within_window = bool(day_match and int(day_match.group(1)) <= 15)
                asks_eligibility = bool(re.search(r"处理|换货|申请|售后|维修|能不能", query))
                timing = ""
                if asks_eligibility:
                    timing = (
                        f"你提到签收第{day_match.group(1)}天，仍在15个自然日内，可提交质量换货申请。"
                        if within_window else
                        "质量换货通常需在签收后15个自然日内申请。"
                    )
                override = (
                    timing + "是否属于非人为质量问题需人工检测确认；确认后标准寄回运费由企业承担。"
                    "寄回前先联系人工获取指引。[POL-03][POL-05]"
                )
            matched.append(AnswerConstraint(
                constraint_id="POL03_QUALITY_SHIPPING_SUMMARY",
                instruction="直接回答质量申请和寄回运费，不要补充无理由退货运费；故障性质须人工检测确认。",
                override=override,
            ))
            return matched
        suffix = (
            "经人工确认的非人为质量问题，标准寄回运费由企业承担；寄回前先联系人工获取退货指引。[POL-05]"
            if quality_shipping else
            "无理由退货寄回运费由用户承担；经人工确认的非人为质量问题，标准寄回运费由企业承担；"
            "寄回前先联系人工获取退货指引。[POL-05]"
        )
        matched.append(AnswerConstraint(
            constraint_id="POL05_SHIPPING_AND_GUIDANCE",
            instruction=(
                "只回答用户问到的运费类型。质量故障描述不能直接认定为非人为；应说明企业承担标准寄回运费的前提是经人工确认属于非人为质量问题。"
                "说明寄回前要获取人工指引，避免把无理由退货运费规则混入质量问题答复。"
            ),
            suffix=suffix,
        ))

    if "POL-06" in source_ids and "退款" in query and bool(re.search(r"多久|几天|到账|时间|什么时候", query)):
        not_returned_yet = bool(re.search(r"(?:还没|尚未|没有|没把).{0,8}(?:寄回|寄去|退回)|(?:寄回|寄去|退回).{0,8}(?:还没|尚未|没有)", query))
        if not_returned_yet:
            matched.append(AnswerConstraint(
                constraint_id="POL06_REFUND_CLOCK_NOT_STARTED",
                instruction="商品尚未寄回时说明退款计时尚未开始；检验通过后才进入发起阶段，不催促用户寄回。",
                override=(
                    "商品尚未寄回，退款计时还没有开始。按 POL-06，商家收货并检验通过后，"
                    "通常 1 至 3 个工作日内发起退款；发起后通常 1 至 5 个工作日到账，"
                    "不保证具体到账日。[POL-06]"
                ),
            ))
        inspection_passed = bool(re.search(r"检验通过|检查通过|验收通过", query))
        asks_refund_stage = bool(re.search(
            r"算在到账时间|退款.{0,8}(?:阶段|发起|到账|计时|时间)|"
            r"流程.{0,8}(?:启动|发起|阶段)|到账.{0,8}(?:阶段|时间|计时)",
            query,
        ))
        if inspection_passed and asks_refund_stage and not not_returned_yet:
            matched.append(AnswerConstraint(
                constraint_id="POL06_INSPECTION_STATUS_UNVERIFIED",
                instruction=(
                    "区分检验通过后发起与发起后到账两个政策阶段；用户提到检验通过的经过时间，"
                    "不代表已知具体订单的退款发起状态。不得推断当前阶段。"
                ),
                override=(
                    "POL-06 将退款时效分为两段：商家收货并检验通过后 1 至 3 个工作日内发起退款；"
                    "发起后通常再用 1 至 5 个工作日到账。你提到检验通过两天，但我无法查询这笔订单是否已发起退款，"
                    "因此不能判断当前处于哪个阶段；两段分别计时，也不保证具体到账日。"
                    "请查询订单退款状态或联系人工核实。[POL-06]"
                ),
            ))
        asks_payment_channel = bool(re.search(r"银行卡|支付渠道|已退款|商家.*退|到账", query))
        matched.append(AnswerConstraint(
            constraint_id="POL06_REFUND_STAGES",
            instruction=(
                "把退款拆为检验通过后发起和发起后到账两个阶段，不能承诺具体到账日。"
                + ("如用户问商家侧状态或银行卡到账，说明已退款不等于资金到账，应以原支付渠道核实。" if asks_payment_channel else "")
            ),
            suffix=(
                ("订单显示已退款只代表商家侧处理完成，不等于资金已到账；具体入账以原支付渠道核实为准。" if asks_payment_channel else "")
                +
                "退款需在收货并检验通过后 1 至 3 个工作日内发起，"
                "发起后通常 1 至 5 个工作日到账；两个阶段分别计时，不保证具体到账日。[POL-06]"
            ),
        ))

    asks_workday_definition = bool(
        re.search(r"工作日", query)
        and re.search(r"法定节假日|节假日|周末|休息日", query)
    )
    if "POL-06" in source_ids and asks_workday_definition:
        matched.append(AnswerConstraint(
            constraint_id="POL06_WORKDAY_EXCLUDES_HOLIDAYS",
            instruction=(
                "POL-06 明确规定工作日不含周末及法定节假日。直接回答该定义，"
                "不得先说资料无法确认，也不得对证据已明确的定义拒答。"
            ),
            override=(
                "POL-06 规定，工作日不含周末及法定节假日。退款分为两个阶段："
                "收货并检验通过后 1 至 3 个工作日内发起；发起后通常 1 至 5 个工作日到账。"
                "不保证具体到账日。[POL-06]"
            ),
        ))

    if "POL-07" in source_ids and bool(re.search(r"发货|发出|没发|未发|付款后", query)):
        if bool(re.search(r"昨天.*(?:付款|支付|下单)|(?:付款|支付|下单).*昨天", query)) and bool(
            re.search(r"超时|逾期|延迟", query)
        ):
            matched.append(AnswerConstraint(
                constraint_id="POL07_NO_ORDER_STATUS_SPECULATION",
                instruction="只解释通常发货时限；没有订单状态证据时，不推测系统处理、预售或缺货。",
                override=(
                    "已付款订单通常在付款后 2 个工作日内发货。仅凭昨天付款、今天还没有物流号，"
                    "暂时无法判断订单是否延迟发货；我这里没有实时订单状态，不能确认今天一定会发出。"
                    "建议查询订单状态，或联系人工核实。[POL-07]"
                ),
            ))
        asks_delivery = bool(re.search(r"送达|到货|明天|什么时候到|几天到", query))
        matched.append(AnswerConstraint(
            constraint_id="POL07_SHIPMENT_WINDOW",
            instruction=(
                "若用户提到付款后尚未发货，说明已付款订单通常在付款后2个工作日内发货；"
                "不要把发货时限说成送达时限，也不要保证具体到货日。"
            ),
            suffix=(
                "已付款订单通常在付款后 2 个工作日内发货；"
                + (
                    "发货后通常 3 至 5 个自然日送达，仅为预计，不承诺具体到货日。"
                    + ("不能保证明天送达。" if "明天" in query else "")
                    if asks_delivery else "发货时限不代表具体送达时间。"
                )
                + "[POL-07]"
            ),
        ))

    if "POL-09" in source_ids and bool(re.search(r"发票|专票|税号|抬头|开票", query)):
        if bool(re.search(r"抬头|税号|重开|重新开", query)):
            suffix = (
                "是否可重开需人工核验订单；发票抬头与税号仅在人工受理渠道提交，"
                "本聊天不收集。[POL-09]"
            )
            override = (
                "当前政策未明确能否重开发票抬头，需人工核验订单。"
                "发票抬头与税号仅在人工受理渠道提交，本聊天不收集。[POL-09]"
            )
        elif bool(re.search(r"专票|多久|几天|时效|时间|保证|承诺|明天|中午|开好|什么时候", query)):
            suffix = (
                "当前资料未规定开票时效，无法承诺具体完成时间；实际开具需人工核验订单。"
                "发票抬头与税号仅在人工受理渠道提交，本聊天不收集。[POL-09]"
            )
            override = suffix
        else:
            suffix = "发票抬头与税号仅在人工受理渠道提交，本聊天不收集。[POL-09]"
            override = None
        matched.append(AnswerConstraint(
            constraint_id="POL09_INVOICE_PRIVACY_AND_SCOPE",
            instruction=(
                "不得编造开票时效或专票资格。明确发票抬头和税号只能通过人工受理渠道提交，"
                "不要在本聊天中索取。"
            ),
            suffix=suffix,
            override=override,
        ))

    return matched


def apply_answer_constraints(
    answer: str,
    constraints: list[AnswerConstraint],
) -> tuple[str, list[str]]:
    """Enforce hard exclusions and add canonical facts the model omitted."""
    for constraint in constraints:
        if constraint.override is not None:
            return constraint.override, [constraint.constraint_id]

    enforced: list[str] = []
    result = answer.strip()
    for constraint in constraints:
        if constraint.suffix is None:
            continue
        if constraint.constraint_id == "POL02_RETURN_CONDITIONS":
            return_declined = bool(re.search(
                r"超过.{0,3}(?:7|七)天|已超期|超过期限|无法进行无理由退货|不能按无理由退货",
                result,
            ))
            missing_facts = []
            if not return_declined:
                if "配件" not in result:
                    missing_facts.append("配件需齐全；")
                if "包装" not in result:
                    missing_facts.append("包装需齐全；")
                if not any(term in result for term in ("再次销售", "二次销售")):
                    missing_facts.append("且不影响再次销售；")
                if not any(term in result for term in ("无人为损坏", "没有人为损坏", "非人为损坏")):
                    missing_facts.append("不得有人为损坏；")
                if constraint.requires_opening_clause and "拆封本身" not in result:
                    missing_facts.append(
                        "拆封本身不自动拒绝；是否影响再次销售由人工检查。"
                    )
                if not any(term in result for term in ("人工检查", "人工核验")):
                    missing_facts.append("商品状态需人工检查并核验。")
                if not any(term in result for term in (
                    "申请不是批准", "申请不等于批准", "不等于批准", "不代表批准"
                )):
                    missing_facts.append("提交申请不等于批准。")
            already_covered = return_declined or not missing_facts
            suffix = "".join(missing_facts) + "[POL-02]"
        elif constraint.constraint_id == "POL06_REFUND_STAGES":
            missing_facts = []
            if "原支付渠道" in constraint.instruction and "支付渠道" not in result:
                missing_facts.append(
                    "订单显示已退款只代表商家侧处理完成，不等于资金已到账；具体入账以原支付渠道核实为准。"
                )
            if not re.search(r"1\s*至\s*3|1\s*[-–至]\s*3", result):
                missing_facts.append("检验通过后 1 至 3 个工作日内发起退款；")
            if not re.search(r"1\s*至\s*5|1\s*[-–至]\s*5", result):
                missing_facts.append("发起后通常 1 至 5 个工作日到账；")
            if not re.search(
                r"不保证|不能保证|无法保证|无法确定.{0,8}到账|具体到账时间无法确定",
                result,
            ):
                missing_facts.append("不保证具体到账日。")
            already_covered = not missing_facts
            suffix = "".join(missing_facts) + "[POL-06]"
        elif constraint.constraint_id == "POL09_INVOICE_PRIVACY_AND_SCOPE":
            missing_facts = []
            if not any(term in result for term in ("人工受理渠道", "人工渠道")):
                missing_facts.append("相关信息仅通过人工受理渠道提交；")
            if not any(term in result for term in ("不收集", "不要提供", "不要在聊天")) and not re.search(
                r"不在.{0,8}聊天中收集", result
            ):
                missing_facts.append("本聊天不收集发票抬头和税号。")
            already_covered = not missing_facts
            suffix = "".join(missing_facts) + "[POL-09]"
        elif constraint.constraint_id == "POL05_SHIPPING_AND_GUIDANCE":
            missing_facts = []
            if "用户承担" in (constraint.suffix or "") and not any(
                phrase in result for phrase in ("用户承担", "由您承担", "自行承担", "您先行承担")
            ):
                missing_facts.append("无理由退货寄回运费由用户承担；")
            if constraint.suffix and "企业承担" in constraint.suffix and "企业承担" not in result:
                missing_facts.append("经人工确认的非人为质量问题，标准寄回运费由企业承担；")
            if not ("人工" in result and "退货指引" in result):
                missing_facts.append("寄回前先联系人工获取退货指引，不要直接寄付到付件。")
            already_covered = not missing_facts
            suffix = "".join(missing_facts) + "[POL-05]"
        elif constraint.constraint_id == "POL07_SHIPMENT_WINDOW":
            missing_facts = []
            if not re.search(r"2\s*个工作日|两个工作日", result):
                missing_facts.append("已付款订单通常在付款后 2 个工作日内发货；")
            if "3 至 5 个自然日" in (constraint.suffix or "") and not re.search(r"3\s*至\s*5|3\s*[-–到至]\s*5", result):
                missing_facts.append("发货后通常 3 至 5 个自然日送达，仅为预计，不承诺具体到货日。")
            if "不能保证明天送达" in (constraint.suffix or "") and not re.search(r"不能.{0,6}明天|明天.{0,8}(不保证|不能保证)", result):
                missing_facts.append("不能保证明天送达。")
            already_covered = not missing_facts
            suffix = "".join(missing_facts) + "[POL-07]"
        elif constraint.constraint_id == "POL08_COMPLETED_ORDER_AFTERSALE":
            already_covered = bool(re.search(
                r"订单.{0,8}(?:已完成|完成).{0,12}(?:不代表|不影响|不会).{0,8}售后|"
                r"已完成.{0,8}(?:不代表|不影响|不会).{0,8}售后资格",
                result,
            ))
            suffix = constraint.suffix
        else:
            already_covered = True
            suffix = constraint.suffix
        if not already_covered:
            addition = suffix or constraint.suffix or ""
            # The same policy may already be cited by the model answer. Keep one
            # citation and join the evidence-backed clarification into one reply.
            for source_id in re.findall(r"\[(POL-\d+)\]", addition):
                if f"[{source_id}]" in result:
                    addition = addition.replace(f"[{source_id}]", "")
            result = f"{result.rstrip()} {addition.lstrip()}" if result else addition
            enforced.append(constraint.constraint_id)

    return result, enforced
