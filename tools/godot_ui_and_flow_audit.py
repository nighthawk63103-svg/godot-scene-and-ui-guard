#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
godot_ui_and_flow_audit.py - статический аудит UI-вёрстки, маршрутизации ввода,
сигналов/жизненного цикла и живых путей ресурсов Godot-проекта.

Режимы:
  * CLI:  --audit [path] | --selftest | --mcp
  * MCP:  stdio JSON-RPC 2.0 (newline-delimited), инструмент: audit_ui_flow

Правила покрывают пункты 4.1-4.5 ретроспективы разработки:
  4.1 UI-вёрстка полноэкранных экранов (PRESET_FULL_RECT, self_modulate альфа 0,
      PROCESS_MODE_ALWAYS панелей паузы/меню, малые offset_left, затемнители
      ColorRect без MOUSE_FILTER_IGNORE / visible=false при инициализации);
  4.2 маршрутизация ввода (_unhandled_input для глобальных клавиш паузы без
      set_input_as_handled(), add_child внутри _ready -> "Parent node is busy");
  4.3 контракты сигналов и порядок super._ready() (инициализация параметров ДО
      super._ready(), connect после super, дубликаты обработчиков _on_*);
  4.4 живые пути ресурсов: preload/load("res://...") в .gd и path="res://..."
      в [ext_resource] .tscn/.tres существуют на диске относительно корня проекта;
  4.5 структурный линтинг (два оператора в одной строке через ";" или табуляцию,
      if/for/var на нулевом отступе внутри тела функции).

Инструмент только читает (кроме --selftest: временный фикстур-проект в tempfile).
Корень проекта = каталог с project.godot над target; пути относительные.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Правила
# ---------------------------------------------------------------------------

RULES: Dict[str, str] = {
    "RES_PATH_MISSING": "путь из preload/load(\"res://...\") в .gd или path=\"res://...\" в [ext_resource] .tscn/.tres не существует на диске относительно корня проекта (где лежит project.godot) (п.4.4)",
    "UI_ROOT_NOT_FULL_RECT": "корневой полноэкранный Control/PanelContainer задаёт якоря без PRESET_FULL_RECT - полноэкранный экран не растягивается (п.4.1)",
    "UI_SELF_MODULATE_ALPHA_ZERO": "self_modulate с альфой 0 на корневом Control/HUD - убирает весь HUD вместо затемнения (п.4.1)",
    "UI_NO_PROCESS_MODE_ALWAYS": "панель паузы/меню (PanelContainer) без PROCESS_MODE_ALWAYS - при Engine.time_scale=0 клики молчат (п.4.1)",
    "UI_SMALL_TOP_OFFSET": "offset_left < 16 у верхнего блока - контент обрезается у края (п.4.1)",
    "UI_DIMMER_NO_MOUSE_FILTER_IGNORE": "ColorRect-затемнитель без MOUSE_FILTER_IGNORE - перехватывает клики поверх игры (п.4.1)",
    "UI_DIMMER_VISIBLE_INIT": "ColorRect-затемнитель создаётся видимым (нет visible = false при инициализации) - 'залипает' поверх сцены (п.4.1)",
    "LIFECYCLE_ADD_CHILD_IN_READY": "add_child(...) внутри _ready() - 'Parent node is busy setting up children'; создавай лениво после готовности дерева или call_deferred (п.4.2)",
    "INPUT_UNHANDLED_NO_HANDLED": "_unhandled_input обрабатывает глобальные клавиши паузы (ui_cancel / KEY_SPACE / KEY_ESCAPE) без set_input_as_handled() - событие не помечается обработанным (п.4.2)",
    "SUPER_READY_ORDER": "инициализация параметра/конфига ПОСЛЕ super._ready() в _ready() - базовая инициализация читает немасштабированные значения; ставь до super (п.4.3)",
    "CONNECT_AFTER_SUPER": "connect(...) после super._ready() внутри _ready() - подключение сигналов должно идти до super (п.4.3)",
    "DUPLICATE_HANDLER_NAME": "повторное объявление func _on_* с тем же именем в одном .gd - второй обработчик тихо переопределяет первый (п.4.3)",
    "STRUCT_TWO_STATEMENTS_ONE_LINE": "два оператора в одной строке (через ';' или склеенные табуляцией) - после программной правки строками Parse Error (п.4.5)",
    "STRUCT_ZERO_INDENT_KEYWORD": "оператор if/for/elif/var/while/match на нулевом отступе внутри тела функции - потерян ведущий таб при правке строками (п.4.5)",
    "UI_CANVAS_LAYER_ANCHOR": "set_anchors_and_offsets_preset на самом CanvasLayer (self) - у CanvasLayer нет якорей Control; вызывай только на дочернем Control (п.4.1)",
    "LOOK_AT_BEFORE_ADD_CHILD": "look_at(...) у Node3D/Camera3D до add_child(...) того же узла - вне дерева look_at даёт Parse Error; сначала add_child, затем look_at, или look_at_from_position (п.4.2)",
}

