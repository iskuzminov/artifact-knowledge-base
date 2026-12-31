"""Скоринг по модели adaptive-topic-interest-scoring v1.4.

Raw(t,H) = sum(importance * relevance * 2^(-age/H)) по прямым назначениям.
Предки получают агрегат с дедупликацией по (signal, ancestor): один сигнал
учитывается в предке один раз (max вклада по путям), чтобы артефакт,
назначенный и предку, и потомку, не удваивал вклад.
"""
from datetime import datetime, timezone


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def signal_contributions(con, now: datetime, horizons: list[int]) -> list[dict]:
    """Вклад одного сигнала: [{sig_id, occurred_at, contributions: {topic_id: raw}}]
    по каждому горизонту (только прямые назначения)."""
    rows = con.execute(
        """SELECT s.id, s.occurred_at, at.topic_id, at.relevance
           FROM interest_signals s JOIN artifact_topics at ON at.artifact_id = s.artifact_id"""
    ).fetchall()
    signals: dict[str, dict] = {}
    for sig_id, occurred, topic_id, relevance in rows:
        sig = signals.setdefault(sig_id, {"occurred_at": occurred, "topics": {}})
        sig["topics"][topic_id] = relevance
    out = []
    for sig_id, sig in signals.items():
        age_days = max(0.0, (now - _parse(sig["occurred_at"])).total_seconds() / 86400)
        contribs = {}
        for h in horizons:
            contribs[h] = {tid: rel * 2 ** (-age_days / h) for tid, rel in sig["topics"].items()}
        out.append({"sig_id": sig_id, "occurred_at": sig["occurred_at"], "contributions": contribs})
    return out


def direct_scores(con, now: datetime, horizons: list[int]) -> dict:
    """Прямые Raw-оценки тем по каждому горизонту (сумма по сигналам)."""
    out = {h: {} for h in horizons}
    for sig in signal_contributions(con, now, horizons):
        for h in horizons:
            for tid, raw in sig["contributions"][h].items():
                out[h][tid] = out[h].get(tid, 0.0) + raw
    return out


def aggregate(direct: dict, horizons: list[int]) -> dict:
    """Предки получают сумму прямых оценок потомков; прямые оценки
    сохраняются как есть. Используется только для простых просмотров;
    digest_scores применяет дедупликацию по сигналам."""
    from .taxonomy import ancestors

    out = {}
    for h in horizons:
        merged = dict(direct[h])
        for topic_id, score in direct[h].items():
            for anc in ancestors(topic_id):
                merged[anc] = merged.get(anc, 0.0) + score
        out[h] = merged
    return out


def aggregate_dedup(con, now: datetime, horizons: list[int]) -> dict:
    """Агрегация на предков с дедупликацией v1.4: для каждого сигнала
    предок получает max вклада по путям, затем сумма по сигналам."""
    from .taxonomy import ancestors

    out = {h: {} for h in horizons}
    for sig in signal_contributions(con, now, horizons):
        # темы сигнала, включая всех предков (для поиска max)
        chains = {tid: [tid, *ancestors(tid)] for tid in sig["contributions"][horizons[0]]}
        for h in horizons:
            contribs = sig["contributions"][h]
            anc_max: dict[str, float] = {}
            for tid, raw in contribs.items():
                for anc in chains[tid]:
                    if raw > anc_max.get(anc, 0.0):
                        anc_max[anc] = raw
            for anc, raw in anc_max.items():
                out[h][anc] = out[h].get(anc, 0.0) + raw
    return out


def normalize(scores: dict) -> dict:
    m = max(scores.values(), default=0.0)
    if m <= 0:
        return {k: 0.0 for k in scores}
    return {k: v / m for k, v in scores.items()}


def consistency(con, weeks: int = 13) -> dict:
    """Доля последних N недель, в которых были сигналы интереса.
    Тема и её предки получают активность недели сигнала."""
    from .taxonomy import ancestors

    rows = con.execute(
        """SELECT s.occurred_at, at.topic_id FROM interest_signals s
           JOIN artifact_topics at ON at.artifact_id = s.artifact_id"""
    ).fetchall()
    now = datetime.now(timezone.utc)
    weeks_active: dict[str, set] = {}
    for occurred, topic_id in rows:
        age_weeks = int((now - _parse(occurred)).total_seconds() // (7 * 86400))
        if age_weeks >= weeks:
            continue
        for tid in [topic_id, *ancestors(topic_id)]:
            weeks_active.setdefault(tid, set()).add(age_weeks)
    return {tid: len(w) / weeks for tid, w in weeks_active.items()}


DIGEST_TABLE = {
    # Горизонты шкал фиксированы (v1.4): Hot H=3, Recent H=14, Long H=60.
    # От горизонта дайджеста зависят только коэффициенты смешивания.
    3: {"alpha": 0.70, "beta": 0.20, "gamma": 0.10},
    7: {"alpha": 0.30, "beta": 0.50, "gamma": 0.20},
    30: {"alpha": 0.10, "beta": 0.25, "gamma": 0.65},
}
HOT_H, RECENT_H, LONG_H = 3, 14, 60


def topic_scales(con, digest_horizon: int = 7) -> dict:
    """Шкалы интереса по темам: {topic_id: {hot, recent, stable, digest}}.

    Hot/Recent/Long нормируются на максимум, Stable = 0.55*NormalizedLong
    + 0.45*Consistency, DigestScore = alpha*Hot + beta*Recent + gamma*Stable."""
    from .taxonomy import load_taxonomy

    p = DIGEST_TABLE[digest_horizon]
    horizons = [HOT_H, RECENT_H, LONG_H]
    now = datetime.now(timezone.utc)
    agg = aggregate_dedup(con, now, horizons)
    hot = normalize(agg[HOT_H])
    recent = normalize(agg[RECENT_H])
    long_norm = normalize(agg[LONG_H])
    cons = consistency(con)
    result = {}
    for tid in load_taxonomy():
        h = hot.get(tid, 0.0)
        r = recent.get(tid, 0.0)
        stable = 0.55 * long_norm.get(tid, 0.0) + 0.45 * cons.get(tid, 0.0)
        result[tid] = {
            "hot": round(h, 4),
            "recent": round(r, 4),
            "stable": round(stable, 4),
            "digest": round(p["alpha"] * h + p["beta"] * r + p["gamma"] * stable, 4),
        }
    return result


def digest_scores(con, digest_horizon: int = 7) -> dict:
    """DigestScore = alpha*Hot + beta*Recent + gamma*Stable,
    Stable = 0.55*NormalizedLong + 0.45*Consistency (v1.4)."""
    return {tid: s["digest"] for tid, s in topic_scales(con, digest_horizon).items()}
