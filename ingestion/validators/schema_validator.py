"""Schema and physical range validation for extracted Open-Meteo payloads."""

from __future__ import annotations

from typing import Any


class SchemaValidationError(ValueError):
    """Raised when an API payload fails structural validation."""


def safe_float(value: Any) -> float | None:
    """Coerce numeric value to float or None; never turns missing data into 0."""
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if num != num:
        return None
    return num


def safe_int(value: Any) -> int | None:
    """Coerce numeric value to int or None."""
    num = safe_float(value)
    return None if num is None else int(round(num))


def validate_open_meteo_envelope(
    payload: dict[str, Any],
    required_vars: tuple[str, ...],
    *,
    require_current: bool = True,
    optional_vars: tuple[str, ...] = (),
) -> None:
    """Validate structure and series lengths of an Open-Meteo response."""
    if not isinstance(payload, dict):
        raise SchemaValidationError("Payload must be a JSON object")

    if require_current:
        current = payload.get("current")
        if not isinstance(current, dict) or "time" not in current:
            raise SchemaValidationError("Missing 'current' object with 'time'")
        for var in required_vars:
            if var not in current and var not in optional_vars:
                raise SchemaValidationError(f"Missing current variable: {var}")

    hourly = payload.get("hourly")
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list) or not hourly["time"]:
        raise SchemaValidationError("Missing or empty 'hourly.time' list")

    n_times = len(hourly["time"])
    for var in required_vars:
        if var in optional_vars and var not in hourly:
            continue
        series = hourly.get(var)
        if not isinstance(series, list) or len(series) != n_times:
            raise SchemaValidationError(f"Hourly series '{var}' missing or length != {n_times}")


def check_value_ranges(
    record: dict[str, Any],
    valid_ranges: dict[str, list[float]],
) -> tuple[bool, list[str]]:
    """Check numeric fields against configured physical bounds without dropping valid extremes."""
    violations: list[str] = []
    for field, bounds in valid_ranges.items():
        if field not in record or record[field] is None:
            continue
        low, high = float(bounds[0]), float(bounds[1])
        val = float(record[field])
        if val < low or val > high:
            violations.append(f"{field}={val} outside [{low}, {high}]")
    return len(violations) == 0, violations
