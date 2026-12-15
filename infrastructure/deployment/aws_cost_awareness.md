# AWS Deployment Cost-Awareness & Free-Tier Strategy

> **Important:** All AWS Terraform definitions in `infrastructure/terraform/` are **optional architecture blueprints** and have **NOT** been applied or deployed, avoiding any cloud billing. Local Docker Compose (`docker-compose.yml`) provides 100% of platform functionality at zero cost.

## 1. Estimated Monthly Cost Breakdown (If Deployed to `us-east-1` / `ap-south-1`)

| AWS Service | Dev Sizing | Prod Sizing | Cost-Control Strategy |
|---|---|---|---|
| **S3 Data Lake** | < 5 GB Bronze/Silver/Gold Parquet | 20–100 GB | Lifecycle rule transitions Bronze JSON > 30 days to S3 Glacier Instant Retrieval |
| **RDS PostgreSQL** | `db.t4g.micro` (20 GB gp3) — Free Tier eligible (750h/mo first 12 mo) | `db.t4g.small` Multi-AZ | Stop dev RDS outside working hours; use single-AZ in dev |
| **ECS Fargate** | Scheduled 15-min task (0.25 vCPU, 0.5 GB RAM, ~15s/run) | Persistent API (0.5 vCPU, 1 GB) + Scheduled task | EventBridge triggers ephemeral Fargate task instead of 24/7 container for ingestion |
| **EventBridge** | `rate(15 minutes)` (~2,880 invocations/mo) | Same | Negligible (< \$0.01/mo) |
| **CloudWatch Logs** | 7-day retention | 30-day retention | Structured INFO/WARNING logs only; avoid DEBUG payload dumps |
| **Secrets Manager** | 1 secret (\$0.40/mo) | 1–2 secrets | Shared DB credential secret per environment |

## 2. Zero-Cost Local Alternative (Default)
- Use `docker compose up -d postgres` + local `.venv` Python pipeline + Power BI Desktop/Fabric Trial.
