"""CLI: python -m akb <command>.

Команды:
  init [PATH] [NAME] [--name NAME] - создать хранилище (структура, .obsidian, .akb, БД, таксономия, шрифты, ассеты агента)
  agent install [--target DIR]  - установить/обновить переносимые агент, навык и команды
  agent status [--target DIR]   - проверить версию установленного набора ассетов
  fonts [--install]             - проверить/установить необходимые шрифты
  scores [--horizon N]          - DigestScore тем
  related ID                    - связанные артефакты
  delete ID                     - удалить артефакт
  topic-activate ID             - активировать candidate-тему
  topic-list [--status ...]     - список тем
  tui                           - интерактивный режим
  mcp                           - запустить MCP-сервер (stdio)
"""
import argparse
import json
import sys
from pathlib import Path

from . import config, pipeline


def _add_vault_option(parser, *, root: bool = False):
    """--vault можно указывать до или после имени команды."""
    parser.add_argument(
        "--vault", "-V", metavar="PATH",
        default=None if root else argparse.SUPPRESS,
        help="путь к AKB-хранилищу (по умолчанию поиск каталога .akb от текущего каталога вверх)",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="akb")
    _add_vault_option(parser, root=True)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="создать AKB-хранилище: структура, .obsidian, .akb, БД, таксономия")
    p_init.add_argument(
        "path", nargs="?", type=Path, default=None,
        help="каталог хранилища (или родительский каталог при --name); по умолчанию текущий",
    )
    p_init.add_argument(
        "name_arg", nargs="?", default=None, metavar="NAME",
        help="имя создаваемого хранилища (подкаталог в path); альтернатива --name",
    )
    p_init.add_argument("--name", default=None, help="имя создаваемого хранилища (подкаталог в path)")

    p_fonts = sub.add_parser("fonts", help="проверить/установить необходимые шрифты")
    p_fonts.add_argument("--install", action="store_true", help="установить отсутствующие шрифты")

    sub.add_parser("tui", help="интерактивный режим (Textual TUI)")
    p_scores = sub.add_parser("scores")
    p_scores.add_argument("--horizon", type=int, default=7, choices=[3, 7, 30])

    p_related = sub.add_parser("related", help="связанные артефакты по общим темам")
    p_related.add_argument("id")

    p_delete = sub.add_parser("delete", help="удалить артефакт по ID (UC-02)")
    p_delete.add_argument("id")

    p_topic_act = sub.add_parser("topic-activate", help="активировать candidate-тему")
    p_topic_act.add_argument("id")

    p_topic_list = sub.add_parser("topic-list", help="список тем с числом артефактов")
    p_topic_list.add_argument("--status", choices=["candidate", "active"], default=None)

    sub.add_parser("mcp", help="запустить MCP-сервер (stdio)")

    for p in sub.choices.values():
        _add_vault_option(p)

    args = parser.parse_args(argv)
    if args.cmd == "init":
        from .vault import init_vault

        if args.name and args.name_arg:
            print("akb init: ошибка: имя хранилища указано дважды", file=sys.stderr)
            return 1
        target = args.path if args.path is not None else args.vault
        try:
            result = init_vault(target, args.name or args.name_arg)
        except config.VaultError as exc:
            print(f"akb init: ошибка: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "fonts":
        from . import fonts

        result = fonts.install_missing_fonts() if args.install else fonts.check_fonts()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if (not args.install or result.get("status") == "ok") else 1

    try:
        config.set_vault(config.resolve_vault(args.vault))
    except config.VaultError as exc:
        print(f"akb: ошибка: {exc}", file=sys.stderr)
        return 2

    if args.cmd == "tui":
        from .tui import run_tui

        run_tui()
    elif args.cmd == "scores":
        print(json.dumps(pipeline.scores(args.horizon), ensure_ascii=False, indent=2))
    elif args.cmd == "mcp":
        from .mcp_server import run_server

        run_server()
    elif args.cmd == "related":
        print(json.dumps(pipeline.related(args.id), ensure_ascii=False, indent=2))
    elif args.cmd == "delete":
        print(json.dumps(pipeline.delete_artifact(args.id), ensure_ascii=False, indent=2))
    elif args.cmd == "topic-activate":
        print(json.dumps(pipeline.topic_activate(args.id), ensure_ascii=False, indent=2))
    elif args.cmd == "topic-list":
        print(json.dumps(pipeline.topic_list(args.status), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
