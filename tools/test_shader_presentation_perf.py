#!/usr/bin/env python3
"""Regression checks for the xBRZ shader's hot path, without needing a GPU."""
from pathlib import Path
import math
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SHADER = (ROOT / "shaders" / "xBRZ freescale.glsl").read_text(encoding="utf-8")
MAIN = (ROOT / "gui" / "video_widgets.py").read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        print(f"FAIL: {message}")
        raise SystemExit(1)
    print(f"PASS: {message}")


require("return c * c * q;" in SHADER and "pow(c, vec3(2.2))" not in SHADER,
        "xBRZ input gamma conversion avoids per-neighbour pow()")
require("pow(max(c, vec3(0.0)), vec3(1.0 / 2.2))" in SHADER,
        "output gamma conversion clamps approximate-linear output before pow()")

# The shader approximation is c^2 * q(c), evaluated by Horner's method.
coefficients = (0.5205132161, 1.40763377, -2.46018877, 2.88669744, -1.82862244, 0.47396679)
max_error = 0.0
for index in range(10001):
    c = index / 10000.0
    q = coefficients[-1]
    for coefficient in reversed(coefficients[:-1]):
        q = q * c + coefficient
    approximate = c * c * q
    max_error = max(max_error, abs(approximate - math.pow(c, 2.2)))
require(max_error < 0.00011, f"gamma approximation max absolute error {max_error:.8f} < 0.00011")

# Source-level control-flow check: do not clear a framebuffer before computing the
# target rectangle; clear only if no frame or the final quad leaves letterbox bars.
class_start = MAIN.index("class EmulatorOpenGLWidget")
paint_start = MAIN.index("    def paintGL(self):", class_start)
paint_end = len(MAIN)
paint = MAIN[paint_start:paint_end]
require("if not has_frame:" in paint and "self._clear_shader_framebuffer()" in paint,
        "empty shader surface is still cleared safely before first frame")
require("if target_rect != self.rect():" in paint and paint.index("target_rect = area") < paint.index("if target_rect != self.rect():"),
        "full-screen shader pass skips redundant framebuffer clear after target geometry is resolved")
print("Shader presentation performance regression checks: 5 passed, 0 failed")

# Comment stripping must not interpret slashes inside quoted shader include paths
# as a // comment, and it must preserve the original line structure.
sys.path.insert(0, str(ROOT))
from gui.shader_manager import ShaderManager
shader_source = """#include "path//with//slashes.glsl" // real line comment
uniform sampler2D u_texture; /* block comment
with a line break */
void main() { gl_FragColor = texture2D(u_texture, vec2(0.0)); }
"""
clean_shader_source = ShaderManager._strip_comments(shader_source)
require('#include "path//with//slashes.glsl"' in clean_shader_source,
        "quoted // in a shader include path is preserved")
require("real line comment" not in clean_shader_source and "block comment" not in clean_shader_source,
        "actual line and block comments are removed")
require(clean_shader_source.count("\n") == shader_source.count("\n"),
        "comment stripping preserves source line breaks")
require("void main()" in clean_shader_source,
        "tokens separated by comments remain valid shader tokens")

saves_source = (ROOT / "gui" / "style_saves.py").read_text(encoding="utf-8-sig")
require(saves_source.count("BLACKBOX_SAVES_QSS =") == 1,
        "Save-page stylesheet has one final composition assignment")
require("+ SAVE_PAGE_ACTION_PALETTE_QSS" in saves_source,
        "compact Save-page action palette remains intentionally last")

# Bounded shader caches evict the least-recently-used entry, not simply the oldest insert.
lru = ShaderManager(str(ROOT))
lru._bounded_cache_put(lru._source_cache, "old", "old-value", 2)
lru._bounded_cache_put(lru._source_cache, "recent", "recent-value", 2)
require(lru._bounded_cache_get(lru._source_cache, "old") == "old-value",
        "shader cache hit returns the original cached value")
lru._bounded_cache_put(lru._source_cache, "new", "new-value", 2)
require("old" in lru._source_cache and "recent" not in lru._source_cache
        and list(lru._source_cache) == ["old", "new"],
        "shader cache evicts the least-recently-used entry")
