r"""Проверка и предустановка шрифтов, необходимых для Obsidian-хранилища AKB.

Шрифты зашиты в пакет (src/akb/resources/fonts) и при необходимости
устанавливаются в пользовательский каталог шрифтов без прав администратора:
  Windows: %LOCALAPPDATA%\Microsoft\Windows\Fonts + реестр HKCU;
  macOS:   ~/Library/Fonts;
  Linux:   ~/.local/share/fonts + fc-cache.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from . import config

FONT_SPECS = (
    {
        "family": "IBM Plex Sans",
        "file": "IBMPlexSans-Variable.ttf",
        "registry_name": "IBM Plex Sans Regular (TrueType)",
        "purpose": "основной текст заметок",
    },
    {
        "family": "Golos Text",
        "file": "GolosText-Variable.ttf",
        "registry_name": "Golos Text Regular (TrueType)",
        "purpose": "интерфейс Obsidian",
    },
    {
        "family": "JetBrains Mono",
        "file": "JetBrainsMono-Variable.ttf",
        "registry_name": "JetBrains Mono Regular (TrueType)",
        "purpose": "моноширинный текст и код",
    },
    {
        "family": "Source Serif 4",
        "file": "SourceSerif4-Variable.ttf",
        "registry_name": "Source Serif 4 (TrueType)",
        "purpose": "заголовки заметок",
    },
)

# Слова, которые могут идти после названия семейства в имени файла/записи реестра.
STYLE_WORDS = {
    "thin", "extralight", "light", "regular", "medium", "semibold",
    "bold", "extrabold", "black", "italic", "oblique", "variable",
    "wght", "wdth", "opsz", "truetype", "opentype",
}


def _name_matches(name: str, family: str) -> bool:
    """Проверить, относится ли имя файла/записи реестра к семейству family."""
    n = re.sub(r"\s+", "", name.strip().lower())
    f = re.sub(r"\s+", "", family.strip().lower())
    if not n.startswith(f):
        return False
    rest = n[len(f):]
    if not rest:
        return True
    # После семейства должен идти стиль/начертание, а не другое семейство
    # (например, "IBM Plex Sans Arabic" или "JetBrains Mono Nerd Font").
    cleaned = rest.lstrip(" -_.[(")
    token = re.split(r"[\s\-_.,\[\]\(\)]", cleaned, maxsplit=1)[0]
    return token == "" or token in STYLE_WORDS or cleaned.startswith(("opsz", "wght", "wdth"))


def _windows_font_dirs() -> list[Path]:
    dirs: list[Path] = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if windir:
        dirs.append(Path(windir) / "Fonts")
    return dirs


def _windows_registry_entries() -> list[str]:
    """Имена и пути шрифтов из реестра Windows (HKCU и HKLM)."""
    names: list[str] = []
    if platform.system() != "Windows":
        return names
    try:
        import winreg
    except ImportError:  # pragma: no cover
        return names
    paths = (
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
    )
    for root, subkey in paths:
        try:
            with winreg.OpenKey(root, subkey) as key:
                i = 0
                while True:
                    try:
                        value_name, value, _ = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    names.append(str(value_name))
                    names.append(str(value))
                    i += 1
        except OSError:
            continue
    return names


def _font_dirs() -> list[Path]:
    system = platform.system()
    if system == "Windows":
        return _windows_font_dirs()
    if system == "Darwin":
        return [
            Path.home() / "Library" / "Fonts",
            Path("/Library/Fonts"),
            Path("/System/Library/Fonts"),
        ]
    return [
        Path.home() / ".local" / "share" / "fonts",
        Path.home() / ".fonts",
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
    ]


def _linux_fc_families() -> list[str]:
    if platform.system() != "Linux" or not shutil.which("fc-list"):
        return []
    try:
        out = subprocess.run(
            ["fc-list", ":", "family"],
            capture_output=True, text=True, timeout=10, check=False,
        ).stdout
    except Exception:
        return []
    return out.splitlines()


def find_installed_fonts() -> dict[str, bool]:
    """Определить, какие из необходимых семейств шрифтов установлены в системе."""
    entries: list[str] = []
    for directory in _font_dirs():
        if not directory.is_dir():
            continue
        try:
            entries.extend(p.name for p in directory.iterdir() if p.is_file())
        except OSError:
            continue
    entries.extend(_windows_registry_entries())
    fc_entries = _linux_fc_families()

    result: dict[str, bool] = {}
    for spec in FONT_SPECS:
        family = spec["family"]
        found = any(_name_matches(entry, family) for entry in entries)
        if not found and fc_entries:
            low = family.lower()
            found = any(
                low == part.strip().lower()
                for line in fc_entries
                for part in line.split(",")
            )
        result[family] = found
    return result


def check_fonts() -> dict:
    """Отчёт о наличии необходимых шрифтов."""
    installed_map = find_installed_fonts()
    installed = [s["family"] for s in FONT_SPECS if installed_map[s["family"]]]
    missing = [s["family"] for s in FONT_SPECS if not installed_map[s["family"]]]
    return {
        "required": [s["family"] for s in FONT_SPECS],
        "installed": installed,
        "missing": missing,
        "status": "ok" if not missing else "missing",
    }


def _user_fonts_dir() -> Path:
    system = platform.system()
    if system == "Windows":
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else (Path.home() / "AppData" / "Local")
        return base / "Microsoft" / "Windows" / "Fonts"
    if system == "Darwin":
        return Path.home() / "Library" / "Fonts"
    return Path.home() / ".local" / "share" / "fonts" / "akb"


def _install_windows_font(src: Path, dst: Path, registry_name: str) -> None:
    import winreg

    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        try:
            dst.chmod(0o666)
        except OSError:
            pass
    shutil.copy2(src, dst)
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows NT\CurrentVersion\Fonts",
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(key, registry_name, 0, winreg.REG_SZ, str(dst))


def _broadcast_windows_font_change() -> None:
    if platform.system() != "Windows":
        return
    try:
        import ctypes

        HWND_BROADCAST = 0xFFFF
        WM_FONTCHANGE = 0x001D
        SMTO_ABORTIFHUNG = 0x0002
        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_FONTCHANGE, 0, 0,
            SMTO_ABORTIFHUNG, 1000, ctypes.byref(result),
        )
    except Exception:
        pass


def install_missing_fonts() -> dict:
    """Установить отсутствующие шрифты из встроенных ресурсов пакета."""
    before = check_fonts()
    installed_now: list[str] = []
    errors: list[str] = []

    user_dir = _user_fonts_dir()
    for spec in FONT_SPECS:
        family = spec["family"]
        if family not in before["missing"]:
            continue
        src = config.FONTS_DIR / spec["file"]
        if not src.is_file():
            errors.append(f"{family}: не найден встроенный файл шрифта {src}")
            continue
        try:
            dst = user_dir / spec["file"]
            if platform.system() == "Windows":
                _install_windows_font(src, dst, spec["registry_name"])
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            installed_now.append(family)
        except Exception as exc:
            errors.append(f"{family}: не удалось установить ({exc})")

    if installed_now:
        if platform.system() == "Windows":
            _broadcast_windows_font_change()
        elif platform.system() == "Linux" and shutil.which("fc-cache"):
            subprocess.run(
                ["fc-cache", "-f"],
                capture_output=True, text=True, timeout=30, check=False,
            )

    after = check_fonts()
    status = "ok" if not after["missing"] and not errors else "warning"
    return {
        **after,
        "bundled_dir": str(config.FONTS_DIR),
        "installed_now": installed_now,
        "errors": errors,
        "status": status,
    }
