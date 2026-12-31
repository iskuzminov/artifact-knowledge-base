"""Просмотр таксономии, артефактов и DigestScore в Textual TUI.

Добавление и изменение артефактов выполняется агентом через MCP-сервер.
"""
from textual.app import App, ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import DataTable, Footer, Header, TabbedContent, TabPane, Tree

from . import pipeline, store


class ErrorScreen(ModalScreen):
    """Показ ошибки."""

    BINDINGS = [("escape", "dismiss", "Закрыть")]

    def __init__(self, text: str):
        super().__init__()
        self._text = text

    def compose(self) -> ComposeResult:
        yield Vertical(
            Header(),
            DataTable(id="error-text"),
            Footer(),
        )

    def on_mount(self) -> None:
        table = self.query_one("#error-text", DataTable)
        table.add_columns("Ошибка")
        table.add_row(self._text)


class AkbApp(App):
    TITLE = "Artifact Knowledge Base"
    BINDINGS = [
        ("r", "refresh", "Обновить"),
        ("t", "taxonomy", "Таксономия"),
        ("a", "artifacts", "Артефакты"),
        ("q", "quit", "Выход"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs"):
            with TabPane("Темы и скор", id="tab-topics"):
                yield DataTable(id="topics-table")
            with TabPane("Таксономия", id="tab-taxonomy"):
                yield Tree("Темы", id="taxonomy-tree")
            with TabPane("Артефакты", id="tab-artifacts"):
                yield DataTable(id="artifacts-table")
        yield Footer()

    def on_mount(self) -> None:
        topics = self.query_one("#topics-table", DataTable)
        topics.add_columns("Тема", "DigestScore", "Hot", "Recent", "Stable")
        artifacts = self.query_one("#artifacts-table", DataTable)
        artifacts.add_columns("ID", "Тип", "Заголовок", "URL", "Создан")
        self.action_refresh()

    def action_refresh(self) -> None:
        self._load_all()

    def action_taxonomy(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-taxonomy"
        tree = self.query_one("#taxonomy-tree", Tree)
        if tree.cursor_node is None and tree.root.children:
            tree.move_cursor(tree.root.children[0])
        tree.focus()

    def action_artifacts(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-artifacts"

    def _load_all(self) -> None:
        try:
            from .taxonomy import load_taxonomy

            scales = pipeline.topic_scales()
            taxonomy = load_taxonomy()
            con = store.connect()
            rows = con.execute(
                "SELECT id, type, title, url, created FROM artifacts ORDER BY created DESC LIMIT 200"
            ).fetchall()
            con.close()
        except Exception as exc:
            self.push_screen(ErrorScreen(str(exc)))
            return
        self._render_scales(scales, taxonomy)
        self._render_taxonomy(taxonomy)
        self._render_artifacts(rows)

    def _render_scales(self, scales: dict, taxonomy: dict) -> None:
        table = self.query_one("#topics-table", DataTable)
        table.clear(columns=False)
        for topic_id, values in sorted(scales.items(), key=lambda item: -item[1].get("digest", 0)):
            topic = taxonomy.get(topic_id)
            if not topic:
                continue
            table.add_row(
                topic.name,
                f"{values.get('digest', 0):.4f}",
                f"{values.get('hot', 0):.4f}",
                f"{values.get('recent', 0):.4f}",
                f"{values.get('stable', 0):.4f}",
            )

    def _render_taxonomy(self, taxonomy: dict) -> None:
        tree = self.query_one("#taxonomy-tree", Tree)
        tree.clear()
        tree.show_root = False
        nodes = {}
        children = {}
        for topic in taxonomy.values():
            children.setdefault(topic.parent_id, []).append(topic)
        con = store.connect()
        counts = {
            row[0]: row[1]
            for row in con.execute("SELECT topic_id, COUNT(*) FROM artifact_topics GROUP BY topic_id")
        }
        con.close()

        def add_nodes(parent_id, parent_node) -> None:
            for topic in sorted(children.get(parent_id, []), key=lambda item: item.name.lower()):
                count = counts.get(topic.id, 0)
                label = f"{topic.name} ({count})" if count else topic.name
                node = parent_node.add(label, data=topic.id, expand=True)
                nodes[topic.id] = node
                add_nodes(topic.id, node)

        add_nodes(None, tree.root)
        for node in tree.root.children:
            node.expand()

    def _render_artifacts(self, rows) -> None:
        table = self.query_one("#artifacts-table", DataTable)
        table.clear(columns=True)
        table.add_columns("ID", "Тип", "Заголовок", "URL", "Создан")
        for row in rows:
            table.add_row(*[str(cell) if cell else "" for cell in row])


def run_tui() -> None:
    AkbApp().run()
