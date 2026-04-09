from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from scraper.config import get_settings
from scraper.hydrate import run_hydrate
from scraper.seed import run_seed


def configure_logging(log_dir: Path, level: int = logging.INFO) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "missinginms.log"

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(file_handler)
    root.addHandler(stream_handler)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="missinginms",
        description="Scrape the Mississippi missing persons repository into SQLite.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("seed", help="Seed case rows from listing pages.")

    hydrate_parser = subparsers.add_parser(
        "hydrate",
        help="Hydrate existing case rows from individual profile pages.",
    )
    hydrate_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only hydrate the first N unhydrated cases.",
    )

    both_parser = subparsers.add_parser(
        "seed-and-hydrate",
        help="Run both phases in sequence.",
    )
    both_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only hydrate the first N unhydrated cases after seeding.",
    )

    export_parser = subparsers.add_parser(
        "export",
        help="Export cases to CSV.",
    )
    export_parser.add_argument(
        "--output",
        type=str,
        default="/app/data/missing_persons.csv",
        help="Output CSV file path (default: /app/data/missing_persons.csv).",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_dir)

    log = logging.getLogger(__name__)
    log.info("Starting command: %s", args.command)

    if args.command == "seed":
        run_seed(settings)
        return

    if args.command == "hydrate":
        run_hydrate(settings, limit=args.limit)
        return

    if args.command == "seed-and-hydrate":
        run_seed(settings)
        run_hydrate(settings, limit=args.limit)
        return

    if args.command == "export":
        from scraper.db import export_to_csv, get_connection
        output_path = Path(args.output)
        conn = get_connection(settings)
        count = export_to_csv(conn, output_path)
        log.info("Exported %s rows to %s", count, output_path)
        return

    parser.error(f"Unknown command: {args.command}")


if __name__ == "__main__":
    main()