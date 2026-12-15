# Enterprise Power BI Dashboard Design Specification

> **Environment Note:** This project was developed on Ubuntu Linux, where Microsoft Power BI Desktop (Windows-only) is not installed. Accordingly, no `.pbix` binary has been fabricated. Instead, this document provides complete, production-ready build specifications paired with validated CSV exports (`data/processed/powerbi/*.csv`), Power Query scripts (`reports/power_query.m`), and DAX measures (`reports/dax_measures.dax`) ready for immediate Windows Power BI Desktop import.

---

## 1. Visual Theme & Layout Standards

- **Canvas Size:** 16:9 (`1280 × 720 px`)
- **Theme:** Enterprise Dark Navy (recommended)
  - Canvas Background: `#0B132B`
  - Card / Visual Surface: `#1C2541` (1 px border `#2E3B5E`, 8 px corner radius)
  - Primary Accent: `#5BC0BE` (Teal)
  - Secondary Text / Labels: `#94A3B8`
  - Primary Text: `#F8FAFC`
- **Semantic AQI Palette (Strictly Consistent Across All Pages):**
  - Good (`0–50`): `#10B981`
  - Moderate (`51–100`): `#F59E0B`
  - Unhealthy for Sensitive Groups (`101–150`): `#F97316`
  - Unhealthy (`151–200`): `#EF4444`
  - Very Unhealthy (`201–300`): `#8B5CF6`
  - Hazardous (`301+`): `#7F1D1D`
- **Typography:** Segoe UI — Page Title `20pt Bold`, Visual Title `12pt Semibold`, KPI Value `26pt Bold`, Axis/Body `10pt Regular`.
- **Header Bar (Shared Across Pages 1–4):** Left: Dashboard Title + Page Subtitle | Right: `Last Successful Refresh` card (`YYYY-MM-DD HH:MM UTC`) + `Total Monitored Cities` badge.

---

## 2. Disconnected Helper Table (For Page 1 Metric Selector)

In Power BI Desktop (**Modeling → New Table**):
```dax
MetricSelector = DATATABLE("Metric", STRING, {{"US AQI"}, {"PM2.5"}, {"PM10"}})
```

---

## 3. Page-by-Page Blueprint (5 Pages)

### PAGE 1: LIVE AIR QUALITY OVERVIEW
**Purpose:** Executive real-time situational awareness across all monitored global cities.

- **Slicers (Top Bar):**
  1. `cities[country]` (Dropdown, multi-select)
  2. `cities[city]` (Dropdown, multi-select)
  3. `MetricSelector[Metric]` (Tile slicer: `US AQI` | `PM2.5` | `PM10`)
- **KPI Row (4 Cards):**
  1. **Latest AQI:** `[Latest AQI by City]` (Conditional font/accent via `[AQI Status Color]`)
  2. **Worst Pollution City:** `[Worst AQI City]` (Sub-label: `[AQI Category]`)
  3. **Avg PM2.5 (24h):** `[Average PM2.5 (24h)]` (Format: `0.0 "µg/m³"`)
  4. **Active Alerts:** `[Active Alerts]` (Alert badge highlight when `> 0`)
- **Main Visuals:**
  - **Left (60% width): Global AQI Bubble Map** (Azure Map / Filled Map)
    - Latitude: `cities[latitude]`, Longitude: `cities[longitude]`, Location: `cities[city]`
    - Bubble Size: `[Selected Air Quality Metric]`
    - Bubble Color: Conditional formatting -> Field Value `[AQI Status Color]`
    - Tooltip fields: `[Latest AQI by City]`, `[AQI Category]`, `[Average PM2.5 (24h)]`, `[Average PM10 (24h)]`, `[Active Alerts]`
  - **Right (40% width): City Air Quality Ranking** (Clustered Bar Chart, sorted descending)
    - Y-axis: `cities[city]`
    - X-axis: `[Selected Air Quality Metric]`
    - Data labels: On; Bars colored by `[AQI Status Color]`
- **Footer:** Card showing `[Last Successful Refresh]` and `[Highest PM2.5 City]`.

---

### PAGE 2: WEATHER ANALYTICS
**Purpose:** Multi-city meteorological trends, thermal shifts, precipitation, and wind dynamics.

- **Slicers:**
  1. `date_dimension[date]` (Between / Date Range slicer)
  2. `cities[country]` & `cities[city]`
- **KPI Row (4 Cards):**
  1. **Average Temperature:** `[Average Temperature]` (`0.0 "°C"`)
  2. **24h Temperature Trend:** `[Temperature Trend]` (`+0.0;-0.0;0.0 "°C"`)
  3. **Rainfall Total (24h):** `[Rainfall Total (24h)]` (`0.0 "mm"`)
  4. **Daily Rainfall:** `[Daily Rainfall]` (`0.0 "mm"`)
- **Visual Grid (2×2):**
  1. **Top-Left — Temperature Trend (Line Chart):** X: `weather_readings[observation_time_utc]`, Y: `AVERAGE(weather_readings[temperature_c])`, Legend: `cities[city]`
  2. **Top-Right — Hourly/Daily Rainfall (Clustered Column Chart):** X: `date_dimension[date]`, Y: `[Daily Rainfall]`, Legend: `cities[city]`
  3. **Bottom-Left — Relative Humidity Trend (Line Chart):** X: `weather_readings[observation_time_utc]`, Y: `AVERAGE(weather_readings[relative_humidity_pct])`, Legend: `cities[city]`
  4. **Bottom-Right — City Weather Comparison (Table / Matrix):** Rows: `cities[city]`, `cities[country]` | Values: `[Average Temperature]`, `[Temperature Trend]`, `AVERAGE(weather_readings[relative_humidity_pct])`, `AVERAGE(weather_readings[wind_speed_kmh])`, `[Rainfall Total (24h)]`

