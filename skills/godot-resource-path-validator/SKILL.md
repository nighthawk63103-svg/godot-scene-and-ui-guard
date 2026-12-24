---
name: godot-resource-path-validator
description: Проверка живых путей ресурсов Godot-проекта (п.4.4) через ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit: preload/load("res://...") в .gd и path="res://..." (и script="res://...") в [ext_resource] .tscn/.tres существуют на диске относительно каталога с project.godot.
---

# godot-resource-path-validator — живые пути ресурсов (п.4.4)

Инструмент: `python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit [PATH]`.

## Когда применять

- После программной правки .gd/.tscn/.tres (переносы скриптов между папками,
  переименования ресурсов, правка заголовков сцен/ресурсов).
- При приёмке задач, трогающих preload/load, [ext_resource], ресурсы боссов/баек
  (GAME/resources/enemies/*.tres, GAME/resources/bylichki/*.tres в потребляющем
  проекте - сверка наличия файлов входит в RES_PATH_MISSING).

## Что ловит

- RES_PATH_MISSING (severity error): путь из preload("res://...")/load("res://...") в
  .gd или path="res://..." / script="res://..." в [ext_resource] .tscn/.tres не
  существует на диске относительно корня проекта (каталог, где лежит project.godot;
  поиск корня идёт вверх от target до 8 уровней).

Не покрыто статически (напоминание для ручной сверки при приёмке): соответствие
script_class в .tres реальному class_name скрипта по пути; уникальность id и
содержимое полей ресурсов (group_tag, vulnerable_tags) - проверяется grep по месту
в потребляющем проекте, не в пакете.

## Порядок

1. `python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit GAME` (или <PATH>).
2. RES_PATH_MISSING - чинить первой (битая ссылка ресурса = Parse Error в Godot):
   поправить путь на живой (примеры уроков: generation/ -> visuals/, scripts/data/ ->
   scripts/inventory/), пересобрать .tres со [ext_resource] живым путём скрипта.
3. Повторный --audit до 0 находок RES_PATH_MISSING.
4. Самопроверка пакета: `--selftest`.

## Ограничения

- Проверяется существование файла на диске, не валидность содержимого.
- Путь res:// - от корня проекта (каталог с project.godot); если project.godot не
  найден, корень = сам target (самопроверка пакета создаёт project.godot в фикстуре).
- Пакет только читает; правки файлов - в потребляющем проекте.
- Не трогать .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/.
