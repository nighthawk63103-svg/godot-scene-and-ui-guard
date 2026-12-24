---
name: godot-ui-layout-guard
description: Статические правила вёрстки полноэкранных UI Godot 4.8 через ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit. Ловит: корень полноэкранного экрана без PRESET_FULL_RECT, self_modulate с альфой 0 на корневом Control/HUD, панели паузы/меню без PROCESS_MODE_ALWAYS, offset_left < 16 у верхних блоков, ColorRect-затемнители без MOUSE_FILTER_IGNORE и без visible=false при инициализации.
---

# godot-ui-layout-guard — статические правила вёрстки UI (п.4.1)

Инструмент: `python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit [PATH]`
(пакет ${PLUGIN_ROOT}/tools/, работает в любом Godot-проекте: корень = каталог с
project.godot над target).

## Когда применять

- После программной сборки/правки UI-скриптов (Control/PanelContainer/ColorRect/
  ProgressBar создаются в коде).
- При приёмке задач, трогающих HUD, меню, паузу, затемнители, RunEndScreen,
  мини-карту, TopBar, хотбар.
- По слэш-команде /audit-ui-flow.

## Что ловит (правило -> что смотреть)

- UI_ROOT_NOT_FULL_RECT: extends Control/PanelContainer/CanvasLayer + set_anchors_and_offsets_preset/anchors_preset без PRESET_FULL_RECT -> корневой экран не полноэкранный (контент не растягивается).
- UI_SELF_MODULATE_ALPHA_ZERO: self_modulate = Color(..., 0) / self_modulate.a = 0 на корневом HUD -> убирает весь HUD, а не затемняет. Запрет из п.4.1: "Root self_modulate альфа 0".
- UI_NO_PROCESS_MODE_ALWAYS: PanelContainer (пауза/меню) без PROCESS_MODE_ALWAYS -> при Engine.time_scale=0 клики молчат.
- UI_SMALL_TOP_OFFSET: offset_left < 16 у верхних блоков -> обрез контента у края (TopBar 28->24 был рецидивом).
- UI_DIMMER_NO_MOUSE_FILTER_IGNORE: ColorRect-затемнитель без MOUSE_FILTER_IGNORE -> перехватывает клики поверх игры/мини-карты/хотбара.
- UI_DIMMER_VISIBLE_INIT: затемнитель создаётся видимым без visible=false при инициализации -> "залипает" после авто-паузы; синхронизируй visible затемнителя с состоянием паузы и прячь при инициализации.

## Порядок

1. `python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit GAME` (или --audit <PATH>).
2. Разобрать находки UI_* по контексту файла (эвристики текстовые: см. Ограничения).
3. Правки .gd - только через пост-хук проекта (var-отступы и т.п.), затем повторный --audit файла до 0 находок.
4. Самопроверка пакета: `python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --selftest`.

## Ограничения

- Правила текстовые и намеренно консервативные (ложные срабатывания возможны):
  "панель паузы/меню" = файл с токеном PanelContainer без PROCESS_MODE_ALWAYS;
  offset_left < 16 флажится для любого offset_left < 16 в UI-файле, не только у
  верхних блоков; PRESET_FULL_RECT - наличие токена, а не факт применения к корню.
- Правка .gd - не дело пакета (пакет только читает); авто-фикс - пост-хуки проекта.
- Не трогать .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/ - вне области пакета.
