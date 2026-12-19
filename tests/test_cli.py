from datalens.cli import main


def test_cli_generates_reports(tmp_path, monkeypatch):
    source = tmp_path / "sample.csv"
    source.write_text("item,amount\nA,10\nB,20\n", encoding="utf-8")
    output = tmp_path / "result"
    monkeypatch.setattr(
        "sys.argv", ["datalens", "--input", str(source), "--output", str(output)]
    )

    assert main() == 0
    assert (output / "report.html").is_file()
    assert (output / "summary.json").is_file()