---

### PAGE 3: FORECAST VS ACTUAL
**Purpose:** Evaluate Open-Meteo temperature forecast accuracy against real observed temperatures.

- **Slicers:** `cities[city]`, `date_dimension[date]`
- **KPI Row (3 Cards):**
  1. **Forecast MAE (°C):** `[Forecast Error]` (`0.00 "°C"`)
  2. **Avg Actual Temp:** `[Average Temperature]`
  3. **Monitored Cities:** `[Total Monitored Cities]`
- **Visuals:**
  - **Top — Forecast vs Actual Temperature (Line Chart):**
    - X-axis: `forecast[forecast_time_utc]`
    - Values: `AVERAGE(forecast[forecast_temperature_c])` (dashed `#5BC0BE`), `AVERAGE(forecast[actual_temperature_c])` (solid `#F59E0B`)
  - **Bottom-Left — Forecast Error by City (Clustered Bar Chart):**
    - Y-axis: `cities[city]`, X-axis: `[Forecast Error]`
  - **Bottom-Right — Forecast vs Actual Comparison Table:**
    - Columns: `cities[city]`, `forecast[forecast_time_utc]`, `forecast[forecast_temperature_c]`, `forecast[actual_temperature_c]`, `forecast[temperature_error_c]`, `forecast[abs_temperature_error_c]`
    - Conditional formatting on `temperature_error_c` (diverging blue/red scale).

> **Note:** Matched `actual_temperature_c` values populate automatically as future forecast timestamps pass and subsequent 15-minute ingestion runs collect actual hourly observations.

---

### PAGE 4: POLLUTION ALERT CENTER
**Purpose:** Operational triage for threshold breaches across PM2.5, PM10, US AQI, Rainfall, and Extreme Temperature.

- **KPI Row (4 Cards):**
  1. **Active Alerts:** `[Active Alerts]`
  2. **Critical Alerts:** `[Critical Alerts]`
  3. **Worst AQI City:** `[Worst AQI City]`
  4. **Highest PM2.5 City:** `[Highest PM2.5 City]`
- **Visuals:**
  - **Top-Left — Alert Severity Distribution (Donut Chart):** Legend: `alerts[severity]` (`Critical` `#EF4444`, `High` `#F97316`, `Moderate` `#F59E0B`, `Low` `#38BDF8`), Values: `COUNTROWS(alerts)` (filtered to `alerts[status] = "ACTIVE"`).
  - **Top-Right — Alerts by Metric (Clustered Bar Chart):** Y-axis: `alerts[metric]`, X-axis: `[Active Alerts]`.
  - **Bottom — City-Wise Active Alert Log (Interactive Table):**
    - Columns: `alerts[alert_id]`, `alerts[city]`, `alerts[country]`, `alerts[metric]`, `alerts[current_value]`, `alerts[threshold]`, `alerts[severity]`, `alerts[timestamp_utc]`, `alerts[status]`
    - Enable **Drill-through** from `cities[city]` -> **PAGE 5: CITY DETAIL** (right-click any city row in Page 1 or Page 4 to inspect full city telemetry).

---

### PAGE 5: CITY DETAIL (DRILL-THROUGH PAGE)
**Purpose:** Deep-dive single-city diagnostic view.

- **Drill-Through Filter:** `cities[city]` (Keep all filters: On) + optional single-select `cities[city]` slicer if navigated directly.
- **Header Banner:** City Name (`SELECTEDVALUE(cities[city])`), Country, Region, Coordinates (`latitude`, `longitude`), Back button (`← Back`).
- **KPI Strip (5 Cards):**
  1. **Latest Temp:** `[Average Temperature]`
  2. **24h Temp Change:** `[Temperature Trend]`
  3. **Latest US AQI:** `[Latest AQI by City]` (`[AQI Category]`)
  4. **Avg PM2.5 (24h):** `[Average PM2.5 (24h)]`
  5. **Avg PM10 (24h):** `[Average PM10 (24h)]`
- **Visual Grid:**
  1. **Temperature History (Area/Line Chart):** X: `weather_readings[observation_time_utc]`, Y: `AVERAGE(weather_readings[temperature_c])`
  2. **Rainfall History (Column Chart):** X: `weather_readings[observation_time_utc]`, Y: `SUM(weather_readings[rain_mm])` (filtered to `record_type = "hourly_observed"`)
  3. **Pollution Trends (Multi-line Chart):** X: `air_quality_readings[observation_time_utc]`, Y: `AVERAGE(air_quality_readings[pm2_5])`, `AVERAGE(air_quality_readings[pm10])`, `AVERAGE(air_quality_readings[us_aqi])`
  4. **City Active Alerts Table:** `alerts[metric]`, `alerts[current_value]`, `alerts[threshold]`, `alerts[severity]`, `alerts[timestamp_utc]`, `alerts[status]`
