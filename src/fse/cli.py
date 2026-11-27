"""Command-line entry point.

Run with the local `.env` so the database credentials reach the process:

    uv run --env-file .env fse db init
    uv run --env-file .env fse load all
    uv run --env-file .env fse build core
    uv run --env-file .env fse build link
    uv run --env-file .env fse build spadl
"""

from __future__ import annotations

import argparse
import time

from fse.config import get_settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fse", description="Football Scouting & Valuation Engine")
    sub = parser.add_subparsers(dest="command")

    db = sub.add_parser("db", help="database management")
    db.add_argument("action", choices=["init"], help="init: apply sql/schema/*.sql (idempotent)")

    load = sub.add_parser("load", help="load source files into the raw schema (idempotent)")
    load.add_argument("source", choices=["wyscout", "transfermarkt", "all"])

    build = sub.add_parser("build", help="rebuild derived layers from raw (idempotent)")
    build.add_argument(
        "layer",
        choices=["core", "link", "spadl"],
        help="core: entity tables; link: Wyscout <-> Transfermarkt players; spadl: SPADL actions",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    from fse.db import apply_schema, connect

    settings = get_settings()
    with connect(settings) as conn:
        if args.command == "db":
            for name in apply_schema(conn):
                print(f"applied {name}")
        elif args.command == "load":
            from fse.ingest.transfermarkt import load_transfermarkt
            from fse.ingest.wyscout import load_wyscout

            start = time.monotonic()
            if args.source in ("wyscout", "all"):
                load_wyscout(conn, settings.data_root)
            if args.source in ("transfermarkt", "all"):
                load_transfermarkt(conn, settings.data_root)
            print(f"done in {time.monotonic() - start:.0f}s")
        elif args.command == "build":
            if args.layer == "core":
                from fse.etl import build_core

                for name in build_core(conn):
                    print(f"built {name}")
            elif args.layer == "spadl":
                from fse.etl.spadl import build_spadl

                start = time.monotonic()

                def progress(done: int, total: int) -> None:
                    if done % 250 == 0 or done == total:
                        print(f"  {done}/{total} matches ({time.monotonic() - start:.0f}s)")

                n_matches, n_actions = build_spadl(conn, progress)
                print(f"spadl: {n_actions:,} actions from {n_matches:,} matches")
            else:
                from fse.etl.link import build_links

                result = build_links(conn)
                print(f"team links: {len(result.team_links)}")
                print(f"player links: {len(result.links)}, review: {len(result.review)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
