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
    html = (output / "report.html").read_text(encoding="utf-8")
    assert '<html lang="ru">' in html
    assert "Отчёт о качестве данных" in html
    assert "Заключение ИИ" in html


def test_ai_html_is_rendered_as_formatted_content():
    from datalens.report import _format_ai_text

    result = _format_ai_text(
        "<h2>Общая оценка</h2><p>Качество <strong>хорошее</strong> и **важное**.</p>"
        "<ul><li>Первый пункт</li><li>Второй пункт</li></ul>"
    )

    assert "<h2>Общая оценка</h2>" in result
    assert "<strong>хорошее</strong>" in result
    assert "<strong>важное</strong>" in result
    assert "<ul>" in result and "<li>Первый пункт</li>" in result
    assert "&lt;h2&gt;" not in result


def test_ai_markdown_is_rendered_without_markdown_tokens():
    from datalens.report import _format_ai_text

    result = _format_ai_text(
        "## Общая оценка\n\nКачество **хорошее**.\n\n"
        "- Проверить пропуски\n- Изучить выбросы"
    )

    assert "<h2>Общая оценка</h2>" in result
    assert "<strong>хорошее</strong>" in result
    assert "<ul>" in result
    assert "<li>Проверить пропуски</li>" in result
    assert "##" not in result and "**" not in result


def test_ai_html_removes_unsafe_elements_and_attributes():
    from datalens.report import _format_ai_text

    result = _format_ai_text(
        '<h2 onclick="alert(1)">Итог</h2>'
        '<script>alert("xss")</script>'
        '<iframe src="https://example.com"></iframe>'
        "<p>Безопасный текст</p><img src=x onerror=alert(1)>"
    )

    assert "<h2>Итог</h2>" in result
    assert "<p>Безопасный текст</p>" in result
    assert "onclick" not in result
    assert "script" not in result and "alert" not in result
    assert "iframe" not in result and "img" not in result
