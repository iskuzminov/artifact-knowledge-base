"""SQLite-хранилище: схема и операции с артефактами."""
import sqlite3
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS artifacts (
  id TEXT PRIMARY KEY, type TEXT, title TEXT, url TEXT UNIQUE,
  created TEXT, updated TEXT, content_hash TEXT
);
CREATE TABLE IF NOT EXISTS artifact_topics (
  artifact_id TEXT, topic_id TEXT, relevance REAL,
  method TEXT, review_status TEXT, assigned_at TEXT,
  PRIMARY KEY (artifact_id, topic_id)
);
CREATE TABLE IF NOT EXISTS classification_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, artifact_id TEXT, topic_id TEXT,
  relevance REAL, action TEXT, changed_at TEXT
);
CREATE TABLE IF NOT EXISTS interest_signals (
  id TEXT PRIMARY KEY, artifact_id TEXT, kind TEXT, occurred_at TEXT
);
CREATE TABLE IF NOT EXISTS topics (
  id TEXT PRIMARY KEY, name TEXT, parent_id TEXT, status TEXT
);
"""


def connect() -> sqlite3.Connection:
    db_path = Path(config.DB_PATH)
    if not db_path.parent.is_dir():
        raise config.VaultError(
            f"Хранилище не инициализировано: нет каталога {db_path.parent}. "
            "Выполните: akb init"
        )
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def sync_taxonomy(con):
    from .taxonomy import load_taxonomy

    for t in load_taxonomy().values():
        con.execute(
            "INSERT OR REPLACE INTO topics VALUES (?,?,?,?)",
            (t.id, t.name, t.parent_id, t.status),
        )
    con.commit()


def upsert_artifact(con, a: dict):
    con.execute(
        "INSERT OR REPLACE INTO artifacts VALUES (?,?,?,?,?,?,?)",
        (a["id"], a["type"], a["title"], a["url"], a["created"], a["updated"], a.get("content_hash")),
    )
    con.commit()


def artifact_by_url(con, url: str):
    row = con.execute("SELECT id FROM artifacts WHERE url=?", (url,)).fetchone()
    return row[0] if row else None


def artifact_created(con, artifact_id: str):
    row = con.execute("SELECT created FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
    return row[0] if row else None


def related_artifacts(con, artifact_id: str, limit: int = 10) -> list[dict]:
    """Артефакты, связанные по общим темам (вес = сумма min релевантностей)."""
    rows = con.execute(
        '''SELECT t.artifact_id,
                  GROUP_CONCAT(t.topic_id || ':' || t.relevance) AS shared
             FROM artifact_topics t
            WHERE t.topic_id IN (SELECT topic_id FROM artifact_topics WHERE artifact_id=?)
              AND t.artifact_id != ?
            GROUP BY t.artifact_id''',
        (artifact_id, artifact_id),
    ).fetchall()
    result = []
    for other_id, shared in rows:
        topics = []
        weight = 0.0
        for pair in shared.split(","):
            tid, rel = pair.rsplit(":", 1)
            topics.append({"topic_id": tid, "relevance": float(rel)})
            weight += float(rel)
        result.append({"artifact_id": other_id, "topics": topics, "weight": round(weight, 4)})
    result.sort(key=lambda r: (-r["weight"], r["artifact_id"]))
    return result[:limit]
def topic_artifact_count(con, topic_id: str) -> int:
    """Сколько артефактов сейчас привязано к теме (для автактивации)."""
    row = con.execute(
        """
        WITH RECURSIVE subtree(id) AS (
            SELECT ?
            UNION
            SELECT t.id FROM topics t JOIN subtree s ON t.parent_id = s.id
        )
        SELECT COUNT(DISTINCT a.artifact_id)
        FROM artifact_topics a JOIN subtree s ON a.topic_id = s.id
        """,
        (topic_id,),
    ).fetchone()
    return row[0]


AUTO_ACTIVATE_MIN_ARTIFACTS = 3


def artifact_row(con, artifact_id: str):
    row = con.execute("SELECT type, title FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
    return {"type": row[0], "title": row[1]} if row else None


def delete_artifact(con, artifact_id: str) -> bool:
    """Удаляет артефакт и все его производные (UC-02). Темы не затрагиваются."""
    row = con.execute("SELECT 1 FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
    if not row:
        return False
    for table in ("artifact_topics", "classification_history", "interest_signals"):
        con.execute(f"DELETE FROM {table} WHERE artifact_id=?", (artifact_id,))
    con.execute("DELETE FROM artifacts WHERE id=?", (artifact_id,))
    con.commit()
    return True
