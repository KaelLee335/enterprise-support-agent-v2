"""Test isolation defaults.

The developer `.env` points at the shared PostgreSQL instance used for V2.5
manual verification (``V25_ORDER_STORAGE_BACKEND=postgres`` and a
``DATABASE_URL`` on 127.0.0.1:5433). ``support_agent.config`` calls
``load_dotenv()`` on import, so a plain ``pytest`` run picked that up and used
the persistent database instead of each test's ``tmp_path`` SQLite file. On
2026-12-04 that produced 117 errors plus one stale-state failure (order 2003
was already ``delivered`` from an earlier manual run).

Tests must not depend on ambient developer state, so the SQLite backend is
pinned here before ``support_agent.config`` is imported. ``load_dotenv`` does
not override variables that are already set, so these values win.

Tests that need PostgreSQL build their own engine/settings explicitly and are
unaffected. To run the whole suite against the ambient PostgreSQL setup on
purpose, set ``SUPPORT_AGENT_TEST_BACKEND=postgres``.
"""

from __future__ import annotations

import os

if os.getenv("SUPPORT_AGENT_TEST_BACKEND", "").strip().lower() != "postgres":
    os.environ["V25_ORDER_STORAGE_BACKEND"] = "sqlite"
    os.environ["DATABASE_URL"] = ""
    os.environ.setdefault("V25_RAG_STORAGE_BACKEND", "chroma")
