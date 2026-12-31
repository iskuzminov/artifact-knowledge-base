# Обзор архитектуры

Версия: 0.2

## Назначение

AKB — персональная база знаний на Obsidian. Артефакты хранятся как Markdown-заметки
с YAML frontmatter; метаданные, классификация, сигналы интереса и скоринг —
в SQLite. Добавление и изменение артефактов выполняет агент OpenCode через
MCP-сервер `akb`.

## Компоненты

| Компонент | Ответственность |
|---|---|
| `akb init` / `vault.py` | создание структуры Vault, `.obsidian`, `.akb`, SQLite, таксономии |
| `akb mcp` / `mcp_server.py` | MCP-инструменты для агента (stdio) |
| `pipeline.py` | оркестрация сохранения: контекст → проверка решений → заметка → БД → таксономия → скоринг |
| `classification.py` | валидация решений, порог 0.60, максимум 5 тем, устранение иерархической избыточности, история и сигналы |
| `taxonomy.py` | загрузка/изменение `taxonomy.yaml`, `new_topics`, кандидаты тем, активация |
| `notes.py` | сборка Markdown по шаблонам типов, frontmatter, теги |
| `scoring.py` | DigestScore и масштабы активности по v1.4 |
| `store.py` | SQLite-схема, CRUD, связанные артефакты |
| `cli.py` / `tui.py` | управление хранилищем, просмотр тем/артефактов |
| `agent-bundle/` | автономный агент, навык, команды, MCP-конфиг и установщик; не входит в пакет `akb` |

## MCP-инструменты

- `get_taxonomy` — плоский список тем;
- `get_artifact(artifact_id)` — метаданные, темы, сигналы, путь и Markdown заметки;
- `delete_artifact(artifact_id)` — удаление артефакта и производных;
- `get_topics_by_score(horizon=3|7|30, limit, include_zero)` — темы по DigestScore;
- `prepare_artifact(source, source_type=pdf|research, artifact_type)` — секции шаблона,
  кандидаты таксономии и контракт `save_artifact`;
- `save_artifact(source, source_type, artifact_type, topics, content, new_topics)` —
  сохранение артефакта, обновление таксономии и пересчёт скоринга.

## Хранилище

См. `docs/architecture/storage.md` и `docs/architecture/data-model.md`.
