"""Установка и проверка агентского бандла AKB в каталог OpenCode.

Бандл автономен: скрипт не импортирует пакет akb.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

BUNDLE_DIR = Path(__file__).resolve().parent
STATE_FILE = ".akb-bundle.json"


def load_manifest() -> dict:
    manifest_path = BUNDLE_DIR / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Не найден манифест бандла: {manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data.get("version") or not data.get("assets"):
        raise ValueError("Некорректный манифест бандла AKB")
    return data


def _asset_paths(manifest: dict) -> list[str]:
    assets = manifest.get("assets") or {}
    paths: list[str] = []
    for group in ("agents", "skills", "commands"):
        for item in assets.get(group, []):
            paths.append(str(item).replace("\\", "/"))
    return paths


def _merge_config(target: Path, manifest: dict) -> str:
    config_rel = manifest.get("config")
    if not config_rel:
        return "not_configured"
    template_path = BUNDLE_DIR / config_rel
    if not template_path.is_file():
        return "template_missing"
    config_path = target / "opencode.json"
    if not config_path.exists():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(template_path, config_path)
        return "created"
    try:
        current = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "unchanged_invalid_json"
    if not isinstance(current, dict):
        return "unchanged_invalid_json"
    template = json.loads(template_path.read_text(encoding="utf-8"))
    akb_server = template.get("mcp", {}).get("servers", {}).get("akb")
    if not akb_server:
        return "template_invalid"
    mcp = current.setdefault("mcp", {})
    if not isinstance(mcp, dict):
        return "unchanged_invalid_json"
    servers = mcp.setdefault("servers", {})
    if not isinstance(servers, dict):
        return "unchanged_invalid_json"
    if "akb" in servers:
        return "already_configured"
    servers["akb"] = akb_server
    config_path.write_text(
        json.dumps(current, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return "merged"


def install_bundle(
    target: str | Path = ".opencode",
    *,
    overwrite: bool = True,
    write_config: bool = True,
) -> dict:
    manifest = load_manifest()
    target_dir = Path(target).expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    skipped: list[str] = []
    for rel in _asset_paths(manifest):
        source = BUNDLE_DIR / rel
        if not source.is_file():
            raise FileNotFoundError(f"В бандле отсутствует файл: {rel}")
        destination = target_dir / rel
        if destination.exists() and not overwrite:
            skipped.append(rel)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        copied.append(rel)

    config_status = _merge_config(target_dir, manifest) if write_config else "skipped"
    state = {
        "name": manifest["name"],
        "version": manifest["version"],
        "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "files": _asset_paths(manifest),
    }
    (target_dir / STATE_FILE).write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "target": str(target_dir),
        "name": manifest["name"],
        "version": manifest["version"],
        "copied": copied,
        "skipped": skipped,
        "config": config_status,
    }


def bundle_status(target: str | Path = ".opencode") -> dict:
    manifest = load_manifest()
    target_dir = Path(target).expanduser().resolve()
    state_path = target_dir / STATE_FILE
    files = _asset_paths(manifest)
    missing = [rel for rel in files if not (target_dir / rel).is_file()]
    if not state_path.is_file():
        return {
            "target": str(target_dir),
            "installed": False,
            "installed_version": None,
            "bundle_version": manifest["version"],
            "up_to_date": False,
            "missing": missing,
            "files": files,
        }
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    installed_version = state.get("version")
    return {
        "target": str(target_dir),
        "installed": True,
        "installed_version": installed_version,
        "bundle_version": manifest["version"],
        "up_to_date": installed_version == manifest["version"] and not missing,
        "missing": missing,
        "files": files,
        "config_exists": (target_dir / "opencode.json").is_file(),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Установка агентского бандла AKB в OpenCode")
    parser.add_argument(
        "action", nargs="?", choices=["install", "status"], default="install",
        help="действие (по умолчанию install)",
    )
    parser.add_argument(
        "--target", type=Path, default=Path(".opencode"),
        help="каталог конфигурации OpenCode (по умолчанию ./.opencode)",
    )
    parser.add_argument(
        "--no-overwrite", action="store_true",
        help="не перезаписывать существующие файлы ассетов",
    )
    parser.add_argument(
        "--no-config", action="store_true",
        help="не изменять opencode.json",
    )
    args = parser.parse_args(argv)
    try:
        if args.action == "status":
            result = bundle_status(args.target)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result.get("up_to_date") else 1
        result = install_bundle(
            args.target,
            overwrite=not args.no_overwrite,
            write_config=not args.no_config,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(f"akb-agent-bundle: ошибка: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
