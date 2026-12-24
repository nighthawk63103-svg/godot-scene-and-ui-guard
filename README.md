[English](README.md) | [Русский](README.ru.md)

# godot-scene-and-ui-guard

A DeepSeek Harness plugin package that audits a Godot 4.8 project's UI layout,
input routing, signals/lifecycle, live resource paths and structural linting of
GDScript. It lives in its own folder and works in any project: it only reads
your scripts, scenes and resources and never edits anything (the one exception
is --selftest, which writes a small fixture project into a temp directory).

## What it checks

Rules map to sections 4.1-4.5 of the development retrospective in the consuming
project (00_PROJECT_MANAGEMENT/DEV_RETROSPECTIVE_REPORT.md). The package is
project-agnostic: it does not know or mention any specific game.

- 4.4 live resource paths: every preload("res://...") / load("res://...") in .gd
  and every path="res://..." (and script="res://...") in [ext_resource] of
  .tscn/.tres must exist on disk relative to the project root (the directory
  that holds project.godot above the audited path). Rule RES_PATH_MISSING,
  severity error.
- 4.1 UI layout: .gd scripts that build UI (Control / PanelContainer / ColorRect
  / ProgressBar / CanvasLayer tokens) are checked for common defects - root
  screen without PRESET_FULL_RECT, self_modulate with alpha 0 on a root
  Control/HUD, pause/menu PanelContainer without PROCESS_MODE_ALWAYS,
  offset_left < 16 on top blocks, ColorRect dimmers without MOUSE_FILTER_IGNORE
  or without visible = false at init.
- 4.2-4.3 signals, input, lifecycle: add_child(...) inside _ready() ("Parent
  node is busy"), _unhandled_input handling global pause keys (ui_cancel /
  KEY_SPACE / KEY_ESCAPE) without set_input_as_handled(), parameter init and
  connect(...) placed after super._ready() inside _ready(), duplicate func
  _on_* handler names in one .gd.
- 4.5 structural linting: two statements on one line (joined by ";" or glued
  with a tab), and if/for/elif/var/while/match at zero indent inside a function
  body (lost leading tab after string-based edits).

## Install in one minute

1. Open the Plugins page in DeepSeek Harness (side panel, profile plugins).
2. Click + Add plugin.
3. Type the local folder path into the "package or address" field:
   ~/godot-scene-and-ui-guard
4. Confirm. DeepSeek Harness copies the folder into your profile and reads
   plugin.json: the three skills (godot-ui-layout-guard,
   godot-signal-input-guard, godot-resource-path-validator), the slash command
   /audit-ui-flow, and the stdio MCP server godot-scene-ui-audit
   (python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --mcp).
5. Open the plugin page and check that the skills and the command are listed.

The plugin does not need .dsh-plugin/index.json for a local install - that file
is only for the marketplace listing.

## Commands and skills

| Command | What it does |
|---|---|
| /audit-ui-flow | Audits the project: python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit (default the current directory, or --audit <path>). |

| Skill | What it covers |
|---|---|
| godot-ui-layout-guard | Section 4.1 UI layout heuristics. |
| godot-signal-input-guard | Sections 4.2-4.3 input routing, signals and lifecycle. |
| godot-resource-path-validator | Section 4.4 live resource paths on disk. |

The MCP server exposes two tools over stdio JSON-RPC 2.0: audit_ui_flow and
selftest. audit_ui_flow takes optional project_root (the directory with
project.godot; auto-detected by walking up from target) and target (path to
scan; default: current directory).

## Running stand-alone

```bash
python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit GAME    # scan GAME/**/*.gd,.tscn,.tres
python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --selftest    # all rules on a temp fixture project
```

Output is JSON: ok, project_root, target, files_scanned, findings_count,
by_rule (per-rule counts) and findings (list of {rule, severity, file, line,
message}). Severity error is only used for RES_PATH_MISSING; everything else is
a warning - the 4.1-4.5 checks are text heuristics and can have false
positives, so each finding needs a short context check before editing.

## Selftest

--selftest builds a small fixture project in a temp directory (a project.godot,
scripts/bad.gd and scripts/bad_tab.gd with one deliberate defect per rule,
scenes/bad.tscn with a dead ext_resource path, and scripts/clean.gd that must
produce no findings) and checks that every rule fired at least once while
clean.gd stayed clean. It is the acceptance test for this package.

## Boundaries

- Read-only: the package never edits the audited project. Script fixes belong
  to the consuming project's post-write hooks, not to this package.
- Heuristics, not a Godot parse: the 4.1-4.5 checks are deliberately
  conservative text rules; see tools/README.md for the exact heuristic of each
  rule before trusting a warning.
- Does not touch .env, 00_PROJECT_MANAGEMENT/ or 08_AI_ORCHESTRATION/ in the
  consuming project - outside the package's scope.
- The package has no knowledge of any specific game; paths are relative
  (${PLUGIN_ROOT}) and the project root is found from project.godot.
