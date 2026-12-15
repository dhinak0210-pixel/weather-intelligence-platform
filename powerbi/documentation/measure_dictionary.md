# Power BI Measure Dictionary

| Measure | Folder | Definition / Formula Summary | Unit |
|---|---|---|---|
| `Latest US AQI` | Core KPIs | Average of latest available `us_aqi` per city (`MAX(observation_time_utc)`) | Index (0–500) |
| `Latest European AQI` | Core KPIs | Average of latest available `european_aqi` per city | EAQI (0–100+) |
| `Average PM2.5` | Core KPIs | Mean fine particulate matter concentration in filter context | µg/m³ |
| `Average PM10` | Core KPIs | Mean coarse particulate matter concentration in filter context | µg/m³ |
| `Average Temperature` | Core KPIs | Average of latest observed 2m temperature per city | °C |
| `Rainfall Total` | Core KPIs | Sum of `rain_mm` restricted to `hourly_observed` / `historical_backfill` rows | mm |
| `Total Active Alerts` | Core KPIs | Count of alerts in `OPEN`, `ACKNOWLEDGED`, or `ESCALATED` state | Count |
| `Highest Risk City` | Core KPIs | City with highest `composite_risk_score` | Text |
| `Monitored Cities` | Core KPIs | `DISTINCTCOUNT(dim_city[city_id])` | Count |
| `Data Freshness` | Core KPIs | Minutes elapsed since newest weather observation vs 60-min SLA | Text |
| `Data Quality Score` | Core KPIs | Latest composite DQ score across 5 dimensions | % (0–100) |
| `PM2.5 24-Hour Rolling Average` | Advanced | Mean `pm2_5` across trailing 23h–0h from each city's latest reading | µg/m³ |
| `PM2.5 7-Day Rolling Average` | Advanced | Mean `pm2_5` across trailing 7 days from each city's latest reading | µg/m³ |
| `PM2.5 Month-over-Month Change` | Advanced | `(Current PM2.5 - Previous Month PM2.5) / Previous Month PM2.5` | % |
| `Temperature YoY Change` | Advanced | Current temp minus `SAMEPERIODLASTYEAR` temp | °C |
| `Daily Rainfall` | Advanced | Hourly rainfall sum inside active date filter context | mm |
| `Forecast MAE` | Advanced | Mean absolute temperature error across matched forecast-actual pairs | °C |
| `Forecast RMSE` | Advanced | Root mean squared temperature error across matched pairs | °C |
| `Forecast Bias` | Advanced | Mean signed error (`actual - forecast`) | °C |
| `Environmental Risk Score` | Advanced | Weighted composite risk score (`0–100`) | Score |
| `Pollution Rank by City` | Advanced | `RANKX` descending on `[Latest US AQI]` across `ALLSELECTED(dim_city[city])` | Rank |
| `Active Alert Severity` | Advanced | Highest active severity summary (`Critical (n)` / `High (n)` / `Normal`) | Text |
| `Previous Period Comparison` | Advanced | Latest US AQI minus prior-day `DATEADD(..., -1, DAY)` US AQI | Index Δ |
| `Last Successful Ingestion` | Advanced | Latest `completed_at_utc` for `SUCCESS` or `PARTIAL` pipeline runs | Timestamp |
| `Data Availability Percentage` | Advanced | Latest `completeness_score` from `data_quality_metrics` | % |
