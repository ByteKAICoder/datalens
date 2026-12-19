"""Independent structural and consistency checks for generated DataLens reports."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path


def verify(directory: Path) -> None:
    required = ("report.html", "summary.json", "profile.json", "issues.csv")
    missing = [name for name in required if not (directory / name).is_file()]
    if missing:
        raise ValueError(f"Missing report files: {', '.join(missing)}")

    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    profile = json.loads((directory / "profile.json").read_text(encoding="utf-8"))
    if summary["row_count"] <= 0 or summary["column_count"] <= 0:
        raise ValueError("Summary must report at least one row and one column.")
    if not 0 <= summary["quality_score"] <= 100:
        raise ValueError("Quality score must be between 0 and 100.")
    if summary["issue_count"] != len(profile["issues"]):
        raise ValueError("Issue count in summary does not match the detailed profile.")
    if summary["column_count"] != len(profile["columns"]):
        raise ValueError("Column count in summary does not match the profile.")
    if "ai_status" not in summary or "ai_analysis" not in profile:
        raise ValueError("GigaChat analysis status is missing from the artifact.")

    with (directory / "issues.csv").open(encoding="utf-8", newline="") as stream:
        issue_rows = list(csv.DictReader(stream))
    if len(issue_rows) != summary["issue_count"]:
        raise ValueError("Issues CSV row count does not match the summary.")
    html = (directory / "report.html").read_text(encoding="utf-8")
    if (
        "<!doctype html>" not in html.lower()
        or '<html lang="ru">' not in html
        or "Отчёт о качестве данных" not in html
    ):
        raise ValueError(
            "В HTML-отчёте отсутствует русскоязычная разметка или заголовок."
        )

    print("[VERIFY] All four report files exist.")
    print("[VERIFY] JSON, CSV and HTML contents are consistent.")
    print(
        f"[VERIFY] {summary['row_count']} rows, {summary['column_count']} columns, "
        f"quality score {summary['quality_score']}/100."
    )


if __name__ == "__main__":
    try:
        verify(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"[VERIFY] FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
