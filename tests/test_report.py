import json

from datalens.analyzer import analyze_csv
from datalens.report import write_reports


def test_report_writer_creates_consistent_outputs(tmp_path):
    source = tmp_path / "input.csv"
    source.write_text("product,price\nBook,12\nPen,2\nBook,12\n", encoding="utf-8")
    report = analyze_csv(source)
    output = tmp_path / "dist"

    paths = write_reports(report, output)

    assert {path.name for path in paths} == {
        "summary.json",
        "profile.json",
        "issues.csv",
        "report.html",
    }
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    profile = json.loads((output / "profile.json").read_text(encoding="utf-8"))
    assert summary["issue_count"] == len(profile["issues"])
    assert "DataLens data quality report" in (output / "report.html").read_text()
