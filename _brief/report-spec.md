# Report Spec

## Report identity
- Report name: Live Weather and Air Quality Monitor
- Semantic model: Weather_Air_Quality_Model
- Audience: Environmental operations analysts, city planners, and portfolio/executive reviewers
- Primary purpose: Monitor real-time air quality, weather trends, forecast accuracy, and threshold alerts across 11 global cities
- Delivery target: Microsoft Fabric / Power BI Service (`Weather and Air Quality Monitor` workspace under `99240040574@klu.ac.in`)

## Semantic model binding
<!-- The persisted binding contract consumed by the authoring mode. -->
- Entry mode:          Live Connected Model
- Workspace name:      Weather and Air Quality Monitor (to be created on approved Fabric Trial FTL64 capacity `9cea15b9-a88c-4329-9551-fa495e7e00ff`)
- Workspace ID:        <resolved dynamically upon workspace creation>
- Model name:          Weather_Air_Quality_Model
- Model ID:            <resolved dynamically upon DirectLake semantic model creation>
- connectionString:    <resolved dynamically from Fabric workspace/model IDs during publish>

## User decisions and constraints
- Scope: Create a new Power BI / Fabric workspace, host the ingested environmental datasets in a Fabric Lakehouse (`weather_air_lakehouse`), deploy the `Weather_Air_Quality_Model` Semantic Model with all 14+ DAX measures, and build & publish the 5-page PBIR Report (`Live Weather and Air Quality Monitor`).
- Page count: 5 pages (Live Air Quality Overview, Weather Analytics, Forecast vs Actual, Pollution Alert Center, City Detail)
- Interactivity: `page_navigator` across top-level pages; drillthrough on `cities[city]` into `City Detail` paired with a `Back` button; Country, City, Date, Severity, and Pollutant Metric (`US AQI` / `PM2.5` / `PM10`) slicers.
- Design direction: Enterprise Dark Navy (`#0B132B` canvas, `#1C2541` surfaces, `#5BC0BE` teal accent, semantic US EPA AQI palette `#10B981` -> `#7F1D1D`).
- Publishing: Create new workspace `Weather and Air Quality Monitor` on active FTL64 trial capacity (`Trial-20261125T100819Z-LvZhFy3uhk2HyOrDIM1eew.Capacity`), upload Delta tables to Lakehouse, deploy Semantic Model, and publish PBIR Report.
- Tooling: `fab` CLI v1.9.0 (authenticated as `99240040574@klu.ac.in`) + `@microsoft/powerbi-report-authoring-cli` (`powerbi-report-author`) on Node v22.23.5 (Linux host — no local Windows Power BI Desktop GUI).
- Model edit permissions: Authorized to create new Lakehouse, Delta tables, Semantic Model, and Report inside the newly created workspace only (no existing workspaces touched).
- Accessibility: WCAG AA contrast on dark surfaces, explicit units in titles/labels, non-color AQI category text paired with semantic colors, alt-text summaries.
- Data caveats: Initial forecast-vs-actual matched hours populate as forecast timestamps elapse across scheduled runs; 24-hour rolling metrics enforce `>= 18/24h` completeness; London CAMS Europe `0.0` reading at `2026-12-15T12:00Z` is preserved faithfully from Open-Meteo.

## Narrative
- Core story: Track live air pollution hotspots (Beijing Critical PM2.5, South Asian Unhealthy US AQI cities) alongside real-time weather shifts, temperature forecast errors, and active threshold alerts across 11 cities.
- Audience promise: Immediate triage of where air quality or weather hazards breach thresholds, backed by 48-hour hourly telemetry and drill-down city diagnostics.
- Key questions answered:
  1. Which cities currently experience the worst air quality and highest PM2.5?
  2. How are temperature, rainfall, humidity, and wind trending across regions?
  3. How accurate are Open-Meteo temperature forecasts compared to observed actuals?
  4. Which environmental alerts are currently active or critical, and what triggered them?
  5. What is the complete weather, rainfall, pollution, and alert profile for any selected city?

## Design identity
- Tone: Enterprise Operational Command (Dark Navy `#0B132B` canvas, `#1C2541` cards, crisp `#F8FAFC` typography)
- Signature: Consistent US EPA semantic AQI color encoding (`#10B981` Good through `#7F1D1D` Hazardous) paired with tabular numerals and explicit units (`µg/m³`, `°C`, `mm`).

