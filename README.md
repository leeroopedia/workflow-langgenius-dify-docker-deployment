# Dify Docker Deployment

> Deploy and manage a self-hosted Dify instance using Docker Compose, with automated environment configuration, vector database selection, and upgrade support.

## Overview

### What is this?

A complete deployment toolkit for running [Dify](https://github.com/langgenius/dify) — an open-source LLM application platform — on your own infrastructure using Docker Compose. It handles environment configuration, service orchestration, health monitoring, and version upgrades.

### Why use this?

Self-hosting Dify requires coordinating 8+ Docker services (API server, Celery workers, PostgreSQL/MySQL, Redis, a vector database, Nginx, plugin daemon, and sandbox). This workflow automates the configuration and launch process so you can go from a clean machine to a running Dify instance with a single command, and upgrade safely without losing custom configuration.

### When to use this?

- Standing up a new Dify instance on a private server, VM, or on-premise infrastructure
- Switching between vector database backends (Weaviate, Qdrant, Milvus, pgvector, etc.)
- Upgrading an existing deployment to a newer Dify release
- Validating the health of a running deployment

**Example use cases:**
- Deploy Dify on an AWS EC2 instance for your team
- Migrate from Weaviate to Qdrant without rebuilding the entire stack
- Upgrade from Dify 1.12 to 1.13, preserving all custom environment settings
- Run a nightly health check against your production Dify deployment

---

## Quick Start

### Prerequisites

- **Docker** >= 20.10 and **Docker Compose** v2
- **Python** >= 3.10 (for the deployment scripts)
- **Hardware**: Minimum 2 CPU cores, 4 GiB RAM
- **Disk**: 20 GiB+ free space (depends on usage)

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-langgenius-dify-docker-deployment.git
cd workflow-langgenius-dify-docker-deployment
pip install -r requirements.txt
```

### Basic Usage

```bash
# Deploy with defaults (PostgreSQL + Weaviate)
python scripts/deploy.py --docker-dir /path/to/dify/docker

# Deploy with Qdrant instead of Weaviate
python scripts/deploy.py --docker-dir /path/to/dify/docker --vector-store qdrant

# Dry run — see what commands would be executed
python scripts/deploy.py --docker-dir /path/to/dify/docker --dry-run
```

If you're deploying from the [official Dify repository](https://github.com/langgenius/dify), the `--docker-dir` is the `docker/` directory inside the cloned repo.

---

## Project Structure

```
workflow-langgenius-dify-docker-deployment/
├── README.md                        # This file
├── requirements.txt                 # Python dependencies
├── .gitignore
├── config/
│   ├── .env.example                 # Environment variable template
│   └── vector_databases.yaml        # Vector DB backend definitions
├── scripts/
│   ├── deploy.py                    # Full deployment workflow
│   ├── upgrade.py                   # Upgrade existing deployment
│   ├── health_check.py              # Service health monitoring
│   └── env_sync.py                  # Environment variable synchronization
├── src/
│   ├── __init__.py
│   ├── env_sync/
│   │   ├── __init__.py
│   │   └── sync.py                  # .env ↔ .env.example sync logic
│   ├── health/
│   │   ├── __init__.py
│   │   └── checker.py               # Docker service health probes
│   └── compose_gen/
│       ├── __init__.py
│       └── generator.py             # Compose command and profile builder
└── docs/                            # Additional documentation
```

**Why this structure?**

This is a DevOps/deployment toolkit, so the structure separates **runnable entry points** (`scripts/`) from **reusable library code** (`src/`) and **deployment configuration** (`config/`). The `src/` modules can be imported independently for custom automation scripts, while `scripts/` provides ready-to-use CLI tools.

---

## Configuration

### Environment Variables

The `.env` file controls the entire deployment. Copy the template and customize:

```bash
cp config/.env.example .env
```

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `SECRET_KEY` | Encryption key for sessions and secrets | (must change) |
| `VECTOR_STORE` | Vector database backend | `weaviate` |
| `DB_TYPE` | Relational database | `postgresql` |
| `DB_PASSWORD` | Database password | `difyai123456` |
| `REDIS_PASSWORD` | Redis password | `difyai123456` |
| `MIGRATION_ENABLED` | Auto-run DB migrations on start | `true` |
| `DEPLOY_ENV` | Deployment environment tag | `PRODUCTION` |
| `NGINX_HTTPS_ENABLED` | Enable HTTPS | `false` |
| `SERVER_WORKER_AMOUNT` | Gunicorn worker count | `1` |
| `CELERY_AUTO_SCALE` | Auto-scale Celery workers | `false` |

### Vector Database Backends

Set `VECTOR_STORE` to one of:

| Backend | Value | Description |
|---------|-------|-------------|
| Weaviate | `weaviate` | Default — GraphQL-based vector search |
| Qdrant | `qdrant` | High-performance similarity search |
| Milvus | `milvus` | Cloud-native, scalable vector DB |
| pgvector | `pgvector` | PostgreSQL extension for vectors |
| Chroma | `chroma` | AI-native embedding database |
| OpenSearch | `opensearch` | Distributed search and analytics |
| Elasticsearch | `elasticsearch` | Distributed RESTful search engine |
| OceanBase | `oceanbase` | Distributed relational + vector DB |

Each backend has its own configuration variables in the `.env` file (e.g., `WEAVIATE_ENDPOINT`, `QDRANT_URL`).

---

## Detailed Usage

### Step-by-Step Deployment Guide

#### Step 1: Prepare Environment Configuration

```bash
# The deploy script handles this automatically, or manually:
cp config/.env.example .env

# Edit .env with your settings:
# - Set SECRET_KEY to a unique random value
# - Configure database credentials
# - Set CONSOLE_API_URL, APP_API_URL, APP_WEB_URL to your domain
```

#### Step 2: Select Vector Database

```bash
# Set in .env:
VECTOR_STORE=weaviate   # or qdrant, milvus, pgvector, etc.
```

#### Step 3: Launch

```bash
# Using the deployment script (recommended):
python scripts/deploy.py --docker-dir /path/to/dify/docker

# Or directly with Docker Compose:
cd /path/to/dify/docker
docker compose --profile postgresql --profile weaviate up -d
```

#### Step 4: Complete Setup

Open `http://your-server:80` in a browser and complete the setup wizard to create your admin account.

#### Step 5: Verify Health

```bash
python scripts/health_check.py --api-url http://your-server:80
```

### Upgrading

```bash
# Pull latest Dify code, then:
python scripts/upgrade.py --docker-dir /path/to/dify/docker

# Or step by step:
python scripts/env_sync.py --env-file /path/to/dify/docker/.env
cd /path/to/dify/docker
docker compose pull
docker compose --profile postgresql --profile weaviate up -d
```

### Advanced Options

```bash
# Deploy with MySQL instead of PostgreSQL
python scripts/deploy.py --docker-dir /path/to/dify/docker --db-type mysql

# Run health check against specific services
python scripts/health_check.py --services api redis db_postgres

# Sync environment without creating a backup
python scripts/env_sync.py --no-backup
```

---

## Dify Service Architecture

The deployment runs the following services:

| Service | Image | Role |
|---------|-------|------|
| `api` | `langgenius/dify-api` | Flask/Gunicorn API server |
| `worker` | `langgenius/dify-api` | Celery async task worker |
| `worker_beat` | `langgenius/dify-api` | Celery periodic task scheduler |
| `web` | `langgenius/dify-web` | Next.js frontend (PM2) |
| `db_postgres` | `postgres:15-alpine` | PostgreSQL database |
| `redis` | `redis:6-alpine` | Cache and message broker |
| `nginx` | `nginx:latest` | Reverse proxy |
| `sandbox` | `langgenius/dify-sandbox` | Code execution sandbox |
| `plugin_daemon` | `langgenius/dify-plugin-daemon` | Plugin management |
| `ssrf_proxy` | `ubuntu/squid:latest` | SSRF protection proxy |
| Vector DB | (varies) | Vector similarity search |

---

## Development

### Running Tests

```bash
pip install -r requirements.txt
python -m pytest tests/
```

### Code Style

Python code follows standard formatting conventions. Type hints are used throughout.

---

## References

- [Dify GitHub Repository](https://github.com/langgenius/dify)
- [Dify Self-Hosting Documentation](https://docs.dify.ai/getting-started/install-self-hosted)
- [Dify Docker README](https://github.com/langgenius/dify/tree/main/docker)
- [Docker Compose Documentation](https://docs.docker.com/compose/)

---

## License

This project is provided for educational and operational reference. The Dify platform is licensed under its own terms — see the [Dify repository](https://github.com/langgenius/dify) for details.
