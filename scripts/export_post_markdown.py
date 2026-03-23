#!/usr/bin/env python3

import argparse
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from qanoon_om import QanoonOMClient
from qanoon_om.post_markdown_exporter import PostMarkdownExporter
from qanoon_om.post_markdown_state import PostMarkdownState

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export WordPress post HTML content to Markdown",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=Path("new_database.db"),
        help="SQLite output database (default: new_database.db)",
    )
    parser.add_argument(
        "--per-page",
        type=int,
        default=100,
        help="Posts per page (default: 100)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=100,
        help="Thread worker count (default: 100)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )
    parser.add_argument(
        "--reset-state",
        action="store_true",
        help="Reset export state and start fresh",
    )
    return parser.parse_args()


async def run_export(
    db_path: Path,
    per_page: int,
    workers: int,
    verbose: bool,
    reset_state: bool,
) -> None:
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    state = PostMarkdownState(db_path=db_path)
    state.init_db()

    if reset_state:
        logger.info("Resetting markdown export state...")
        state.reset()

    logger.info("Starting markdown export to: %s", state.db_path.absolute())
    logger.info("Thread workers: %d", workers)

    async with QanoonOMClient() as client:
        total_posts = await client.get_total_posts()
        total_pages = await client.get_total_pages(per_page=per_page)
        logger.info("Found %d posts across %d pages", total_posts, total_pages)

        exporter = PostMarkdownExporter(
            client=client,
            state=state,
            max_workers=workers,
        )
        run_stats = await exporter.export(per_page=per_page, verbose=verbose)

    db_stats = state.get_stats()
    logger.info("=" * 50)
    logger.info("Markdown Export Complete!")
    logger.info("  Run Total: %d", run_stats.total_posts)
    logger.info("  Run Successful: %d", run_stats.completed)
    logger.info("  Run Failed: %d", run_stats.failed)
    logger.info("  Run Skipped: %d", run_stats.skipped)
    logger.info("  Database Total: %d", db_stats["total"])
    logger.info("  Database Completed: %d", db_stats["completed"])
    logger.info("  Database Failed: %d", db_stats["failed"])


def main() -> None:
    args = parse_args()
    asyncio.run(
        run_export(
            db_path=args.db_path,
            per_page=args.per_page,
            workers=args.workers,
            verbose=args.verbose,
            reset_state=args.reset_state,
        )
    )


if __name__ == "__main__":
    main()