## Page plan
1. **Beijing and South Asia Lead Current US AQI Alerts** (Landing — Operational Monitor, Variant A)
   - Archetype: Operational Monitor
   - Layout variant: A (`variant_rationale`: Global geographic dispersion across 11 cities requires a hero geospatial bubble map paired with a ranked city bar comparison.)
   - Purpose: Provide immediate global situational awareness of live AQI, PM2.5/PM10, and active alerts.
   - Visuals: Page title, Country/City/Metric slicers, 4 KPI cards, Azure Map (`azureMap`), City Ranking (`barChart`), Refresh/Highest PM2.5 status strip.
   - Fields/measures: `cities[city]`, `cities[country]`, `cities[latitude]`, `cities[longitude]`, `[Latest AQI by City]`, `[Worst AQI City]`, `[Average PM2.5 (24h)]`, `[Active Alerts]`, `[Selected Air Quality Metric]`, `[AQI Status Color]`, `[Highest PM2.5 City]`, `[Last Successful Refresh]`.
   - Slicers/interactions: Country dropdown, City dropdown, MetricSelector tile slicer; cross-filtering between map and ranking bar; drillthrough to `City Detail`.

2. **Temperature and Rainfall Divergence Across Monitored Regions** (Analytical Canvas, Variant B)
   - Archetype: Analytical Canvas
   - Layout variant: B (`variant_rationale`: Four meteorological signals—temperature, rainfall, humidity, and multi-metric city table—scan cleanly in a balanced 2x2 grid below a KPI strip.)
   - Purpose: Analyze multi-city temperature, precipitation, humidity, and wind patterns over time.
   - Visuals: Page title, Date/Country/City slicers, 4 KPI cards, Temperature Trend (`lineChart`), Daily Rainfall (`clusteredColumnChart`), Humidity Trend (`lineChart`), City Weather Comparison (`tableEx`).
   - Fields/measures: `date_dimension[date]`, `weather_readings[observation_time_utc]`, `weather_readings[temperature_c]`, `weather_readings[relative_humidity_pct]`, `weather_readings[wind_speed_kmh]`, `[Average Temperature]`, `[Temperature Trend]`, `[Rainfall Total (24h)]`, `[Daily Rainfall]`.
   - Slicers/interactions: Date range `between` slicer, Country and City dropdowns.

3. **Forecast Temperature Error Benchmarks Across Cities** (Comparative Benchmark, Variant A)
   - Archetype: Comparative Benchmark
   - Layout variant: A (`variant_rationale`: Comparing forecast vs. actual curves requires a full-width overlay trend on top, supported by city MAE ranking and granular hourly error verification below.)
   - Purpose: Evaluate Open-Meteo temperature forecast accuracy against observed actuals.
   - Visuals: Page title, City/Date slicers, 3 KPI cards, Forecast vs Actual Trend (`lineChart`), Forecast Error by City (`barChart`), Forecast Comparison Table (`tableEx`).
   - Fields/measures: `forecast[forecast_time_utc]`, `forecast[forecast_temperature_c]`, `forecast[actual_temperature_c]`, `forecast[temperature_error_c]`, `forecast[abs_temperature_error_c]`, `[Forecast Error]`, `[Average Temperature]`, `[Total Monitored Cities]`.
   - Slicers/interactions: City dropdown, Date `between` slicer.

4. **Active Environmental Threshold Breaches and Severity Triage** (Operational Monitor, Variant B)
   - Archetype: Operational Monitor
   - Layout variant: B (`variant_rationale`: Alert triage needs severity and rule-type breakdowns side-by-side above a full-width actionable alert log.)
   - Purpose: Triage active and critical pollution/extreme-weather alerts by severity, metric, and city.
   - Visuals: Page title, Country/Severity slicers, 4 KPI cards, Severity Distribution (`donutChart`), Alerts by Metric (`barChart`), City-Wise Alert Log (`tableEx`).
   - Fields/measures: `alerts[alert_id]`, `alerts[city]`, `alerts[country]`, `alerts[metric]`, `alerts[current_value]`, `alerts[threshold]`, `alerts[severity]`, `alerts[timestamp_utc]`, `alerts[status]`, `[Active Alerts]`, `[Critical Alerts]`, `[Worst AQI City]`, `[Highest PM2.5 City]`.
   - Slicers/interactions: Country & Severity dropdowns; right-click drillthrough on city to `City Detail`.

5. **City Environmental Telemetry and Pollution Diagnostic** (Drillthrough Detail, Variant A)
   - Archetype: Analytical Canvas (Drillthrough)
   - Layout variant: A (`variant_rationale`: Single-city diagnostics balance weather history on top against pollutant time-series and active alerts below, anchored by a Back button.)
   - Purpose: Inspect complete live and historical weather, rainfall, pollutant trends, and alerts for one selected city.
   - Visuals: Page title + Back button, City slicer/drillthrough context, 5 KPI cards, Temperature History (`areaChart`), Rainfall History (`clusteredColumnChart`), Pollution Trends (`lineChart`), City Active Alerts (`tableEx`).
   - Fields/measures: `[Average Temperature]`, `[Temperature Trend]`, `[Latest AQI by City]`, `[Average PM2.5 (24h)]`, `[Average PM10 (24h)]`, `weather_readings[temperature_c]`, `weather_readings[rain_mm]`, `air_quality_readings[pm2_5]`, `air_quality_readings[pm10]`, `air_quality_readings[us_aqi]`, `alerts[*]`.
   - Slicers/interactions: Drillthrough filter on `cities[city]` + Back navigation button.

