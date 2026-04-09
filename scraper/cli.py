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

    seed_parser = subparsers.add_parser("seed", help="Seed case rows from listing pages.")
    seed_parser.set_defaults(command="seed")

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
    hydrate_parser.set_defaults(command="hydrate")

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
    both_parser.set_defaults(command="seed-and-hydrate")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_dir)

    logging.getLogger(__name__).info("Starting command: %s", args.command)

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

    parser.error(f"Unknown command: {args.command}")


if __name__ == "__main__":
    main()