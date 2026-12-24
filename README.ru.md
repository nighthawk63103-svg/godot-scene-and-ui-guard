[English](README.md) | [Русский](README.ru.md)

# godot-scene-and-ui-guard

Пакет плагина DeepSeek Harness, который проверяет UI-вёрстку, маршрутизацию
ввода, сигналы/жизненный цикл, живые пути ресурсов и структурный линтинг
GDScript проекта Godot 4.8. Лежит в собственной папке и работает в любом
проекте: только читает скрипты, сцены и ресурсы и ничего не правит
(единственное исключение --selftest - пишет маленький фикстур-проект во
временный каталог).

## Что проверяет

Правила соответствуют пунктам 4.1-4.5 ретроспективы разработки потребляющего
проекта (00_PROJECT_MANAGEMENT/DEV_RETROSPECTIVE_REPORT.md). Пакет не привязан
к конкретной игре: он не знает и не упоминает ни один проект.

- 4.4 живые пути ресурсов: каждый preload("res://...") / load("res://...") в .gd
  и каждый path="res://..." (и script="res://...") в [ext_resource] .tscn/.tres
  обязан существовать на диске относительно корня проекта (каталог, где лежит
  project.godot над проверяемым путём). Правило RES_PATH_MISSING, severity error.
- 4.1 UI-вёрстка: .gd-скрипты, создающие UI (токены Control / PanelContainer /
  ColorRect / ProgressBar / CanvasLayer), проверяются на частые дефекты:
  корневой экран без PRESET_FULL_RECT, self_modulate с альфой 0 на корневом
  Control/HUD, PanelContainer паузы/меню без PROCESS_MODE_ALWAYS, offset_left
  < 16 у верхних блоков, ColorRect-затемнители без MOUSE_FILTER_IGNORE или без
  visible = false при инициализации.
- 4.2-4.3 сигналы, ввод, жизненный цикл: add_child(...) внутри _ready()
  ("Parent node is busy"), _unhandled_input для глобальных клавиш паузы
  (ui_cancel / KEY_SPACE / KEY_ESCAPE) без set_input_as_handled(), инициализация
  параметра и connect(...) после super._ready() внутри _ready(), повторное
  объявление func _on_* в одном .gd.
- 4.5 структурный линтинг: два оператора в одной строке (через ";" или склеенные
  табуляцией) и if/for/elif/var/while/match на нулевом отступе внутри тела
  функции (потерянный ведущий таб после правки строками).

## Установка за одну минуту

1. Откройте страницу Plugins в DeepSeek Harness (боковая панель, плагины
   профиля).
2. Нажмите + Добавить плагин.
3. В поле "пакет или адрес" введите путь к локальной папке плагина:
   ~/godot-scene-and-ui-guard
4. Подтвердите установку. DeepSeek Harness копирует папку в профиль и читает
   plugin.json: три скилла (godot-ui-layout-guard, godot-signal-input-guard,
   godot-resource-path-validator), слэш-команду /audit-ui-flow и stdio
   MCP-сервер godot-scene-ui-audit
   (python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --mcp).
5. Откройте страницу плагина и проверьте, что скиллы и команда перечислены.

Для локальной установки .dsh-plugin/index.json не нужен - этот файл только для
списка в каталоге плагинов.

## Команды и скиллы

| Команда | Что делает |
|---|---|
| /audit-ui-flow | Проверяет проект: python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit (по умолчанию текущий каталог, или --audit <путь>). |

| Скилл | Что закрывает |
|---|---|
| godot-ui-layout-guard | Эвристики вёрстки UI из пункта 4.1. |
| godot-signal-input-guard | Пункты 4.2-4.3: маршрутизация ввода, сигналы, жизненный цикл. |
| godot-resource-path-validator | Пункт 4.4: живые пути ресурсов на диске. |

MCP-сервер отдаёт два инструмента по stdio JSON-RPC 2.0: audit_ui_flow и
selftest. audit_ui_flow принимает необязательные project_root (каталог с
project.godot; ищется автоматически подъёмом от target) и target (что сканировать;
по умолчанию текущий каталог).

## Запуск отдельно

```bash
python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit GAME    # скан GAME/**/*.gd, .tscn, .tres
python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --selftest    # все правила на временном фикстур-проекте
```

Вывод - JSON: ok, project_root, target, files_scanned, findings_count, by_rule
(счётчики по правилам) и findings (список {rule, severity, file, line, message}).
Severity error используется только для RES_PATH_MISSING; всё остальное - warning:
проверки 4.1-4.5 - текстовые эвристики и могут давать ложные срабатывания,
поэтому каждая находка требует короткой проверки контекста перед правкой.

## Самопроверка

--selftest собирает маленький фикстур-проект во временном каталоге
(project.godot, scripts/bad.gd и scripts/bad_tab.gd с одним дефектом на правило,
scenes/bad.tscn с мёртвым путём ext_resource и scripts/clean.gd, который не
должен дать ни одной находки) и проверяет, что каждое правило сработало хотя бы
раз, а clean.gd остался чистым. Это приёмочный тест пакета.

## Границы

- Только чтение: пакет никогда не правит проверяемый проект. Правки .gd - дело
  пост-хуков потребляющего проекта, не этого пакета.
- Эвристики, не парсер Godot: проверки 4.1-4.5 - намеренно консервативные
  текстовые правила; точная эвристика каждого правила описана в tools/README.md,
  прочитайте её, прежде чем доверять warning.
- Не трогает .env, 00_PROJECT_MANAGEMENT/ и 08_AI_ORCHESTRATION/ в потребляющем
  проекте - вне области пакета.
- Пакет не знает ни одной конкретной игры; пути относительные (${PLUGIN_ROOT}),
  корень проекта находится по project.godot.