## Design system summary
- Theme name + base palette: Enterprise Dark Navy (`#0B132B` canvas, `#1C2541` card fill, `#2E3B5E` 1px borders, `#5BC0BE` teal primary accent, `#F8FAFC` primary text, `#94A3B8` muted labels).
- Color semantics: US EPA AQI colors (`#10B981` Good, `#F59E0B` Moderate, `#F97316` USG, `#EF4444` Unhealthy, `#8B5CF6` Very Unhealthy, `#7F1D1D` Hazardous); Temperature `#F59E0B`, Forecast `#5BC0BE`, Rainfall `#38BDF8`.
- Typography pairing: Segoe UI — 20pt Bold page title, 12pt Semibold visual headers, 26pt Bold KPI values, 10pt Regular axes/tables.
- Layout pattern: 1920x1080 FHD 16:9 canvas, 32px outer margin, 24px gutter, 8px snap grid, 12x12 semantic grid.
- Accessibility commitments: Minimum 4.5:1 text contrast on `#1C2541`, explicit units on every measure/axis, text categories paired with semantic colors, concise alt text on every visual.

## Model requirements
- Existing measures (from `reports/dax_measures.dax`): All 14 required measures (`Latest AQI by City`, `Average PM2.5 (24h)`, `Average PM10 (24h)`, `Average Temperature`, `Temperature Trend`, `Rainfall Total (24h)`, `Forecast Error`, `Active Alerts`, `Worst AQI City`, `Total Monitored Cities`, `Highest PM2.5 City`, `Daily Rainfall`, `AQI Category`, `Last Successful Refresh`) + 3 helper measures (`Critical Alerts`, `Selected Air Quality Metric`, `AQI Status Color`).
- New helper table: `MetricSelector = DATATABLE("Metric", STRING, {{"US AQI"}, {"PM2.5"}, {"PM10"}})`
- Relationship requirements: 8 active single-direction `1 : *` relationships from `cities[city_id]` and `date_dimension[date_key]` to `weather_readings`, `air_quality_readings`, `forecast`, and `alerts`. `date_dimension` marked as Date Table on `date_dimension[date]`.

## Canonical design contract

