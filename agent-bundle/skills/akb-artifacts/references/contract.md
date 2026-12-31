# Контракт `save_artifact`

Версия контракта: `1.2.0` (бандл `akb-agent-bundle`).

## Вход

| Поле | Тип | Обязательно | Описание |
|---|---|---|---|
| `source` | string | да | URL для `source_type="url"`, путь к PDF для `pdf`, тема для `research` |
| `source_type` | `"url" \| "pdf" \| "research"` | нет | по умолчанию `url` |
| `artifact_type` | string | да | `article`, `dev`, `tool`, `link`, `book`, `research` |
| `topics` | list[object] | да | решения агента: `{topic_id, relevance (0..1), evidence}` |
| `content` | object | да | `{title, summary, sections}`; `sections` — map `{секция: markdown}` |
| `new_topics` | list[object] | нет | новые темы: `{slug, name, parent_id, description, aliases}` |

`content.summary` — 2–4 предложения. `content.sections` содержит только секции шаблона выбранного типа; для `link` секции не используются (только `title` и `summary`).

## Ответ `save_artifact`

```json
{
  "artifact_id": "...",
  "status": "created | updated",
  "type": "dev",
  "title": "...",
  "note_path": "Devs/...md",
  "url": "https://...",
  "topics": [{ "topic_id": "...", "relevance": 0.9 }],
  "dropped_decisions": [],
  "created_topics": ["new-topic-id"],
  "topic_errors": [],
  "scoring": { "horizon_days": 7, "topics": { "topic-id": 0.42 } }
}
```

## Что делает AKB

1. Валидирует тип, темы и контент.
2. Создаёт новые `candidate`-темы и синхронизирует таксономию (YAML + SQLite).
3. Проверяет классификацию: релевантность 0..1, порог 0.60, не более 5 прямых тем, устранение предок/потомок.
4. Собирает заметку по шаблону типа, пишет Markdown в Vault и обновляет SQLite.
5. Создаёт/обновляет сигнал интереса и пересчитывает DigestScore (горизонт 7 дней в ответе).

## Ограничения

- `save_artifact` не извлекает веб-страницы и не принимает сырой HTML/текст как контент заметки.
- Заметки, YAML и SQLite изменяются только через AKB; агент не редактирует их напрямую.
- URL повторно сохраняется как обновление существующего артефакта.
