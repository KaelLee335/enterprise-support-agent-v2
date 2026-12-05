import logging
import hashlib
import hmac
import os
import time
import sqlite3
import json
import re
from contextlib import nullcontext
from uuid import uuid4
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy import text
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from support_agent.agent.graph import build_support_graph
from support_agent.agent.safety import assess_safety
from support_agent.auth import DemoIdentity, require_demo_identity
from support_agent.config import get_settings
from support_agent.db import (
    AftersaleIdempotencyConflict,
    create_agent_run,
    fetch_aftersale_request,
    fetch_agent_run,
    fetch_order,
    create_support_ticket as create_ticket_record,
    list_support_tickets,
    fetch_support_ticket,
    ticket_metrics,
    ticket_run_links,
    append_support_ticket_message,
    set_agent_support_ticket_status,
    update_support_ticket_status,
    bind_support_ticket_thread,
    append_agent_ticket_message,
    list_orders_for_identity,
    dashboard_for_identity,
    list_agent_runs,
    list_approval_history,
    fetch_tenant_user,
    list_tenant_users,
    find_customer_user,
    find_tenant_approver,
    create_approval_task,
    fetch_approval_task_for_identity,
    list_assigned_approval_tasks,
    decide_approval_task,
    begin_approval_resume,
    finish_approval_resume,
    recover_approval_resume_completion,
    list_approval_task_events,
    assign_approval_task,
    set_tenant_user_role,
    set_service_customer_grant,
    fetch_webhook_event,
    initialize_database,
    reserve_aftersale_request,
    update_agent_run,
    update_agent_run_system,
    update_aftersale_request,
    process_mockshop_webhook,
    WebhookEventConflict,
)
from support_agent.integrations.errors import IntegrationError, IntegrationNotFound
from support_agent.integrations.factory import create_mock_shop_adapter
from support_agent.integrations.mock_shop import MockShopAdapter
from support_agent.integrations.models import AftersaleEligibility, LogisticsInfo, PlatformOrder
from support_agent.integrations.mock_shop import normalize_order_status
from support_agent.integrations.webhooks import MockShopWebhookEvent, normalized_order_status
from support_agent.integrations.permissions import (
    apply_webhook_order_state,
    get_authorized_platform_order,
    stores_for_tenant,
    tenant_for_store,
)
from support_agent.schemas import (
    ApprovalDecision,
    ApprovalAssignmentRequest,
    TenantUserRoleRequest,
    ApprovalResponse,
    AftersaleCreateRequest,
    DemoAftersaleResponse,
    WebhookReceiptResponse,
    AgentRunResponse,
    ChatRequest,
    ChatResponse,
    OrderResponse,
    TicketCreateRequest,
    TicketMessageRequest,
    TicketStatusRequest,
    TicketResponse,
    TicketMetricsResponse,
    TicketRunsResponse,
)
from support_agent.observability import (
    begin_agent_event_capture, finish_agent_event_capture, configure_logging,
    redact_user_input, trace_id_var,
)
from support_agent.langfuse_observability import langfuse_status, safe_score, request_observation
from support_agent.schemas import AgentFeedback

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)
CHAT_ORDER_ID_PATTERN = re.compile(r"(?<![A-Z0-9-])(?:DEMO202611\d{4}|\d{4})(?![A-Z0-9-])")


def _question_with_clarification_context(previous_values: dict[str, Any], question: str) -> str:
    prior_question = str(previous_values.get("question") or "")
    if not prior_question:
        return question
    new_topic_markers = ("另外", "换个问题", "再问一下", "顺便", "还有一个问题", "另一个问题")
    if any(marker in question for marker in new_topic_markers):
        return question

    if previous_values.get("intent") == "clarify" and not CHAT_ORDER_ID_PATTERN.search(prior_question.upper()):
        if CHAT_ORDER_ID_PATTERN.search(question.upper()):
            return f"{prior_question} {question}".strip()

    conversation = previous_values.get("conversation") or []
    last_assistant = next((item for item in reversed(conversation) if item.get("role") == "assistant"), None)
    last_answer = str((last_assistant or {}).get("data", {}).get("answer") or "")
    if "麻烦补充一下" in last_answer and len(question) <= 120:
        return f"{prior_question} {question}".strip()
    return question
def _resolve_seed_path() -> Path:
    """seed 文件路径解析：源码布局、site-packages 安装、容器内三种场景都要能找到。

    - 源码布局：src/support_agent/main.py → parents[2] = 项目根/data/seed
    - pip 安装后：site-packages 下 parents[2] 不含 data，回退到 CWD/data/seed
      （容器 WORKDIR=/app，Dockerfile 已 COPY data/seed → /app/data/seed）
    - SEED_PATH 环境变量可显式覆盖，优先级最高
    """
    candidates = []
    env_seed = os.environ.get("SEED_PATH")
    if env_seed:
        candidates.append(Path(env_seed))
    candidates.append(Path(__file__).resolve().parents[2] / "data" / "seed" / "v1_orders.json")
    candidates.append(Path.cwd() / "data" / "seed" / "v1_orders.json")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"seed 文件未找到，尝试过：{[str(c) for c in candidates]}"
    )


SEED_PATH = _resolve_seed_path()


def _open_checkpoint_connection(path: Path) -> sqlite3.Connection:
    """Open a checkpoint DB only after a read-only integrity preflight.

    Corrupt checkpoint state may contain pending approvals. Fail startup without
    replacing or mutating that file so an operator can preserve and inspect it.
    """
    connection = sqlite3.connect(path, check_same_thread=False)
    try:
        result = connection.execute("PRAGMA quick_check").fetchone()
    except sqlite3.DatabaseError as exc:
        connection.close()
        raise RuntimeError(
            "Checkpoint database is corrupt or unreadable; the file was preserved."
        ) from exc
    if result is None or result[0] != "ok":
        connection.close()
        raise RuntimeError(
            "Checkpoint database failed its integrity check; the file was preserved."
        )
    return connection


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.settings = settings
    if settings.v25_order_storage_backend == "postgres":
        from support_agent.persistence.database import (
            dispose_database_engine,
            get_session_factory,
        )

        try:
            sessions = get_session_factory(settings)
            with sessions() as session:
                session.execute(text("SELECT 1"))
                try:
                    revision = session.execute(
                        text("SELECT version_num FROM alembic_version")
                    ).scalar_one_or_none()
                except Exception as exc:
                    raise RuntimeError(
                        "V2.5 PostgreSQL schema is missing; run `alembic upgrade head` first"
                    ) from exc
                if revision is None:
                    raise RuntimeError(
                        "V2.5 PostgreSQL has no Alembic revision; run `alembic upgrade head` first"
                    )
            application.state.v25_order_storage = "postgres"
        except Exception:
            dispose_database_engine(settings)
            raise
    else:
        application.state.v25_order_storage = "sqlite"
    settings.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    connection = _open_checkpoint_connection(settings.checkpoint_path)
    try:
        initialize_database(settings.database_path, SEED_PATH)
        checkpointer = SqliteSaver(connection)
        application.state.support_graph = build_support_graph(checkpointer)
        yield
    finally:
        connection.close()
        if settings.v25_order_storage_backend == "postgres":
            from support_agent.persistence.database import dispose_database_engine

            dispose_database_engine(settings)


