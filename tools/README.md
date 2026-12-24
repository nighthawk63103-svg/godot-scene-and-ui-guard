# godot-scene-and-ui-guard/tools — инструментарий аудита сцены и UI

Локальный инструментарий DeepSeek Harness для Godot 4.8. Поставляется внутри
плагина ${PLUGIN_ROOT}/tools/; исполняется относительно каталога проверяемого
проекта (--audit PATH, или cwd; корень проекта = каталог с project.godot).

## Состав

| Файл | Назначение |
|---|---|
| godot_ui_and_flow_audit.py | CLI + stdio MCP-сервер (JSON-RPC 2.0): --audit [PATH] / --selftest / --mcp |
| __init__.py | Пакетный маркер и описание состава |

## Быстрый старт

```bash
python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit GAME        # аудит GAME/**/*.gd, **/*.tscn, **/*.tres
python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --selftest        # все правила на временном фикстур-проекте
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --mcp
```

## Что проверяет аудит (правила 4.1-4.5 ретроспективы)

1. 4.4 живые пути ресурсов: preload/load("res://...") в .gd и path="res://..."
   в [ext_resource] .tscn/.tres существуют на диске относительно корня проекта.
2. 4.1 UI-вёрстка: PRESET_FULL_RECT на корневом экране; self_modulate с альфой 0
   на корневом Control/HUD; PROCESS_MODE_ALWAYS у панелей паузы/меню;
   offset_left < 16 у верхних блоков; ColorRect-затемнители без
   MOUSE_FILTER_IGNORE или без visible = false при инициализации.
3. 4.2-4.3 add_child(...) внутри _ready(); _unhandled_input для ui_cancel /
   KEY_SPACE / KEY_ESCAPE без set_input_as_handled(); connect(...) и
   инициализация параметров ПОСЛЕ super._ready(); дубликаты func _on_*.
4. 4.5 два оператора в одной строке (через ";" или склеенные табуляцией);
   if/for/elif/var/while/match на нулевом отступе внутри тела функции.

## Как читать вывод

`--audit` печатает JSON: ok, project_root, target, files_scanned,
findings_count, by_rule (сводка по правилу), findings (список {rule, severity,
file, line, message}). Путь файла - абсолютный; корень проекта - каталог с
project.godot над target.

## Ограничения

- Инструмент только читает (--selftest пишет только во tempfile).
- Эвристики 4.1/4.2 намеренно текстовые: add_child в _ready флажится по текстовому
  паттерну (в живой сцене смотрите контекст - добавление созданного узла в себя в
  собственном _ready обычно безопасно); "панель паузы/меню" = файл с токеном
  PanelContainer без PROCESS_MODE_ALWAYS; offset_left < 16 - любой offset_left < 16
  в UI-файле. Правила дают предупреждения, не авто-фикс: правка .gd - только через
  пост-хуки вашего проекта.
- Не трогает .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/ - вне области
  пакета; пути проекта пакет не знает, ему передают --audit PATH.
