"""Создание заметки артефакта в Vault по встроенным шаблонам.

Frontmatter строится по структуре шаблона `<type>.md`, заголовок H1
подставляется, секции заполняются переданным агентом `sections`.
Теги формируются из стабильных id тем (kebab-case) и совместимы с Obsidian.
"""
from pathlib import Path
import re
from datetime import datetime

CATEGORY_BY_TYPE = {
    "book": "Books", "research": "Researches", "article": "Articles",
    "link": "Links", "tool": "Tools", "dev": "Devs", "note": "Notes",
}

# Ключи шаблонного frontmatter, которые мы умеем заполнять.
FIELD_VALUES = {
    "id": lambda a: a.get("id"),
    "type": lambda a: a.get("type"),
    "created": lambda a: _fmt_time(a.get("created")),
    "updated": lambda a: _fmt_time(a.get("updated")),
    "tags": lambda a: a.get("tags"),
    "url": lambda a: a.get("url"),
    "source": lambda a: a.get("url"),
}

PLACEHOLDER = re.compile(r"<[A-Z_\-]+>")


def _fmt_time(value):
    """ISO-время -> 'YYYY-MM-DD HH:MM:SS' (формат заметок)."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(value)


def _safe_name(title: str) -> str:
    name = re.sub(r'[\\/:*?"<>|]+', "-", title).strip()
    return name[:80] or "untitled"


def tags_for(topic_ids: list[str]) -> list[str]:
    """Темы -> иерархические Obsidian-теги по стабильным id тем (DEC-018).

    id тем в kebab-case латиницей - гарантированно валидные Obsidian-теги.
    """
    from .taxonomy import load_taxonomy

    taxonomy = load_taxonomy()
    tags = []
    for tid in topic_ids:
        chain = [tid]
        cur = taxonomy.get(tid)
        while cur and cur.parent_id:
            chain.append(cur.parent_id)
            cur = taxonomy.get(cur.parent_id)
        tag = "/".join(t for t in reversed(chain) if t in taxonomy)
        if tag and tag not in tags:
            tags.append(tag)
    return tags


MAX_SECTION_CHARS = 4000


def template_sections(artifact_type: str) -> list[str]:
    """Секции '## ...' из шаблона типа (для контракта агента)."""
    from . import config

    path = config.TEMPLATES_DIR / f"{artifact_type}.md"
    if not path.exists():
        return []
    body = path.read_text(encoding="utf-8")
    return [m.group(1).strip() for m in re.finditer(r"^##\s+(.+)$", body, flags=re.M)]


def sanitize_sections(sections: dict | None) -> dict:
    """Валидация контента агента: только строки, без frontmatter, с лимитом."""
    out: dict[str, str] = {}
    for key, value in (sections or {}).items():
        if not isinstance(value, str):
            continue
        value = re.sub(r"^---\s*$", "", value, flags=re.M).strip()
        if value:
            out[str(key).strip()] = value[:MAX_SECTION_CHARS]
    return out


def _split_template(text: str) -> tuple[list[tuple[str, str]] | None, str]:
    """Возвращает (frontmatter-поля шаблона, тело без frontmatter и H1-заглушки)."""
    fm: list[tuple[str, str]] | None = None
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            fm_block = text[3:end].strip("\n")
            fm = []
            for line in fm_block.splitlines():
                m = re.match(r"^([A-Za-z_\-]+):\s*(.*)$", line)
                if m:
                    fm.append((m.group(1), m.group(2).strip()))
            text = text[end + 4 :]
    text = text.lstrip("\n")
    text = re.sub(r"^# .*$", "# {title}", text, count=1, flags=re.M)
    return fm, text


def _fill_sections(body: str, artifact: dict) -> str:
    """Заполняет пустые секции '## ...' содержанием артефакта."""
    lines = body.splitlines()
    out: list[str] = []
    for i, line in enumerate(lines):
        out.append(line)
        m = re.match(r"^## (.+)$", line.strip())
        if not m:
            continue
        sections = artifact.get("sections") or {}
        content = sections.get(m.group(1).strip())
        if not content:
            continue
        # пропускаем пустые строки до следующего заголовка/конца
        j = i + 1
        while j < len(lines) and lines[j].strip() == "":
            j += 1
        if j >= len(lines) or lines[j].startswith("#"):
            out.append("")
            out.append(content)
        # секция с текстом после заголовка не перезаписывается
    return "\n".join(out)


def render_note(artifact: dict, template: Path | None = None) -> str:
    title = artifact["title"]
    body = f"# {title}\n"
    fm_lines: list[str] = []
    if template and template.exists():
        fm_fields, tpl_body = _split_template(template.read_text(encoding="utf-8"))
        if tpl_body.strip():
            body = tpl_body.replace("# {title}", f"# {title}", 1)
        summary = (artifact.get("summary") or "").strip()
        if summary:
            # описание идёт текстом сразу после H1 (без секции "Описание")
            body = re.sub(
                r"^(# .*)$", r"\1\n\n" + summary.replace("\\", "\\\\"),
                body, count=1, flags=re.M,
            )
        body = _fill_sections(body, artifact)
        if fm_fields:
            fm_lines = _frontmatter_from_template(fm_fields, artifact)
            if not any(k == "tags" for k, _ in fm_fields):
                # tags обязателен (DEC-018), даже если его нет в шаблоне
                fm_lines += _frontmatter_from_template([("tags", "")], artifact)
    if not fm_lines:
        fm_lines = _frontmatter_minimal(artifact)
    return "---\n" + "\n".join(fm_lines) + "\n---\n\n" + body


def _frontmatter_from_template(fields: list[tuple[str, str]], artifact: dict) -> list[str]:
    """Frontmatter по структуре шаблона: известные поля заполняются,
    неизвестные заполнители удаляются."""
    lines: list[str] = []
    for key, default in fields:
        getter = FIELD_VALUES.get(key)
        value = getter(artifact) if getter else None
        if value is None or value == "":
            # неизвестное поле с заглушкой - удаляем, с конкретным значением - сохраняем
            if getter is None and default and not PLACEHOLDER.search(default):
                lines.append(f"{key}: {default}")
            continue
        if isinstance(value, list):
            lines.append(f"{key}:")
            lines += [f"  - {item}" for item in value]
        else:
            lines.append(f"{key}: {value}")
    return lines


def _frontmatter_minimal(artifact: dict) -> list[str]:
    return _frontmatter_from_template(
        [(k, "") for k in ["id", "type", "created", "updated", "tags", "url"]],
        artifact,
    )


def find_note(artifact: dict, vault_root: Path) -> Path | None:
    """Путь заметки артефакта: сначала ожидаемое место, затем поиск по id."""
    category = CATEGORY_BY_TYPE.get(artifact["type"], "Notes")
    directory = vault_root / category
    if artifact["type"] in ("book", "research"):
        directory = directory / _safe_name(artifact["title"])
    candidate = directory / f"{_safe_name(artifact['title'])}.md"
    if candidate.exists():
        return candidate
    marker = f"id: {artifact['id']}"
    for path in vault_root.rglob("*.md"):
        try:
            if marker in path.read_text(encoding="utf-8", errors="ignore")[:800]:
                return path
        except OSError:
            continue
    return None


def write_note(artifact: dict, vault_root: Path) -> Path:
    from . import config

    category = CATEGORY_BY_TYPE.get(artifact["type"], "Notes")
    directory = vault_root / category
    if artifact["type"] in ("book", "research"):
        directory = directory / _safe_name(artifact["title"])
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{_safe_name(artifact['title'])}.md"
    template = config.TEMPLATES_DIR / f"{artifact['type']}.md"
    path.write_text(render_note(artifact, template), encoding="utf-8")
    return path
