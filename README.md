# Artifact Knowledge Base (`akb`)

Персональная база знаний на Obsidian: артефакты в Markdown с YAML frontmatter,
SQLite для классификации и скоринга, MCP-сервер для работы агентов и
отдельный агентский бандл для OpenCode (`agent-bundle/`).

## Установка

```bash
uv sync
```

Требуется Python >= 3.12. Windows CLI запускается как
`.venv/Scripts/python.exe -m akb ...`.

## Быстрый старт

```bash
# создать хранилище (создаёт структуру, .obsidian и .akb/)
akb init ~/Vaults/AKB

# установить агентский бандл в OpenCode-конфиг хранилища
python agent-bundle/install.py install --target ~/Vaults/AKB/.opencode
python agent-bundle/install.py status --target ~/Vaults/AKB/.opencode

# запустить MCP-сервер (stdio)
akb --vault ~/Vaults/AKB mcp
```

`akb init` создаёт:

- каталоги контента `Books/`, `Researches/`, `Articles/`, `Links/`, `Tools/`,
  `Devs/`, `Notes/`;
- `.obsidian/` с пресетами Obsidian (без `workspace.json`);
- `.akb/akb.sqlite3` и `.akb/taxonomy.yaml`.

Агентский бандл в `akb` не входит и устанавливается отдельно в `.opencode/`
(`akb-curator`, навык `akb-artifacts`, команды `/akb/add`, `/akb/link`,
`/akb/book`, `/akb/research`, MCP-конфиг).

Хранилище ищется по каталогу `.akb/` вверх от текущего, либо задаётся
`--vault PATH` / `-V PATH` до или после команды.

## Работа с артефактами

Добавление выполняет агент OpenCode по командам:

- `/akb/add <url>` — извлечь страницу инструментом окружения (TinyFish),
  определить тип `article` / `dev` / `tool`, классифицировать по таксономии,
  сгенерировать заметку и вызвать `save_artifact`;
- `/akb/link <url>` — краткая карточка ссылки (`type: link`, только
  `title` и `summary`);
- `/akb/book <path.pdf>` — книга из PDF (`prepare_artifact` → `save_artifact`);
- `/akb/research <тема>` — исследование (`prepare_artifact` → `save_artifact`).

Сценарий `/add`: агент извлекает контент → `get_taxonomy` → классификация →
`save_artifact(source, source_type, artifact_type, topics, content, new_topics)`.
Код AKB собирает заметку по шаблону, обновляет таксономию при новых темах,
создаёт сигнал интереса и пересчитывает DigestScore.

Подробнее: `docs/usecases/uc-01-add-artifact-by-url.md`,
`docs/usecases/uc-03-add-link.md`.

## MCP-сервер `akb`

Запуск: `akb --vault PATH mcp`. Инструменты:

- `get_taxonomy` — плоский список тем с `id`, `name`, `parent_id`, `status`,
  `description`, `aliases`;
- `prepare_artifact` — контекст для PDF-книги или research-темы: секции
  шаблона, кандидаты таксономии и контракт `save_artifact`;
- `save_artifact` — сохранение по данным агента: `source`, `source_type`
  (`url`/`pdf`/`research`), `artifact_type`, `topics`, `content`
  (`title`, `summary`, `sections`), опционально `new_topics`;
- `get_artifact` — артефакт по ID: метаданные, темы, сигналы интереса,
  путь к заметке и Markdown;
- `delete_artifact` — удаление артефакта, заметки и производных данных;
- `get_topics_by_score` — темы по DigestScore v1.4, горизонт 3/7/30 дней.

## Бандл агента

Автономный версионированный набор в `agent-bundle/`
(манифест `manifest.json`, текущая версия `1.2.0`). Он не входит в
Python-пакет `akb` и не зависит от его модулей:

- агент `akb-curator`;
- навык `akb-artifacts` и контракт `references/contract.md`;
- команды `/akb/add`, `/akb/link`, `/akb/book`, `/akb/research`;
- `opencode.json` с локальным MCP-сервером `akb`;
- автономный установщик `install.py`.

Установка/обновление и проверка:

```bash
python agent-bundle/install.py install --target DIR
python agent-bundle/install.py status --target DIR
```

По умолчанию `DIR` — текущий каталог `.opencode`.

Навык и команды работают только через MCP-инструменты и не редактируют
заметки, YAML или SQLite напрямую.

## CLI-команды

| Команда | Назначение |
|---|---|
| `akb init [PATH] [NAME]` | создать хранилище |
| `akb mcp` | MCP-сервер (stdio) |
| `akb tui` | просмотр тем, таксономии и артефактов |
| `akb scores [--horizon 3\|7\|30]` | темы по DigestScore |
| `akb related ID` | связанные артефакты по общим темам |
| `akb delete ID` | удалить артефакт |
| `akb topic-list [--status ...]` | список тем |
| `akb topic-activate ID` | активировать candidate-тему |
| `akb fonts [--install]` | проверить/установить шрифты Obsidian |

## Документация

- `docs/architecture/overview.md` — обзор архитектуры и модулей;
- `docs/architecture/operating-modes.md` — агентный режим работы;
- `docs/architecture/content-pipeline.md` — конвейер добавления;
- `docs/architecture/data-model.md` — SQLite и сущности;
- `docs/architecture/storage.md` — структура Vault;
- `docs/architecture/adaptive-topic-interest-scoring-v1.4.md` — модель скоринга;
- `docs/specifications/` — типы, таксономия, классификация, шаблоны;
- `docs/decisions/accepted-decisions.md` — принятые решения;
- `docs/usecases/` — сценарии;
- `agent-bundle/README.md` — автономный агентский бандл и его установка.

## Разработка

```bash
.venv/Scripts/python.exe -m compileall -q src/akb
uv build
```
