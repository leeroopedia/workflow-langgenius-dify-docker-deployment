#!/usr/bin/env python3
"""
Deploy Dify using Docker Compose.

Walks through the full deployment workflow:
1. Prepare environment configuration from .env.example
2. Select and configure a vector database backend
3. Validate configuration
4. Launch services via Docker Compose
5. Run post-deployment health checks

Usage:
    python scripts/deploy.py
    python scripts/deploy.py --vector-store qdrant --db-type postgresql
    python scripts/deploy.py --env-file /path/to/.env --skip-health-check
    python scripts/deploy.py --help
"""

import argparse
import logging
import shutil
import subprocess
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.compose_gen.generator import (
    generate_compose_command,
    get_compose_profiles,
    list_available_backends,
    validate_env_for_backend,
)
from src.env_sync.sync import parse_env_file, sync_env
from src.health.checker import ServiceStatus, run_all_checks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def step_prepare_env(docker_dir: Path, env_file: Path) -> dict[str, str]:
    """Step 1: Prepare environment configuration.

    Copies .env.example to .env if it doesn't exist, then parses the result.

    Args:
        docker_dir: Directory containing the Docker deployment files.
        env_file: Target .env file path.

    Returns:
        Parsed environment variables.
    """
    logger.info("Step 1: Preparing environment configuration")
    example_path = docker_dir / ".env.example"

    if not example_path.exists():
        # Fall back to bundled config
        bundled = Path(__file__).resolve().parent.parent / "config" / ".env.example"
        if bundled.exists():
            example_path = bundled
        else:
            logger.error("No .env.example found in %s or config/", docker_dir)
            sys.exit(1)

    if not env_file.exists():
        logger.info("Creating .env from %s", example_path)
        shutil.copy2(example_path, env_file)
    else:
        logger.info("Existing .env found at %s, synchronizing...", env_file)
        result = sync_env(env_file, example_path)
        if result.added:
            logger.info("Added %d new variables: %s", len(result.added), ", ".join(result.added))
        if result.removed:
            logger.warning(
                "Variables removed from template (still in your .env): %s",
                ", ".join(result.removed),
            )

    env_vars = parse_env_file(env_file)
    logger.info("Loaded %d environment variables", len(env_vars))
    return env_vars


def step_select_vector_db(env_vars: dict[str, str], vector_store: str | None) -> str:
    """Step 2: Select and validate vector database backend.

    Args:
        env_vars: Current environment variables.
        vector_store: Explicitly chosen backend, or ``None`` to read from env.

    Returns:
        The selected vector store name.
    """
    logger.info("Step 2: Selecting vector database backend")

    selected = vector_store or env_vars.get("VECTOR_STORE", "weaviate")
    available = list_available_backends()
    available_names = [b["name"] for b in available]

    if selected not in available_names:
        logger.error(
            "Unknown vector store '%s'. Available: %s",
            selected,
            ", ".join(available_names),
        )
        sys.exit(1)

    logger.info("Selected vector database: %s", selected)

    missing = validate_env_for_backend(env_vars, selected)
    if missing:
        logger.warning(
            "Missing env vars for %s: %s (defaults will be used)",
            selected,
            ", ".join(missing),
        )

    return selected


def step_launch_services(
    docker_dir: Path,
    vector_store: str,
    db_type: str,
    env_file: Path,
    dry_run: bool = False,
) -> None:
    """Step 4: Launch services with Docker Compose.

    Args:
        docker_dir: Directory containing docker-compose.yaml.
        vector_store: Chosen vector database backend.
        db_type: Relational database type.
        env_file: Path to the .env file.
        dry_run: If ``True``, print the command without executing it.
    """
    logger.info("Step 4: Launching services with Docker Compose")

    profiles = get_compose_profiles(vector_store, db_type)
    cmd = generate_compose_command(vector_store, db_type, env_file=str(env_file))
    logger.info("Compose command: %s", cmd)
    logger.info("Active profiles: %s", ", ".join(profiles))

    if dry_run:
        logger.info("[DRY RUN] Would execute: %s", cmd)
        return

    try:
        subprocess.run(
            cmd.split(),
            cwd=docker_dir,
            check=True,
        )
        logger.info("Docker Compose services started successfully")
    except subprocess.CalledProcessError as exc:
        logger.error("Docker Compose failed with exit code %d", exc.returncode)
        sys.exit(exc.returncode)
    except FileNotFoundError:
        logger.error("Docker or Docker Compose not found. Please install Docker.")
        sys.exit(1)


def step_health_check(api_url: str) -> None:
    """Step 5: Run post-deployment health checks.

    Args:
        api_url: Base URL for the Dify API.
    """
    logger.info("Step 5: Running post-deployment health checks")

    results = run_all_checks(api_url=api_url)
    all_healthy = True

    for r in results:
        icon = "OK" if r.status == ServiceStatus.HEALTHY else "FAIL"
        logger.info("  [%s] %s — %s", icon, r.name, r.message)
        if r.status != ServiceStatus.HEALTHY:
            all_healthy = False

    if all_healthy:
        logger.info("All services are healthy")
    else:
        logger.warning("Some services are not healthy. Check the logs above.")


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
        "--vector-store",
        type=str,
        default=None,
        help="Vector database backend (default: read from .env or 'weaviate')",
    )
    parser.add_argument(
        "--db-type",
        type=str,
        default="postgresql",
        choices=["postgresql", "mysql"],
        help="Relational database type (default: postgresql)",
    )
    parser.add_argument(
        "--api-url",
        type=str,
        default="http://localhost:80",
        help="Base URL for health check probes (default: http://localhost:80)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the Docker Compose command without executing it",
    )
    parser.add_argument(
        "--skip-health-check",
        action="store_true",
        help="Skip post-deployment health checks",
    )

    args = parser.parse_args()

    env_file = args.env_file or (args.docker_dir / ".env")

    logger.info("=== Dify Docker Deployment ===")

    # Step 1: Prepare environment
    env_vars = step_prepare_env(args.docker_dir, env_file)

    # Step 2: Select vector database
    vector_store = step_select_vector_db(env_vars, args.vector_store)

    # Step 3: Permissions and volumes are handled by init_permissions container
    logger.info("Step 3: Volume permissions will be initialized by the init_permissions container")

    # Step 4: Launch services
    step_launch_services(args.docker_dir, vector_store, args.db_type, env_file, dry_run=args.dry_run)

    # Step 5: Health check
    if not args.skip_health_check and not args.dry_run:
        step_health_check(args.api_url)

    logger.info("=== Deployment complete ===")


if __name__ == "__main__":
    main()
