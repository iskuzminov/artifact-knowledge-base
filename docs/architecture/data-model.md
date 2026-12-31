# Модель данных

Версия: 0.2

## Источники правды

| Хранилище | Что содержит |
|---|---|
| Markdown-файлы Vault | заметки артефактов с YAML frontmatter, путь по типу |
| `.akb/taxonomy.yaml` | иерархия тем: `id`, `name`, `parent_id`, `aliases`, `status`, `description` |
| `.akb/akb.sqlite3` | метаданные артефактов, связи с темами, история, сигналы, проекция тем |

## SQLite-схема

- `artifacts(id, type, title, url UNIQUE, created, updated, content_hash)` —
  артефакт; `id` — ULID; `url` — нормализованный источник (URL, путь PDF,
  идентификатор research);
- `artifact_topics(artifact_id, topic_id, relevance, method, review_status,
  assigned_at)` — текущие темы артефакта (`relevance` 0..1, независимые веса);
- `classification_history(id, artifact_id, topic_id, relevance, action,
  changed_at)` — изменения классификации (`added`, `kept`, `unchanged`);
- `interest_signals(id, artifact_id, kind, occurred_at)` — сигналы интереса
  (`created`, при содержательном обновлении);
- `topics(id, name, parent_id, status)` — синхронизированная проекция
  `taxonomy.yaml`.

## Инварианты

- У каждой темы один основной родитель; `id` стабилен; статус `candidate`
  или `active`.
- Новые темы создаются как `candidate`; автоактивация — при достаточном
  числе артефактов в поддереве (`AUTO_ACTIVATE_MIN_ARTIFACTS = 3`).
- Сумма релевантностей тем не обязана равняться 1.
- DigestScore не хранится в БД: значения `topic_scales`/`digest_scores`
  вычисляются из сигналов и таксономии.
- Удаление артефакта удаляет его заметку, `artifact_topics`,
  `classification_history` и `interest_signals`; темы не удаляются.

## Заметка

YAML frontmatter содержит `id`, `type`, `title`, `url`, `created`, `updated`,
`tags` и поля шаблона; теги формируются из стабильных `id` тем.
