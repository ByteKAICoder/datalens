"""Генерация HTML-, JSON- и CSV-отчётов DataLens."""

from __future__ import annotations

import csv
import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

SEVERITY_LABELS = {"error": "Ошибка", "warning": "Предупреждение"}
ISSUE_LABELS = {
    "duplicate_rows": "Повторяющиеся строки",
    "numeric_outliers": "Числовые выбросы",
    "missing_values": "Пропущенные значения",
    "empty_column": "Пустой столбец",
}
TYPE_LABELS = {"number": "Числовой", "string": "Текстовый", "empty": "Пустой"}


def _safe_text(value: Any) -> str:
    return html.escape(str(value))


def _severity_name(value: str) -> str:
    return SEVERITY_LABELS.get(value, value)


_ALLOWED_AI_TAGS = {
    "h1",
    "h2",
    "h3",
    "h4",
    "p",
    "ul",
    "ol",
    "li",
    "strong",
    "b",
    "em",
    "i",
    "code",
    "pre",
    "blockquote",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "br",
    "hr",
}
_VOID_AI_TAGS = {"br", "hr"}
_DANGEROUS_AI_TAGS = {"script", "style", "iframe", "object", "embed", "svg", "math"}


class _AIHTMLSanitizer(HTMLParser):
    """Keep a small formatting allowlist and discard unsafe markup and content."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[str] = []
        self.suppressed: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs  # Model-provided attributes are never copied to the report.
        tag = tag.lower()
        if self.suppressed:
            if tag in _DANGEROUS_AI_TAGS:
                self.suppressed.append(tag)
            return
        if tag in _DANGEROUS_AI_TAGS:
            self.suppressed.append(tag)
        elif tag in _ALLOWED_AI_TAGS:
            self.parts.append(f"<{tag}>")
            if tag not in _VOID_AI_TAGS:
                self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.suppressed:
            if tag == self.suppressed[-1]:
                self.suppressed.pop()
            return
        if tag not in _ALLOWED_AI_TAGS or tag in _VOID_AI_TAGS:
            return
        if tag in self.stack:
            while self.stack:
                opened = self.stack.pop()
                self.parts.append(f"</{opened}>")
                if opened == tag:
                    break

    def handle_data(self, data: str) -> None:
        if not self.suppressed:
            self.parts.append(_inline_markdown(data))

    def close(self) -> None:
        super().close()
        while self.stack:
            self.parts.append(f"</{self.stack.pop()}>")


def _inline_markdown(value: str) -> str:
    """Convert a deliberately small, safe subset of Markdown inline syntax."""
    escaped = html.escape(value)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(
        r"\*\*(.+?)\*\*|__(.+?)__",
        lambda match: f"<strong>{match.group(1) or match.group(2)}</strong>",
        escaped,
    )
    escaped = re.sub(
        r"(?<!\*)\*([^*]+)\*|(?<!_)_([^_]+)_",
        lambda match: f"<em>{match.group(1) or match.group(2)}</em>",
        escaped,
    )
    return escaped


def _markdown_to_html(value: str) -> str:
    """Convert headings, paragraphs, lists, quotes and fenced code to HTML."""
    blocks: list[str] = []
    paragraph: list[str] = []
    list_tag: str | None = None
    code_lines: list[str] | None = None

    def flush_paragraph() -> None:
        if paragraph:
            content = "<br>".join(_inline_markdown(x) for x in paragraph)
            blocks.append(f"<p>{content}</p>")
            paragraph.clear()

    def flush_list() -> None:
        nonlocal list_tag
        if list_tag:
            blocks.append(f"</{list_tag}>")
            list_tag = None

    for raw_line in value.splitlines():
        line = raw_line.strip()
        if code_lines is not None:
            if line.startswith("```"):
                code = html.escape("\n".join(code_lines))
                blocks.append(f"<pre><code>{code}</code></pre>")
                code_lines = None
            else:
                code_lines.append(raw_line)
            continue
        if line.startswith("```"):
            flush_paragraph()
            flush_list()
            code_lines = []
        elif not line:
            flush_paragraph()
            flush_list()
        elif line.startswith("### ") or line.startswith("## ") or line.startswith("# "):
            flush_paragraph()
            flush_list()
            level = len(line) - len(line.lstrip("#"))
            heading = _inline_markdown(line[level:].strip())
            blocks.append(f"<h{level}>{heading}</h{level}>")
        elif re.match(r"^[-*+]\s+", line) or re.match(r"^\d+[.)]\s+", line):
            flush_paragraph()
            tag = "ol" if re.match(r"^\d+[.)]\s+", line) else "ul"
            if list_tag != tag:
                flush_list()
                list_tag = tag
                blocks.append(f"<{tag}>")
            item = re.sub(r"^(?:[-*+]\s+|\d+[.)]\s+)", "", line)
            blocks.append(f"<li>{_inline_markdown(item)}</li>")
        elif line.startswith("> "):
            flush_paragraph()
            flush_list()
            quote = _inline_markdown(line[2:])
            blocks.append(f"<blockquote><p>{quote}</p></blockquote>")
        else:
            flush_list()
            paragraph.append(line)

    if code_lines is not None:
        code = html.escape("\n".join(code_lines))
        blocks.append(f"<pre><code>{code}</code></pre>")
    flush_paragraph()
    flush_list()
    return "\n".join(blocks)


def _format_ai_text(value: str) -> str:
    """Render GigaChat HTML or Markdown safely as formatted report content."""
    text = value.strip()
    if not text:
        return "<p>Заключение не содержит текста.</p>"

    # Markdown-only answers need block conversion; HTML answers are sanitized
    # directly so their headings, tables and lists retain their structure.
    if not re.search(r"</?[a-zA-Z][^>]*>", text):
        text = _markdown_to_html(text)

    sanitizer = _AIHTMLSanitizer()
    sanitizer.feed(text)
    sanitizer.close()
    rendered = "".join(sanitizer.parts).strip()
    return rendered or "<p>Заключение не содержит отображаемого текста.</p>"


def write_reports(report: dict[str, Any], output_dir: str | Path) -> list[Path]:
    """Сохранить HTML-отчёт, краткую сводку, профиль и список проблем."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    ai_analysis = report.get(
        "ai_analysis",
        {
            "status": "not_configured",
            "provider": "GigaChat",
            "model": "GigaChat-3-Ultra",
            "text": "ИИ-анализ не запускался.",
        },
    )
    summary = {
        key: report[key]
        for key in (
            "source",
            "row_count",
            "column_count",
            "duplicate_rows",
            "missing_cells",
            "issue_count",
            "error_count",
            "warning_count",
            "quality_score",
        )
    }
    summary["ai_status"] = ai_analysis["status"]
    paths = [
        destination / "summary.json",
        destination / "profile.json",
        destination / "issues.csv",
        destination / "report.html",
    ]
    paths[0].write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    profile_data = dict(report)
    profile_data["ai_analysis"] = ai_analysis
    paths[1].write_text(
        json.dumps(profile_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    with paths[2].open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=["severity", "code", "column", "count", "message"]
        )
        writer.writeheader()
        writer.writerows(report["issues"])

    score = report["quality_score"]
    circumference = 2 * 3.14159 * 48
    dash_offset = circumference * (1 - score / 100)
    column_rows = "".join(
        "<tr>"
        f"<td><strong>{_safe_text(name)}</strong></td>"
        "<td><span class='type-pill'>"
        f"{TYPE_LABELS.get(profile['type'], _safe_text(profile['type']))}</span></td>"
        f"<td>{profile['non_empty']}</td>"
        f"<td><span class='missing-value'>{profile['missing']}</span></td>"
        f"<td>{profile['unique']}</td>"
        "<td><div class='bar'><span "
        f"style='width:{100 - profile['missing_percent']}%'></span></div>"
        f"<small>{100 - profile['missing_percent']:.1f}% заполнено</small></td>"
        "</tr>"
        for name, profile in report["columns"].items()
    )
    issue_rows = "".join(
        "<tr>"
        f"<td><span class='severity {issue['severity']}'>"
        f"{_safe_text(_severity_name(issue['severity']))}</span></td>"
        f"<td>{_safe_text(ISSUE_LABELS.get(issue['code'], issue['code']))}</td>"
        f"<td>{_safe_text(issue['column'] or '—')}</td>"
        f"<td><strong>{issue['count']}</strong></td>"
        f"<td>{_safe_text(issue['message'])}</td>"
        "</tr>"
        for issue in report["issues"]
    ) or (
        "<tr><td colspan='5' class='empty-state'>"
        "Отлично! Проблем не обнаружено.</td></tr>"
    )

    ai_status = ai_analysis["status"]
    ai_status_labels = {
        "success": "Анализ выполнен",
        "not_configured": "Ожидает подключения",
        "error": "Не удалось выполнить анализ",
        "skipped": "Анализ отключён",
    }
    ai_badge_class = "ai-ready" if ai_status == "success" else "ai-muted"
    ai_content = _format_ai_text(ai_analysis["text"])
    ai_section = f"""
<section class="ai-card" id="ai-analysis">
  <div class="section-heading ai-heading"><div><span class="eyebrow">ИИ-АНАЛИЗ · GIGACHAT</span><h2>Заключение ИИ</h2></div>
  <span class="ai-badge {ai_badge_class}">{ai_status_labels.get(ai_status, "Статус неизвестен")}</span></div>
  <div class="ai-body">{ai_content}</div>
  <p class="ai-footnote">ИИ-интерпретация носит рекомендательный характер. Проверяйте выводы перед исправлением данных.</p>
</section>"""

    document = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#101827">
<title>DataLens — Отчёт о качестве данных</title>
<style>
:root {{ color-scheme: light; font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #172033; background: #f3f6fb; font-synthesis: none; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #f3f6fb; }}
.topbar {{ background: #101827; color: #fff; padding: 22px max(24px, calc((100% - 1180px)/2)); display: flex; align-items: center; justify-content: space-between; gap: 20px; }}
.brand {{ display: flex; align-items: center; gap: 12px; font-size: 19px; font-weight: 750; letter-spacing: -.5px; }}
.brand-mark {{ width: 38px; height: 38px; border-radius: 12px; display: grid; place-items: center; color: #07131e; font-weight: 900; background: linear-gradient(135deg,#62e6c1,#7aa8ff); }}
.top-meta {{ color: #aab7ca; font-size: 12px; text-align: right; }}
main {{ max-width: 1180px; margin: 34px auto 70px; padding: 0 24px; }}
.hero {{ display: flex; justify-content: space-between; align-items: center; gap: 30px; padding: 34px; border-radius: 24px; background: linear-gradient(120deg,#17263b,#243d5c); color: #fff; box-shadow: 0 16px 40px #1c34501c; }}
.eyebrow {{ color: #79d9c1; font-size: 10px; font-weight: 800; letter-spacing: 1.7px; }}
.hero h1 {{ font-size: clamp(25px,4vw,36px); letter-spacing: -1px; margin: 9px 0 8px; }}
.hero p {{ margin: 0; color: #b8c7d9; font-size: 14px; }}
.file-name {{ display: inline-flex; gap: 8px; align-items: center; margin-top: 20px; padding: 8px 12px; border-radius: 9px; background: #ffffff12; color: #dce8f7; font-size: 12px; overflow-wrap: anywhere; }}
.score-wrap {{ flex: 0 0 154px; text-align: center; }}
.score-ring {{ width: 138px; height: 138px; margin: auto; position: relative; display: grid; place-items: center; }}
.score-ring svg {{ position: absolute; inset: 0; transform: rotate(-90deg); }}
.score-ring circle {{ fill: none; stroke-width: 9; }}
.score-ring .track {{ stroke: #ffffff20; }}
.score-ring .progress {{ stroke: #62e6c1; stroke-linecap: round; stroke-dasharray: {circumference:.2f}; stroke-dashoffset: {dash_offset:.2f}; }}
.score-number {{ position: relative; font-size: 34px; font-weight: 800; letter-spacing: -1.5px; }}
.score-number small {{ display: block; font-size: 11px; font-weight: 500; color: #aebed0; letter-spacing: 0; }}
.score-caption {{ margin-top: 10px; font-size: 12px; color: #c3d0df; }}
.score-caption strong {{ color: #7ce5c5; }}
.stats {{ display: grid; grid-template-columns: repeat(4,1fr); gap: 14px; margin: 20px 0 30px; }}
.stat-card {{ padding: 20px; border: 1px solid #e6ebf2; border-radius: 17px; background: #fff; box-shadow: 0 4px 14px #26364a08; }}
.stat-label {{ color: #718096; font-size: 12px; }}
.stat-value {{ margin-top: 8px; font-size: 27px; font-weight: 780; letter-spacing: -.8px; }}
.stat-note {{ margin-top: 4px; color: #8a96a8; font-size: 11px; }}
.stat-value.teal {{ color: #0c9b79; }} .stat-value.amber {{ color: #c27a18; }} .stat-value.red {{ color: #d34b54; }}
.panel {{ padding: 25px; margin-top: 18px; border: 1px solid #e6ebf2; border-radius: 19px; background: #fff; box-shadow: 0 4px 14px #26364a08; }}
.section-heading {{ display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 20px; }}
h2 {{ margin: 4px 0 0; font-size: 19px; letter-spacing: -.4px; }}
.section-heading .eyebrow {{ color: #8492a6; }}
.pills {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.pill {{ border-radius: 30px; padding: 7px 11px; font-size: 11px; font-weight: 650; background: #f1f5f9; color: #506078; }}
.pill.error {{ background: #fff0f0; color: #c33f4b; }} .pill.warning {{ background: #fff7e8; color: #a66a13; }}
.table-wrap {{ overflow-x: auto; }}
table {{ width: 100%; border-collapse: collapse; min-width: 650px; font-size: 12px; }}
th {{ text-align: left; padding: 12px 13px; color: #8290a3; font-size: 10px; text-transform: uppercase; letter-spacing: .7px; background: #f7f9fc; }}
td {{ padding: 14px 13px; border-bottom: 1px solid #edf1f6; vertical-align: middle; }}
tr:last-child td {{ border-bottom: 0; }}
.type-pill {{ background: #eef4ff; color: #5272aa; border-radius: 6px; padding: 5px 8px; font-size: 10px; }}
.missing-value {{ color: #c27a18; font-weight: 700; }}
.bar {{ width: 100px; height: 6px; border-radius: 10px; background: #edf1f6; overflow: hidden; }}
.bar span {{ display: block; height: 100%; border-radius: inherit; background: #23b894; }}
td small {{ display: block; color: #8a96a8; margin-top: 5px; font-size: 10px; }}
.severity {{ display: inline-block; border-radius: 6px; padding: 5px 8px; font-size: 10px; font-weight: 700; }}
.severity.error {{ color: #c33f4b; background: #fff0f0; }} .severity.warning {{ color: #a66a13; background: #fff7e8; }}
.empty-state {{ text-align: center; color: #0b9675; padding: 26px; }}
.ai-card {{ padding: 26px; margin-top: 20px; border: 1px solid #dce9e8; border-radius: 20px; background: linear-gradient(145deg,#f1fbf8,#fff 70%); box-shadow: 0 8px 26px #0e8d7110; }}
.ai-heading .eyebrow {{ color: #149879; }}
.ai-badge {{ padding: 7px 11px; border-radius: 30px; font-size: 10px; font-weight: 700; }}
.ai-ready {{ background: #dcf8ed; color: #087c5e; }} .ai-muted {{ background: #edf1f6; color: #68778b; }}
.ai-body {{ color: #34445a; font-size: 13px; line-height: 1.75; }}
.ai-body h1,.ai-body h2,.ai-body h3,.ai-body h4 {{ color: #172b40; line-height: 1.35; margin: 20px 0 7px; }} .ai-body h1 {{ font-size: 19px; }} .ai-body h2 {{ font-size: 16px; }} .ai-body h3,.ai-body h4 {{ font-size: 14px; }} .ai-body p {{ margin: 8px 0; }} .ai-body ul,.ai-body ol {{ margin: 7px 0 12px; padding-left: 22px; }} .ai-body li {{ padding: 3px 0; }} .ai-body strong {{ color: #20364c; }} .ai-body code {{ padding: 2px 5px; border-radius: 5px; background: #e8f1ef; font-size: .92em; }} .ai-body pre {{ overflow-x: auto; padding: 12px; border-radius: 9px; background: #edf4f2; }} .ai-body blockquote {{ margin: 12px 0; padding: 4px 14px; border-left: 3px solid #65cdb1; color: #607386; }} .ai-body table {{ min-width: 0; margin: 12px 0; font-size: 12px; }} .ai-body th {{ background: #eaf4f1; }} .ai-body td,.ai-body th {{ padding: 8px 10px; }}
.ai-footnote {{ border-top: 1px solid #e1efeb; padding-top: 13px; margin: 20px 0 0; color: #82918e; font-size: 10px; }}
footer {{ text-align: center; color: #98a3b2; font-size: 11px; padding: 28px 0 0; }}
@media (max-width:760px) {{ main {{ margin-top: 20px; padding: 0 14px; }} .hero {{ padding: 24px; align-items: flex-start; }} .score-wrap {{ flex-basis: 112px; }} .score-ring {{ width: 104px; height: 104px; }} .score-ring svg {{ width: 104px; height: 104px; }} .score-number {{ font-size: 27px; }} .stats {{ grid-template-columns: repeat(2,1fr); gap: 9px; }} .stat-card {{ padding: 15px; }} .stat-value {{ font-size: 23px; }} .panel,.ai-card {{ padding: 18px; }} }}
@media (max-width:480px) {{ .topbar {{ padding: 16px; }} .top-meta {{ max-width: 130px; }} .hero {{ display: block; }} .score-wrap {{ display: flex; align-items: center; gap: 12px; text-align: left; margin-top: 22px; }} .score-ring {{ margin: 0; }} .score-caption {{ margin: 0; }} .section-heading {{ align-items: flex-start; }} }}
</style>
</head>
<body>
<div class="topbar"><div class="brand"><span class="brand-mark">D</span>DataLens</div><div class="top-meta">АНАЛИТИКА КАЧЕСТВА ДАННЫХ<br>Автоматический отчёт</div></div>
<main>
<header class="hero"><div><span class="eyebrow">ОТЧЁТ О КАЧЕСТВЕ ДАННЫХ</span><h1>Проверка завершена</h1><p>Профиль CSV-файла и результаты диагностики в одном месте.</p><div class="file-name">▤ {_safe_text(report["source"])}</div></div>
<div class="score-wrap"><div class="score-ring"><svg viewBox="0 0 120 120" aria-hidden="true"><circle class="track" cx="60" cy="60" r="48"/><circle class="progress" cx="60" cy="60" r="48"/></svg><div class="score-number">{score}<small>из 100</small></div></div><div class="score-caption">Оценка качества<br><strong>{"Хорошее состояние" if score >= 85 else "Есть что улучшить" if score >= 65 else "Требуется внимание"}</strong></div></div></header>
<div class="stats">
<div class="stat-card"><div class="stat-label">Строк данных</div><div class="stat-value">{report["row_count"]}</div><div class="stat-note">Записей в таблице</div></div>
<div class="stat-card"><div class="stat-label">Столбцов</div><div class="stat-value">{report["column_count"]}</div><div class="stat-note">Полей для анализа</div></div>
<div class="stat-card"><div class="stat-label">Ошибки</div><div class="stat-value red">{report["error_count"]}</div><div class="stat-note">Критичные проблемы</div></div>
<div class="stat-card"><div class="stat-label">Предупреждения</div><div class="stat-value amber">{report["warning_count"]}</div><div class="stat-note">Требуют проверки</div></div>
</div>
<section class="panel"><div class="section-heading"><div><span class="eyebrow">СВОДКА</span><h2>Общее состояние</h2></div><span class="pill">{report["issue_count"]} проблем всего</span></div>
<div class="pills"><span class="pill">Пропущено ячеек: {report["missing_cells"]}</span><span class="pill">Дубликатов строк: {report["duplicate_rows"]}</span><span class="pill error">Ошибок: {report["error_count"]}</span><span class="pill warning">Предупреждений: {report["warning_count"]}</span></div></section>
<section class="panel"><div class="section-heading"><div><span class="eyebrow">СТРУКТУРА ДАННЫХ</span><h2>Профиль столбцов</h2></div></div><div class="table-wrap"><table><thead><tr><th>Столбец</th><th>Тип данных</th><th>Заполнено</th><th>Пропуски</th><th>Уникальных</th><th>Полнота</th></tr></thead><tbody>{column_rows}</tbody></table></div></section>
<section class="panel"><div class="section-heading"><div><span class="eyebrow">ДИАГНОСТИКА</span><h2>Найденные проблемы</h2></div></div><div class="table-wrap"><table><thead><tr><th>Уровень</th><th>Тип проблемы</th><th>Столбец</th><th>Количество</th><th>Подробности</th></tr></thead><tbody>{issue_rows}</tbody></table></div></section>
{ai_section}
<footer>Сформировано DataLens · Числовые выбросы определяются по правилу 1,5 × межквартильный размах (IQR).<br>Оценка качества является ориентировочным показателем, а не гарантией корректности данных.</footer>
</main></body></html>"""
    paths[3].write_text(document, encoding="utf-8")
    return paths
