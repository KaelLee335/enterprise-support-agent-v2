"""New PostgreSQL persistence foundation; legacy SQLite remains in ``db.py``."""

from support_agent.persistence.database import create_database_engine

__all__ = ["create_database_engine"]
