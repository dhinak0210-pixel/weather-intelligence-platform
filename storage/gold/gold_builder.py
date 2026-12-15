"""Gold Layer: Star-schema dimensions, facts, and analytical aggregate Parquet tables."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from analytics.metrics.aqi_standards import classify_european_aqi, classify_us_aqi, weather_code_to_label
from ingestion.config import CityConfig, PlatformConfig, load_cities


def build_dim_city(cities: list[CityConfig]) -> pd.DataFrame:
    """Create city dimension with deterministic surrogate city_id."""
    rows = []
    for idx, c in enumerate(sorted(cities, key=lambda x: (x.country, x.city)), start=1):
        rows.append(
            {
                "city_id": idx,
                "city": c.city,
                "country": c.country,
                "region": c.region,
                "latitude": c.latitude,
                "longitude": c.longitude,
                "timezone": c.timezone,
                "population_tier": c.population_tier,
            }
        )
    return pd.DataFrame(rows)


def build_dim_date(min_date_str: str, max_date_str: str) -> pd.DataFrame:
    """Build continuous calendar dimension covering all Silver timestamps."""
    start = datetime.strptime(min_date_str, "%Y-%m-%d").date()
    end = datetime.strptime(max_date_str, "%Y-%m-%d").date()
    rows = []
    cur = start
    while cur <= end:
        rows.append(
            {
                "date_key": int(cur.strftime("%Y%m%d")),
                "date": cur.isoformat(),
                "year": cur.year,
                "quarter": f"Q{(cur.month - 1) // 3 + 1}",
                "month": cur.month,
                "month_name": cur.strftime("%B"),
                "year_month": cur.strftime("%Y-%m"),
                "day": cur.day,
                "day_of_week": cur.isoweekday(),
                "day_name": cur.strftime("%A"),
                "is_weekend": cur.isoweekday() >= 6,
            }
        )
        cur += timedelta(days=1)
    return pd.DataFrame(rows)


def build_dim_time() -> pd.DataFrame:
    """Build 24-hour UTC time-of-day dimension."""
    return pd.DataFrame(
        [
            {
                "time_key": h * 100,
                "hour_utc": h,
                "time_label": f"{h:02d}:00",
                "day_part": ("Night" if h < 6 else "Morning" if h < 12 else "Afternoon" if h < 18 else "Evening"),
            }
            for h in range(24)
        ]
    )


def build_dim_pollutant() -> pd.DataFrame:
    """Build pollutant reference dimension with health thresholds and units."""
    return pd.DataFrame(
        [
            {
                "pollutant_code": "PM2_5",
                "pollutant_name": "Fine Particulate Matter (PM2.5)",
                "unit": "µg/m³",
                "who_24h_guideline": 15.0,
            },
            {
                "pollutant_code": "PM10",
                "pollutant_name": "Coarse Particulate Matter (PM10)",
                "unit": "µg/m³",
                "who_24h_guideline": 45.0,
            },
            {
                "pollutant_code": "NO2",
                "pollutant_name": "Nitrogen Dioxide (NO2)",
                "unit": "µg/m³",
                "who_24h_guideline": 25.0,
            },
            {
                "pollutant_code": "O3",
                "pollutant_name": "Ground-Level Ozone (O3)",
                "unit": "µg/m³",
                "who_24h_guideline": 100.0,
            },
            {
                "pollutant_code": "CO",
                "pollutant_name": "Carbon Monoxide (CO)",
                "unit": "µg/m³",
                "who_24h_guideline": 4000.0,
            },
            {
                "pollutant_code": "SO2",
                "pollutant_name": "Sulphur Dioxide (SO2)",
                "unit": "µg/m³",
                "who_24h_guideline": 40.0,
            },
        ]
    )


def build_gold_layer(cfg: PlatformConfig) -> dict[str, Path]:
    """Build all Gold star-schema dimensions, facts, and analytical aggregate tables."""
    cfg.gold_dir.mkdir(parents=True, exist_ok=True)
    cities = load_cities(cfg.cities_csv_path)
    dim_city = build_dim_city(cities)
    city_lookup = dim_city[["city_id", "city", "country"]]

    w_path = cfg.silver_dir / "weather_observations.parquet"
    a_path = cfg.silver_dir / "air_quality_observations.parquet"
    f_path = cfg.silver_dir / "weather_forecasts.parquet"

    w_df = pd.read_parquet(w_path) if w_path.exists() else pd.DataFrame()
    a_df = pd.read_parquet(a_path) if a_path.exists() else pd.DataFrame()
    f_df = pd.read_parquet(f_path) if f_path.exists() else pd.DataFrame()

    # Determine date coverage across all Silver datasets
    date_candidates: list[str] = []
    for df, col in ((w_df, "observation_time_utc"), (a_df, "observation_time_utc"), (f_df, "forecast_target_time_utc")):
        if not df.empty and col in df.columns:
            parsed = pd.to_datetime(df[col], utc=True)
            date_candidates.extend(parsed.dt.strftime("%Y-%m-%d").tolist())

    today = datetime.now(UTC).date().isoformat()
    min_d = min(date_candidates) if date_candidates else today
    max_d = max(date_candidates) if date_candidates else today
    dim_date = build_dim_date(min_d, max_d)
    dim_time = build_dim_time()
    dim_pollutant = build_dim_pollutant()

    # Build fact_weather
    if not w_df.empty:
        fw = w_df.merge(city_lookup, on=["city", "country"], how="inner")
        ts = pd.to_datetime(fw["observation_time_utc"], utc=True)
        fw["date_key"] = ts.dt.strftime("%Y%m%d").astype(int)
        fw["time_key"] = (ts.dt.hour * 100).astype(int)
        fw["weather_condition"] = fw["weather_code"].apply(weather_code_to_label)
        fw["weather_id"] = range(1, len(fw) + 1)
    else:
        fw = pd.DataFrame()

    # Build fact_air_quality
    if not a_df.empty:
        fa = a_df.merge(city_lookup, on=["city", "country"], how="inner")
        ts = pd.to_datetime(fa["observation_time_utc"], utc=True)
        fa["date_key"] = ts.dt.strftime("%Y%m%d").astype(int)
        fa["time_key"] = (ts.dt.hour * 100).astype(int)
        fa["us_aqi_category"] = fa["us_aqi"].apply(classify_us_aqi)
        fa["european_aqi_category"] = fa["european_aqi"].apply(classify_european_aqi)
        fa["aq_id"] = range(1, len(fa) + 1)
    else:
        fa = pd.DataFrame()

    # Build fact_forecast (matched against observed hourly actuals only on exact (city_id, timestamp))
    if not f_df.empty:
        ff = f_df.merge(city_lookup, on=["city", "country"], how="inner")
        ff = ff.drop_duplicates(
            subset=["city_id", "forecast_target_time_utc", "forecast_generated_at_utc"],
            keep="last",
        ).copy()
        ts = pd.to_datetime(ff["forecast_target_time_utc"], utc=True)
        ff["date_key"] = ts.dt.strftime("%Y%m%d").astype(int)
        ff["time_key"] = (ts.dt.hour * 100).astype(int)
        observed_fw = (
            fw[fw["record_type"].isin(["hourly_observed", "historical_backfill"])].copy()
            if (not fw.empty and "record_type" in fw.columns)
            else fw.copy()
        )
        if not observed_fw.empty:
            actuals = (
                observed_fw[["city_id", "observation_time_utc", "temperature_c", "rain_mm"]]
                .drop_duplicates(subset=["city_id", "observation_time_utc"], keep="first")
                .rename(
                    columns={
                        "observation_time_utc": "forecast_target_time_utc",
                        "temperature_c": "actual_temperature_c",
                        "rain_mm": "actual_rain_mm",
                    }
                )
            )
            ff = ff.merge(actuals, on=["city_id", "forecast_target_time_utc"], how="left")
            ff["temperature_error_c"] = ff["actual_temperature_c"] - ff["temperature_c"]
            ff["abs_temperature_error_c"] = ff["temperature_error_c"].abs()
        else:
            ff["actual_temperature_c"] = None
            ff["actual_rain_mm"] = None
            ff["temperature_error_c"] = None
            ff["abs_temperature_error_c"] = None
        ff["forecast_id"] = range(1, len(ff) + 1)
    else:
        ff = pd.DataFrame()

    # Analytical Gold Aggregates: Hourly, Daily, Monthly, Rankings, Trends
    agg_hourly = pd.DataFrame()
    if not fw.empty and not fa.empty:
        fw_h = fw[fw["record_type"].isin(["hourly_observed", "historical_backfill"])].copy()
        fa_h = fa[fa["record_type"].isin(["hourly_observed", "historical_backfill", "current"])].copy()
        agg_hourly = fw_h.merge(
            fa_h[["city_id", "observation_time_utc", "pm2_5", "pm10", "us_aqi", "european_aqi", "us_aqi_category"]],
            on=["city_id", "observation_time_utc"],
            how="outer",
        )

    agg_daily = pd.DataFrame()
    if not fw.empty:
        fw_h = fw[fw["record_type"].isin(["hourly_observed", "historical_backfill"])].copy()
        w_daily = fw_h.groupby(["city_id", "city", "country", "date_key"], as_index=False).agg(
            avg_temperature_c=("temperature_c", "mean"),
            max_temperature_c=("temperature_c", "max"),
            min_temperature_c=("temperature_c", "min"),
            total_rainfall_mm=("rain_mm", "sum"),
            avg_humidity_pct=("relative_humidity_pct", "mean"),
            avg_wind_speed_kmh=("wind_speed_kmh", "mean"),
            weather_hours=("temperature_c", "count"),
        )
        if not fa.empty:
            a_daily = fa.groupby(["city_id", "date_key"], as_index=False).agg(
                avg_pm2_5=("pm2_5", "mean"),
                avg_pm10=("pm10", "mean"),
                max_us_aqi=("us_aqi", "max"),
                avg_us_aqi=("us_aqi", "mean"),
                aq_hours=("pm2_5", "count"),
            )
            agg_daily = w_daily.merge(a_daily, on=["city_id", "date_key"], how="left")
        else:
            agg_daily = w_daily

    agg_monthly = pd.DataFrame()
    if not agg_daily.empty:
        d_map = dim_date[["date_key", "year_month"]]
        m_df = agg_daily.merge(d_map, on="date_key", how="left")
        agg_monthly = m_df.groupby(["city_id", "city", "country", "year_month"], as_index=False).agg(
            avg_temperature_c=("avg_temperature_c", "mean"),
            total_rainfall_mm=("total_rainfall_mm", "sum"),
            avg_pm2_5=("avg_pm2_5", "mean") if "avg_pm2_5" in m_df else ("avg_temperature_c", "count"),
            avg_us_aqi=("avg_us_aqi", "mean") if "avg_us_aqi" in m_df else ("avg_temperature_c", "count"),
        )

    rankings = pd.DataFrame()
    if not fa.empty:
        latest_aq = (
            fa.sort_values("observation_time_utc").groupby(["city_id", "city", "country"], as_index=False).last()
        )
        latest_aq["pollution_rank"] = latest_aq["us_aqi"].rank(ascending=False, method="min").astype("Int64")
        rankings = latest_aq[
            [
                "city_id",
                "city",
                "country",
                "observation_time_utc",
                "us_aqi",
                "european_aqi",
                "pm2_5",
                "pm10",
                "us_aqi_category",
                "pollution_rank",
            ]
        ].sort_values("pollution_rank")

    outputs: dict[str, pd.DataFrame] = {
        "dim_city": dim_city,
        "dim_date": dim_date,
        "dim_time": dim_time,
        "dim_pollutant": dim_pollutant,
        "fact_weather": fw,
        "fact_air_quality": fa,
        "fact_forecast": ff,
        "agg_hourly_city_metrics": agg_hourly,
        "agg_daily_city_metrics": agg_daily,
        "agg_monthly_city_metrics": agg_monthly,
        "city_pollution_rankings": rankings,
    }

    written: dict[str, Path] = {}
    for name, df in outputs.items():
        p = cfg.gold_dir / f"{name}.parquet"
        df.to_parquet(p, index=False)
        written[name] = p

    return written
