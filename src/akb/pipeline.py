"""Оркестрация артефактов: решения агента -> заметка, таксономия, скоринг."""
import hashlib
from datetime import datetime, timezone

from . import classification, config, notes, scoring, store, taxonomy


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_artifact_id(con) -> str:
    from .ids import new_id

    return new_id()


SOURCE_TYPES = ("url", "pdf", "research")


def _artifact_text(agent_result: dict) -> str:
    """Текст, сгенерированный агентом для заметки: основа content_hash."""
    parts = [
        str(agent_result.get("title") or ""),
        str(agent_result.get("summary") or ""),
    ]
    sections = notes.sanitize_sections(agent_result.get("sections"))
    parts.extend(f"{key}:\n{value}" for key, value in sections.items())
    return "\n\n".join(part for part in parts if part.strip())


def _source_content(
    source: str, source_type: str, agent_result: dict | None = None
) -> tuple[str | None, dict]:
    """Вернуть (канонический url/ключ, контент) для источника артефакта.

    Для URL контент уже извлечён и сгенерирован агентом: сетевой запрос
    в akb не выполняется, сервер доверяет переданному контракту.
    """
    from pathlib import Path

    if source_type == "url":
        result = agent_result or {}
        text = _artifact_text(result)
        return source.strip(), {
            "title": result.get("title") or source,
            "text": text,
            "content_hash": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
        }
    if source_type == "pdf":
        from . import context

        path = Path(source).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"PDF-файл не найден: {source}")
        ctx = context.context_from_pdf(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        return str(path), {
            "title": ctx.title,
            "text": ctx.text,
            "content_hash": digest,
            "pages": ctx.pages,
        }
    if source_type == "research":
        return None, {"title": source, "text": "", "content_hash": None}
    raise ValueError(f"Неизвестный source_type: {source_type!r}; допустимо: {', '.join(SOURCE_TYPES)}")


def add_artifact(agent_result: dict, *, source: str | None = None, source_type: str = "url") -> dict:
    """Применяет готовые решения агента: тип + классификация + контент.

    source_type: url (article/dev/tool/link), pdf (book), research (research).
    agent_result = {"type": ..., "title": ..., "summary": ...,
                  "decisions": [{"topic_id", "relevance", "evidence"}],
                  "sections": {...}, "new_topics": [...]}
    """
    if source_type == "url" and not source:
        raise ValueError("для source_type=url нужен source (URL)")
    if source_type == "pdf" and not source:
        raise ValueError("для source_type=pdf нужен source (путь к PDF)")
    if source_type == "research" and not source:
        raise ValueError("для source_type=research нужен source (тема исследования)")

    canonical_url, content = (
        _source_content(source or "", source_type, agent_result) if source else (None, {})
    )

    if source_type == "research":
        title = agent_result.get("title") or source
        text = _artifact_text(agent_result)
        content = {
            "title": title,
            "text": text,
            "content_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }

    con = store.connect()
    store.sync_taxonomy(con)
    existing_id = store.artifact_by_url(con, canonical_url) if canonical_url else None
    is_update = existing_id is not None

    # Новые candidate-темы создаются до валидации решений по таксономии.
    # Двухпроходно: сначала темы без родителя/с существующим родителем,
    # затем дети тем из этой же пачки. parent_id: id/имя/алиас.
    created_topics = []
    topic_errors = []
    pending = [dict(nt) for nt in (agent_result.get("new_topics") or [])]
    for nt in pending:
        ref = nt.get("parent_id")
        resolved = taxonomy.resolve_parent_ref(ref) if ref else None
        if ref and resolved:
            nt["parent_id"] = resolved
        elif ref:
            nt["parent_id"] = None
            nt["_raw_parent"] = ref

    def _create(nt):
        res = taxonomy.add_topic(
            nt.get("slug") or nt.get("id"),
            nt.get("name"),
            nt.get("parent_id"),
            nt.get("description", ""),
            nt.get("aliases"),
        )
        if not res["created"] and res.get("errors"):
            topic_errors.append({"id": res["id"], "errors": res["errors"]})
        if res["created"]:
            created_topics.append(res["id"])
            con.execute(
                "INSERT INTO classification_history (artifact_id, topic_id, relevance, action, changed_at) VALUES (?,?,?,?,?)",
                (None, res["id"], None, "topic_created", _now()),
            )
        return res

    unresolved = [nt for nt in pending if nt.get("_raw_parent")]
    for nt in pending:
        if not nt.get("_raw_parent"):
            _create(nt)
    for nt in unresolved:
        ref = nt["_raw_parent"]
        nt["parent_id"] = ref if taxonomy.resolve_parent_ref(ref) else None
        _create(nt)
    if created_topics:
        store.sync_taxonomy(con)  # YAML -> SQLite

    artifact_type = (agent_result.get("type") or "").strip()
    if not artifact_type:
        raise ValueError("artifact_type обязателен")
    title = agent_result.get("title") or content.get("title") or source or "Без названия"
    tax_now = taxonomy.load_taxonomy()
    raw_decisions = agent_result.get("decisions", [])
    dropped_decisions = [d for d in raw_decisions if d.get("topic_id") not in tax_now]
    decisions = classification.validate_decisions(raw_decisions)
    artifact_id = existing_id or _new_artifact_id(con)
    now = _now()
    tags = notes.tags_for([d["topic_id"] for d in decisions])

    artifact = {
        "id": artifact_id,
        "type": artifact_type,
        "title": title,
        "url": canonical_url,
        "created": store.artifact_created(con, artifact_id) or now,
        "updated": now,
        "tags": tags,
        "content_hash": content.get("content_hash", ""),
        "summary": agent_result.get("summary"),
        "sections": notes.sanitize_sections(agent_result.get("sections")),
    }
    old = store.artifact_row(con, artifact_id) if is_update else None
    store.upsert_artifact(con, artifact)
    if old and old["type"] != artifact_type:
        # Тип изменился: старая заметка (другая категория) не нужна.
        old_note = notes.find_note({"type": old["type"], "title": old["title"], "id": artifact_id}, config.VAULT_DIR)
        if old_note:
            old_note.unlink()
    cls = classification.apply_classification(con, artifact_id, decisions)
    auto = _auto_activate_topics(con, [d["topic_id"] for d in cls["assigned"]])
    note_path = notes.write_note(
        {**artifact, "tags": tags},
        config.VAULT_DIR,
    )
    # Пересчет DigestScore после изменения классификации/сигналов.
    scores = scoring.digest_scores(con, 7)
    top_scores = {
        tid: round(score, 4)
        for tid, score in sorted(scores.items(), key=lambda item: -item[1])
        if score > 0
    }
    con.close()
    return {
        "artifact_id": artifact_id,
        "type": artifact_type,
        "topics": cls["assigned"],
        "signal": cls["signal"],
        "note": str(note_path),
        "updated_existing": is_update,
        "auto_activated": auto,
        "created_topics": created_topics,
        "topic_errors": topic_errors,
        "dropped_decisions": dropped_decisions,
        "scoring": {
            "horizon_days": 7,
            "topics": top_scores,
        },
    }


def _auto_activate_topics(con, topic_ids: list[str]) -> list[dict]:
    """Автоматическая активация candidate-тем, набравших порог артефактов.

    Порог: store.AUTO_ACTIVATE_MIN_ARTIFACTS. YAML - источник истины,
    после изменений темы синхронизируются в SQLite.
    """
    checked = []
    for tid in topic_ids:
        for candidate in [*taxonomy.ancestors(tid), tid]:
            if candidate not in checked:
                checked.append(candidate)
    activated = []
    for tid in checked:
        topic = taxonomy.load_taxonomy().get(tid)
        if not topic or topic.status != "candidate":
            continue
        count = store.topic_artifact_count(con, tid)
        if count >= store.AUTO_ACTIVATE_MIN_ARTIFACTS:
            res = taxonomy.set_status(tid, "active")
            if res["changed"]:
                activated.append({"topic_id": tid, "artifacts": count})
    if activated:
        store.sync_taxonomy(con)
    return activated


def topic_activate(topic_id: str) -> dict:
    """Ручная активация темы: YAML + немедленная синхронизация SQLite."""
    con = store.connect()
    res = taxonomy.set_status(topic_id, "active")
    if res["changed"]:
        store.sync_taxonomy(con)
    con.close()
    return res


def topic_list(status: str | None = None) -> list[dict]:
    """Список тем с числом привязанных артефактов, опционально по статусу."""
    con = store.connect()
    items = []
    for tid, t in taxonomy.load_taxonomy().items():
        if status and t.status != status:
            continue
        items.append({
            "id": tid,
            "name": t.name,
            "status": t.status,
            "parent_id": t.parent_id,
            "artifacts": store.topic_artifact_count(con, tid),
        })
    con.close()
    items.sort(key=lambda i: (-i["artifacts"], i["id"]))
    return items


def related(artifact_id: str, limit: int = 10) -> dict:
    """Связанные артефакты по общим темам."""
    con = store.connect()
    row = store.artifact_row(con, artifact_id)
    if not row:
        return {"artifact_id": artifact_id, "error": "artifact not found", "related": []}
    items = store.related_artifacts(con, artifact_id, limit)
    con.close()
    return {"artifact_id": artifact_id, "title": row["title"], "related": items}




def prepare_artifact(
    source: str,
    source_type: str = "pdf",
    artifact_type: str | None = None,
) -> dict:
    """Контекст для PDF-книги или research-темы: секции шаблона и кандидаты.

    Для URL используется инструмент извлечения веб-контента окружения агента.
    """
    if source_type not in ("pdf", "research"):
        raise ValueError("source_type для prepare_artifact: pdf или research")
    if not source or not str(source).strip():
        raise ValueError("source не может быть пустым")

    if source_type == "pdf":
        from pathlib import Path
        from . import context

        path = Path(source).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"PDF-файл не найден: {source}")
        ctx = context.context_from_pdf(path)
        suggested = "book"
    else:
        from . import context

        topic = str(source).strip()
        ctx = context.Context(source="research", title=topic, meta={"topic": topic})
        suggested = "research"

    resolved_type = artifact_type or suggested
    candidates = taxonomy.taxonomy_candidates({"title": ctx.title, "text": ctx.text})
    sections = notes.template_sections(resolved_type)
    return {
        "source": source,
        "source_type": source_type,
        "path": ctx.path,
        "pages": ctx.pages,
        "title": ctx.title or source,
        "artifact_type": resolved_type,
        "suggested_type": suggested,
        "text_fragment": ctx.text[:12000],
        "candidates": candidates,
        "template_sections": sections,
        "contract": {
            "tool": "save_artifact",
            "source": "путь к PDF или тема research",
            "source_type": source_type,
            "artifact_type": resolved_type,
            "topics": [{"topic_id": "string", "relevance": "0..1", "evidence": "string"}],
            "content": {
                "title": "string",
                "summary": "2-4 предложения",
                "sections": "map {section_title: markdown}; только template_sections",
            },
            "new_topics": [{
                "slug": "kebab-case", "name": "string", "parent_id": "string|null",
                "description": "string", "aliases": ["string"],
            }],
        },
    }


def get_artifact(artifact_id: str) -> dict:
    """Артефакт по ID: метаданные, темы, сигналы интереса и заметка Vault."""
    con = store.connect()
    row = con.execute(
        """SELECT id, type, title, url, created, updated, content_hash
           FROM artifacts WHERE id=?""",
        (artifact_id,),
    ).fetchone()
    if not row:
        con.close()
        return {"found": False, "artifact_id": artifact_id}

    artifact = dict(row)
    taxonomy_topics = taxonomy.load_taxonomy()
    topics = []
    for rel in con.execute(
        """SELECT topic_id, relevance, method, review_status, assigned_at
           FROM artifact_topics WHERE artifact_id=?
           ORDER BY relevance DESC, topic_id""",
        (artifact_id,),
    ):
        item = dict(rel)
        topic = taxonomy_topics.get(item["topic_id"])
        item["name"] = topic.name if topic else None
        item["status"] = topic.status if topic else None
        topics.append(item)

    signals = [
        dict(sig)
        for sig in con.execute(
            """SELECT id, kind, occurred_at FROM interest_signals
               WHERE artifact_id=? ORDER BY occurred_at DESC, id""",
            (artifact_id,),
        )
    ]
    con.close()

    note = notes.find_note(artifact, config.VAULT_DIR)
    content = None
    if note:
        try:
            content = note.read_text(encoding="utf-8")
        except OSError:
            note = None

    return {
        "found": True,
        **artifact,
        "topics": topics,
        "interest_signals": signals,
        "note_path": str(note) if note else None,
        "content": content,
    }


def delete_artifact(artifact_id: str) -> dict:
    """Удаление артефакта по ID.

    Удаляются: заметка из Vault, строка artifacts и все производные
    (artifact_topics, classification_history, interest_signals).
    Темы таксономии (включая созданные при добавлении candidate)
    остаются. Скоринг - производные данные, пересчитывается при
    следующем вызове scores/digest_scores.
    """
    con = store.connect()
    row = con.execute("SELECT id, type, title FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
    if not row:
        con.close()
        return {"artifact_id": artifact_id, "deleted": False, "error": "not found"}
    artifact = {"id": row[0], "type": row[1], "title": row[2]}
    topics = [r[0] for r in con.execute(
        "SELECT topic_id FROM artifact_topics WHERE artifact_id=?", (artifact_id,))]
    deleted = store.delete_artifact(con, artifact_id)
    note = notes.find_note(artifact, config.VAULT_DIR)
    note_path = None
    if note:
        note.unlink()
        note_path = str(note)
    con.close()
    return {
        "artifact_id": artifact_id,
        "deleted": deleted,
        "title": artifact["title"],
        "topics_detached": topics,
        "note_deleted": note_path,
    }


def scores(digest_horizon: int = 7) -> dict:
    con = store.connect()
    result = scoring.digest_scores(con, digest_horizon)
    con.close()
    return result


def topic_scales(digest_horizon: int = 7) -> dict:
    """Шкалы Hot/Recent/Stable и DigestScore по всем темам."""
    con = store.connect()
    result = scoring.topic_scales(con, digest_horizon)
    con.close()
    return result
