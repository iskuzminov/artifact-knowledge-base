# Хранение в Vault

Версия: 0.2

## Структура хранилища

```text
<Vault>/
  Books/        # книги (book)
  Researches/   # исследования (research)
  Articles/     # статьи (article)
  Links/        # ссылки (link)
  Tools/        # инструменты (tool)
  Devs/         # технологии/библиотеки (dev)
  Notes/        # прочие заметки (note)
  .obsidian/    # пресеты Obsidian
  .akb/
    akb.sqlite3
    taxonomy.yaml
  .opencode/    # опционально: отдельно установленный бандл агента
```

Каталог `.akb/` служит маркером хранилища: поиск идёт вверх от текущего
каталога. `akb init [PATH] [NAME]` создаёт структуру, копирует пресеты
`.obsidian` (кроме `workspace.json`), инициализирует SQLite и
`taxonomy.yaml`, синхронизирует темы. Бандл агента не устанавливается.

## Заметки

Файл заметки — `<Каталог типа>/<безопасное имя>.md`. Заметка содержит
Markdown-тело по шаблону типа и YAML frontmatter. Имя файла строится из
заголовка; при обновлении по URL существующая заметка перезаписывается.
Шаблоны: `src/akb/resources/templates/<type>.md`.

## Пресеты Obsidian и шрифты

Пресеты `.obsidian` и шрифты поставляются внутри пакета
(`src/akb/resources/obsidian`, `src/akb/resources/fonts`). Шрифты можно
установить командой `akb fonts --install`; `akb fonts` проверяет наличие.

## Бандл агента

Автономный набор в `agent-bundle/` устанавливается отдельно в
`<Vault>/.opencode`:

```bash
python agent-bundle/install.py install --target <Vault>/.opencode
python agent-bundle/install.py status --target <Vault>/.opencode
```

Файл состояния `.akb-bundle.json` хранит версию и установленные файлы;
`opencode.json` дополняется секцией MCP-сервера `akb`. Код `akb`
установкой бандла не управляет.
