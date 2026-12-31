"""MCP-сервер AKB: таксономия, артефакты и темы по скорингу v1.4."""
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import pipeline, scoring, taxonomy

READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)
DESTRUCTIVE = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=True,
    idempotent_hint=False,
    open_world_hint=False,
)
PREPARE = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)
WRITE = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=False,
    idempotent_hint=False,
    open_world_hint=False,
)


def create_server() -> MCPServer:
    server = MCPServer(
        name="akb",
        instructions=(
            "Инструменты Artifact Knowledge Base: получение таксономии, "
            "сохранение артефакта по контракту агента (get_taxonomy -> save_artifact), "
            "чтение и удаление артефактов по ID, темы, упорядоченные по скорингу "
            "интереса. URL извлекает агент инструментом окружения; сервер получает "
            "готовые тип, темы и контент, собирает заметку, обновляет таксономию "
            "и пересчитывает скоринг."
        ),
    )

    @server.tool(
        name="prepare_artifact",
        description=(
            "Вспомогательный контекст для PDF-книги или research-темы: секции "
            "шаблона, кандидаты таксономии и контракт save_artifact. Для URL "
            "используется инструмент извлечения веб-контента окружения агента "
            "(например TinyFish). Ничего не записывает."
        ),
        annotations=PREPARE,
    )
    def prepare_artifact(
        source: str,
        source_type: Literal["pdf", "research"] = "pdf",
        artifact_type: str | None = None,
    ) -> dict:
        return pipeline.prepare_artifact(source, source_type, artifact_type)

    @server.tool(
        name="save_artifact",
        description=(
            "Сохранить артефакт по данным агента: source (URL, путь к PDF или "
            "тема), source_type, artifact_type (article/dev/tool/link/book/research), "
            "topics (тематики с релевантностью), content (title, summary, sections) "
            "и new_topics при необходимости. Создаёт/обновляет заметку, обновляет "
            "таксономию, создаёт сигнал интереса и пересчитывает скоринг."
        ),
        annotations=WRITE,
    )
    def save_artifact(
        source: str,
        artifact_type: str,
        topics: list[dict],
        content: dict,
        source_type: Literal["url", "pdf", "research"] = "url",
        new_topics: list[dict] | None = None,
    ) -> dict:
        if not source or not source.strip():
            raise ValueError("source не может быть пустым")
        if not artifact_type or not artifact_type.strip():
            raise ValueError("artifact_type обязателен")
        if not isinstance(content, dict):
            raise ValueError("content должен быть объектом {title, summary, sections}")
        if not isinstance(topics, list):
            raise ValueError("topics должен быть списком")

        normalized_decisions: list[dict] = []
        for item in topics:
            if not isinstance(item, dict):
                raise ValueError("topics: каждый элемент — объект {topic_id, relevance, evidence}")
            tid = item.get("topic_id")
            if not tid:
                raise ValueError("topics: у элемента не указан topic_id")
            normalized_decisions.append(
                {
                    "topic_id": tid,
                    "relevance": item.get("relevance", 0.8),
                    "evidence": item.get("evidence", ""),
                }
            )

        agent_result = {
            "type": artifact_type.strip(),
            "title": content.get("title"),
            "summary": content.get("summary"),
            "sections": content.get("sections") or {},
            "decisions": normalized_decisions,
            "new_topics": new_topics or [],
        }
        return pipeline.add_artifact(agent_result, source=source, source_type=source_type)

    @server.tool(
        name="get_taxonomy",
        description="Получить таксономию тем AKB (плоский список с parent_id).",
        annotations=READ_ONLY,
    )
    def get_taxonomy() -> dict:
        topics = list(taxonomy.load_taxonomy().values())
        return {
            "topics": [
                {
                    "id": topic.id,
                    "name": topic.name,
                    "parent_id": topic.parent_id,
                    "status": topic.status,
                    "description": topic.description,
                    "aliases": list(topic.aliases or []),
                }
                for topic in topics
            ],
            "count": len(topics),
        }

    @server.tool(
        name="get_artifact",
        description=(
            "Получить артефакт по ID: метаданные, темы с релевантностью, "
            "сигналы интереса, путь к заметке и её Markdown-содержимое."
        ),
        annotations=READ_ONLY,
    )
    def get_artifact(artifact_id: str) -> dict:
        return pipeline.get_artifact(artifact_id)

    @server.tool(
        name="delete_artifact",
        description=(
            "Удалить артефакт по ID вместе с заметкой Vault и производными "
            "данными (темы, история классификации, сигналы интереса)."
        ),
        annotations=DESTRUCTIVE,
    )
    def delete_artifact(artifact_id: str) -> dict:
        return pipeline.delete_artifact(artifact_id)

    @server.tool(
        name="get_topics_by_score",
        description=(
            "Получить темы, упорядоченные по DigestScore модели "
            "adaptive-topic-interest-scoring v1.4. Горизонт: 3, 7 или 30 дней."
        ),
        annotations=READ_ONLY,
    )
    def get_topics_by_score(
        horizon: Literal[3, 7, 30] = 7,
        limit: int | None = None,
        include_zero: bool = False,
    ) -> dict:
        if limit is not None and limit < 1:
            raise ValueError("limit должен быть положительным целым числом")
        scales = pipeline.topic_scales(horizon)
        taxonomy_topics = taxonomy.load_taxonomy()
        rows = []
        for topic_id, values in scales.items():
            score = values["digest"]
            if not include_zero and score <= 0:
                continue
            topic = taxonomy_topics.get(topic_id)
            rows.append(
                {
                    "id": topic_id,
                    "name": topic.name if topic else topic_id,
                    "parent_id": topic.parent_id if topic else None,
                    "status": topic.status if topic else None,
                    "hot": values["hot"],
                    "recent": values["recent"],
                    "stable": values["stable"],
                    "digest_score": score,
                }
            )
        rows.sort(key=lambda item: (-item["digest_score"], item["name"].casefold(), item["id"]))
        if limit is not None:
            rows = rows[:limit]
        for rank, row in enumerate(rows, 1):
            row["rank"] = rank
        return {
            "horizon_days": horizon,
            "weights": dict(scoring.DIGEST_TABLE[horizon]),
            "topics": rows,
        }

    return server


def run_server() -> None:
    create_server().run(transport="stdio")
