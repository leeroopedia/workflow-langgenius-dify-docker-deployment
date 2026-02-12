#!/usr/bin/env python3
"""
Upgrade an existing Dify Docker Compose deployment.

Performs the upgrade workflow:
1. Synchronize environment variables (.env.example -> .env)
2. Pull new Docker images
3. Restart services with Docker Compose
4. Verify deployment health

Usage:
    python scripts/upgrade.py
    python scripts/upgrade.py --docker-dir /opt/dify/docker
    python scripts/upgrade.py --skip-pull --dry-run
    python scripts/upgrade.py --help
"""

import argparse
import logging
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.env_sync.sync import parse_env_file, sync_env
from src.health.checker import ServiceStatus, run_all_checks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def step_sync_env(docker_dir: Path, env_file: Path) -> None:
    """Step 1: Synchronize environment variables.

    Args:
        docker_dir: Directory containing .env.example.
        env_file: Path to the user's .env file.
    """
    logger.info("Step 1: Synchronizing environment variables")

    example_path = docker_dir / ".env.example"
    if not example_path.exists():
        bundled = Path(__file__).resolve().parent.parent / "config" / ".env.example"
        if bundled.exists():
            example_path = bundled
        else:
            logger.error("No .env.example found")
            sys.exit(1)

    if not env_file.exists():
        logger.error(".env file not found at %s — is Dify deployed?", env_file)
        sys.exit(1)

    result = sync_env(env_file, example_path, backup=True)

    if result.backup_path:
        logger.info("Backup created: %s", result.backup_path)
    if result.added:
        logger.info("New variables added (%d): %s", len(result.added), ", ".join(result.added))
    else:
        logger.info("No new variables to add")
    if result.removed:
        logger.warning(
            "Variables removed from template (%d): %s",
            len(result.removed),
            ", ".join(result.removed),
        )
    logger.info("Preserved %d existing variable values", len(result.preserved))


def step_pull_images(docker_dir: Path, dry_run: bool = False) -> None:
    """Step 2: Pull the latest Docker images.

    Args:
        docker_dir: Directory containing docker-compose.yaml.
        dry_run: If ``True``, print the command without executing.
    """
    logger.info("Step 2: Pulling latest Docker images")
    cmd = ["docker", "compose", "pull"]

    if dry_run:
        logger.info("[DRY RUN] Would execute: %s", " ".join(cmd))
        return

    try:
        subprocess.run(cmd, cwd=docker_dir, check=True)
        logger.info("Images pulled successfully")
    except subprocess.CalledProcessError as exc:
        logger.error("Failed to pull images (exit code %d)", exc.returncode)
        sys.exit(exc.returncode)


def step_restart_services(docker_dir: Path, env_file: Path, dry_run: bool = False) -> None:
    """Step 3: Restart Docker Compose services.

    Args:
        docker_dir: Directory containing docker-compose.yaml.
        env_file: Path to the .env file.
        dry_run: If ``True``, print the command without executing.
    """
    logger.info("Step 3: Restarting services")

    env_vars = parse_env_file(env_file)
    vector_store = env_vars.get("VECTOR_STORE", "weaviate")
    db_type = env_vars.get("DB_TYPE", "postgresql")

    profiles = [db_type, vector_store]
    profile_flags = []
    for p in profiles:
        if p:
            profile_flags.extend(["--profile", p])

    cmd = ["docker", "compose", "--env-file", str(env_file)] + profile_flags + ["up", "-d"]

    if dry_run:
        logger.info("[DRY RUN] Would execute: %s", " ".join(cmd))
        return

    try:
        subprocess.run(cmd, cwd=docker_dir, check=True)
        logger.info("Services restarted successfully")
    except subprocess.CalledProcessError as exc:
        logger.error("Failed to restart services (exit code %d)", exc.returncode)
        sys.exit(exc.returncode)


def step_verify_health(api_url: str) -> None:
    """Step 4: Verify deployment health after upgrade.

    Args:
        api_url: Base URL for the Dify API health endpoint.
    """
    logger.info("Step 4: Verifying deployment health")
    results = run_all_checks(api_url=api_url)
    unhealthy = [r for r in results if r.status != ServiceStatus.HEALTHY]

    for r in results:
        icon = "OK" if r.status == ServiceStatus.HEALTHY else "FAIL"
        logger.info("  [%s] %s — %s", icon, r.name, r.message)

    if unhealthy:
        logger.warning("%d service(s) are not healthy", len(unhealthy))
        logger.info("Database migrations run automatically when MIGRATION_ENABLED=true.")
        logger.info("Check logs with: docker compose logs -f api worker")
    else:
        logger.info("All services are healthy after upgrade")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--docker-dir",
        type=Path,
        default=Path.cwd(),
        help="Path to the directory containing docker-compose.yaml (default: cwd)",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=None,
        help="Path to .env file (default: <docker-dir>/.env)",
    )
    parser.add_argument(
        "--api-url",
        type=str,
        default="http://localhost:80",
        help="Base URL for health check probes (default: http://localhost:80)",
    )
    parser.add_argument(
        "--skip-pull",
        action="store_true",
        help="Skip pulling new Docker images",
    )
    parser.add_argument(
        "--skip-health-check",
        action="store_true",
        help="Skip post-upgrade health verification",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without executing them",
    )

    args = parser.parse_args()
    env_file = args.env_file or (args.docker_dir / ".env")

    logger.info("=== Dify Deployment Upgrade ===")

    # Step 1: Sync environment
    step_sync_env(args.docker_dir, env_file)

    # Step 2: Pull images
    if not args.skip_pull:
        step_pull_images(args.docker_dir, dry_run=args.dry_run)

    # Step 3: Restart services
    step_restart_services(args.docker_dir, env_file, dry_run=args.dry_run)

    # Step 4: Verify health
    if not args.skip_health_check and not args.dry_run:
        step_verify_health(args.api_url)

    logger.info("=== Upgrade complete ===")


if __name__ == "__main__":
    main()
