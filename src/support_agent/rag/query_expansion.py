"""Small deterministic retrieval-query rewrites for a known compound policy case."""

import re


QUALITY_TOPIC_PATTERN = re.compile(r"质量|故障|坏了|损坏|失灵|瑕疵")
# "没有质量问题" is a denial, not a complaint. Without this, a plain 7-day-return question
# retrieves the quality policy, and the answer talks about evidence the customer never asked
# about (measured 2026-12-04 on ORDINARY-RETURN-01).
QUALITY_NEGATION_PATTERN = re.compile(
    r"(?:没有|无|不存在|不是|并非|不属于|不算)[^，。,.；;]{0,3}质量(?:问题|故障)?"
)
NO_REASON_TOPIC_PATTERN = re.compile(r"无理由|七天|7天|七日|不喜欢|尺码|不合适")


def build_policy_retrieval_query(question: str) -> str:
    """Expand custom-product + quality + return-shipping questions into facets.

    The user-facing question is unchanged. This narrowly applies only when all
    three signals are present, so ordinary single-topic queries retain the
    existing retrieval path and configured Top-K.
    """
    custom_product = bool(re.search(r"定制|个性化", question))
    quality_issue = bool(re.search(r"质量|故障|坏了|损坏|失灵|瑕疵", question))
    shipping_cost = bool(re.search(r"运费|邮费|寄回|邮寄", question))
    if custom_product and quality_issue and shipping_cost:
        return (
            "定制商品售后适用范围 定制商品无理由退货 "
            "质量问题售后申请 15日 凭证 人工审核 "
            "退换货寄回运费承担 人工指引"
        )
    return question


def build_policy_retrieval_queries(question: str) -> list[str]:
    """Build narrowly scoped query facets for a known cross-policy question.

    The original user wording retrieves the product/warranty rule. A separate,
    short status facet retrieves POL-08 without diluting either semantic query.
    Results are fused by rank in the retrieval layer.

    A question that asks about a quality problem *and* a no-reason return is two
    questions. Measured on 2026-12-04, the single fused query put POL-02 and
    POL-03 ahead of both RET-01 and QUA-01 (RET-01 ranked fifth, outside top-4),
    so the answer cited the overview policy instead of the two rules that apply.
    One short facet per topic keeps each rule in its own top-k before ranking.
    """
    denied_quality = QUALITY_NEGATION_PATTERN.search(question)
    completed_order = bool(re.search(r"已完成|标成完成|标为完成|完成状态|订单完成", question))
    aftersale_intent = bool(re.search(r"售后|保修|退货|退款|换货|申请", question))
    facets = [question]
    if denied_quality and aftersale_intent:
        # Retrieve on the question with the denial removed, plus an explicit no-reason facet,
        # so the quality policy does not outrank the return policy.
        facets = [
            re.sub(r"[，,]{2,}", "，", QUALITY_NEGATION_PATTERN.sub("", question)).strip("，, "),
            "七天无理由退货 签收时间 商品完好 是否适用",
        ]
        if completed_order:
            facets.append("已完成仅表示订单流程完成，不代表失去符合政策的售后资格。")
        return facets
    if completed_order and aftersale_intent:
        facets.append("已完成仅表示订单流程完成，不代表失去符合政策的售后资格。")
    if QUALITY_TOPIC_PATTERN.search(question) and NO_REASON_TOPIC_PATTERN.search(question):
        facets.append("质量问题 售后申请 需要凭证 人工审核 15日")
        facets.append("七天无理由退货 签收时间 商品完好 是否适用")
    if len(facets) == 1:
        return [build_policy_retrieval_query(question)]
    return facets