```yaml
Design Brief:
  generated_by: powerbi-report-cli
  contract_version: 1
  mode: greenfield
  design_identity:
    tone: "Enterprise Operational Command — Dark Navy (#0B132B) canvas with crisp #1C2541 cards and #F8FAFC typography"
    signature: "Semantic US EPA AQI status colors paired with tabular numerals and explicit physical units"
  archetype: Operational
  navigation_model: page_navigator
  color_map:
    - measure: Weather_Air_Quality_Model[Latest AQI by City]
      color: "#EF4444"
      tint: "#3B1822"
    - measure: Weather_Air_Quality_Model[Average PM2.5 (24h)]
      color: "#F97316"
      tint: "#3B2618"
    - measure: Weather_Air_Quality_Model[Average PM10 (24h)]
      color: "#F59E0B"
      tint: "#3B2E14"
    - measure: Weather_Air_Quality_Model[Average Temperature]
      color: "#F59E0B"
      tint: "#3B2E14"
    - measure: Weather_Air_Quality_Model[Forecast Error]
      color: "#5BC0BE"
      tint: "#16333B"
    - measure: Weather_Air_Quality_Model[Daily Rainfall]
      color: "#38BDF8"
      tint: "#132D46"
    - measure: Weather_Air_Quality_Model[Active Alerts]
      color: "#EF4444"
      tint: "#3B1822"
  pages:
    - name: "Live Air Quality Overview"
      role: landing
      archetype: Operational
      layout_variant: A
      variant_rationale: "Eleven geographically distributed cities require a geospatial bubble map paired with a descending city ranking."
      navigation:
        - element: page_navigator
          action: PageNavigation
          label: "Page Navigation"
      page_background: "#0B132B"
      layout_summary: "Header + inline slicers, 4-card KPI strip, global AQI map on left, city ranking bar on right, and refresh status footer."
      layout_contract:
        canvas:
          width: 1920
          height: 1080
          margin: 32
          gutter: 24
          snap: 8
        grid:
          columns: 12
          rows: 12
          regions:
            header:       [1,  1,  8,  2]
            filters:      [8,  1, 13,  2]
            kpis:         [1,  2, 13,  4]
            hero:         [1,  4,  8, 12]
            ranking:      [8,  4, 13, 12]
            status_strip: [1, 12, 13, 13]
        placements:
          - id: page_title
            region: header
            kind: textbox
            text: "Beijing and South Asia Lead Current US AQI Alerts"
            purpose: "Highlight top air quality hotspots before inspecting map and city rankings."
          - id: country_slicer
            region: filters
            kind: slicer
            field_bindings: cities[country]
            slicer_type: dropdown
            slot: 1
            of: 3
          - id: city_slicer
            region: filters
            kind: slicer
            field_bindings: cities[city]
            slicer_type: dropdown
            slot: 2
            of: 3
          - id: metric_slicer
            region: filters
            kind: slicer
            field_bindings: MetricSelector[Metric]
            slicer_type: tile
            slot: 3
            of: 3
          - id: kpi_latest_aqi
            region: kpis
            kind: cardVisual
            purpose: "What is the latest average US AQI across selected cities?"
            field_bindings: Weather_Air_Quality_Model[Latest AQI by City]
            color_strategy: semantic
            insight_basis: "Paired with [AQI Category] label to classify EPA health tier."
            slot: 1
            of: 4
          - id: kpi_worst_city
            region: kpis
            kind: cardVisual
            purpose: "Which city currently has the highest US AQI?"
            field_bindings: Weather_Air_Quality_Model[Worst AQI City]
            color_strategy: semantic
            insight_basis: "Ranks cities by latest observation US AQI descending."
            slot: 2
            of: 4
          - id: kpi_avg_pm25
            region: kpis
            kind: cardVisual
            purpose: "What is the trailing 24-hour average PM2.5 concentration?"
            field_bindings: Weather_Air_Quality_Model[Average PM2.5 (24h)]
            color_strategy: measure_match
            insight_basis: "Rolling 24-hour mean anchored to each city's latest observation."
            slot: 3
            of: 4
          - id: kpi_active_alerts
            region: kpis
            kind: cardVisual
            purpose: "How many threshold alerts are currently active?"
            field_bindings: Weather_Air_Quality_Model[Active Alerts]
            color_strategy: measure_match
            insight_basis: "Counts active unresolved pollution and extreme weather breaches."
            slot: 4
            of: 4
          - id: global_aqi_map
            region: hero
            kind: azureMap
            purpose: "Where are air pollution hotspots concentrated geographically?"
            field_bindings:
              Location: cities[city]
              Latitude: cities[latitude]
              Longitude: cities[longitude]
              Size: Weather_Air_Quality_Model[Selected Air Quality Metric]
            color_strategy: semantic
          - id: city_aqi_ranking
            region: ranking
            kind: barChart
            purpose: "How do monitored cities rank on the selected air quality metric?"
            field_bindings:
              Category: cities[city]
              Y: Weather_Air_Quality_Model[Selected Air Quality Metric]
            sort_policy: value_desc
            color_strategy: semantic
          - id: refresh_status_card
            region: status_strip
            kind: cardVisual
            purpose: "When did the last successful ingestion finish and which city has peak PM2.5?"
            field_bindings: Weather_Air_Quality_Model[Last Successful Refresh]
            color_strategy: none
            insight_basis: "Confirms data freshness from ingestion_runs audit table."
            slot: 1
            of: 2
          - id: highest_pm25_card
            region: status_strip
            kind: cardVisual
            purpose: "Which city currently records the highest PM2.5?"
            field_bindings: Weather_Air_Quality_Model[Highest PM2.5 City]
            color_strategy: measure_match
            insight_basis: "Identifies worst particulate city independently of composite AQI."
            slot: 2
            of: 2
        space_audit:
          content_cell_count: 132
          placed_cell_count: 132
          empty_cell_pct: 0
          unplaced_regions: []
          largest_region:
            name: hero
            pct_of_content: 42
          balance_rationale: "Geospatial map (42%) and ranked city bar (30%) share the main canvas while KPIs (18%) and operational freshness strip (9%) frame the page with zero dead space."

    - name: "Weather Analytics"
      role: detail
      archetype: Analytical
      layout_variant: B
      variant_rationale: "Four equal meteorological views scan cleanly in a 2x2 grid under the KPI strip."
      navigation:
        - element: page_navigator
          action: PageNavigation
          label: "Page Navigation"
      page_background: "#0B132B"
      layout_summary: "Header + date/city slicers, 4 weather KPI cards, and 2x2 grid of temperature, rainfall, humidity, and city comparison."
      layout_contract:
        canvas:
          width: 1920
          height: 1080
          margin: 32
          gutter: 24
          snap: 8
        grid:
          columns: 12
          rows: 12
          regions:
            header:          [1,  1,  8,  2]
            filters:         [8,  1, 13,  2]
            kpis:            [1,  2, 13,  4]
            temp_trend:      [1,  4,  7,  8]
            rainfall_col:    [7,  4, 13,  8]
            humidity_trend:  [1,  8,  7, 13]
            city_comparison: [7,  8, 13, 13]
        placements:
          - id: page_title
            region: header
            kind: textbox
            text: "Temperature and Rainfall Divergence Across Monitored Regions"
            purpose: "Frame regional meteorological comparisons across temperature, rain, humidity, and wind."
          - id: date_range_slicer
            region: filters
            kind: slicer
            field_bindings: date_dimension[date]
            slicer_type: between
            insight_basis: "Users explore hourly/daily weather shifts across arbitrary date windows."
            slot: 1
            of: 3
          - id: country_slicer
            region: filters
            kind: slicer
            field_bindings: cities[country]
            slicer_type: dropdown
            slot: 2
            of: 3
          - id: city_slicer
            region: filters
            kind: slicer
            field_bindings: cities[city]
            slicer_type: dropdown
            slot: 3
            of: 3
          - id: kpi_avg_temp
            region: kpis
            kind: cardVisual
            purpose: "What is the latest average temperature across selected cities?"
            field_bindings: Weather_Air_Quality_Model[Average Temperature]
            color_strategy: measure_match
            insight_basis: "Latest observed 2m temperature per city."
            slot: 1
            of: 4
          - id: kpi_temp_trend
            region: kpis
            kind: cardVisual
            purpose: "How much did temperature change over the past 24 hours?"
            field_bindings: Weather_Air_Quality_Model[Temperature Trend]
            color_strategy: measure_match
            insight_basis: "Delta between latest observation and reading 24 hours earlier."
            slot: 2
            of: 4
          - id: kpi_rain_24h
            region: kpis
            kind: cardVisual
            purpose: "What is total trailing 24-hour rainfall?"
            field_bindings: Weather_Air_Quality_Model[Rainfall Total (24h)]
            color_strategy: measure_match
            insight_basis: "Sums hourly_observed rain_mm only to avoid snapshot double-counting."
            slot: 3
            of: 4
          - id: kpi_daily_rain
            region: kpis
            kind: cardVisual
            purpose: "What is total rainfall within the filtered calendar dates?"
            field_bindings: Weather_Air_Quality_Model[Daily Rainfall]
            color_strategy: measure_match
            insight_basis: "Responds to date_dimension filter context."
            slot: 4
            of: 4
          - id: temperature_trend_chart
            region: temp_trend
            kind: lineChart
            purpose: "How does hourly temperature evolve by city?"
            field_bindings:
              Category: weather_readings[observation_time_utc]
              Series: cities[city]
              Y: weather_readings[temperature_c]
            color_strategy: unique
          - id: daily_rainfall_chart
            region: rainfall_col
            kind: clusteredColumnChart
            purpose: "Which dates and cities received the heaviest rainfall?"
            field_bindings:
              Category: date_dimension[date]
              Series: cities[city]
              Y: Weather_Air_Quality_Model[Daily Rainfall]
            sort_policy: category_asc
            color_strategy: measure_match
          - id: humidity_trend_chart
            region: humidity_trend
            kind: lineChart
            purpose: "How does relative humidity fluctuate across cities?"
            field_bindings:
              Category: weather_readings[observation_time_utc]
              Series: cities[city]
              Y: weather_readings[relative_humidity_pct]
            color_strategy: unique
          - id: city_weather_table
            region: city_comparison
            kind: tableEx
            purpose: "How do cities compare side-by-side on latest weather metrics?"
            field_bindings:
              - cities[city]
              - cities[country]
              - Weather_Air_Quality_Model[Average Temperature]
              - Weather_Air_Quality_Model[Temperature Trend]
              - weather_readings[relative_humidity_pct]
              - weather_readings[wind_speed_kmh]
              - Weather_Air_Quality_Model[Rainfall Total (24h)]
            sort_policy: value_desc
            color_strategy: none
        space_audit:
          content_cell_count: 132
          placed_cell_count: 132
          empty_cell_pct: 0
          unplaced_regions: []
          largest_region:
            name: humidity_trend
            pct_of_content: 23
          balance_rationale: "Balanced 2x2 analytical grid (18%-23% per panel) ensures equal readability for temperature, rainfall, humidity, and wind table."

    - name: "Forecast vs Actual"
      role: detail
      archetype: Comparative
      layout_variant: A
      variant_rationale: "Full-width forecast-vs-actual line comparison sits above city MAE ranking and detailed hourly error records."
      navigation:
        - element: page_navigator
          action: PageNavigation
          label: "Page Navigation"
      page_background: "#0B132B"
      layout_summary: "Header + City/Date slicers, 3 accuracy KPIs, full-width overlay line chart, city error bar chart, and hourly error table."
      layout_contract:
        canvas:
          width: 1920
          height: 1080
          margin: 32
          gutter: 24
          snap: 8
        grid:
          columns: 12
          rows: 12
          regions:
            header:           [1,  1,  9,  2]
            filters:          [9,  1, 13,  2]
            kpis:             [1,  2, 13,  4]
            forecast_trend:   [1,  4, 13,  8]
            error_by_city:    [1,  8,  6, 13]
            comparison_table: [6,  8, 13, 13]
        placements:
          - id: page_title
            region: header
            kind: textbox
            text: "Forecast Temperature Error Benchmarks Across Cities"
            purpose: "Summarize forecast accuracy against observed ground-truth temperatures."
          - id: city_slicer
            region: filters
            kind: slicer
            field_bindings: cities[city]
            slicer_type: dropdown
            slot: 1
            of: 2
          - id: date_slicer
            region: filters
            kind: slicer
            field_bindings: date_dimension[date]
            slicer_type: between
            insight_basis: "Allows filtering forecast horizons and matched verification days."
            slot: 2
            of: 2
          - id: kpi_forecast_mae
            region: kpis
            kind: cardVisual
            purpose: "What is the overall Mean Absolute Forecast Error in °C?"
            field_bindings: Weather_Air_Quality_Model[Forecast Error]
            color_strategy: measure_match
            insight_basis: "Computed via LOOKUPVALUE across matched (city_id, timestamp) pairs."
            slot: 1
            of: 3
          - id: kpi_avg_actual_temp
            region: kpis
            kind: cardVisual
            purpose: "What is the latest observed actual temperature average?"
            field_bindings: Weather_Air_Quality_Model[Average Temperature]
            color_strategy: measure_match
            insight_basis: "Anchors error scale against current ambient temperature."
            slot: 2
            of: 3
          - id: kpi_monitored_cities
            region: kpis
            kind: cardVisual
            purpose: "How many cities are actively monitored?"
            field_bindings: Weather_Air_Quality_Model[Total Monitored Cities]
            color_strategy: none
            insight_basis: "Confirms full 11-city coverage in accuracy evaluation."
            slot: 3
            of: 3
          - id: forecast_vs_actual_line
            region: forecast_trend
            kind: lineChart
            purpose: "How closely do forecasted temperatures track actual observed temperatures?"
            field_bindings:
              Category: forecast[forecast_time_utc]
              Y:
                - forecast[forecast_temperature_c]
                - forecast[actual_temperature_c]
            color_strategy: measure_match
          - id: forecast_error_city_bar
            region: error_by_city
            kind: barChart
            purpose: "Which cities exhibit the largest temperature forecast error?"
            field_bindings:
              Category: cities[city]
              Y: Weather_Air_Quality_Model[Forecast Error]
            sort_policy: value_desc
            color_strategy: gradient
          - id: forecast_comparison_table
            region: comparison_table
            kind: tableEx
            purpose: "Which specific forecast hours diverged most from observed temperature?"
            field_bindings:
              - cities[city]
              - forecast[forecast_time_utc]
              - forecast[forecast_temperature_c]
              - forecast[actual_temperature_c]
              - forecast[temperature_error_c]
              - forecast[abs_temperature_error_c]
            sort_policy: value_desc
            color_strategy: none
        space_audit:
          content_cell_count: 132
          placed_cell_count: 132
          empty_cell_pct: 0
          unplaced_regions: []
          largest_region:
            name: forecast_trend
            pct_of_content: 36
          balance_rationale: "Full-width time-series (36%) highlights forecast divergence clearly while city MAE bars (19%) and hourly audit table (27%) support root-cause inspection."

    - name: "Pollution Alert Center"
      role: detail
      archetype: Operational
      layout_variant: B
      variant_rationale: "Severity and metric breakdown charts sit above a wide operational alert table supporting city drillthrough."
      navigation:
        - element: page_navigator
          action: PageNavigation
          label: "Page Navigation"
      page_background: "#0B132B"
      layout_summary: "Header + Country/Severity slicers, 4 alert KPIs, severity donut and metric bar charts, and active alert log."
      layout_contract:
        canvas:
          width: 1920
          height: 1080
          margin: 32
          gutter: 24
          snap: 8
        grid:
          columns: 12
          rows: 12
          regions:
            header:        [1,  1,  9,  2]
            filters:       [9,  1, 13,  2]
            kpis:          [1,  2, 13,  4]
            severity_dist: [1,  4,  6,  9]
            metric_dist:   [6,  4, 13,  9]
            alert_log:     [1,  9, 13, 13]
        placements:
          - id: page_title
            region: header
            kind: textbox
            text: "Active Environmental Threshold Breaches and Severity Triage"
            purpose: "Prioritize critical and high-severity pollution or extreme-weather alerts."
          - id: country_slicer
            region: filters
            kind: slicer
            field_bindings: cities[country]
            slicer_type: dropdown
            slot: 1
            of: 2
          - id: severity_slicer
            region: filters
            kind: slicer
            field_bindings: alerts[severity]
            slicer_type: dropdown
            slot: 2
            of: 2
          - id: kpi_active_alerts
            region: kpis
            kind: cardVisual
            purpose: "How many alerts are currently active?"
            field_bindings: Weather_Air_Quality_Model[Active Alerts]
            color_strategy: measure_match
            insight_basis: "Tracks unique active (city, metric) breaches."
            slot: 1
            of: 4
          - id: kpi_critical_alerts
            region: kpis
            kind: cardVisual
            purpose: "How many active alerts are Critical severity?"
            field_bindings: Weather_Air_Quality_Model[Critical Alerts]
            color_strategy: semantic
            insight_basis: "Isolates immediate Critical-tier hazards (e.g., PM2.5 >= 150.5 µg/m³)."
            slot: 2
            of: 4
          - id: kpi_worst_aqi_city
            region: kpis
            kind: cardVisual
            purpose: "Which city has the worst current US AQI?"
            field_bindings: Weather_Air_Quality_Model[Worst AQI City]
            color_strategy: semantic
            insight_basis: "Links alert load to worst overall AQI city."
            slot: 3
            of: 4
          - id: kpi_highest_pm25_city
            region: kpis
            kind: cardVisual
            purpose: "Which city has the highest current PM2.5?"
            field_bindings: Weather_Air_Quality_Model[Highest PM2.5 City]
            color_strategy: measure_match
            insight_basis: "Highlights top fine-particulate hazard city."
            slot: 4
            of: 4
          - id: severity_donut
            region: severity_dist
            kind: donutChart
            purpose: "What is the share of alerts by severity tier?"
            field_bindings:
              Legend: alerts[severity]
              Y: Weather_Air_Quality_Model[Active Alerts]
            color_strategy: semantic
          - id: alerts_by_metric_bar
            region: metric_dist
            kind: barChart
            purpose: "Which environmental rules trigger the most alerts?"
            field_bindings:
              Category: alerts[metric]
              Y: Weather_Air_Quality_Model[Active Alerts]
            sort_policy: value_desc
            color_strategy: measure_match
          - id: alert_detail_table
            region: alert_log
            kind: tableEx
            purpose: "Which cities and threshold values require operational attention?"
            field_bindings:
              - alerts[alert_id]
              - cities[city]
              - cities[country]
              - alerts[metric]
              - alerts[current_value]
              - alerts[threshold]
              - alerts[severity]
              - alerts[timestamp_utc]
              - alerts[status]
            sort_policy: value_desc
            color_strategy: semantic
        space_audit:
          content_cell_count: 132
          placed_cell_count: 132
          empty_cell_pct: 0
          unplaced_regions: []
          largest_region:
            name: alert_log
            pct_of_content: 36
          balance_rationale: "Actionable alert table (36%) gets bottom width while severity donut (19%) and metric breakdown (27%) sit cleanly above."

    - name: "City Detail"
      role: drillthrough
      archetype: Analytical
      layout_variant: A
      variant_rationale: "Single-city drillthrough balances historical weather charts on top with multi-pollutant trends and city alerts below."
      navigation:
        - element: button
          action: Back
          label: "Back to Overview"
      page_background: "#0B132B"
      layout_summary: "Drillthrough header with Back button and City slicer, 5 city KPIs, temperature/rainfall history, pollution trends, and city alert log."
      layout_contract:
        canvas:
          width: 1920
          height: 1080
          margin: 32
          gutter: 24
          snap: 8
        grid:
          columns: 12
          rows: 12
          regions:
            header:           [1,  1,  9,  2]
            filters:          [9,  1, 13,  2]
            kpis:             [1,  2, 13,  4]
            temp_history:     [1,  4,  7,  8]
            rain_history:     [7,  4, 13,  8]
            pollution_trends: [1,  8,  8, 13]
            city_alerts:      [8,  8, 13, 13]
        placements:
          - id: page_title
            region: header
            kind: textbox
            text: "City Environmental Telemetry and Pollution Diagnostic"
            purpose: "Provide single-city weather, rainfall, air pollution, and alert history."
          - id: city_drillthrough_slicer
            region: filters
            kind: slicer
            field_bindings: cities[city]
            slicer_type: dropdown
            slot: 1
            of: 1
          - id: kpi_city_temp
            region: kpis
            kind: cardVisual
            purpose: "What is the selected city's latest temperature?"
            field_bindings: Weather_Air_Quality_Model[Average Temperature]
            color_strategy: measure_match
            insight_basis: "Latest observed temperature for selected city."
            slot: 1
            of: 5
          - id: kpi_city_temp_trend
            region: kpis
            kind: cardVisual
            purpose: "How did temperature change over the last 24h?"
            field_bindings: Weather_Air_Quality_Model[Temperature Trend]
            color_strategy: measure_match
            insight_basis: "24-hour temperature delta for selected city."
            slot: 2
            of: 5
          - id: kpi_city_aqi
            region: kpis
            kind: cardVisual
            purpose: "What is the selected city's latest US AQI?"
            field_bindings: Weather_Air_Quality_Model[Latest AQI by City]
            color_strategy: semantic
            insight_basis: "Paired with [AQI Category] health classification."
            slot: 3
            of: 5
          - id: kpi_city_pm25
            region: kpis
            kind: cardVisual
            purpose: "What is the city's 24h average PM2.5?"
            field_bindings: Weather_Air_Quality_Model[Average PM2.5 (24h)]
            color_strategy: measure_match
            insight_basis: "24h rolling mean for selected city."
            slot: 4
            of: 5
          - id: kpi_city_pm10
            region: kpis
            kind: cardVisual
            purpose: "What is the city's 24h average PM10?"
            field_bindings: Weather_Air_Quality_Model[Average PM10 (24h)]
            color_strategy: measure_match
            insight_basis: "24h rolling mean for selected city."
            slot: 5
            of: 5
          - id: city_temp_history
            region: temp_history
            kind: areaChart
            purpose: "How has temperature varied hour-by-hour in this city?"
            field_bindings:
              Category: weather_readings[observation_time_utc]
              Y: weather_readings[temperature_c]
            color_strategy: measure_match
          - id: city_rain_history
            region: rain_history
            kind: clusteredColumnChart
            purpose: "When did rainfall occur in this city?"
            field_bindings:
              Category: weather_readings[observation_time_utc]
              Y: Weather_Air_Quality_Model[Daily Rainfall]
            sort_policy: category_asc
            color_strategy: measure_match
          - id: city_pollution_trends
            region: pollution_trends
            kind: lineChart
            purpose: "How have PM2.5, PM10, and US AQI moved together over time?"
            field_bindings:
              Category: air_quality_readings[observation_time_utc]
              Y:
                - air_quality_readings[pm2_5]
                - air_quality_readings[pm10]
                - air_quality_readings[us_aqi]
            color_strategy: measure_match
          - id: city_alerts_table
            region: city_alerts
            kind: tableEx
            purpose: "Which alerts are active or resolved for this city?"
            field_bindings:
              - alerts[metric]
              - alerts[current_value]
              - alerts[threshold]
              - alerts[severity]
              - alerts[timestamp_utc]
              - alerts[status]
            sort_policy: value_desc
            color_strategy: semantic
        space_audit:
          content_cell_count: 132
          placed_cell_count: 132
          empty_cell_pct: 0
          unplaced_regions: []
          largest_region:
            name: pollution_trends
            pct_of_content: 27
          balance_rationale: "Balanced 4-panel city diagnostic grid keeps temperature, rainfall, multi-pollutant curves, and active alerts readable without crowding."
  interaction_pattern:
    drill_targets:
      - "City Detail"
    cross_filter_rules:
      - "Live Air Quality Overview -> City Detail: Drillthrough on cities[city]"
      - "Pollution Alert Center -> City Detail: Drillthrough on cities[city]"
  accessibility:
    alt_text_strategy: "headline+trend for line/area/map visuals; comparison framing for ranking bars and alert tables"
    contrast_notes: "Primary text #F8FAFC on #1C2541 exceeds 12:1 contrast; muted labels #94A3B8 on #1C2541 exceed 5.5:1."
  theme:
    base: "references/design/assets/base.json adapted to Enterprise Dark Navy (#0B132B / #1C2541)"
    user_overrides: "Do not modify existing workspaces (E-commerce sales and customer analytics, Sales And  Revenue) or My workspace."
```

