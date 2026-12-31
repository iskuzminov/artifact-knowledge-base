# AGENTS.md

Репозиторий Artifact Knowledge Base (`akb`): персональная база знаний на Obsidian
(Markdown + YAML frontmatter + SQLite) с MCP-сервером и отдельным
агентским бандлом для OpenCode.

## Структура

- `src/akb/` — Python-пакет `akb` (src layout).
- `agent-bundle/` — автономный версионируемый бандл агента: `akb-curator`,
  навык `akb-artifacts`, команды `/akb/add`, `/akb/link`, `/akb/book`,
  `/akb/research`, конфиг MCP и установщик `install.py`. Не входит в
  Python-пакет и не импортирует `akb`.
- `src/akb/resources/templates/` — Markdown-шаблоны типов артефактов.
- `src/akb/resources/obsidian/` и `src/akb/resources/fonts/` — пресеты
  Obsidian и шрифты.
- `docs/` — актуальная документация: `architecture/`, `specifications/`,
  `decisions/`, `usecases/`.
- `Vault/` — пример/рабочее Obsidian-хранилище.

## Код и команды

- Python >= 3.12; виртуальное окружение `.venv` (Windows: `.venv/Scripts/python.exe`).
- Запуск CLI: `.venv/Scripts/python.exe -m akb --help`.
- Типичные команды: `akb init`, `akb mcp`, `akb scores`, `akb related`,
  `akb delete`, `akb topic-list`, `akb topic-activate`, `akb tui`,
  `akb fonts`.
- Установка бандла: `python agent-bundle/install.py install|status
  --target <vault>/.opencode`.
- Проверка синтаксиса: `.venv/Scripts/python.exe -m compileall -q src/akb`.
- Сборка пакета: `uv build` (артефакты `dist/` не коммитить).

## Архитектурные правила

- Добавление артефактов идёт через агента: `/add` и `/link` извлекают контент
  инструментом окружения (TinyFish), классифицируют по таксономии из
  `get_taxonomy` и вызывают MCP `save_artifact`. URL-загрузка в AKB-коде
  отсутствует.
- `/book` и `/research` используют `prepare_artifact` → `save_artifact`.
- MCP `akb` — единственный способ записи артефактов агентом; агент не правит
  Vault, YAML и SQLite напрямую.
- Код AKB собирает заметку, обновляет таксономию при новых темах и
  пересчитывает DigestScore.
- `/link` создаёт краткую карточку (`type: link`, только `title` и `summary`).
- Бандл отделён от кода `akb`: не добавлять его в `src/akb/resources/` и
  не импортировать `akb` из `agent-bundle/`.
- Изменения контракта MCP/бандла синхронизировать в:
  `src/akb/mcp_server.py`, `agent-bundle/**`, `README.md`,
  `docs/usecases/` и `docs/decisions/`; версию бандла поднимать в
  `agent-bundle/manifest.json` и маркерах файлов.
- Стиль документации — краткие декларативные разделы; решения фиксируются
  с ID (`DEC-xxx`). Не возвращать в репозиторий удалённые CLI-команды и
  автономный LLM-режим.
