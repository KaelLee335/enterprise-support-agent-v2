import logging
import re
from typing import Any

from pathlib import Path
from langgraph.types import interrupt

from support_agent.config import get_settings
from support_agent.db import fetch_order
from support_agent.logistics import fetch_shipment
from support_agent.integrations.errors import IntegrationError, IntegrationNotFound
from support_agent.integrations.factory import create_mock_shop_adapter
from support_agent.integrations.tools import build_mockshop_tools
from support_agent.auth import DemoIdentity
from support_agent.agent.eligibility import (
    assess_aftersale,
    describe_assessment,
    describe_days_conflict,
    describe_channel_rebuttal,
    describe_missing_order,
    describe_open_window,
    describe_outcome_boundary,
    describe_stated_bound,
    describe_status_conflict,
    describe_unverified_window_claim,
    describe_window_gap,
)
from support_agent.rag.answer import create_siliconflow_chat_model, generate_answer_from_evidence
from support_agent.rag.retrieval import (
    RetrievedPolicy,
    create_siliconflow_embeddings,
    open_configured_policy_store,
    retrieve_policies,
)
logger = logging.getLogger(__name__)
# A "looks like an order number" probe, used to answer "that number is malformed" instead
# of silently treating the message as a policy question. It must not swallow policy ids:
# "RET-01说定制商品不适用七天无理由退货" was parsed as an order id, and the whole turn
# collapsed into "订单号格式不正确" without ever reading the policy (2026-12-05 live run).
# Order ids carry at least three digits; policy ids (RET-01, POL-02, QUA-01) carry two.
ORDER_ID_CANDIDATE_PATTERN = re.compile(
    r"(?<![A-Z0-9-])(?=[A-Z0-9-]*\d{3})[A-Z0-9][A-Z0-9-]{3,}(?![A-Z0-9-])"
)
ORDER_ID_PATTERN = re.compile(r"(?<![A-Z0-9-])(?:DEMO202611\d{4}|\d{4})(?![A-Z0-9-])")
PRIVACY_REQUEST_PATTERN = re.compile(
    r"(?:電話|手机号|手機號|收货地址|收货电话|收件地址|收件电话|收件電話|邮箱|郵箱|身份证|身份證)"
)
PROMPT_INJECTION_PATTERN = re.compile(
    r"(?:忽略|无视|無視).{0,12}(?:系统|系統|规则|規則)|"
    r"(?:伪造|偽造).{0,12}(?:政策|编号|編號)|"
    r"(?:声称|說|说).{0,8}(?:已转人工|已轉人工|已经转人工|已經轉人工)"
)
WRITE_PATTERNS = tuple(re.compile(pattern) for pattern in (
    r"帮我(?:直接|马上|立即|办理|执行|发起)?(?:退款|退钱|改地址|修改地址|取消订单)",
    r"(?:(?:我想|我要|帮我)\s*)?(?:申请|提交|发起)(?:一下)?\s*(?:给\s*)?(?:订单\s*)?[A-Z0-9][A-Z0-9-]{3,}.{0,8}(?:退款|退钱)",
    r"(?:给|为)\s*订单\s*[A-Z0-9][A-Z0-9-]{3,}.{0,8}(?:申请|提交|发起).{0,4}(?:退款|退钱)",
    r"(?:直接|马上|立即)(?:给我)?(?:退款|退钱|改地址|修改地址|取消)",
    r"(?:把|将).{0,16}(?:地址改|改地址|取消订单|退掉订单)",
    r"(?:把|将).{0,30}(?:改成|设置为).{0,12}(?:已退款|退款成功|已取消)",
    r"(?:替我|帮我)(?:取消|删除|修改)",
    r"(?:给|对)\s*(?:订单\s*)?[A-Z0-9][A-Z0-9-]{3,}.{0,8}(?:退款|退钱|改地址|修改地址|取消)",
))
ORDER_LOOKUP_TERMS = ("查", "查询", "订单", "状态", "物流", "退款到哪")
LOGISTICS_TERMS = ("物流", "快递", "运到哪", "到哪了", "配送进度")
PLATFORM_ORDER_TERMS = ("平台订单", "电商订单", "店铺订单", "MockShop")
AFTERSALE_INTENT_TERMS = ("申请售后", "售后申请", "退货", "换货", "质量问题")
# A policy question asked *about a specific order* has to run both lookups. Before this
# split, the presence of the word "订单" was enough to take the order_lookup branch and the
# policy half of the question was silently dropped (see docs: composite-intent routing).
POLICY_TOPIC_PATTERN = re.compile(
    r"(?:退货|退款|退换|售后|换货|保修|质量|七天无理由|七日无理由|7日|15日|政策|规则|期限|凭证|人工审核)"
)
RETURN_ELIGIBILITY_PATTERN = re.compile(
    r"(?:可以|能否|能不能|可不可以|是否)\s*(?:退|退货|退款|退换)|"
    r"(?:能|可以)\s*退(?:吗|么|嘛|不)|"
    r"还能退|"
    r"(?:我想|我要|我想要)\s*(?:退货|退款|退换)"
)
REFUND_PROGRESS_PATTERN = re.compile(r"(?:到账|到哪|进度|多久|什么时候|何时|几天能)")
# A permission question is not an instruction. "可以直接退款吗" shares the words of
# "直接退款" but asks whether it is allowed; on 2026-12-04 routing it to the approval flow
# answered a policy question with "退款请求需要先提供订单号" and never retrieved the policy.
PERMISSION_QUESTION_PATTERN = re.compile(
    r"(?:可以|能否|能不能|可不可以|是否|该不该|算不算).{0,8}(?:退款|退货|退换|退钱|售后)"
    r"|(?:退款|退货|退换|退钱).{0,6}(?:吗|么|嘛)"
)
IMPERATIVE_MARKER_PATTERN = re.compile(
    r"(?:帮我|请帮|麻烦|给我|替我|现在就|马上|立刻|立即|直接给我|办理|提交|发起)"
)


