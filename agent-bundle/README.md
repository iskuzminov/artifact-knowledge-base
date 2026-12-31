# AKB Agent Bundle

Автономный набор ассетов агента для работы с Artifact Knowledge Base через
MCP-сервер `akb`. Не входит в Python-пакет `akb` и не зависит от его модулей.

## Состав

- `agents/akb-curator.md` — агент-куратор;
- `skills/akb-artifacts/` — навык и контракт MCP-инструментов;
- `commands/akb/` — команды `/akb/add`, `/akb/link`, `/akb/book`, `/akb/research`;
- `opencode.json` — шаблон конфигурации MCP-сервера `akb`;
- `manifest.json` — версия и список устанавливаемых файлов;
- `install.py` — установка и проверка версии в каталоге `.opencode`.

## Установка

Из корня проекта OpenCode (обычно это корень Vault):

```bash
python path/to/agent-bundle/install.py install
```

Или в явный каталог:

```bash
python path/to/agent-bundle/install.py install --target /path/to/vault/.opencode
python path/to/agent-bundle/install.py status --target /path/to/vault/.opencode
```

Установщик копирует файлы по `manifest.json`, дополняет существующий
`opencode.json` секцией MCP-сервера `akb` и записывает состояние в
`.akb-bundle.json`. Для работы MCP-сервера `akb` должен быть установлен и
доступен в `PATH` (или команда в `opencode.json` должна быть изменена на
запуск из виртуального окружения).

Агент и команды работают только через MCP-инструменты и не редактируют
заметки, YAML или SQLite напрямую.
