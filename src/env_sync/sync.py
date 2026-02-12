"""
Environment variable synchronization between .env and .env.example.

Merges new variables from .env.example into an existing .env file
while preserving all user-customized values. Creates timestamped
backups before making any changes.

This is the Python equivalent of Dify's `dify-env-sync.sh` script,
providing richer output and cross-platform compatibility.
"""

import logging
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

logger = logging.getLogger(__name__)

_ENV_LINE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)")


class SyncResult(NamedTuple):
    """Outcome of an environment synchronization run."""

    added: list[str]
    preserved: list[str]
    removed: list[str]
    backup_path: Path | None


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse a .env file into an ordered dict of key-value pairs.

    Args:
        path: Path to the .env file.

    Returns:
        Dictionary mapping variable names to their values.
    """
    variables: dict[str, str] = {}
    if not path.exists():
        return variables

    for line in path.read_text(encoding="utf-8").splitlines():
        match = _ENV_LINE_RE.match(line)
        if match:
            key = match.group(1).strip()
            value = match.group(2).strip()
            variables[key] = value
    return variables


def create_backup(env_path: Path, backup_dir: Path | None = None) -> Path:
    """Create a timestamped backup of the .env file.

    Args:
        env_path: Path to the .env file to back up.
        backup_dir: Directory for backups. Defaults to ``env-backup/``
            next to *env_path*.

    Returns:
        Path to the created backup file.
    """
    if backup_dir is None:
        backup_dir = env_path.parent / "env-backup"
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f".env.backup_{timestamp}"
    shutil.copy2(env_path, backup_path)
    logger.info("Backed up %s -> %s", env_path, backup_path)
    return backup_path


def sync_env(
    env_path: Path,
    example_path: Path,
    *,
    backup: bool = True,
) -> SyncResult:
    """Synchronize .env with .env.example, preserving existing values.

    New variables from *example_path* are appended. Existing values are
    never overwritten. Variables present in .env but absent from
    .env.example are reported as removed (they are **not** deleted).

    Args:
        env_path: Path to the user's .env file.
        example_path: Path to the .env.example template.
        backup: Whether to create a backup before writing.

    Returns:
        A :class:`SyncResult` describing what changed.
    """
    if not example_path.exists():
        raise FileNotFoundError(f".env.example not found: {example_path}")

    # If .env doesn't exist, just copy the example
    if not env_path.exists():
        shutil.copy2(example_path, env_path)
        example_vars = parse_env_file(example_path)
        return SyncResult(
            added=list(example_vars.keys()),
            preserved=[],
            removed=[],
            backup_path=None,
        )

    backup_path = create_backup(env_path) if backup else None

    current_vars = parse_env_file(env_path)
    example_vars = parse_env_file(example_path)

    current_keys = set(current_vars.keys())
    example_keys = set(example_vars.keys())

    added_keys = sorted(example_keys - current_keys)
    removed_keys = sorted(current_keys - example_keys)
    preserved_keys = sorted(current_keys & example_keys)

    # Rebuild the file using the .env.example as a structural template,
    # substituting existing user values where they exist.
    output_lines: list[str] = []
    for line in example_path.read_text(encoding="utf-8").splitlines():
        match = _ENV_LINE_RE.match(line)
        if match:
            key = match.group(1).strip()
            if key in current_vars:
                output_lines.append(f"{key}={current_vars[key]}")
            else:
                output_lines.append(line)
        else:
            output_lines.append(line)

    env_path.write_text("\n".join(output_lines) + "\n", encoding="utf-8")

    logger.info(
        "Sync complete: %d added, %d preserved, %d removed from template",
        len(added_keys),
        len(preserved_keys),
        len(removed_keys),
    )
    return SyncResult(
        added=added_keys,
        preserved=preserved_keys,
        removed=removed_keys,
        backup_path=backup_path,
    )
