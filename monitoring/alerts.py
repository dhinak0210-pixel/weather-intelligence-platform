"""Enterprise Alert Engine: lifecycle, deduplication, escalation, acknowledgement, and history."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import text

from ingestion.config import PlatformConfig
from ingestion.connectors.open_meteo_connector import utc_now_iso
from ingestion.ingestion_manager import PipelineRunResult
from monitoring.data_quality import DataQualityReport
from warehouse.warehouse_manager import WarehouseManager

SEVERITY_RANK = {"Low": 1, "Moderate": 2, "High": 3, "Critical": 4}


def _upper_tier(value: float | None, tiers: list[tuple[str, float]]) -> tuple[str, float] | None:
    if value is None or value != value:
        return None
    for sev, thresh in tiers:
        if float(value) >= thresh:
            return sev, thresh
    return None


def _lower_tier(value: float | None, tiers: list[tuple[str, float]]) -> tuple[str, float] | None:
    if value is None or value != value:
        return None
    for sev, thresh in tiers:
        if float(value) <= thresh:
            return sev, thresh
    return None


def evaluate_enterprise_alerts(
    cfg: PlatformConfig,
    warehouse: WarehouseManager,
    *,
    run_result: PipelineRunResult | None = None,
    dq_report: DataQualityReport | None = None,
    anomalies_df: pd.DataFrame | None = None,
) -> dict[str, int]:
    """Evaluate environmental + operational alerts with deduplication, escalation, and history."""
    rules = cfg.thresholds.get("alerts", {})
    pm25_r = rules.get("pm2_5", {})
    pm10_r = rules.get("pm10", {})
    aqi_r = rules.get("us_aqi", {})
    rain_r = rules.get("rainfall_1h_mm", {})
    temp_r = rules.get("temperature_c", {})

    now_iso = utc_now_iso()
    date_key = int(datetime.now(UTC).strftime("%Y%m%d"))
    stats = {"created": 0, "updated": 0, "escalated": 0, "resolved": 0, "active_total": 0}

    with warehouse.engine.begin() as conn:
        cities = conn.execute(text("SELECT city_id, city, country FROM dim_city ORDER BY city_id")).mappings().all()

        # Latest observations per city from warehouse
        for c in cities:
            cid = int(c["city_id"])
            city_name = str(c["city"])

            lw = (
                conn.execute(
                    text(
                        """
                    SELECT observation_time_utc, temperature_c, rain_mm
                    FROM fact_weather
                    WHERE city_id = :cid
                    ORDER BY observation_time_utc DESC LIMIT 1
                    """
                    ),
                    {"cid": cid},
                )
                .mappings()
                .first()
            )

            la = (
                conn.execute(
                    text(
                        """
                    SELECT observation_time_utc, pm2_5, pm10, us_aqi
                    FROM fact_air_quality
                    WHERE city_id = :cid
                    ORDER BY observation_time_utc DESC LIMIT 1
                    """
                    ),
                    {"cid": cid},
                )
                .mappings()
                .first()
            )

            breaches: dict[str, tuple[float, float, str, str] | None] = {
                "HIGH_PM2_5": None,
                "HIGH_PM10": None,
                "HIGH_US_AQI": None,
                "HEAVY_RAINFALL": None,
                "EXTREME_HEAT": None,
                "EXTREME_COLD": None,
                "POLLUTION_SPIKE": None,
                "STALE_DATA": None,
                "API_FAILURE": None,
            }

            if la:
                b = _upper_tier(
                    la["pm2_5"],
                    [
                        ("Critical", float(pm25_r.get("critical", 150.5))),
                        ("High", float(pm25_r.get("high", 55.5))),
                        ("Moderate", float(pm25_r.get("moderate", 35.5))),
                        ("Low", float(pm25_r.get("low", 25.0))),
                    ],
                )
                if b:
                    breaches["HIGH_PM2_5"] = (float(la["pm2_5"]), b[1], b[0], f"PM2.5 {la['pm2_5']:.1f} >= {b[1]}")

                b = _upper_tier(
                    la["pm10"],
                    [
                        ("Critical", float(pm10_r.get("critical", 355.0))),
                        ("High", float(pm10_r.get("high", 255.0))),
                        ("Moderate", float(pm10_r.get("moderate", 155.0))),
                        ("Low", float(pm10_r.get("low", 100.0))),
                    ],
                )
                if b:
                    breaches["HIGH_PM10"] = (float(la["pm10"]), b[1], b[0], f"PM10 {la['pm10']:.1f} >= {b[1]}")

                b = _upper_tier(
                    la["us_aqi"],
                    [
                        ("Critical", float(aqi_r.get("critical", 201.0))),
                        ("High", float(aqi_r.get("high", 151.0))),
                        ("Moderate", float(aqi_r.get("moderate", 101.0))),
                    ],
                )
                if b:
                    breaches["HIGH_US_AQI"] = (float(la["us_aqi"]), b[1], b[0], f"US AQI {la['us_aqi']:.0f} >= {b[1]}")

            if lw:
                b = _upper_tier(
                    lw["rain_mm"],
                    [
                        ("Critical", float(rain_r.get("critical", 35.0))),
                        ("High", float(rain_r.get("high", 15.0))),
                        ("Moderate", float(rain_r.get("moderate", 7.5))),
                        ("Low", float(rain_r.get("low", 2.5))),
                    ],
                )
                if b:
                    breaches["HEAVY_RAINFALL"] = (
                        float(lw["rain_mm"]),
                        b[1],
                        b[0],
                        f"Rainfall {lw['rain_mm']:.1f} mm/h",
                    )

                b = _upper_tier(
                    lw["temperature_c"],
                    [
                        ("Critical", float(temp_r.get("heat_critical", 45.0))),
                        ("High", float(temp_r.get("heat_high", 40.0))),
                        ("Moderate", float(temp_r.get("heat_moderate", 38.0))),
                        ("Low", float(temp_r.get("heat_low", 35.0))),
                    ],
                )
                if b:
                    breaches["EXTREME_HEAT"] = (
                        float(lw["temperature_c"]),
                        b[1],
                        b[0],
                        f"High temp {lw['temperature_c']:.1f}°C",
                    )

                b = _lower_tier(
                    lw["temperature_c"],
                    [
                        ("Critical", float(temp_r.get("cold_critical", -10.0))),
                        ("High", float(temp_r.get("cold_high", 0.0))),
                        ("Moderate", float(temp_r.get("cold_moderate", 2.0))),
                        ("Low", float(temp_r.get("cold_low", 5.0))),
                    ],
                )
                if b:
                    breaches["EXTREME_COLD"] = (
                        float(lw["temperature_c"]),
                        b[1],
                        b[0],
                        f"Low temp {lw['temperature_c']:.1f}°C",
                    )

            # Pollution spike check from anomalies_df
            if anomalies_df is not None and not anomalies_df.empty:
                spikes = anomalies_df[(anomalies_df["city"] == city_name) & (anomalies_df["metric"] == "PM2_5_SPIKE")]
                if not spikes.empty:
                    latest_sp = spikes.sort_values("observation_time_utc").iloc[-1]
                    breaches["POLLUTION_SPIKE"] = (
                        float(latest_sp["observed_value"]),
                        float(latest_sp["rolling_mean"]),
                        str(latest_sp["severity"]),
                        str(latest_sp["explanation"]),
                    )

            # Operational API failure alert
            if run_result is not None:
                failed_entry = next((f for f in run_result.failed_cities if f["city"] == city_name), None)
                if failed_entry:
                    breaches["API_FAILURE"] = (1.0, 0.0, "High", f"API failure: {failed_entry['error']}")

            # Stale data check
            if dq_report is not None and dq_report.freshness_score < 80.0:
                age = dq_report.details.get("max_observation_age_minutes", 999.0)
                breaches["STALE_DATA"] = (float(age), 60.0, "Moderate", f"Observation age {age}m exceeds 60m SLA")

            existing = {
                row["metric"]: dict(row)
                for row in conn.execute(
                    text(
                        """
                        SELECT * FROM fact_environmental_alerts
                        WHERE city_id = :cid AND status IN ('OPEN', 'ACKNOWLEDGED', 'ESCALATED')
                        """
                    ),
                    {"cid": cid},
                )
                .mappings()
                .all()
            }

            for metric, breach in breaches.items():
                active = existing.get(metric)
                if breach is not None:
                    val, thresh, sev, root_cause = breach
                    if active is None:
                        if warehouse.is_postgres:
                            res = conn.execute(
                                text(
                                    """
                                    INSERT INTO fact_environmental_alerts (
                                        city_id, date_key, metric, current_value, threshold_value,
                                        severity, status, acknowledged, root_cause,
                                        triggered_at_utc, last_seen_at_utc
                                    ) VALUES (
                                        :cid, :dk, :metric, :val, :thresh,
                                        :sev, 'OPEN', FALSE, :rc, :ts, :ts
                                    ) RETURNING alert_id
                                    """
                                ),
                                {
                                    "cid": cid,
                                    "dk": date_key,
                                    "metric": metric,
                                    "val": val,
                                    "thresh": thresh,
                                    "sev": sev,
                                    "rc": root_cause,
                                    "ts": now_iso,
                                },
                            )
                            new_id = int(res.scalar_one())
                        else:
                            res = conn.execute(
                                text(
                                    """
                                    INSERT INTO fact_environmental_alerts (
                                        city_id, date_key, metric, current_value, threshold_value,
                                        severity, status, acknowledged, root_cause,
                                        triggered_at_utc, last_seen_at_utc
                                    ) VALUES (
                                        :cid, :dk, :metric, :val, :thresh,
                                        :sev, 'OPEN', 0, :rc, :ts, :ts
                                    )
                                    """
                                ),
                                {
                                    "cid": cid,
                                    "dk": date_key,
                                    "metric": metric,
                                    "val": val,
                                    "thresh": thresh,
                                    "sev": sev,
                                    "rc": root_cause,
                                    "ts": now_iso,
                                },
                            )
                            new_id = int(res.lastrowid)

                        conn.execute(
                            text(
                                """
                                INSERT INTO fact_alert_history (
                                    alert_id, city_id, metric, previous_status, new_status,
                                    previous_severity, new_severity, observed_value, notes, changed_at_utc
                                ) VALUES (:aid, :cid, :m, NULL, 'OPEN', NULL, :sev, :val, :rc, :ts)
                                """
                            ),
                            {
                                "aid": new_id,
                                "cid": cid,
                                "m": metric,
                                "sev": sev,
                                "val": val,
                                "rc": root_cause,
                                "ts": now_iso,
                            },
                        )
                        stats["created"] += 1
                    else:
                        prev_sev = str(active["severity"])
                        prev_status = str(active["status"])
                        escalated = SEVERITY_RANK.get(sev, 0) > SEVERITY_RANK.get(prev_sev, 0)
                        new_status = "ESCALATED" if escalated else prev_status
                        conn.execute(
                            text(
                                """
                                UPDATE fact_environmental_alerts
                                SET current_value = :val, threshold_value = :thresh,
                                    severity = :sev, status = :st, root_cause = :rc,
                                    last_seen_at_utc = :ts
                                WHERE alert_id = :aid
                                """
                            ),
                            {
                                "val": val,
                                "thresh": thresh,
                                "sev": sev,
                                "st": new_status,
                                "rc": root_cause,
                                "ts": now_iso,
                                "aid": active["alert_id"],
                            },
                        )
                        if escalated:
                            conn.execute(
                                text(
                                    """
                                    INSERT INTO fact_alert_history (
                                        alert_id, city_id, metric, previous_status, new_status,
                                        previous_severity, new_severity, observed_value, notes, changed_at_utc
                                    ) VALUES (:aid, :cid, :m, :ps, :ns, :psev, :nsev, :val, :rc, :ts)
                                    """
                                ),
                                {
                                    "aid": active["alert_id"],
                                    "cid": cid,
                                    "m": metric,
                                    "ps": prev_status,
                                    "ns": new_status,
                                    "psev": prev_sev,
                                    "nsev": sev,
                                    "val": val,
                                    "rc": f"Escalated: {root_cause}",
                                    "ts": now_iso,
                                },
                            )
                            stats["escalated"] += 1
                        else:
                            stats["updated"] += 1
                elif active is not None:
                    conn.execute(
                        text(
                            """
                            UPDATE fact_environmental_alerts
                            SET status = 'RESOLVED', resolved_at_utc = :ts, last_seen_at_utc = :ts
                            WHERE alert_id = :aid
                            """
                        ),
                        {"ts": now_iso, "aid": active["alert_id"]},
                    )
                    conn.execute(
                        text(
                            """
                            INSERT INTO fact_alert_history (
                                alert_id, city_id, metric, previous_status, new_status,
                                previous_severity, new_severity, observed_value, notes, changed_at_utc
                            ) VALUES (:aid, :cid, :m, :ps, 'RESOLVED', :sev, :sev, 0.0, 'Condition normalized', :ts)
                            """
                        ),
                        {
                            "aid": active["alert_id"],
                            "cid": cid,
                            "m": metric,
                            "ps": active["status"],
                            "sev": active["severity"],
                            "ts": now_iso,
                        },
                    )
                    stats["resolved"] += 1

        stats["active_total"] = int(
            conn.execute(
                text(
                    "SELECT COUNT(*) FROM fact_environmental_alerts WHERE status IN ('OPEN', 'ACKNOWLEDGED', 'ESCALATED')"
                )
            ).scalar_one()
        )

    return stats


def acknowledge_alert(warehouse: WarehouseManager, alert_id: int, operator: str) -> bool:
    """Acknowledge an active alert and append an audit history entry."""
    now_iso = utc_now_iso()
    with warehouse.engine.begin() as conn:
        row = (
            conn.execute(
                text("SELECT * FROM fact_environmental_alerts WHERE alert_id = :aid"),
                {"aid": alert_id},
            )
            .mappings()
            .first()
        )
        if not row or row["status"] == "RESOLVED":
            return False
        conn.execute(
            text(
                """
                UPDATE fact_environmental_alerts
                SET acknowledged = :ack, acknowledged_by = :op, status = 'ACKNOWLEDGED'
                WHERE alert_id = :aid
                """
            ),
            {"ack": True if warehouse.is_postgres else 1, "op": operator, "aid": alert_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO fact_alert_history (
                    alert_id, city_id, metric, previous_status, new_status,
                    previous_severity, new_severity, observed_value, notes, changed_at_utc
                ) VALUES (:aid, :cid, :m, :ps, 'ACKNOWLEDGED', :sev, :sev, :val, :notes, :ts)
                """
            ),
            {
                "aid": alert_id,
                "cid": row["city_id"],
                "m": row["metric"],
                "ps": row["status"],
                "sev": row["severity"],
                "val": row["current_value"],
                "notes": f"Acknowledged by {operator}",
                "ts": now_iso,
            },
        )
    return True
