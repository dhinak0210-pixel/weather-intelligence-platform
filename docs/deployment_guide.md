# Deployment Guide (Local Docker, dbt, FastAPI, Power BI & Optional AWS)

---

## 1. Resource-Efficient Local Deployment (Docker + Python `.venv`)

Designed for a developer laptop (`<= 12 GiB RAM`). Memory caps are enforced explicitly in Compose manifests:

| Service | Compose File | Memory Limit | Host Port |
|---|---|---|---|
| `postgres` (`postgres:16-alpine`) | [`docker-compose.yml`](../docker-compose.yml) | `384m` | `5433` (avoids colliding with local `5432`) |
| `api` (`Dockerfile`, non-root `appuser`) | [`docker-compose.yml`](../docker-compose.yml) (`--profile full`) | `512m` | `8000` |
| `prometheus` (optional) | [`infrastructure/docker/docker-compose.observability.yml`](../infrastructure/docker/docker-compose.observability.yml) | `256m` | `9090` |
| `grafana` (optional) | [`infrastructure/docker/docker-compose.observability.yml`](../infrastructure/docker/docker-compose.observability.yml) | `256m` | `3001` |

### Step-by-Step Local Setup
1. Copy `.env.example` to `.env` if custom credentials are desired (never commit `.env`).
2. Start PostgreSQL:
   ```bash
   docker compose up -d postgres
   ```
3. Execute full pipeline (Ingest → Bronze → Silver → Gold → PostgreSQL → Analytics → Alerts → DQ → Power BI CSV):
   ```bash
   DATABASE_URL="postgresql+psycopg2://weather_app:weather_dev_pass@localhost:5433/weather_intelligence" \
     .venv/bin/python -m orchestration.pipeline
   ```
4. Launch containerized FastAPI + PostgreSQL together (`full` profile):
   ```bash
   docker compose --profile full up -d --build
   ```

---

## 2. Running dbt Core Against PostgreSQL

Because the local `.venv` uses Python 3.14 (where `dbt-postgres` wheels are not yet published), dbt Core `1.9.0` executes cleanly inside an ephemeral container against live host PostgreSQL:

```bash
docker run --rm --network host \
  -v "$(pwd)/dbt_project:/usr/app" \
  -v "/path/to/profiles_dir:/dbt_profiles:ro" \
  --entrypoint bash \
  ghcr.io/dbt-labs/dbt-postgres:1.9.0 \
  -c "dbt seed --profiles-dir /dbt_profiles && dbt source freshness --profiles-dir /dbt_profiles && dbt run --profiles-dir /dbt_profiles && dbt test --profiles-dir /dbt_profiles && dbt docs generate --profiles-dir /dbt_profiles"
```
Refer to [`dbt_project/profiles.yml.example`](../dbt_project/profiles.yml.example) for the non-secret local connection template.

---

## 3. Power BI Desktop Deployment (Windows Required)

Power BI Desktop is Windows-only and cannot execute natively on Ubuntu Linux.
1. Transfer or share [`powerbi/datasets/`](../powerbi/datasets/) (17 clean star-schema & aggregate CSV exports) to a Windows workstation.
2. Import via Power Query expressions in [`powerbi/power_query/enterprise_queries.m`](../powerbi/power_query/enterprise_queries.m) (updating `pFolderPath` if moving directories).
3. Configure relationships, date intelligence, and regional RLS roles per [`powerbi/model/semantic_model.md`](../powerbi/model/semantic_model.md).
4. Add DAX measures from [`powerbi/dax/enterprise_measures.dax`](../powerbi/dax/enterprise_measures.dax).
5. Build the 6 report pages according to [`powerbi/dashboard_specs/6_page_enterprise_design.md`](../powerbi/dashboard_specs/6_page_enterprise_design.md).

---

## 4. Optional AWS Cloud Architecture (Terraform — Unapplied / Zero Spend)

Cloud modules live in [`infrastructure/terraform/modules/`](../infrastructure/terraform/modules/) with environment parameter files in `environments/dev/terraform.tfvars` and `environments/prod/terraform.tfvars`.
- **Services Modeled:** S3 (Medallion Data Lake), RDS PostgreSQL (private, encrypted), ECS Fargate (`appuser`), IAM least-privilege task role, AWS Secrets Manager, CloudWatch Logs.
- **Validation Performed:** `terraform fmt -check` and `terraform validate` passed statically; **`terraform apply` has intentionally NOT been executed** to prevent creating billable cloud resources without explicit owner approval.
- Review [`infrastructure/deployment/aws_cost_awareness.md`](../infrastructure/deployment/aws_cost_awareness.md) before provisioning any cloud resources.