_SEVERITY: Dict[str, str] = {
    "RES_PATH_MISSING": "error",
    "UI_ROOT_NOT_FULL_RECT": "warning",
    "UI_SELF_MODULATE_ALPHA_ZERO": "warning",
    "UI_NO_PROCESS_MODE_ALWAYS": "warning",
    "UI_SMALL_TOP_OFFSET": "warning",
    "UI_DIMMER_NO_MOUSE_FILTER_IGNORE": "warning",
    "UI_DIMMER_VISIBLE_INIT": "warning",
    "LIFECYCLE_ADD_CHILD_IN_READY": "warning",
    "INPUT_UNHANDLED_NO_HANDLED": "warning",
    "SUPER_READY_ORDER": "warning",
    "CONNECT_AFTER_SUPER": "warning",
    "DUPLICATE_HANDLER_NAME": "warning",
    "STRUCT_TWO_STATEMENTS_ONE_LINE": "warning",
    "STRUCT_ZERO_INDENT_KEYWORD": "warning",
    "UI_CANVAS_LAYER_ANCHOR": "error",
    "LOOK_AT_BEFORE_ADD_CHILD": "error",
    "FILE_UNREADABLE": "error",
}

_RE_PRELOAD_LOAD = re.compile(r"""(?:preload|load)\s*\(\s*(['\"])res://([^'"\n]+)\1""")
_RE_EXT_RESOURCE_HEADER = re.compile(r"^\s*\[ext_resource")
_RE_ANY_HEADER = re.compile(r"^\s*\[")
_RE_PATH_ATTR = re.compile(r"""path="(res://[^"]+)""")
_RE_SCRIPT_ATTR = re.compile(r"""script="(res://[^"]+)""")
_RE_OFFSET_LEFT = re.compile(r"offset_left\s*=\s*(\d+)")
_RE_SELF_MODULATE_ZERO = re.compile(r"self_modulate\s*=\s*Color\s*\([^)]*,\s*0(?:\.0+)?\s*\)|self_modulate\.a\s*=\s*0(?:\.0+)?")
_RE_UI_TOKEN = re.compile(r"\b(Control|PanelContainer|ColorRect|ProgressBar|CanvasLayer)\b")
_RE_EXTENDS = re.compile(r"^\s*extends\s+(\w+)")
_RE_DIMMER_NAME = re.compile(r"(dimmer|_dim\b|overlay|fade|blackout|tint)", re.IGNORECASE)
_RE_FUNC = re.compile(r"^(\t*)func\s+(\w+)")
_RE_SUPER_READY = re.compile(r"super\._ready\s*\(")
_RE_SET_INPUT_HANDLED = re.compile(r"set_input_as_handled")
_RE_GLOBAL_KEY = re.compile(r"ui_cancel|KEY_SPACE|KEY_ESCAPE|is_action_pressed|is_key_pressed")
_RE_CONNECT = re.compile(r"\.connect\s*\(")
_RE_ZERO_INDENT_KEYWORD = re.compile(r"^(if|for|elif|var|while|match)\s")

