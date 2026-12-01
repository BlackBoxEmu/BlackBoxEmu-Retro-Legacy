#!/usr/bin/env python3
"""Dependency-free regressions for deadzone/sensitivity and nearby bug fixes."""
from __future__ import annotations

import ast
from pathlib import Path

from source_helpers import read_settings_source

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parent.parent
PASS = 0
FAIL = 0


def check(condition: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"[PASS] {label}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"[FAIL] {label}" + (f" — {detail}" if detail else ""))


def main() -> int:
    main_path = ROOT / "gui" / "main_window.py"
    main_text = read_main_window_source(ROOT, encoding="utf-8-sig")
    input_text = (ROOT / "gui" / "main_window_input.py").read_text(encoding="utf-8-sig")
    video_text = (ROOT / "gui" / "video_widgets.py").read_text(encoding="utf-8-sig")
    tree = ast.parse(main_text, filename=str(main_path))
    main_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
    methods = [
        node for node in main_class.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in {"_stick_trigger_threshold", "_stick_axis_active", "_controller_active_axis_tokens"}
    ]
    from types import SimpleNamespace
    namespace: dict[str, object] = {
        "sdl2": SimpleNamespace(
            SDL_CONTROLLER_AXIS_LEFTX=0,
            SDL_CONTROLLER_AXIS_LEFTY=1,
            SDL_CONTROLLER_AXIS_RIGHTX=2,
            SDL_CONTROLLER_AXIS_RIGHTY=3,
            SDL_CONTROLLER_AXIS_TRIGGERLEFT=4,
            SDL_CONTROLLER_AXIS_TRIGGERRIGHT=5,
        )
    }
    harness = ast.ClassDef(
        name="StickThresholdHarness",
        bases=[],
        keywords=[],
        body=methods,
        decorator_list=[],
    )
    ast.fix_missing_locations(harness)
    exec(compile(ast.Module(body=[harness], type_ignores=[]), str(main_path), "exec"), namespace)
    controller = namespace["StickThresholdHarness"]()

    controller.AXIS_DEADZONE = 12000
    controller.STICK_SENSITIVITY = 100
    default_threshold = controller._stick_trigger_threshold()
    check(default_threshold == 12000, "100% sensitivity preserves configured deadzone", str(default_threshold))
    cached_key = controller._stick_trigger_threshold_cache_key
    cached_value = controller._stick_trigger_threshold_cache_value
    check(controller._stick_trigger_threshold() == default_threshold
          and controller._stick_trigger_threshold_cache_key is cached_key
          and controller._stick_trigger_threshold_cache_value == cached_value,
          "Repeated SDL axis events reuse the cached stick threshold")

    controller.AXIS_DEADZONE = 8000
    low_zone_threshold = controller._stick_trigger_threshold()
    controller.AXIS_DEADZONE = 16000
    high_zone_threshold = controller._stick_trigger_threshold()
    check(low_zone_threshold < high_zone_threshold,
          "Increasing deadzone requires more physical stick travel",
          f"{low_zone_threshold} < {high_zone_threshold}")

    controller.AXIS_DEADZONE = 12000
    controller.STICK_SENSITIVITY = 50
    low_sensitivity_threshold = controller._stick_trigger_threshold()
    controller.STICK_SENSITIVITY = 200
    high_sensitivity_threshold = controller._stick_trigger_threshold()
    check(high_sensitivity_threshold < low_sensitivity_threshold,
          "Increasing sensitivity lowers the activation threshold",
          f"{high_sensitivity_threshold} < {low_sensitivity_threshold}")

    controller.AXIS_DEADZONE = 32768
    controller.STICK_SENSITIVITY = 50
    edge_threshold = controller._stick_trigger_threshold()
    check(edge_threshold == 32767, "Threshold respects SDL signed-axis limits", str(edge_threshold))
    check(controller._stick_axis_active(-32768, -1) and controller._stick_axis_active(32767, 1),
          "Both full-scale axis endpoints are reachable", f"threshold={edge_threshold}")

    controller.AXIS_DEADZONE = 12000
    controller.STICK_SENSITIVITY = 100
    check(controller._stick_axis_active(-12000, -1) and controller._stick_axis_active(12000, 1),
          "Positive and negative directions include the exact threshold")
    check(not controller._stick_axis_active(-11999, -1) and not controller._stick_axis_active(11999, 1),
          "Both directions stay inactive immediately inside the deadzone")
    controller.AXIS_DEADZONE = 0
    check(controller._stick_trigger_threshold() == 1,
          "Zero deadzone still uses a reachable non-zero digital threshold")
    controller.AXIS_DEADZONE = 12000
    controller.STICK_SENSITIVITY = 100
    check(controller._stick_axis_active(-12000, -1) and controller._stick_axis_active(12000, 1),
          "Restoring settings restores symmetric stick response")
    check(controller._stick_axis_active(-11000, -1, was_active=True)
          and not controller._stick_axis_active(-10000, -1, was_active=True),
          "Release hysteresis filters small boundary jitter")
    controller.TRIGGER_THRESHOLD = 16000
    check(controller._controller_active_axis_tokens(2, -12000, set()) == {"RSTICK_LEFT"}
          and controller._controller_active_axis_tokens(2, -11000, {"RSTICK_LEFT"}) == {"RSTICK_LEFT"}
          and controller._controller_active_axis_tokens(2, -10000, {"RSTICK_LEFT"}) == set(),
          "Right-stick direction also uses release hysteresis")
    controller.AXIS_DEADZONE = 32768
    controller.STICK_SENSITIVITY = 50
    check(controller._controller_active_axis_tokens(3, 32767, set()) == {"RSTICK_DOWN"},
          "Right-stick positive endpoint remains reachable")

    left_x_section = input_text.split("# Левый стик: горизонталь (Влево/Вправо).", 1)[1].split(
        "# Левый стик: вертикаль (Вверх/Вниз).", 1
    )[0]
    check("LSTICK_LEFT" in left_x_section and "LSTICK_RIGHT" in left_x_section
          and "_stick_axis_active(val, -1, st['left'])" in left_x_section
          and "_stick_axis_active(val, 1, st['right'])" in left_x_section,
          "Gameplay handles horizontal stick movement symmetrically")

    settings_text = read_settings_source(ROOT, encoding="utf-8-sig")
    check("except (TypeError, ValueError, OverflowError):" in settings_text,
          "Damaged numeric settings cannot crash integer normalization")
    check("if not isinstance(value, str):" in settings_text and "canonical.get(key, {}).get(value, value)" in settings_text,
          "Unhashable JSON values are rejected before set/dict lookup")
    check(".setToolTip(" not in settings_text,
          "Settings panel has no white hover tooltip popups; inline captions remain")

    gl_section = video_text.split("def _ensure_shader_program(self, candidate_program=None):", 1)[1].split("def _update_shader_texture(self, image):", 1)[0]
    check("program = candidate_program" in gl_section and "if program is None:" in gl_section
          and "program.removeAllShaders()" in gl_section and "program.deleteLater()" in gl_section,
          "Failed OpenGL shader setup releases its local or promoted candidate program")

    print(f"\nStick/robustness regression results: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
