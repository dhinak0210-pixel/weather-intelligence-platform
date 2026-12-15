# Enterprise Power BI Semantic Model & Row-Level Security Specification

## 1. Star Schema & Relationship Rules

- **Conformed Dimensions (1-Side):** `dim_city` (`city_id`), `dim_date` (`date_key`, marked as Date Table on `dim_date[date]`), `dim_time` (`time_key`), `dim_pollutant` (`pollutant_code`).
- **Fact Tables (Many-Side):** `fact_weather`, `fact_air_quality`, `fact_forecast`, `fact_environmental_alerts`, `environmental_risk_metrics`, `anomalies`, `agg_daily_city_metrics`, `pollution_trends`.
- **Intentionally Standalone Operational & Reference Tables:** `data_quality_metrics`, `pipeline_execution_history`, and `dim_pollutant`. Pipeline telemetry (`checked_at_utc`, `completed_at_utc`) operates at batch-run grain rather than `YYYYMMDD` city-observation grain, so measures query latest runs directly via `MAX(checked_at_utc)` / `MAX(completed_at_utc)` without synthetic date joins; `dim_pollutant` provides static WHO guideline metadata.
- **Filtering Direction:** **Single-direction (`1 -> *`)** across all relationships. No bidirectional or many-to-many relationships are used, preventing filter-context ambiguity and preserving DirectLake/Import performance.

| Dimension (1) | Key | Fact (*) | Key | Cardinality | Cross-Filter |
|---|---|---|---|---|---|
| `dim_city` | `city_id` | `fact_weather` | `city_id` | 1 : * | Single |
| `dim_city` | `city_id` | `fact_air_quality` | `city_id` | 1 : * | Single |
| `dim_city` | `city_id` | `fact_forecast` | `city_id` | 1 : * | Single |
| `dim_city` | `city_id` | `fact_environmental_alerts` | `city_id` | 1 : * | Single |
| `dim_city` | `city_id` | `environmental_risk_metrics` | `city_id` | 1 : * | Single |
| `dim_date` | `date_key` | `fact_weather` | `date_key` | 1 : * | Single |
| `dim_date` | `date_key` | `fact_air_quality` | `date_key` | 1 : * | Single |
| `dim_date` | `date_key` | `fact_forecast` | `date_key` | 1 : * | Single |
| `dim_time` | `time_key` | `fact_weather` | `time_key` | 1 : * | Single |
| `dim_time` | `time_key` | `fact_air_quality` | `time_key` | 1 : * | Single |

---

## 2. Row-Level Security (RLS) Design & Validation Procedure

### Regional Roles (Configured on `dim_city`)
1. **`SouthAsia_Operations`**: `[region] = "South Asia"` (Coimbatore, Delhi, Chennai, Mumbai, Bengaluru, Lahore)
2. **`EastAndSEAsia_Operations`**: `[region] IN {"East Asia", "Southeast Asia"}` (Beijing, Tokyo, Singapore)
3. **`EMEA_Americas_Operations`**: `[region] IN {"Europe", "North America", "Middle East"}` (London, New York, Dubai)
4. **`Global_Executive`**: No row filter (unrestricted read access across all 12 cities)

> **Validation Caveat:** Because Power BI Desktop is Windows-only and unavailable on this Linux host, these RLS roles are specified as ready-to-apply DAX table filters and have **not yet been interactively executed via "View as Role"** inside Power BI Desktop/Service.

### Windows Validation Procedure
1. Open the model in Power BI Desktop → **Modeling → Manage Roles** → create the 4 roles above on `dim_city`.
2. Click **Modeling → View as** → select `SouthAsia_Operations`.
3. Verify `[Monitored Cities]` drops from `12` to `6`, `fact_weather` and `fact_air_quality` filter via `1 -> *` single-direction propagation, and `Beijing` no longer appears in rankings or alerts.
4. Publish to Power BI Service → **Dataset Security** → assign Entra ID users/groups to each role and verify via **Test as role** in Power BI Service.