def _comment_stripped(line: str) -> str:
    out: List[str] = []
    in_str: Optional[str] = None
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if in_str:
            if c == "\\":
                out.append(c)
                if i + 1 < n:
                    out.append(line[i + 1])
                i += 2
                continue
            if c == in_str:
                in_str = None
            out.append(c)
            i += 1
            continue
        if c in ('"', "'"):
            in_str = c
            out.append(c)
            i += 1
            continue
        if c == "#":
            break
        out.append(c)
        i += 1
    return "".join(out)

def _leading_tabs(line: str) -> Tuple[int, str]:
    stripped = line.lstrip("\t")
    return len(line) - len(stripped), stripped

def resolve_project_root(target: Optional[Path]) -> Path:
    here = target.resolve() if target else Path.cwd().resolve()
    if here.is_file():
        here = here.parent
    cand = here
    for _ in range(8):
        if (cand / "project.godot").is_file():
            return cand
        parent = cand.parent
        if parent == cand:
            break
        cand = parent
    return here

def collect_files(target: Path) -> List[Path]:
    out: List[Path] = []
    skip = {".git", ".godot", "__pycache__", "node_modules", ".pytest_cache", ".pydeps"}
    if target.is_file():
        return [target]
    for r, dirs, fs in os.walk(target):
        dirs[:] = [d for d in dirs if d not in skip]
        for fn in fs:
            p = Path(r) / fn
            if p.suffix in (".gd", ".tscn", ".tres"):
                out.append(p)
    return sorted(out)

def check_res_paths_gd(text: str, path: Path, project_root: Path) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    for i, line in enumerate(text.splitlines(), start=1):
        m = _RE_PRELOAD_LOAD.search(line)
        if not m:
            continue
        rel = m.group(2)
        fs_path = project_root / rel
        if not fs_path.is_file():
            findings.append({"rule": "RES_PATH_MISSING", "severity": _SEVERITY["RES_PATH_MISSING"],
                             "file": str(path), "line": i,
                             "message": f"{m.group(0)} -> {rel}: файл не найден относительно корня проекта"})
    return findings

def check_res_paths_tscn(text: str, path: Path, project_root: Path) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    in_ext = False
    for i, line in enumerate(text.splitlines(), start=1):
        if _RE_ANY_HEADER.match(line):
            in_ext = bool(_RE_EXT_RESOURCE_HEADER.match(line))
        if not in_ext:
            continue
        for rx in (_RE_PATH_ATTR, _RE_SCRIPT_ATTR):
            for mm in rx.finditer(line):
                rel = mm.group(1)
                if rel.startswith("res://"):
                    rel = rel[6:]
                fs_path = project_root / rel
                if not fs_path.is_file():
                    findings.append({"rule": "RES_PATH_MISSING", "severity": _SEVERITY["RES_PATH_MISSING"],
                                     "file": str(path), "line": i,
                                     "message": f"[ext_resource] {mm.group(0)}: файл не найден относительно корня проекта"})
    return findings

def is_ui_file(text: str) -> bool:
    return bool(_RE_UI_TOKEN.search(text))

