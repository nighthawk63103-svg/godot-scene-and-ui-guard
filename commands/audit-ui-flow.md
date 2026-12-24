# /audit-ui-flow — аудит UI-вёрстки, ввода/сигналов и живых путей ресурсов

Проверить Godot-проект пакетом ${PLUGIN_ROOT}/tools/:

```bash
python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit GAME
```

Что проверяет (правила 4.1-4.5 ретроспективы):

1. **Живые пути ресурсов (4.4):** preload/load("res://...") в .gd и path="res://..."
   в [ext_resource] .tscn/.tres существуют на диске относительно корня проекта
   (каталог с project.godot). Находка RES_PATH_MISSING (severity error).
2. **UI-вёрстка (4.1):** корневой экран без PRESET_FULL_RECT (UI_ROOT_NOT_FULL_RECT);
   self_modulate с альфой 0 на корневом Control/HUD (UI_SELF_MODULATE_ALPHA_ZERO);
   панель паузы/меню без PROCESS_MODE_ALWAYS (UI_NO_PROCESS_MODE_ALWAYS);
   offset_left < 16 у верхних блоков (UI_SMALL_TOP_OFFSET); ColorRect-затемнитель
   без MOUSE_FILTER_IGNORE (UI_DIMMER_NO_MOUSE_FILTER_IGNORE) или без visible=false
   при инициализации (UI_DIMMER_VISIBLE_INIT).
3. **Ввод и жизненный цикл (4.2-4.3):** add_child(...) внутри _ready()
   (LIFECYCLE_ADD_CHILD_IN_READY); _unhandled_input для ui_cancel / KEY_SPACE /
   KEY_ESCAPE без set_input_as_handled() (INPUT_UNHANDLED_NO_HANDLED);
   инициализация параметров после super._ready() (SUPER_READY_ORDER);
   connect(...) после super._ready() внутри _ready() (CONNECT_AFTER_SUPER);
   повторное объявление func _on_* (DUPLICATE_HANDLER_NAME).
4. **Структурный линтинг (4.5):** два оператора в одной строке через ";" или
   склеенные табуляцией (STRUCT_TWO_STATEMENTS_ONE_LINE); if/for/elif/var/while/match
   на нулевом отступе внутри тела функции (STRUCT_ZERO_INDENT_KEYWORD).

Порядок:

1. Запустить `--audit GAME` (или `--audit <PATH>` для точечной проверки).
2. Разобрать findings по rule/severity: error - RES_PATH_MISSING (битые ссылки
   ресурсов чинить в первую очередь); warning - эвристики 4.1-4.5 с контекстом.
3. Повторить `--audit` после правок до 0 находок (или до приемлемого минимума
   ложных срабатываний текстовых эвристик).

Локальная проверка самого плагина: `python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --selftest`.

Ограничения: не трогать .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/ (вне
области пакета); правки .gd - только через пост-хуки проекта (пакет только читает).