## Implementation notes
- Model changes: Create `weather_air_lakehouse.Lakehouse` in the new `Weather and Air Quality Monitor` workspace, upload CSVs and load Delta tables (`cities`, `date_dimension`, `weather_readings`, `air_quality_readings`, `forecast`, `alerts`, `ingestion_runs`), then deploy `Weather_Air_Quality_Model.SemanticModel` (DirectLake + TMDL relationships + all 14+ DAX measures + `MetricSelector`).
- PBIR/report authoring: Install `@microsoft/powerbi-report-authoring-cli` (`npm install -g @microsoft/powerbi-report-authoring-cli@latest` into `/home/dhina/.local/node`), scaffold the `.pbip`/`.Report` PBIR project from the approved YAML above, bind `byConnection` to the live hosted `Weather_Air_Quality_Model`, and validate every PBIR JSON file.
- Validation: Verify Fabric REST LROs reach `Succeeded`, confirm Semantic Model framing/refresh, and validate live DAX queries (`executeQueries`) against the hosted model.
- Desktop screenshot verification: Linux environment has no Windows Power BI Desktop GUI; report runtime Desktop screenshot checks as unavailable on Linux while verifying all PBIR JSON validation and live Fabric workspace/item readbacks.
- Publishing boundary: Create and publish strictly inside the newly created `Weather and Air Quality Monitor` workspace.
- Risks: Fabric Trial FTL64 capacity supports DirectLake semantic models and PBIR report hosting; if `azureMap` requires tenant map-visual enablement, fallback cleanly to `map` visual if needed and verify via PBIR validation.
