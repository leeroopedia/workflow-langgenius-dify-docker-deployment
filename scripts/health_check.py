#!/usr/bin/env python3
"""
Check the health of a running Dify Docker deployment.

Probes each Docker Compose service and the API HTTP endpoint, then
prints a status summary table.

Usage:
    python scripts/health_check.py
    python scripts/health_check.py --api-url http://dify.example.com
    python scripts/health_check.py --services api worker redis db_postgres
    python scripts/health_check.py --help
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.health.checker import CORE_SERVICES, ServiceStatus, run_all_checks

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
        "--api-url",
        type=str,
        default="http://localhost:80",
        help="Base URL for the Dify API (default: http://localhost:80)",
    )
    parser.add_argument(
        "--services",
        nargs="+",
        default=None,
        help=f"Specific services to check (default: {' '.join(CORE_SERVICES)})",
    )

    args = parser.parse_args()

    logger.info("=== Dify Deployment Health Check ===")
    results = run_all_checks(services=args.services, api_url=args.api_url)

    healthy_count = 0
    total = len(results)

    # Header
    print(f"\n{'Service':<20} {'Status':<12} {'Details'}")
    print("-" * 60)

    for r in results:
        if r.status == ServiceStatus.HEALTHY:
            status_str = "HEALTHY"
            healthy_count += 1
        elif r.status == ServiceStatus.UNHEALTHY:
            status_str = "UNHEALTHY"
        else:
            status_str = "UNKNOWN"

        print(f"{r.name:<20} {status_str:<12} {r.message}")

    print("-" * 60)
    print(f"Total: {healthy_count}/{total} healthy\n")

    if healthy_count < total:
        logger.warning("Some services are not healthy")
        sys.exit(1)
    else:
        logger.info("All services are healthy")


if __name__ == "__main__":
    main()