def check_ui_layout(text: str, path: Path) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    if not is_ui_file(text):
        return findings
    extends_m = _RE_EXTENDS.search(text)
    extends_cls = extends_m.group(1) if extends_m else ""
    is_canvas_layer = extends_cls == "CanvasLayer"
    has_full_rect = "PRESET_FULL_RECT" in text
    uses_anchors = "set_anchors_and_offsets_preset" in text or "anchors_preset" in text
    extends_root_ui = extends_cls in ("Control", "PanelContainer", "CanvasLayer")
    if uses_anchors and extends_root_ui and not has_full_rect and not is_canvas_layer:
        findings.append({"rule": "UI_ROOT_NOT_FULL_RECT", "severity": _SEVERITY["UI_ROOT_NOT_FULL_RECT"],
                         "file": str(path), "line": 1,
                         "message": "UI-скрипт с extends Control/PanelContainer задаёт якоря без PRESET_FULL_RECT - корневой экран не полноэкранный (эвристика: нет токена PRESET_FULL_RECT)"})
    if is_canvas_layer:
        for i, line in enumerate(text.splitlines(), start=1):
            code = _comment_stripped(line)
            if re.match(r"^\s*(self\.)?set_anchors_and_offsets_preset\s*\(", code):
                findings.append({"rule": "UI_CANVAS_LAYER_ANCHOR", "severity": _SEVERITY["UI_CANVAS_LAYER_ANCHOR"],
                                 "file": str(path), "line": i,
                                 "message": "set_anchors_and_offsets_preset на самом CanvasLayer/у self - у CanvasLayer нет якорей Control; зови только на дочернем Control (п.4.1)"})
    if extends_root_ui and _RE_SELF_MODULATE_ZERO.search(text):
        findings.append({"rule": "UI_SELF_MODULATE_ALPHA_ZERO", "severity": _SEVERITY["UI_SELF_MODULATE_ALPHA_ZERO"],
                         "file": str(path), "line": 1,
                         "message": "self_modulate с альфой 0 на корневом Control/CanvasLayer HUD - убирает весь HUD (эвристика: self_modulate = Color(..., 0) / self_modulate.a = 0)"})
    if "PanelContainer" in text and "PROCESS_MODE_ALWAYS" not in text:
        findings.append({"rule": "UI_NO_PROCESS_MODE_ALWAYS", "severity": _SEVERITY["UI_NO_PROCESS_MODE_ALWAYS"],
                         "file": str(path), "line": 1,
                         "message": "панель паузы/меню (PanelContainer) без PROCESS_MODE_ALWAYS - при Engine.time_scale=0 клики молчат (эвристика: PanelContainer без PROCESS_MODE_ALWAYS в файле)"})
    for m in _RE_OFFSET_LEFT.finditer(text):
        val = int(m.group(1))
        if val < 16:
            findings.append({"rule": "UI_SMALL_TOP_OFFSET", "severity": _SEVERITY["UI_SMALL_TOP_OFFSET"],
                             "file": str(path), "line": 1,
                             "message": f"offset_left = {val} < 16 у верхнего блока - возможен обрез контента у края"})
    if "ColorRect" in text:
        if "MOUSE_FILTER_IGNORE" not in text:
            findings.append({"rule": "UI_DIMMER_NO_MOUSE_FILTER_IGNORE", "severity": _SEVERITY["UI_DIMMER_NO_MOUSE_FILTER_IGNORE"],
                             "file": str(path), "line": 1,
                             "message": "ColorRect-затемнитель без MOUSE_FILTER_IGNORE - перехватывает клики поверх игры (эвристика: в файле есть ColorRect и нет MOUSE_FILTER_IGNORE)"})
        if _RE_DIMMER_NAME.search(text) and re.search(r"visible\s*=\s*true", text) and not re.search(r"visible\s*=\s*false", text):
            findings.append({"rule": "UI_DIMMER_VISIBLE_INIT", "severity": _SEVERITY["UI_DIMMER_VISIBLE_INIT"],
                             "file": str(path), "line": 1,
                             "message": "ColorRect-затемнитель создаётся видимым без visible = false при инициализации - 'залипает' поверх сцены"})
    return findings

