import json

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


def test_cli_skips_ai_when_no_credentials(tmp_path, monkeypatch):
    source = tmp_path / "sample.csv"
    source.write_text("item,amount\nA,10\nB,20\n", encoding="utf-8")
    output = tmp_path / "result"
    monkeypatch.delenv("GIGACHAT_CREDENTIALS", raising=False)
    monkeypatch.setattr(
        "sys.argv", ["datalens", "--input", str(source), "--output", str(output)]
    )

    assert main() == 0
    profile = json.loads((output / "profile.json").read_text(encoding="utf-8"))
    assert profile["ai_analysis"]["status"] == "not_configured"


def test_cli_can_disable_ai(tmp_path, monkeypatch):
    source = tmp_path / "sample.csv"
    source.write_text("item,amount\nA,10\nB,20\n", encoding="utf-8")
    output = tmp_path / "result"
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "not-used")
    monkeypatch.setattr(
        "sys.argv",
        ["datalens", "--input", str(source), "--output", str(output), "--no-ai"],
    )

    assert main() == 0
    profile = json.loads((output / "profile.json").read_text(encoding="utf-8"))
    assert profile["ai_analysis"]["status"] == "skipped"
