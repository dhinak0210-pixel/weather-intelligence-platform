# Security Architecture & Controls

## 1. Security Posture Overview

The Weather Intelligence & Environmental Risk Analytics Platform follows defense-in-depth engineering practices designed for local containerized execution and optional AWS cloud deployment without exposing secrets or billable infrastructure.

---

## 2. Implemented Controls

| Control Area | Implementation | Location / Verification |
|---|---|---|
| **Secret Management** | `.env` excluded via `.gitignore`; `.env.example` provides non-sensitive placeholders only | [`.gitignore`](../.gitignore), [`.env.example`](../.env.example) |
| **SQL Injection Prevention** | 100% parameterized queries via SQLAlchemy `:param` bindings & SQLite `?` placeholders; zero unparameterized string interpolation | [`api/routes/environmental.py`](../api/routes/environmental.py), [`warehouse/warehouse_manager.py`](../warehouse/warehouse_manager.py), [`monitoring/alerts.py`](../monitoring/alerts.py) |
| **Input Validation** | FastAPI + Pydantic query bounds (`limit` `1..500`, `offset >= 0`, `city` max 80 chars, regex-constrained alert `status`); Open-Meteo physical range bounds in Silver validator | [`api/routes/environmental.py`](../api/routes/environmental.py), [`ingestion/validators/schema_validator.py`](../ingestion/validators/schema_validator.py) |
| **Container Least Privilege** | `Dockerfile` creates and switches to non-root user `appuser` (`appgroup`); `docker-compose.yml` constrains RAM (`384m` Postgres, `512m` API) | [`Dockerfile`](../Dockerfile), [`docker-compose.yml`](../docker-compose.yml) |
| **Safe Logging** | Structured logging never prints `DATABASE_URL`, `POSTGRES_PASSWORD`, or API tokens; connection URLs masked or omitted | [`monitoring/logging_config.py`](../monitoring/logging_config.py) |
| **Static Security Scanning (SAST)** | Bandit (`-ll`, zero skipped `#nosec` lines) integrated locally and in GitHub Actions CI | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) |
| **Safe HTTP Requests** | Explicit timeouts (`15s`), retry backoff only on transient statuses/network errors, `json()` structural validation before ingestion | [`ingestion/connectors/open_meteo_connector.py`](../ingestion/connectors/open_meteo_connector.py) |
| **Cloud Readiness Controls** | AWS Terraform module enforces S3 server-side encryption (`AES256`), public access block (`true` across all 4 flags), RDS non-public access + storage encryption, Secrets Manager DB password management, and scoped IAM roles | [`infrastructure/terraform/modules/main.tf`](../infrastructure/terraform/modules/main.tf) |

---

## 3. Verified Static Scan Results

- **Tool:** `bandit -r ingestion storage warehouse analytics monitoring orchestration api -ll`
- **Scope:** 3,071 lines of V2 Python source code
- **Skipped Checks (`#nosec`):** 0
- **Findings (Medium/High):** 0 issues identified

---

## 4. Security Assumptions & Limitations

1. **No API Authentication on Local FastAPI Service:** The FastAPI endpoints expose non-sensitive, publicly sourced environmental telemetry over `localhost:8000` for development and monitoring convenience. Before exposing FastAPI beyond localhost or a private VPC, place an API Gateway / reverse proxy with TLS termination and JWT/API-key authentication in front of Uvicorn.
2. **Local Docker Dev Credentials:** `docker-compose.yml` includes fallback local credentials (`weather_app` / `weather_dev_pass`) solely so local development containers start cleanly without cloud secrets. Production deployments must override these via AWS Secrets Manager or CI/CD encrypted secrets.
3. **Database TLS:** Local container-to-container and localhost Postgres connections do not enforce `sslmode=require`. RDS production deployments must enforce TLS (`rds.force_ssl = 1`).
4. **Power BI Row-Level Security (RLS):** Regional DAX RLS roles (`India_Analyst`, `Europe_Analyst`, `AsiaPacific_Global`, `NorthAmerica_Analyst`) are specified in [`powerbi/model/semantic_model.md`](../powerbi/model/semantic_model.md), but cannot be runtime-verified on Linux because Power BI Desktop/Service desktop tooling is Windows-only.
