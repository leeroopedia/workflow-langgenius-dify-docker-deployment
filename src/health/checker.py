"""
Health-check utilities for a running Dify Docker Compose deployment.

Probes each core service (API, web, PostgreSQL, Redis, vector DB, etc.)
and reports its status. Useful for post-deployment validation and
monitoring scripts.
"""

import logging
import socket
import subprocess
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class ServiceStatus(Enum):
    """Health status of a single service."""

    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class ServiceHealth:
    """Health report for one service."""

    name: str
    status: ServiceStatus
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)


def check_tcp_port(host: str, port: int, timeout: float = 5.0) -> bool:
    """Test whether a TCP port is accepting connections.

    Args:
        host: Hostname or IP address.
        port: TCP port number.
        timeout: Connection timeout in seconds.

    Returns:
        ``True`` if the connection succeeds, ``False`` otherwise.
    """
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def check_http_endpoint(url: str, timeout: float = 10.0) -> tuple[bool, int]:
    """Send an HTTP GET and return success status with HTTP status code.

    Args:
        url: Full URL to probe.
        timeout: Request timeout in seconds.

    Returns:
        Tuple of (is_ok, status_code). ``status_code`` is ``0`` on
        connection failure.
    """
    try:
        import requests

        response = requests.get(url, timeout=timeout)
        return response.ok, response.status_code
    except Exception as exc:
        logger.debug("HTTP check failed for %s: %s", url, exc)
        return False, 0


def check_docker_service(service_name: str) -> ServiceHealth:
    """Query Docker Compose for a service's health via ``docker compose ps``.

    Args:
        service_name: The Compose service name (e.g. ``api``, ``redis``).

    Returns:
        A :class:`ServiceHealth` result.
    """
    try:
        result = subprocess.run(
            ["docker", "compose", "ps", "--format", "json", service_name],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            return ServiceHealth(
                name=service_name,
                status=ServiceStatus.UNKNOWN,
                message=f"docker compose ps failed: {result.stderr.strip()}",
            )

        import json

        data = json.loads(result.stdout.strip().splitlines()[-1])
        state = data.get("State", "unknown")
        health = data.get("Health", "")

        if state == "running" and health in ("healthy", ""):
            return ServiceHealth(
                name=service_name,
                status=ServiceStatus.HEALTHY,
                message=f"running (health={health or 'n/a'})",
                details=data,
            )
        return ServiceHealth(
            name=service_name,
            status=ServiceStatus.UNHEALTHY,
            message=f"state={state}, health={health}",
            details=data,
        )
    except FileNotFoundError:
        return ServiceHealth(
            name=service_name,
            status=ServiceStatus.UNKNOWN,
            message="docker CLI not found",
        )
    except Exception as exc:
        return ServiceHealth(
            name=service_name,
            status=ServiceStatus.UNKNOWN,
            message=str(exc),
        )


# Default Dify services to check
CORE_SERVICES = ["api", "worker", "web", "db_postgres", "redis", "nginx", "sandbox", "plugin_daemon"]


def run_all_checks(
    services: list[str] | None = None,
    api_url: str = "http://localhost:80",
) -> list[ServiceHealth]:
    """Run health checks across all Dify services.

    Args:
        services: List of Docker Compose service names.
            Defaults to :data:`CORE_SERVICES`.
        api_url: Base URL to probe the API health endpoint.

    Returns:
        List of :class:`ServiceHealth` results.
    """
    if services is None:
        services = CORE_SERVICES

    results: list[ServiceHealth] = []
    for svc in services:
        results.append(check_docker_service(svc))

    # Additionally probe the API HTTP endpoint
    ok, code = check_http_endpoint(f"{api_url}/console/api/health")
    results.append(
        ServiceHealth(
            name="api_http",
            status=ServiceStatus.HEALTHY if ok else ServiceStatus.UNHEALTHY,
            message=f"HTTP {code}" if code else "connection failed",
        )
    )

    return results
