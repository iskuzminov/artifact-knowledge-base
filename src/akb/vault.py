"""Инициализация AKB-хранилища.

Создаёт каталоги Vault по назначению, преднастройки Obsidian (.obsidian),
служебный каталог .akb с БД и копией базовой таксономии, затем
инициализирует схему SQLite и загружает таксономию в таблицу topics.
"""
from pathlib import Path
import re
import shutil

from . import config, fonts, store

# workspace.json содержит состояние конкретного хранилища (открытые вкладки),
# поэтому в преднастройки не копируется - Obsidian создаст его сам.
OBSIDIAN_SKIP = {"workspace.json"}


def _copy_presets(src_root: Path, dst_root: Path, skip: set[str]) -> dict:
    """Копирует недостающие файлы преднастроек, не перезаписывая существующие."""
    copied: list[str] = []
    skipped: list[str] = []
    if not src_root.is_dir():
        raise config.VaultError(
            f"Не найдены преднастройки Obsidian: {src_root}. "
            "Переустановите пакет akb или проверьте целостность установки."
        )
    for src in sorted(src_root.rglob("*")):
        rel = src.relative_to(src_root)
        if len(rel.parts) == 1 and rel.name in skip:
            continue
        dst = dst_root / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            skipped.append(rel.as_posix())
        else:
            shutil.copy2(src, dst)
            copied.append(rel.as_posix())
    return {"copied": copied, "skipped": skipped}


BAD_NAME_RX = re.compile(r'[\\/:*?"<>|]')


def resolve_init_target(target: str | Path | None = None, name: str | None = None) -> Path:
    """Вычислить каталог создаваемого хранилища.

    Без name: target — сам каталог хранилища (по умолчанию cwd).
    С name: target — родительский каталог (по умолчанию cwd), в нём
    создаётся подкаталог с указанным именем.
    """
    base = Path(target).expanduser() if target else Path.cwd()
    if name is not None:
        clean = name.strip()
        if not clean or clean in (".", "..") or BAD_NAME_RX.search(clean):
            raise config.VaultError(f"Некорректное имя хранилища: {name!r}")
        base = base / clean
    return base.resolve()


def init_vault(target: str | Path | None = None, name: str | None = None) -> dict:
    """Создать/дополнить хранилище. Возвращает сводку для CLI.

    target — путь хранилища (или родительский каталог при заданном name).
    Операция идемпотентна: существующие файлы не перезаписываются,
    существующая БД и таксономия сохраняются, а схема/темы досинхронизируются.
    """
    vault = resolve_init_target(target, name)
    if vault.exists() and not vault.is_dir():
        raise config.VaultError(f"Целевой путь не является каталогом: {vault}")
    vault.mkdir(parents=True, exist_ok=True)

    created_dirs: list[str] = []
    existing_dirs: list[str] = []
    for dirname in config.VAULT_CONTENT_DIRS:
        path = vault / dirname
        if path.exists():
            existing_dirs.append(dirname)
        else:
            path.mkdir(parents=True, exist_ok=True)
            created_dirs.append(dirname)

    service_dir = vault / config.SERVICE_DIR
    service_existed = service_dir.exists()
    service_dir.mkdir(parents=True, exist_ok=True)

    taxonomy_path = service_dir / config.TAXONOMY_FILENAME
    taxonomy_created = False
    if not taxonomy_path.exists():
        base = config.BASE_TAXONOMY_PATH
        if not base.is_file():
            raise config.VaultError(
                f"Не найден базовый файл таксономии: {base}"
            )
        shutil.copy2(base, taxonomy_path)
        taxonomy_created = True

    obsidian_dir = vault / config.OBSIDIAN_DIR
    obsidian_result = _copy_presets(
        config.OBSIDIAN_PRESETS_DIR, obsidian_dir, OBSIDIAN_SKIP
    )

    db_path = service_dir / config.DB_FILENAME
    db_existed = db_path.exists()

    config.set_vault(vault)
    con = store.connect()
    try:
        store.sync_taxonomy(con)
        topics_count = con.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
    finally:
        con.close()

    fonts_result = fonts.install_missing_fonts()

    return {
        "status": "ok",
        "vault": str(vault),
        "name": vault.name,
        "already_initialized": service_existed and db_existed,
        "created_dirs": created_dirs,
        "existing_dirs": existing_dirs,
        "service_dir": str(service_dir),
        "database": str(db_path),
        "database_created": not db_existed,
        "taxonomy": str(taxonomy_path),
        "taxonomy_created": taxonomy_created,
        "topics_loaded": topics_count,
        "obsidian": str(obsidian_dir),
        "obsidian_files_copied": len(obsidian_result["copied"]),
        "obsidian_files_skipped": len(obsidian_result["skipped"]),
        "fonts": fonts_result,
    }
