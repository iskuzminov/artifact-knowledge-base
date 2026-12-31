"""Классификация: валидация решений агента, отбор, сохранение и сигналы
интереса.

Решения о тематиках и весах формирует агент; AKB валидирует их, применяет
порог/лимит тем и сохраняет результат.
"""
from datetime import datetime, timezone

from . import store
from .ids import new_id

RELEVANCE_THRESHOLD = 0.60
MAX_TOPICS = 5


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_decisions(decisions: list[dict]) -> list[dict]:
    from .taxonomy import load_taxonomy

    taxonomy = load_taxonomy()
    valid = []
    for d in decisions:
        tid = d.get("topic_id")
        rel = d.get("relevance")
        if tid not in taxonomy:
            continue
        try:
            rel = float(rel)
        except (TypeError, ValueError):
            continue
        if not 0.0 <= rel <= 1.0:
            continue
        valid.append({"topic_id": tid, "relevance": rel, "evidence": d.get("evidence", "")})
    return valid


def select_topics(decisions: list[dict]) -> tuple[list[dict], list[dict]]:
    """Порог 0.60, максимум 5 прямых тем, устранение избыточности:
    если выбраны предок и потомок - остаётся более конкретная тема."""
    from .taxonomy import ancestors, load_taxonomy

    ok = [d for d in validate_decisions(decisions) if d["relevance"] >= RELEVANCE_THRESHOLD]
    ok.sort(key=lambda d: -d["relevance"])
    ok = ok[:MAX_TOPICS]
    taxonomy = load_taxonomy()
    chosen, dropped = [], []
    for d in ok:  # от самых релевантных к менее
        anc_set = set(ancestors(d["topic_id"]))
        # отбрасываем, только если одна тема - предок другой
        if any(
            c["topic_id"] in anc_set or d["topic_id"] in set(ancestors(c["topic_id"]))
            for c in chosen
        ):
            dropped.append(d)
            continue
        chosen.append(d)
    for d in dropped:
        # предок сохраняется с пониженной релевантностью, если сам был выбран
        if d["topic_id"] in {c["topic_id"] for c in chosen}:
            continue
    return chosen, dropped


def apply_classification(con, artifact_id: str, decisions: list[dict]) -> dict:
    """Сохраняет классификацию, пишет историю и создаёт сигнал."""
    chosen, _dropped = select_topics(decisions)
    previous = {
        r[0]: r[1]
        for r in con.execute("SELECT topic_id, relevance FROM artifact_topics WHERE artifact_id=?", (artifact_id,))
    }
    now = _now()
    con.execute("DELETE FROM artifact_topics WHERE artifact_id=?", (artifact_id,))
    for d in chosen:
        action = "kept" if d["topic_id"] in previous else "added"
        if d["topic_id"] in previous and abs(previous[d["topic_id"]] - d["relevance"]) < 0.05:
            action = "unchanged"
        con.execute(
            "INSERT OR REPLACE INTO artifact_topics VALUES (?,?,?,?,?,?)",
            (artifact_id, d["topic_id"], d["relevance"], "agent", "proposed", now),
        )
        if action != "unchanged":
            con.execute(
                "INSERT INTO classification_history (artifact_id, topic_id, relevance, action, changed_at) VALUES (?,?,?,?,?)",
                (artifact_id, d["topic_id"], d["relevance"], action, now),
            )
    con.commit()
    has_signal = con.execute("SELECT 1 FROM interest_signals WHERE artifact_id=?", (artifact_id,)).fetchone()
    if not has_signal:
        kind = "created"
    elif any(d["topic_id"] not in previous or abs(previous.get(d["topic_id"], 0) - d["relevance"]) >= 0.05 for d in chosen):
        kind = "meaningful_update"
    else:
        kind = None
    if kind:
        con.execute(
            "INSERT OR REPLACE INTO interest_signals VALUES (?,?,?,?)",
            (new_id(), artifact_id, kind, now),
        )
        con.commit()
    return {"assigned": chosen, "signal": kind}
