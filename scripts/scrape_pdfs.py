#!/usr/bin/env python3
"""Scrape PDFs from qanoon.om with resume support."""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from qanoon_om import QanoonOMClient
from qanoon_om.scrape_state import ScrapeState

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape PDFs from qanoon.om",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("Omani_Qanoon"),
        help="Output directory (default: Omani_Qanoon)",
    )
    parser.add_argument(
        "--per-page",
        type=int,
        default=100,
        help="Posts per page (default: 100)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from last checkpoint",
    )
    parser.add_argument(
        "--reset-state",
        action="store_true",
        help="Reset scrape state and start fresh",
    )
    parser.add_argument(
        "--pdf-timeout",
        type=float,
        default=15.0,
        help="Per-PDF download timeout in seconds (default: 15.0)",
    )
    return parser.parse_args()


async def run_scrape(
    output_dir: Path,
    per_page: int,
    verbose: bool,
    resume: bool,
    reset_state: bool,
    pdf_timeout: float,
) -> None:
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    state = ScrapeState()
    state.init_db()

    if reset_state:
        logger.info("Resetting scrape state...")
        state.reset()

    logger.info("Starting PDF scrape to: %s", output_dir.absolute())
    logger.info("PDF timeout: %.1fs", pdf_timeout)

    async with QanoonOMClient() as client:
        total_posts = await client.get_total_posts()
        total_pages = await client.get_total_pages(per_page=per_page)
        logger.info("Found %d posts across %d pages", total_posts, total_pages)

        successful, failed = await client.scrape_pdfs_to_directory(
            output_dir=output_dir,
            per_page=per_page,
            state=state,
            verbose=verbose,
            pdf_timeout=pdf_timeout,
        )

    stats = state.get_stats()
    logger.info("=" * 50)
    logger.info("Scrape Complete!")
    logger.info("  Total: %d", stats["total"])
    logger.info("  Successful: %d", stats["completed"])
    logger.info("  Failed: %d", stats["failed"])


def main() -> None:
    args = parse_args()
    asyncio.run(
        run_scrape(
            output_dir=args.output,
            per_page=args.per_page,
            verbose=args.verbose,
            resume=args.resume,
            reset_state=args.reset_state,
            pdf_timeout=args.pdf_timeout,
        )
    )


if __name__ == "__main__":
    main()
