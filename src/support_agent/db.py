import json
import logging
import sqlite3
from uuid import uuid4
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
SCHEMA_VERSION = 3

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tenants (
    tenant_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 1 CHECK (is_demo IN (0, 1))
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    customer_id TEXT,
    product TEXT NOT NULL,
    product_type TEXT,
    is_customized INTEGER NOT NULL DEFAULT 0 CHECK (is_customized IN (0, 1)),
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    amount_cents INTEGER,
    currency TEXT NOT NULL DEFAULT 'CNY',
    status TEXT NOT NULL,
    created_date TEXT,
    paid_date TEXT,
    shipped_date TEXT,
    received_date TEXT,
    feedback_date TEXT,
    issue_description TEXT,
    refund_started_date TEXT,
    refund_completed_date TEXT,
    is_demo INTEGER NOT NULL DEFAULT 1 CHECK (is_demo IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_orders_tenant_id ON orders(tenant_id);

CREATE TABLE IF NOT EXISTS demo_users (
    user_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    display_name TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 1 CHECK (is_demo IN (0, 1))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_demo_users_tenant_user
    ON demo_users(tenant_id, user_id);

CREATE TABLE IF NOT EXISTS customers (
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    customer_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    PRIMARY KEY (tenant_id, customer_id)
);

CREATE TABLE IF NOT EXISTS tenant_users (
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    user_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('customer','service','approver','admin')),
    customer_id TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, user_id),
    FOREIGN KEY (tenant_id, user_id) REFERENCES demo_users(tenant_id, user_id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES customers(tenant_id, customer_id),
    CHECK ((role = 'customer' AND customer_id IS NOT NULL)
        OR (role <> 'customer' AND customer_id IS NULL))
);

CREATE TABLE IF NOT EXISTS service_customer_grants (
    tenant_id TEXT NOT NULL,
    service_user_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    granted_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, service_user_id, customer_id),
    FOREIGN KEY (tenant_id, service_user_id) REFERENCES tenant_users(tenant_id, user_id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES customers(tenant_id, customer_id)
);

CREATE TABLE IF NOT EXISTS order_customer_ownership (
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    source TEXT NOT NULL CHECK (source IN ('sqlite','mock-shop')),
    store_id TEXT NOT NULL DEFAULT '',
    order_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    PRIMARY KEY (tenant_id, source, store_id, order_id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES customers(tenant_id, customer_id)
);

CREATE TABLE IF NOT EXISTS approval_tasks (
    task_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    source TEXT NOT NULL CHECK (source IN ('sqlite','mock-shop')),
    store_id TEXT NOT NULL DEFAULT '',
    order_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    requester_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    approver_id TEXT NOT NULL,
    thread_id TEXT UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('pending','approved_demo','rejected','cancelled')),
    decision TEXT CHECK (decision IN ('approve','reject') OR decision IS NULL),
    decision_by TEXT,
    decision_at TEXT,
    resume_status TEXT NOT NULL DEFAULT 'not_started' CHECK (resume_status IN ('not_started','recorded','running','failed','completed')),
    resume_attempts INTEGER NOT NULL DEFAULT 0 CHECK (resume_attempts >= 0),
    resume_error_type TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id, customer_id) REFERENCES customers(tenant_id, customer_id),
    FOREIGN KEY (tenant_id, requester_id) REFERENCES tenant_users(tenant_id, user_id),
    FOREIGN KEY (tenant_id, actor_id) REFERENCES tenant_users(tenant_id, user_id),
    FOREIGN KEY (tenant_id, approver_id) REFERENCES tenant_users(tenant_id, user_id),
    FOREIGN KEY (tenant_id, decision_by) REFERENCES tenant_users(tenant_id, user_id),
    CHECK (requester_id <> approver_id AND actor_id <> approver_id)
);
CREATE INDEX IF NOT EXISTS idx_approval_tasks_assignee_status
    ON approval_tasks(tenant_id, approver_id, status, created_at);

CREATE TABLE IF NOT EXISTS approval_task_events (
    event_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES approval_tasks(task_id),
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    actor_id TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('assigned','approved','rejected','cancelled')),
    created_at TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS approval_resume_attempts (
    attempt_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES approval_tasks(task_id),
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    actor_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running','failed','completed')),
    error_type TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    FOREIGN KEY (tenant_id, actor_id) REFERENCES tenant_users(tenant_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_approval_resume_task_started
    ON approval_resume_attempts(tenant_id, task_id, started_at);

CREATE TABLE IF NOT EXISTS agent_runs (
    run_id TEXT PRIMARY KEY,
    trace_id TEXT NOT NULL,
    user_id TEXT NOT NULL REFERENCES demo_users(user_id),
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    intent TEXT,
    status TEXT NOT NULL CHECK (status IN ('running', 'pending', 'completed', 'failed')),
    error_type TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    is_demo INTEGER NOT NULL DEFAULT 1 CHECK (is_demo IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_agent_runs_tenant ON agent_runs(tenant_id, started_at);

CREATE TABLE IF NOT EXISTS support_tickets (
    ticket_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    customer_id TEXT NOT NULL,
    store_id TEXT,
    order_id TEXT,
    order_source TEXT NOT NULL DEFAULT 'internal',
    subject TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open','in_progress','waiting_customer','waiting_approval','resolved','closed')),
    priority TEXT NOT NULL DEFAULT 'normal'
        CHECK (priority IN ('low','normal','high','urgent')),
    thread_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, ticket_id),
    FOREIGN KEY (tenant_id, customer_id)
        REFERENCES customers(tenant_id, customer_id)
);
CREATE INDEX IF NOT EXISTS idx_tickets_tenant_status_updated
    ON support_tickets(tenant_id, status, updated_at);
CREATE INDEX IF NOT EXISTS idx_tickets_customer_created
    ON support_tickets(tenant_id, customer_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS uq_tickets_tenant_thread
    ON support_tickets(tenant_id, thread_id) WHERE thread_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS ticket_messages (
    message_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    ticket_id TEXT NOT NULL,
    sender_id TEXT,
    sender_role TEXT NOT NULL CHECK (sender_role IN ('customer','service','agent')),
    content TEXT NOT NULL,
    run_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id, ticket_id)
        REFERENCES support_tickets(tenant_id, ticket_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_ticket_messages_tenant_ticket_created
    ON ticket_messages(tenant_id, ticket_id, created_at);

CREATE TABLE IF NOT EXISTS aftersale_requests (
    request_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    user_id TEXT NOT NULL REFERENCES demo_users(user_id),
    actor_id TEXT,
    customer_id TEXT,
    order_id TEXT NOT NULL,
    platform TEXT NOT NULL,
    platform_aftersale_id TEXT,
    reason TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('submitting', 'pending_demo', 'failed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_aftersale_requests_scope
    ON aftersale_requests(tenant_id, user_id, order_id);

CREATE TABLE IF NOT EXISTS webhook_events (
    platform TEXT NOT NULL,
    event_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    store_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('processed', 'rejected')),
    received_at TEXT NOT NULL,
    PRIMARY KEY (platform, tenant_id, store_id, event_id)
);
CREATE INDEX IF NOT EXISTS idx_webhook_events_tenant
    ON webhook_events(tenant_id, received_at);

CREATE TABLE IF NOT EXISTS platform_order_states (
    platform TEXT NOT NULL,
    order_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    store_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    platform_status TEXT NOT NULL,
    source_event_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (platform, tenant_id, store_id, order_id)
);
"""


class AftersaleIdempotencyConflict(ValueError):
    """A tenant reused an idempotency key for a different request."""


class WebhookEventConflict(ValueError):
    """An event id was replayed with a different signed payload."""


def _use_postgres() -> bool:
    from support_agent.config import get_settings

    return get_settings().v25_order_storage_backend == "postgres"


def connect(database_path: Path) -> sqlite3.Connection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _primary_key_columns(connection: sqlite3.Connection, table_name: str) -> tuple[str, ...]:
    rows = connection.execute(f'PRAGMA table_info("{table_name}")').fetchall()
    return tuple(row["name"] for row in sorted(rows, key=lambda row: row["pk"]) if row["pk"])


def _ensure_aftersale_audit_columns(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(aftersale_requests)")
    }
    for column in ("actor_id", "customer_id"):
        if column not in columns:
            connection.execute(f"ALTER TABLE aftersale_requests ADD COLUMN {column} TEXT")


def _rebuild_webhook_events_for_store_scope(connection: sqlite3.Connection) -> None:
    connection.execute(
        """CREATE TABLE webhook_events_v1 (
            platform TEXT NOT NULL,
            event_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
            store_id TEXT NOT NULL,
            order_id TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('processed', 'rejected')),
            received_at TEXT NOT NULL,
            PRIMARY KEY (platform, tenant_id, store_id, event_id)
        )"""
    )
    connection.execute(
        """INSERT INTO webhook_events_v1
           (platform, event_id, event_type, tenant_id, store_id, order_id,
            payload_sha256, status, received_at)
           SELECT platform, event_id, event_type, tenant_id, store_id, order_id,
                  payload_sha256, status, received_at
           FROM webhook_events"""
    )
    connection.execute("DROP TABLE webhook_events")
    connection.execute("ALTER TABLE webhook_events_v1 RENAME TO webhook_events")
    connection.execute(
        "CREATE INDEX idx_webhook_events_tenant ON webhook_events(tenant_id, received_at)"
    )


def _rebuild_platform_order_states_for_store_scope(connection: sqlite3.Connection) -> None:
    connection.execute(
        """CREATE TABLE platform_order_states_v1 (
            platform TEXT NOT NULL,
            order_id TEXT NOT NULL,
            tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
            store_id TEXT NOT NULL,
            customer_id TEXT NOT NULL,
            platform_status TEXT NOT NULL,
            source_event_id TEXT NOT NULL,
            occurred_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (platform, tenant_id, store_id, order_id)
        )"""
    )
    connection.execute(
        """INSERT INTO platform_order_states_v1
           (platform, order_id, tenant_id, store_id, customer_id, platform_status,
            source_event_id, occurred_at, updated_at)
           SELECT platform, order_id, tenant_id, store_id, customer_id, platform_status,
                  source_event_id, occurred_at, updated_at
           FROM platform_order_states"""
    )
    connection.execute("DROP TABLE platform_order_states")
    connection.execute(
        "ALTER TABLE platform_order_states_v1 RENAME TO platform_order_states"
    )


def _migrate_schema(connection: sqlite3.Connection) -> None:
    """Upgrade the additive demo schema using an explicit SQLite user_version."""
    version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    if version > SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema version {version} is newer than supported {SCHEMA_VERSION}"
        )
    if version == SCHEMA_VERSION:
        expected = {
            "webhook_events": ("platform", "tenant_id", "store_id", "event_id"),
            "platform_order_states": ("platform", "tenant_id", "store_id", "order_id"),
        }
        mismatched = [
            name for name, columns in expected.items()
            if _primary_key_columns(connection, name) != columns
        ]
        if mismatched:
            raise RuntimeError(f"Database schema version mismatch: {', '.join(mismatched)}")
        aftersale_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(aftersale_requests)")
        }
        if not {"actor_id", "customer_id"}.issubset(aftersale_columns):
            raise RuntimeError("Database schema version mismatch: aftersale_requests")
        task_columns = {row["name"] for row in connection.execute("PRAGMA table_info(approval_tasks)")}
        if not {"resume_status", "resume_attempts", "resume_error_type"}.issubset(task_columns):
            raise RuntimeError("Database schema version mismatch: approval_tasks")
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='approval_resume_attempts'").fetchone() is None:
            raise RuntimeError("Database schema version mismatch: approval_resume_attempts")
        ticket_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(support_tickets)")
        }
        message_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(ticket_messages)")
        }
        if not {"tenant_id", "customer_id", "thread_id", "order_source"}.issubset(ticket_columns):
            raise RuntimeError("Database schema version mismatch: support_tickets")
        if not {"tenant_id", "ticket_id", "run_id"}.issubset(message_columns):
            raise RuntimeError("Database schema version mismatch: ticket_messages")
        return

    connection.execute("BEGIN IMMEDIATE")
    try:
        target_events = ("platform", "tenant_id", "store_id", "event_id")
        target_states = ("platform", "tenant_id", "store_id", "order_id")
        if _primary_key_columns(connection, "webhook_events") != target_events:
            _rebuild_webhook_events_for_store_scope(connection)
        if _primary_key_columns(connection, "platform_order_states") != target_states:
            _rebuild_platform_order_states_for_store_scope(connection)
        _ensure_aftersale_audit_columns(connection)
        task_columns = {row["name"] for row in connection.execute("PRAGMA table_info(approval_tasks)")}
        if "resume_status" not in task_columns:
            connection.execute("ALTER TABLE approval_tasks ADD COLUMN resume_status TEXT NOT NULL DEFAULT 'not_started'")
        if "resume_attempts" not in task_columns:
            connection.execute("ALTER TABLE approval_tasks ADD COLUMN resume_attempts INTEGER NOT NULL DEFAULT 0")
        if "resume_error_type" not in task_columns:
            connection.execute("ALTER TABLE approval_tasks ADD COLUMN resume_error_type TEXT")
        connection.execute("""CREATE TABLE IF NOT EXISTS approval_resume_attempts (
            attempt_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL REFERENCES approval_tasks(task_id),
            tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
            actor_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('running','failed','completed')),
            error_type TEXT,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            FOREIGN KEY (tenant_id, actor_id) REFERENCES tenant_users(tenant_id, user_id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_approval_resume_task_started ON approval_resume_attempts(tenant_id, task_id, started_at)")
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def _insert_order(connection: sqlite3.Connection, order: dict[str, Any]) -> None:
    columns = (
        "order_id", "tenant_id", "customer_id", "product", "product_type",
        "is_customized", "quantity", "amount_cents", "currency", "status",
        "created_date", "paid_date", "shipped_date", "received_date",
        "feedback_date", "issue_description", "refund_started_date",
        "refund_completed_date", "is_demo",
    )
    values = [order.get(name) for name in columns]
    values[5] = int(bool(values[5]))
    values[-1] = int(bool(values[-1]))
    placeholders = ", ".join("?" for _ in columns)
    connection.execute(
        f"INSERT OR IGNORE INTO orders ({', '.join(columns)}) VALUES ({placeholders})",
        values,
    )


def initialize_database(database_path: Path, seed_path: Path) -> None:
    """Create the demo schema and idempotently import the V1/fixed demo orders."""
    if _use_postgres():
        # Schema changes and synthetic data are explicit Alembic/seed operations.
        # Never initialize or seed the old SQLite business store in PG mode.
        return
    logger.info("Initializing SQLite database at %s", database_path)
    source = json.loads(seed_path.read_text(encoding="utf-8"))
    with closing(connect(database_path)) as connection:
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {version} is newer than supported {SCHEMA_VERSION}"
            )
        connection.executescript(SCHEMA)
        _migrate_schema(connection)
        with connection:
            connection.executemany(
                "INSERT OR IGNORE INTO tenants (tenant_id, display_name, is_demo) VALUES (?, ?, 1)",
                [
                    ("legacy-demo", "V1 imported demo tenant"),
                    ("demo-a", "Fixed V2 demo tenant A"),
                    ("demo-b", "Fixed V2 demo tenant B"),
                ],
            )
            connection.executemany(
                "INSERT OR IGNORE INTO customers (tenant_id, customer_id, display_name) VALUES (?, ?, ?)",
                [
                    ("demo-a", "customer-demo-a", "演示客户 A"),
                    ("demo-a", "customer-demo-b", "演示客户 A2"),
                    ("demo-b", "customer-demo-c", "演示客户 B"),
                    ("legacy-demo", "customer-legacy-unmapped", "历史演示客户（待映射）"),
                ],
            )
            connection.executemany(
                "INSERT OR IGNORE INTO demo_users (user_id, tenant_id, display_name, is_demo) VALUES (?, ?, ?, 1)",
                [
                    ("user-demo-a", "demo-a", "Demo Customer A"),
                    ("user-demo-b", "demo-b", "Demo Customer B"),
                    ("user-demo-a-approver", "demo-a", "Demo Approver A"),
                    ("user-demo-a-approver-alt", "demo-a", "Demo Approver A2"),
                    ("user-demo-a-service", "demo-a", "Demo Service A"),
                    ("user-demo-a-admin", "demo-a", "Demo Admin A"),
                    ("user-demo-b-approver", "demo-b", "Demo Approver B"),
                    ("user-demo-b-admin", "demo-b", "Demo Admin B"),
                    ("user-legacy-demo", "legacy-demo", "Legacy Demo User"),
                ],
            )
            now = datetime.now(timezone.utc).isoformat()
            connection.executemany(
                """INSERT OR IGNORE INTO tenant_users
                   (tenant_id, user_id, role, customer_id, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                [
                    ("demo-a", "user-demo-a", "customer", "customer-demo-a", now),
                    ("demo-b", "user-demo-b", "customer", "customer-demo-c", now),
                    ("demo-a", "user-demo-a-approver", "approver", None, now),
                    ("demo-a", "user-demo-a-approver-alt", "approver", None, now),
                    ("demo-a", "user-demo-a-service", "service", None, now),
                    ("demo-a", "user-demo-a-admin", "admin", None, now),
                    ("demo-b", "user-demo-b-approver", "approver", None, now),
                    ("demo-b", "user-demo-b-admin", "admin", None, now),
                    ("legacy-demo", "user-legacy-demo", "customer", "customer-legacy-unmapped", now),
                ],
            )
            connection.executemany(
                """INSERT OR IGNORE INTO service_customer_grants
                   (tenant_id, service_user_id, customer_id, granted_by, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                [
                    ("demo-a", "user-demo-a-service", "customer-demo-a", "user-demo-a-admin", now),
                    ("demo-a", "user-demo-a-service", "customer-demo-b", "user-demo-a-admin", now),
                ],
            )
            for legacy_order in source["orders"]:
                _insert_order(connection, {
                    **legacy_order,
                    "tenant_id": "legacy-demo",
                    "customer_id": None,
                    "product_type": None,
                    "is_customized": False,
                    "feedback_date": None,
                    "issue_description": None,
                })

            _insert_order(connection, {
                "order_id": "1001", "tenant_id": "demo-a", "customer_id": "demo-a",
                "product": "定制商品", "product_type": "customized",
                "is_customized": True, "quantity": 1, "amount_cents": None,
                "currency": "CNY", "status": "已完成",
                "created_date": "2026-11-01", "paid_date": "2026-11-01",
                "shipped_date": None, "received_date": "2026-11-01",
                "feedback_date": "2026-11-11", "issue_description": "质量问题",
                "refund_started_date": None, "refund_completed_date": None,
                "is_demo": True,
            })

            # Ownership mappings are kept separate from source rows. Legacy rows are
            # intentionally not mapped because their customer ownership is unknown.
            connection.execute(
                """INSERT OR IGNORE INTO order_customer_ownership
                   (tenant_id, source, store_id, order_id, customer_id)
                   VALUES ('demo-a', 'sqlite', '', '1001', 'customer-demo-a')"""
            )
            connection.executemany(
                """INSERT OR IGNORE INTO order_customer_ownership
                   (tenant_id, source, store_id, order_id, customer_id)
                   VALUES (?, 'mock-shop', ?, ?, ?)""",
                [
                    ("demo-a", "shop-demo-a", "2001", "customer-demo-a"),
                    ("demo-a", "shop-demo-a", "2002", "customer-demo-a"),
                    ("demo-a", "shop-demo-a", "2003", "customer-demo-a"),
                    ("demo-a", "shop-demo-a", "2004", "customer-demo-b"),
                    ("demo-a", "shop-demo-a", "2005", "customer-demo-b"),
                    ("demo-b", "shop-demo-b", "2006", "customer-demo-c"),
                ],
            )


def fetch_tenant_user(database_path: Path, tenant_id: str, user_id: str) -> dict[str, Any] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.fetch_tenant_user(tenant_id, user_id)
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            """SELECT tenant_id, user_id, role, customer_id, is_active
               FROM tenant_users WHERE tenant_id = ? AND user_id = ?""",
            (tenant_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def list_tenant_users(database_path: Path, admin: Any) -> list[dict[str, Any]] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.list_tenant_users(admin)
    with closing(connect(database_path)) as connection:
        permitted = connection.execute(
            """SELECT 1 FROM tenant_users WHERE tenant_id = ? AND user_id = ?
               AND role = 'admin' AND is_active = 1""",
            (admin.tenant_id, admin.user_id),
        ).fetchone()
        if permitted is None:
            return None
        rows = connection.execute(
            """SELECT user_id, role, customer_id, is_active FROM tenant_users
               WHERE tenant_id = ? ORDER BY user_id""",
            (admin.tenant_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def find_customer_user(database_path: Path, tenant_id: str, customer_id: str) -> str | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.find_customer_user(tenant_id, customer_id)
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            """SELECT user_id FROM tenant_users WHERE tenant_id = ? AND customer_id = ?
               AND role = 'customer' AND is_active = 1 ORDER BY user_id LIMIT 1""",
            (tenant_id, customer_id),
        ).fetchone()
    return str(row["user_id"]) if row else None


def find_tenant_approver(database_path: Path, tenant_id: str) -> str | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.find_tenant_approver(tenant_id)
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            """SELECT user_id FROM tenant_users WHERE tenant_id = ? AND role = 'approver'
               AND is_active = 1 ORDER BY user_id LIMIT 1""",
            (tenant_id,),
        ).fetchone()
    return str(row["user_id"]) if row else None


def set_tenant_user_role(
    database_path: Path, admin: Any, user_id: str, role: str,
    customer_id: str | None = None,
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.set_tenant_user_role(admin, user_id, role, customer_id)
    if role not in {"customer", "service", "approver", "admin"}:
        return False
    if (role == "customer") != bool(customer_id):
        return False
    with closing(connect(database_path)) as connection:
        with connection:
            permitted = connection.execute(
                """SELECT 1 FROM tenant_users WHERE tenant_id = ? AND user_id = ?
                   AND role = 'admin' AND is_active = 1""",
                (admin.tenant_id, admin.user_id),
            ).fetchone()
            if permitted is None:
                return False
            if customer_id is not None and connection.execute(
                "SELECT 1 FROM customers WHERE tenant_id = ? AND customer_id = ? AND is_active = 1",
                (admin.tenant_id, customer_id),
            ).fetchone() is None:
                return False
            if role != "approver" and connection.execute(
                """SELECT 1 FROM approval_tasks WHERE tenant_id = ? AND approver_id = ?
                   AND status = 'pending' LIMIT 1""",
                (admin.tenant_id, user_id),
            ).fetchone() is not None:
                return False
            cursor = connection.execute(
                """UPDATE tenant_users SET role = ?, customer_id = ?
                   WHERE tenant_id = ? AND user_id = ?""",
                (role, customer_id, admin.tenant_id, user_id),
            )
    return cursor.rowcount == 1


def set_service_customer_grant(
    database_path: Path, admin: Any, service_user_id: str,
    customer_id: str, *, allowed: bool,
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.set_service_customer_grant(
            admin, service_user_id, customer_id, allowed=allowed
        )
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            roles = connection.execute(
                """SELECT user_id, role FROM tenant_users WHERE tenant_id = ?
                   AND user_id IN (?, ?) AND is_active = 1""",
                (admin.tenant_id, admin.user_id, service_user_id),
            ).fetchall()
            role_map = {row["user_id"]: row["role"] for row in roles}
            if role_map.get(admin.user_id) != "admin" or role_map.get(service_user_id) != "service":
                return False
            if connection.execute(
                "SELECT 1 FROM customers WHERE tenant_id = ? AND customer_id = ? AND is_active = 1",
                (admin.tenant_id, customer_id),
            ).fetchone() is None:
                return False
            if allowed:
                connection.execute(
                    """INSERT INTO service_customer_grants
                       (tenant_id, service_user_id, customer_id, granted_by, created_at)
                       VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(tenant_id, service_user_id, customer_id)
                       DO UPDATE SET is_active = 1, granted_by = excluded.granted_by""",
                    (admin.tenant_id, service_user_id, customer_id, admin.user_id, now),
                )
                return True
            cursor = connection.execute(
                """UPDATE service_customer_grants SET is_active = 0
                   WHERE tenant_id = ? AND service_user_id = ? AND customer_id = ?""",
                (admin.tenant_id, service_user_id, customer_id),
            )
    return cursor.rowcount == 1

def fetch_order(database_path: Path, order_id: str, identity: Any) -> dict[str, Any] | None:
    """Return only an order covered by the caller's persisted tenant authorization."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.fetch_order(order_id, identity)
    role = {"requester": "customer"}.get(identity.role, identity.role)
    from support_agent.config import get_settings

    if get_settings().v25_order_storage_backend == "postgres":
        from support_agent.persistence.database import get_session_factory
        from support_agent.persistence.repositories import OrderRepository

        scoped_identity = _identity_with_normalized_role(identity, role)
        order = OrderRepository(get_session_factory()).get_for_identity(order_id, scoped_identity)
        if order is None:
            return None
        iso = lambda value: value.isoformat() if value else None
        return {
            "order_id": order.order_id,
            "tenant_id": order.tenant_id,
            "customer_id": order.customer_id,
            "owner_customer_id": order.customer_id,
            "product": order.product,
            "product_type": order.product_type,
            "is_customized": order.is_customized,
            "quantity": order.quantity,
            "amount_cents": order.amount_minor,
            "currency": order.currency,
            "status": order.status,
            "created_date": iso(order.created_at),
            "paid_date": None,
            "shipped_date": None,
            "received_date": None,
            "feedback_date": None,
            "issue_description": order.issue_description,
            "refund_started_date": None,
            "refund_completed_date": None,
            "is_demo": bool(order.is_demo),
        }
    with closing(connect(database_path)) as connection:
        if role == "customer" and identity.customer_id:
            row = connection.execute(
                """SELECT o.*, own.customer_id AS owner_customer_id FROM orders AS o
                   JOIN order_customer_ownership AS own
                     ON own.tenant_id = o.tenant_id AND own.order_id = o.order_id
                    AND own.source = 'sqlite' AND own.store_id = '' AND own.is_active = 1
                   JOIN tenant_users AS tu
                     ON tu.tenant_id = o.tenant_id AND tu.user_id = ?
                    AND tu.role = 'customer' AND tu.customer_id = own.customer_id
                    AND tu.is_active = 1
                   WHERE o.order_id = ? AND o.tenant_id = ?""",
                (identity.user_id, order_id, identity.tenant_id),
            ).fetchone()
        elif role == "service":
            row = connection.execute(
                """SELECT o.*, own.customer_id AS owner_customer_id FROM orders AS o
                   JOIN order_customer_ownership AS own
                     ON own.tenant_id = o.tenant_id AND own.order_id = o.order_id
                    AND own.source = 'sqlite' AND own.store_id = '' AND own.is_active = 1
                   JOIN service_customer_grants AS grant
                     ON grant.tenant_id = own.tenant_id AND grant.customer_id = own.customer_id
                    AND grant.service_user_id = ? AND grant.is_active = 1
                   JOIN tenant_users AS tu
                     ON tu.tenant_id = o.tenant_id AND tu.user_id = grant.service_user_id
                    AND tu.role = 'service' AND tu.is_active = 1
                   WHERE o.order_id = ? AND o.tenant_id = ?""",
                (identity.user_id, order_id, identity.tenant_id),
            ).fetchone()
        else:
            row = None
    return dict(row) if row else None


def list_orders_for_identity(
    database_path: Path, identity: Any, *, search: str = "", status: str = "", limit: int = 100
) -> list[dict[str, Any]]:
    """List only orders the current trusted identity may read; scope is enforced in SQL."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.list_orders_for_identity(
            identity, search=search, status=status, limit=limit
        )
    role = {"requester": "customer"}.get(identity.role, identity.role)
    from support_agent.config import get_settings

    if get_settings().v25_order_storage_backend == "postgres":
        from support_agent.persistence.database import get_session_factory
        from support_agent.persistence.repositories import OrderRepository

        scoped_identity = _identity_with_normalized_role(identity, role)
        repository = OrderRepository(get_session_factory())
        result = []
        for order in repository.list_for_identity(
            scoped_identity, search=search, status=status, limit=limit
        ):
            result.append({
                "order_id": order.order_id,
                "tenant_id": order.tenant_id,
                "customer_id": order.customer_id,
                "owner_customer_id": order.customer_id,
                "product": order.product,
                "product_type": order.product_type,
                "is_customized": order.is_customized,
                "quantity": order.quantity,
                "amount_cents": order.amount_minor,
                "currency": order.currency,
                "status": order.status,
                "created_date": order.created_at.isoformat() if order.created_at else None,
                "paid_date": None,
                "shipped_date": None,
                "received_date": None,
                "feedback_date": None,
                "issue_description": order.issue_description,
                "refund_started_date": None,
                "refund_completed_date": None,
                "is_demo": bool(order.is_demo),
            })
        return result
    params: list[Any] = [identity.tenant_id]
    scope_params: list[Any] = []
    scope = ""
    if role == "customer" and identity.customer_id:
        scope = """AND EXISTS (
            SELECT 1 FROM order_customer_ownership own
            JOIN tenant_users tu ON tu.tenant_id=own.tenant_id AND tu.user_id=?
              AND tu.role='customer' AND tu.customer_id=own.customer_id AND tu.is_active=1
            WHERE own.tenant_id=o.tenant_id AND own.source='sqlite' AND own.store_id=''
              AND own.order_id=o.order_id AND own.customer_id=? AND own.is_active=1)"""
        scope_params.extend([identity.user_id, identity.customer_id])
    elif role == "service":
        scope = """AND EXISTS (
            SELECT 1 FROM order_customer_ownership own
            JOIN service_customer_grants g ON g.tenant_id=own.tenant_id
              AND g.customer_id=own.customer_id AND g.service_user_id=? AND g.is_active=1
            JOIN tenant_users tu ON tu.tenant_id=g.tenant_id AND tu.user_id=g.service_user_id
              AND tu.role='service' AND tu.is_active=1
            WHERE own.tenant_id=o.tenant_id AND own.source='sqlite' AND own.store_id=''
              AND own.order_id=o.order_id AND own.is_active=1)"""
        scope_params.append(identity.user_id)
    elif role == "approver":
        scope = """AND EXISTS (
            SELECT 1 FROM approval_tasks t JOIN tenant_users u ON u.tenant_id=t.tenant_id
              AND u.user_id=t.approver_id AND u.role='approver' AND u.is_active=1
            WHERE t.tenant_id=o.tenant_id AND t.order_id=o.order_id AND t.approver_id=?)"""
        scope_params.append(identity.user_id)
    else:
        return []
    where = ["o.tenant_id=?", "o.is_demo=1", "1=1", "1=1"]
    if search.strip():
        where[2] = "(o.order_id LIKE ? OR o.product LIKE ? OR COALESCE(o.issue_description,'') LIKE ?)"
        term = f"%{search.strip()[:100]}%"
        params.extend([term, term, term])
    if status.strip():
        where[3] = "o.status=?"
        params.append(status.strip()[:40])
    params.extend(scope_params)
    params.append(max(1, min(limit, 200)))
    with closing(connect(database_path)) as connection:
        rows = connection.execute(
            f"SELECT o.* FROM orders o WHERE {' AND '.join(where)} {scope} "
            "ORDER BY o.created_date DESC, o.order_id LIMIT ?", params
        ).fetchall()
    return [dict(row) for row in rows]


def _identity_with_normalized_role(identity: Any, role: str) -> Any:
    if identity.role == role:
        return identity
    from types import SimpleNamespace

    return SimpleNamespace(
        user_id=identity.user_id,
        tenant_id=identity.tenant_id,
        customer_id=identity.customer_id,
        role=role,
    )


def dashboard_for_identity(database_path: Path, identity: Any) -> dict[str, Any]:
    """Return real, identity-scoped counters; unavailable telemetry stays null."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.dashboard_for_identity(identity)
    with closing(connect(database_path)) as connection:
        counts = connection.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) AS completed,
                      SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS failed,
                      SUM(CASE WHEN status IN ('running','pending') THEN 1 ELSE 0 END) AS active
               FROM agent_runs WHERE tenant_id=? AND user_id=?""",
            (identity.tenant_id, identity.user_id),
        ).fetchone()
        rows = connection.execute(
            """SELECT run_id, trace_id, intent, status, error_type, started_at, finished_at
               FROM agent_runs WHERE tenant_id=? AND user_id=?
               ORDER BY started_at DESC LIMIT 8""",
            (identity.tenant_id, identity.user_id),
        ).fetchall()
        pending = 0
        if identity.role == "approver":
            pending = connection.execute(
                """SELECT COUNT(*) FROM approval_tasks WHERE tenant_id=? AND approver_id=?
                   AND status='pending'""", (identity.tenant_id, identity.user_id)
            ).fetchone()[0]
    return {
        "runs": {k: int(counts[k] or 0) for k in ("total", "completed", "failed", "active")},
        "pending_approvals": int(pending),
        "average_duration_ms": None,
        "token_usage": None,
        "recent_runs": [dict(row) for row in rows],
        "scope": "current_user_and_tenant",
    }


def list_approval_history(database_path: Path, identity: Any) -> list[dict[str, Any]]:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.list_approval_history(identity)
    if identity.role != "approver":
        return []
    with closing(connect(database_path)) as connection:
        rows = connection.execute(
            """SELECT task_id, order_id, requester_id, actor_id, approver_id,
                      thread_id, status, decision, decision_at, created_at, updated_at,
                      resume_status, resume_attempts, resume_error_type
               FROM approval_tasks WHERE tenant_id=? AND approver_id=?
               ORDER BY created_at DESC LIMIT 100""",
            (identity.tenant_id, identity.user_id),
        ).fetchall()
    return [dict(row) for row in rows]


def create_approval_task(
    database_path: Path, *, task_id: str, tenant_id: str, order_id: str,
    customer_id: str, requester_id: str, actor_id: str, approver_id: str,
    thread_id: str,
) -> dict[str, Any]:
    """Persist a demo assignment; caller must have already used a scoped order read."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.create_approval_task(
            task_id=task_id, tenant_id=tenant_id, order_id=order_id,
            customer_id=customer_id, requester_id=requester_id, actor_id=actor_id,
            approver_id=approver_id, thread_id=thread_id,
        )
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            # Recheck every principal and order relation inside the write transaction.
            principals = connection.execute(
                """SELECT user_id, role, customer_id FROM tenant_users WHERE tenant_id = ?
                   AND user_id IN (?, ?, ?) AND is_active = 1""",
                (tenant_id, requester_id, actor_id, approver_id),
            ).fetchall()
            memberships = {row["user_id"]: dict(row) for row in principals}
            roles = {user_id: row["role"] for user_id, row in memberships.items()}
            if roles.get(approver_id) != "approver":
                raise PermissionError("assigned approver is not active in this tenant")
            if roles.get(actor_id) not in {"customer", "service"}:
                raise PermissionError("only customer or service can request approval")
            if requester_id == approver_id or actor_id == approver_id:
                raise PermissionError("self approval is not allowed")
            requester = memberships.get(requester_id)
            actor = memberships.get(actor_id)
            if requester is None or requester["role"] != "customer" or requester["customer_id"] != customer_id:
                raise PermissionError("requesting customer does not own the requested order")
            if actor["role"] == "customer" and actor["customer_id"] != customer_id:
                raise PermissionError("customer cannot request another customer's approval")
            if actor["role"] == "service":
                grant = connection.execute(
                    """SELECT 1 FROM service_customer_grants WHERE tenant_id = ?
                       AND service_user_id = ? AND customer_id = ? AND is_active = 1""",
                    (tenant_id, actor_id, customer_id),
                ).fetchone()
                if grant is None:
                    raise PermissionError("service user lacks customer grant")
            ownership = connection.execute(
                """SELECT 1 FROM order_customer_ownership WHERE tenant_id = ?
                   AND source = 'sqlite' AND store_id = '' AND order_id = ?
                   AND customer_id = ? AND is_active = 1""",
                (tenant_id, order_id, customer_id),
            ).fetchone()
            if ownership is None:
                raise PermissionError("order ownership is not authorized")
            existing = connection.execute(
                "SELECT * FROM approval_tasks WHERE thread_id = ? AND tenant_id = ?",
                (thread_id, tenant_id),
            ).fetchone()
            if existing:
                return dict(existing)
            connection.execute(
                """INSERT INTO approval_tasks
                   (task_id, tenant_id, source, store_id, order_id, customer_id,
                    requester_id, actor_id, approver_id, thread_id, status,
                    created_at, updated_at)
                   VALUES (?, ?, 'sqlite', '', ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
                (task_id, tenant_id, order_id, customer_id, requester_id,
                 actor_id, approver_id, thread_id, now, now),
            )
            connection.execute(
                """INSERT INTO approval_task_events
                   (event_id, task_id, tenant_id, actor_id, event_type, created_at)
                   VALUES (?, ?, ?, ?, 'assigned', ?)""",
                (uuid4().hex, task_id, tenant_id, actor_id, now),
            )
            row = connection.execute(
                "SELECT * FROM approval_tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
    return dict(row)


def fetch_approval_task_for_identity(
    database_path: Path, thread_id: str, identity: Any
) -> dict[str, Any] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.fetch_approval_task_for_identity(thread_id, identity)
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            """SELECT t.* FROM approval_tasks AS t
               JOIN tenant_users AS u ON u.tenant_id = t.tenant_id
                AND u.user_id = ? AND u.is_active = 1
               WHERE t.thread_id = ? AND t.tenant_id = ?
                 AND (t.approver_id = ? OR t.requester_id = ? OR t.actor_id = ?)""",
            (identity.user_id, thread_id, identity.tenant_id, identity.user_id,
             identity.user_id, identity.user_id),
        ).fetchone()
    return dict(row) if row else None


def list_assigned_approval_tasks(
    database_path: Path, identity: Any
) -> list[dict[str, Any]]:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.list_assigned_approval_tasks(identity)
    if identity.role != "approver":
        return []
    with closing(connect(database_path)) as connection:
        rows = connection.execute(
            """SELECT t.task_id, t.tenant_id, t.order_id, t.customer_id,
                      t.requester_id, t.actor_id, t.approver_id, t.status, t.created_at, t.thread_id,
                      t.resume_status, t.resume_attempts, t.resume_error_type
               FROM approval_tasks AS t JOIN tenant_users AS u
                ON u.tenant_id = t.tenant_id AND u.user_id = t.approver_id
                AND u.role = 'approver' AND u.is_active = 1
               WHERE t.tenant_id = ? AND t.approver_id = ? AND t.status = 'pending'
               ORDER BY t.created_at""",
            (identity.tenant_id, identity.user_id),
        ).fetchall()
    return [dict(row) for row in rows]


def decide_approval_task(
    database_path: Path, task_id: str, identity: Any, *, approved: bool, comment: str = ""
) -> dict[str, Any] | None:
    """Atomically consume one pending task assigned to the current approver."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.decide_approval_task(task_id, identity, approved=approved, comment=comment)
    status = "approved_demo" if approved else "rejected"
    decision = "approve" if approved else "reject"
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            row = connection.execute(
                """SELECT t.* FROM approval_tasks AS t JOIN tenant_users AS u
                   ON u.tenant_id = t.tenant_id AND u.user_id = ?
                   AND u.role = 'approver' AND u.is_active = 1
                   WHERE t.task_id = ? AND t.tenant_id = ? AND t.approver_id = ?
                     AND t.status = 'pending' AND t.requester_id <> ? AND t.actor_id <> ?""",
                (identity.user_id, task_id, identity.tenant_id, identity.user_id,
                 identity.user_id, identity.user_id),
            ).fetchone()
            if row is None:
                return None
            cursor = connection.execute(
                """UPDATE approval_tasks SET status = ?, decision = ?, decision_by = ?,
                   decision_at = ?, updated_at = ?, resume_status = 'recorded', resume_error_type = NULL
                   WHERE task_id = ? AND tenant_id = ?
                   AND approver_id = ? AND status = 'pending'""",
                (status, decision, identity.user_id, now, now, task_id,
                 identity.tenant_id, identity.user_id),
            )
            if cursor.rowcount != 1:
                return None
            connection.execute(
                """INSERT INTO approval_task_events
                   (event_id, task_id, tenant_id, actor_id, event_type, created_at, details_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (uuid4().hex, task_id, identity.tenant_id, identity.user_id,
                 "approved" if approved else "rejected", now,
                 json.dumps({"comment": comment} if comment else {}, ensure_ascii=False)),
            )
            result = connection.execute(
                "SELECT * FROM approval_tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
    return dict(result)


def begin_approval_resume(
    database_path: Path, task_id: str, identity: Any, *, stale_after_seconds: int = 60,
) -> dict[str, Any] | None:
    """Claim a persisted decision for graph resume; reclaim only stale in-flight attempts."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.begin_approval_resume(
            task_id, identity, stale_after_seconds=stale_after_seconds
        )
    now = datetime.now(timezone.utc)
    now_text = now.isoformat()
    stale_before = now.timestamp() - stale_after_seconds
    with closing(connect(database_path)) as connection:
        with connection:
            row = connection.execute(
                """SELECT t.* FROM approval_tasks t JOIN tenant_users u
                   ON u.tenant_id=t.tenant_id AND u.user_id=? AND u.role='approver' AND u.is_active=1
                   WHERE t.task_id=? AND t.tenant_id=? AND t.approver_id=? AND t.decision IS NOT NULL""",
                (identity.user_id, task_id, identity.tenant_id, identity.user_id),
            ).fetchone()
            if row is None or row["resume_status"] == "completed":
                return None
            if row["resume_status"] == "running":
                active = connection.execute(
                    """SELECT attempt_id, started_at FROM approval_resume_attempts
                       WHERE task_id=? AND tenant_id=? AND status='running'
                       ORDER BY started_at DESC LIMIT 1""",
                    (task_id, identity.tenant_id),
                ).fetchone()
                if active is not None:
                    try:
                        started = datetime.fromisoformat(active["started_at"]).timestamp()
                    except (TypeError, ValueError):
                        started = now.timestamp()
                    if started >= stale_before:
                        return None
                    connection.execute(
                        "UPDATE approval_resume_attempts SET status='failed', error_type='interrupted', finished_at=? WHERE attempt_id=? AND status='running'",
                        (now_text, active["attempt_id"]),
                    )
            attempt_id = uuid4().hex
            connection.execute(
                """UPDATE approval_tasks SET resume_status='running', resume_attempts=resume_attempts+1,
                   resume_error_type=NULL, updated_at=? WHERE task_id=? AND tenant_id=? AND approver_id=?""",
                (now_text, task_id, identity.tenant_id, identity.user_id),
            )
            connection.execute(
                """INSERT INTO approval_resume_attempts
                   (attempt_id, task_id, tenant_id, actor_id, status, started_at)
                   VALUES (?, ?, ?, ?, 'running', ?)""",
                (attempt_id, task_id, identity.tenant_id, identity.user_id, now_text),
            )
            result = dict(row)
            result.update(resume_status="running", resume_attempts=int(row["resume_attempts"] or 0) + 1)
            result["resume_attempt_id"] = attempt_id
            return result


def finish_approval_resume(
    database_path: Path, task_id: str, attempt_id: str, identity: Any, *,
    succeeded: bool, error_type: str | None = None,
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.finish_approval_resume(
            task_id, attempt_id, identity, succeeded=succeeded, error_type=error_type
        )
    now = datetime.now(timezone.utc).isoformat()
    status = "completed" if succeeded else "failed"
    with closing(connect(database_path)) as connection:
        with connection:
            updated = connection.execute(
                """UPDATE approval_resume_attempts SET status=?, error_type=?, finished_at=?
                   WHERE attempt_id=? AND task_id=? AND tenant_id=? AND actor_id=? AND status='running'""",
                (status, error_type, now, attempt_id, task_id, identity.tenant_id, identity.user_id),
            )
            if updated.rowcount != 1:
                return False
            connection.execute(
                """UPDATE approval_tasks SET resume_status=?, resume_error_type=?, updated_at=?
                   WHERE task_id=? AND tenant_id=? AND approver_id=?""",
                (status, error_type, now, task_id, identity.tenant_id, identity.user_id),
            )
    return True


def recover_approval_resume_completion(
    database_path: Path, task_id: str, identity: Any,
) -> bool:
    """Reconcile a consumed LangGraph checkpoint after a lost HTTP/process response."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.recover_approval_resume_completion(task_id, identity)
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            task = connection.execute(
                """SELECT 1 FROM approval_tasks t JOIN tenant_users u
                   ON u.tenant_id=t.tenant_id AND u.user_id=? AND u.role='approver' AND u.is_active=1
                   WHERE t.task_id=? AND t.tenant_id=? AND t.approver_id=? AND t.decision IS NOT NULL""",
                (identity.user_id, task_id, identity.tenant_id, identity.user_id),
            ).fetchone()
            if task is None:
                return False
            connection.execute(
                """UPDATE approval_resume_attempts SET status='completed', error_type=NULL, finished_at=?
                   WHERE task_id=? AND tenant_id=? AND status='running'""",
                (now, task_id, identity.tenant_id),
            )
            connection.execute(
                """UPDATE approval_tasks SET resume_status='completed', resume_error_type=NULL, updated_at=?
                   WHERE task_id=? AND tenant_id=? AND approver_id=?""",
                (now, task_id, identity.tenant_id, identity.user_id),
            )
    return True


def list_approval_task_events(
    database_path: Path, thread_id: str, identity: Any,
) -> list[dict[str, Any]] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.list_approval_task_events(thread_id, identity)
    if identity.role != "approver":
        return None
    with closing(connect(database_path)) as connection:
        task = connection.execute(
            """SELECT task_id FROM approval_tasks WHERE thread_id=? AND tenant_id=? AND approver_id=?
               AND EXISTS (SELECT 1 FROM tenant_users WHERE tenant_id=? AND user_id=? AND role='approver' AND is_active=1)""",
            (thread_id, identity.tenant_id, identity.user_id, identity.tenant_id, identity.user_id),
        ).fetchone()
        if task is None:
            return None
        rows = connection.execute(
            """SELECT event_id AS id, event_type AS type, actor_id, created_at, details_json
               FROM approval_task_events WHERE task_id=? AND tenant_id=?
               ORDER BY created_at, id""",
            (task["task_id"], identity.tenant_id),
        ).fetchall()
        attempts = connection.execute(
            """SELECT attempt_id, actor_id, status, error_type, started_at, finished_at
               FROM approval_resume_attempts WHERE task_id=? AND tenant_id=?
               ORDER BY started_at, attempt_id""",
            (task["task_id"], identity.tenant_id),
        ).fetchall()
    events = [
        {**dict(row), "details": json.loads(row["details_json"] or "{}")}
        for row in rows
    ]
    for attempt in attempts:
        common = {"actor_id": attempt["actor_id"], "attempt_id": attempt["attempt_id"]}
        events.append({"id": f"{attempt['attempt_id']}:started", "type": "resume_started",
                       "actor_id": attempt["actor_id"], "created_at": attempt["started_at"],
                       "details": common})
        if attempt["finished_at"]:
            events.append({"id": f"{attempt['attempt_id']}:finished", "type": f"resume_{attempt['status']}",
                           "actor_id": attempt["actor_id"], "created_at": attempt["finished_at"],
                           "details": {**common, "error_type": attempt["error_type"]}})
    return sorted(events, key=lambda event: (event["created_at"], event["id"]))


def assign_approval_task(
    database_path: Path, task_id: str, admin: Any, approver_id: str
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.assign_approval_task(task_id, admin, approver_id)
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            admin_row = connection.execute(
                """SELECT 1 FROM tenant_users WHERE tenant_id = ? AND user_id = ?
                   AND role = 'admin' AND is_active = 1""",
                (admin.tenant_id, admin.user_id),
            ).fetchone()
            approver = connection.execute(
                """SELECT 1 FROM tenant_users WHERE tenant_id = ? AND user_id = ?
                   AND role = 'approver' AND is_active = 1""",
                (admin.tenant_id, approver_id),
            ).fetchone()
            if admin_row is None or approver is None:
                return False
            cursor = connection.execute(
                """UPDATE approval_tasks SET approver_id = ?, updated_at = ?
                   WHERE task_id = ? AND tenant_id = ? AND status = 'pending'
                     AND requester_id <> ? AND actor_id <> ?""",
                (approver_id, now, task_id, admin.tenant_id, approver_id, approver_id),
            )
            if cursor.rowcount != 1:
                return False
            connection.execute(
                """INSERT INTO approval_task_events
                   (event_id, task_id, tenant_id, actor_id, event_type, created_at, details_json)
                   VALUES (?, ?, ?, ?, 'assigned', ?, ?)""",
                (uuid4().hex, task_id, admin.tenant_id, admin.user_id, now,
                 json.dumps({"approver_id": approver_id})),
            )
    return True


def create_agent_run(
    database_path: Path, run_id: str, trace_id: str, user_id: str, tenant_id: str
) -> None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.create_agent_run(run_id, trace_id, user_id, tenant_id)
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            connection.execute(
                """INSERT INTO agent_runs
                   (run_id, trace_id, user_id, tenant_id, status, started_at)
                   VALUES (?, ?, ?, ?, 'running', ?)""",
                (run_id, trace_id, user_id, tenant_id, now),
            )


def update_agent_run(
    database_path: Path,
    run_id: str,
    identity: Any,
    *,
    status: str,
    intent: str | None = None,
    error_type: str | None = None,
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.update_agent_run(
            run_id, identity, status=status, intent=intent, error_type=error_type
        )
    if status not in {"running", "pending", "completed", "failed"}:
        raise ValueError("invalid demo run status")
    finished_at = None if status == "running" else datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                """UPDATE agent_runs SET status = ?, intent = COALESCE(?, intent),
                   error_type = ?, finished_at = ?
                   WHERE run_id = ? AND tenant_id = ? AND user_id = ?""",
                (status, intent, error_type, finished_at, run_id,
                 identity.tenant_id, identity.user_id),
            )
    return cursor.rowcount == 1


def update_agent_run_system(
    database_path: Path, run_id: str, tenant_id: str, *, status: str,
    intent: str | None = None, error_type: str | None = None,
) -> bool:
    """Trusted workflow callback; never accept identity data from an API payload."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.update_agent_run_system(
            run_id, tenant_id, status=status, intent=intent, error_type=error_type
        )
    if status not in {"running", "pending", "completed", "failed"}:
        raise ValueError("invalid demo run status")
    finished_at = None if status == "running" else datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                """UPDATE agent_runs SET status = ?, intent = COALESCE(?, intent),
                   error_type = ?, finished_at = ? WHERE run_id = ? AND tenant_id = ?""",
                (status, intent, error_type, finished_at, run_id, tenant_id),
            )
    return cursor.rowcount == 1


def fetch_agent_run(
    database_path: Path, run_id: str, identity: Any
) -> dict[str, Any] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.fetch_agent_run(run_id, identity)
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            "SELECT * FROM agent_runs WHERE run_id = ? AND tenant_id = ? AND user_id = ?",
            (run_id, identity.tenant_id, identity.user_id),
        ).fetchone()
    return dict(row) if row else None


def list_agent_runs(database_path: Path, identity: Any, *, limit: int = 50) -> list[dict[str, Any]]:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.list_agent_runs(identity, limit=limit)
    with closing(connect(database_path)) as connection:
        rows = connection.execute(
            """SELECT run_id, trace_id, user_id, tenant_id, intent, status, error_type,
                      started_at, finished_at, is_demo
               FROM agent_runs WHERE tenant_id=? AND user_id=?
               ORDER BY started_at DESC LIMIT ?""",
            (identity.tenant_id, identity.user_id, max(1, min(limit, 200))),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_agent_run(database_path: Path, run_id: str, tenant_id: str) -> bool:
    """Tenant-scoped cleanup for demo/test runs; never exposed as an API route."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.delete_agent_run(run_id, tenant_id)
    with closing(connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                "DELETE FROM agent_runs WHERE run_id = ? AND tenant_id = ? AND is_demo = 1",
                (run_id, tenant_id),
            )
    return cursor.rowcount == 1


def reserve_aftersale_request(
    database_path: Path,
    *,
    request_id: str,
    tenant_id: str,
    user_id: str,
    actor_id: str,
    customer_id: str,
    order_id: str,
    platform: str,
    reason: str,
    idempotency_key: str,
) -> tuple[dict[str, Any], bool]:
    """Create a tenant-scoped intent once; return (record, created_now)."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.reserve_aftersale_request(
            request_id=request_id, tenant_id=tenant_id, user_id=user_id,
            actor_id=actor_id, customer_id=customer_id, order_id=order_id,
            platform=platform, reason=reason, idempotency_key=idempotency_key,
        )
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                """INSERT OR IGNORE INTO aftersale_requests
                   (request_id, tenant_id, user_id, actor_id, customer_id, order_id, platform, reason,
                    idempotency_key, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'submitting', ?, ?)""",
                (request_id, tenant_id, user_id, actor_id, customer_id, order_id, platform, reason,
                 idempotency_key, now, now),
            )
            created_now = cursor.rowcount == 1
            row = connection.execute(
                """SELECT * FROM aftersale_requests
                   WHERE tenant_id = ? AND idempotency_key = ?""",
                (tenant_id, idempotency_key),
            ).fetchone()
    if row is None:
        raise RuntimeError("aftersale request reservation failed")
    result = dict(row)
    # Older rows predate actor/customer audit columns. Their NULL means
    # "unknown historically", not a conflicting value for a retry.
    strict_fields = {
        "user_id": user_id,
        "order_id": order_id,
        "platform": platform,
        "reason": reason,
    }
    nullable_audit_fields = {
        "actor_id": actor_id,
        "customer_id": customer_id,
    }
    conflicts = any(result[field] != value for field, value in strict_fields.items())
    conflicts = conflicts or any(
        result[field] is not None and result[field] != value
        for field, value in nullable_audit_fields.items()
    )
    if conflicts:
        raise AftersaleIdempotencyConflict("Idempotency key already used for another request")
    return result, created_now


def update_aftersale_request(
    database_path: Path,
    request_id: str,
    identity: Any,
    *,
    status: str,
    platform_aftersale_id: str | None = None,
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.update_aftersale_request(
            request_id, identity, status=status,
            platform_aftersale_id=platform_aftersale_id,
        )
    if status not in {"submitting", "pending_demo", "failed"}:
        raise ValueError("invalid demo aftersale status")
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                """UPDATE aftersale_requests SET status = ?,
                   platform_aftersale_id = COALESCE(?, platform_aftersale_id), updated_at = ?
                   WHERE request_id = ? AND tenant_id = ? AND actor_id = ?""",
                (status, platform_aftersale_id, now, request_id,
                 identity.tenant_id, identity.user_id),
            )
    return cursor.rowcount == 1


def fetch_aftersale_request(
    database_path: Path, request_id: str, identity: Any
) -> dict[str, Any] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.fetch_aftersale_request(request_id, identity)
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            """SELECT r.* FROM aftersale_requests AS r
               JOIN tenant_users AS u ON u.tenant_id = r.tenant_id
                AND u.user_id = ? AND u.is_active = 1
               WHERE r.request_id = ? AND r.tenant_id = ? AND (
                 r.user_id = ? OR
                 (u.role = 'customer' AND u.customer_id = r.customer_id) OR
                 (u.role = 'service' AND EXISTS (
                    SELECT 1 FROM service_customer_grants AS g
                    WHERE g.tenant_id = r.tenant_id AND g.service_user_id = u.user_id
                      AND g.customer_id = r.customer_id AND g.is_active = 1
                 ))
               )""",
            (identity.user_id, request_id, identity.tenant_id, identity.user_id),
        ).fetchone()
    return dict(row) if row else None


def process_mockshop_webhook(
    database_path: Path,
    *,
    event_id: str,
    event_type: str,
    tenant_id: str,
    store_id: str,
    order_id: str,
    customer_id: str,
    platform_status: str,
    occurred_at: str,
    payload_sha256: str,
) -> tuple[dict[str, Any], bool]:
    """Atomically deduplicate an event and update the latest normalized source state."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.process_mockshop_webhook(
            event_id=event_id, event_type=event_type, tenant_id=tenant_id,
            store_id=store_id, order_id=order_id, customer_id=customer_id,
            platform_status=platform_status, occurred_at=occurred_at,
            payload_sha256=payload_sha256,
        )
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            existing = connection.execute(
                """SELECT * FROM webhook_events
                   WHERE platform = 'mock-shop' AND tenant_id = ? AND store_id = ? AND event_id = ?""",
                (tenant_id, store_id, event_id),
            ).fetchone()
            if existing:
                if existing["payload_sha256"] != payload_sha256:
                    raise WebhookEventConflict("Event id was already used for a different payload")
                state = connection.execute(
                    """SELECT * FROM platform_order_states WHERE platform = 'mock-shop'
                       AND tenant_id = ? AND store_id = ? AND order_id = ?""",
                    (tenant_id, store_id, order_id),
                ).fetchone()
                return (dict(state) if state else dict(existing)), False
            connection.execute(
                """INSERT INTO webhook_events
                   (platform, event_id, event_type, tenant_id, store_id, order_id,
                    payload_sha256, status, received_at)
                   VALUES ('mock-shop', ?, ?, ?, ?, ?, ?, 'processed', ?)""",
                (event_id, event_type, tenant_id, store_id, order_id, payload_sha256, now),
            )
            connection.execute(
                """INSERT INTO platform_order_states
                   (platform, order_id, tenant_id, store_id, customer_id,
                    platform_status, source_event_id, occurred_at, updated_at)
                   VALUES ('mock-shop', ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(platform, tenant_id, store_id, order_id) DO UPDATE SET
                     tenant_id=excluded.tenant_id, store_id=excluded.store_id,
                     customer_id=excluded.customer_id, platform_status=excluded.platform_status,
                     source_event_id=excluded.source_event_id, occurred_at=excluded.occurred_at,
                     updated_at=excluded.updated_at
                   WHERE excluded.occurred_at >= platform_order_states.occurred_at""",
                (order_id, tenant_id, store_id, customer_id, platform_status,
                 event_id, occurred_at, now),
            )
            state = connection.execute(
                """SELECT * FROM platform_order_states WHERE platform = 'mock-shop'
                   AND tenant_id = ? AND store_id = ? AND order_id = ?""",
                (tenant_id, store_id, order_id),
            ).fetchone()
            return dict(state), True


def fetch_platform_order_state(
    database_path: Path, order_id: str, tenant_id: str, store_id: str
) -> dict[str, Any] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.fetch_platform_order_state(order_id, tenant_id, store_id)
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            """SELECT * FROM platform_order_states
               WHERE platform = 'mock-shop' AND order_id = ? AND tenant_id = ? AND store_id = ?""",
            (order_id, tenant_id, store_id),
        ).fetchone()
    return dict(row) if row else None


def _ticket_scope(identity: Any) -> tuple[str, tuple[Any, ...]] | None:
    role = {"requester": "customer"}.get(identity.role, identity.role)
    if role == "customer" and identity.customer_id:
        return "t.customer_id = ?", (identity.customer_id,)
    if role == "service":
        return (
            "EXISTS (SELECT 1 FROM service_customer_grants g "
            "WHERE g.tenant_id=t.tenant_id AND g.service_user_id=? "
            "AND g.customer_id=t.customer_id AND g.is_active=1)",
            (identity.user_id,),
        )
    if role == "approver":
        return (
            "t.thread_id IS NOT NULL AND EXISTS (SELECT 1 FROM approval_tasks a "
            "WHERE a.tenant_id=t.tenant_id AND a.thread_id=t.thread_id "
            "AND a.approver_id=? AND a.status IN ('pending','approved','approved_demo','rejected'))",
            (identity.user_id,),
        )
    return None


def create_support_ticket(
    database_path: Path,
    identity: Any,
    *,
    subject: str,
    first_message: str | None = None,
    customer_id: str | None = None,
) -> dict[str, Any]:
    """Create a Ticket only for the authenticated customer's or service grant's scope."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.create_support_ticket(
            identity, subject=subject, first_message=first_message, customer_id=customer_id
        )
    role = {"requester": "customer"}.get(identity.role, identity.role)
    if role == "customer":
        if customer_id not in (None, identity.customer_id) or not identity.customer_id:
            raise PermissionError("Customer can only create a ticket for themselves")
        resolved_customer = identity.customer_id
    elif role == "service" and customer_id:
        resolved_customer = customer_id
    else:
        raise PermissionError("This role cannot create support tickets")

    ticket_id = uuid4().hex
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            membership = connection.execute(
                "SELECT role, is_active FROM tenant_users WHERE tenant_id=? AND user_id=?",
                (identity.tenant_id, identity.user_id),
            ).fetchone()
            if not membership or not membership["is_active"] or membership["role"] != role:
                raise PermissionError("Active tenant membership required")
            if role == "service" and connection.execute(
                """SELECT 1 FROM service_customer_grants WHERE tenant_id=?
                   AND service_user_id=? AND customer_id=? AND is_active=1""",
                (identity.tenant_id, identity.user_id, resolved_customer),
            ).fetchone() is None:
                raise PermissionError("Customer access grant required")
            if connection.execute(
                "SELECT 1 FROM customers WHERE tenant_id=? AND customer_id=? AND is_active=1",
                (identity.tenant_id, resolved_customer),
            ).fetchone() is None:
                raise LookupError("Customer not found")
            connection.execute(
                """INSERT INTO support_tickets
                   (ticket_id, tenant_id, customer_id, order_source, subject, status,
                    priority, created_at, updated_at)
                   VALUES (?, ?, ?, 'internal', ?, 'open', 'normal', ?, ?)""",
                (ticket_id, identity.tenant_id, resolved_customer, subject, now, now),
            )
            if first_message:
                connection.execute(
                    """INSERT INTO ticket_messages
                       (message_id, tenant_id, ticket_id, sender_id, sender_role, content, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (uuid4().hex, identity.tenant_id, ticket_id, identity.user_id, role,
                     first_message, now),
                )
            row = connection.execute(
                "SELECT * FROM support_tickets WHERE tenant_id=? AND ticket_id=?",
                (identity.tenant_id, ticket_id),
            ).fetchone()
    return dict(row)


def list_support_tickets(
    database_path: Path, identity: Any, *, status: str | None = None, limit: int = 50
) -> list[dict[str, Any]]:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.list_support_tickets(identity, status=status, limit=limit)
    scope = _ticket_scope(identity)
    if scope is None:
        raise PermissionError("This role cannot list support tickets")
    clause, values = scope
    query = "SELECT t.* FROM support_tickets t WHERE t.tenant_id=? AND " + clause
    params: list[Any] = [identity.tenant_id, *values]
    if status:
        query += " AND t.status=?"
        params.append(status)
    query += " ORDER BY t.updated_at DESC LIMIT ?"
    params.append(max(1, min(limit, 100)))
    with closing(connect(database_path)) as connection:
        rows = connection.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def ticket_metrics(
    database_path: Path, identity: Any, *, now: datetime | None = None
) -> dict[str, Any]:
    """Read-only ticket operation metrics, scoped to what this identity may see.

    The scope clause is the same one ``list_support_tickets`` uses, so the metrics can
    never count a ticket the caller could not open. Aggregation happens in
    ``ticket_metrics.compute_ticket_metrics``; this function only collects rows.
    """
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.ticket_metrics(identity, now=now)
    scope = _ticket_scope(identity)
    if scope is None:
        raise PermissionError("This role cannot list support tickets")
    clause, values = scope
    query = (
        "SELECT t.ticket_id, t.status, t.created_at, "
        "  (SELECT MIN(m.created_at) FROM ticket_messages m "
        "   WHERE m.tenant_id = t.tenant_id AND m.ticket_id = t.ticket_id "
        "     AND m.sender_role = 'customer') AS first_customer_message_at, "
        "  (SELECT MIN(m.created_at) FROM ticket_messages m "
        "   WHERE m.tenant_id = t.tenant_id AND m.ticket_id = t.ticket_id "
        "     AND m.sender_role IN ('service', 'agent')) AS first_response_at "
        "FROM support_tickets t WHERE t.tenant_id = ? AND " + clause
    )
    with closing(connect(database_path)) as connection:
        rows = connection.execute(query, (identity.tenant_id, *values)).fetchall()
    from support_agent.ticket_metrics import compute_ticket_metrics

    return compute_ticket_metrics((dict(row) for row in rows), now=now)


def ticket_run_links(
    database_path: Path, ticket_id: str, identity: Any
) -> dict[str, Any] | None:
    """Resolve every ``run_id`` on a ticket's messages. ``None`` = ticket not visible.

    Visibility uses ``fetch_support_ticket``'s scope, so this endpoint cannot describe a
    ticket the caller cannot open. The join is one query rather than one per message: a
    ticket with N messages would otherwise cost N lookups just to answer "does this id
    point at anything".
    """
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.ticket_run_links(ticket_id, identity)
    scope = _ticket_scope(identity)
    if scope is None:
        return None
    clause, values = scope
    with closing(connect(database_path)) as connection:
        owner = connection.execute(
            "SELECT t.ticket_id FROM support_tickets t WHERE t.tenant_id=? AND t.ticket_id=? AND "
            + clause,
            (identity.tenant_id, ticket_id, *values),
        ).fetchone()
        if owner is None:
            return None
        rows = [
            dict(row)
            for row in connection.execute(
                """SELECT m.message_id, m.sender_role, m.run_id, m.created_at AS message_created_at,
                          r.run_id AS resolved_run_id, r.user_id AS run_user_id,
                          r.trace_id AS run_trace_id, r.intent AS run_intent,
                          r.status AS run_status, r.started_at AS run_started_at,
                          r.finished_at AS run_finished_at
                   FROM ticket_messages m
                   LEFT JOIN agent_runs r
                     ON r.run_id = m.run_id AND r.tenant_id = m.tenant_id
                   WHERE m.tenant_id=? AND m.ticket_id=?
                   ORDER BY m.created_at, m.message_id""",
                (identity.tenant_id, ticket_id),
            ).fetchall()
        ]
    from support_agent.ticket_runs import summarize_ticket_runs

    return summarize_ticket_runs(
        rows, ticket_id=ticket_id, caller_user_id=identity.user_id
    )


def fetch_support_ticket(
    database_path: Path, ticket_id: str, identity: Any
) -> dict[str, Any] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.fetch_support_ticket(ticket_id, identity)
    scope = _ticket_scope(identity)
    if scope is None:
        return None
    clause, values = scope
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            "SELECT t.* FROM support_tickets t WHERE t.tenant_id=? AND t.ticket_id=? AND " + clause,
            (identity.tenant_id, ticket_id, *values),
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["messages"] = [
            dict(message) for message in connection.execute(
                """SELECT message_id, sender_id, sender_role, content, run_id, created_at
                   FROM ticket_messages WHERE tenant_id=? AND ticket_id=?
                   ORDER BY created_at, message_id""",
                (identity.tenant_id, ticket_id),
            ).fetchall()
        ]
    return result


def bind_support_ticket_thread(
    database_path: Path, ticket_id: str, identity: Any, thread_id: str
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.bind_support_ticket_thread(ticket_id, identity, thread_id)
    scope = _ticket_scope(identity)
    if scope is None or identity.role not in {"customer", "requester", "service"}:
        return False
    clause, values = scope
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                """UPDATE support_tickets AS t SET thread_id=COALESCE(thread_id, ?), updated_at=?
                   WHERE tenant_id=? AND ticket_id=? AND """ + clause +
                " AND (thread_id IS NULL OR thread_id=?)",
                (thread_id, now, identity.tenant_id, ticket_id, *values, thread_id),
            )
    return cursor.rowcount == 1


def append_support_ticket_message(
    database_path: Path, ticket_id: str, identity: Any, *, content: str, run_id: str | None = None,
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.append_support_ticket_message(
            ticket_id, identity, content=content, run_id=run_id
        )
    scope = _ticket_scope(identity)
    role = {"requester": "customer"}.get(identity.role, identity.role)
    if scope is None or role not in {"customer", "service"}:
        return False
    clause, values = scope
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            row = connection.execute(
                "SELECT t.status FROM support_tickets t WHERE t.tenant_id=? AND t.ticket_id=? AND " + clause,
                (identity.tenant_id, ticket_id, *values),
            ).fetchone()
            if row is None or row["status"] in {"resolved", "closed"}:
                return False
            connection.execute(
                """INSERT INTO ticket_messages
                   (message_id, tenant_id, ticket_id, sender_id, sender_role, content, run_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (uuid4().hex, identity.tenant_id, ticket_id, identity.user_id, role,
                 content, run_id, now),
            )
            connection.execute(
                "UPDATE support_tickets SET updated_at=? WHERE tenant_id=? AND ticket_id=?",
                (now, identity.tenant_id, ticket_id),
            )
    return True


def append_agent_ticket_message(
    database_path: Path, ticket_id: str, tenant_id: str, *, content: str,
    thread_id: str, run_id: str,
) -> bool:
    """Trusted graph callback; tenant and Thread are supplied by authenticated request flow."""
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.append_agent_ticket_message(
            ticket_id, tenant_id, content=content, thread_id=thread_id, run_id=run_id
        )
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            ticket = connection.execute(
                "SELECT 1 FROM support_tickets WHERE tenant_id=? AND ticket_id=? AND thread_id=?",
                (tenant_id, ticket_id, thread_id),
            ).fetchone()
            if ticket is None:
                return False
            connection.execute(
                """INSERT INTO ticket_messages
                   (message_id, tenant_id, ticket_id, sender_role, content, run_id, created_at)
                   VALUES (?, ?, ?, 'agent', ?, ?, ?)""",
                (uuid4().hex, tenant_id, ticket_id, content, run_id, now),
            )
            connection.execute(
                "UPDATE support_tickets SET updated_at=? WHERE tenant_id=? AND ticket_id=?",
                (now, tenant_id, ticket_id),
            )
    return True


def set_agent_support_ticket_status(
    database_path: Path, ticket_id: str, tenant_id: str, thread_id: str, status: str
) -> bool:
    """Trusted graph/approval callback for the two agent-controlled wait states."""
    if status not in {"waiting_approval", "in_progress"}:
        raise ValueError("invalid agent Ticket status")
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.set_agent_support_ticket_status(
            ticket_id, tenant_id, thread_id, status
        )
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            cursor = connection.execute(
                """UPDATE support_tickets SET status=?, updated_at=?
                   WHERE tenant_id=? AND ticket_id=? AND thread_id=?
                     AND status IN ('open','in_progress','waiting_approval')""",
                (status, now, tenant_id, ticket_id, thread_id),
            )
    return cursor.rowcount == 1


def update_support_ticket_status(
    database_path: Path, ticket_id: str, identity: Any, status: str
) -> bool:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.update_support_ticket_status(ticket_id, identity, status)
    transitions = {
        "open": {"in_progress", "waiting_customer", "waiting_approval", "resolved", "closed"},
        "in_progress": {"waiting_customer", "waiting_approval", "resolved", "closed"},
        "waiting_customer": {"in_progress", "resolved", "closed"},
        "waiting_approval": {"in_progress", "resolved", "closed"},
        "resolved": {"open"},
        "closed": set(),
    }
    role = {"requester": "customer"}.get(identity.role, identity.role)
    if role != "service" or status not in transitions:
        return False
    scope = _ticket_scope(identity)
    if scope is None:
        return False
    clause, values = scope
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect(database_path)) as connection:
        with connection:
            row = connection.execute(
                "SELECT t.status FROM support_tickets t WHERE t.tenant_id=? AND t.ticket_id=? AND " + clause,
                (identity.tenant_id, ticket_id, *values),
            ).fetchone()
            if row is None or status not in transitions.get(row["status"], set()):
                return False
            cursor = connection.execute(
                "UPDATE support_tickets SET status=?, updated_at=? WHERE tenant_id=? AND ticket_id=? AND status=?",
                (status, now, identity.tenant_id, ticket_id, row["status"]),
            )
    return cursor.rowcount == 1


def fetch_webhook_event(
    database_path: Path, event_id: str, tenant_id: str, store_id: str
) -> dict[str, Any] | None:
    if _use_postgres():
        from support_agent import postgres_db

        return postgres_db.fetch_webhook_event(event_id, tenant_id, store_id)
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            """SELECT * FROM webhook_events
               WHERE platform = 'mock-shop' AND event_id = ? AND tenant_id = ? AND store_id = ?""",
            (event_id, tenant_id, store_id),
        ).fetchone()
    return dict(row) if row else None
