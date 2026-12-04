"""Run migration and custom-format backup recovery in a disposable PostgreSQL DB.

The script never downgrades the configured application database. It creates a
uniquely named temporary database on the same server, exercises it, and drops
only that generated database in a finally block.
"""

from __future__ import annotations

import os
import re
import runpy
import subprocess
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url


def _identifier(value: str) -> str:
    if not re.fullmatch(r"esa25_verify_[a-f0-9]{10}", value):
        raise ValueError("Unexpected temporary database identifier")
    return f'"{value}"'


def _run_pg_tool(
    args: list[str], *, dump: bytes | None = None, database_url: URL
) -> bytes:
    container = os.getenv("V25_PG_DOCKER_CONTAINER")
    user = os.getenv("V25_PG_USER")
    if container:
        if not user:
            raise RuntimeError("V25_PG_USER is required with Docker-based pg tools")
        common = ["docker", "exec"]
        if dump is not None:
            common.append("-i")
        common.extend(["--env", f"PGUSER={user}", container])
        command_args = [*common, *args]
        if os.name == "nt":
            command_line = subprocess.list2cmdline(command_args)
            command_args = ["cmd.exe", "/d", "/c", command_line]
        result = subprocess.run(
            command_args, input=dump, capture_output=True, check=False
        )
    else:
        env = os.environ.copy()
        env.update({
            "PGHOST": str(database_url.host or "localhost"),
            "PGPORT": str(database_url.port or 5432),
            "PGUSER": str(database_url.username or ""),
            "PGDATABASE": str(database_url.database or ""),
        })
        if database_url.password:
            env["PGPASSWORD"] = database_url.password
        result = subprocess.run(
            args, input=dump, capture_output=True, check=False, env=env
        )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace")[-2000:]
        raise RuntimeError(f"PostgreSQL utility failed ({args[0]}): {detail}")
    return result.stdout


def _create_database(admin_engine, name: str) -> None:
    with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(f"CREATE DATABASE {_identifier(name)} TEMPLATE template0"))


def _drop_database(admin_engine, name: str) -> None:
    with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {_identifier(name)} WITH (FORCE)"))


def _alembic_config() -> Config:
    return Config(os.path.join(os.getcwd(), "alembic.ini"))


def _base_snapshot(engine) -> tuple[tuple[str, ...], str | None]:
    with engine.connect() as conn:
        tables = tuple(sorted(conn.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
        )).scalars()))
        revision = conn.execute(text(
            "SELECT to_regclass('public.alembic_version')"
        )).scalar_one()
        version = None
        if revision:
            version = conn.execute(text(
                "SELECT version_num FROM public.alembic_version"
            )).scalar_one_or_none()
    return tables, version


def verify() -> None:
    base_value = os.getenv("DATABASE_URL")
    if not base_value:
        raise SystemExit("DATABASE_URL is required")
    base_url = make_url(base_value)
    if base_url.database != "esa25":
        raise SystemExit("Refusing to run: DATABASE_URL must target the dedicated esa25 database")

    admin_url = base_url.set(database="postgres")
    admin_engine = create_engine(admin_url, pool_pre_ping=True)
    base_engine = create_engine(base_url, pool_pre_ping=True)
    base_snapshot = _base_snapshot(base_engine)

    database_name = f"esa25_verify_{uuid.uuid4().hex[:10]}"
    database_url: URL = base_url.set(database=database_name)
    database_url_text = database_url.render_as_string(hide_password=False)
    os.environ["DATABASE_URL"] = database_url_text
    os.environ["ALEMBIC_DATABASE_URL"] = database_url_text
    os.environ["V25_ORDER_STORAGE_BACKEND"] = "postgres"
    cfg = _alembic_config()
    database_created = False

    try:
        _create_database(admin_engine, database_name)
        database_created = True
        command.upgrade(cfg, "head")
        print("isolated_upgrade_head=PASS")

        seed_demo_data = runpy.run_path(
            os.path.join(os.getcwd(), "scripts", "seed_v25_demo.py")
        )["seed_demo_data"]
        seed_demo_data()
        seed_demo_data()
        database_engine = create_engine(database_url, pool_pre_ping=True)
        with database_engine.connect() as conn:
            fixture_count = conn.execute(text("SELECT count(*) FROM tenants")).scalar_one()
            assert fixture_count >= 2
        database_engine.dispose()
        print(f"idempotent_seed=PASS tenants={fixture_count}")

        dump = _run_pg_tool([
            "pg_dump", "--format=custom", "--no-owner", "--no-acl",
            "--dbname", database_name,
        ], database_url=database_url)
        if len(dump) < 1024:
            raise RuntimeError("PostgreSQL backup artifact is unexpectedly small")
        print(f"custom_backup_created=PASS bytes={len(dump)}")

        command.downgrade(cfg, "base")
        after_downgrade = create_engine(database_url, pool_pre_ping=True)
        with after_downgrade.connect() as conn:
            table_names = set(inspect(conn).get_table_names())
            assert "tenants" not in table_names
        after_downgrade.dispose()
        print("isolated_downgrade_base=PASS")

        command.upgrade(cfg, "head")
        command.check(cfg)
        print("isolated_reupgrade_head_and_drift_check=PASS")

        _drop_database(admin_engine, database_name)
        database_created = False
        _create_database(admin_engine, database_name)
        database_created = True
        _run_pg_tool([
            "pg_restore", "--exit-on-error", "--clean", "--if-exists",
            "--no-owner", "--no-acl", "--dbname", database_name,
        ], dump=dump, database_url=database_url)
        restored_engine = create_engine(database_url, pool_pre_ping=True)
        with restored_engine.connect() as conn:
            revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            restored_count = conn.execute(text("SELECT count(*) FROM tenants")).scalar_one()
            table_names = set(inspect(conn).get_table_names())
        restored_engine.dispose()
        assert revision and restored_count == fixture_count and "orders" in table_names
        print(f"backup_restore=PASS tenants={restored_count}")
        assert _base_snapshot(base_engine) == base_snapshot
        print("configured_esa25_public_schema=UNCHANGED")
    finally:
        if database_created:
            _drop_database(admin_engine, database_name)
        admin_engine.dispose()
        base_engine.dispose()


if __name__ == "__main__":
    verify()
