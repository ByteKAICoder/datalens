# DataLens — интеллектуальный анализатор качества данных

DataLens проверяет CSV-таблицы, оценивает качество данных и формирует подробный HTML-отчёт. При наличии ключа GigaChat приложение дополнительно готовит экспертное текстовое заключение и рекомендации.

## Возможности

- определение типов столбцов и профилирование структуры CSV;
- подсчёт пропусков и уникальных значений;
- обнаружение полностью дублирующихся строк и пустых столбцов;
- поиск числовых выбросов по правилу 1,5 × IQR;
- статистика числовых полей: минимум, максимум, среднее, медиана и квартили;
- ориентировочная оценка качества от 0 до 100;
- современный адаптивный HTML-отчёт;
- JSON-сводка, полный JSON-профиль и CSV со списком проблем;
- опциональное ИИ-заключение GigaChat с оценкой рисков и планом исправления;
- работа без API-ключа: базовая проверка полностью локальная.

Оценка — эвристический индикатор для первичной диагностики, а не универсальная метрика качества. Выбросы не обязательно являются ошибками.

## Быстрый запуск

Требуется Python 3.11 или новее.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

python -m pip install -e ".[dev]"
python -m datalens.cli --input data/sample.csv --output dist
```

Откройте HTML-отчёт:

```bash
# macOS
open dist/report.html
# Linux
xdg-open dist/report.html
# Windows
start dist/report.html
```

## Подключение GigaChat

1. Создайте проект GigaChat API в кабинете разработчика Sber и получите **Authorization Key**. Это ключ авторизации, а не краткоживущий Access Token.
2. Скопируйте `.env.example` в `.env` и вставьте ключ в переменную `GIGACHAT_CREDENTIALS`.
3. В macOS/Linux загрузите переменную в текущую сессию терминала:

```bash
cp .env.example .env
# Откройте .env и вставьте ключ после GIGACHAT_CREDENTIALS=
set -a
source .env
set +a
python -m datalens.cli --input data/sample.csv --output dist
```

В Windows PowerShell переменную можно задать для текущего терминала:

```powershell
$env:GIGACHAT_CREDENTIALS = "ВАШ_AUTHORIZATION_KEY"
python -m datalens.cli --input data/sample.csv --output dist
```

Если переменная задана, DataLens автоматически получает временный Access Token и запрашивает заключение GigaChat. Сам ключ и Access Token не записываются в отчёты. Внешней модели передаются только сводные показатели и список найденных проблем — исходные строки CSV не отправляются.

При проблеме с проверкой TLS-сертификата установите доверенные сертификаты НУЦ Минцифры согласно документации GigaChat. Проверка SSL в приложении всегда включена и не отключается.

Без `GIGACHAT_CREDENTIALS` формируется обычный отчёт, а в блоке ИИ будет указано, что интеграция не настроена. Чтобы принудительно отключить ИИ даже при заданном ключе, используйте `--no-ai`:

```bash
python -m datalens.cli --input data/sample.csv --output dist --no-ai
```

## Файлы результата

| Файл | Содержание |
|---|---|
| `report.html` | Панель с оценкой, карточками показателей, таблицами и заключением ИИ |
| `summary.json` | Краткие показатели и статус ИИ-анализа |
| `profile.json` | Полный профиль данных, проблемы и ответ GigaChat |
| `issues.csv` | Таблица обнаруженных проблем |

## Архитектура

```text
src/datalens/
  analyzer.py   локальное профилирование CSV и правила качества
  gigachat.py   авторизация и запрос заключения к GigaChat API
  report.py     HTML и машиночитаемые отчёты
  cli.py        интерфейс командной строки
scripts/
  verify_artifact.py  независимая проверка сформированных отчётов
tests/                модульные тесты анализатора, CLI, отчётов и GigaChat
.github/workflows/
  01-quality.yml      Quality CI: Ruff, pytest, smoke test
  02-project.yml      Project CI: анализ, артефакт и аудит
```

## GitHub Actions и секрет

В репозитории откройте **Settings → Secrets and variables → Actions → New repository secret** и создайте секрет:

- **Name:** `GIGACHAT_CREDENTIALS`
- **Secret:** ваш Authorization Key GigaChat API.

Workflow `02-project.yml` передаёт секрет приложению только на шаге анализа. Не добавляйте ключ в YAML, исходный код, README или коммиты. `.env` исключён из Git через `.gitignore`.

Если секрет не настроен, Project CI всё равно создаст и проверит обычный отчёт без ИИ. Если GigaChat временно недоступен или ключ некорректен, базовый анализ не теряется: в HTML сохраняется сообщение о проблеме интеграции.

### 01 — DataLens Quality CI

Запускается при push, pull request и вручную. Выполняет `ruff check`, `ruff format --check`, `pytest`, запускает приложение на `data/sample.csv` и проверяет комплектность и согласованность результатов. Для этого workflow секрет GigaChat не нужен.

### 02 — DataLens Project CI

Запускается при изменениях кода/данных или вручную через **Actions → 02 - DataLens Project CI → Run workflow**. Можно указать CSV-файл, находящийся в репозитории. Workflow создаёт отчёты, проверяет их, загружает артефакт `datalens-report`, а отдельный job скачивает и повторно проверяет артефакт.

**Где найти результат:** откройте успешный запуск Project CI во вкладке Actions, прокрутите до раздела **Artifacts** и скачайте `datalens-report`.

## Проверки локально

```bash
ruff check src tests scripts
ruff format --check src tests scripts
pytest -v
python -m datalens.cli --input data/sample.csv --output dist
python scripts/verify_artifact.py dist
```

Для применения автоформатирования:

```bash
ruff format src tests scripts
```

## Ограничения

- Поддерживается CSV с одной строкой заголовков; Excel и базы данных напрямую не читаются.
- Тип `number` определяется, если все непустые значения столбца можно преобразовать в конечные числа.
- Выбросы ищутся только в числовых столбцах по правилу 1,5 × IQR.
- Пустыми считаются ячейки после удаления пробелов; специальные строки вроде `N/A` пока считаются текстом.
- ИИ-анализ требует действующего Authorization Key, доступа к GigaChat API и доверенных TLS-сертификатов.
- ИИ может ошибаться: рекомендации нужно проверять. Для базового профилирования GigaChat не требуется.

## Документация

- `SUBMISSION.md` — информация для сдачи проекта.
- `AI_MODELS.md` — декларация использования моделей ИИ.