def check_signals_input_lifecycle(text: str, path: Path) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    lines = text.splitlines()
    func_stack: List[Tuple[str, int]] = []
    ready_indent = -1
    super_seen_in_ready = False
    handler_names: Dict[str, int] = {}
    for i, raw in enumerate(lines, start=1):
        tabs, body = _leading_tabs(raw)
        stripped = body.strip()
        fm = _RE_FUNC.match(raw)
        if fm:
            func_stack.append((fm.group(2), len(fm.group(1))))
            if fm.group(2).startswith("_on_") or fm.group(2).startswith("on_"):
                handler_names[fm.group(2)] = handler_names.get(fm.group(2), 0) + 1
            if fm.group(2) == "_ready":
                ready_indent = len(fm.group(1))
                super_seen_in_ready = False
            continue
        if not func_stack:
            continue
        while func_stack and tabs <= func_stack[-1][1] and stripped:
            func_stack.pop()
        if not func_stack:
            continue
        cur_func, _cur_indent = func_stack[-1]
        if stripped == "":
            continue
        if cur_func == "_ready":
            if "add_child(" in raw:
                findings.append({"rule": "LIFECYCLE_ADD_CHILD_IN_READY", "severity": _SEVERITY["LIFECYCLE_ADD_CHILD_IN_READY"],
                                 "file": str(path), "line": i,
                                 "message": "add_child(...) внутри _ready() -> 'Parent node is busy setting up children' (п.4.2)"})
            if _RE_SUPER_READY.search(raw):
                super_seen_in_ready = True
            if super_seen_in_ready and ready_indent >= 0 and tabs > ready_indent:
                if _RE_CONNECT.search(raw):
                    findings.append({"rule": "CONNECT_AFTER_SUPER", "severity": _SEVERITY["CONNECT_AFTER_SUPER"],
                                     "file": str(path), "line": i,
                                     "message": "connect(...) после super._ready() внутри _ready() - подключение сигналов должно идти до super (п.4.3)"})
                elif "=" in raw and "==" not in raw and not stripped.startswith(("return", "pass", "func ", "if ", "for ", "while ", "match ", "#", "@", "signal ")):
                    findings.append({"rule": "SUPER_READY_ORDER", "severity": _SEVERITY["SUPER_READY_ORDER"],
                                     "file": str(path), "line": i,
                                     "message": "инициализация параметра после super._ready() в _ready() - значение читается базовой инициализацией до патча (п.4.3)"})
        if cur_func == "_unhandled_input" and _RE_GLOBAL_KEY.search(raw) and not _RE_SET_INPUT_HANDLED.search(raw):
            findings.append({"rule": "INPUT_UNHANDLED_NO_HANDLED", "severity": _SEVERITY["INPUT_UNHANDLED_NO_HANDLED"],
                             "file": str(path), "line": i,
                             "message": "_unhandled_input обрабатывает глобальную клавишу паузы без set_input_as_handled() - событие не помечается обработанным (п.4.2)"})
    for name, count in handler_names.items():
        if count > 1:
            findings.append({"rule": "DUPLICATE_HANDLER_NAME", "severity": _SEVERITY["DUPLICATE_HANDLER_NAME"],
                             "file": str(path), "line": 1,
                             "message": f"обработчик {name} объявлен {count} раза в одном .gd - второй тихо переопределяет первый (п.4.3)"})
    return findings

def check_look_at_before_add_child(text: str, path: Path) -> List[Dict[str, Any]]:
    """look_at(...) у Node3D/Camera3D раньше add_child(...) того же узла - Parse Error вне дерева."""
    findings: List[Dict[str, Any]] = []
    extends_m = _RE_EXTENDS.search(text)
    extends_cls = extends_m.group(1) if extends_m else ""
    if extends_cls not in ("Node3D", "Camera3D"):
        return findings
    lines = text.splitlines()
    child_line: Dict[str, int] = {}
    for i, line in enumerate(lines, start=1):
        for nm in re.findall(r"\badd_child\s*\(\s*(\w+)", line):
            child_line.setdefault(nm, i)
    for i, line in enumerate(lines, start=1):
        m = re.search(r"(\w+)\.look_at\s*\(", line)
        if not m:
            continue
        nm = m.group(1)
        if nm in child_line and i < child_line[nm]:
            findings.append({"rule": "LOOK_AT_BEFORE_ADD_CHILD", "severity": _SEVERITY["LOOK_AT_BEFORE_ADD_CHILD"],
                             "file": str(path), "line": i,
                             "message": nm + ".look_at(...) раньше add_child(" + nm + ") - у Node3D вне дерева look_at даёт Parse Error; сначала add_child, затем look_at, или look_at_from_position (п.4.2)"})
    return findings


