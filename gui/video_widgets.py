"""Video presentation widgets for BlackBoxEmu.

This module owns the QWidget and QOpenGLWidget render surfaces. MainWindow
coordinates renderer lifecycle, input routing and application settings; the
render widgets own frame presentation, shader resources and OpenGL teardown.
"""

import ctypes
import os
import sys
import time

from PyQt5.QtCore import Qt, QTimer, QRect
from PyQt5.QtGui import (
    QImage, QPainter, QColor, QOpenGLContext, QOpenGLShader,
    QOpenGLShaderProgram, QOpenGLTexture, QOpenGLBuffer,
    QOpenGLVertexArrayObject,
)
from PyQt5.QtWidgets import QWidget, QOpenGLWidget

from gui.video_modes import (
    RESOLUTION_AUTO, RESOLUTION_VIEWPORTS, normalize_resolution_mode,
)
from gui.shader_manager import ShaderManager




def _fit_rect_to_aspect(area, aspect_ratio):
    """Fit a video rect into an area without stretching the source image."""
    area_w = max(1, int(area.width()))
    area_h = max(1, int(area.height()))
    try:
        ratio = float(aspect_ratio)
    except (TypeError, ValueError):
        ratio = 4.0 / 3.0
    if not 0.5 <= ratio <= 3.0:
        ratio = 4.0 / 3.0

    if (area_w / float(area_h)) > ratio:
        target_h = area_h
        target_w = max(1, int(round(target_h * ratio)))
    else:
        target_w = area_w
        target_h = max(1, int(round(target_w / ratio)))

    x = int(area.left()) + (area_w - target_w) // 2
    y = int(area.top()) + (area_h - target_h) // 2
    return QRect(x, y, target_w, target_h)


_FIXED_ASPECT_RATIOS = {
    "10:9": 10.0 / 9.0,
    "3:2": 3.0 / 2.0,
    "16:10": 16.0 / 10.0,
}


def _aspect_ratio_for_mode(mode, source_width, source_height):
    """Resolve shared presentation modes to display aspect ratios.

    1:1 PAR means square source pixels, so its display ratio follows the
    current native framebuffer dimensions instead of forcing a square image.
    This is essential for both 160x144 GB/GBC and 240x160 GBA frames.
    """
    mode = str(mode or "")
    if mode == "1:1 PAR":
        width = max(1, int(source_width))
        height = max(1, int(source_height))
        return width / float(height)
    return _FIXED_ASPECT_RATIOS.get(mode)


def _fit_rect_to_aspect_scaled(area, aspect_ratio, source_width, source_height, scale_factor=None):
    """Fit a requested display aspect; explicit 1x-4x scales remain bounded.

    Automatic scale fills the largest centered rectangle of the requested DAR.
    Explicit scale starts from the native frame width and adjusts destination
    height to the selected display aspect, then shrinks only when the viewport
    cannot contain it. Source pixels are never cropped by this helper.
    """
    if scale_factor is None:
        return _fit_rect_to_aspect(area, aspect_ratio)

    area_w = max(1, int(area.width()))
    area_h = max(1, int(area.height()))
    source_width = max(1, int(source_width))
    target_w = max(1, int(round(source_width * float(scale_factor))))
    target_h = max(1, int(round(target_w / float(aspect_ratio))))
    fit = min(1.0, area_w / float(target_w), area_h / float(target_h))
    target_w = max(1, int(round(target_w * fit)))
    target_h = max(1, int(round(target_h * fit)))
    x = int(area.left()) + (area_w - target_w) // 2
    y = int(area.top()) + (area_h - target_h) // 2
    return QRect(x, y, target_w, target_h)


