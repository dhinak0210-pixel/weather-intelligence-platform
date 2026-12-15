# 6-Page Enterprise Power BI Dashboard Visual Specification

> **Environment Note:** No `.pbix` binary was fabricated on Linux. All dataset CSVs (`powerbi/datasets/*.csv`), DAX measures (`powerbi/dax/enterprise_measures.dax`), Power Query M scripts (`powerbi/power_query/enterprise_queries.m`), and page specifications below incorporate every lesson learned from our live V1 Power BI Service browser audit (explicit contrast tokens, non-clipped headers, no `(Blank)` date legends, and forecast-time-aligned comparisons).

---

## Design Standards
- **Canvas:** 16:9 (`1920 × 1080` FHD)
- **Theme:** Dark Navy (`#0B132B` background, `#1C2541` cards, `#2E3B5E` borders, `#F8FAFC` text, `#94A3B8` labels, `#5BC0BE` accent)
- **Accessibility:** Explicit units (`µg/m³`, `°C`, `mm`, `%`) on all axes and cards; text AQI labels paired with semantic US EPA colors; contrast >= 4.5:1 on all button slicers.

---

## Page 1 — Executive Environmental Overview (Senior Management)
- **Header:** Dynamic title (`[Dynamic Overview Title]`, height >= 56px), `pageNavigator` (wide enough to avoid tab label truncation), Slicers: `dim_city[region]`, `dim_city[country]`, `MetricParameter` tile slicer (`fillCustom` dark `#1E293B` + `#F8FAFC` text for WCAG contrast).
- **KPI Strip (6 Cards):** `[Environmental Risk Score]`, `[Highest Risk City]`, `[Latest US AQI]`, `[Total Active Alerts]`, `[Average Temperature]`, `[Rainfall Total]`.
- **Main Visuals:**
  - **Global City Risk & Pollution Map:** `azureMap` (with fallback note: if tenant policy disables Azure Maps cross-region transfer, substitute `tableEx` with conditional data bars + `clusteredBarChart`).
  - **Global Pollution Distribution:** `clusteredBarChart` (`dim_city[city]` vs `[Latest US AQI]`, sorted descending).
  - **Environmental Trend:** `lineChart` (`dim_date[date]` vs `[PM2.5 24-Hour Rolling Average]`).
  - **Operational Freshness Strip:** `[Data Freshness]`, `[Data Quality Score]`, `[Last Successful Ingestion]`.

## Page 2 — Air Quality Intelligence
- **Slicers:** `dim_date[date]` (between), `dim_city[region]`, `dim_city[city]`.
- **Visuals:**
  - **PM2.5, PM10 & US AQI Trends:** Multi-series `lineChart` (`fact_air_quality[observation_time_utc]`).
  - **Pollution Rankings:** `clusteredBarChart` (`dim_city[city]` vs `[Pollution Rank by City]` / `[Latest US AQI]`).
  - **City × Hour Pollution Heatmap:** `pivotTable` (Rows: `dim_city[city]`, Columns: `dim_time[hour_utc]`, Values: `AVERAGE(fact_air_quality[pm2_5])` with gradient fill).
  - **Anomaly Detection Results:** `tableEx` (`anomalies[city]`, `metric`, `observed_value`, `z_score`, `severity`, `explanation`).

## Page 3 — Weather Intelligence
- **Slicers:** `dim_date[date]` (between), `dim_city[country]`, `dim_city[city]` (filter `dim_date[date]` non-blank to prevent `(Blank)` legend entries).
- **Visuals:**
  - **Temperature & Apparent Temperature Trends:** `lineChart` (`fact_weather[observation_time_utc]`, `temperature_c`, `apparent_temperature_c`).
  - **Daily Rainfall Column Chart:** `clusteredColumnChart` (`dim_date[date]`, `[Daily Rainfall]`, data labels suppressed on `0.0` values to prevent baseline clutter).
  - **Humidity & Wind Speed Trends:** Dual-panel `lineChart` (`relative_humidity_pct`, `wind_speed_kmh`).
  - **City Comparison Matrix:** `tableEx` with friendly column display names (`City`, `Country`, `Avg Temp (°C)`, `Humidity (%)`, `Wind (km/h)`, `24h Rain (mm)`) and wide container width (`growToFit`) so all columns render without horizontal scrollbars.

## Page 4 — Forecast Performance
- **KPI Strip:** `[Forecast MAE]`, `[Forecast RMSE]`, `[Forecast Bias]`.
- **Visuals:**
  - **Forecast vs Actual Temperature:** `lineChart` (`fact_forecast[forecast_target_time_utc]` on X-axis; `AVERAGE(fact_forecast[temperature_c])` and `AVERAGE(fact_forecast[actual_temperature_c])` on Y-axis so actuals align strictly to matched valid timestamps).
  - **Forecast Error by City:** `barChart` (`dim_city[city]` vs `[Forecast MAE]`).
  - **Error by Lead-Time Horizon:** `clusteredColumnChart` (`01-12h`, `13-24h`, `25-48h+` vs `[Forecast MAE]` & `[Forecast RMSE]`).
  - **Forecast Reliability Table:** `tableEx` (`city`, `forecast_target_time_utc`, `forecast_lead_time_hours`, `temperature_c`, `actual_temperature_c`, `temperature_error_c`).

## Page 5 — Environmental Risk and Alerts
- **KPI Strip:** `[Total Active Alerts]`, `[Active Alert Severity]`, `[Environmental Risk Score]`, `[Highest Risk City]`.
- **Visuals:**
  - **Risk Ranking:** `barChart` (`dim_city[city]` vs `[Environmental Risk Score]`).
  - **Alert Severity Distribution:** `donutChart` (`fact_environmental_alerts[severity]` vs `[Total Active Alerts]`).
  - **Pollution Spikes & Risk Trends:** `lineChart` (`environmental_risk_metrics[computed_at_utc]` / `anomalies[observation_time_utc]`).
  - **Alert History & Drill-Through Table:** `tableEx` (`alert_id`, `city`, `metric`, `current_value`, `threshold_value`, `severity`, `status`, `root_cause`, `triggered_at_utc`) with right-click Drill-Through on `dim_city[city]` to **Page 6 — City Intelligence**.

## Page 6 — City Intelligence (Drill-Through Target)
- **Drill-Through:** `dim_city[city]` paired with a `Back` button and visible selected-city title (`SELECTEDVALUE(dim_city[city])`).
- **City Profile Banner:** Country, Region, Coordinates, Population Tier, Latest Weather Condition.
- **KPI Strip:** `[Average Temperature]`, `[Latest US AQI]`, `[Latest European AQI]`, `[Environmental Risk Score]`, `[Total Active Alerts]`.
- **Visuals:** Historical Pollution (`PM2.5`, `PM10`, `NO2`, `O3`), Temperature Trends (`areaChart`), Rainfall Trends (`clusteredColumnChart`), Anomaly History (`tableEx`), City Alert History (`tableEx`).