def check_structural(text: str, path: Path) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    lines = text.splitlines()
    inside_func = False
    for i, raw in enumerate(lines, start=1):
        tabs, body = _leading_tabs(raw)
        stripped = body.strip()
        is_top_func = stripped.startswith("func ") and tabs == 0
        clean = _comment_stripped(raw)
        if ";" in clean:
            findings.append({"rule": "STRUCT_TWO_STATEMENTS_ONE_LINE", "severity": _SEVERITY["STRUCT_TWO_STATEMENTS_ONE_LINE"],
                             "file": str(path), "line": i,
                             "message": "два оператора в одной строке через ';' (эвристика вне строк/комментариев)"})
        elif "\t" in body and re.match(r"\S.*\t\S", body):
            findings.append({"rule": "STRUCT_TWO_STATEMENTS_ONE_LINE", "severity": _SEVERITY["STRUCT_TWO_STATEMENTS_ONE_LINE"],
                             "file": str(path), "line": i,
                             "message": "два оператора в одной строке, склеенные табуляцией (эвристика: таб посреди кода после ведущих отступов)"})
        if inside_func and tabs == 0 and _RE_ZERO_INDENT_KEYWORD.match(stripped):
            findings.append({"rule": "STRUCT_ZERO_INDENT_KEYWORD", "severity": _SEVERITY["STRUCT_ZERO_INDENT_KEYWORD"],
                             "file": str(path), "line": i,
                             "message": f"оператор '{stripped.split()[0]}' на нулевом отступе внутри тела функции - потерян ведущий таб при правке строками (п.4.5)"})
        if is_top_func:
            inside_func = True
        elif tabs == 0 and stripped:
            inside_func = False
    return findings

def audit_file(p: Path, project_root: Path) -> List[Dict[str, Any]]:
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [{"rule": "FILE_UNREADABLE", "severity": "error", "file": str(p), "line": 0,
                 "message": "файл не читается"}]
    findings: List[Dict[str, Any]] = []
    if p.suffix == ".gd":
        findings += check_res_paths_gd(text, p, project_root)
        findings += check_ui_layout(text, p)
        findings += check_signals_input_lifecycle(text, p)
        findings += check_look_at_before_add_child(text, p)
        findings += check_structural(text, p)
    elif p.suffix in (".tscn", ".tres"):
        findings += check_res_paths_tscn(text, p, project_root)
    return findings

def audit_ui_flow(project_root: Optional[str] = None, target: Optional[str] = None) -> Dict[str, Any]:
    t = Path(target).resolve() if target else Path.cwd().resolve()
    if not t.exists():
        return {"ok": False, "tool": "audit_ui_flow", "error": f"target не существует: {t}"}
    root = Path(project_root).resolve() if project_root else resolve_project_root(t)
    files = collect_files(t)
    findings: List[Dict[str, Any]] = []
    for fp in files:
        findings += audit_file(fp, root)
    by_rule: Dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {"ok": True, "tool": "audit_ui_flow", "project_root": str(root), "target": str(t),
            "files_scanned": len(files), "findings_count": len(findings),
            "by_rule": by_rule, "findings": findings}

# ---------------------------------------------------------------------------
# Selftest: временный фикстур-проект с заведомо внесёнными дефектами
# ---------------------------------------------------------------------------

SELFTEST_PROJECT = """[application]
config/name="Selftest Fixtures"
"""

SELFTEST_BAD_GD = """extends Control

const MISSING = preload("res://missing/nope.gd")

var dimmer: ColorRect

func _ready():
\tset_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP)
\tself_modulate = Color(1, 1, 1, 0)
\tvar panel = PanelContainer.new()
\toffset_left = 8
\tdimmer.visible = true
\tvar label = Label.new()
\tadd_child(label)
\tvar x = 1; var y = 2
\tsuper._ready()
\tself.max_hp = 10
\tbus.connect("paused", self, "_on_paused")

func _unhandled_input(event):
\tif event.is_action_pressed("ui_cancel"):
\t\tpass

func _on_stairs_entered():
\tpass

func _on_stairs_entered():
\tpass

if _ready:
\tpass
"""

