#!/usr/bin/env python3
"""
Synchronize Dify .env file with .env.example after an upgrade.

This is a cross-platform Python alternative to Dify's dify-env-sync.sh
bash script. It merges new environment variables from .env.example into
your existing .env without overwriting custom values.

Usage:
    python scripts/env_sync.py
    python scripts/env_sync.py --env-file /opt/dify/docker/.env --example /opt/dify/docker/.env.example
    python scripts/env_sync.py --no-backup
    python scripts/env_sync.py --help
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.env_sync.sync import parse_env_file, sync_env

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=Path.cwd() / ".env",
        help="Path to the .env file (default: .env in cwd)",
    )
    parser.add_argument(
        "--example",
        type=Path,
        default=None,
        help="Path to .env.example (default: .env.example next to --env-file)",
    )
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="Skip creating a backup of .env before syncing",
    )

    args = parser.parse_args()

    example_path = args.example
    if example_path is None:
        example_path = args.env_file.parent / ".env.example"
        if not example_path.exists():
            # Fall back to bundled config
            bundled = Path(__file__).resolve().parent.parent / "config" / ".env.example"
            if bundled.exists():
                example_path = bundled

    logger.info("=== Dify Environment Sync ===")
    logger.info("Source: %s", example_path)
    logger.info("Target: %s", args.env_file)

    result = sync_env(args.env_file, example_path, backup=not args.no_backup)

    if result.backup_path:
        logger.info("Backup: %s", result.backup_path)

    # Summary
    logger.info("--- Synchronization Summary ---")

    if result.added:
        logger.info("Added %d new variable(s):", len(result.added))
        for var in result.added:
            logger.info("  + %s", var)
    else:
        logger.info("No new variables to add")

    logger.info("Preserved %d existing variable(s)", len(result.preserved))

    if result.removed:
        logger.warning("Removed from template %d variable(s):", len(result.removed))
        for var in result.removed:
            logger.warning("  - %s (still in your .env)", var)
    else:
        logger.info("No variables removed from template")

    # Show statistics
    current = parse_env_file(args.env_file)
    example = parse_env_file(example_path)
    logger.info("--- Statistics ---")
    logger.info("  .env variables:         %d", len(current))
    logger.info("  .env.example variables: %d", len(example))

    logger.info("=== Sync complete ===")


if __name__ == "__main__":
    main()
