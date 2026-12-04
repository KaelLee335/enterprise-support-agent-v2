"""Exercise the existing order API against PostgreSQL with isolated auth/checkpoints."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def verify() -> None:
    if not os.getenv("DATABASE_URL"):
        raise SystemExit("DATABASE_URL is required for the V2.5 API smoke check")
    temp_dir = tempfile.TemporaryDirectory(prefix="esa-v25-api-")
    root = Path(temp_dir.name)
    os.environ["DATABASE_PATH"] = str(root / "auth-only.sqlite")
    os.environ["CHECKPOINT_DB_PATH"] = str(root / "checkpoint-only.sqlite")
    os.environ["V25_ORDER_STORAGE_BACKEND"] = "postgres"

    from fastapi.testclient import TestClient
    from support_agent.main import app

    try:
        with TestClient(app) as client:
            response = client.get(
                "/orders/1001",
                headers={"Authorization": "Bearer demo-a-local-token"},
            )
            assert response.status_code == 200, response.text
            order = response.json()
            assert order["tenant_id"] == "demo-a"
            assert order["order_id"] == "1001"
            assert order["is_demo"] is True

            cross_tenant = client.get(
                "/orders/1001",
                headers={"Authorization": "Bearer demo-b-local-token"},
            )
            assert cross_tenant.status_code == 404, cross_tenant.text

            missing_auth = client.get("/orders/1001")
            assert missing_auth.status_code == 401, missing_auth.text
    finally:
        temp_dir.cleanup()
    print("FastAPI GET /orders/{order_id}: Postgres owner, tenant, and auth checks passed")


if __name__ == "__main__":
    verify()