SELFTEST_BAD_GD_CANVASLAYER = """extends CanvasLayer

func _ready() -> void:
\tset_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
"""

SELFTEST_BAD_GD_LOOKAT = """extends Node3D

func _ready() -> void:
\tvar cam = Camera3D.new()
\tcam.look_at(Vector3(0, 1.3, 0.2))
\tadd_child(cam)
"""

SELFTEST_BAD_GD_TABGLUE = """extends Node

func _ready():
\tvar label = Label.new()
\tadd_child(label)
\treturn label\tif label:
\t\tpass
"""

SELFTEST_BAD_TSCN = """[gd_scene load_steps=2 format=3 uid="uid://selftest"]

[ext_resource type="Script" path="res://missing/nope.gd" id="1_bad"]
[ext_resource type="Script" path="res://scripts/clean.gd" id="2_ok"]
[ext_resource type="Script" script="res://missing/also_missing.gd" id="3_bad2"]

[node name="Root" type="Control"]
"""

SELFTEST_CLEAN_GD = """extends Node

const GOOD = preload("res://scripts/clean.gd")

func _ready() -> void:
\tvar label = Label.new()
\tlabel.text = "ok"
\tadd_child.call_deferred(label)
\tsuper._ready()
"""

def run_selftest() -> Dict[str, Any]:
    tmp = tempfile.mkdtemp(prefix="gsu_selftest_")
    root = Path(tmp)
    try:
        (root / "project.godot").write_text(SELFTEST_PROJECT, encoding="utf-8")
        (root / "scripts").mkdir()
        (root / "scenes").mkdir()
        bad_gd = root / "scripts" / "bad.gd"
        bad_canvas = root / "scripts" / "bad_canvas.gd"
        bad_lookat = root / "scripts" / "bad_lookat.gd"
        bad_tab = root / "scripts" / "bad_tab.gd"
        bad_tscn = root / "scenes" / "bad.tscn"
        clean_gd = root / "scripts" / "clean.gd"
        bad_gd.write_text(SELFTEST_BAD_GD, encoding="utf-8")
        bad_canvas.write_text(SELFTEST_BAD_GD_CANVASLAYER, encoding="utf-8")
        bad_lookat.write_text(SELFTEST_BAD_GD_LOOKAT, encoding="utf-8")
        bad_tab.write_text(SELFTEST_BAD_GD_TABGLUE, encoding="utf-8")
        bad_tscn.write_text(SELFTEST_BAD_TSCN, encoding="utf-8")
        clean_gd.write_text(SELFTEST_CLEAN_GD, encoding="utf-8")
        result = audit_ui_flow(project_root=str(root), target=str(root))
        expected_rules = {
            "RES_PATH_MISSING", "UI_ROOT_NOT_FULL_RECT", "UI_SELF_MODULATE_ALPHA_ZERO",
            "UI_NO_PROCESS_MODE_ALWAYS", "UI_SMALL_TOP_OFFSET",
            "UI_DIMMER_NO_MOUSE_FILTER_IGNORE", "UI_DIMMER_VISIBLE_INIT",
            "LIFECYCLE_ADD_CHILD_IN_READY", "INPUT_UNHANDLED_NO_HANDLED",
            "SUPER_READY_ORDER", "CONNECT_AFTER_SUPER", "DUPLICATE_HANDLER_NAME",
            "STRUCT_TWO_STATEMENTS_ONE_LINE", "STRUCT_ZERO_INDENT_KEYWORD",
            "UI_CANVAS_LAYER_ANCHOR", "LOOK_AT_BEFORE_ADD_CHILD",
        }
        found = set(result.get("by_rule", {}).keys())
        missing = sorted(expected_rules - found)
        clean_findings = [f for f in result.get("findings", []) if str(f.get("file", "")).endswith("clean.gd")]
        ok = not missing and not clean_findings and result.get("ok")
        return {"ok": ok, "tool": "selftest", "project_root": str(root),
                "files_scanned": result.get("files_scanned"), "by_rule": result.get("by_rule"),
                "missing_rules": missing, "clean_findings": clean_findings,
                "message": ("selftest OK: все правила 4.1-4.5 сработали на фикстурах, clean.gd чист"
                            if ok else "selftest FAILED: не сработали правила: " + ", ".join(missing))}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------------------
