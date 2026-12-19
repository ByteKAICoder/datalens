from datalens.gigachat import GigaChatError, analyze_with_gigachat


def sample_report():
    return {
        "source": "sales.csv",
        "row_count": 2,
        "column_count": 2,
        "quality_score": 95.0,
        "missing_cells": 0,
        "duplicate_rows": 0,
        "error_count": 0,
        "warning_count": 1,
        "columns": {"price": {"type": "number", "missing": 0}},
        "issues": [],
    }


def test_gigachat_reports_missing_credentials(monkeypatch):
    monkeypatch.delenv("GIGACHAT_CREDENTIALS", raising=False)

    result = analyze_with_gigachat(sample_report())

    assert result["status"] == "not_configured"
    assert "GIGACHAT_CREDENTIALS" in result["text"]


def test_gigachat_uses_summary_and_returns_analysis(monkeypatch):
    calls = []

    def fake_request(url, *, headers, data):
        calls.append((url, headers, data))
        if "oauth" in url:
            return {"access_token": "temporary-token"}
        return {
            "model": "GigaChat-3-Ultra",
            "choices": [{"message": {"content": "Данные выглядят корректно."}}],
        }

    monkeypatch.setattr("datalens.gigachat._request_json", fake_request)
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-credentials")

    result = analyze_with_gigachat(sample_report())

    assert result["status"] == "success"
    assert result["text"] == "Данные выглядят корректно."
    assert len(calls) == 2
    assert "Bearer temporary-token" == calls[1][1]["Authorization"]
    assert "sales.csv" in calls[1][2].decode("utf-8")


def test_gigachat_returns_error_without_crashing(monkeypatch):
    def fail_request(*args, **kwargs):
        raise GigaChatError("network unavailable")

    monkeypatch.setattr("datalens.gigachat._get_access_token", fail_request)
    result = analyze_with_gigachat(sample_report(), credentials="test")

    assert result["status"] == "error"
    assert "network unavailable" in result["text"]
