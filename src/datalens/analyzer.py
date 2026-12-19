"""CSV loading and data-quality analysis."""

from __future__ import annotations

import csv
import math
from collections import Counter
from pathlib import Path
from typing import Any


class DataLensError(ValueError):
    """Raised when an input CSV cannot be analyzed."""


def _is_number(value: str) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number)


def load_csv(
    path: str | Path, encoding: str = "utf-8-sig"
) -> tuple[list[str], list[dict[str, str]]]:
    """Load a CSV file and return its header and rows as dictionaries."""
    source = Path(path)
    if not source.is_file():
        raise DataLensError(f"Input file does not exist: {source}")
    try:
        with source.open("r", encoding=encoding, newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                raise DataLensError("CSV must contain a header row.")
            headers = [str(name).strip() for name in reader.fieldnames]
            if any(not name for name in headers):
                raise DataLensError("CSV contains an empty column name.")
            if len(set(headers)) != len(headers):
                raise DataLensError("CSV contains duplicate column names.")
            rows: list[dict[str, str]] = []
            for line_number, row in enumerate(reader, start=2):
                if None in row:
                    raise DataLensError(
                        f"Row {line_number} has more values than the header."
                    )
                rows.append({name: (row.get(name) or "").strip() for name in headers})
    except UnicodeDecodeError as exc:
        raise DataLensError(f"Could not decode CSV as {encoding}.") from exc
    except csv.Error as exc:
        raise DataLensError(f"Invalid CSV: {exc}") from exc
    if not rows:
        raise DataLensError("CSV must contain at least one data row.")
    return headers, rows


def _numeric_profile(values: list[str]) -> dict[str, Any] | None:
    present = [float(value) for value in values if value and _is_number(value)]
    nonempty = [value for value in values if value]
    if not nonempty or len(present) != len(nonempty):
        return None
    ordered = sorted(present)
    count = len(ordered)

    def percentile(fraction: float) -> float:
        if count == 1:
            return ordered[0]
        position = (count - 1) * fraction
        lower = math.floor(position)
        upper = math.ceil(position)
        if lower == upper:
            return ordered[lower]
        return ordered[lower] * (upper - position) + ordered[upper] * (position - lower)

    q1 = percentile(0.25)
    q3 = percentile(0.75)
    iqr = q3 - q1
    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr
    outliers = [
        value for value in present if value < lower_bound or value > upper_bound
    ]
    return {
        "count": count,
        "min": min(present),
        "max": max(present),
        "mean": sum(present) / count,
        "median": percentile(0.5),
        "q1": q1,
        "q3": q3,
        "outlier_count": len(outliers),
        "outlier_values": outliers,
    }


def analyze_csv(path: str | Path) -> dict[str, Any]:
    """Build a reproducible quality profile and issue list for a CSV file."""
    headers, rows = load_csv(path)
    row_count = len(rows)
    issues: list[dict[str, Any]] = []
    column_profiles: dict[str, Any] = {}

    duplicate_counts = Counter(tuple(row[name] for name in headers) for row in rows)
    duplicate_rows = sum(count - 1 for count in duplicate_counts.values() if count > 1)
    if duplicate_rows:
        issues.append(
            {
                "severity": "warning",
                "code": "duplicate_rows",
                "column": "",
                "count": duplicate_rows,
                "message": f"Found {duplicate_rows} duplicate row(s).",
            }
        )

    missing_total = 0
    for name in headers:
        values = [row[name] for row in rows]
        missing = sum(value == "" for value in values)
        missing_total += missing
        nonempty = [value for value in values if value]
        unique_count = len(set(nonempty))
        numeric = _numeric_profile(values)
        inferred_type = (
            "number" if numeric is not None else ("string" if nonempty else "empty")
        )
        profile: dict[str, Any] = {
            "type": inferred_type,
            "non_empty": len(nonempty),
            "missing": missing,
            "missing_percent": round(missing / row_count * 100, 2),
            "unique": unique_count,
        }
        if numeric is not None:
            profile["numeric"] = numeric
            if numeric["outlier_count"]:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "numeric_outliers",
                        "column": name,
                        "count": numeric["outlier_count"],
                        "message": (
                            f"Column '{name}' contains {numeric['outlier_count']} "
                            "value(s) outside the 1.5×IQR range."
                        ),
                    }
                )
        if missing:
            issues.append(
                {
                    "severity": "warning",
                    "code": "missing_values",
                    "column": name,
                    "count": missing,
                    "message": f"Column '{name}' contains {missing} missing value(s).",
                }
            )
        if not nonempty:
            issues.append(
                {
                    "severity": "error",
                    "code": "empty_column",
                    "column": name,
                    "count": row_count,
                    "message": f"Column '{name}' is completely empty.",
                }
            )
        column_profiles[name] = profile

    error_count = sum(issue["severity"] == "error" for issue in issues)
    warning_count = sum(issue["severity"] == "warning" for issue in issues)
    penalty = min(
        100,
        (missing_total / (row_count * len(headers))) * 60
        + (duplicate_rows / row_count) * 20
        + error_count * 10
        + warning_count * 2,
    )
    score = max(0, round(100 - penalty, 1))

    return {
        "source": Path(path).name,
        "row_count": row_count,
        "column_count": len(headers),
        "columns": column_profiles,
        "duplicate_rows": duplicate_rows,
        "missing_cells": missing_total,
        "issue_count": len(issues),
        "error_count": error_count,
        "warning_count": warning_count,
        "quality_score": score,
        "issues": issues,
    }