class EmulatorQtWidget(QWidget):
    """PyQt5/QPainter video surface."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.frame_image = None
        self._last_target_rect = QRect(self.rect())
        # QImage may wrap the bridge's immutable bytes without taking ownership.
        # Keep that exact buffer alive until the next frame replaces the image.
        self._frame_bytes_keepalive = None
        self.keep_aspect_ratio = False
        # Libretro frame geometry is native content and may legitimately vary
        # between 256/320/512-wide and 224/240/448-line modes. Never resample
        # the source frame into a fake 320x224 canvas before presentation:
        # doing so introduces nearest-neighbour phase bands during scrolling.
        self._native_frame_size = (0, 0)
        self.overscan = False
        self.overscan_core_managed = False
        self.scale_mode = "Автоматически"
        self.aspect_mode = "Исходное"
        self.content_aspect_ratio = 4.0 / 3.0
        self.use_core_aspect_ratio = False
        self.integer_scaling = False
        self.filtering = False
        self.vsync = False
        self._vsync_wgl_interval = None
        self._vsync_effective = None
        self._vsync_matches_request = None
        self._last_vsync_apply_ok = False
        self._vsync_apply_attempted = False
        self.resolution_mode = "Автоматически"
        self.immersive_fullscreen = False
        self.selected_state_slot = 1
    def set_keep_aspect_ratio(self, keep: bool):
        """Переключает режим сохранения пропорций (для Fullscreen)"""
        self.keep_aspect_ratio = keep
        self.update()

    def set_overscan(self, enabled: bool):
        """Enable the common Overscan setting without changing native frame storage."""
        self.overscan = bool(enabled)
        self.update()

    def set_overscan_core_managed(self, enabled: bool):
        """Use the active Nestopia core's pixel masks instead of cropping twice in Qt."""
        self.overscan_core_managed = bool(enabled)
        self.update()

    def set_aspect_mode(self, mode: str):
        """Select display geometry without modifying the native source frame."""
        self.aspect_mode = str(mode or "Исходное")
        self.update()

    def set_content_aspect_ratio(self, ratio: float):
        """Use the active core's video aspect, not the raw pixel dimensions."""
        try:
            value = float(ratio)
        except (TypeError, ValueError):
            value = 4.0 / 3.0
        self.content_aspect_ratio = value if 0.5 <= value <= 3.0 else (4.0 / 3.0)
        self.update()

    def set_use_core_aspect_ratio(self, enabled: bool):
        """Apply core display-aspect geometry only when explicitly enabled."""
        self.use_core_aspect_ratio = bool(enabled)
        self.update()

    @staticmethod
    def _wgl_proc_invalid(addr):
        try:
            value = int(addr) if addr else 0
        except (TypeError, ValueError):
            return True
        return value in (0, 1, 2, 3, ctypes.c_void_p(-1).value)

    def _apply_wgl_swap_interval(self):
        """Apply WGL_EXT_swap_control and keep requested/effective state distinct."""
        self._vsync_apply_attempted = True
        self._last_vsync_apply_ok = False
        self._vsync_wgl_interval = None
        self._vsync_effective = None
        self._vsync_matches_request = None
        if sys.platform != "win32":
            return False
        try:
            opengl32 = ctypes.windll.opengl32
            get_proc = opengl32.wglGetProcAddress
            get_proc.argtypes = [ctypes.c_char_p]
            get_proc.restype = ctypes.c_void_p
            swap_addr = get_proc(b"wglSwapIntervalEXT")
            if self._wgl_proc_invalid(swap_addr):
                return False
            fn_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int)
            swap_interval = fn_type(swap_addr)
            requested = 1 if self.vsync else 0
            call_ok = bool(swap_interval(requested))
            # Per WGL_EXT_swap_control, interval 0 disables synchronization;
            # positive intervals synchronize swaps to one or more refreshes.
            # Query state separately from whether the setter call succeeded.
            get_addr = get_proc(b"wglGetSwapIntervalEXT")
            if not self._wgl_proc_invalid(get_addr):
                get_type = ctypes.WINFUNCTYPE(ctypes.c_int)
                self._vsync_wgl_interval = int(get_type(get_addr)())
                self._vsync_effective = self._vsync_wgl_interval > 0
                self._vsync_matches_request = (self._vsync_wgl_interval == requested)
            self._last_vsync_apply_ok = bool(
                call_ok and self._vsync_matches_request is not False
            )
            return self._last_vsync_apply_ok
        except (AttributeError, OSError, TypeError, ValueError) as exc:
            self._last_vsync_apply_ok = False
            self._vsync_wgl_interval = None
            self._vsync_effective = None
            self._vsync_matches_request = None
            if sys.stdout is not None:
                try:
                    print(f"[VSYNC] WGL swap-interval application failed: {exc!r}")
                    sys.stdout.flush()
                except Exception:
                    pass
            return False

    def set_vsync(self, enabled: bool):
        self.vsync = bool(enabled)
        self._vsync_apply_attempted = False
        self._last_vsync_apply_ok = False
        self._vsync_wgl_interval = None
        self._vsync_effective = None
        self._vsync_matches_request = None
        # VSync is applied only to the already-created live WGL context.
        # Never alter QSurfaceFormat/pixel format at runtime.
        made_current = False
        try:
            if hasattr(self, "context") and self.context() is not None:
                self.makeCurrent()
                made_current = True
                applied = self._apply_wgl_swap_interval()
                if sys.stdout is not None:
                    print(
                        f"[VSYNC] toggle mode={'ON' if self.vsync else 'OFF'} "
                        f"requested_interval={1 if self.vsync else 0} "
                        f"wgl_interval={self._vsync_wgl_interval if self._vsync_wgl_interval is not None else 'unknown'} "
                        f"wgl_effective={'ON' if self._vsync_effective else 'OFF' if self._vsync_effective is False else 'unknown'} "
                        f"wgl_apply={'ok' if applied else 'failed'}"
                    )
                    sys.stdout.flush()
        except Exception as exc:
            if sys.stdout is not None:
                try:
                    print(
                        f"[VSYNC] toggle mode={'ON' if self.vsync else 'OFF'} "
                        f"requested_interval={1 if self.vsync else 0} wgl_interval=unknown "
                        f"wgl_effective=unknown wgl_apply=failed error={exc!r}"
                    )
                    sys.stdout.flush()
                except Exception:
                    pass
        finally:
            if made_current:
                try:
                    self.doneCurrent()
                except Exception as exc:
                    if sys.stdout is not None:
                        try:
                            print(f"[VSYNC] doneCurrent failed: {exc!r}")
                            sys.stdout.flush()
                        except Exception:
                            pass
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update()
        # Overlay labels are children of the video surface.  QMainWindow's
        # resizeEvent can run before the child has received its final size, so
        # schedule one geometry refresh after Qt completes the resize pass.
        window = self.window()
        if hasattr(window, "_update_video_overlays_position"):
            QTimer.singleShot(0, window._update_video_overlays_position)

    def set_integer_scaling(self, enabled: bool):
        self.integer_scaling = bool(enabled)
        self.update()

    def set_filtering(self, enabled: bool):
        """Enable/disable filtered presentation scaling only."""
        self.filtering = bool(enabled)
        self.update()

    def set_scale(self, mode: str):
        """Apply the GUI scale setting to the destination rectangle only.
        The libretro/QImage framebuffer remains at its native core-reported size.
        """
        self.scale_mode = str(mode or "Автоматически")
        self.update()

    def set_resolution(self, mode: str):
        """Store the selected logical fullscreen viewport size.
        It only stores the logical fullscreen viewport size; PyQt5 paints the frame.
        """
        self.resolution_mode = normalize_resolution_mode(mode)
        if os.environ.get("BBE_VIDEO_DIAGNOSTIC") == "1":
            print(f"[VIDEO TEST] Resolution setting: {self.resolution_mode.replace(chr(215), 'x')}")
        self.update()

    def set_immersive_fullscreen(self, enabled: bool):
        self.immersive_fullscreen = bool(enabled)
        self.updateGeometry()
        self.update()

    def mousePressEvent(self, event):
        # The game surface owns mouse events in fullscreen. Explicitly activate
        # the top-level window so mouse interaction remains live there.
        window = self.window()
        try:
            window.activateWindow()
            window.setFocus(Qt.MouseFocusReason)
        except Exception:
            window.setFocus()
        self.setFocus(Qt.MouseFocusReason)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            window = self.window()
            if hasattr(window, "immersive_fullscreen"):
                if window.immersive_fullscreen:
                    window.exit_immersive_fullscreen()
                else:
                    window.enter_immersive_fullscreen()
                event.accept()
                return
        event.ignore()

    def begin_new_content_frame(self):
        """Avoid repainting the previous game's image while the new first frame is prepared."""
        self.frame_image = None
        self._frame_bytes_keepalive = None
        self._native_frame_size = (0, 0)
        self._last_target_rect = QRect(self.rect())
        self.update()

    def update_frame(self, frame_bytes, width, height):
        if not frame_bytes or width <= 0 or height <= 0:
            return

        # Preserve the exact frame geometry supplied by the libretro core.
        # Pre-scaling 256x224 content to 320x224 with FastTransformation creates
        # uneven column replication; during horizontal scrolling those columns
        # appear as moving vertical shimmer/banding. The frontend should scale
        # only once at the final presentation stage.
        source = QImage(
            frame_bytes, width, height, width * 4, QImage.Format_ARGB32
        )
        # Install the image while the previous keepalive still owns the previous
        # backing bytes; the local frame_bytes reference owns the new bytes until
        # the new keepalive is assigned below.
        self.frame_image = source
        self._frame_bytes_keepalive = frame_bytes
        self._native_frame_size = (source.width(), source.height())
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, bool(self.filtering))
        painter.fillRect(self.rect(), QColor(15, 15, 20))

        if not self.frame_image or self.frame_image.isNull():
            painter.end()
            return

        # IMPORTANT: Resolution is a logical fullscreen viewport, not a
        # QWidget/window resize. PyQt5 paints the frame inside this widget.
        # This avoids resize/showFullScreen feedback loops and works on any
        # monitor size/aspect ratio.
        area = self.rect()
        if self.immersive_fullscreen and self.resolution_mode != RESOLUTION_AUTO:
            logical = RESOLUTION_VIEWPORTS.get(self.resolution_mode)
            if logical:
                lw, lh = logical
                # Resolution is a target viewport size in fullscreen.
                # Keep that size when it fits; only scale it down when the
                # physical monitor is smaller. Never upscale a smaller
                # requested resolution to the whole monitor.
                fit = min(1.0, self.width() / lw, self.height() / lh)
                vw = max(1, int(round(lw * fit)))
                vh = max(1, int(round(lh * fit)))
                vx = (self.width() - vw) // 2
                vy = (self.height() - vh) // 2
                area = QRect(vx, vy, vw, vh)
                if os.environ.get("BBE_VIDEO_DIAGNOSTIC") == "1":
                    print(f"[VIDEO TEST] Fullscreen widget={self.width()}x{self.height()} target={lw}x{lh} viewport={vw}x{vh} offset={vx},{vy}")

        area_w, area_h = area.width(), area.height()
        target_rect = area
        source_w = max(1, int(self.frame_image.width()))
        source_h = max(1, int(self.frame_image.height()))
        scale_map = {"1x": 1, "2x": 2, "3x": 3, "4x": 4}
        factor = scale_map.get(self.scale_mode)

        if (self.integer_scaling and self.aspect_mode == "Исходное"
                and not self.use_core_aspect_ratio):
            fit_factor = min(area_w // source_w, area_h // source_h)
            fit_factor = max(1, fit_factor)
            if factor is not None:
                fit_factor = max(1, min(factor, fit_factor))
            w = source_w * fit_factor
            h = source_h * fit_factor
            x = area.left() + (area_w - w) // 2
            y = area.top() + (area_h - h) // 2
            target_rect = QRect(x, y, w, h)

        elif self.aspect_mode == "16:9 Растянуть":
            target_rect = area

        elif self.aspect_mode == "16:9 Сохранить пропорции":
            w = area_w
            h = int(round(w * 9 / 16))
            if h > area_h:
                h = area_h
                w = int(round(h * 16 / 9))
            x = area.left() + (area_w - w) // 2
            y = area.top() + (area_h - h) // 2
            target_rect = QRect(x, y, max(1, w), max(1, h))

        elif self.aspect_mode in ("1:1 PAR", "10:9", "3:2", "16:10"):
            # Shared frontend DAR modes. 1:1 PAR uses the current source
            # framebuffer dimensions; the other modes use their fixed DAR.
            aspect_ratio = _aspect_ratio_for_mode(self.aspect_mode, source_w, source_h)
            target_rect = _fit_rect_to_aspect_scaled(
                area, aspect_ratio, source_w, source_h, factor
            )

        elif self.aspect_mode == "4:3":
            if self.scale_mode == "Автоматически":
                w = area_w
                h = int(round(w * 3 / 4))
                if h > area_h:
                    h = area_h
                    w = int(round(h * 4 / 3))
            elif factor is not None:
                w = source_w * factor
                h = int(round(w * 3 / 4))
                if w > area_w or h > area_h:
                    fit = min(area_w / source_w, area_h / (source_w * 3 / 4))
                    if fit > 0:
                        w = max(1, int(source_w * fit))
                        h = max(1, int(round(w * 3 / 4)))
            else:
                w = area_w
                h = int(round(w * 3 / 4))
                if h > area_h:
                    h = area_h
                    w = int(round(h * 4 / 3))
            x = area.left() + (area_w - w) // 2
            y = area.top() + (area_h - h) // 2
            target_rect = QRect(x, y, max(1, w), max(1, h))

        elif self.use_core_aspect_ratio and self.aspect_mode in ("Исходное", "Native"):
            # Keep the source geometry's display aspect in both windowed and
            # fullscreen modes. The core's ratio accounts for non-square console
            # pixels (e.g. NES 256x240 presented as a 4:3 TV image).
            if factor is None:
                if self.integer_scaling:
                    # Preserve integer vertical scaling where possible while
                    # correcting the horizontal display aspect supplied by the
                    # core (SNES pixels are not necessarily square on a TV).
                    display_ratio = float(self.content_aspect_ratio)
                    integer_factor = min(
                        area_h // source_h,
                        int(area_w // max(1.0, source_h * display_ratio)),
                    )
                    integer_factor = max(1, integer_factor)
                    target_h = source_h * integer_factor
                    target_w = max(1, int(round(target_h * display_ratio)))
                    if target_w > area_w or target_h > area_h:
                        target_rect = _fit_rect_to_aspect(area, display_ratio)
                    else:
                        target_rect = QRect(
                            area.left() + (area_w - target_w) // 2,
                            area.top() + (area_h - target_h) // 2,
                            target_w, target_h,
                        )
                else:
                    target_rect = _fit_rect_to_aspect(area, self.content_aspect_ratio)
            else:
                target_h = source_h * factor
                target_w = max(1, int(round(target_h * self.content_aspect_ratio)))
                fit = min(1.0, area_w / float(target_w), area_h / float(target_h))
                target_w = max(1, int(round(target_w * fit)))
                target_h = max(1, int(round(target_h * fit)))
                x = area.left() + (area_w - target_w) // 2
                y = area.top() + (area_h - target_h) // 2
                target_rect = QRect(x, y, target_w, target_h)

        elif self.scale_mode == "Автоматически":
            if self.immersive_fullscreen:
                img_size = self.frame_image.size()
                img_size.scale(area.size(), Qt.KeepAspectRatio)
                x = area.left() + (area_w - img_size.width()) // 2
                y = area.top() + (area_h - img_size.height()) // 2
                target_rect = QRect(x, y, img_size.width(), img_size.height())
            else:
                target_rect = area

        elif factor is not None:
            w = source_w * factor
            h = source_h * factor
            if w > area_w or h > area_h:
                fit = min(area_w / source_w, area_h / source_h)
                if fit > 0:
                    w = max(1, int(source_w * fit))
                    h = max(1, int(source_h * fit))
            x = area.left() + (area_w - w) // 2
            y = area.top() + (area_h - h) // 2
            target_rect = QRect(x, y, w, h)

        elif self.keep_aspect_ratio:
            img_size = self.frame_image.size()
            img_size.scale(area.size(), Qt.KeepAspectRatio)
            x = area.left() + (area_w - img_size.width()) // 2
            y = area.top() + (area_h - img_size.height()) // 2
            target_rect = QRect(x, y, img_size.width(), img_size.height())

        self._last_target_rect = QRect(target_rect)
        image_to_draw = self.frame_image
        source_rect = None
        if self.overscan and not self.overscan_core_managed:
            w, h = self.frame_image.width(), self.frame_image.height()
            crop_x = max(1, int(round(w * 0.04)))
            crop_y = max(1, int(round(h * 0.04)))
            crop_w = max(1, w - (2 * crop_x))
            crop_h = max(1, h - (2 * crop_y))
            source_rect = QRect(crop_x, crop_y, crop_w, crop_h)

        if source_rect is None:
            painter.drawImage(target_rect, image_to_draw)
        else:
            # Draw directly from the original image; avoid allocating a cropped
            # QImage on every frame in the non-OpenGL/QPainter path.
            painter.drawImage(target_rect, image_to_draw, source_rect)
        painter.end()


class EmulatorOpenGLWidget(QOpenGLWidget):
    """PyQt5/QPainter video surface with driver-level WGL swap interval.

    Important: do NOT alter the QOpenGLWidget surface format here. The V12
    rendering path is known-good; changing pixel/depth/alpha format can cause
    presentation artifacts on some Windows drivers. VSync is applied directly
    to the current WGL context instead.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.frame_image = None
        self._last_target_rect = QRect(self.rect())
        # QImage may wrap the bridge's immutable bytes without taking ownership.
        # Keep that exact buffer alive until the next frame replaces the image.
        self._frame_bytes_keepalive = None
        self.keep_aspect_ratio = False
        # Libretro frame geometry is native content and may legitimately vary
        # between 256/320/512-wide and 224/240/448-line modes. Never resample
        # the source frame into a fake 320x224 canvas before presentation:
        # doing so introduces nearest-neighbour phase bands during scrolling.
        self._native_frame_size = (0, 0)
        self.overscan = False
        self.overscan_core_managed = False
        self.scale_mode = "Автоматически"
        self.aspect_mode = "Исходное"
        self.content_aspect_ratio = 4.0 / 3.0
        self.use_core_aspect_ratio = False
        self.integer_scaling = False
        self.filtering = False
        self.vsync = False
        self._vsync_wgl_interval = None
        self._vsync_effective = None
        self._vsync_matches_request = None
        self._last_vsync_apply_ok = False
        self._vsync_apply_attempted = False
        self.resolution_mode = "Автоматически"
        self.immersive_fullscreen = False
        self.selected_state_slot = 1
        self.shader_path = "__NONE__"
        # A shader draw failure switches to the QPainter fallback once. Do not
        # retry a known-broken GL program every frame; reset only on a successful
        # shader selection/reload or when shaders are disabled.
        self._shader_disabled_until_reload = False
        self._shader_program = None
        self._shader_texture = None
        self._shader_vbo = None
        self._shader_vao = None
        self._shader_vertex_ready = False
        self._shader_error = ""
        self._shader_params = {}
        # Explicitly initialise the native GL draw state. The previous test
        # reached the draw stage before these members existed, so the first
        # frame could abort with AttributeError instead of issuing glDrawArrays.
        self._shader_gl_ready = False
        self._shader_gl = None
        self._shader_manager = ShaderManager(getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        # Render-loop diagnostics are opt-in and do not write files by default.
        self._shader_diag_enabled = os.environ.get("BBE_SHADER_DIAGNOSTIC") == "1"
        self._shader_last_target_key = None
        self._shader_filtering_applied = None
        # Cache GL state that is stable between frames. These caches are
        # invalidated when a shader program/texture is rebuilt or settings
        # are replaced, keeping the draw path deterministic.
        self._shader_sampler_program_id = None
        self._shader_uploaded_texel_size = None
        self._shader_uploaded_texture_size = None
        # Safe switch optimization: cache only the preflight result for the
        # exact file signature while keeping the known-good draw pipeline intact.
        self._shader_probe_cache = {}
        self._shader_probe_program = None
        self._shader_probe_context_id = None
        # A new ROM can be selected while the game page's QOpenGLWidget is
        # hidden and has no live context yet. Keep its AV geometry so
        # initializeGL can allocate the shader texture before the first paint.
        self._pending_first_frame_size = None
        self._gl_cleanup_context = None
        self._gl_resources_cleaned = False
        self._gl_cleanup_in_progress = False

    def begin_new_content_frame(self):
        """Clear the previous title's frame before preparing a newly loaded game."""
        self.frame_image = None
        self._frame_bytes_keepalive = None
        self._native_frame_size = (0, 0)
        self._last_target_rect = QRect(self.rect())
        self.update()

    def _shader_log(self, message, force=False):
        # Never perform file I/O/console writes every frame unless explicitly
        # requested. The shader test used to write several lines per frame,
        # which is enough to introduce visible micro-stutter on Windows.
        if not (force or self._shader_diag_enabled):
            return
        line = f"[SHADER] {time.strftime('%H:%M:%S')} {message}"
        # Diagnostics remain visible in the console, but no diagnostic text
        # file is created or written. Shader runtime behavior is unchanged.
        print(line)

    def set_shader(self, path, params=None, force_reload=False):
        new_path = str(path or "__NONE__")
        old_path = self.shader_path
        old_params = dict(getattr(self, "_shader_params", {}) or {})
        old_shader_disabled = bool(getattr(self, "_shader_disabled_until_reload", False))
        force_reload = bool(force_reload and new_path != "__NONE__")
        path_changed = new_path != old_path or force_reload
        if force_reload:
            # A user may edit a shader in-place, retaining path, size, or even
            # a coarse-resolution timestamp. Discard every source/metadata/probe
            # cache so Scan/Save validates and compiles the current file contents.
            self._shader_probe_cache.clear()
            invalidate = getattr(self._shader_manager, "invalidate_caches", None)
            if callable(invalidate):
                invalidate()

        # Shader files are untrusted user input. Do the cheap renderer-contract
        # validation before touching the active program or path. A foreign/
        # malformed shader therefore cannot replace a working shader.
        if new_path != "__NONE__":
            validation = self._shader_manager.validate_file(new_path)
            if not validation.get("supported", False):
                self._shader_error = validation.get("reason", "unsupported shader")
                self._shader_log(
                    f"REJECT path={new_path} reason={self._shader_error}",
                    force=True,
                )
                return False

        if not path_changed:
            self._shader_error = ""
            if new_path != "__NONE__":
                info = self._shader_manager.describe(new_path)
                normalized = {}
                raw_params = params if isinstance(params, dict) else {}
                for p in info.get("parameters", ()):
                    raw = raw_params.get(p.name, p.default)
                    try:
                        value = float(raw)
                    except (TypeError, ValueError):
                        value = p.default
                    normalized[p.name] = min(p.maximum, max(p.minimum, value))
                self._shader_params = normalized
            else:
                self._shader_params = {}
            self._shader_param_values = {}
            self._shader_log(f"SET_PARAMS path={new_path}", force=True)
            self.update()
            return True

        # Disabling a shader is always safe.
        if new_path == "__NONE__":
            self.shader_path = "__NONE__"
            self._shader_disabled_until_reload = False
            self._pending_first_frame_size = None
            self._shader_params = {}
            self._shader_param_values = {}
            if self.context() is not None:
                try:
                    self.makeCurrent()
                    self._destroy_shader_objects(destroy_texture=False)
                    self.doneCurrent()
                except Exception as exc:
                    self._shader_error = str(exc)
                    try:
                        self.doneCurrent()
                    except Exception:
                        pass
            self._shader_log("DISABLED", force=True)
            self.update()
            return True

        info = self._shader_manager.describe(new_path)
        raw_params = params if isinstance(params, dict) else {}
        normalized = {}
        for p in info.get("parameters", ()):
            raw = raw_params.get(p.name, p.default)
            try:
                value = float(raw)
            except (TypeError, ValueError):
                value = p.default
            normalized[p.name] = min(p.maximum, max(p.minimum, value))

        self._shader_log(f"SET_REQUEST path={new_path}", force=True)

        # When a GL context is available, preflight compile/link the candidate
        # while the current working shader is still untouched. This is the key
        # transactional boundary: compile failure leaves the existing shader
        # active instead of destroying it first.
        if self.context() is not None:
            try:
                self.makeCurrent()
                if QOpenGLContext.currentContext() == self.context():
                    # Resolve the renderer's fixed OpenGL entry points now, while
                    # the user is choosing the shader, not during the first game
                    # frame's paintGL(). This is opportunistic: a platform/context
                    # that cannot expose these entry points must still reach the
                    # existing shader preflight/rollback path below.
                    try:
                        self._ensure_shader_gl_api()
                    except Exception as gl_api_exc:
                        self._shader_log(f"GL_API_PREWARM_DEFERRED error={gl_api_exc}", force=True)
                if not self._probe_shader_program(new_path):
                    self._shader_error = "Shader is not compatible with the current OpenGL pipeline"
                    self._shader_log(
                        f"REJECT_GL path={new_path} reason={self._shader_error}",
                        force=True,
                    )
                    self.doneCurrent()
                    self.update()
                    return False

                # The preflight program is already compiled and linked. Promote that same
                # object to the live renderer instead of compiling/linking it a second time.
                # This keeps the transactional boundary while avoiding a duplicate GUI-thread
                # driver stall on first selection of a shader. A cache hit has no candidate,
                # so _ensure_shader_program() compiles normally in that case.
                candidate_program = self._shader_probe_program
                self._shader_probe_program = None

                self.shader_path = new_path
                self._shader_disabled_until_reload = False
                self._shader_params = normalized
                self._shader_param_values = {}
                self._shader_error = ""
                self._destroy_shader_objects(destroy_texture=False)
                if self._ensure_shader_program(candidate_program=candidate_program):
                    self.doneCurrent()
                    self._shader_log(f"SET_OK path={new_path}", force=True)
                    self.update()
                    return True

                # Extremely defensive rollback if resource/attribute setup fails
                # after a successful compile/link probe. Restore the previous
                # path and parameters and try to rebuild the previous program.
                failed_error = self._shader_error or "shader program setup failed"
                self.shader_path = old_path
                self._shader_disabled_until_reload = old_shader_disabled
                self._shader_params = old_params
                self._shader_param_values = {}
                self._destroy_shader_objects(destroy_texture=False)
                if old_path != "__NONE__":
                    self._ensure_shader_program()
                self._shader_error = failed_error
                self._shader_log(
                    f"ROLLBACK path={new_path} reason={failed_error}",
                    force=True,
                )
                self.doneCurrent()
                self.update()
                return False
            except Exception as exc:
                # No exception from user shader handling is allowed to escape
                # into the Qt event loop. Keep the previous working shader.
                self._shader_error = str(exc)
                self.shader_path = old_path
                self._shader_disabled_until_reload = old_shader_disabled
                self._shader_params = old_params
                self._shader_param_values = {}
                try:
                    self._destroy_shader_objects(destroy_texture=False)
                    if old_path != "__NONE__":
                        self._ensure_shader_program()
                except Exception:
                    pass
                self._shader_log(f"SET_FAIL_ROLLBACK error={exc}", force=True)
                try:
                    self.doneCurrent()
                except Exception:
                    pass
                self.update()
                return False

        # No current GL context (e.g. very early startup): static validation has
        # already passed, so defer the real GL compile to paintGL.
        self.shader_path = new_path
        self._shader_disabled_until_reload = False
        self._shader_params = normalized
        self._shader_param_values = {}
        self._shader_error = ""
        self._shader_log(f"SET_DEFERRED path={new_path}", force=True)
        self.update()
        return True

    def _destroy_shader_objects(self, destroy_texture=True, strict=False):
        """Destroy GL-backed wrappers; strict mode keeps failed objects alive.

        Normal shader switches retain the historical best-effort behavior.
        Context teardown uses strict mode so an object that could not be freed
        is not silently dereferenced before the surface replacement is aborted.
        """
        self._shader_vertex_ready = False
        self._shader_last_target_key = None
        self._shader_filtering_applied = None
        self._shader_uniform_locations = {}
        self._shader_param_values = {}
        self._shader_sampler_program_id = None
        self._shader_uploaded_texel_size = None
        self._shader_uploaded_texture_size = None
        self._shader_info_cache = {"parameters": (), "executable": False}
        object_names = ["_shader_vao", "_shader_vbo"]
        if destroy_texture:
            object_names.append("_shader_texture")
        cleanup_errors = []
        for obj_name in object_names:
            obj = getattr(self, obj_name, None)
            if obj is None:
                continue
            try:
                obj.destroy()
            except Exception as exc:
                cleanup_errors.append(f"{obj_name}: {exc}")
                if not strict:
                    setattr(self, obj_name, None)
            else:
                setattr(self, obj_name, None)

        program = getattr(self, "_shader_program", None)
        if program is not None:
            for operation_name, operation in (
                ("release", program.release),
                ("removeAllShaders", program.removeAllShaders),
            ):
                try:
                    operation()
                except Exception as exc:
                    cleanup_errors.append(f"_shader_program.{operation_name}: {exc}")
            if not strict or not cleanup_errors:
                self._shader_program = None

        if cleanup_errors:
            self._shader_log(
                "GL_OBJECT_CLEANUP_FAILED " + "; ".join(cleanup_errors),
                force=True,
            )
            if strict:
                raise RuntimeError("OpenGL object cleanup failed: " + "; ".join(cleanup_errors))
            return False
        return True

    def _probe_shader_program(self, frag_path):
        """Compile/link a candidate shader without touching active resources.

        This is intentionally kept separate from the live renderer. Successful
        preflight results are cached by path+mtime+size for the current GL
        context, so repeatedly switching between known-good shaders avoids a
        redundant probe compile while preserving the original draw pipeline.
        """
        # A candidate is normally consumed by set_shader immediately. Dispose of an
        # unexpected leftover without treating it as a valid result for this request.
        stale_candidate = getattr(self, "_shader_probe_program", None)
        self._shader_probe_program = None
        if stale_candidate is not None:
            try:
                stale_candidate.release()
            except Exception:
                pass
            try:
                stale_candidate.removeAllShaders()
            except Exception:
                pass
            try:
                stale_candidate.deleteLater()
            except Exception:
                pass
        try:
            ctx = self.context()
            context_id = id(ctx) if ctx is not None else None
            if context_id != self._shader_probe_context_id:
                self._shader_probe_cache.clear()
                self._shader_probe_context_id = context_id

            stat = os.stat(frag_path)
            signature = (
                os.path.normcase(os.path.abspath(frag_path)),
                stat.st_mtime_ns,
                stat.st_size,
            )
            cached = self._shader_probe_cache.get(signature)
            if cached is True:
                self._shader_log(f"PROBE_CACHE_OK file={frag_path}", force=True)
                return True
            if cached is False:
                self._shader_log(f"PROBE_CACHE_REJECT file={frag_path}", force=True)
                return False

            shader_info = self._shader_manager.describe(frag_path)
            if not shader_info.get("supported", False):
                self._shader_probe_cache[signature] = False
                return False

            with open(frag_path, "r", encoding="utf-8", errors="replace") as fh:
                fragment_src = fh.read(self._shader_manager.MAX_SOURCE_BYTES)
            vertex_src = (
                "attribute vec2 a_position;\n"
                "attribute vec2 a_texcoord;\n"
                "varying vec2 v_texcoord;\n"
                "void main() { v_texcoord = a_texcoord; gl_Position = vec4(a_position, 0.0, 1.0); }\n"
            )

            probe = None
            try:
                probe = QOpenGLShaderProgram()
                if not probe.addShaderFromSourceCode(QOpenGLShader.Vertex, vertex_src):
                    self._shader_log(f"PROBE_VERTEX_FAIL file={frag_path} log={probe.log()}", force=True)
                    self._shader_probe_cache[signature] = False
                    return False
                if not probe.addShaderFromSourceCode(QOpenGLShader.Fragment, fragment_src):
                    self._shader_log(f"PROBE_FRAGMENT_FAIL file={frag_path} log={probe.log()}", force=True)
                    self._shader_probe_cache[signature] = False
                    return False
                if not probe.link():
                    self._shader_log(f"PROBE_LINK_FAIL file={frag_path} log={probe.log()}", force=True)
                    self._shader_probe_cache[signature] = False
                    return False
                self._shader_probe_cache[signature] = True
                # Keep the linked GL program alive for immediate promotion by set_shader.
                # It was built in this widget's current context and is deliberately not
                # recompiled when the candidate is committed.
                probe.setParent(self)
                self._shader_probe_program = probe
                probe = None
                self._shader_log(f"PROBE_OK file={frag_path}", force=True)
                return True
            finally:
                if probe is not None:
                    try:
                        probe.release()
                    except Exception:
                        pass
                    try:
                        probe.removeAllShaders()
                    except Exception:
                        pass
        except Exception as exc:
            self._shader_log(f"PROBE_EXCEPTION file={frag_path} error={exc}", force=True)
            return False

    def _ensure_shader_program(self, candidate_program=None):
        if self.shader_path == "__NONE__":
            return False
        if self._shader_program is not None and self._shader_vertex_ready:
            return True
        program = candidate_program
        try:
            frag_path = self.shader_path
            shader_info = self._shader_manager.describe(frag_path)
            if not shader_info.get("supported", False):
                reason = shader_info.get("reason") or "unsupported shader"
                raise RuntimeError(f"Unsupported shader: {reason}")
            with open(frag_path, "r", encoding="utf-8", errors="replace") as fh:
                fragment_src = fh.read(self._shader_manager.MAX_SOURCE_BYTES)
            self._shader_log(f"LOAD file={frag_path}")
            vertex_src = (
                "attribute vec2 a_position;\n"
                "attribute vec2 a_texcoord;\n"
                "varying vec2 v_texcoord;\n"
                "void main() { v_texcoord = a_texcoord; gl_Position = vec4(a_position, 0.0, 1.0); }\n"
            )
            if program is None:
                # No fresh preflight candidate is available (e.g. cache hit or paintGL
                # initialization). Build the program here as before.
                program = QOpenGLShaderProgram(self)
                if not program.addShaderFromSourceCode(QOpenGLShader.Vertex, vertex_src):
                    raise RuntimeError(program.log())
                self._shader_log("VERTEX_COMPILE_OK", force=True)
                if not program.addShaderFromSourceCode(QOpenGLShader.Fragment, fragment_src):
                    raise RuntimeError(program.log())
                self._shader_log("FRAGMENT_COMPILE_OK", force=True)
                if not program.link():
                    raise RuntimeError(program.log())
                self._shader_log("LINK_OK", force=True)
            else:
                # QOpenGLShaderProgram is QObject-owned after this hand-off. Its shader
                # compilation/link already succeeded in _probe_shader_program().
                program.setParent(self)
                if not program.isLinked():
                    raise RuntimeError("Preflight shader candidate is no longer linked")
                self._shader_log("PRECOMPILED_CANDIDATE_REUSED", force=True)
            self._shader_program = program
            self._shader_info_cache = shader_info
            self._shader_uniform_locations = {
                "u_texture": program.uniformLocation("u_texture"),
                "u_texelSize": program.uniformLocation("u_texelSize"),
                "u_textureSize": program.uniformLocation("u_textureSize"),
            }
            for param in shader_info.get("parameters", ()):
                self._shader_uniform_locations[param.name] = program.uniformLocation(param.name)
            self._shader_vbo = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
            if not self._shader_vbo.create():
                raise RuntimeError("shader VBO create failed")
            self._shader_vbo.bind()
            self._shader_vbo.allocate(4 * 4 * 4)
            self._shader_vao = QOpenGLVertexArrayObject(self)
            if self._shader_vao.create():
                self._shader_vao.bind()
            if not self._shader_program.bind():
                raise RuntimeError("shader program bind failed")
            self._shader_vbo.bind()
            # QOpenGLShaderProgram::setAttributeBuffer(name, type, offset, tupleSize, stride).
            # The previous test used incorrect arguments, so the vertex layout never
            # matched the 4-float-per-vertex VBO. Keep the attribute state attached
            # to the active VAO (when available) and use an explicit GL_FLOAT type.
            GL_FLOAT = 0x1406
            self._shader_program.enableAttributeArray("a_position")
            self._shader_program.setAttributeBuffer("a_position", GL_FLOAT, 0, 2, 4 * 4)
            self._shader_program.enableAttributeArray("a_texcoord")
            self._shader_program.setAttributeBuffer("a_texcoord", GL_FLOAT, 2 * 4, 2, 4 * 4)
            self._shader_log("ATTRIB_LAYOUT_OK position=0/2f texcoord=8/2f stride=16")
            self._shader_program.release()
            self._shader_vbo.release()
            if self._shader_vao is not None:
                self._shader_vao.release()
            self._shader_vertex_ready = True
            self._shader_log("PROGRAM_READY", force=True)
            return True
        except Exception as exc:
            self._shader_error = str(exc)
            self._shader_log(f"PROGRAM_FAIL error={exc}", force=True)
            # `program` is local until compile/link succeeds. Explicitly detach
            # and schedule its destruction on this context-bound failure path;
            # otherwise each failed paintGL retry can retain another QObject/
            # shader object under this widget.
            if program is not None and program is not getattr(self, "_shader_program", None):
                try:
                    program.release()
                except Exception:
                    pass
                try:
                    program.removeAllShaders()
                except Exception:
                    pass
                try:
                    program.deleteLater()
                except Exception:
                    pass
            self._destroy_shader_objects()
            return False

    def _ensure_shader_texture_storage(self, width, height, prewarm=False):
        """Create texture storage ahead of the first paint when dimensions are known."""
        width = int(width)
        height = int(height)
        if width <= 0 or height <= 0 or width > 2048 or height > 1920:
            raise RuntimeError(f"invalid shader texture size: {width}x{height}")

        tex = self._shader_texture
        if (tex is not None and tex.isCreated()
                and tex.width() == width and tex.height() == height):
            if prewarm:
                self._shader_log(f"TEXTURE_STORAGE_PREWARM_REUSED size={width}x{height}", force=True)
            return tex

        if tex is not None:
            try:
                tex.destroy()
            except Exception:
                pass

        tex = QOpenGLTexture(QOpenGLTexture.Target2D)
        tex.setFormat(QOpenGLTexture.RGBA8_UNorm)
        tex.setSize(width, height)
        tex.setMipLevels(1)
        tex.allocateStorage()
        if not tex.isCreated():
            raise RuntimeError("shader texture create failed")
        tex.setWrapMode(QOpenGLTexture.ClampToEdge)
        self._shader_texture = tex
        self._shader_filtering_applied = None
        self._shader_uploaded_texel_size = None
        if prewarm:
            self._shader_log(f"TEXTURE_STORAGE_PREWARM_OK size={width}x{height}", force=True)
        else:
            self._shader_log(f"TEXTURE_STORAGE_OK size={width}x{height}", force=True)
        return tex

    def prepare_first_frame_resources(self, width, height):
        """Prepare shader API/program/texture before the first scheduled game frame.

        The base size comes from the core's AV geometry. If a core later emits a
        different cropped or high-resolution frame, the regular upload path will
        resize the texture safely; this prewarm never overrides callback geometry.
        """
        if self.shader_path == "__NONE__":
            return False
        try:
            width, height = int(width), int(height)
        except (TypeError, ValueError, OverflowError):
            return False
        if width <= 0 or height <= 0 or width > 2048 or height > 1920:
            return False
        context = self.context()
        context_current = context is not None and QOpenGLContext.currentContext() == context
        if context is None or (not self.isValid() and not context_current):
            # QOpenGLWidget may not create its context until a hidden Game page
            # is exposed. Queue the geometry for initializeGL instead of losing
            # the optimization and forcing allocation into the first frame.
            self._pending_first_frame_size = (width, height)
            self._shader_log(
                f"FIRST_FRAME_PREWARM_QUEUED context_not_ready size={width}x{height}",
                force=True,
            )
            self.update()
            return False

        made_current = not context_current
        try:
            if made_current:
                self.makeCurrent()
            if QOpenGLContext.currentContext() != context:
                self._shader_log("FIRST_FRAME_PREWARM_DEFERRED make_current_failed", force=True)
                return False
            self._ensure_shader_gl_api()
            if not self._ensure_shader_program():
                self._shader_log("FIRST_FRAME_PREWARM_DEFERRED shader_program_unavailable", force=True)
                return False
            self._ensure_shader_texture_storage(width, height, prewarm=True)
            self._pending_first_frame_size = None
            self._shader_log(f"FIRST_FRAME_RESOURCES_READY size={width}x{height}", force=True)
            return True
        except Exception as exc:
            # Prewarm is opportunistic. A driver/context that cannot allocate at
            # this point falls back to the established lazy allocation in paintGL.
            self._pending_first_frame_size = None
            self._shader_log(f"FIRST_FRAME_PREWARM_DEFERRED error={exc}", force=True)
            return False
        finally:
            if made_current:
                try:
                    self.doneCurrent()
                except RuntimeError:
                    pass

    def _update_shader_texture(self, image):
        if image is None or image.isNull():
            raise RuntimeError("shader frame image is invalid")

        # The bridge supplies Format_ARGB32. On Windows little-endian targets
        # its byte layout is BGRA, which can be uploaded directly. This avoids a
        # per-frame ARGB32 -> RGBA8888 QImage conversion on the shader path.
        upload_image = image
        if sys.platform == "win32" and image.format() == QImage.Format_ARGB32:
            upload_format = QOpenGLTexture.BGRA
        elif image.format() == QImage.Format_RGBA8888:
            upload_format = QOpenGLTexture.RGBA
        else:
            upload_image = image.convertToFormat(QImage.Format_RGBA8888)
            upload_format = QOpenGLTexture.RGBA

        width = int(upload_image.width())
        height = int(upload_image.height())
        tex = self._ensure_shader_texture_storage(width, height, prewarm=False)
        tex.setData(0, upload_format, QOpenGLTexture.UInt8, upload_image.constBits())

        if self._shader_filtering_applied is not self.filtering:
            filt = QOpenGLTexture.Linear if self.filtering else QOpenGLTexture.Nearest
            tex.setMinificationFilter(filt)
            tex.setMagnificationFilter(filt)
            self._shader_filtering_applied = self.filtering
        return tex

    def _gl_viewport_size(self):
        """Return the physical OpenGL framebuffer size for this widget.

        QWidget dimensions are logical pixels on high-DPI Windows displays,
        while glViewport() addresses the backing FBO in physical pixels.
        Keeping these domains aligned prevents partial clears/draws and stale
        horizontal/vertical bands when Windows scaling is above 100%.
        """
        try:
            ratio = float(self.devicePixelRatioF())
        except (AttributeError, TypeError, ValueError):
            ratio = 1.0
        if ratio <= 0.0:
            ratio = 1.0
        return (
            max(1, int(round(self.width() * ratio))),
            max(1, int(round(self.height() * ratio))),
        )

    def _ensure_shader_gl_api(self):
        if self._shader_gl_ready:
            return self._shader_gl
        if os.name != "nt":
            raise RuntimeError("shader draw test requires Windows")
        gl = ctypes.windll.opengl32
        gl.glViewport.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        gl.glViewport.restype = None
        gl.glDisable.argtypes = [ctypes.c_uint]
        gl.glDisable.restype = None
        gl.glClearColor.argtypes = [ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
        gl.glClearColor.restype = None
        gl.glClear.argtypes = [ctypes.c_uint]
        gl.glClear.restype = None
        gl.glDrawArrays.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_int]
        gl.glDrawArrays.restype = None
        gl.glGetError.argtypes = []
        gl.glGetError.restype = ctypes.c_uint
        self._shader_gl = gl
        self._shader_gl_ready = True
        self._shader_log("GL_DRAW_API_READY", force=True)
        return gl

    def _clear_shader_framebuffer(self):
        """Clear the current QOpenGLWidget framebuffer without QPainter."""
        gl = self._ensure_shader_gl_api()
        viewport_w, viewport_h = self._gl_viewport_size()
        gl.glViewport(0, 0, viewport_w, viewport_h)
        gl.glDisable(0x0BE2)  # GL_BLEND
        gl.glDisable(0x0B71)  # GL_DEPTH_TEST
        gl.glDisable(0x0C11)  # GL_SCISSOR_TEST
        gl.glDisable(0x0B90)  # GL_STENCIL_TEST
        gl.glDisable(0x0B44)  # GL_CULL_FACE
        gl.glClearColor(15.0 / 255.0, 15.0 / 255.0, 20.0 / 255.0, 1.0)
        gl.glClear(0x00004000)  # GL_COLOR_BUFFER_BIT

    def _draw_with_shader(self, image, target_rect, source_rect=None):
        try:
            if not self._ensure_shader_program():
                self._shader_log("DRAW_SKIP no_program")
                return False
            if self._shader_diag_enabled:
                self._shader_log("FRAME_RECEIVED")
            tex = self._update_shader_texture(image)
            x0 = 2.0 * target_rect.left() / max(1, self.width()) - 1.0
            x1 = 2.0 * (target_rect.left() + target_rect.width()) / max(1, self.width()) - 1.0
            y0 = 1.0 - 2.0 * (target_rect.top() + target_rect.height()) / max(1, self.height())
            y1 = 1.0 - 2.0 * target_rect.top() / max(1, self.height())
            # Keep overscan as texture coordinates rather than allocating a
            # cropped QImage on every frame. Include the source rectangle in
            # the VBO cache key so changing overscan rebuilds the quad once.
            if source_rect is None:
                u0, v_bottom, u1, v_top = 0.0, 0.0, 1.0, 1.0
            else:
                image_w = max(1, image.width())
                image_h = max(1, image.height())
                u0 = source_rect.x() / image_w
                u1 = (source_rect.x() + source_rect.width()) / image_w
                # QImage source coordinates start at the top, whereas the
                # established OpenGL quad maps the top row to v=1.
                v_top = 1.0 - source_rect.y() / image_h
                v_bottom = 1.0 - (source_rect.y() + source_rect.height()) / image_h
            target_key = (
                int(target_rect.left()), int(target_rect.top()),
                int(target_rect.width()), int(target_rect.height()),
                int(self.width()), int(self.height()),
                round(u0, 8), round(v_bottom, 8), round(u1, 8), round(v_top, 8),
            )
            vao = self._shader_vao
            if vao is not None:
                vao.bind()
            # The quad geometry is unchanged on normal frames. Re-upload it
            # only when the viewport/target rectangle actually changes.
            if target_key != self._shader_last_target_key:
                verts = (
                    # QImage uses a top-left origin while OpenGL texture coordinates
                    # use v=0 at the bottom. Flip only the V coordinate here so the
                    # emulator frame is displayed upright through the shader pass.
                    x0, y0, u0, v_top,
                    x1, y0, u1, v_top,
                    x0, y1, u0, v_bottom,
                    x1, y1, u1, v_bottom,
                )
                import array
                data = array.array('f', verts).tobytes()
                self._shader_vbo.bind()
                self._shader_vbo.write(0, data, len(data))
                self._shader_last_target_key = target_key
            else:
                self._shader_vbo.bind()
            if not self._shader_program.bind():
                raise RuntimeError("shader program bind failed during draw")
            program_id = int(self._shader_program.programId())
            if self._shader_diag_enabled:
                self._shader_log(f"PROGRAM_BIND_OK id={program_id}")
            uniform_loc = self._shader_uniform_locations.get("u_texture", -1)
            if uniform_loc < 0:
                raise RuntimeError("u_texture uniform not found")
            tex.bind(0)
            if self._shader_sampler_program_id != program_id:
                self._shader_program.setUniformValue("u_texture", 0)
                self._shader_sampler_program_id = program_id
            if self._shader_diag_enabled:
                self._shader_log(f"TEXTURE_BIND_OK unit=0 uniform={uniform_loc}")
            if self._shader_uniform_locations.get("u_texelSize", -1) >= 0:
                texel_size = (1.0 / image.width(), 1.0 / image.height())
                if self._shader_uploaded_texel_size != texel_size:
                    self._shader_program.setUniformValue("u_texelSize", *texel_size)
                    self._shader_uploaded_texel_size = texel_size
            if self._shader_uniform_locations.get("u_textureSize", -1) >= 0:
                texture_size = (float(image.width()), float(image.height()))
                if self._shader_uploaded_texture_size != texture_size:
                    self._shader_program.setUniformValue("u_textureSize", *texture_size)
                    self._shader_uploaded_texture_size = texture_size

            # Only real, validated shader parameters are sent to the program.
            # Locations are cached, and unchanged values are skipped entirely.
            shader_info = self._shader_info_cache
            for param in shader_info.get("parameters", ()):
                if self._shader_uniform_locations.get(param.name, -1) < 0:
                    continue
                raw_value = self._shader_params.get(param.name, param.default)
                try:
                    value = min(param.maximum, max(param.minimum, float(raw_value)))
                except (TypeError, ValueError):
                    value = param.default
                if param.uniform_type == "int":
                    final_value = int(round(value))
                elif param.uniform_type == "bool":
                    final_value = bool(value)
                else:
                    final_value = float(value)
                if self._shader_param_values.get(param.name) == final_value:
                    continue
                self._shader_program.setUniformValue(param.name, final_value)
                self._shader_param_values[param.name] = final_value

            # Context is current inside paintGL. PyQt5 does not expose
            # QOpenGLContext.functions(), so use the desktop OpenGL 1.1 entry
            # points exported by opengl32.dll for the actual draw call.
            # QOpenGLShaderProgram/QOpenGLBuffer/QOpenGLTexture still own the
            # shader resources; this block only issues the final draw.
            gl = self._ensure_shader_gl_api()
            viewport_w, viewport_h = self._gl_viewport_size()
            gl.glViewport(0, 0, viewport_w, viewport_h)
            gl.glDisable(0x0BE2)  # GL_BLEND
            gl.glDisable(0x0B71)  # GL_DEPTH_TEST
            gl.glDisable(0x0C11)  # GL_SCISSOR_TEST
            gl.glDisable(0x0B90)  # GL_STENCIL_TEST
            gl.glDisable(0x0B44)  # GL_CULL_FACE
            # GL error queries are diagnostics only. Polling every frame can
            # force unnecessary driver synchronization on the hot path.
            if self._shader_diag_enabled:
                while int(gl.glGetError()) != 0:
                    pass
            if self._shader_diag_enabled:
                self._shader_log("DRAW_BEGIN")
            gl.glDrawArrays(0x0005, 0, 4)  # GL_TRIANGLE_STRIP
            err = int(gl.glGetError()) if self._shader_diag_enabled else 0
            tex.release()
            self._shader_program.release()
            self._shader_vbo.release()
            if vao is not None:
                vao.release()
            if err != 0:
                self._shader_log(f"DRAW_GL_ERROR code={err}")
                return False
            if self._shader_diag_enabled:
                self._shader_log("DRAW_OK")
            return True
        except Exception as exc:
            self._shader_log(f"DRAW_FAIL error={exc}")
            try:
                if self._shader_program is not None:
                    self._shader_program.release()
            except Exception:
                pass
            try:
                if self._shader_vbo is not None:
                    self._shader_vbo.release()
            except Exception:
                pass
            return False

    def set_keep_aspect_ratio(self, keep: bool):
        """Переключает режим сохранения пропорций (для Fullscreen)"""
        self.keep_aspect_ratio = keep
        self.update()

    def set_overscan(self, enabled: bool):
        """Enable the common Overscan setting without changing native frame storage."""
        self.overscan = bool(enabled)
        self.update()

    def set_overscan_core_managed(self, enabled: bool):
        """Use the active Nestopia core's pixel masks instead of cropping twice in Qt."""
        self.overscan_core_managed = bool(enabled)
        self.update()

    def set_aspect_mode(self, mode: str):
        """Select display geometry without modifying the native source frame."""
        self.aspect_mode = str(mode or "Исходное")
        self.update()

    def set_content_aspect_ratio(self, ratio: float):
        """Use the active core's video aspect, not the raw pixel dimensions."""
        try:
            value = float(ratio)
        except (TypeError, ValueError):
            value = 4.0 / 3.0
        self.content_aspect_ratio = value if 0.5 <= value <= 3.0 else (4.0 / 3.0)
        self.update()

    def set_use_core_aspect_ratio(self, enabled: bool):
        """Apply core display-aspect geometry only when explicitly enabled."""
        self.use_core_aspect_ratio = bool(enabled)
        self.update()

    @staticmethod
    def _wgl_proc_invalid(addr):
        try:
            value = int(addr) if addr else 0
        except (TypeError, ValueError):
            return True
        return value in (0, 1, 2, 3, ctypes.c_void_p(-1).value)

    def _apply_wgl_swap_interval(self):
        """Apply WGL_EXT_swap_control and keep requested/effective state distinct."""
        self._vsync_apply_attempted = True
        self._last_vsync_apply_ok = False
        self._vsync_wgl_interval = None
        self._vsync_effective = None
        self._vsync_matches_request = None
        if sys.platform != "win32":
            return False
        try:
            opengl32 = ctypes.windll.opengl32
            get_proc = opengl32.wglGetProcAddress
            get_proc.argtypes = [ctypes.c_char_p]
            get_proc.restype = ctypes.c_void_p
            swap_addr = get_proc(b"wglSwapIntervalEXT")
            if self._wgl_proc_invalid(swap_addr):
                return False
            fn_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int)
            swap_interval = fn_type(swap_addr)
            requested = 1 if self.vsync else 0
            call_ok = bool(swap_interval(requested))
            # Per WGL_EXT_swap_control, interval 0 disables synchronization;
            # positive intervals synchronize swaps to one or more refreshes.
            # Query state separately from whether the setter call succeeded.
            get_addr = get_proc(b"wglGetSwapIntervalEXT")
            if not self._wgl_proc_invalid(get_addr):
                get_type = ctypes.WINFUNCTYPE(ctypes.c_int)
                self._vsync_wgl_interval = int(get_type(get_addr)())
                self._vsync_effective = self._vsync_wgl_interval > 0
                self._vsync_matches_request = (self._vsync_wgl_interval == requested)
            self._last_vsync_apply_ok = bool(
                call_ok and self._vsync_matches_request is not False
            )
            return self._last_vsync_apply_ok
        except (AttributeError, OSError, TypeError, ValueError) as exc:
            self._last_vsync_apply_ok = False
            self._vsync_wgl_interval = None
            self._vsync_effective = None
            self._vsync_matches_request = None
            if sys.stdout is not None:
                try:
                    print(f"[VSYNC] WGL swap-interval application failed: {exc!r}")
                    sys.stdout.flush()
                except Exception:
                    pass
            return False

    def _schedule_vsync_status_refresh(self):
        """Refresh the status badge after the WGL state transition has completed.

        Settings can request VSync before QOpenGLWidget has created its native
        context. In that case the immediate status refresh only sees a pending
        request. initializeGL() later applies WGL_EXT_swap_control, so refresh
        again on the next Qt event-loop turn, after GL initialization returns.
        """
        try:
            window = self.window()
            refresh = getattr(window, "_refresh_status_context", None)
            if callable(refresh):
                QTimer.singleShot(0, refresh)
        except (RuntimeError, TypeError):
            # Teardown can race with a context recreation; status UI must never
            # make the rendering context's initialization fail.
            pass

    def set_vsync(self, enabled: bool):
        self.vsync = bool(enabled)
        self._vsync_apply_attempted = False
        self._last_vsync_apply_ok = False
        self._vsync_wgl_interval = None
        self._vsync_effective = None
        self._vsync_matches_request = None
        # VSync is applied only to the already-created live WGL context.
        # Never alter QSurfaceFormat/pixel format at runtime.
        made_current = False
        try:
            if hasattr(self, "context") and self.context() is not None:
                self.makeCurrent()
                made_current = True
                applied = self._apply_wgl_swap_interval()
                if sys.stdout is not None:
                    print(
                        f"[VSYNC] toggle mode={'ON' if self.vsync else 'OFF'} "
                        f"requested_interval={1 if self.vsync else 0} "
                        f"wgl_interval={self._vsync_wgl_interval if self._vsync_wgl_interval is not None else 'unknown'} "
                        f"wgl_effective={'ON' if self._vsync_effective else 'OFF' if self._vsync_effective is False else 'unknown'} "
                        f"wgl_apply={'ok' if applied else 'failed'}"
                    )
                    sys.stdout.flush()
        except Exception as exc:
            if sys.stdout is not None:
                try:
                    print(
                        f"[VSYNC] toggle mode={'ON' if self.vsync else 'OFF'} "
                        f"requested_interval={1 if self.vsync else 0} wgl_interval=unknown "
                        f"wgl_effective=unknown wgl_apply=failed error={exc!r}"
                    )
                    sys.stdout.flush()
                except Exception:
                    pass
        finally:
            if made_current:
                try:
                    self.doneCurrent()
                except Exception as exc:
                    if sys.stdout is not None:
                        try:
                            print(f"[VSYNC] doneCurrent failed: {exc!r}")
                            sys.stdout.flush()
                        except Exception:
                            pass
        self.update()
        self._schedule_vsync_status_refresh()

    def initializeGL(self):
        # Context is current here. Bind teardown to the owning context before
        # applying WGL VSync; Qt may recreate this context with the native surface.
        context = self.context()
        if context is not None and context != self._gl_cleanup_context:
            if self._gl_cleanup_context is not None:
                try:
                    self._gl_cleanup_context.aboutToBeDestroyed.disconnect(self._cleanup_gl_resources)
                except (TypeError, RuntimeError):
                    pass
            context.aboutToBeDestroyed.connect(self._cleanup_gl_resources)
            self._gl_cleanup_context = context
            self._gl_resources_cleaned = False
        applied = self._apply_wgl_swap_interval()
        if self.shader_path != "__NONE__":
            try:
                self._ensure_shader_gl_api()
                # Shader path selection can precede creation of the QOpenGLWidget
                # context. Compile/link its context-owned program now, while the
                # startup GL context is current, so the first Library double-click
                # does not pay the driver compilation cost inside its UI event.
                if self._shader_program is None:
                    self._ensure_shader_program()
            except Exception as exc:
                self._shader_log(f"GL_API_PREWARM_DEFERRED error={exc}", force=True)
            pending_size = self._pending_first_frame_size
            if pending_size is not None:
                try:
                    # initializeGL is called with this widget's context current.
                    # This is the fallback for game loads that requested prewarm
                    # before a hidden QOpenGLWidget had a usable context.
                    self.prepare_first_frame_resources(*pending_size)
                except Exception as exc:
                    self._shader_log(f"FIRST_FRAME_PREWARM_DEFERRED initGL error={exc}", force=True)
                finally:
                    # Never block content startup waiting for an optional GPU
                    # allocation. paintGL retains its lazy, safe fallback.
                    self._pending_first_frame_size = None
        if sys.stdout is not None:
            print(
                f"[VSYNC] initialize mode={'ON' if self.vsync else 'OFF'} "
                f"requested_interval={1 if self.vsync else 0} "
                f"wgl_interval={self._vsync_wgl_interval if self._vsync_wgl_interval is not None else 'unknown'} "
                f"wgl_effective={'ON' if self._vsync_effective else 'OFF' if self._vsync_effective is False else 'unknown'} "
                f"wgl_apply={'ok' if applied else 'failed'}"
            )
            sys.stdout.flush()
        # initializeGL may be the first place the pending request is actually
        # applied. Refresh the badge after returning to the Qt event loop so it
        # cannot remain stuck on the pre-context "requested" state.
        self._schedule_vsync_status_refresh()

    def _cleanup_gl_resources(self, *_args):
        """Release GL objects before their owning QOpenGLContext disappears.

        Called explicitly before replacing the video surface and by
        ``QOpenGLContext.aboutToBeDestroyed``. It must be safe to call twice.
        Returns False on an explicit cleanup failure so a live widget is not
        detached from a context while GL-backed objects still need it.
        """
        if self._gl_cleanup_in_progress:
            return False
        if self._gl_resources_cleaned:
            return True
        self._gl_cleanup_in_progress = True
        context = self.context()
        was_current = False
        made_current = False
        succeeded = False
        try:
            current = QOpenGLContext.currentContext()
            was_current = context is not None and current == context
            if was_current:
                made_current = True
            elif context is not None and context.isValid():
                self.makeCurrent()
                made_current = QOpenGLContext.currentContext() == context
            if made_current:
                try:
                    self._destroy_shader_objects(destroy_texture=True, strict=True)
                except RuntimeError as exc:
                    self._shader_log(f"GL_CLEANUP_FAILED {exc}", force=True)
                    return False
                self._shader_gl = None
                self._shader_gl_ready = False
                self._shader_probe_cache.clear()
                self._shader_probe_context_id = None
                self._shader_log("GL_RESOURCES_RELEASED", force=True)
                self._gl_resources_cleaned = True
                self._gl_cleanup_context = None
                succeeded = True
            else:
                resources_exist = any(
                    getattr(self, name, None) is not None
                    for name in ("_shader_program", "_shader_texture", "_shader_vbo", "_shader_vao")
                )
                if resources_exist:
                    # Keep the failure visible; do not claim the GL objects were freed.
                    self._shader_log("GL_CLEANUP_FAILED no_current_context", force=True)
                    return False
                self._shader_gl = None
                self._shader_gl_ready = False
                self._shader_probe_cache.clear()
                self._shader_probe_context_id = None
                self._gl_resources_cleaned = True
                self._gl_cleanup_context = None
                succeeded = True
        except (AttributeError, RuntimeError) as exc:
            self._shader_log(f"GL_CLEANUP_FAILED error={exc}", force=True)
            return False
        finally:
            if made_current and not was_current:
                try:
                    self.doneCurrent()
                except RuntimeError:
                    pass
            self._gl_cleanup_in_progress = False
        return succeeded

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update()
        # Overlay labels are children of the video surface.  QMainWindow's
        # resizeEvent can run before the child has received its final size, so
        # schedule one geometry refresh after Qt completes the resize pass.
        window = self.window()
        if hasattr(window, "_update_video_overlays_position"):
            QTimer.singleShot(0, window._update_video_overlays_position)

    def set_integer_scaling(self, enabled: bool):
        self.integer_scaling = bool(enabled)
        self.update()

    def set_filtering(self, enabled: bool):
        """Enable/disable filtered presentation scaling only."""
        self.filtering = bool(enabled)
        self.update()

    def set_scale(self, mode: str):
        """Apply the GUI scale setting to the destination rectangle only.
        The libretro/QImage framebuffer remains at its native core-reported size.
        """
        self.scale_mode = str(mode or "Автоматически")
        self.update()

    def set_resolution(self, mode: str):
        """Store the selected logical fullscreen viewport size.
        It only stores the logical fullscreen viewport size; PyQt5 paints the frame.
        """
        self.resolution_mode = normalize_resolution_mode(mode)
        if os.environ.get("BBE_VIDEO_DIAGNOSTIC") == "1":
            print(f"[VIDEO TEST] Resolution setting: {self.resolution_mode.replace(chr(215), 'x')}")
        self.update()

    def set_immersive_fullscreen(self, enabled: bool):
        self.immersive_fullscreen = bool(enabled)
        self.updateGeometry()
        self.update()

    def mousePressEvent(self, event):
        # The game surface owns mouse events in fullscreen. Explicitly activate
        # the top-level window so mouse interaction remains live there.
        window = self.window()
        try:
            window.activateWindow()
            window.setFocus(Qt.MouseFocusReason)
        except Exception:
            window.setFocus()
        self.setFocus(Qt.MouseFocusReason)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            window = self.window()
            if hasattr(window, "immersive_fullscreen"):
                if window.immersive_fullscreen:
                    window.exit_immersive_fullscreen()
                else:
                    window.enter_immersive_fullscreen()
                event.accept()
                return
        event.ignore()

    def update_frame(self, frame_bytes, width, height):
        if not frame_bytes or width <= 0 or height <= 0:
            return

        # Preserve the exact frame geometry supplied by the libretro core.
        # Pre-scaling 256x224 content to 320x224 with FastTransformation creates
        # uneven column replication; during horizontal scrolling those columns
        # appear as moving vertical shimmer/banding. The frontend should scale
        # only once at the final presentation stage.
        source = QImage(
            frame_bytes, width, height, width * 4, QImage.Format_ARGB32
        )
        # Install the image while the previous keepalive still owns the previous
        # backing bytes; the local frame_bytes reference owns the new bytes until
        # the new keepalive is assigned below.
        self.frame_image = source
        self._frame_bytes_keepalive = frame_bytes
        self._native_frame_size = (source.width(), source.height())
        self.update()

    def paintGL(self):
        has_frame = bool(self.frame_image and not self.frame_image.isNull())
        use_shader_pipeline = (
            self.shader_path != "__NONE__"
            and not self._shader_disabled_until_reload
        )

        if use_shader_pipeline:
            # Shader rendering stays entirely on the OpenGL path. QPainter is
            # created only for shader-off rendering or an explicit shader fallback.
            # Before the first frame, clear once so the widget never exposes an
            # undefined backing FBO. With a frame, defer clearing until the target
            # rectangle is known; full-surface shader draws overwrite every pixel.
            if not has_frame:
                try:
                    self._clear_shader_framebuffer()
                except Exception as exc:
                    self._shader_error = str(exc)
                return
        else:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, bool(self.filtering))
            painter.fillRect(self.rect(), QColor(15, 15, 20))
            if not has_frame:
                painter.end()
                return

        # IMPORTANT: Resolution is a logical fullscreen viewport, not a
        # QWidget/window resize. PyQt5 paints the frame inside this widget.
        # This avoids resize/showFullScreen feedback loops and works on any
        # monitor size/aspect ratio.
        area = self.rect()
        if self.immersive_fullscreen and self.resolution_mode != RESOLUTION_AUTO:
            logical = RESOLUTION_VIEWPORTS.get(self.resolution_mode)
            if logical:
                lw, lh = logical
                # Resolution is a target viewport size in fullscreen.
                # Keep that size when it fits; only scale it down when the
                # physical monitor is smaller. Never upscale a smaller
                # requested resolution to the whole monitor.
                fit = min(1.0, self.width() / lw, self.height() / lh)
                vw = max(1, int(round(lw * fit)))
                vh = max(1, int(round(lh * fit)))
                vx = (self.width() - vw) // 2
                vy = (self.height() - vh) // 2
                area = QRect(vx, vy, vw, vh)
                if os.environ.get("BBE_VIDEO_DIAGNOSTIC") == "1":
                    print(f"[VIDEO TEST] Fullscreen widget={self.width()}x{self.height()} target={lw}x{lh} viewport={vw}x{vh} offset={vx},{vy}")

        area_w, area_h = area.width(), area.height()
        target_rect = area
        source_w = max(1, int(self.frame_image.width()))
        source_h = max(1, int(self.frame_image.height()))
        scale_map = {"1x": 1, "2x": 2, "3x": 3, "4x": 4}
        factor = scale_map.get(self.scale_mode)

        if (self.integer_scaling and self.aspect_mode == "Исходное"
                and not self.use_core_aspect_ratio):
            fit_factor = min(area_w // source_w, area_h // source_h)
            fit_factor = max(1, fit_factor)
            if factor is not None:
                fit_factor = max(1, min(factor, fit_factor))
            w = source_w * fit_factor
            h = source_h * fit_factor
            x = area.left() + (area_w - w) // 2
            y = area.top() + (area_h - h) // 2
            target_rect = QRect(x, y, w, h)

        elif self.aspect_mode == "16:9 Растянуть":
            target_rect = area

        elif self.aspect_mode == "16:9 Сохранить пропорции":
            w = area_w
            h = int(round(w * 9 / 16))
            if h > area_h:
                h = area_h
                w = int(round(h * 16 / 9))
            x = area.left() + (area_w - w) // 2
            y = area.top() + (area_h - h) // 2
            target_rect = QRect(x, y, max(1, w), max(1, h))

        elif self.aspect_mode in ("1:1 PAR", "10:9", "3:2", "16:10"):
            # Shared frontend DAR modes. 1:1 PAR uses the current source
            # framebuffer dimensions; the other modes use their fixed DAR.
            aspect_ratio = _aspect_ratio_for_mode(self.aspect_mode, source_w, source_h)
            target_rect = _fit_rect_to_aspect_scaled(
                area, aspect_ratio, source_w, source_h, factor
            )

        elif self.aspect_mode == "4:3":
            if self.scale_mode == "Автоматически":
                w = area_w
                h = int(round(w * 3 / 4))
                if h > area_h:
                    h = area_h
                    w = int(round(h * 4 / 3))
            elif factor is not None:
                w = source_w * factor
                h = int(round(w * 3 / 4))
                if w > area_w or h > area_h:
                    fit = min(area_w / source_w, area_h / (source_w * 3 / 4))
                    if fit > 0:
                        w = max(1, int(source_w * fit))
                        h = max(1, int(round(w * 3 / 4)))
            else:
                w = area_w
                h = int(round(w * 3 / 4))
                if h > area_h:
                    h = area_h
                    w = int(round(h * 4 / 3))
            x = area.left() + (area_w - w) // 2
            y = area.top() + (area_h - h) // 2
            target_rect = QRect(x, y, max(1, w), max(1, h))

        elif self.use_core_aspect_ratio and self.aspect_mode in ("Исходное", "Native"):
            # Keep the source geometry's display aspect in both windowed and
            # fullscreen modes. The core's ratio accounts for non-square console
            # pixels (e.g. NES 256x240 presented as a 4:3 TV image).
            if factor is None:
                if self.integer_scaling:
                    display_ratio = float(self.content_aspect_ratio)
                    integer_factor = min(
                        area_h // source_h,
                        int(area_w // max(1.0, source_h * display_ratio)),
                    )
                    integer_factor = max(1, integer_factor)
                    target_h = source_h * integer_factor
                    target_w = max(1, int(round(target_h * display_ratio)))
                    if target_w > area_w or target_h > area_h:
                        target_rect = _fit_rect_to_aspect(area, display_ratio)
                    else:
                        target_rect = QRect(
                            area.left() + (area_w - target_w) // 2,
                            area.top() + (area_h - target_h) // 2,
                            target_w, target_h,
                        )
                else:
                    target_rect = _fit_rect_to_aspect(area, self.content_aspect_ratio)
            else:
                target_h = source_h * factor
                target_w = max(1, int(round(target_h * self.content_aspect_ratio)))
                fit = min(1.0, area_w / float(target_w), area_h / float(target_h))
                target_w = max(1, int(round(target_w * fit)))
                target_h = max(1, int(round(target_h * fit)))
                x = area.left() + (area_w - target_w) // 2
                y = area.top() + (area_h - target_h) // 2
                target_rect = QRect(x, y, target_w, target_h)

        elif self.scale_mode == "Автоматически":
            if self.immersive_fullscreen:
                img_size = self.frame_image.size()
                img_size.scale(area.size(), Qt.KeepAspectRatio)
                x = area.left() + (area_w - img_size.width()) // 2
                y = area.top() + (area_h - img_size.height()) // 2
                target_rect = QRect(x, y, img_size.width(), img_size.height())
            else:
                target_rect = area

        elif factor is not None:
            w = source_w * factor
            h = source_h * factor
            if w > area_w or h > area_h:
                fit = min(area_w / source_w, area_h / source_h)
                if fit > 0:
                    w = max(1, int(source_w * fit))
                    h = max(1, int(source_h * fit))
            x = area.left() + (area_w - w) // 2
            y = area.top() + (area_h - h) // 2
            target_rect = QRect(x, y, w, h)

        elif self.keep_aspect_ratio:
            img_size = self.frame_image.size()
            img_size.scale(area.size(), Qt.KeepAspectRatio)
            x = area.left() + (area_w - img_size.width()) // 2
            y = area.top() + (area_h - img_size.height()) // 2
            target_rect = QRect(x, y, img_size.width(), img_size.height())

        self._last_target_rect = QRect(target_rect)
        image_to_draw = self.frame_image
        source_rect = None
        if self.overscan and not self.overscan_core_managed:
            w, h = self.frame_image.width(), self.frame_image.height()
            crop_x = max(1, int(round(w * 0.04)))
            crop_y = max(1, int(round(h * 0.04)))
            crop_w = max(1, w - (2 * crop_x))
            crop_h = max(1, h - (2 * crop_y))
            source_rect = QRect(crop_x, crop_y, crop_w, crop_h)

        # Real shader pass belongs here: this is the active QOpenGLWidget's
        # paintGL() path. The earlier helper in EmulatorQtWidget.paintEvent()
        # is only for the non-GL widget and therefore could never execute here.
        # Keep the existing QPainter path as an explicit fallback.
        if use_shader_pipeline:
            # Avoid a redundant full-frame clear: on the common auto/full-area
            # path, the shader quad fully covers this FBO. Keep clearing for
            # letterboxed/scaled viewports so the surrounding bars stay black.
            if target_rect != self.rect():
                try:
                    self._clear_shader_framebuffer()
                except Exception as exc:
                    self._shader_error = str(exc)
            shader_ok = False
            try:
                if self.context() is not None:
                    shader_ok = bool(self._draw_with_shader(image_to_draw, target_rect, source_rect))
            except Exception as exc:
                self._shader_error = str(exc)
                self._shader_log(f"DRAW_FAIL error={exc}")
            if shader_ok:
                return
            # A failed shader must not be recompiled/retried on every emulation
            # frame. Fall back once and keep the software path active until the
            # user selects/reloads a shader (set_shader resets this flag).
            self._shader_disabled_until_reload = True
            if not self._shader_error:
                self._shader_error = "Shader draw failed; software fallback active until reload"
            self._shader_log(
                f"DISABLED_UNTIL_RELOAD path={self.shader_path} reason={self._shader_error}",
                force=True,
            )
            painter = QPainter(self)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, bool(self.filtering))
            painter.fillRect(self.rect(), QColor(15, 15, 20))

        if source_rect is not None:
            painter.drawImage(target_rect, image_to_draw, source_rect)
        else:
            painter.drawImage(target_rect, image_to_draw)
        painter.end()
