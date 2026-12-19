"""Интерфейс командной строки DataLens."""

from __future__ import annotations

import argparse
import os
import sys

from datalens.analyzer import DataLensError, analyze_csv
from datalens.gigachat import analyze_with_gigachat
from datalens.report import write_reports


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="datalens",
        description="Анализ качества CSV-файла и создание отчётов.",
    )
    parser.add_argument("--input", required=True, help="Путь к исходному CSV-файлу.")
    parser.add_argument(
        "--output",
        default="dist",
        help="Папка для отчётов (по умолчанию: dist).",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="Не запускать ИИ-анализ, даже если задан GIGACHAT_CREDENTIALS.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        report = analyze_csv(args.input)
        if args.no_ai:
            report["ai_analysis"] = {
                "status": "skipped",
                "provider": "GigaChat",
                "model": "GigaChat-3-Ultra",
                "text": "ИИ-анализ отключён параметром --no-ai.",
            }
        else:
            report["ai_analysis"] = analyze_with_gigachat(report)
        paths = write_reports(report, args.output)
    except (DataLensError, OSError) as exc:
        print(f"[DataLens] ОШИБКА: {exc}", file=sys.stderr)
        return 2

    print(f"[DataLens] Проанализирован файл: {report['source']}")
    print(
        f"[DataLens] Строк: {report['row_count']}; "
        f"столбцов: {report['column_count']}; "
        f"оценка качества: {report['quality_score']}/100"
    )
    print(
        f"[DataLens] Проблем: {report['issue_count']} "
        f"(ошибок: {report['error_count']}, предупреждений: {report['warning_count']})"
    )
    ai_status = report["ai_analysis"]["status"]
    if ai_status == "success":
        print("[DataLens] ИИ-заключение GigaChat успешно получено.")
    elif ai_status == "not_configured":
        print("[DataLens] GigaChat не настроен — создан обычный отчёт без ИИ.")
    elif ai_status == "error":
        print(f"[DataLens] ИИ-анализ недоступен: {report['ai_analysis']['text']}")
    else:
        print("[DataLens] ИИ-анализ пропущен.")
    for path in paths:
        print(f"[DataLens] Создан файл: {path}")
    if ai_status == "error" and os.getenv("GIGACHAT_CREDENTIALS"):
        print(
            "[DataLens] Основной отчёт создан; проверьте настройки GigaChat.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