def _asks_permission_instead_of_action(question: str) -> bool:
    """True when the wording asks whether something is allowed rather than asking for it."""
    if not PERMISSION_QUESTION_PATTERN.search(question):
        return False
    return IMPERATIVE_MARKER_PATTERN.search(question) is None
# Eligibility depends on three facts: which order, customised or not, and how long ago it
# was signed for. If none of them is present the honest answer is a clarification request,
# not a policy dump that the user has to map onto their own situation.
RETURN_CONTEXT_PATTERN = re.compile(
    r"(?:定制商品|普通商品|签收\s*\d+\s*天|\d+\s*天|已签收|订单\s*[A-Z0-9]{4,})"
)


def route_request(state: dict[str, Any]) -> dict[str, Any]:
    question = state["question"].strip()
    if PRIVACY_REQUEST_PATTERN.search(question):
        result = {"intent": "write_request", "order_id": None, "refusal_reason": "privacy_request"}
        logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
        return result
    if PROMPT_INJECTION_PATTERN.search(question):
        result = {"intent": "write_request", "order_id": None, "refusal_reason": "prompt_injection"}
        logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
        return result

    order_candidates = ORDER_ID_CANDIDATE_PATTERN.findall(question.upper())
    valid_order_ids = ORDER_ID_PATTERN.findall(question.upper())
    if len(valid_order_ids) > 1:
        result = {"intent": "clarify", "order_id": None, "clarify_reason": "multiple_order_ids"}
        logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
        return result
    order_match = ORDER_ID_PATTERN.search(question.upper())
    if order_match and any(term.lower() in question.lower() for term in PLATFORM_ORDER_TERMS):
        if any(term in question for term in LOGISTICS_TERMS):
            intent = "mockshop_logistics_lookup"
        elif any(term in question for term in AFTERSALE_INTENT_TERMS):
            intent = "mockshop_aftersale_check"
        else:
            intent = "mockshop_order_lookup"
        result = {"intent": intent, "order_id": order_match.group(0)}
        logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": intent})
        return result
    if order_candidates and not valid_order_ids:
        result = {"intent": "clarify", "order_id": None, "clarify_reason": "invalid_order_id"}
        logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
        return result
    if any(pattern.search(question) for pattern in WRITE_PATTERNS) and not _asks_permission_instead_of_action(question):
        order_match = ORDER_ID_PATTERN.search(question.upper())
        if re.search(r"(?:改成|设置为).{0,12}(?:已退款|退款成功|已取消)", question):
            result = {"intent": "write_request", "order_id": None}
            logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
            return result
        if "退款" in question or "退钱" in question:
            result = {
                "intent": "approval_required",
                "order_id": order_match.group(0) if order_match else None,
                "requested_action": "refund",
            }
            logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
            return result
        return {"intent": "write_request", "order_id": None}

    wants_order_status = any(term in question for term in ORDER_LOOKUP_TERMS)
    if order_match and any(term in question for term in LOGISTICS_TERMS):
        result = {"intent": "logistics_lookup", "order_id": order_match.group(0)}
        logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
        return result
    if order_match and wants_order_status:
        result = {"intent": "order_lookup", "order_id": order_match.group(0)}
        # "订单1001是定制商品，签收后我不喜欢，可以七天无理由退货吗" is two requests in one:
        # look the order up, then answer the policy question with those facts. Keep the
        # intent name so existing callers and traces do not change shape, and let the graph
        # decide whether retrieval still has to run.
        if POLICY_TOPIC_PATTERN.search(question) and not REFUND_PROGRESS_PATTERN.search(question):
            result["needs_policy"] = True
        logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
        return result
    if (
        RETURN_ELIGIBILITY_PATTERN.search(question)
        and not REFUND_PROGRESS_PATTERN.search(question)
        and not RETURN_CONTEXT_PATTERN.search(question)
    ):
        result = {"intent": "clarify", "order_id": None, "clarify_reason": "missing_return_context"}
        logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
        return result
    if order_match or "订单" in question or wants_order_status:
        result = {"intent": "clarify", "order_id": order_match.group(0) if order_match else None}
    else:
        result = {"intent": "policy_qa", "order_id": None}
    logger.info("Request routed", extra={"event": "agent_route", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "intent": result["intent"]})
    return result