app = FastAPI(
    title="Enterprise Support Agent V2",
    version="0.1.0",
    description="Local demo API for tenant-scoped, read-only order lookup.",
    lifespan=lifespan,
)


@app.middleware("http")
async def trace_requests(request: Request, call_next):
    trace_id = uuid4().hex
    token = trace_id_var.set(trace_id)
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Trace-ID"] = trace_id
        return response
    finally:
        logger.info(
            "HTTP request completed",
            extra={
                "event": "http_request", "trace_id": trace_id, "path": request.url.path,
                "status_code": status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        trace_id_var.reset(token)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/dashboard")
def get_dashboard(identity: DemoIdentity = Depends(require_demo_identity)) -> dict:
    return dashboard_for_identity(settings.database_path, identity)


@app.get("/orders")
def list_my_orders(
    q: str = "", status: str = "", limit: int = 100,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> list[dict]:
    return list_orders_for_identity(
        settings.database_path, identity, search=q, status=status, limit=limit
    )


@app.get("/tickets", response_model=list[TicketResponse])
def list_my_tickets(
    status: str | None = None,
    limit: int = 50,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> list[dict]:
    try:
        return list_support_tickets(settings.database_path, identity, status=status, limit=limit)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.post("/tickets", response_model=TicketResponse, status_code=201)
def create_ticket(
    body: TicketCreateRequest,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    try:
        ticket = create_ticket_record(
            settings.database_path,
            identity,
            subject=body.subject,
            customer_id=body.customer_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {**ticket, "messages": []}


@app.get("/tickets/metrics", response_model=TicketMetricsResponse)
def ticket_operation_metrics(
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    """Ticket operations metrics, computed over exactly the tickets this identity can see.

    Declared before ``/tickets/{ticket_id}`` on purpose: otherwise FastAPI would match
    ``metrics`` as a ticket id and every call would 404.
    """
    try:
        return ticket_metrics(settings.database_path, identity)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.get("/tickets/{ticket_id}", response_model=TicketResponse)
def get_ticket(
    ticket_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    ticket = fetch_support_ticket(settings.database_path, ticket_id, identity)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


@app.get("/tickets/{ticket_id}/runs", response_model=TicketRunsResponse)
def ticket_agent_runs(
    ticket_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    """Resolve the ``run_id`` on each ticket message against ``agent_runs``.

    A ``run_id`` is a correlation claim, not proof: this endpoint says whether it points
    at a row in this tenant (``resolvable``) and whether *this* caller may open that run
    (``openable``). Those differ for a service agent reading a customer's ticket.
    """
    resolved = ticket_run_links(settings.database_path, ticket_id, identity)
    if resolved is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return resolved


@app.post("/tickets/{ticket_id}/messages", response_model=TicketResponse)
def add_ticket_message(
    ticket_id: str,
    body: TicketMessageRequest,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    ticket = fetch_support_ticket(settings.database_path, ticket_id, identity)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if identity.role not in {"customer", "service"}:
        raise HTTPException(status_code=403, detail="Customer or service role required")
    if not append_support_ticket_message(
        settings.database_path, ticket_id, identity, content=body.content
    ):
        raise HTTPException(status_code=409, detail="Ticket does not accept messages in its current state")
    return fetch_support_ticket(settings.database_path, ticket_id, identity)


@app.patch("/tickets/{ticket_id}/status", response_model=TicketResponse)
def change_ticket_status(
    ticket_id: str,
    body: TicketStatusRequest,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    ticket = fetch_support_ticket(settings.database_path, ticket_id, identity)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if identity.role != "service":
        raise HTTPException(status_code=403, detail="Service role required")
    if not update_support_ticket_status(
        settings.database_path, ticket_id, identity, body.status
    ):
        raise HTTPException(status_code=409, detail="Invalid Ticket status transition")
    return fetch_support_ticket(settings.database_path, ticket_id, identity)


@app.get("/agent-runs")
def list_my_agent_runs(
    limit: int = 50, identity: DemoIdentity = Depends(require_demo_identity),
) -> list[dict]:
    return list_agent_runs(settings.database_path, identity, limit=limit)


@app.get("/langfuse/status")
def get_langfuse_status(identity: DemoIdentity = Depends(require_demo_identity)) -> dict:
    return langfuse_status(settings)


@app.get("/knowledge/policies")
def list_policy_documents(identity: DemoIdentity = Depends(require_demo_identity)) -> list[dict]:
    policy_dir = Path(__file__).resolve().parents[2] / "data" / "policies"
    documents = []
    for path in sorted(policy_dir.glob("*.md")) if policy_dir.is_dir() else []:
        content = path.read_text(encoding="utf-8")
        documents.append({
            "document_id": path.stem,
            "title": next((line.lstrip("# ").strip() for line in content.splitlines() if line.startswith("#")), path.stem),
            "content": content,
            "source": "data/policies",
            "mode": "read_only",
        })
    return documents


@app.post("/knowledge/search")
def search_policy_knowledge(
    body: ChatRequest, identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    from support_agent.rag.retrieval import open_configured_policy_store, retrieve_policies

    store = open_configured_policy_store(settings=settings)
    try:
        results = retrieve_policies(
            body.question, store=store, top_k=settings.rag_top_k, tenant_id=identity.tenant_id
        )
    finally:
        store = None
    return {
        "query": redact_user_input(body.question),
        "top_k": settings.rag_top_k,
        "results": [item.__dict__ for item in results],
    }


@app.get("/evaluation/catalog")
def get_evaluation_catalog(identity: DemoIdentity = Depends(require_demo_identity)) -> dict:
    root = Path(__file__).resolve().parents[2] / "data" / "evaluation"
    entries = []
    for path in sorted(root.rglob("*")) if root.is_dir() else []:
        if not path.is_file() or path.suffix.lower() not in {".json", ".md"}:
            continue
        relative = path.relative_to(root).as_posix()
        item = {"artifact": relative, "kind": "report" if path.suffix == ".md" or "report" in path.name else "dataset_or_result", "bytes": path.stat().st_size}
        if path.suffix.lower() == ".json":
            try:
                import json
                value = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(value, list):
                    item["records"] = len(value)
                elif isinstance(value, dict):
                    for key in ("dataset_id", "source_dataset", "evaluated_at", "top_k", "total_cases", "scored_cases", "embedding_model", "chat_model"):
                        if key in value:
                            item[key] = value[key]
                    cases = value.get("cases") or value.get("results") or value.get("items")
                    if isinstance(cases, list):
                        item["records"] = len(cases)
                    summary = value.get("summary")
                    if isinstance(summary, dict):
                        item["metrics"] = {
                            key: summary[key] for key in ("scored_cases", "hit_at_k", "mean_recall_at_k", "all_expected_found_rate")
                            if key in summary
                        }
            except (OSError, ValueError):
                item["readable"] = False
        elif path.suffix.lower() == ".md" and "report" in path.name:
            import re
            lines = path.read_text(encoding="utf-8").splitlines()
            item["reported_metrics"] = [line.lstrip("- ") for line in lines if re.search(r"Hit@\d|Recall@\d|准确率|通过率", line, re.IGNORECASE)][:10]
        entries.append(item)
    return {"artifacts": entries, "execution_enabled": False, "history_source": "saved_project_artifacts", "note": "开发集、观察到的 OOS 回归集和报告保持分开；当前不提供在线执行或历史运行库。"}


@app.get("/evaluation/public-rag")
def get_public_rag_evaluation(identity: DemoIdentity = Depends(require_demo_identity)) -> dict:
    """Serve the fixed, approved local public-corpus retrieval report for the demo UI."""
    report_path = (
        Path(__file__).resolve().parents[2]
        / "reports" / "phase3" / "phase3_9_public_rag_evaluation.json"
    )
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Approved public RAG evaluation is unavailable") from exc
    return {
        "benchmark_status": report.get("benchmark_status"),
        "model": report.get("model"),
        "model_runtime": report.get("model_runtime"),
        "top_k": report.get("top_k"),
        "case_count": report.get("case_count"),
        "labeled_case_count": report.get("labeled_case_count"),
        "no_answer_case_count": report.get("no_answer_case_count"),
        "hit_at_k": report.get("hit_at_k"),
        "macro_recall_at_k": report.get("macro_recall_at_k"),
        "mrr": report.get("mrr"),
        "ndcg_at_k": report.get("ndcg_at_k"),
        "context_precision_at_k": report.get("approved_observed_case_set_metrics", {}).get("context_precision_at_k"),
        "context_recall_at_k": report.get("approved_observed_case_set_metrics", {}).get("context_recall_at_k"),
        "latency_mean_ms": report.get("latency_mean_ms"),
        "latency_p50_ms": report.get("latency_p50_ms"),
        "latency_p95_ms": report.get("latency_p95_ms"),
        "cross_platform_leakage_count": report.get("cross_platform_leakage_count"),
        "provider_api_calls": report.get("provider_api_calls"),
        "limitations": report.get("limits", []),
        "cases": [
            {
                key: row.get(key)
                for key in (
                    "case_id", "category", "query", "expected_answerability",
                    "expected_documents", "retrieved_documents", "hit_at_k",
                    "recall_at_k", "context_precision_at_k", "latency_ms",
                )
            }
            for row in report.get("cases", [])
        ],
        "read_only": True,
    }


@app.get("/evaluation/artifacts/{artifact_path:path}")
def get_evaluation_artifact(
    artifact_path: str, identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    root = (Path(__file__).resolve().parents[2] / "data" / "evaluation").resolve()
    target = (root / artifact_path).resolve()
    if not target.is_relative_to(root) or not target.is_file() or target.suffix.lower() not in {".json", ".md"}:
        raise HTTPException(status_code=404, detail="Evaluation artifact not found")
    if target.suffix.lower() == ".md":
        return {"artifact": target.relative_to(root).as_posix(), "content": target.read_text(encoding="utf-8")}
    try:
        return {"artifact": target.relative_to(root).as_posix(), "content": json.loads(target.read_text(encoding="utf-8"))}
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Evaluation artifact cannot be read") from exc


@app.get("/approvals/history")
def get_my_approval_history(identity: DemoIdentity = Depends(require_demo_identity)) -> list[dict]:
    if identity.role != "approver":
        raise HTTPException(status_code=403, detail="Approver role required")
    return list_approval_history(settings.database_path, identity)


def _new_mock_shop_adapter() -> MockShopAdapter:
    return create_mock_shop_adapter(settings)


def _load_authorized_platform_order(adapter: MockShopAdapter, order_id: str, identity: DemoIdentity):
    try:
        order = get_authorized_platform_order(
            adapter, order_id, identity, settings.database_path
        )
    except IntegrationNotFound as exc:
        raise HTTPException(status_code=404, detail="Order not found for this identity") from exc
    except IntegrationError as exc:
        logger.warning(
            "Mock platform order lookup failed",
            extra={"event": "platform_call_failed", "trace_id": trace_id_var.get(),
                   "tenant_id": identity.tenant_id, "platform": adapter.platform_name,
                   "error_code": exc.code},
        )
        raise HTTPException(status_code=503, detail="Demo commerce service is temporarily unavailable") from exc
    return apply_webhook_order_state(order, settings.database_path)


@app.get("/ecommerce/orders/{order_id}", response_model=PlatformOrder)
def get_ecommerce_order(
    order_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> PlatformOrder:
    adapter = _new_mock_shop_adapter()
    try:
        order = _load_authorized_platform_order(adapter, order_id, identity)
        return order
    finally:
        adapter.close()


@app.get("/ecommerce/orders/{order_id}/logistics", response_model=LogisticsInfo)
def get_ecommerce_logistics(
    order_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> LogisticsInfo:
    adapter = _new_mock_shop_adapter()
    try:
        _load_authorized_platform_order(adapter, order_id, identity)
        try:
            return adapter.get_logistics(order_id)
        except IntegrationNotFound as exc:
            raise HTTPException(status_code=404, detail="Logistics not found") from exc
        except IntegrationError as exc:
            logger.warning(
                "Mock platform logistics lookup failed",
                extra={"event": "platform_call_failed", "trace_id": trace_id_var.get(),
                       "tenant_id": identity.tenant_id, "platform": adapter.platform_name,
                       "error_code": exc.code},
            )
            raise HTTPException(status_code=503, detail="Demo commerce service is temporarily unavailable") from exc
    finally:
        adapter.close()


@app.get("/ecommerce/orders/{order_id}/aftersale-eligibility", response_model=AftersaleEligibility)
def get_ecommerce_aftersale_eligibility(
    order_id: str,
    reason: str = "售后咨询（演示）",
    identity: DemoIdentity = Depends(require_demo_identity),
) -> AftersaleEligibility:
    adapter = _new_mock_shop_adapter()
    try:
        _load_authorized_platform_order(adapter, order_id, identity)
        try:
            return adapter.check_aftersale_eligibility(order_id, reason)
        except IntegrationNotFound as exc:
            raise HTTPException(status_code=404, detail="Order not found for this identity") from exc
        except IntegrationError as exc:
            logger.warning(
                "Mock platform aftersale check failed",
                extra={"event": "platform_call_failed", "trace_id": trace_id_var.get(),
                       "tenant_id": identity.tenant_id, "platform": adapter.platform_name,
                       "error_code": exc.code},
            )
            raise HTTPException(status_code=503, detail="Demo commerce service is temporarily unavailable") from exc
    finally:
        adapter.close()


@app.post("/ecommerce/orders/{order_id}/aftersales", response_model=DemoAftersaleResponse)
def create_ecommerce_aftersale(
    order_id: str,
    body: AftersaleCreateRequest,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> DemoAftersaleResponse:
    if identity.role not in {"customer", "service", "requester"}:
        raise HTTPException(status_code=403, detail="Customer or authorized service role required")
    if not body.confirmed:
        raise HTTPException(status_code=409, detail="Explicit demo confirmation is required before submitting")

    adapter = _new_mock_shop_adapter()
    try:
        order = _load_authorized_platform_order(adapter, order_id, identity)
        scoped_key = hashlib.sha256(
            f"{identity.tenant_id}:{body.idempotency_key}".encode("utf-8")
        ).hexdigest()
        try:
            customer_id = (
                order.customer_id if isinstance(order, PlatformOrder)
                else order.get("owner_customer_id") or identity.customer_id
            )
            requester_id = find_customer_user(
                settings.database_path, identity.tenant_id, customer_id
            ) or identity.user_id
            record, created_now = reserve_aftersale_request(
                settings.database_path,
                request_id=uuid4().hex,
                tenant_id=identity.tenant_id,
                user_id=requester_id,
                actor_id=identity.user_id,
                customer_id=customer_id,
                order_id=order_id,
                platform=adapter.platform_name,
                reason=body.reason,
                idempotency_key=body.idempotency_key,
            )
        except AftersaleIdempotencyConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if not created_now:
            if record["status"] == "pending_demo":
                return DemoAftersaleResponse(
                    request_id=record["request_id"],
                    aftersale_id=record["platform_aftersale_id"], order_id=order_id,
                    status="pending_demo",
                    message="已返回同一幂等键对应的演示申请；未执行退款或退货。",
                )
            if record["status"] == "submitting":
                raise HTTPException(status_code=409, detail="A request with this idempotency key is in progress")
            update_aftersale_request(
                settings.database_path, record["request_id"], identity,
                status="submitting",
            )
        try:
            eligibility = adapter.check_aftersale_eligibility(order_id, body.reason)
        except IntegrationError as exc:
            update_aftersale_request(
                settings.database_path, record["request_id"], identity,
                status="failed",
            )
            raise HTTPException(status_code=503, detail="Demo commerce service is temporarily unavailable") from exc
        if not eligibility.eligible:
            update_aftersale_request(
                settings.database_path, record["request_id"], identity,
                status="failed",
            )
            raise HTTPException(status_code=409, detail=eligibility.explanation)
        try:
            application = adapter.create_aftersale(order_id, body.reason, scoped_key)
        except IntegrationError as exc:
            update_aftersale_request(
                settings.database_path, record["request_id"], identity.tenant_id,
                status="failed",
            )
            logger.warning(
                "Mock platform aftersale submission failed",
                extra={"event": "platform_call_failed", "trace_id": trace_id_var.get(),
                       "tenant_id": identity.tenant_id, "user_id": identity.user_id,
                       "order_id": order_id, "platform": adapter.platform_name,
                       "error_code": exc.code},
            )
            raise HTTPException(status_code=503, detail="Demo aftersale submission failed") from exc
        update_aftersale_request(
            settings.database_path, record["request_id"], identity,
            status="pending_demo", platform_aftersale_id=application.aftersale_id,
        )
        logger.info(
            "Demo aftersale request created",
            extra={"event": "demo_aftersale_created", "trace_id": trace_id_var.get(),
                   "tenant_id": identity.tenant_id, "user_id": identity.user_id,
                   "order_id": order.order_id, "platform": adapter.platform_name,
                   "request_id": record["request_id"], "status": "pending_demo"},
        )
        return DemoAftersaleResponse(
            request_id=record["request_id"], aftersale_id=application.aftersale_id,
            order_id=order_id, status="pending_demo",
            message="已创建 MockShop 演示售后申请，状态为待处理；这不代表已审批、退货或退款。",
        )
    finally:
        adapter.close()


@app.get("/ecommerce/aftersales/{request_id}", response_model=DemoAftersaleResponse)
def get_ecommerce_aftersale(
    request_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> DemoAftersaleResponse:
    record = fetch_aftersale_request(settings.database_path, request_id, identity)
    if record is None:
        raise HTTPException(status_code=404, detail="Aftersale request not found")
    return DemoAftersaleResponse(
        request_id=record["request_id"], aftersale_id=record["platform_aftersale_id"],
        order_id=record["order_id"], status=record["status"],
        message="本地 Demo 申请状态；不代表平台已执行退款或退货。",
    )


@app.post("/webhooks/mock-shop", response_model=WebhookReceiptResponse)
async def receive_mockshop_webhook(
    request: Request,
    signature: str | None = Header(default=None, alias="X-MockShop-Signature"),
) -> WebhookReceiptResponse:
    # Header is read explicitly from the request; only the signature and raw body
    # participate in authentication. The event cannot choose its tenant.
    raw_body = await request.body()
    provided_signature = signature or ""
    if len(raw_body) > 32_768:
        raise HTTPException(status_code=413, detail="Webhook payload too large")
    expected_signature = "sha256=" + hmac.new(
        settings.mock_shop_webhook_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(provided_signature, expected_signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    try:
        event = MockShopWebhookEvent.model_validate_json(raw_body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid MockShop webhook event") from exc
    tenant_id = tenant_for_store(event.shop_id)
    if tenant_id is None:
        raise HTTPException(status_code=404, detail="Unknown demo store")
    try:
        order_status = normalized_order_status(event)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Unsupported MockShop event state") from exc
    try:
        state, created = process_mockshop_webhook(
            settings.database_path,
            event_id=event.event_id,
            event_type=event.event_type,
            tenant_id=tenant_id,
            store_id=event.shop_id,
            order_id=event.order_id,
            customer_id=event.customer_id,
            platform_status=event.platform_status,
            occurred_at=event.occurred_at.isoformat(),
            payload_sha256=hashlib.sha256(raw_body).hexdigest(),
        )
    except WebhookEventConflict as exc:
        raise HTTPException(status_code=409, detail="Webhook event id conflicts with a prior payload") from exc
    logger.info(
        "MockShop webhook processed",
        extra={"event": "mockshop_webhook", "trace_id": trace_id_var.get(),
               "tenant_id": tenant_id, "store_id": event.shop_id,
               "order_id": event.order_id, "event_id": event.event_id,
               "event_type": event.event_type, "duplicate": not created,
               "order_status": normalize_order_status(state["platform_status"])},
    )
    return WebhookReceiptResponse(
        event_id=event.event_id, event_type=event.event_type,
        order_id=event.order_id,
        order_status=normalize_order_status(state["platform_status"]),
        duplicate=not created,
    )


@app.get("/webhooks/mock-shop/events/{event_id}")
def get_mockshop_webhook_event(
    event_id: str,
    store_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    if store_id not in stores_for_tenant(identity.tenant_id):
        raise HTTPException(status_code=404, detail="Webhook event not found")
    event = fetch_webhook_event(
        settings.database_path, event_id, identity.tenant_id, store_id
    )
    if event is None:
        raise HTTPException(status_code=404, detail="Webhook event not found")
    return {
        "event_id": event["event_id"], "event_type": event["event_type"],
        "order_id": event["order_id"], "status": event["status"],
        "received_at": event["received_at"], "demo_only": True,
    }


@app.post("/chat", response_model=ChatResponse)
def chat(
    chat_request: ChatRequest,
    request: Request,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> ChatResponse:
    trace_id = trace_id_var.get() or uuid4().hex
    ticket: dict[str, Any] | None = None
    ticket_continuation = False
    if chat_request.ticket_id:
        ticket = fetch_support_ticket(settings.database_path, chat_request.ticket_id, identity)
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")
        if identity.role not in {"customer", "service"}:
            raise HTTPException(status_code=403, detail="Customer or service role required")
        if ticket["status"] in {"resolved", "closed"}:
            raise HTTPException(status_code=409, detail="Ticket is closed")
        ticket_continuation = bool(ticket.get("thread_id"))
        if ticket_continuation:
            if chat_request.thread_id and chat_request.thread_id != ticket["thread_id"]:
                raise HTTPException(status_code=404, detail="Ticket conversation not found")
            thread_id = str(ticket["thread_id"])
        else:
            if chat_request.thread_id:
                raise HTTPException(status_code=409, detail="A new Ticket cannot attach to an existing conversation")
            thread_id = uuid4().hex
            if not bind_support_ticket_thread(settings.database_path, chat_request.ticket_id, identity, thread_id):
                raise HTTPException(status_code=409, detail="Ticket conversation was concurrently initialized")
            ticket["thread_id"] = thread_id
    else:
        thread_id = chat_request.thread_id or uuid4().hex
        ticket_continuation = bool(chat_request.thread_id)
    graph = request.app.state.support_graph
    config = {"configurable": {"thread_id": thread_id}}
    previous_values: dict[str, Any] = {}
    if ticket_continuation:
        snapshot = graph.get_state(config)
        previous_values = dict(snapshot.values or {})
        if not previous_values and ticket:
            # A Ticket can survive a process interruption before the first graph
            # checkpoint. Reuse its bound ID to initialize the missing checkpoint.
            ticket_continuation = False
        if ticket_continuation and (
            not previous_values
            or previous_values.get("tenant_id") != identity.tenant_id
            or (ticket and previous_values.get("ticket_id") != chat_request.ticket_id)
            or (not ticket and previous_values.get("user_id") != identity.user_id)
        ):
            raise HTTPException(status_code=404, detail="Conversation not found")
        if previous_values.get("approval_status") == "pending":
            raise HTTPException(status_code=409, detail="This conversation is waiting for an approval decision")

    question_for_turn = _question_with_clarification_context(previous_values, chat_request.question)
    history = list(previous_values.get("conversation") or [])[-40:]
    history.append({"role": "user", "text": chat_request.question})

    run_id = uuid4().hex
    create_agent_run(
        settings.database_path, run_id, trace_id, identity.user_id, identity.tenant_id
    )
    if ticket and not append_support_ticket_message(
        settings.database_path, chat_request.ticket_id, identity,
        content=chat_request.question, run_id=run_id,
    ):
        update_agent_run(
            settings.database_path, run_id, identity, status="failed",
            error_type="ticket_message_rejected",
        )
        raise HTTPException(status_code=409, detail="Ticket does not accept messages in its current state")
    logger.info(
        "Agent run started",
        extra={
            "event": "agent_start", "trace_id": trace_id,
            "tenant_id": identity.tenant_id,
            "user_id": identity.user_id,
            "user_role": identity.role,
            "question_preview": redact_user_input(chat_request.question),
        },
    )
    event_token = begin_agent_event_capture()
    user_scope = hashlib.sha256(
        f"{identity.tenant_id}:{identity.user_id}".encode("utf-8")
    ).hexdigest()[:24]
    try:
        with request_observation(
            settings, trace_id=trace_id, thread_id=thread_id,
            run_id=run_id, user_scope=user_scope,
        ) as (observation, callbacks):
            if callbacks:
                config["callbacks"] = callbacks
                config["metadata"] = {"langfuse_user_id": user_scope, "langfuse_session_id": thread_id}
            state = graph.invoke({
                "question": question_for_turn,
                "tenant_id": identity.tenant_id,
                "user_id": identity.user_id,
                "user_role": identity.role,
                "customer_id": ticket["customer_id"] if ticket else identity.customer_id,
                "database_path": str(settings.database_path),
                "thread_id": thread_id,
                "ticket_id": chat_request.ticket_id,
                "run_id": run_id,
                "trace_id": trace_id,
                "conversation": history,
                # Plan-only turns stop before the approval interrupt (see ChatRequest.dry_run).
                "dry_run": bool(chat_request.dry_run),
                # Clear fields from a previous turn before evaluating this one.
                "intent": "",
                "order_id": None,
                "clarify_reason": None,
                "refusal_reason": None,
                "order": None,
                "shipment": None,
                "platform_order": None,
                "platform_logistics": None,
                "aftersale_eligibility": None,
                "aftersale_assessment": None,
                "evidence": [],
                "answer": "",
                "citations": [],
                "citations_valid": False,
                "error": None,
                "approval_ready": False,
                "approval_status": None,
                "pending_action": None,
            }, config=config)
            if observation is not None:
                observation.update(output={"intent": state.get("intent"), "status": state.get("approval_status", "completed")})
    except Exception as exc:
        finish_agent_event_capture(event_token)
        update_agent_run(
            settings.database_path,
            run_id,
            identity,
            status="failed",
            error_type=type(exc).__name__,
        )
        logger.exception("Agent run failed")
        raise
    events = finish_agent_event_capture(event_token)
    approval_status = state.get("approval_status")
    action_id: str | None = None
    if approval_status == "pending":
        order_id = str((state.get("pending_action") or {}).get("order_id") or "")
        scoped_order = fetch_order(settings.database_path, order_id, identity)
        approver_id = find_tenant_approver(settings.database_path, identity.tenant_id)
        if scoped_order is None or approver_id is None:
            state["approval_status"] = "assignment_unavailable"
            state["answer"] = "当前请求无法安全创建审批任务，请联系本租户管理员；未执行退款。"
            state["pending_action"] = None
            approval_status = state["approval_status"]
        else:
            customer_id = scoped_order.get("owner_customer_id") or identity.customer_id
            requester_id = find_customer_user(
                settings.database_path, identity.tenant_id, customer_id
            ) or identity.user_id
            try:
                task = create_approval_task(
                    settings.database_path, task_id=uuid4().hex,
                    tenant_id=identity.tenant_id, order_id=order_id,
                    customer_id=customer_id, requester_id=requester_id,
                    actor_id=identity.user_id, approver_id=approver_id,
                    thread_id=thread_id,
                )
                action_id = str(task["task_id"])
                state["pending_action"] = {
                    **(state.get("pending_action") or {}),
                    "action_id": action_id,
                }
            except PermissionError:
                state["approval_status"] = "assignment_unavailable"
                state["answer"] = "当前请求无法安全创建审批任务；未执行退款。"
                state["pending_action"] = None
                approval_status = state["approval_status"]
    run_status = (
        "pending" if approval_status == "pending"
        else "failed" if state.get("error")
        else "completed"
    )
    update_agent_run(
        settings.database_path,
        run_id,
        identity,
        status=run_status,
        intent=state.get("intent"),
        error_type=state.get("error"),
    )
    if ticket:
        if approval_status == "pending":
            set_agent_support_ticket_status(
                settings.database_path, chat_request.ticket_id, identity.tenant_id,
                thread_id, "waiting_approval",
            )
    response = ChatResponse(
        answer=state.get("answer", "暂时无法处理该请求。"),
        intent=state.get("intent", "unknown"),
        order=state.get("order"),
        shipment=state.get("shipment"),
        platform_order=state.get("platform_order"),
        platform_logistics=state.get("platform_logistics"),
        aftersale_eligibility=state.get("aftersale_eligibility"),
        aftersale_assessment=state.get("aftersale_assessment"),
        safety=assess_safety(
            state,
            order=state.get("order"),
            shipment=state.get("shipment"),
            platform_order=state.get("platform_order"),
            platform_logistics=state.get("platform_logistics"),
            pending_action=state.get("pending_action"),
            assessment=state.get("aftersale_assessment"),
        ),
        evidence=state.get("evidence", []),
        citations=state.get("citations", []),
        citations_valid=state.get("citations_valid"),
        error=state.get("error"),
        thread_id=thread_id,
        ticket_id=chat_request.ticket_id,
        run_id=run_id,
        trace_id=trace_id,
        action_id=action_id,
        approval_status=state.get("approval_status"),
        pending_action=state.get("pending_action"),
        events=events,
    )
    history.append({"role": "assistant", "data": response.model_dump(mode="json")})
    if ticket:
        append_agent_ticket_message(
            settings.database_path, chat_request.ticket_id, identity.tenant_id,
            content=response.answer, thread_id=thread_id, run_id=run_id,
        )
    try:
        graph.update_state(config, {"conversation": history[-40:]})
    except Exception:
        logger.exception("Could not persist chat transcript", extra={"event": "chat_transcript_persist_failed", "trace_id": trace_id})
    return response


@app.get("/chat/{thread_id}")
def get_chat_conversation(
    thread_id: str, request: Request,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict:
    if not re.fullmatch(r"[a-f0-9]{32}", thread_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    graph = request.app.state.support_graph
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    values = snapshot.values or {}
    ticket_id = values.get("ticket_id")
    ticket_access = False
    if ticket_id and values.get("tenant_id") == identity.tenant_id:
        ticket = fetch_support_ticket(settings.database_path, str(ticket_id), identity)
        ticket_access = bool(ticket and ticket.get("thread_id") == thread_id)
    same_user = values.get("user_id") == identity.user_id
    if values.get("tenant_id") != identity.tenant_id or not (same_user or ticket_access):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {
        "thread_id": thread_id,
        "conversation": values.get("conversation", []),
        "approval_status": values.get("approval_status"),
    }


def _approval_snapshot(thread_id: str, tenant_id: str):
    graph = app.state.support_graph
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = graph.get_state(config)
    if not snapshot.values or snapshot.values.get("tenant_id") != tenant_id:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return graph, config, snapshot


@app.get("/approvals/{thread_id}", response_model=ApprovalResponse)
def get_approval(
    thread_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> ApprovalResponse:
    task = fetch_approval_task_for_identity(settings.database_path, thread_id, identity)
    if task is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    _, _, snapshot = _approval_snapshot(thread_id, identity.tenant_id)
    values = snapshot.values
    if (values.get("order_id") != task["order_id"]
            or values.get("tenant_id") != task["tenant_id"]
            or values.get("user_id") != task["actor_id"]):
        raise HTTPException(status_code=404, detail="Approval request not found")
    return ApprovalResponse(
        thread_id=thread_id,
        approval_status=values.get("approval_status", "not_pending"),
        answer=values.get("answer", ""),
        requester_id=task.get("requester_id"), actor_id=task.get("actor_id"),
        approver_id=task.get("approver_id"),
        action_id=str(task["task_id"]),
        run_id=values.get("run_id"),
        trace_id=values.get("trace_id"),
        resume_status=task.get("resume_status", "not_started"),
        pending_action=values.get("pending_action"),
        error=values.get("error"),
        question=values.get("question"),
        order=values.get("order"),
        evidence=values.get("evidence", []),
        citations=values.get("citations", []),
    )


@app.get("/approvals/{thread_id}/events")
def get_approval_events(
    thread_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> list[dict]:
    if identity.role != "approver":
        raise HTTPException(status_code=403, detail="Approver role required")
    events = list_approval_task_events(settings.database_path, thread_id, identity)
    if events is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return events


@app.get("/approvals")
def list_my_approval_tasks(
    identity: DemoIdentity = Depends(require_demo_identity),
) -> list[dict]:
    if identity.role != "approver":
        raise HTTPException(status_code=403, detail="Approver role required")
    return list_assigned_approval_tasks(settings.database_path, identity)


def _reopen_ticket_after_approval(values: dict[str, Any], tenant_id: str) -> None:
    ticket_id = values.get("ticket_id")
    thread_id = values.get("thread_id")
    if ticket_id and thread_id:
        set_agent_support_ticket_status(
            settings.database_path, str(ticket_id), tenant_id, str(thread_id), "in_progress"
        )


@app.post("/approvals/{thread_id}/decision", response_model=ApprovalResponse)
def decide_approval(
    thread_id: str,
    decision: ApprovalDecision,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> ApprovalResponse:
    task = fetch_approval_task_for_identity(settings.database_path, thread_id, identity)
    if task is None:
        raise HTTPException(status_code=404, detail="Approval request not assigned to this approver")
    if identity.role != "approver":
        raise HTTPException(status_code=403, detail="Demo approver role required")
    if task["approver_id"] != identity.user_id:
        raise HTTPException(status_code=404, detail="Approval request not assigned to this approver")
    if task["requester_id"] == identity.user_id or task["actor_id"] == identity.user_id:
        raise HTTPException(status_code=403, detail="Requester cannot approve own request")
    desired_decision = "approve" if decision.approved else "reject"
    if task["status"] == "pending":
        graph, config, snapshot = _approval_snapshot(thread_id, identity.tenant_id)
        values = snapshot.values
        if (values.get("order_id") != task["order_id"]
                or values.get("tenant_id") != task["tenant_id"]
                or values.get("user_id") != task["actor_id"]
                or str((values.get("pending_action") or {}).get("order_id")) != task["order_id"]
                or not snapshot.next):
            raise HTTPException(status_code=409, detail="Approval checkpoint does not match assigned task")
        task = decide_approval_task(
            settings.database_path, task["task_id"], identity,
            approved=decision.approved, comment=decision.comment.strip(),
        )
        if task is None:
            task = fetch_approval_task_for_identity(settings.database_path, thread_id, identity)
            if task is None or task.get("decision") != desired_decision:
                raise HTTPException(status_code=409, detail="Approval task was already processed")
    elif task.get("decision") != desired_decision:
        raise HTTPException(status_code=409, detail="Approval request was processed with a different decision")

    graph, config, snapshot = _approval_snapshot(thread_id, identity.tenant_id)
    values = snapshot.values
    expected_status = "approved_demo" if decision.approved else "rejected"
    if (values.get("tenant_id") != task["tenant_id"]
            or values.get("user_id") != task["actor_id"]
            or str((values.get("pending_action") or {}).get("order_id")) != task["order_id"]):
        raise HTTPException(status_code=409, detail="Approval checkpoint does not match assigned task")
    if not snapshot.next and values.get("approval_status") == expected_status and task.get("resume_status") != "completed":
        # LangGraph may have committed its checkpoint while the HTTP response or
        # process was lost. Reconcile the durable task with that authoritative state.
        if recover_approval_resume_completion(settings.database_path, task["task_id"], identity):
            _reopen_ticket_after_approval(values, identity.tenant_id)
            run_id = values.get("run_id")
            if run_id:
                update_agent_run_system(
                    settings.database_path, run_id, identity.tenant_id,
                    status="completed", intent=values.get("intent"), error_type=values.get("error"),
                )
            return ApprovalResponse(
                thread_id=thread_id, action_id=str(task["task_id"]),
                requester_id=task.get("requester_id"), actor_id=task.get("actor_id"),
                approver_id=task.get("approver_id"),
                run_id=run_id, trace_id=values.get("trace_id"),
                approval_status=expected_status, answer=values.get("answer", ""),
                resume_status="completed",
            )
    if task.get("resume_status") == "completed":
        if values.get("approval_status") != expected_status or snapshot.next:
            raise HTTPException(status_code=409, detail="Completed approval does not match checkpoint state")
        _reopen_ticket_after_approval(values, identity.tenant_id)
        return ApprovalResponse(
            thread_id=thread_id, action_id=str(task["task_id"]),
            requester_id=task.get("requester_id"), actor_id=task.get("actor_id"),
            approver_id=task.get("approver_id"),
            run_id=values.get("run_id"), trace_id=values.get("trace_id"),
            approval_status=expected_status, answer=values.get("answer", ""),
            resume_status="completed",
        )
    attempt = begin_approval_resume(settings.database_path, task["task_id"], identity)
    if attempt is None:
        refreshed = fetch_approval_task_for_identity(settings.database_path, thread_id, identity)
        if refreshed and refreshed.get("resume_status") == "completed" and not snapshot.next:
            return ApprovalResponse(
                thread_id=thread_id, action_id=str(refreshed["task_id"]),
                requester_id=refreshed.get("requester_id"), actor_id=refreshed.get("actor_id"),
                approver_id=refreshed.get("approver_id"),
                run_id=values.get("run_id"), trace_id=values.get("trace_id"),
                approval_status=expected_status, answer=values.get("answer", ""),
                resume_status="completed",
            )
        raise HTTPException(status_code=409, detail="Approval decision is already being resumed; refresh shortly")
    logger.info(
        "Demo approval decision received",
        extra={
            "event": "approval_decision", "trace_id": trace_id_var.get(),
            "tenant_id": identity.tenant_id,
            "user_id": identity.user_id,
            "user_role": identity.role,
            "requester_user_id": values.get("user_id"),
            "thread_id": thread_id,
            "approval_status": "approved_demo" if decision.approved else "rejected",
            "approval_decision": decision.approved,
        },
    )
    if not snapshot.next:
        if values.get("approval_status") != expected_status:
            finish_approval_resume(
                settings.database_path, task["task_id"], attempt["resume_attempt_id"], identity,
                succeeded=False, error_type="checkpoint_state_mismatch",
            )
            raise HTTPException(status_code=409, detail="Approval checkpoint is no longer resumable")
        result = values
    else:
        try:
            result = graph.invoke(Command(resume={"approved": decision.approved}), config=config)
        except Exception as exc:
            finish_approval_resume(
                settings.database_path, task["task_id"], attempt["resume_attempt_id"], identity,
                succeeded=False, error_type=type(exc).__name__,
            )
            if values.get("run_id"):
                update_agent_run_system(
                    settings.database_path, values["run_id"], identity.tenant_id,
                    status="failed", intent=values.get("intent"), error_type=type(exc).__name__,
                )
            logger.exception("Approval decision persisted but graph resume failed")
            raise HTTPException(status_code=503, detail="Decision recorded; Agent resume failed and can be retried") from exc
    resumed = result.get("approval_status") == expected_status
    resume_persisted = finish_approval_resume(
        settings.database_path, task["task_id"], attempt["resume_attempt_id"], identity,
        succeeded=resumed, error_type=None if resumed else "resume_result_mismatch",
    )
    if not resume_persisted:
        refreshed = fetch_approval_task_for_identity(settings.database_path, thread_id, identity)
        if not refreshed or refreshed.get("resume_status") != "completed":
            raise HTTPException(status_code=503, detail="Agent resumed but recovery status was not confirmed; retry safely")
    if not resumed:
        raise HTTPException(status_code=503, detail="Decision recorded; Agent did not reach the expected final state")
    _reopen_ticket_after_approval(result, identity.tenant_id)
    run_id = result.get("run_id")
    if run_id:
        update_agent_run_system(
            settings.database_path,
            run_id,
            identity.tenant_id,
            status="completed",
            intent=result.get("intent"),
            error_type=result.get("error"),
        )
    return ApprovalResponse(
        thread_id=thread_id,
        approval_status=result.get("approval_status", "unknown"),
        answer=result.get("answer", "Approval decision recorded."),
        requester_id=task.get("requester_id"), actor_id=task.get("actor_id"),
        approver_id=task.get("approver_id"),
        action_id=str(task["task_id"]),
        run_id=run_id,
        trace_id=result.get("trace_id"),
        resume_status="completed",
        pending_action=result.get("pending_action"),
        error=result.get("error"),
    )


@app.put("/admin/users/{user_id}/role")
def update_tenant_user_role(
    user_id: str,
    body: TenantUserRoleRequest,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict[str, bool]:
    if identity.role != "admin":
        raise HTTPException(status_code=403, detail="Tenant admin role required")
    updated = set_tenant_user_role(
        settings.database_path, identity, user_id, body.role, body.customer_id
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Tenant user or requested mapping not found")
    return {"updated": True}


@app.get("/admin/users")
def get_tenant_users(
    identity: DemoIdentity = Depends(require_demo_identity),
) -> list[dict]:
    if identity.role != "admin":
        raise HTTPException(status_code=403, detail="Tenant admin role required")
    users = list_tenant_users(settings.database_path, identity)
    if users is None:
        raise HTTPException(status_code=403, detail="Tenant admin role required")
    return users


@app.put("/admin/services/{service_user_id}/customers/{customer_id}")
def update_service_customer_access(
    service_user_id: str,
    customer_id: str,
    allowed: bool = True,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict[str, bool]:
    if identity.role != "admin":
        raise HTTPException(status_code=403, detail="Tenant admin role required")
    updated = set_service_customer_grant(
        settings.database_path, identity, service_user_id, customer_id, allowed=allowed
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Tenant service or customer not found")
    return {"updated": True, "allowed": allowed}


@app.put("/admin/approval-tasks/{task_id}/assignment")
def reassign_approval_task(
    task_id: str,
    body: ApprovalAssignmentRequest,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> dict[str, bool]:
    if identity.role != "admin":
        raise HTTPException(status_code=403, detail="Tenant admin role required")
    assigned = assign_approval_task(
        settings.database_path, task_id, identity, body.approver_id
    )
    if not assigned:
        raise HTTPException(status_code=404, detail="Pending task or same-tenant approver not found")
    return {"assigned": True}


@app.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> OrderResponse:
    logger.info("Order lookup requested order_id=%s tenant_id=%s", order_id, identity.tenant_id)
    order = fetch_order(settings.database_path, order_id, identity)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found for this tenant")
    return OrderResponse(**order)


@app.get("/agent-runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run_endpoint(
    run_id: str,
    identity: DemoIdentity = Depends(require_demo_identity),
) -> AgentRunResponse:
    run = fetch_agent_run(settings.database_path, run_id, identity)
    if run is None:
        raise HTTPException(status_code=404, detail="Agent run not found")
    return AgentRunResponse(**run)


@app.post("/feedback")
def submit_run_feedback(
    body: AgentFeedback, identity: DemoIdentity = Depends(require_demo_identity),
) -> dict[str, bool]:
    run = fetch_agent_run(settings.database_path, body.run_id, identity)
    if run is None:
        raise HTTPException(status_code=404, detail="Agent run not found")
    if not langfuse_status(settings)["enabled"]:
        raise HTTPException(status_code=503, detail="Langfuse feedback is not enabled")
    if not safe_score(settings, trace_id=run["trace_id"], label=body.label):
        raise HTTPException(status_code=503, detail="Feedback could not be delivered")
    return {"recorded": True}
