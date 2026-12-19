"""Command-line interface for DataLens."""

from __future__ import annotations

import argparse
import sys

from datalens.analyzer import DataLensError, analyze_csv
from datalens.report import write_reports


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="datalens",
        description="Profile a CSV file and generate data-quality reports.",
    )
    parser.add_argument("--input", required=True, help="Path to source CSV file.")
    parser.add_argument(
        "--output",
        default="dist",
        help="Directory for generated reports (default: dist).",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        report = analyze_csv(args.input)
        paths = write_reports(report, args.output)
    except (DataLensError, OSError) as exc:
        print(f"[DataLens] ERROR: {exc}", file=sys.stderr)
        return 2

    print(f"[DataLens] Analyzed {report['source']}")
    print(
        f"[DataLens] Rows: {report['row_count']}; "
        f"columns: {report['column_count']}; quality: {report['quality_score']}/100"
    )
    print(
        f"[DataLens] Issues: {report['issue_count']} "
        f"(errors={report['error_count']}, warnings={report['warning_count']})"
    )
    for path in paths:
        print(f"[DataLens] Created: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
