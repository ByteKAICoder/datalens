import csv

import pytest

from datalens.analyzer import DataLensError, analyze_csv, load_csv


def make_csv(tmp_path, name, headers, rows):
    path = tmp_path / name
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)
    return path


def test_analyzer_detects_missing_duplicates_and_numeric_outlier(tmp_path):
    path = make_csv(
        tmp_path,
        "sales.csv",
        ["amount", "region"],
        [
            [10, "north"],
            [11, "north"],
            [12, "south"],
            [13, ""],
            [14, "west"],
            [15, "west"],
            [1000, "east"],
            [10, "north"],
        ],
    )
    result = analyze_csv(path)

    assert result["row_count"] == 8
    assert result["column_count"] == 2
    assert result["duplicate_rows"] == 1
    assert result["missing_cells"] == 1
    assert result["columns"]["amount"]["type"] == "number"
    assert result["columns"]["amount"]["numeric"]["outlier_count"] == 1
    codes = {issue["code"] for issue in result["issues"]}
    assert {"duplicate_rows", "missing_values", "numeric_outliers"} <= codes
    assert 0 <= result["quality_score"] <= 100


def test_analyzer_does_not_mark_normal_values_as_outliers(tmp_path):
    path = make_csv(tmp_path, "normal.csv", ["value"], [[1], [2], [3], [4], [5]])
    result = analyze_csv(path)
    assert result["columns"]["value"]["numeric"]["outlier_count"] == 0
    assert result["issue_count"] == 0
    assert result["quality_score"] == 100


def test_empty_column_is_reported_as_error(tmp_path):
    path = make_csv(
        tmp_path, "empty.csv", ["name", "unused"], [["Ada", ""], ["Lin", ""]]
    )
    result = analyze_csv(path)
    assert result["error_count"] == 1
    assert any(issue["code"] == "empty_column" for issue in result["issues"])


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "header row"),
        ("name,name\nA,B\n", "duplicate column"),
        ("name,age\nAda,1,extra\n", "more values"),
        ("name\n", "at least one data row"),
    ],
)
def test_invalid_csv_is_rejected(tmp_path, content, message):
    path = tmp_path / "invalid.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(DataLensError, match=message):
        load_csv(path)


def test_missing_file_is_rejected(tmp_path):
    with pytest.raises(DataLensError, match="does not exist"):
        analyze_csv(tmp_path / "missing.csv")
