"""
Docker Compose profile and service configuration generator.

Reads the vector database configuration and generates the correct
Docker Compose override or profile selection for the chosen backend.
Also validates that the .env file contains all required variables for
the selected services.
"""

import logging
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

DEFAULT_VECTOR_DB_CONFIG = Path(__file__).resolve().parent.parent.parent / "config" / "vector_databases.yaml"


def load_vector_db_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load the vector database backend definitions.

    Args:
        config_path: Path to ``vector_databases.yaml``.
            Defaults to ``config/vector_databases.yaml``.

    Returns:
        Parsed YAML as a dictionary.
    """
    path = config_path or DEFAULT_VECTOR_DB_CONFIG
    if not path.exists():
        raise FileNotFoundError(f"Vector DB config not found: {path}")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def list_available_backends(config_path: Path | None = None) -> list[dict[str, str]]:
    """Return a summary list of available vector database backends.

    Args:
        config_path: Optional override for the config file path.

    Returns:
        List of dicts with ``name`` and ``description`` keys.
    """
    config = load_vector_db_config(config_path)
    backends = config.get("backends", {})
    return [
        {"name": name, "description": info.get("description", "")}
        for name, info in backends.items()
    ]


def get_compose_profiles(vector_store: str, db_type: str = "postgresql") -> list[str]:
    """Determine the Docker Compose profiles to activate.

    Args:
        vector_store: The chosen vector database backend name.
        db_type: The relational database type (``postgresql`` or ``mysql``).

    Returns:
        List of profile names to pass to ``docker compose --profile``.
    """
    profiles = [db_type]
    if vector_store:
        profiles.append(vector_store)
    return profiles


def validate_env_for_backend(
    env_vars: dict[str, str],
    vector_store: str,
    config_path: Path | None = None,
) -> list[str]:
    """Check that the .env file contains the variables needed by the chosen vector DB.

    Args:
        env_vars: Parsed environment variables (key-value pairs).
        vector_store: Selected vector database backend name.
        config_path: Optional override for the config file path.

    Returns:
        List of missing variable names. Empty list means all required
        variables are present.
    """
    config = load_vector_db_config(config_path)
    backends = config.get("backends", {})
    backend = backends.get(vector_store)
    if backend is None:
        logger.warning("Unknown vector store: %s", vector_store)
        return []

    required = backend.get("env_vars", {})
    missing: list[str] = []
    for var_name in required:
        if var_name not in env_vars:
            missing.append(var_name)
    return missing


def generate_compose_command(
    vector_store: str = "weaviate",
    db_type: str = "postgresql",
    detach: bool = True,
    env_file: str = ".env",
) -> str:
    """Build the ``docker compose up`` command string for the deployment.

    Args:
        vector_store: Chosen vector database backend.
        db_type: Relational database type.
        detach: Whether to run in detached mode (``-d``).
        env_file: Path to the env file.

    Returns:
        A ready-to-execute shell command string.
    """
    profiles = get_compose_profiles(vector_store, db_type)
    profile_flags = " ".join(f"--profile {p}" for p in profiles)
    detach_flag = " -d" if detach else ""
    return f"docker compose --env-file {env_file} {profile_flags} up{detach_flag}"
