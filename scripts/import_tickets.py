"""Import the fictional ticket corpus into the demo database.

Default is a dry run: it validates every record and writes nothing. Pass ``--apply`` to
commit the insertable rows. The import is idempotent on ``(tenant_id, ticket_id)`` — a
second run reports ``skipped_present`` instead of duplicating, and a row that changed in
the corpus is reported as a conflict rather than overwritten.

Usage:
    python scripts/import_tickets.py                     # validate against the configured DB
    python scripts/import_tickets.py --apply             # write
    python scripts/import_tickets.py --database x.db --corpus y.jsonl --apply
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from support_agent.config import get_settings
from support_agent.ticket_import import CorpusError, import_tickets, load_corpus

DEFAULT_CORPUS = Path(__file__).resolve().parent.parent / "data" / "tickets" / "demo_tickets.jsonl"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--database", type=Path, default=None)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="commit the inserts; without it the run only validates and reports",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.database is None:
        # Only the settings-derived path needs the backend check: with an explicit
        # --database the SQLite file is named outright, so an ambient PostgreSQL setting
        # (the developer .env in this repo points at one) must not block the import.
        if settings.v25_order_storage_backend == "postgres":
            print(
                "refusing to import: the configured backend is PostgreSQL, so this "
                "importer has no SQLite file to target; pass --database explicitly if "
                "you really mean the local demo database",
                file=sys.stderr,
            )
            return 2
        database = Path(settings.database_path)
    else:
        database = args.database

    if not database.exists():
        print(f"refusing to import: no database at {database}", file=sys.stderr)
        return 2

    try:
        records = load_corpus(args.corpus)
    except (OSError, CorpusError) as error:
        print(f"corpus error: {error}", file=sys.stderr)
        return 2

    report = import_tickets(database, records, apply=args.apply)
    print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))

    if not args.apply and report.would_insert:
        print(
            f"dry run: {report.would_insert} row(s) would be inserted; re-run with --apply",
            file=sys.stderr,
        )
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