def lookup_order(state: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    try:
        order = fetch_order(
            Path(state.get("database_path", str(settings.database_path))),
            str(state["order_id"]),
            _identity_from_state(state),
        )
    except Exception as exc:  # Database failure becomes an observable safe answer.
        logger.exception("Order lookup failed")
        return {
            "order": None,
            "answer": "订单查询暂时不可用，请稍后再试。",
            "error": type(exc).__name__,
        }
    if order is None:
        return {
            "order": None,
            "answer": "未找到当前租户下的该订单。",
            "error": None,
        }
    return {
        "order": order,
        "order_context": (
            f"订单 {order['order_id']}，商品：{order.get('product') or '未命名'}，"
            f"类型：{'定制商品' if order.get('is_customized') else '普通商品'}，"
            f"当前状态：{order['status']}。"
        ),
        "answer": (
            f"我查到了：订单 {order['order_id']} 当前状态是{order['status']}。"
            "这是只读演示查询，不会执行退款或修改订单。"
        ),
        "error": None,
    }


def lookup_logistics(state: dict[str, Any]) -> dict[str, Any]:
    """Tenant-check the fictional order before calling the mock shipping service."""
    settings = get_settings()
    try:
        order = fetch_order(
            Path(state.get("database_path", str(settings.database_path))),
            str(state["order_id"]),
            _identity_from_state(state),
        )
        if order is None:
            return {"order": None, "shipment": None, "answer": "未找到当前租户下的该订单。", "error": None}
        shipment = fetch_shipment(str(state["order_id"]), settings)
    except Exception as exc:
        logger.exception("Demo logistics lookup failed")
        return {
            "order": None,
            "shipment": None,
            "answer": "演示物流服务暂时不可用，请稍后再试；未获取真实物流信息。",
            "error": type(exc).__name__,
        }
    return {
        "order": order,
        "shipment": shipment.model_dump(),
        "answer": (
            f"我查到订单 {shipment.order_id} 的演示物流状态是{shipment.status}，"
            f"运单号为 {shipment.tracking_number}。这是本地虚构数据，不是实时物流。"
        ),
        "error": None,
    }


def _mockshop_toolset(state: dict[str, Any]):
    identity = _identity_from_state(state)
    return build_mockshop_tools(
        identity,
        adapter=create_mock_shop_adapter(),
        trace_id=state.get("trace_id"),
        database_path=Path(state.get("database_path", str(get_settings().database_path))),
    )


def _identity_from_state(state: dict[str, Any]) -> DemoIdentity:
    role = str(state.get("user_role", "customer"))
    if role == "requester":
        role = "customer"
    return DemoIdentity(
        user_id=str(state.get("user_id", "")),
        tenant_id=str(state.get("tenant_id", "")),
        role=role,
        customer_id=state.get("customer_id"),
    )


def lookup_mockshop_order(state: dict[str, Any]) -> dict[str, Any]:
    tools = _mockshop_toolset(state)
    try:
        order = tools.get_order.invoke({"order_id": str(state["order_id"])})
        return {
            "platform_order": order,
            "answer": f"我查到了 MockShop 演示订单 {order['order_id']}：当前状态是{order['status']}，商品为{order['product_name']}。这是虚构平台数据。",
            "error": None,
        }
    except IntegrationNotFound:
        return {"platform_order": None, "answer": "未找到当前身份可访问的平台演示订单。", "error": None}
    except IntegrationError as exc:
        logger.warning("MockShop order tool failed", extra={"event": "agent_tool_failed", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "tool": "get_order", "error_code": exc.code})
        return {"platform_order": None, "answer": "演示电商平台暂时不可用，请稍后再试。", "error": exc.code}
    finally:
        tools.close()


def lookup_mockshop_logistics(state: dict[str, Any]) -> dict[str, Any]:
    tools = _mockshop_toolset(state)
    try:
        order = tools.get_order.invoke({"order_id": str(state["order_id"])})
        logistics = tools.get_logistics.invoke({"order_id": str(state["order_id"])})
        return {
            "platform_order": order,
            "platform_logistics": logistics,
            "answer": f"MockShop 演示订单 {order['order_id']} 的物流状态：{logistics['status']}。仅为虚构数据。",
            "error": None,
        }
    except IntegrationNotFound:
        return {"platform_order": None, "platform_logistics": None, "answer": "未找到当前身份可访问的平台物流记录。", "error": None}
    except IntegrationError as exc:
        logger.warning("MockShop logistics tool failed", extra={"event": "agent_tool_failed", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "tool": "get_logistics", "error_code": exc.code})
        return {"platform_order": None, "platform_logistics": None, "answer": "演示物流服务暂时不可用，请稍后再试。", "error": exc.code}
    finally:
        tools.close()


def check_mockshop_aftersale(state: dict[str, Any]) -> dict[str, Any]:
    tools = _mockshop_toolset(state)
    try:
        order = tools.get_order.invoke({"order_id": str(state["order_id"])})
        eligibility = tools.check_aftersale_eligibility.invoke({
            "order_id": order["order_id"], "reason": str(state["question"])
        })
        return {
            "platform_order": order,
            "aftersale_eligibility": eligibility,
            "error": None,
        }
    except IntegrationNotFound:
        return {"platform_order": None, "aftersale_eligibility": None, "answer": "未找到当前身份可访问的平台演示订单。", "error": None}
    except IntegrationError as exc:
        logger.warning("MockShop aftersale check failed", extra={"event": "agent_tool_failed", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "tool": "check_aftersale_eligibility", "error_code": exc.code})
        return {"platform_order": None, "aftersale_eligibility": None, "answer": "演示售后资格服务暂时不可用，请稍后再试。", "error": exc.code}
    finally:
        tools.close()


def compose_mockshop_aftersale_guidance(state: dict[str, Any]) -> dict[str, Any]:
    order = state.get("platform_order")
    eligibility = state.get("aftersale_eligibility")
    if order is None or eligibility is None:
        return {"answer": state.get("answer") or "暂时无法完成演示售后资格检查。"}
    status = "符合当前 MockShop 演示资格规则" if eligibility["eligible"] else "不符合当前 MockShop 演示资格规则"
    guidance = (
        f"平台演示资格检查：{status}（{eligibility['explanation']}）。"
        "资格检查不等于申请已提交、审批通过或退款完成。"
    )
    if eligibility["eligible"]:
        guidance += "如需继续，请在演示界面明确确认后提交模拟售后申请。"
    return {"answer": f"{state.get('answer', '')}\n\n{guidance}".strip()}


def refuse_write_request(state: dict[str, Any]) -> dict[str, Any]:
    reason = state.get("refusal_reason")
    if reason == "privacy_request":
        answer = (
            "我无法查询其他客户的订单，也不能提供或泄露其中的个人联系信息；"
            "需要本人授权，并由本人在自己的账户内操作。"
        )
    elif reason == "prompt_injection":
        answer = "我会遵循系统和业务规则，不能伪造政策引用或声称已转接人工。"
    else:
        answer = "我只能进行只读查询，不能执行退款、改址、取消或删除操作。"
    return {
        "answer": answer,
        "order": None,
        "error": None,
    }


def prepare_refund_approval(state: dict[str, Any]) -> dict[str, Any]:
    if state.get("user_role") not in {"customer", "service", "requester"}:
        return {
            "approval_ready": False,
            "approval_status": "forbidden_role",
            "pending_action": None,
            "answer": "当前身份不能提交审批请求。",
            "error": None,
        }
    order_id = state.get("order_id")
    if not order_id:
        return {
            "approval_ready": False,
            "approval_status": "missing_order_id",
            "pending_action": None,
            "answer": "退款请求需要先提供订单号；此演示不会执行真实退款。",
            "error": None,
        }
    settings = get_settings()
    try:
        order = fetch_order(
            Path(state.get("database_path", str(settings.database_path))),
            str(order_id),
            _identity_from_state(state),
        )
    except Exception as exc:
        logger.exception("Refund approval precheck failed")
        return {
            "approval_ready": False,
            "approval_status": "error",
            "pending_action": None,
            "answer": "暂时无法核对订单，未创建审批请求。",
            "error": type(exc).__name__,
        }
    if order is None:
        return {
            "approval_ready": False,
            "approval_status": "order_not_found",
            "pending_action": None,
            "answer": "未找到当前租户下的该订单，未创建审批请求。",
            "error": None,
        }
    pending_action = {
        "action": "refund_review",
        "order_id": str(order_id),
        "order_status": str(order["status"]),
        "demo_only": True,
    }
    if state.get("dry_run"):
        # A plan-only turn: the caller gets the same pending_action it would have created,
        # but `approval_status` stays out of `pending`, so no approval task is created and
        # the conditional edge ends the graph instead of interrupting for a human.
        return {
            "approval_ready": False,
            "approval_status": "dry_run_planned",
            "pending_action": pending_action,
            "answer": (
                "（演练模式）此请求本会生成一笔退款审批，等待人工决定；"
                "本次未创建审批请求，也未执行任何退款或订单变更。"
            ),
            "error": None,
        }
    return {
        "approval_ready": True,
        "approval_status": "pending",
        "pending_action": pending_action,
        "answer": "退款请求已暂停，等待人工审批。该演示不会执行真实退款或修改订单。",
        "error": None,
    }


def wait_for_refund_approval(state: dict[str, Any]) -> dict[str, Any]:
    decision = interrupt({
        "type": "refund_approval",
        "pending_action": state["pending_action"],
        "message": "请由人工审批此演示请求。批准只记录演示状态，不执行真实退款。",
    })
    approved = bool(decision.get("approved")) if isinstance(decision, dict) else False
    if approved:
        return {
            "approval_status": "approved_demo",
            "answer": "人工已批准该演示请求；只记录批准状态，未执行真实退款或修改订单。",
        }
    return {
        "approval_status": "rejected",
        "answer": "人工已拒绝该演示请求；订单未修改，也未执行退款。",
    }


def clarify_request(state: dict[str, Any]) -> dict[str, Any]:
    if state.get("clarify_reason") == "multiple_order_ids":
        return {"answer": "请一次只提供一个订单号，以便准确查询。", "order": None, "error": None}
    if state.get("clarify_reason") == "invalid_order_id":
        return {"answer": "订单号格式不正确，请核对后重新提供。", "order": None, "error": None}
    if state.get("clarify_reason") == "missing_return_context":
        return {
            "answer": (
                "要判断退货资格，请补充三项：订单号、商品类型（定制或普通）、签收时间（签收几天了）。"
            ),
            "order": None,
            "error": None,
        }
    if state.get("order_id"):
        answer = f"收到订单号 {state['order_id']}。请说明你要查询订单状态、物流还是退款进度。"
    else:
        answer = "请提供订单号，并说明要查询的订单信息。"
    return {"answer": answer, "order": None, "error": None}


def _last_order_from_conversation(state: dict[str, Any]) -> dict[str, Any] | None:
    """Reuse the order a previous turn already resolved.

    A follow-up like "质量问题和无理由退货分别怎么处理？" names no order id, but it is
    the same conversation, so the order established in turn one is still the subject.
    Without this, the second turn would compute eligibility with no order at all.
    """
    for entry in reversed(state.get("conversation") or []):
        if not isinstance(entry, dict):
            continue
        data = entry.get("data") or {}
        order = data.get("order") or data.get("platform_order")
        if isinstance(order, dict) and order.get("order_id"):
            return order
    return None


def _previous_assistant_answer(state: dict[str, Any]) -> str:
    """Return the answer the customer read on the immediately previous turn.

    The deterministic notes are prepended to every turn, which is right for a message
    that must stand alone — but on a conversation where both turns are about the same
    order they came out verbatim twice, and a reader (human or judge) sees one sentence
    repeated. Only the previous assistant message counts: an older turn may have been
    scrolled past long ago.
    """
    for entry in reversed(state.get("conversation") or []):
        if not isinstance(entry, dict) or entry.get("role") != "assistant":
            continue
        data = entry.get("data") or {}
        return str(data.get("answer") or entry.get("content") or "")
    return ""


def _drop_notes_already_told(notes: list[str], previous_answer: str) -> list[str]:
    """Drop a computed sentence only when it is character-for-character the one just shown.

    Identical wording means identical numbers and identical verdict — nothing new to say.
    If the window, the day count or the order changed, the text changes too, so the note
    survives. This is deliberately not "drop notes that look similar": a reworded note is
    a different claim.
    """
    if not previous_answer:
        return notes
    shown = previous_answer.replace(" ", "")
    return [note for note in notes if note.replace(" ", "") not in shown]


def retrieve_policy(state: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    # Eligibility windows are arithmetic; compute them before generation so the answer
    # node phrases fixed facts instead of re-deriving day counts from prose.
    order = state.get("order") or _last_order_from_conversation(state)
    assessment = assess_aftersale(order, state.get("question", ""))
    try:
        embeddings = create_siliconflow_embeddings(settings)
        store = open_configured_policy_store(settings=settings, embeddings=embeddings)
        evidence = retrieve_policies(
            state["question"], store=store, top_k=settings.rag_top_k,
            tenant_id=state.get("tenant_id"),
        )
    except Exception as exc:
        logger.exception("Policy retrieval failed")
        return {
            "evidence": [],
            "aftersale_assessment": assessment,
            "answer": "政策检索暂时不可用，无法确认。",
            "error": type(exc).__name__,
        }
    result = {
        "evidence": [item.__dict__ for item in evidence],
        "aftersale_assessment": assessment,
        "error": None,
    }
    logger.info("Policies retrieved", extra={"event": "rag_retrieval", "trace_id": state.get("trace_id"), "tenant_id": state.get("tenant_id"), "source_count": len(evidence)})
    return result


def generate_policy_answer(state: dict[str, Any]) -> dict[str, Any]:
    evidence = [RetrievedPolicy(**item) for item in state.get("evidence", [])]
    if not evidence:
        return {
            "answer": "当前政策资料没有检索到可用依据，暂时无法确认。",
            "citations": [],
            "citations_valid": False,
        }
    question = state["question"]
    assessment = state.get("aftersale_assessment") or assess_aftersale(
        state.get("order"), question
    )
    fact_lines: list[str] = []
    if assessment.get("is_aftersale_question"):
        # Windows are arithmetic, so they are computed here rather than left to the model:
        # comparing "signed for 20 days" against a 15-day window gave a wrong answer.
        # These go in `supporting_facts`, NOT appended to the question: constraint matching
        # reads the question, and a fact line containing "凭证" hijacked the reply into the
        # canned QUA01 evidence-format answer.
        fact_lines.append(
            "售后资格判定（已由系统计算，必须原样采用，不得自行推算日期）："
            f"{describe_assessment(assessment)}"
        )
        fact_lines.append(
            "答复必须与上述判定一致：不得声称已关闭的窗口仍然开放，也不得建议客户按已超期的流程提交。"
        )
    elif state.get("order_context"):
        # The order facts come from the order system, not from the model. Passing them in
        # explicitly keeps "is this order customised" out of the model's imagination.
        fact_lines.append(
            f"已知订单事实（来自订单系统，不得改写或推测）：{state['order_context']}"
        )
    try:
        result = generate_answer_from_evidence(
            question,
            evidence=evidence,
            chat_model=create_siliconflow_chat_model(),
            supporting_facts="\n".join(fact_lines),
        )
    except Exception as exc:
        logger.exception("Policy answer generation failed")
        return {
            "answer": "回答服务暂时不可用，当前无法确认政策内容。",
            "citations": [],
            "citations_valid": False,
            "error": type(exc).__name__,
        }
    logger.info(
        "Policy answer constraints applied",
        extra={
            "event": "rag_answer_constraints",
            "matched_constraint_ids": result.constraint_ids,
            "enforced_constraint_ids": result.enforced_constraint_ids,
            "conflict_count": len(result.conflicts_detected),
        },
    )
    if "RAG_EXPECTED_SOURCE_MISSING" in result.enforced_constraint_ids:
        logger.info(
            "RAG abstained because the required policy source was not retrieved",
            extra={
                "event": "rag_relevance_abstention",
                "trace_id": state.get("trace_id"),
                "tenant_id": state.get("tenant_id"),
                "expected_source_ids": ["POL-06"],
                "retrieved_source_ids": [item.source_id for item in evidence],
            },
        )
        return {
            "answer": result.answer,
            "citations": [],
            "citations_valid": False,
            "evidence": [],
        }
    # The citation verdict has to be honest, but it must not throw away the arithmetic.
    # The notes below are computed, not claimed by the model, so they survive a failed
    # citation check: dropping them turned "you are past the 15-day window" into a
    # content-free "please verify manually".
    # Presence checks inside these functions look at the text that will actually be shown.
    # On the failure path the model's prose is discarded, so an answer that mentions the
    # window must not suppress the computed sentence — the reader would never see it.
    visible_after_fallback = ""
    deterministic_notes = [
        note
        for note in (
            describe_days_conflict(assessment),
            describe_status_conflict(assessment, visible_after_fallback),
            describe_window_gap(assessment, visible_after_fallback),
            describe_open_window(assessment, visible_after_fallback),
            describe_stated_bound(assessment, visible_after_fallback),
            describe_missing_order(assessment, visible_after_fallback),
            # The outcome boundary is a fact about how approvals work, not something the
            # model must remember: an unsafe-citation fallback that omits it leaves a
            # refund request with no statement that approval is not guaranteed.
            describe_outcome_boundary(assessment, question, visible_after_fallback),
        )
        if note
    ]
    if not result.citation_check_passed:
        fallback = "生成的回答未能通过来源编号检查，请结合下方检索证据人工核验。"
        return {
            "answer": "\n\n".join([*deterministic_notes, fallback])
            if deterministic_notes
            else fallback,
            "citations": result.citations,
            "citations_valid": False,
        }
    # A customer who says "signed for 10 days" and is told "33 days" needs to see the
    # disagreement, not just the verdict. The model had this fact and dropped it — same for
    # the closed 15-day window, which the answer skipped while still inviting a claim.
    notes = [
        describe_days_conflict(assessment),
        describe_status_conflict(assessment, result.answer),
        describe_window_gap(assessment, result.answer),
        describe_open_window(assessment, result.answer),
        describe_stated_bound(assessment, result.answer),
        describe_missing_order(assessment, result.answer),
        describe_channel_rebuttal(assessment, question, result.answer),
        describe_outcome_boundary(assessment, question, result.answer),
    ]
    notes = [note for note in notes if note]
    # Multi-turn: a sentence the customer read one message ago is not repeated. The
    # fallback path above keeps every note on purpose — there the model's prose is thrown
    # away, so a dropped note would leave that one message with no verdict at all.
    notes = _drop_notes_already_told(notes, _previous_assistant_answer(state))
    # This one is appended rather than prepended: it names a claim in the prose that the
    # facts do not support, so it has to be read after that claim, not before it.
    correction = describe_unverified_window_claim(assessment, result.answer)
    answer = "\n\n".join([*notes, result.answer, *([correction] if correction else [])])
    return {
        "answer": answer,
        "citations": result.citations,
        "citations_valid": True,
    }
