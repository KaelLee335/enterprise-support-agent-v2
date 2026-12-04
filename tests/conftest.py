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

``pyproject.toml`` pins ``--basetemp=.pytest-tmp`` so ``tmp_path`` never lands in
a sandbox-restricted system temp directory. pytest wipes that directory at
session start, so two concurrent runs destroy each other's ``tmp_path`` trees:
on 2026-12-04 a second run started while a first was in flight and turned 119
tests into setup errors (``FileNotFoundError`` on directories the other session
had just deleted). The basetemp is therefore suffixed with the process id
before pytest's ``tmp_path_factory`` resolves it, which gives every run its own
tree while keeping it inside the project.
"""

from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path

if os.getenv("SUPPORT_AGENT_TEST_BACKEND", "").strip().lower() != "postgres":
    os.environ["V25_ORDER_STORAGE_BACKEND"] = "sqlite"
    os.environ["DATABASE_URL"] = ""
    os.environ.setdefault("V25_RAG_STORAGE_BACKEND", "chroma")


_PER_RUN_BASETEMP = re.compile(r"\.pytest-tmp-(\d+)$")
_STALE_AFTER_SECONDS = 24 * 60 * 60


def pytest_configure(config) -> None:
    """Give each pytest process its own basetemp so concurrent runs cannot collide."""
    basetemp = getattr(config.option, "basetemp", None)
    if not basetemp:
        return

    path = Path(str(basetemp))
    if _PER_RUN_BASETEMP.search(path.name):
        return

    config.option.basetemp = str(path.with_name(f"{path.name}-{os.getpid()}"))

    # Best-effort cleanup of trees left behind by runs that are long gone.
    cutoff = time.time() - _STALE_AFTER_SECONDS
    try:
        for candidate in path.parent.glob(f"{path.name}-*"):
            if not _PER_RUN_BASETEMP.search(candidate.name):
                continue
            try:
                if candidate.stat().st_mtime < cutoff:
                    shutil.rmtree(candidate, ignore_errors=True)
            except OSError:
                continue
    except OSError:
        pass
