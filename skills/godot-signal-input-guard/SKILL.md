---
name: godot-signal-input-guard
description: Правила маршрутизации ввода и контрактов сигналов Godot 4.8 через ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit: add_child внутри _ready ("Parent node is busy"), _unhandled_input для ui_cancel/KEY_SPACE/KEY_ESCAPE без set_input_as_handled(), инициализация параметров и connect после super._ready(), дубликаты func _on_*.
---

# godot-signal-input-guard — ввод и сигналы/жизненный цикл (п.4.2-4.3)

Инструмент: `python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit [PATH]`.

## Когда применять

- После правок скриптов с _ready/_unhandled_input/_input, add_child, connect(),
  super._ready(), обработчиков событий (_on_*).
- При приёмке задач, трогающих паузу (ui_cancel/Space/Esc), маршрутизацию ввода,
  EventBus-подключения, ленивое создание узлов.

## Что ловит

- LIFECYCLE_ADD_CHILD_IN_READY: add_child(...) внутри тела _ready() -> "Parent node
  is busy setting up children". Правильно: ленивое создание при первом использовании
  ПОСЛЕ готовности дерева + call_deferred()/add_child.call_deferred(...).
- INPUT_UNHANDLED_NO_HANDLED: _unhandled_input обрабатывает глобальную клавишу паузы
  (ui_cancel / KEY_SPACE / KEY_ESCAPE / is_action_pressed / is_key_pressed) без
  set_input_as_handled() -> событие доходит до других обработчиков (двойная пауза:
  main._unhandled_input + HUD._input). Ровно один обработчик должен помечать событие.
- SUPER_READY_ORDER: присвоение/инициализация параметра ПОСЛЕ super._ready() в _ready()
  -> базовая инициализация читает немасштабированные значения; ставь патч конфига ДО super.
- CONNECT_AFTER_SUPER: connect(...) после super._ready() внутри _ready() - подключение
  сигналов должно идти до super.
- DUPLICATE_HANDLER_NAME: два func _on_* с одним именем в одном .gd -> второй тихо
  переопределяет первый, проверки после дубликата "мёртвые".

Небезопасно проверять статически (только глазами, в SKILL.md как напоминание):
совпадение арности сигнала и лямбды (.bind(boss, tier) терял аргументы),
EventBus emit_target_case_closed("id") vs emit(self) (строка vs узел). Это вне
текстового аудита - при приёмке сверять вручную в коде.

## Порядок

1. `python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit GAME` (или <PATH>).
2. add_child в _ready переносить в ленивое создание/call_deferred; клавиши паузы -
   _input() у живого HUD/CanvasLayer + ровно один set_input_as_handled(); конфиг -
   до super._ready(); connect - до super; дубликаты _on_* объединять/переименовывать.
3. Повторный --audit изменённых файлов до 0 находок.
4. Самопроверка пакета: `--selftest`.

## Ограничения

- Эвристика add_child: флажится любой add_child( в теле _ready по тексту; добавление
  созданного узла в собственный _ready обычно безопасно - смотреть контекст.
- super._ready() отслеживается по строке super._ready( внутри тела _ready; отступы
  считаются табами (ведущий таб = один уровень).
- Пакет только читает; правки .gd - пост-хуки проекта.
- Не трогать .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/.