# MCP stdio (JSON-RPC 2.0, newline-delimited)
# ---------------------------------------------------------------------------

_MCP_TOOLS = [
    {"name": "audit_ui_flow", "description": "Аудит UI-вёрстки (4.1), ввода/сигналов/жизненного цикла (4.2-4.3), живых путей ресурсов (4.4) и структурного линтинга (4.5) Godot-проекта: preload/load res:// и path= res:// в [ext_resource] на диске; PRESET_FULL_RECT/self_modulate альфа 0/PROCESS_MODE_ALWAYS/offset_left/ColorRect-затемнители; add_child в _ready, _unhandled_input без set_input_as_handled, connect и порядок super._ready, дубликаты _on_-обработчиков; два оператора в одной строке и if/for/var на нулевом отступе.",
     "inputSchema": {"type": "object", "properties": {"project_root": {"type": "string"}, "target": {"type": "string"}}, "additionalProperties": True}},
    {"name": "selftest", "description": "Прогнать аудит на временном фикстур-проекте и проверить, что каждое правило 4.1-4.5 сработало хотя бы раз, а чистый файл не дал находок.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": True}},
]

def _rpc_response(_id: Any, result: Any) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": _id, "result": result}, ensure_ascii=False)

def _rpc_error(_id: Any, code: int, message: str) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": _id, "error": {"code": code, "message": message}}, ensure_ascii=False)

def _dispatch(req: Dict[str, Any]) -> Optional[str]:
    method = req.get("method")
    _id = req.get("id")
    params = req.get("params") or {}
    if method == "initialize":
        return _rpc_response(_id, {"protocolVersion": "2024-11-05",
                                   "capabilities": {"tools": {}},
                                   "serverInfo": {"name": "godot-scene-ui-audit", "version": "1.0.0"}})
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return _rpc_response(_id, {"tools": _MCP_TOOLS})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "audit_ui_flow":
            res = audit_ui_flow(project_root=args.get("project_root"), target=args.get("target"))
        elif name == "selftest":
            res = run_selftest()
        else:
            return _rpc_error(_id, -32601, "unknown tool: %s" % name)
        return _rpc_response(_id, {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}]})
    if _id is None:
        return None
    return _rpc_error(_id, -32601, "unknown method: %s" % method)

def run_mcp_stdio() -> int:
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            print(_rpc_error(None, -32700, "parse error"), flush=True)
            continue
        resp = _dispatch(req)
        if resp is not None:
            print(resp, flush=True)
    return 0

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="godot_ui_and_flow_audit",
                                     description="Аудит UI-вёрстки, ввода/сигналов, живых путей ресурсов и структурного линтинга Godot-проекта; stdio MCP-сервер (JSON-RPC 2.0).")
    parser.add_argument("--audit", nargs="?", const=".", default=None, metavar="PATH",
                        help="сканировать PATH/**/*.gd, **/*.tscn, **/*.tres (по умолчанию текущий каталог)")
    parser.add_argument("--selftest", action="store_true",
                        help="проверить все правила на временном фикстур-проекте")
    parser.add_argument("--mcp", action="store_true",
                        help="принудительно запустить stdio MCP-сервер (JSON-RPC 2.0)")
    args = parser.parse_args(argv)

    if args.selftest:
        res = run_selftest()
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.audit is not None:
        target = None if args.audit == "." else args.audit
        res = audit_ui_flow(target=target)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.mcp or not sys.stdin.isatty():
        return run_mcp_stdio()
    parser.print_help()
    return 0

if __name__ == "__main__":
    sys.exit(main())
