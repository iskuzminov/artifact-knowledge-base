"""Работа с таксономией: загрузка, валидация и добавление тем."""
from functools import lru_cache
from pathlib import Path
import re

import yaml

from . import config


class Topic:
    def __init__(self, d):
        self.id = d["id"]
        self.name = d["name"]
        self.parent_id = d.get("parent_id")
        self.status = d.get("status", "active")
        self.description = d.get("description", "")
        self.aliases = d.get("aliases", [])


@lru_cache(maxsize=8)
def _load_taxonomy_file(path: str) -> dict:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    topics = [Topic(t) for t in data["topics"]]
    return {t.id: t for t in topics}


def load_taxonomy() -> dict:
    path = config.TAXONOMY_PATH
    if not path.is_file():
        raise config.VaultError(
            f"Не найден файл таксономии хранилища: {path}. Выполните: akb init"
        )
    return _load_taxonomy_file(str(path))


def ancestors(topic_id: str):
    chain = []
    cur = load_taxonomy().get(topic_id)
    while cur and cur.parent_id:
        chain.append(cur.parent_id)
        cur = load_taxonomy().get(cur.parent_id)
    return list(reversed(chain))


def _matches(term: str, text: str) -> int:
    rx = re.compile(r"(?<![\w-])" + re.escape(term.lower()) + r"(?![\w-])")
    return len(rx.findall(text.lower()))


def taxonomy_candidates(content: dict) -> list[str]:
    """Детерминированные кандидаты: темы, чьи имена/aliases упомянуты в тексте.

    Возвращает [{topic_id, mentions}]; предки упомянутых тем добавляются
    как кандидаты (иерархическая релевантность).
    """
    taxonomy = load_taxonomy()
    text = ((content.get("title") or "") + "\n" + (content.get("text") or ""))[:20000]
    direct = []
    for t in taxonomy.values():
        if t.status not in ("active", "candidate"):
            continue
        n = sum(_matches(a, text) for a in [t.name, *t.aliases])
        if n:
            direct.append({"topic_id": t.id, "mentions": n})
    direct.sort(key=lambda x: -x["mentions"])
    ids = [d["topic_id"] for d in direct]
    for tid in list(ids):
        for anc in ancestors(tid):
            if anc not in ids:
                ids.append(anc)
    return ids[:15]

SLUG_RX = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def validate_new_topic(slug, name, parent_id=None):
    """Валидация новой темы. parent_id невалиден -> None (корневая candidate)."""
    errors = []
    if not slug or not SLUG_RX.match(slug):
        errors.append(f"invalid slug: {slug!r}")
    if not _norm(name):
        errors.append("empty name")
    tax = load_taxonomy()
    if slug in tax:
        errors.append(f"duplicate id: {slug}")
    if parent_id and parent_id not in tax:
        parent_id = None  # правило: невалидный родитель -> корневая candidate
    if _norm(name):
        for t in tax.values():
            if _norm(name) in (_norm(t.name), *[_norm(a) for a in t.aliases]):
                errors.append(f"name duplicates existing topic {t.id}")
                break
    return errors, parent_id


def resolve_parent_ref(ref):
    """Родитель по id, имени или алиасу существующей темы (иначе None)."""
    if not ref:
        return None
    tax = load_taxonomy()
    if ref in tax:
        return ref
    for t in tax.values():
        if _norm(ref) in (_norm(t.name), *[_norm(a) for a in t.aliases]):
            return t.id
    return None


def add_topic(slug, name, parent_id=None, description="", aliases=None) -> dict:
    """Создаёт candidate-тему: YAML (источник истины) + сброс кеша.

    SQLite обновляется отдельно через store.sync_taxonomy.
    Возвращает {id, created, errors?, existing?}.
    """
    errors, parent_id = validate_new_topic(slug, name, parent_id)
    if errors:
        return {"id": slug, "created": False, "errors": errors}
    clean_aliases = [str(a).strip() for a in (aliases or []) if str(a).strip()]
    block = yaml.safe_dump(
        {
            "id": slug,
            "name": name.strip(),
            "parent_id": parent_id,
            "status": "candidate",
            "description": (description or "").strip(),
            "aliases": clean_aliases,
        },
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )
    lines = block.strip("\n").splitlines()
    indented = "- " + lines[0] + "\n" + "\n".join(
        ("  " + ln if ln.strip() else ln) for ln in lines[1:]
    )
    path = config.TAXONOMY_PATH
    text = path.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text + indented + "\n", encoding="utf-8")
    _load_taxonomy_file.cache_clear()
    return {"id": slug, "created": True}


def set_status(topic_id: str, status: str) -> dict:
    """Меняет статус темы в YAML (источник истины) и сбрасывает кеш.

    SQLite обновляется отдельно через store.sync_taxonomy.
    """
    if status not in ("candidate", "active"):
        return {"topic_id": topic_id, "changed": False, "error": f"bad status: {status}"}
    if topic_id not in load_taxonomy():
        return {"topic_id": topic_id, "changed": False, "error": "topic not found"}
    path = config.TAXONOMY_PATH
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith("- id:") and ln.strip() == f"- id: {topic_id}":
            start = i
            break
    if start is None:
        return {"topic_id": topic_id, "changed": False, "error": "topic not found"}
    changed = False
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("- id:"):  # следующий блок темы
            break
        stripped = lines[j].strip()
        if stripped.startswith("status:"):
            new = f"status: {status}\n"
            indent = lines[j][: len(lines[j]) - len(lines[j].lstrip())]
            if lines[j] != indent + new:
                lines[j] = indent + new
                changed = True
            break
    if changed:
        path.write_text("".join(lines), encoding="utf-8")
        _load_taxonomy_file.cache_clear()
    return {"topic_id": topic_id, "changed": changed, "status": status}
