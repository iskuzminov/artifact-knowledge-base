"""Конфигурация AKB: активное хранилище и встроенные ресурсы.

Хранилище задаётся явно (--vault PATH) либо ищется по каталогу .akb
в текущем каталоге и выше. Пути к данным всегда берутся из активного vault.
"""
from pathlib import Path

SERVICE_DIR = ".akb"
DB_FILENAME = "akb.sqlite3"
TAXONOMY_FILENAME = "taxonomy.yaml"
OBSIDIAN_DIR = ".obsidian"

# Каталоги Vault по назначению артефактов (docs/architecture/storage.md).
VAULT_CONTENT_DIRS = (
    "Books",
    "Researches",
    "Articles",
    "Links",
    "Tools",
    "Devs",
    "Notes",
)

PACKAGE_DIR = Path(__file__).resolve().parent

# Все ресурсы первичной инициализации зашиты в пакет: src/akb/resources.
# Внешние каталоги репозитория (config/, templates/, Vault/.obsidian) не нужны.
RESOURCES_DIR = PACKAGE_DIR / "resources"
BASE_TAXONOMY_PATH = RESOURCES_DIR / TAXONOMY_FILENAME
TEMPLATES_DIR = RESOURCES_DIR / "templates"
OBSIDIAN_PRESETS_DIR = RESOURCES_DIR / "obsidian"
FONTS_DIR = RESOURCES_DIR / "fonts"

# Сколько первых страниц PDF читать как контекст для book
PDF_MAX_PAGES = 10


class VaultError(RuntimeError):
    """Хранилище не найдено или не инициализировано."""


_active_vault: Path | None = None


def set_vault(path: str | Path) -> Path:
    """Зафиксировать активное хранилище для текущего процесса."""
    global _active_vault
    _active_vault = Path(path).expanduser().resolve()
    return _active_vault


def active_vault() -> Path | None:
    return _active_vault


def discover_vault(start: str | Path | None = None) -> Path | None:
    """Найти хранилище: каталог с .akb в start (cwd) или выше."""
    cur = Path(start or Path.cwd()).expanduser()
    if not cur.exists():
        return None
    cur = cur.resolve()
    if cur.is_file():
        cur = cur.parent
    for p in [cur, *cur.parents]:
        if (p / SERVICE_DIR).is_dir():
            return p
    return None


def resolve_vault(explicit: str | Path | None = None, start: str | Path | None = None) -> Path:
    """Определить путь к хранилищу: явный параметр -> поиск -> ошибка."""
    if explicit is not None:
        p = Path(explicit).expanduser()
        if not p.exists():
            raise VaultError(f"Хранилище не найдено: каталог {p} не существует")
        if p.is_file():
            raise VaultError(f"Хранилище должно быть каталогом, а не файлом: {p}")
        p = p.resolve()
        if p.name == SERVICE_DIR:
            p = p.parent
        if not (p / SERVICE_DIR).is_dir():
            raise VaultError(
                f"Каталог не является AKB-хранилищем (нет {SERVICE_DIR}/): {p}. "
                f'Выполните: akb init "{p}"'
            )
        return p
    found = discover_vault(start)
    if found is None:
        raise VaultError(
            f"AKB-хранилище не найдено: нет каталога {SERVICE_DIR} в текущем каталоге или выше. "
            "Укажите путь через --vault PATH или создайте хранилище: akb init PATH"
        )
    return found


def require_vault() -> Path:
    if _active_vault is not None:
        return _active_vault
    return resolve_vault()


# Ленивые пути активного хранилища: вычисляются при первом обращении,
# поэтому import akb не требует уже существующего хранилища (важно для init).
def __getattr__(name: str):
    if name in ("VAULT_DIR", "ROOT"):
        return require_vault()
    if name == "DB_PATH":
        return require_vault() / SERVICE_DIR / DB_FILENAME
    if name == "TAXONOMY_PATH":
        return require_vault() / SERVICE_DIR / TAXONOMY_FILENAME
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
