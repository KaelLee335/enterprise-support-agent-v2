"""Small deterministic retrieval-query rewrites for a known compound policy case."""

import re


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
    """
    completed_order = bool(re.search(r"已完成|标成完成|标为完成|完成状态|订单完成", question))
    aftersale_intent = bool(re.search(r"售后|保修|退货|退款|换货|申请", question))
    if completed_order and aftersale_intent:
        return [
            question,
            "已完成仅表示订单流程完成，不代表失去符合政策的售后资格。",
        ]
    return [build_policy_retrieval_query(question)]
