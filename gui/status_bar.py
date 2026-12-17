"""Compact, context-aware BlackBoxEmu status bar.

The persistent context and transient feedback are separate.  Expiration uses a
single-shot timer (not a polling timer), keeping idle GUI overhead negligible.
"""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QEvent, QPoint, QByteArray, QRectF
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QHBoxLayout, QSizePolicy, QGraphicsOpacityEffect, QProgressBar
from PyQt5.QtGui import QFontMetrics, QPixmap, QPainter
from PyQt5.QtSvg import QSvgRenderer


class StatusBar(QWidget):
    """Строка состояния: постоянный контекст ядра/системы/региона, временное сообщение и индикаторы."""

    _PRIORITY = {"neutral": 0, "info": 1, "success": 2, "warn": 3, "error": 4}
    _COLORS = {
        "TEAL": {"bg": "#101B20", "border": "#245159", "text": "#E5F7F8", "muted": "#9CA3AF", "accent": "#00F2FE"},
        "GRAPHITE": {"bg": "#1C1C1E", "border": "#3A3A3C", "text": "#F2F2F7", "muted": "#8E8E93", "accent": "#0A84FF"},
        "STEEL_AQUA": {"bg": "#13232D", "border": "#31505E", "text": "#EAF9FC", "muted": "#AAC9D2", "accent": "#56C4DC"},
    }
    _KIND_COLORS = {"info": "#9CA3AF", "neutral": "#9CA3AF", "success": "#00F2FE", "warn": "#FFC107", "error": "#FF5757"}

    # Inline SVGs keep these status-bar icons crisp at any display scale and
    # avoid external asset paths or changes to the packaged data files.
    _BADGE_SVGS = {
        "shader": (
            '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            '<g fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M4 20 14.5 9.5"/>'
            '<path d="m8.2 15.8 3 3"/>'
            '<path d="M17.5 3.5 18.3 6l2.5.8-2.5.8-.8 2.5-.8-2.5-2.5-.8 2.5-.8z"/>'
            '<path d="m20.5 13 .5 1.5 1.5.5-1.5.5-.5 1.5-.5-1.5-1.5-.5 1.5-.5z"/>'
            '<path d="m6 5 .4 1.2 1.2.4-1.2.4L6 8.2l-.4-1.2-1.2-.4 1.2-.4z"/>'
            '</g></svg>'
        ),
        "vsync": (
            '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            '<g fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="12" cy="14" r="8"/>'
            '<path d="M12 10v4l2.8 1.7"/>'
            '<path d="M12 6V3"/><path d="M9 3h6"/>'
            '<path d="m19.2 7.2 1.6-1.6"/>'
            '</g></svg>'
        ),
        "audio": (
            '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            '<g fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M4 10v4h4l5 4V6l-5 4H4Z"/><path d="M16 9a5 5 0 0 1 0 6"/><path d="M18.5 6.5a9 9 0 0 1 0 11"/>'
            '</g></svg>'
        ),
        "controller": (
            '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            '<g fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M7 8h10a4 4 0 0 1 3.8 2.8l1.1 4a2.5 2.5 0 0 1-4.1 2.5L15 15H9l-2.8 2.3a2.5 2.5 0 0 1-4.1-2.5l1.1-4A4 4 0 0 1 7 8Z"/>'
            '<path d="M6 10.5v4M4 12.5h4"/><circle cx="16.5" cy="11.5" r=".7"/><circle cx="18.5" cy="13.5" r=".7"/>'
            '</g></svg>'
        ),
    }

    _BADGE_SVGS["controller_2"] = _BADGE_SVGS["controller"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("StatusLabel")
        self.setFixedHeight(24)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._theme = "TEAL"
        self._theme_stylesheet_applied = False
        self._context = None
        self._transient_kind = None
        self._transient_message = ""
        self._transient_full_message = ""
        self._transient_priority = -1
        self._expiry_at = 0
        self._badge_state = {}
        self._active_badge_tooltip = None

        layout = QHBoxLayout(self)
        self._root_layout = layout
        layout.setContentsMargins(7, 0, 7, 0)
        layout.setSpacing(8)
        self._game_indicators_in_overlay = False
        self._fullscreen_overlay_layout = None
        self._fullscreen_overlay_stretch_added = False
        self._controller_indicators_enabled = True
        # A controller badge is visible only after the runtime confirms that
        # the corresponding logical player slot has an attached device.
        self._controller_connected = {"controller": False, "controller_2": False}
        self._fps_visible = False
        self._operation_progress_active = False
        self._operation_progress_revealed = False
        self._operation_progress_message = ""
        self._operation_progress_value = 0

        # A compact temporary progress lane occupies the left/context side of
        # the status bar during long archive extraction and library scans. It is
        # hidden otherwise, so the regular status-bar geometry stays unchanged.
        self.operation_progress_host = QWidget(self)
        self.operation_progress_host.setObjectName("StatusOperationProgressHost")
        self.operation_progress_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.operation_progress_layout = QHBoxLayout(self.operation_progress_host)
        self.operation_progress_layout.setContentsMargins(0, 0, 0, 0)
        self.operation_progress_layout.setSpacing(8)
        self.operation_progress_label = QLabel()
        self.operation_progress_label.setObjectName("StatusOperationProgressLabel")
        self.operation_progress_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.operation_progress_label.setMinimumWidth(90)
        self.operation_progress_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.operation_progress_label.setToolTip("")
        self.operation_progress_layout.addWidget(self.operation_progress_label, 1)
        self.operation_progress_bar = QProgressBar()
        self.operation_progress_bar.setObjectName("StatusOperationProgressBar")
        self.operation_progress_bar.setRange(0, 100)
        self.operation_progress_bar.setValue(0)
        # Keep the bar purely visual: a separate right-side label stays readable
        # even when the accent chunk fills the entire bar at 100%.
        self.operation_progress_bar.setTextVisible(False)
        self.operation_progress_bar.setFixedSize(132, 14)
        self.operation_progress_bar.setToolTip("Progress")
        self.operation_progress_layout.addWidget(self.operation_progress_bar, 0)
        self.operation_progress_percent = QLabel("0%")
        self.operation_progress_percent.setObjectName("StatusOperationProgressPercent")
        self.operation_progress_percent.setAlignment(Qt.AlignVCenter | Qt.AlignRight)
        self.operation_progress_percent.setFixedWidth(35)
        self.operation_progress_percent.setToolTip("Progress percentage")
        self.operation_progress_layout.addWidget(self.operation_progress_percent, 0)
        self.operation_progress_host.hide()
        layout.addWidget(self.operation_progress_host, 5)

        self.game_label = QLabel()
        self.game_label.setObjectName("StatusGameLabel")
        self.game_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.game_label.setMinimumWidth(80)
        self.game_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.game_label.setToolTip("")
        layout.addWidget(self.game_label, 5)

        self.transient_label = QLabel()
        self.transient_label.setObjectName("StatusTransientLabel")
        self.transient_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.transient_label.setMinimumWidth(40)
        self.transient_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.transient_label.setToolTip("")
        self.transient_label.hide()
        layout.addWidget(self.transient_label, 4)

        # Keep the three right-most status elements in one compact group:
        # FPS · Frame · BIOS. This changes only their spacing/order presentation;
        # the labels themselves still carry the same live metrics and tooltips.
        self.metrics_host = QWidget(self)
        self.metrics_host.setObjectName("StatusMetricsHost")
        self._metrics_layout = QHBoxLayout(self.metrics_host)
        self._metrics_layout.setContentsMargins(0, 0, 0, 0)
        # Keep the three readouts compact; separators have no extra layout gap.
        self._metrics_layout.setSpacing(0)

        self.fps_label = QLabel("FPS: —", self.metrics_host)
        self.fps_label.setObjectName("StatusFPSLabel")
        self.fps_label.setAlignment(Qt.AlignCenter)
        # Let the live text determine its natural width instead of reserving
        # an oversized empty area before the separator.
        self.fps_label.setMinimumWidth(0)
        self.fps_label.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
        self.fps_label.setToolTip("Frames per second")
        self.fps_label.hide()
        self._metrics_layout.addWidget(self.fps_label, 0)

        # Use the exact same glyph as the BIOS badge ("● BIOS") so its size
        # and weight are visually identical, rather than a smaller middle dot.
        self.fps_frame_separator = QLabel("●", self.metrics_host)
        self.fps_frame_separator.setObjectName("StatusMetricSeparator")
        self.fps_frame_separator.setAlignment(Qt.AlignCenter)
        self.fps_frame_separator.setFixedWidth(9)
        self.fps_frame_separator.hide()
        self._metrics_layout.addWidget(self.fps_frame_separator, 0)

        self.frame_label = QLabel("Frame —", self.metrics_host)
        self.frame_label.setObjectName("StatusFrameLabel")
        self.frame_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.frame_label.setMinimumWidth(0)
        self.frame_label.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Ignored)
        self.frame_label.setToolTip("Frame time and maximum observed frame time")
        self.frame_label.hide()
        self._metrics_layout.addWidget(self.frame_label, 0)

        self._fps_metrics = {
            "fps": 0.0, "target_fps": 0.0, "frame_ms": 0.0, "max_frame_ms": 0.0,
            "vsync_requested": None, "vsync_effective": None,
        }

        self.badges_host = QWidget(self.metrics_host)
        self.badges_host.setObjectName("StatusBadgesHost")
        self.badges_layout = QHBoxLayout(self.badges_host)
        self.badges_layout.setContentsMargins(0, 0, 0, 0)
        self.badges_layout.setSpacing(7)
        self.badges = {}
        # Use one dedicated popup for all status badges so BIOS, VSync and shader
        # explanations share the same readable dark text on a white background.
        self._badge_tooltip = QLabel("", self, Qt.ToolTip | Qt.FramelessWindowHint)
        self._badge_tooltip.setObjectName("StatusBadgeTooltip")
        self._badge_tooltip.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self._badge_tooltip.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._badge_tooltip.setStyleSheet(
            "QLabel#StatusBadgeTooltip { color: #202020; background-color: #FFFFFF; "
            "border: 1px solid #8A8A8A; padding: 3px 5px; "
            "font-family: 'Segoe UI'; font-size: 10px; font-weight: 600; }"
        )
        self._badge_tooltip.hide()
        for key in ("bios", "audio", "controller", "controller_2", "shader", "vsync"):
            label = QLabel()
            label.setObjectName("StatusBadge_" + key)
            label.setAlignment(Qt.AlignCenter)
            label.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
            if key == "bios":
                # Align the BIOS text with the neighboring status glyphs.
                label.setContentsMargins(0, 1, 0, 0)
            # Route all badge explanations through the same explicit popup. Keep
            # the BIOS text badge's natural width; only SVG icon badges are fixed-size.
            label.installEventFilter(self)
            if key in ("audio", "controller", "controller_2", "shader", "vsync"):
                label.setFixedSize(24, 22)
            self.badges_layout.addWidget(label)
            self.badges[key] = label
            # Audio remains part of the internal diagnostic API, but its glyph is
            # deliberately omitted from the visible status bar as requested.
            if key == "audio":
                label.hide()
        self._metrics_layout.addWidget(self.badges_host, 0)
        layout.addWidget(self.metrics_host, 0)

        self._expiry_timer = QTimer(self)
        self._expiry_timer.setSingleShot(True)
        self._expiry_timer.timeout.connect(self._expire_transient)

        self._fade_effect = QGraphicsOpacityEffect(self.transient_label)
        self._fade_effect.setOpacity(1.0)
        self.transient_label.setGraphicsEffect(self._fade_effect)
        self._fade_animation = QPropertyAnimation(self._fade_effect, b"opacity", self)
        self._fade_animation.setDuration(120)
        self._fade_animation.setStartValue(0.0)
        self._fade_animation.setEndValue(1.0)
        self._fade_animation.setEasingCurve(QEasingCurve.OutCubic)
        self._expired_priority_reset()
        self.set_theme(self._theme)
        self.update_context("", "", "")
        self.update_badges(None, False, False)

    def eventFilter(self, watched, event):
        """Show an explicitly styled tooltip for BIOS and operational badges."""
        tooltip_badges = tuple(self.badges.values())
        if watched in tooltip_badges:
            if event.type() == QEvent.ToolTip:
                self._show_badge_tooltip(watched, event.globalPos())
                # Suppress Qt's native tooltip, whose inherited glyph font was
                # overriding QToolTip.setFont() and leaving the text heavy/large.
                event.accept()
                return True
            if event.type() == QEvent.Leave and self._active_badge_tooltip is watched:
                self._hide_badge_tooltip()
        return super().eventFilter(watched, event)

    def _show_badge_tooltip(self, badge, global_pos):
        """Show a compact custom popup independent of the badge glyph's font."""
        text = str(badge.toolTip() or "").strip()
        if not text:
            self._hide_badge_tooltip()
            return
        self._active_badge_tooltip = badge
        self._badge_tooltip.setText(text)
        self._badge_tooltip.adjustSize()
        popup_pos = global_pos + QPoint(12, 18)
        screen = QApplication.screenAt(global_pos)
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is not None:
            bounds = screen.availableGeometry()
            max_x = max(bounds.left(), bounds.right() - self._badge_tooltip.width() + 1)
            max_y = max(bounds.top(), bounds.bottom() - self._badge_tooltip.height() + 1)
            popup_pos.setX(min(max(popup_pos.x(), bounds.left()), max_x))
            popup_pos.setY(min(max(popup_pos.y(), bounds.top()), max_y))
        self._badge_tooltip.move(popup_pos)
        self._badge_tooltip.show()
        self._badge_tooltip.raise_()

    def _hide_badge_tooltip(self):
        self._badge_tooltip.hide()
        self._active_badge_tooltip = None

    def _expired_priority_reset(self):
        self._transient_kind = None
        self._transient_message = ""
        self._transient_full_message = ""
        self._transient_priority = -1
        self._expiry_at = 0

    def set_theme(self, theme):
        theme = str(theme or "TEAL").upper()
        if theme not in self._COLORS:
            theme = "TEAL"
        if theme == self._theme and self._theme_stylesheet_applied:
            return False
        self._theme = theme
        c = self._COLORS[theme]
        desired_qss = (
            f"QWidget#StatusLabel {{ background-color: {c['bg']}; border-top: 1px solid {c['border']}; }}"
            f"QLabel#StatusGameLabel {{ color: {c['text']}; font-size: 10px; font-weight: 600; background: transparent; }}"
            f"QLabel#StatusTransientLabel {{ color: {c['muted']}; font-size: 10px; background: transparent; }}"
            f"QLabel#StatusOperationProgressLabel {{ color: {c['text']}; font-size: 10px; font-weight: 600; background: transparent; }}"
            f"QLabel#StatusOperationProgressPercent {{ color: {c['accent']}; font-size: 10px; font-weight: 700; background: transparent; }}"
            f"QProgressBar#StatusOperationProgressBar {{ background: {c['bg']}; border: 1px solid {c['border']}; border-radius: 4px; }}"
            f"QProgressBar#StatusOperationProgressBar::chunk {{ background: {c['accent']}; border-radius: 3px; }}"
            f"QLabel#StatusFPSLabel, QLabel#StatusFrameLabel {{ color: {c['accent']}; font-size: 10px; font-weight: 700; background: transparent; }}"
            # Match the BIOS warning dot exactly: yellow, 9px, bold. The BIOS
            # badge keeps its own native yellow dot before the word BIOS.
            "QLabel#StatusMetricSeparator { color: #FFC107; font-size: 9px; font-weight: 700; background: transparent; }"
            f"QLabel#StatusBadge_bios {{ color: {c['muted']}; font-size: 9px; font-weight: 700; background: transparent; }}"
            f"QLabel#StatusBadge_audio, QLabel#StatusBadge_controller, QLabel#StatusBadge_controller_2, "
            f"QLabel#StatusBadge_shader, QLabel#StatusBadge_vsync {{ background: transparent; }}"
        )
        if self.styleSheet() != desired_qss:
            self.setStyleSheet(desired_qss)
        # This direct style is intentionally kept on the very same FPS QLabel
        # when it is reparented into the immersive fullscreen overlay. It keeps
        # its exact status-bar typography/color outside the status-bar ancestry.
        self.fps_label.setStyleSheet(
            f"color: {c['accent']}; font-size: 10px; font-weight: 700; background: transparent;"
        )
        self.fps_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.frame_label.setStyleSheet(
            f"color: {c['accent']}; font-size: 10px; font-weight: 700; background: transparent;"
        )
        self.frame_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._theme_stylesheet_applied = True
        for key in self.badges:
            state = self._badge_state.get(key, {}).get("active")
            self._paint_badge(key, state)
        if self._transient_kind:
            self._paint_transient_kind(self._transient_kind)
        self._render_labels()
        return True

    def update_context(self, core, region, system):
        """Update persistent engine/system/region context, never the ROM title."""
        values = {
            "core": str(core or ""),
            "system": str(system or ""),
            "region": str(region or ""),
        }
        if values == self._context:
            return False
        self._context = values
        parts = [values[k] for k in ("core", "region", "system") if values[k]]
        full = "  ·  ".join(parts)
        self.game_label.setToolTip(full)
        self._context_full = full
        self._render_labels()
        return True

    def _sync_controller_indicator_visibility(self):
        """Show only enabled badges whose player slot currently has a device."""
        enabled = self._controller_indicators_enabled
        for key in ("controller", "controller_2"):
            label = self.badges.get(key)
            if label is not None:
                connected = self._controller_connected.get(key, False)
                label.setVisible(enabled and connected)

    def set_controller_indicators_enabled(self, enabled):
        """Apply the user's badge preference without showing disconnected pads."""
        self._controller_indicators_enabled = bool(enabled)
        self._sync_controller_indicator_visibility()

    def set_fps_visible(self, enabled):
        """Показывать FPS в строке состояния или переносить тот же виджет в полноэкранный режим."""
        self._fps_visible = bool(enabled)
        self.fps_label.setVisible(self._fps_visible)
        self._set_windowed_metrics_visibility()
        self._render_fps_metrics()
        return True

    def move_game_indicators_to_overlay(self, overlay_layout, enabled):
        """Перенести реальные виджеты геймпада и FPS из строки состояния в полноэкранный режим.

        Повторное использование исходных QLabel сохраняет одинаковыми SVG-иконки,
        цвета темы, подсказки, имена для специальных возможностей, состояние связи
        и текст FPS как в строке состояния, так и в полноэкранном оверлее.
        """
        enabled = bool(enabled)
        if enabled == self._game_indicators_in_overlay:
            return False

        controller_1 = self.badges["controller"]
        controller_2 = self.badges["controller_2"]
        if enabled:
            if overlay_layout is None:
                return False
            self._fullscreen_overlay_layout = overlay_layout
            # Оставляем растягиваемое пространство между значком игрока 1 слева
            # и группой игрока 2 с HUD производительности справа.
            if not self._fullscreen_overlay_stretch_added:
                overlay_layout.addStretch(1)
                self._fullscreen_overlay_stretch_added = True

            overlay_parent = overlay_layout.parentWidget()
            self.badges_layout.removeWidget(controller_1)
            controller_1.setParent(overlay_parent)
            overlay_layout.insertWidget(0, controller_1, 0, Qt.AlignTop | Qt.AlignLeft)

            self.badges_layout.removeWidget(controller_2)
            controller_2.setParent(overlay_parent)
            overlay_layout.insertWidget(2, controller_2, 0, Qt.AlignTop | Qt.AlignRight)

            self._metrics_layout.removeWidget(self.fps_label)
            self.fps_label.setParent(overlay_parent)
            overlay_layout.insertWidget(3, self.fps_label, 0, Qt.AlignTop | Qt.AlignRight)
            self._game_indicators_in_overlay = True
            self._sync_controller_indicator_visibility()
            self.fps_label.setVisible(self._fps_visible)
            self._set_windowed_metrics_visibility()
            self._render_fps_metrics()
            self._apply_overlay_label_styles()
            return True

        layout = self._fullscreen_overlay_layout or overlay_layout
        if layout is not None:
            layout.removeWidget(controller_1)
            layout.removeWidget(controller_2)
            layout.removeWidget(self.fps_label)

        controller_1.setParent(self.badges_host)
        self.badges_layout.insertWidget(2, controller_1)
        controller_2.setParent(self.badges_host)
        self.badges_layout.insertWidget(3, controller_2)
        self.fps_label.setParent(self.metrics_host)
        self._metrics_layout.insertWidget(0, self.fps_label, 0)
        self._game_indicators_in_overlay = False
        self._fullscreen_overlay_layout = None
        self._sync_controller_indicator_visibility()
        self.fps_label.setVisible(self._fps_visible)
        self._set_windowed_metrics_visibility()
        self._render_fps_metrics()
        self._apply_overlay_label_styles()
        return True

    def _set_windowed_metrics_visibility(self):
        """Show the FPS/Frame separator only while both metrics share the windowed status bar."""
        visible = bool(self._fps_visible and not self._game_indicators_in_overlay)
        self.frame_label.setVisible(visible)
        self.fps_frame_separator.setVisible(visible)

    def _apply_overlay_label_styles(self):
        """Keep the FPS and frame-time readouts on the active theme accent."""
        c = self._COLORS[self._theme]
        shared_style = (
            f"color: {c['accent']}; font-size: 10px; font-weight: 700; background: transparent;"
        )
        self.fps_label.setStyleSheet(shared_style)
        self.frame_label.setStyleSheet(shared_style)
        self.fps_label.setAlignment(
            (Qt.AlignLeft | Qt.AlignTop) if self._game_indicators_in_overlay
            else (Qt.AlignLeft | Qt.AlignVCenter)
        )
        self.frame_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    def set_fps_metrics(self, fps, target_fps, frame_ms, max_frame_ms,
                        vsync_requested=None, vsync_effective=None):
        """Publish low-cost FPS/frame-pacing metrics to the window or fullscreen HUD."""
        def finite_number(value, fallback=0.0):
            try:
                number = float(value)
                return number if number >= 0.0 and number < 1_000_000.0 else fallback
            except (TypeError, ValueError, OverflowError):
                return fallback

        self._fps_metrics = {
            "fps": finite_number(fps),
            "target_fps": finite_number(target_fps),
            "frame_ms": finite_number(frame_ms),
            "max_frame_ms": finite_number(max_frame_ms),
            "vsync_requested": vsync_requested if isinstance(vsync_requested, bool) else None,
            "vsync_effective": vsync_effective if isinstance(vsync_effective, bool) else None,
        }
        self._render_fps_metrics()

    def _render_fps_metrics(self):
        metrics = self._fps_metrics
        fps = metrics["fps"]
        target = metrics["target_fps"]
        frame_ms = metrics["frame_ms"]
        max_frame_ms = metrics["max_frame_ms"]
        fps_text = f"FPS {fps:.1f} / {target:.2f}" if target > 0 else f"FPS {fps:.1f} / —"
        frame_text = f"Frame {frame_ms:.1f} ms (max {max_frame_ms:.1f})"
        overlay_frame_text = f"Frame  {frame_ms:.1f} ms (max {max_frame_ms:.1f})"
        requested = "ON" if metrics["vsync_requested"] is True else "OFF" if metrics["vsync_requested"] is False else "—"
        effective = "ON" if metrics["vsync_effective"] is True else "OFF" if metrics["vsync_effective"] is False else "—"
        if self._game_indicators_in_overlay:
            text = f"FPS    {fps:.1f} / {target:.2f}\n{overlay_frame_text}\nVSync  {requested} → {effective}" if target > 0 else f"FPS    {fps:.1f} / —\n{overlay_frame_text}\nVSync  {requested} → {effective}"
            if self.fps_label.text() != text:
                self.fps_label.setText(text)
                self.fps_label.setAccessibleName(text.replace("\n", ", "))
                self.fps_label.adjustSize()
        else:
            if self.fps_label.text() != fps_text:
                self.fps_label.setText(fps_text)
                self.fps_label.setAccessibleName(fps_text)
            if self.frame_label.text() != frame_text:
                self.frame_label.setText(frame_text)
                self.frame_label.setAccessibleName(frame_text)

    def update_badges(self, bios_state, shader_active, vsync_enabled, details=None,
                      audio_state=None, controller_state=None, controller_2_state=None):
        """Update persistent indicators. Extra states are optional for API compatibility."""
        details = details or {}
        # False/unknown are both hidden: only a confirmed live connection gets
        # a badge. The same state is used in windowed and immersive fullscreen.
        self._controller_connected["controller"] = controller_state is True
        self._controller_connected["controller_2"] = controller_2_state is True
        values = {
            "bios": (bios_state, "● BIOS", details.get("bios", "BIOS status unknown")),
            "audio": (audio_state, "audio", details.get("audio", "Audio status unavailable")),
            "controller": (controller_state, "controller", details.get("controller", "Player 1 controller status unavailable")),
            "controller_2": (controller_2_state, "controller_2", details.get("controller_2", "Player 2 controller status unavailable")),
            "shader": (shader_active, "wand_sparkles", details.get("shader", "Shader disabled")),
            "vsync": (vsync_enabled, "timer", details.get("vsync", "VSync disabled")),
        }
        changed = False
        for key, (active, text, tooltip) in values.items():
            signature = {"active": active, "text": text, "tooltip": str(tooltip)}
            if self._badge_state.get(key) == signature:
                continue
            self._badge_state[key] = signature
            label = self.badges[key]
            # BIOS remains a text badge; operational and controller badges are SVG-only.
            label.setText(text if key == "bios" else "")
            label.setToolTip(str(tooltip))
            label.setAccessibleName(str(tooltip))
            self._paint_badge(key, active)
            changed = True
        self._sync_controller_indicator_visibility()
        return changed

    def _paint_badge(self, key, active):
        label = self.badges.get(key)
        if label is None:
            return
        c = self._COLORS[self._theme]
        if key == "bios":
            color = "#22C55E" if active is True else "#FFC107" if active is False else c["muted"]
        elif active == "error":
            color = "#FF5757"
        elif active == "warn":
            color = "#FFC107"
        else:
            color = c["accent"] if active else c["muted"]
        if key == "bios":
            label.setStyleSheet(f"color: {color}; font-size: 9px; font-weight: 700; background: transparent;")
            return
        # Keep the established 24x22 footprint; render the SVG inside it so
        # icon silhouettes change color with the existing active/warn/error state.
        label.setStyleSheet("background: transparent;")
        self._render_badge_icon(key, color)

    def _render_badge_icon(self, key, color):
        """Render an embedded SVG into a small transparent pixmap for QLabel."""
        svg_template = self._BADGE_SVGS.get(key)
        label = self.badges.get(key)
        if svg_template is None or label is None:
            return
        svg = svg_template.format(color=color)
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        if not renderer.isValid():
            return
        pixmap = QPixmap(24, 22)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        renderer.render(painter, QRectF(2.0, 1.0, 20.0, 20.0))
        painter.end()
        label.setPixmap(pixmap)

    def set_status(self, kind: str, message: str, ttl_ms: int = 4000):
        """Display one typed event. 0 ms means persistent until replaced."""
        kind = str(kind or "info").strip().lower()
        if kind not in self._PRIORITY:
            kind = "info"
        full = " ".join(str(message or "").replace("\r", " ").replace("\n", " ").split()).strip()
        if not full:
            self.clear_status()
            return True

        old_priority = self._transient_priority
        still_live = self._transient_kind is not None and (self._expiry_timer.isActive() or self._expiry_at == 0)
        priority = self._PRIORITY[kind]
        if still_live and old_priority > priority:
            return False

        ttl_ms = max(0, min(60000, int(ttl_ms)))
        self._expiry_timer.stop()
        self._fade_animation.stop()
        self._transient_kind = kind
        self._transient_priority = priority
        self._transient_full_message = full
        # Keep the complete source text. During a transient event the persistent
        # game-context label is temporarily hidden, allowing this label to use
        # the full left-hand status-bar zone instead of squeezing between both.
        # Eliding is performed only after the layout has given it that space.
        self._transient_message = full
        self._expiry_at = 0 if ttl_ms == 0 else 1
        self.transient_label.setToolTip(full)
        self._paint_transient_kind(kind)
        self._render_labels()
        self._fade_effect.setOpacity(0.0)
        self._fade_animation.start()
        if ttl_ms:
            self._expiry_timer.start(ttl_ms)
        return True

    def _paint_transient_kind(self, kind):
        c = self._COLORS[self._theme]
        color = self._KIND_COLORS.get(kind, c["muted"])
        if kind == "success":
            color = c["accent"]
        icons = {"info": "ℹ", "neutral": "·", "success": "✓", "warn": "⚠", "error": "✕"}
        icon = icons.get(kind, "ℹ")
        self.transient_label.setProperty("kind", kind)
        self.transient_label.setStyleSheet(f"color: {color}; font-size: 10px; font-weight: 600; background: transparent;")
        self.transient_label.setAccessibleName(f"{kind}: {self._transient_full_message}")
        self._transient_icon = icon

    def begin_operation_progress(self, message, percent=0, visible=False):
        """Temporarily replace the left status-bar context with a progress lane."""
        self._operation_progress_active = True
        self._operation_progress_revealed = bool(visible)
        self._operation_progress_message = str(message or "Working…")
        self.operation_progress_label.setText(self._operation_progress_message)
        self.operation_progress_label.setToolTip(self._operation_progress_message)
        self.set_operation_progress(percent, determinate=True)
        self._render_labels()

    def set_operation_progress_message(self, message):
        if not self._operation_progress_active:
            return
        self._operation_progress_message = str(message or "Working…")
        self.operation_progress_label.setText(self._operation_progress_message)
        self.operation_progress_label.setToolTip(self._operation_progress_message)

    def set_operation_progress(self, percent, determinate=True):
        """Update the visible percentage; indeterminate stages use a busy chunk."""
        if not self._operation_progress_active:
            return
        try:
            value = max(0, min(100, int(percent)))
        except (TypeError, ValueError, OverflowError):
            return
        self._operation_progress_value = value
        if determinate:
            self.operation_progress_bar.setRange(0, 100)
            self.operation_progress_bar.setTextVisible(False)
            self.operation_progress_bar.setValue(value)
            self.operation_progress_percent.setText(f"{value}%")
            self.operation_progress_percent.setToolTip(f"{self._operation_progress_message}: {value}%")
            self.operation_progress_bar.setToolTip(f"{self._operation_progress_message}: {value}%")
        else:
            self.operation_progress_bar.setRange(0, 0)
            self.operation_progress_bar.setTextVisible(False)
            self.operation_progress_percent.setText("…")
            self.operation_progress_percent.setToolTip(self._operation_progress_message)
            self.operation_progress_bar.setToolTip(self._operation_progress_message)

    def show_operation_progress(self):
        if not self._operation_progress_active:
            return
        self._operation_progress_revealed = True
        self._render_labels()

    def end_operation_progress(self):
        """Restore the normal context/transient label after a long operation."""
        self._operation_progress_active = False
        self._operation_progress_revealed = False
        self._operation_progress_message = ""
        self.operation_progress_label.clear()
        self.operation_progress_label.setToolTip("")
        self.operation_progress_bar.setRange(0, 100)
        self.operation_progress_bar.setValue(0)
        self.operation_progress_bar.setTextVisible(False)
        self.operation_progress_percent.clear()
        self.operation_progress_percent.setToolTip("Progress percentage")
        self.operation_progress_bar.setToolTip("Progress")
        self._render_labels()

    def _render_labels(self):
        progress_active = bool(self._operation_progress_active and self._operation_progress_revealed)
        if progress_active:
            self.operation_progress_host.show()
            self.game_label.hide()
            self.transient_label.hide()
            self._root_layout.activate()
            return
        self.operation_progress_host.hide()
        active = bool(self._transient_kind and self._transient_message)
        # Notifications replace the game-context text temporarily. Keeping both
        # visible was the source of the cramped middle-column notification.
        self.game_label.setVisible(not active)
        self.transient_label.setVisible(active)
        self._root_layout.activate()

        fm = QFontMetrics(self.game_label.font())
        full = getattr(self, "_context_full", "")
        self.game_label.setText(fm.elidedText(full, Qt.ElideMiddle, max(0, self.game_label.width())))
        if active:
            prefix = getattr(self, "_transient_icon", "ℹ") + "  "
            metrics = QFontMetrics(self.transient_label.font())
            display = metrics.elidedText(
                prefix + self._transient_message, Qt.ElideRight,
                max(0, self.transient_label.width())
            )
            self.transient_label.setText(display)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._render_labels()

    def _expire_transient(self):
        self.transient_label.setText("")
        self.transient_label.setToolTip("")
        self._expired_priority_reset()
        self._render_labels()

    def clear_status(self):
        self._expiry_timer.stop()
        self._fade_animation.stop()
        self.transient_label.setText("")
        self.transient_label.setToolTip("")
        self._expired_priority_reset()
        self._render_labels()

    def text(self):
        """Return current transient display text for diagnostics/tests."""
        return self.transient_label.text()
