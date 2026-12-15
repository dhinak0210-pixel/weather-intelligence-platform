# Security Architecture & Controls

## 1. Security Posture Overview

The Weather Intelligence & Environmental Risk Analytics Platform follows defense-in-depth engineering practices designed for local containerized execution and optional AWS cloud deployment without exposing secrets or billable infrastructure.

---

## 2. Implemented Controls

| Control Area | Implementation | Location / Verification |
|---|---|---|
| **Secret Management** | `.env` excluded via `.gitignore`; `.env.example` provides non-sensitive placeholders only | [`.gitignore`](../.gitignore), [`.env.example`](../.env.example) |
| **Input Validation** | FastAPI + Pydantic query bounds (`limit` `1..500`, `offset >= 0`, `city` max 80 chars, regex-constrained alert `status`); Open-Meteo physical range bounds in Silver validator | [`api/routes/environmental.py`](../api/routes/environmental.py), [`ingestion/validators/schema_validator.py`](../ingestion/validators/schema_validator.py) |
| **SQL Injection Prevention** | 100% parameterized queries via SQLAlchemy `:param` bindings, SQLite `?` placeholders, and static query allowlist mappings across both V2 packages and legacy `scripts/` | [`api/routes/environmental.py`](../api/routes/environmental.py), [`warehouse/warehouse_manager.py`](../warehouse/warehouse_manager.py), [`scripts/database.py`](../scripts/database.py), [`scripts/alert_engine.py`](../scripts/alert_engine.py) |
| **API Authentication & Rate Limiting** | Optional `X-API-Key` header enforcement (`hmac.compare_digest`, returns `401` on missing/invalid key when `API_KEY` is configured), `CORSMiddleware` allowlist (`CORS_ORIGINS`), and per-IP sliding-window rate limiting (`429` on `/api/v1/*`, `/health` stays open) | [`api/routes/environmental.py`](../api/routes/environmental.py), [`api/main.py`](../api/main.py), [`ingestion/config.py`](../ingestion/config.py) |
| **Container Least Privilege** | `Dockerfile` creates and switches to non-root user `appuser`; `docker-compose.yml` enforces `${POSTGRES_PASSWORD:?}` (zero hardcoded fallback passwords) and caps RAM (`384m` Postgres, `512m` API) | [`Dockerfile`](../Dockerfile), [`docker-compose.yml`](../docker-compose.yml) |
| **Safe Logging** | Structured logging never prints `DATABASE_URL`, `POSTGRES_PASSWORD`, or API tokens; connection URLs masked or omitted | [`monitoring/logging_config.py`](../monitoring/logging_config.py) |
| **Static Security Scanning (SAST)** | Bandit (`-ll`, zero skipped `#nosec` lines) integrated locally and in GitHub Actions CI | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) |
| **Safe HTTP Requests** | Explicit timeouts (`15s`), retry backoff only on transient statuses/network errors, `json()` structural validation before ingestion | [`ingestion/connectors/open_meteo_connector.py`](../ingestion/connectors/open_meteo_connector.py) |
| **Cloud Readiness Controls** | AWS Terraform module enforces S3 server-side encryption (`AES256`), public access block (`true` across all 4 flags), RDS non-public access + storage encryption, Secrets Manager DB password management, and scoped IAM roles | [`infrastructure/terraform/modules/main.tf`](../infrastructure/terraform/modules/main.tf) |

---

## 3. Verified Static Scan Results

- **Tool:** `bandit -r ingestion storage warehouse analytics orchestration monitoring api scripts -ll`
- **Scope:** 5,240 lines of Python source code (all V2 + legacy V1 modules)
- **Skipped Checks (`#nosec`):** 0
- **Findings (Medium/High):** 0 issues identified

---

## 4. Security Assumptions & Limitations

1. **Optional `API_KEY` Mode for Local Development:** When `API_KEY` is unset/empty in `.env`, `/api/v1/*` permits unauthenticated localhost exploration; setting `API_KEY` enforces `X-API-Key` (`401`) on all `/api/v1/*` endpoints. Place behind TLS termination (HTTPS reverse proxy / AWS ALB) before internet exposure.
2. **Docker Compose `.env` Requirement:** `docker-compose.yml` enforces `${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}` with no fallback credential; copy `.env.example` to `.env` before running `docker compose up`.
3. **Database TLS:** Local container-to-container and localhost Postgres connections do not enforce `sslmode=require`. RDS production deployments must enforce TLS (`rds.force_ssl = 1`).
4. **Power BI Row-Level Security (RLS):** Regional DAX RLS roles (`India_Analyst`, `Europe_Analyst`, `AsiaPacific_Global`, `NorthAmerica_Analyst`) are specified in [`powerbi/model/semantic_model.md`](../powerbi/model/semantic_model.md), but cannot be runtime-verified on Linux because Power BI Desktop/Service desktop tooling is Windows-only.
