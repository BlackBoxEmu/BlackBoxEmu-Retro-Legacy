#!/usr/bin/env python3
"""Focused, dependency-free source and output-routing regression tests for V1.1.4."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

from source_helpers import read_settings_source

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from source_helpers import read_main_window_source
from gui.video_modes import (
    RESOLUTION_AUTO, RESOLUTION_CHOICES_EN, RESOLUTION_CHOICES_RU,
    RESOLUTION_VIEWPORTS, normalize_resolution_mode,
)
PASS = 0
FAIL = 0


def check(ok: bool, name: str, detail: str = "") -> None:
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"[PASS] {name}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"[FAIL] {name}" + (f" — {detail}" if detail else ""))


class DummyRect:
    def __init__(self, x: int, y: int, w: int, h: int):
        self._x, self._y, self._w, self._h = x, y, w, h

    def left(self): return self._x
    def top(self): return self._y
    def width(self): return self._w
    def height(self): return self._h


def main() -> int:
    py_path = ROOT / "gui" / "main_window.py"
    py_text = read_main_window_source(ROOT, encoding="utf-8-sig")
    style_text = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig")
    tree = ast.parse(py_text, filename=str(py_path))
    video_path = ROOT / "gui" / "video_widgets.py"
    video_text = video_path.read_text(encoding="utf-8-sig")
    video_tree = ast.parse(video_text, filename=str(video_path))
    node = next((n for n in video_tree.body if isinstance(n, ast.FunctionDef) and n.name == "_fit_rect_to_aspect"), None)
    check(node is not None, "Aspect-fit helper exists")
    if node is not None:
        namespace = {"QRect": DummyRect}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(video_path), "exec"), namespace)
        fit = namespace["_fit_rect_to_aspect"]
        rect = fit(DummyRect(0, 0, 1000, 600), 4.0 / 3.0)
        check((rect.left(), rect.top(), rect.width(), rect.height()) == (100, 0, 800, 600),
              "4:3 aspect is centered without stretching", f"got {rect.width()}x{rect.height()} at {rect.left()},{rect.top()}")
        rect = fit(DummyRect(0, 0, 1000, 600), 16.0 / 9.0)
        check((rect.width(), rect.height()) == (1000, 562) and rect.top() == 19,
              "16:9 aspect is fitted to viewport", f"got {rect.width()}x{rect.height()} at y={rect.top()}")
        rect = fit(DummyRect(0, 0, 1000, 600), 999.0)
        check((rect.width(), rect.height()) == (800, 600), "Invalid core ratio safely falls back to 4:3")

    check(video_text.count("self.use_core_aspect_ratio and self.aspect_mode in (\"Исходное\", \"Native\")") == 2,
          "Both renderers gate core aspect behind an explicit opt-in")
    check(video_text.count("elif self.use_core_aspect_ratio and self.aspect_mode in (\"Исходное\", \"Native\")") == 2,
          "Core-aspect render path is shared by both renderer backends")
    check('use_core_aspect = token[0] in ("bsnes", "nestopia", "mgba")' in py_text
          and "set_use_core_aspect_ratio(use_core_aspect)" in py_text,
          "Core aspect correction is enabled for bsnes, Nestopia and mGBA while Genesis keeps its legacy path")
    bridge_py = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
    check("class _RetroGameGeometry(ctypes.Structure)" in bridge_py
          and "self.RETRO_ENVIRONMENT_SET_GEOMETRY" in bridge_py
          and "self._runtime_geometry_revision += 1" in bridge_py
          and "def get_runtime_geometry_revision(self)" in bridge_py,
          "SET_GEOMETRY payload is copied, validated, cached and exposed as a repaint revision")
    check("MAX_WIDTH = 720" in bridge_py and "MAX_HEIGHT = 576" in bridge_py
          and "self.MAX_WIDTH = 2048" in bridge_py and "self.MAX_HEIGHT = 1920" in bridge_py
          and 'hasattr(self.wrapper, "get_runtime_geometry_revision")' in bridge_py,
          "Python raises its frame-size limit only when the rebuilt HD-capable bridge is detected")
    replace_surface = py_text.split("    def _replace_video_surface(self, use_opengl):", 1)[1].split("\n    def ", 1)[0]
    check("self._video_aspect_token = None" in replace_surface,
          "Video-surface replacement invalidates per-core presentation cache",
          "reapplies Nestopia-managed Overscan/aspect after renderer switch")
    check("self._runtime_aspect_ratio = aspect" in (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig"),
          "Libretro AV geometry aspect is cached")
    check(RESOLUTION_AUTO in RESOLUTION_CHOICES_RU and "Automatic" in RESOLUTION_CHOICES_EN,
          "Resolution schema exposes one canonical automatic mode")
    check(set(RESOLUTION_VIEWPORTS) == set(RESOLUTION_CHOICES_RU) - {RESOLUTION_AUTO},
          "Resolution UI choices exactly match the logical viewport map")
    check(normalize_resolution_mode("System") == RESOLUTION_AUTO
          and normalize_resolution_mode("Системное") == RESOLUTION_AUTO,
          "Legacy System resolution values migrate to Automatic")
    check(normalize_resolution_mode("1920x1080") == "1920×1080"
          and normalize_resolution_mode("invalid") == RESOLUTION_AUTO,
          "Resolution normalization accepts legacy x and rejects unknown values safely")
    settings_py = read_settings_source(ROOT, encoding="utf-8-sig")
    check('data["resolution"] = normalize_resolution_mode' in settings_py
          and '"resolution": set(RESOLUTION_CHOICES_RU)' in settings_py,
          "Settings sanitize legacy values against visible resolution choices")
    check(video_text.count("RESOLUTION_VIEWPORTS.get(self.resolution_mode)") == 2
          and video_text.count("self.resolution_mode = normalize_resolution_mode(mode)") == 2,
          "Both renderer surfaces use the same resolution contract")
    gl_section = video_text.split("class EmulatorOpenGLWidget", 1)[1]
    check("context.aboutToBeDestroyed.connect(self._cleanup_gl_resources)" in gl_section
          and "QOpenGLContext.currentContext()" in gl_section
          and "self._destroy_shader_objects(destroy_texture=True, strict=True)" in gl_section
          and "GL_OBJECT_CLEANUP_FAILED" in gl_section,
          "OpenGL resources have a context-bound teardown path")
    check("old._cleanup_gl_resources()" in replace_surface
          and replace_surface.index("old._cleanup_gl_resources()") < replace_surface.index("self._create_video_surface(use_opengl, old.parentWidget())")
          and replace_surface.index("old.setParent(None)") > replace_surface.index("self._create_video_surface(use_opengl, old.parentWidget())"),
          "OpenGL cleanup succeeds before replacing a surface that is constructed under its final parent")
    create_surface = py_text.split("    def _create_video_surface(self, use_opengl, parent=None):", 1)[1].split("\n    def ", 1)[0]
    check("widget = cls(parent)" in create_surface,
          "Renderer surface creation avoids a temporary top-level QOpenGLWidget and its expensive WindowChangeInternal event")
    check('if data.get("game_fullscreen", False):' in settings_py
          and 'data["fullscreen"] = False' in settings_py,
          "Persisted regular/game fullscreen modes are mutually exclusive")
    overscan_method = video_text.split("    def set_overscan(self, enabled: bool):", 1)[1].split("    def ", 1)[0]
    check("self.overscan = bool(enabled)" in overscan_method
          and "self.update()" in overscan_method
          and "showFullScreen" not in overscan_method
          and "enter_immersive_fullscreen" not in overscan_method,
          "Overscan is crop-only and does not invoke any fullscreen transition")
    startup_main = (ROOT / "main.py").read_text(encoding="utf-8-sig")
    startup_entry = startup_main.split('if __name__ == "__main__":', 1)[-1]
    check("def show_initial_window_state(self):" in py_text
          and "window.show_initial_window_state()" not in startup_entry
          and "window.show()" in startup_entry
          and "self._sync_fullscreen_setting_controls(game_fullscreen=True, fullscreen=False)" in py_text
          and "self._sync_fullscreen_setting_controls(game_fullscreen=False, fullscreen=False)" in py_text,
          "Production startup uses the same direct window.show() path as V1.1.1; saved-mode helper is not used at launch")
    runtime_apply = py_text.split("    def apply_runtime_settings(self, data):", 1)[1].split(
        "    def show_initial_window_state(self):", 1
    )[0]
    startup_branch = runtime_apply.split("if not self._ui_ready:", 1)[1].split(
        "elif not self.immersive_fullscreen:", 1
    )[0]
    check("showFullScreen()" not in startup_branch and "showNormal()" not in startup_branch,
          "Settings application cannot expose a native-style window before theme installation")
    check("self.resize(900, 550)" in py_text and "self.setMinimumSize(900, 550)" in py_text,
          "Original 900x550 application window geometry is preserved")
    check("GAME_MENU_WINDOWED_QSS" in style_text
          and "compact_windowed = not fullscreen" in py_text
          and "w = 238 if compact_windowed else 264" in py_text
          and "min_h = 270 if compact_windowed else 300" in py_text,
          "Only the pause menu is compacted in windowed mode",
          "238px windowed menu (90% of original) vs 264px fullscreen menu; fullscreen metrics remain unchanged")
    standard_toggle = py_text.split("    def toggle_fullscreen(self):", 1)[1].split("    def _set_immersive_viewport", 1)[0]
    immersive_methods = py_text.split("    def enter_immersive_fullscreen(self):", 1)[1].split("    def switch_page(", 1)[0]
    check("showFullScreen()" in standard_toggle and "showNormal()" in standard_toggle and "self.resize(" not in standard_toggle
          and "showFullScreen()" in immersive_methods and "self.resize(" not in immersive_methods,
          "Full-screen transitions do not force a new size", "monitor resolution and existing full-screen sizing paths are preserved")

    check('"nestopia_aspect": "4:3"' in bridge_py, "Nestopia 4:3 aspect option is staged")
    check('"nestopia_blargg_ntsc_filter": "disabled"' in bridge_py,
          "Nestopia composite NTSC filter is disabled by frontend", "prevents composite color bleed/fringing")
    check('key == "nestopia_blargg_ntsc_filter"' in bridge_py and 'source=frontend_override' in bridge_py,
          "Effective Nestopia filter choice is logged when returned to the core")
    check('pixel_format_setter(self.RETRO_PIXEL_FORMAT_XRGB8888)' in bridge_py and 'engine=nestopia effective=XRGB8888(1)' in bridge_py,
          "Nestopia explicitly selects 32-bit pixels through the bundled bridge export", "does not rely on stale DLL containing pitch detection")
    check('option_aspect == "4:3"' in bridge_py and '"nestopia_aspect": aspect' in bridge_py and "1.15 <= ratio <= 1.50" in bridge_py,
          "Nestopia aspect follows the shared Aspect selection", "4:3 remains stable; Native uses guarded core ratio; frontend controls explicit 16:9 viewport")

    c_text = (ROOT / "bridge.c").read_text(encoding="utf-8-sig")
    check("#define FRAMEBUFFER_MAX_WIDTH  2048u" in c_text
          and "#define FRAMEBUFFER_MAX_HEIGHT 1920u" in c_text
          and "static uint32_t framebuffer[FRAMEBUFFER_MAX_WIDTH * FRAMEBUFFER_MAX_HEIGHT];" in c_text,
          "Native framebuffer capacity covers bsnes HD Mode 7 up to 2048x1920")
    check("case RETRO_ENVIRONMENT_SET_GEOMETRY:" in c_text
          and "runtime_geometry.aspect_ratio = aspect;" in c_text
          and "__declspec(dllexport)\nfloat get_runtime_aspect_ratio(void)" in c_text
          and "__declspec(dllexport)\nunsigned get_runtime_geometry_revision(void)" in c_text,
          "C-owned fallback environment also accepts geometry updates and exposes cached geometry")
    check("static int current_pixel_format = RETRO_PIXEL_FORMAT_RGB565;" in c_text,
          "Native pixel-format default restored from the Sega/SNES source")
    video_cb_body = c_text.split("static void video_cb(", 1)[1].split("/* -------------------- Windows waveOut audio", 1)[0]
    check("const size_t bytes_per_pixel = (current_pixel_format == RETRO_PIXEL_FORMAT_XRGB8888)" in c_text
          and "pitch < (size_t)width * bytes_per_pixel" in video_cb_body
          and "pitch > ((size_t)-1 / (size_t)(h - 1))" in video_cb_body
          and "frame_pixel_format = RETRO_PIXEL_FORMAT_XRGB8888;" not in c_text,
          "Video callback validates row bytes and bounded row-offset arithmetic for the negotiated pixel format")
    check("if (current_pixel_format == RETRO_PIXEL_FORMAT_RGB565)" in c_text and "else if (current_pixel_format == RETRO_PIXEL_FORMAT_XRGB8888)" in c_text,
          "Original format-negotiated native frame decoder remains intact")
    step_body = c_text.split("void step_frame(void)", 1)[1].split("void* get_frame_buffer(void)", 1)[0]
    check("InterlockedCompareExchange(&step_frame_active, 1, 0)" in step_body
          and step_body.index("InterlockedCompareExchange(&step_frame_active, 1, 0)") < step_body.index("retro_run_ptr();")
          and "InterlockedExchange(&step_frame_active, 0)" in step_body,
          "step_frame rejects overlapping/reentrant retro_run calls and releases its guard")
    audio_reset = c_text.split("static void audio_reset_resampler(void)", 1)[1].split("static void audio_close(void)", 1)[0]
    check("native_audio_rate < 8000 || native_audio_rate > 192000" in audio_reset
          and "requested_audio_rate < 8000 || requested_audio_rate > 192000" in audio_reset
          and "resample_step = (double)native_audio_rate / (double)requested_audio_rate;" in audio_reset,
          "Resampler validates native/output rates before division")
    audio_cb_body = c_text.split("static size_t audio_cb(", 1)[1].split("/* -------------------- Libretro environment/input", 1)[0]
    flush_start = audio_cb_body.index("if (produced >= audio_buffer_frames)")
    flush_end = audio_cb_body.index("audio_resample_scratch[produced * 2 + 0]", flush_start)
    full_chunk_flush = audio_cb_body[flush_start:flush_end]
    check("audio_fm_psg_balance_buffer(audio_resample_scratch, produced);" in full_chunk_flush
          and "audio_filter_buffer(audio_resample_scratch, produced);" in full_chunk_flush
          and full_chunk_flush.index("audio_filter_buffer") < full_chunk_flush.index("memcpy(audio_data[slot], audio_resample_scratch"),
          "Resampler filters and FM/PSG balance also apply to full chunks flushed inside the loop")

    bat = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii").lower()
    check("call build_bridge.bat" not in bat and "tools\\check_native_bridge_exports.py" in bat
          and "tools\\rebuild_native_bridge.py" in bat
          and "bridge.c" in bat
          and "cores\\bridge_wrapper.dll is intentionally not required here" in bat
          and "if errorlevel 1 goto :bridge_auto_rebuild" in bat
          and "if errorlevel 1 goto :bridge_recheck_failed" in bat
          and "[warning] packaging uses cores\\bridge_wrapper.dll as-is" not in bat
          and "cores\\bridge_wrapper.dll" in bat and bat.index("tools\\check_native_bridge_exports.py") < bat.index("-m pyinstaller"),
          "ONEFILE build automatically rebuilds a stale native bridge, re-verifies every export, and still hard-stops on failure")
    check("tools\\rebuild_native_bridge.py" in (ROOT / "rebuild_video_bridge.bat").read_text(encoding="ascii").lower()
          and "call build_bridge.bat" not in (ROOT / "rebuild_video_bridge.bat").read_text(encoding="ascii").lower(),
          "The retained bridge rebuild workflow calls the native compiler helper directly")

    # Startup/window-flash regression: keep imports before QApplication and use
    # the direct first-show sequence retained by V1.1.1.
    main_source = (ROOT / "main.py").read_text(encoding="utf-8-sig")
    startup_entry = main_source.split('if __name__ == "__main__":', 1)[-1]
    import_pos = startup_entry.find("from gui.main_window import MainWindow")
    app_create_pos = startup_entry.find("app = QApplication([sys.argv[0]])")
    show_pos = startup_entry.find("window.show()")
    constructor_pos = startup_entry.find("window = MainWindow()")
    check(import_pos >= 0 and app_create_pos >= 0 and import_pos < app_create_pos
          and constructor_pos >= 0 and show_pos > constructor_pos
          and "window.show_initial_window_state()" not in startup_entry,
          "Startup sequence matches V1.1.1: import, QApplication, MainWindow, direct show()",
          "error reporting remains around startup without changing the first-show path")
    py313_pos = bat.find("call :try_runtime 3.13")
    py314_pos = bat.find("call :try_runtime 3.14")
    check(py313_pos >= 0 and py314_pos > py313_pos
          and "call :try_runtime 3.12" not in bat and "call :try_runtime 3.11" not in bat,
          "ONEFILE build prefers Python 3.13 x64 and falls back only to Python 3.14 x64",
          "The fallback is considered only when 3.13 is unavailable or its pinned build environment fails validation")

    helper = (ROOT / "rebuild_video_bridge.bat").read_text(encoding="ascii").lower()
    check("cores\\bridge_wrapper.dll" in helper and "tools\\update_release_hashes.py" in helper,
          "Direct-source rebuild helper recompiles bridge and refreshes manifests")
    check(r'set "log_dir=%cd%\build\logs"' in helper and r'set "temp=%project_build_temp%"' in helper and "tools\\rebuild_native_bridge.py" in helper,
          "Direct-source rebuild logs and temporary files stay inside build\\")
    updater = (ROOT / "tools" / "update_release_hashes.py").read_text(encoding="utf-8")
    check(
        'BRIDGE_RELPATH = "cores/bridge_wrapper.dll"' in updater
        and '"bridge": BRIDGE_RELPATH' in updater
        and '"Refusing to bless changed protected core: {relpath}"' in updater
        and '"Refusing to bless changed protected PE file: {relpath}"' in updater
        and 'CORE_MANIFEST = ROOT / "config" / "core_manifest.json"' in updater
        and 'PE_MANIFEST = ROOT / "release" / "BINARY_SHA256_2026-12-01.txt"' in updater,
        "Hash refresh updates both bridge manifests and protects all other core/PE baselines",
    )

    inventory_updater = (ROOT / "tools" / "update_release_hashes.py").read_text(encoding="utf-8")
    preflight = (ROOT / "tools" / "release_preflight.py").read_text(encoding="utf-8")
    component_map = preflight.split("component_mapping = {", 1)[-1].split("}", 1)[0]
    check('"config/settings.json"' not in inventory_updater and '"config/settings.json"' not in component_map,
          "Mutable project settings are excluded from immutable native component hashes")

    print(f"\nVideo-fix regression results: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
