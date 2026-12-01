# -*- coding: utf-8 -*-
"""Video surface lifecycle, display-mode transitions and incremental runtime settings.

The methods are kept as a mixin so MainWindow remains the public window class.
"""
from __future__ import annotations

import copy
import os
import sys

from PyQt5.QtWidgets import QApplication, QSizePolicy
from PyQt5.QtCore import Qt, QTimer, QEvent
from PyQt5.QtGui import QFontMetrics

from gui.video_widgets import EmulatorQtWidget, EmulatorOpenGLWidget
from gui.runtime_settings import _runtime_settings_changed_keys



class MainWindowVideoMixin:
    """Video surface lifecycle, display-mode transitions and incremental runtime settings."""

    def _create_video_surface(self, use_opengl, parent=None):
        cls = EmulatorOpenGLWidget if bool(use_opengl) else EmulatorQtWidget
        # Construct the replacement directly under its final page. Creating a
        # top-level QOpenGLWidget and then inserting it into the page sends
        # WindowChangeInternal through Qt's backing-store path; on Windows that
        # transition can synchronously initialize/rebind the WGL surface and
        # stall the UI for several hundred milliseconds.
        widget = cls(parent)
        widget.setObjectName("ScreenLabel")
        widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        widget.setFocusPolicy(Qt.StrongFocus)
        widget.setMouseTracking(True)
        return widget


    def _shader_file_signature(self, path):
        """Return a cheap stable signature for the selected GLSL file on Save."""
        if not path or str(path) == "__NONE__":
            return None
        panel = getattr(self, "settings_panel", None)
        manager = getattr(panel, "shader_manager", None)
        signature_fn = getattr(manager, "_file_signature", None)
        if callable(signature_fn):
            try:
                return signature_fn(str(path))
            except Exception:
                return None
        try:
            stat = os.stat(str(path))
            return (os.path.normcase(os.path.abspath(str(path))),
                    int(getattr(stat, "st_mtime_ns", int(stat.st_mtime * 1_000_000_000))),
                    int(stat.st_size))
        except OSError:
            return None


    def _replace_video_surface(self, use_opengl):
        use_opengl = bool(use_opengl)
        current_is_gl = isinstance(self.screen_label, EmulatorOpenGLWidget)
        if current_is_gl == use_opengl:
            return True

        old = self.screen_label
        layout = old.parentWidget().layout() if old.parentWidget() is not None else None
        if layout is None:
            return False

        # Clear the old OpenGL resources before creating/reparenting overlays
        # for a replacement. If the context cannot be made current, keep the
        # current surface intact rather than detaching live GL objects.
        if isinstance(old, EmulatorOpenGLWidget):
            if not old._cleanup_gl_resources():
                if sys.stdout is not None:
                    print("[VIDEO] Surface replacement aborted: OpenGL cleanup failed")
                    sys.stdout.flush()
                return False

        # Preserve the currently working GLSL selection when replacing a live
        # OpenGL surface; when returning from Qt rendering, take the configured
        # selection from the Settings panel so switching OpenGL back on restores it.
        panel = getattr(self, "settings_panel", None)
        configured_shader = "__NONE__"
        configured_params = {}
        try:
            panel_data = getattr(panel, "data", {}) or {}
            configured_shader = panel_data.get("shader", "__NONE__") or "__NONE__"
            params_map = panel_data.get("shader_params", {})
            configured_params = params_map.get(configured_shader, {}) if isinstance(params_map, dict) else {}
            combo = getattr(panel, "shader_combo", None)
            if combo is not None:
                configured_shader = combo.currentData() or "__NONE__"
                params_map = panel_data.get("shader_params", {})
                configured_params = params_map.get(configured_shader, {}) if isinstance(params_map, dict) else {}
        except Exception:
            pass
        if isinstance(old, EmulatorOpenGLWidget) and getattr(old, "shader_path", "__NONE__") != "__NONE__":
            configured_shader = old.shader_path
            configured_params = dict(getattr(old, "_shader_params", {}) or {})

        new = self._create_video_surface(use_opengl, old.parentWidget())
        # The fullscreen badge container travels with the active video surface;
        # its status-bar QLabel children remain the same widgets during a switch.
        fullscreen_badges = getattr(self, "fullscreen_badge_overlay", None)
        if fullscreen_badges is not None:
            fullscreen_badges.setParent(new)
        # Copy presentation state before the widget enters the layout.
        for attr, setter, default in (
            ("keep_aspect_ratio", new.set_keep_aspect_ratio, False),
            ("overscan", new.set_overscan, False),
            ("overscan_core_managed", new.set_overscan_core_managed, False),
            ("aspect_mode", new.set_aspect_mode, "Исходное"),
            ("content_aspect_ratio", new.set_content_aspect_ratio, 4.0 / 3.0),
            ("use_core_aspect_ratio", new.set_use_core_aspect_ratio, False),
            ("integer_scaling", new.set_integer_scaling, False),
            ("filtering", new.set_filtering, False),
            ("vsync", new.set_vsync, False),
            ("scale_mode", new.set_scale, "Автоматически"),
            ("resolution_mode", new.set_resolution, "Автоматически"),
            ("immersive_fullscreen", new.set_immersive_fullscreen, False),
        ):
            try:
                value = getattr(old, attr)
            except Exception:
                value = default
            setter(value)
        if getattr(old, "frame_image", None) is not None:
            new.frame_image = old.frame_image.copy()
        if use_opengl and hasattr(new, "set_shader"):
            try:
                if not new.set_shader(configured_shader, configured_params):
                    print(f"[VIDEO] Existing shader could not be restored on new surface: {configured_shader}")
            except Exception as exc:
                print("[VIDEO] Shader restore warning:", repr(exc))

        if hasattr(self, "fullscreen_status_label"):
            self.fullscreen_status_label.setParent(self.pages)
            self.fullscreen_status_label.raise_()

        index = layout.indexOf(old)
        layout.removeWidget(old)
        old.setParent(None)
        old.deleteLater()
        self.screen_label = new
        # The new widget starts with default per-surface flags. Force the next
        # frame to reapply active-core aspect and core-managed Overscan state.
        self._video_aspect_token = None
        if index >= 0:
            layout.insertWidget(index, new)
        else:
            layout.addWidget(new)
        new.show()
        if fullscreen_badges is not None:
            fullscreen_badges.raise_()
        if hasattr(self, "fullscreen_status_label"):
            self.fullscreen_status_label.raise_()
        # Replacing the video widget must not steal the Settings panel focus.
        # Settings lives on pages index 3; outside Settings the game surface
        # remains the intended keyboard/controller focus target.
        if self.pages.currentIndex() != 3:
            self.screen_label.setFocus(Qt.OtherFocusReason)
        self.position_game_menu()
        self._update_video_overlays_position()
        self.screen_label.update()
        return True


    def _hide_fullscreen_status(self):
        """Hide expired fullscreen feedback; game context stays in the normal status bar."""
        timer = getattr(self, "_fullscreen_status_timer", None)
        if timer is not None:
            timer.stop()
        label = getattr(self, "fullscreen_status_label", None)
        if label is not None:
            label.hide()
            label.clear()
            label.setToolTip("")

    def _on_fullscreen_page_changed(self, page_index):
        """Never let game-status overlays cover controls on non-game pages."""
        if int(page_index) != 0:
            self._hide_fullscreen_status()

    def _show_fullscreen_status(self, text, duration_ms=2200, kind="info"):
        """Show a full-width left-aligned temporary notification in immersive fullscreen."""
        label = getattr(self, "fullscreen_status_label", None)
        host = getattr(self, "pages", None)
        if (label is None or host is None
                or not getattr(self, "immersive_fullscreen", False)
                or host.currentIndex() != 0):
            return

        message = str(text or "").strip()
        if not message:
            return

        available_width = max(180, int(host.width()) - 32)
        metrics = QFontMetrics(label.font())
        # Use the entire status row. Elide only if the notification is genuinely
        # wider than the active display, never because the game title and FPS
        # widgets are competing for the same narrow strip.
        message = metrics.elidedText(message, Qt.ElideRight, max(120, available_width - 4))
        label.setMaximumWidth(available_width)
        label.setText(message)
        label.setToolTip(str(text or "").strip())
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        kind_colors = {
            "info": "#9CA3AF", "neutral": "#9CA3AF",
            "success": "#00F2FE", "warn": "#FFC107", "error": "#FF5757",
        }
        theme_accent = {
            "TEAL": "#00F2FE", "GRAPHITE": "#0A84FF",
            "STEEL_AQUA": "#56C4DC",
        }.get(str(getattr(self, "current_theme", "TEAL")), "#00F2FE")
        color = theme_accent if str(kind) == "success" else kind_colors.get(str(kind), theme_accent)
        label.setStyleSheet(
            f"color: {color}; background: transparent; border: none; "
            "border-radius: 0px; padding: 0px; font-size: 12px; font-weight: 700;"
        )
        label.adjustSize()
        label.show()
        self._update_video_overlays_position()
        label.raise_()
        self._fullscreen_status_timer.start(max(500, int(duration_ms)))


    def _set_fullscreen_status_badges(self, enabled):
        """Временно перенести индикаторы геймпада и FPS поверх игрового изображения."""
        overlay = getattr(self, "fullscreen_badge_overlay", None)
        bar = getattr(self, "status_bar", None)
        if overlay is None or bar is None:
            return
        if enabled:
            bar.move_game_indicators_to_overlay(
                getattr(self, "fullscreen_badge_overlay_layout", None), True
            )
            overlay.show()
            overlay.raise_()
        else:
            bar.move_game_indicators_to_overlay(
                getattr(self, "fullscreen_badge_overlay_layout", None), False
            )
            overlay.hide()

    def _update_video_overlays_position(self):
        if not hasattr(self, "screen_label"):
            return

        # The status-bar's live Player 1/Player 2/FPS widgets are reparented into
        # this transparent host only for immersive fullscreen. Their layout
        # performs the positioning, including the three-line performance HUD.
        badge_overlay = getattr(self, "fullscreen_badge_overlay", None)
        badge_bar = getattr(self, "status_bar", None)
        if badge_overlay is not None:
            overlay_active = bool(
                getattr(self, "immersive_fullscreen", False)
                and getattr(badge_bar, "_game_indicators_in_overlay", False)
            )
            if overlay_active:
                badge_overlay.setGeometry(0, 0, max(1, self.screen_label.width()), 70)
                badge_overlay.show()
                badge_overlay.raise_()
            else:
                badge_overlay.hide()

        fullscreen_status = getattr(self, "fullscreen_status_label", None)
        if fullscreen_status is not None and not fullscreen_status.isHidden():
            host = getattr(self, "pages", None)
            if host is not None:
                host_width = max(1, host.width())
                host_height = max(1, host.height())
                status_width = max(1, host_width - 32)
                fullscreen_status.setMaximumWidth(status_width)
                status_height = max(20, fullscreen_status.sizeHint().height())
                status_x = 16
                status_y = max(8, host_height - status_height - 12)
                fullscreen_status.setGeometry(status_x, status_y, status_width, status_height)


    def _opengl_setting_clicked(self, checked):
        if self._replace_video_surface(bool(checked)):
            return
        # A failed GL context/resource transition must not leave the switch lying
        # about the renderer actually in use.
        panel = getattr(self, "settings_panel", None)
        control = getattr(panel, "opengl_video", None)
        if control is not None:
            control.blockSignals(True)
            control.setChecked(isinstance(self.screen_label, EmulatorOpenGLWidget))
            control.blockSignals(False)


    def _apply_stick_settings(self, deadzone, sensitivity):
        """Apply stick response settings without rebuilding any other runtime subsystem."""
        self.AXIS_DEADZONE = max(0, min(32768, int(deadzone)))
        self.STICK_SENSITIVITY = max(50, min(200, int(sensitivity)))
        # Changing the response boundary must not leave stale directional
        # button states held inside the core. Release every currently active
        # controller token first, then let fresh SDL axis events rebuild state.
        for player, token_state in list(self.controller_axis_states.items()):
            for token in list(token_state.values()):
                if isinstance(token, set):
                    for action_token in token:
                        action = self._controller_action_for_token(player, action_token)
                        if action:
                            self._send_controller_action(action, False, player, source_token=action_token)
        self.controller_axis_states.clear()
        for player, state in list(self.stick_states.items()):
            bindings = self.controller_bindings.get(player, self.controller_bindings.get(1, {}))
            release_map = {
                'up': ('LSTICK_UP', 'DPAD_UP'), 'down': ('LSTICK_DOWN', 'DPAD_DOWN'),
                'left': ('LSTICK_LEFT', 'DPAD_LEFT'), 'right': ('LSTICK_RIGHT', 'DPAD_RIGHT'),
            }
            for flag, tokens in release_map.items():
                if state.get(flag):
                    action = bindings.get(tokens[0]) or bindings.get(tokens[1])
                    if action:
                        self._send_controller_action(action, False, player, source_token=tokens[0])
        self.stick_states.clear()


    def _stick_trigger_threshold(self):
        """Convert deadzone and sensitivity into a reachable SDL axis threshold.

        SDL controller axes span -32768..32767, not a perfectly symmetric
        +/-32768 range. Return at most 32767 and use inclusive comparisons at
        the call sites so both full-scale directions remain reachable.
        """
        deadzone = max(0, min(32768, int(getattr(self, "AXIS_DEADZONE", 12000))))
        sensitivity = max(50, min(200, int(getattr(self, "STICK_SENSITIVITY", 100))))
        cache_key = (deadzone, sensitivity)
        if getattr(self, "_stick_trigger_threshold_cache_key", None) == cache_key:
            return self._stick_trigger_threshold_cache_value

        threshold = max(1, min(32767, round(deadzone * 100.0 / sensitivity)))
        self._stick_trigger_threshold_cache_key = cache_key
        self._stick_trigger_threshold_cache_value = threshold
        return threshold


    def _stick_axis_active(self, value, direction, was_active=False):
        """Apply a symmetric stick threshold with a small release hysteresis.

        ``direction`` is -1 for negative (left/up) movement and +1 for
        positive (right/down) movement. Hysteresis is applied only while a
        direction is already held; it prevents noisy axes from rapidly
        pressing and releasing at the deadzone boundary.
        """
        threshold = self._stick_trigger_threshold()
        if was_active:
            threshold = max(1, threshold - min(2048, threshold // 8))
        value = int(value)
        return value <= -threshold if int(direction) < 0 else value >= threshold


    def _refresh_active_core_settings(self):
        """Sync core-specific settings from the actually loaded game."""
        bridge = getattr(self, "bridge", None)
        active = None
        if bridge is not None and bool(getattr(bridge, "rom_loaded", False)):
            active = getattr(bridge, "_active_engine", None)
        panel = getattr(self, "settings_panel", None)
        if panel is not None and hasattr(panel, "set_active_core_context"):
            panel.set_active_core_context(active)
            self._apply_input_settings(panel.data)


    def apply_runtime_settings(self, data):
        """Apply only changed runtime settings instead of rebuilding every subsystem.

        Shader selection emits a complete settings snapshot for live preview. The
        old implementation treated that as a full reset: it reapplied WGL VSync,
        resent every core's options, rebuilt controller mappings and called update()
        on all video properties. That caused unnecessary Qt invalidations and could
        stall the interface while switching settings. Keep full initialization on
        the first call, then update only the affected runtime domains.
        """
        data = data if isinstance(data, dict) else {}
        previous = getattr(self, "_runtime_settings_snapshot", None)
        changed_keys = _runtime_settings_changed_keys(previous, data)
        first_application = changed_keys is None

        def changed(*keys):
            return first_application or any(key in changed_keys for key in keys)

        if not first_application and changed("video_output_screen"):
            self.move_main_window_to_screen(str(data.get("video_output_screen", "") or ""))

        # Theme is a persistent GUI setting. Missing/invalid values always fall
        # back to the default Teal theme. A direct theme-button action may already
        # have applied it, so compare against the live theme as well as the snapshot.
        theme = str(data.get("theme", "TEAL")).upper()
        if theme not in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
            theme = "TEAL"
        if theme != self.current_theme:
            self.current_theme = theme
            if self._ui_ready:
                # Runtime theme changes must use the same staged style coordinator
                # as the theme button so no settings-save path reinstates the old
                # monolithic >400 ms UI block.
                self._apply_styles_staged()
                self.update_navigation_text()

        # An OpenGL toggle is the one setting that can replace the entire video
        # widget. Apply the full presentation state only for initial setup or a
        # surface transition; ordinary changes (including shaders) must not churn
        # unrelated QWidget/OpenGL state.
        opengl_value = bool(data.get("opengl_video", False))
        opengl_setting_changed = changed("opengl_video")
        previous_screen = self.screen_label
        if opengl_setting_changed and not self._replace_video_surface(opengl_value):
            # Abort only the renderer toggle; preserve other settings in this snapshot.
            opengl_value = isinstance(self.screen_label, EmulatorOpenGLWidget)
            data["opengl_video"] = opengl_value
            panel = getattr(self, "settings_panel", None)
            control = getattr(panel, "opengl_video", None)
            if control is not None:
                control.blockSignals(True)
                control.setChecked(opengl_value)
                control.blockSignals(False)
            opengl_setting_changed = False
        surface_changed = self.screen_label is not previous_screen
        reset_video_presentation = first_application or opengl_setting_changed or surface_changed
        screen = self.screen_label

        if reset_video_presentation or changed("scale"):
            screen.set_scale(data.get("scale", "Автоматически"))
        if reset_video_presentation or changed("aspect"):
            screen.set_aspect_mode(data.get("aspect", "Исходное"))
        if reset_video_presentation or changed("integer_scaling"):
            screen.set_integer_scaling(bool(data.get("integer_scaling", False)))

        # Resolution is a logical viewport setting and never resizes the normal
        # desktop window. Avoid scheduling a repaint when the value did not change.
        if reset_video_presentation or changed("resolution"):
            screen.set_resolution(str(data.get("resolution", "Автоматически")))
        if reset_video_presentation or changed("filtering"):
            screen.set_filtering(bool(data.get("filtering", False)))
        if first_application or changed("frame_pacing"):
            self.set_frame_pacing_mode(data.get("frame_pacing", "Автоматически"))

        vsync_mode = str(data.get(
            "vsync_mode", "Включено" if data.get("vsync", False) else "Выключено"
        ))
        if vsync_mode in ("Включено", "On"):
            effective_vsync = True
        elif vsync_mode in ("Автоматически", "Automatic"):
            effective_vsync = opengl_value
        else:
            effective_vsync = False
        if reset_video_presentation or changed("vsync_mode", "vsync"):
            # set_vsync() acquires/releases the WGL context. Never do that as a
            # side effect of changing only a shader parameter or UI preference.
            screen.set_vsync(bool(effective_vsync))
        self._vsync_mode = vsync_mode

        settings_panel = getattr(self, "settings_panel", None)
        previous_paths = previous.get("paths", {}) if isinstance(previous, dict) else {}
        current_paths = data.get("paths", {}) if isinstance(data.get("paths", {}), dict) else {}
        shader_folder_changed = bool(
            previous is not None
            and previous_paths.get("shaders", "shaders") != current_paths.get("shaders", "shaders")
        )
        if shader_folder_changed and settings_panel is not None and hasattr(settings_panel, "_refresh_shader_list"):
            try:
                settings_panel._refresh_shader_list(data.get("shader", "__NONE__") or "__NONE__")
                # If the old path no longer exists in the new folder, the list scan
                # clears it to __NONE__; honour that normalized selection in this pass.
                if isinstance(data, dict):
                    data["shader"] = settings_panel.shader_combo.currentData() or "__NONE__"
                settings_panel._shader_force_reload_pending = True
            except Exception as exc:
                print("[VIDEO] Shader list refresh warning:", repr(exc))
        shader_value = data.get("shader", "__NONE__") or "__NONE__"
        shader_file_signature = self._shader_file_signature(shader_value)
        last_shader_signature = getattr(self, "_shader_runtime_file_signature", None)
        shader_file_changed = bool(
            shader_value != "__NONE__"
            and shader_value == (previous.get("shader", "__NONE__") if isinstance(previous, dict) else None)
            and last_shader_signature is not None
            and shader_file_signature is not None
            and shader_file_signature != last_shader_signature
        )
        # Save should also pick up an edited shader at the same path, without
        # requiring the user to switch to another shader first. Scan sets the
        # explicit flag for same-size/same-timestamp edits.
        force_shader_reload = bool(
            getattr(settings_panel, "_shader_force_reload_pending", False) or shader_file_changed
        )
        shader_params = data.get("shader_params", {})
        selected_params = (
            shader_params.get(shader_value, {}) if isinstance(shader_params, dict) else {}
        )
        old_shader_value = previous.get("shader", "__NONE__") if isinstance(previous, dict) else None
        old_shader_params_map = previous.get("shader_params", {}) if isinstance(previous, dict) else {}
        old_selected_params = (
            old_shader_params_map.get(old_shader_value, {})
            if isinstance(old_shader_params_map, dict) else {}
        )
        selected_shader_changed = (
            first_application
            or opengl_setting_changed
            or shader_value != old_shader_value
            or selected_params != old_selected_params
            or force_shader_reload
        )
        if selected_shader_changed and hasattr(screen, "set_shader"):
            shader_applied = False
            try:
                shader_applied = screen.set_shader(
                    shader_value if shader_value != "__NONE__" else "__NONE__",
                    selected_params,
                    force_reload=force_shader_reload,
                ) is not False
            except TypeError:
                # Compatibility with a renderer implementation from a plugin/test double.
                shader_applied = screen.set_shader(
                    shader_value if shader_value != "__NONE__" else "__NONE__", selected_params
                ) is not False
            if shader_applied:
                self._shader_runtime_file_signature = shader_file_signature
                if settings_panel is not None:
                    settings_panel._shader_force_reload_pending = False
            elif getattr(self, "_shader_runtime_file_signature", None) is None:
                # Preserve a baseline after an initial compile failure so editing
                # that file later is detected by the next Save.
                self._shader_runtime_file_signature = shader_file_signature

        bridge = getattr(self, "bridge", None)
        if bridge is not None and hasattr(bridge, "set_genesis_options") and changed(
            # Existing per-core audio/video options.
            "genesis_psg_preamp", "genesis_fm_preamp", "genesis_cdda_volume",
            "genesis_pcm_volume", "genesis_audio_filter", "genesis_lowpass_range",
            "genesis_audio_eq_low", "genesis_audio_eq_mid", "genesis_audio_eq_high",
            "genesis_video_filter", "genesis_lcd_filter", "bsnes_no_sprite_limit",
            "genesis_aspect_ratio", "genesis_borders", "genesis_gun_cursor",
            "genesis_gun_input", "genesis_invert_mouse",
            # Added video and system options, the shared mono/stereo source,
            # and all advanced channel-mixer values. A change to any single
            # field must stage the whole Genesis settings snapshot for GET_VARIABLE.
            "genesis_render", "genesis_gg_extra", "genesis_left_border", "audio_channels",
            "genesis_ym2413", "genesis_ym2413_core", "genesis_ym2612",
            "genesis_system_bram", "genesis_cart_bram", "genesis_cart_size", "genesis_cd_precache",
            "genesis_frameskip", "genesis_frameskip_threshold", "genesis_lock_on",
            "genesis_overclock", "genesis_force_dtack", "genesis_addr_error",
            "genesis_cd_latency", "genesis_enhanced_vscroll", "genesis_enhanced_vscroll_limit",
            "genesis_psg_channel_0", "genesis_psg_channel_1", "genesis_psg_channel_2", "genesis_psg_channel_3",
            "genesis_md_channel_0", "genesis_md_channel_1", "genesis_md_channel_2", "genesis_md_channel_3", "genesis_md_channel_4", "genesis_md_channel_5",
            "genesis_sms_fm_channel_0", "genesis_sms_fm_channel_1", "genesis_sms_fm_channel_2", "genesis_sms_fm_channel_3", "genesis_sms_fm_channel_4", "genesis_sms_fm_channel_5", "genesis_sms_fm_channel_6", "genesis_sms_fm_channel_7", "genesis_sms_fm_channel_8",
        ):
            self.bridge.set_genesis_options(data)
        if bridge is not None and hasattr(bridge, "set_bsnes_options") and changed(
            "bsnes_no_sprite_limit", "bsnes_dsp_cubic", "bsnes_gamma",
            "bsnes_video_filter", "bsnes_ppu_deinterlace", "bsnes_blur_emulation",
            "bsnes_ppu_overscan_v", "bsnes_aspect_ratio",
            "bsnes_touchscreen_lightgun", "bsnes_touchscreen_lightgun_superscope_reverse",
            # Additional native bsnes video, DSP and system/performance options.
            "bsnes_video_luminance", "bsnes_video_saturation",
            "bsnes_mode7_scale", "bsnes_mode7_perspective", "bsnes_mode7_supersample",
            "bsnes_mode7_mosaic", "bsnes_hide_sgb_border", "bsnes_ppu_no_vram_blocking",
            "bsnes_dsp_fast", "bsnes_dsp_echo_shadow", "bsnes_cpu_overclock",
            "bsnes_sa1_overclock", "bsnes_sfx_overclock", "bsnes_cpu_fastmath",
            "bsnes_hotfixes", "bsnes_entropy", "bsnes_coprocessor_delayed_sync",
            "bsnes_coprocessor_prefer_hle", "bsnes_run_ahead", "sgb_bios_preference",
        ):
            self.bridge.set_bsnes_options(data)
        if bridge is not None and hasattr(bridge, "set_mgba_options"):
            bridge.set_mgba_options(data)
        if bridge is not None and hasattr(bridge, "set_nestopia_options") and changed(
            "system_region", "aspect", "overscan", "bsnes_no_sprite_limit",
            "nestopia_fds_auto_insert", "nestopia_fds_savefile_format", "nestopia_palette",
            "nestopia_audio_filter", "nestopia_dmc_pop_reducer",
            "nestopia_audio_vol_sq1", "nestopia_audio_vol_sq2", "nestopia_audio_vol_tri",
            "nestopia_audio_vol_noise", "nestopia_audio_vol_dpcm", "nestopia_audio_vol_fds",
            "nestopia_audio_vol_mmc5", "nestopia_audio_vol_vrc6", "nestopia_audio_vol_vrc7",
            "nestopia_audio_vol_n163", "nestopia_audio_vol_s5b",
            # Native Nestopia input-device options are staged through the same callback.
            "nestopia_arkanoid_device", "nestopia_arkanoid_paddle_range",
            "nestopia_zapper_device", "nestopia_show_crosshair",
            "nestopia_blargg_filter", "nestopia_genie_distortion", "nestopia_adapter",
            "nestopia_button_shift", "nestopia_turbo_pulse", "nestopia_ram_power_state",
        ):
            self.bridge.set_nestopia_options(data)

        if bridge is not None and hasattr(bridge, "set_system_options") and changed(
            "system", "system_region", "bios_enabled", "engine"
        ):
            # Stage region/routing only when routing preferences really changed;
            # this must not run during a shader-only live preview.
            selected_region = getattr(self, "_launch_region_override", None) or data.get("system_region", "auto") or "auto"
            self.bridge.set_system_options(
                data.get("system", "auto"),
                selected_region,
                data.get("bios_enabled", True),
                data.get("engine", "auto"),
                {"system_region": data.get("system_region", "auto")},
            )
            self._refresh_retro_action_profile()

        if not self._sram_timer.isActive():
            self._sram_timer.start(15000)
        if bridge is not None and hasattr(bridge, "set_runtime_paths") and changed("paths"):
            bridge.set_runtime_paths(data.get("paths", {}))
            config_path_changed = self._sync_library_config_path()
            if config_path_changed and getattr(self, "_ui_ready", False):
                self._load_library_config()
                self.refresh_library(force_scan=False)
            # A configured ROM directory is an additional Library root, not a
            # replacement for the user's existing manually-added roots.
            rom_root = str((data.get("paths", {}) or {}).get("rom", "") or "").strip()
            if rom_root and os.path.isdir(rom_root) and getattr(self, "_ui_ready", False):
                normalized_root = os.path.normcase(os.path.abspath(rom_root))
                existing_roots = {os.path.normcase(os.path.abspath(p)) for p in getattr(self, "_library_folder_paths", [])}
                if normalized_root not in existing_roots:
                    self._library_folder_paths.append(os.path.abspath(rom_root))
                    self._library_folder_paths.sort(key=str.casefold)
                    self._save_library_config()
                    self.refresh_library(force_scan=False)

        # Keep the existing atomic audio reopen signature, and avoid even the
        # cheap volume/mute calls when their stream state did not change.
        audio_signature = (
            str(data.get("audio_rate", "44.1 kHz")),
            str(data.get("audio_output_device", "") or ""),
            str(data.get("audio_latency", "Автоматически")),
            bool(data.get("audio_buffer_sync", True)),
            str(data.get("audio_buffer_size", "Автоматически")),
            str(data.get("audio_channels", "Стерео")),
            int(data.get("audio_stereo_separation", 100)),
            str(data.get("audio_filter", "Выключен")),
            str(data.get("audio_fm_psg_balance", "Нормальный")),
        )
        if audio_signature != self._last_audio_runtime_signature:
            rate_map = {"22.05 kHz": 22050, "44.1 kHz": 44100, "48 kHz": 48000}
            latency_map = {"Автоматически": 0, "Низкая": 1, "Средняя": 2, "Высокая": 3,
                           "Automatic": 0, "Low": 1, "Medium": 2, "High": 3}
            buffer_size_map = {"Автоматически": 0, "512": 1, "1024": 2, "2048": 3, "4096": 4,
                               "Automatic": 0}
            if bridge is not None:
                if hasattr(bridge, "set_audio_output_device"):
                    bridge.set_audio_output_device(str(data.get("audio_output_device", "") or ""))
                bridge.configure_audio(
                    rate_map.get(str(data.get("audio_rate", "44.1 kHz")), 44100),
                    latency_map.get(str(data.get("audio_latency", "Автоматически")), 0),
                    buffer_size_map.get(str(data.get("audio_buffer_size", "Автоматически")), 0),
                    bool(data.get("audio_buffer_sync", True)),
                )
                if hasattr(bridge, "set_audio_stereo_separation"):
                    bridge.set_audio_stereo_separation(int(data.get("audio_stereo_separation", 100)))
                if hasattr(bridge, "set_audio_channels"):
                    channels_value = str(data.get("audio_channels", "Стерео"))
                    bridge.set_audio_channels(1 if channels_value in ("Моно", "Mono") else 0)
                if hasattr(bridge, "set_audio_filter"):
                    filter_map = {"Выключен": 0, "Низкий": 1, "Средний": 2, "Высокий": 3,
                                  "Off": 0, "Low": 1, "Medium": 2, "High": 3}
                    bridge.set_audio_filter(filter_map.get(str(data.get("audio_filter", "Выключен")), 0))
                if hasattr(bridge, "set_audio_fm_psg_balance"):
                    balance_map = {"Нормальный": 0, "FM +": 1, "PSG +": 2, "Normal": 0}
                    bridge.set_audio_fm_psg_balance(
                        balance_map.get(str(data.get("audio_fm_psg_balance", "Нормальный")), 0)
                    )
            self._last_audio_runtime_signature = audio_signature

        if changed("volume"):
            self.set_audio_volume(max(0, min(100, int(data.get("volume", 100)))))
        if changed("sound"):
            self.set_audio_mute(not bool(data.get("sound", True)))
        if changed("audio_video_sync"):
            self.audio_video_sync = bool(data.get("audio_video_sync", True))
            self._av_sync_integrator = 0.0

        # Input bindings only need a rebuild for profile/routing changes. Stick
        # threshold edits use their dedicated lightweight path so a shader change
        # cannot release held buttons or recreate all controller maps.
        input_bindings_changed = changed(
            "keyboard_profiles", "controller_profiles", "player1", "player2",
            "controller1", "controller2", "engine", "system",
        )
        stick_settings_changed = changed("stick_deadzone", "stick_sensitivity")
        if input_bindings_changed:
            self._apply_input_settings(data)
        elif stick_settings_changed:
            self._apply_stick_settings(
                int(data.get("stick_deadzone", 12000)),
                int(data.get("stick_sensitivity", 100)),
            )

        if reset_video_presentation or changed("overscan"):
            # Overscan affects crop only; it must not switch window/fullscreen mode.
            screen.set_overscan(bool(data.get("overscan", False)))

        fullscreen_changed = first_application or changed("fullscreen") or reset_video_presentation
        if fullscreen_changed:
            if not self._ui_ready:
                screen.set_keep_aspect_ratio(bool(data.get("fullscreen", False)))
            elif not self.immersive_fullscreen:
                if bool(data.get("fullscreen")) and not self.isFullScreen():
                    self.showFullScreen()
                elif not bool(data.get("fullscreen")) and self.isFullScreen():
                    self.showNormal()
                self.side_bar.show()
                self.status_label.show()
                self.title_bar.show()
                screen.set_keep_aspect_ratio(bool(data.get("fullscreen", False)))

        visibility_changed = first_application or changed("show_controller_status", "show_fps")
        if changed("show_controller_status"):
            self.controller_status_visible = bool(data.get("show_controller_status", True))
        elif first_application:
            self.controller_status_visible = bool(data.get("show_controller_status", True))
        if first_application or changed("show_fps"):
            # Apply the saved FPS preference even when it was already true before
            # signals were connected during SettingsPanel construction.
            self._set_fps_visible(bool(data.get("show_fps", False)))
        controller_display_changed = (
            first_application or changed("show_controller_status") or input_bindings_changed
        )
        if controller_display_changed:
            self._refresh_controller_display()
        if (reset_video_presentation or fullscreen_changed or visibility_changed
                or changed("scale", "aspect", "resolution")):
            self._update_video_overlays_position()

        # Live Settings must retain focus. When runtime settings are applied from
        # elsewhere, preserve the established focus handoff to the game surface.
        if (first_application or bool(changed_keys)) and self.pages.currentIndex() != 3:
            self.setFocus()
        # The persistent status strip depends on routing/BIOS/shader/VSync state,
        # not on unrelated presentation controls or controller profile edits.
        # Avoid walking and rewriting status metadata on every settings emission.
        if first_application or changed(
            "system_region", "system", "engine", "paths", "bios_enabled",
            "shader", "shader_params", "opengl_video", "vsync_mode", "vsync",
            "sound", "audio_output_device", "audio_rate",
        ):
            self._refresh_status_context()

        # Store an owned snapshot only after all application steps completed. A
        # deep copy is essential: callers often pass SettingsPanel.data itself and
        # mutate nested profile/parameter maps in place between emissions.
        self._runtime_settings_snapshot = copy.deepcopy(data)


    def apply_saved_output_screen(self):
        """Move the complete BlackBoxEmu window to the configured Qt screen."""
        panel = getattr(self, "settings_panel", None)
        data = getattr(panel, "data", {}) or {}
        return self.move_main_window_to_screen(str(data.get("video_output_screen", "") or ""))

    def move_main_window_to_screen(self, screen_name=""):
        """Move the complete top-level window; fullscreen then belongs to that screen."""
        screens = list(QApplication.screens() or [])
        if not screens:
            return False
        token = str(screen_name or "").strip()
        target = None
        if token:
            for index, screen in enumerate(screens, 1):
                candidate_name = str(screen.name() or "").strip() or f"screen-{index}"
                if candidate_name == token:
                    target = screen
                    break
        else:
            target = QApplication.primaryScreen()
        if target is None:
            # A disconnected saved display must never strand the application.
            target = QApplication.primaryScreen() or screens[0]
        if target is None:
            return False

        handle = self.windowHandle()
        current = handle.screen() if handle is not None else QApplication.screenAt(self.frameGeometry().center())
        current_name = str(current.name() or "").strip() if current is not None else ""
        target_name = str(target.name() or "").strip()
        if current is target or (current_name and target_name and current_name == target_name):
            return True

        was_immersive = bool(getattr(self, "immersive_fullscreen", False))
        was_fullscreen = bool(self.isFullScreen() and not was_immersive)
        was_maximized = bool(self.isMaximized() and not was_immersive and not was_fullscreen)

        # Return to the normal geometry before moving a native top-level window.
        if was_immersive:
            self.exit_immersive_fullscreen()
        elif was_fullscreen or was_maximized:
            normal = self.normalGeometry()
            self.showNormal()
            if normal.isValid():
                self.setGeometry(normal)

        if handle is not None:
            try:
                handle.setScreen(target)
            except Exception as exc:
                print(f"[VIDEO][DISPLAY] QWindow.setScreen failed: {exc!r}")

        area = target.availableGeometry()
        width = max(1, int(self.width()))
        height = max(1, int(self.height()))
        x = int(area.x() + (area.width() - width) / 2)
        y = int(area.y() + (area.height() - height) / 2)
        self.move(x, y)

        if was_immersive:
            # enter_immersive_fullscreen captures this newly centered normal rect
            # and restores to the same selected display when fullscreen is exited.
            self.enter_immersive_fullscreen()
        elif was_fullscreen:
            self.showFullScreen()
        elif was_maximized:
            self.showMaximized()
        else:
            self.show()
        self.activateWindow()
        print(f"[VIDEO][DISPLAY] application moved to {target.name()!r} geometry={area.width()}x{area.height()}")
        return True

    def show_initial_window_state(self):
        """Show the fully styled window in its saved mode, once construction ends."""
        if getattr(self, "_initial_window_state_applied", False):
            return
        self._initial_window_state_applied = True
        data = getattr(getattr(self, "settings_panel", None), "data", {}) or {}
        self.move_main_window_to_screen(str(data.get("video_output_screen", "") or ""))

        # Preserve the two existing modes, but apply them only after init_ui()
        # has installed stylesheets and completed the persistent widget tree.
        if bool(data.get("game_fullscreen", False)):
            self.enter_immersive_fullscreen()
            QTimer.singleShot(0, self._update_video_overlays_position)
            return

        fullscreen = bool(data.get("fullscreen", False))
        self._sync_fullscreen_setting_controls(game_fullscreen=False, fullscreen=fullscreen)
        self.side_bar.show()
        self.status_label.show()
        self.title_bar.show()
        self.screen_label.set_keep_aspect_ratio(fullscreen)
        if fullscreen:
            self.showFullScreen()
        else:
            self.show()
        # The save-page layout depends on the actual window mode. Apply it
        # after the initial show so a saved Fullscreen state gets fullscreen
        # metrics rather than inheriting the hidden window's normal geometry.
        self._apply_saves_page_presentation(force=True)
        QTimer.singleShot(0, self._update_video_overlays_position)


    def _sync_fullscreen_setting_controls(self, game_fullscreen=False, fullscreen=False):
        """Keep the two saved fullscreen modes mutually exclusive and truthful."""
        panel = getattr(self, "settings_panel", None)
        if panel is None:
            return
        game_control = getattr(panel, "game_fullscreen", None)
        normal_control = getattr(panel, "fullscreen", None)
        if game_control is not None and game_control.isChecked() != bool(game_fullscreen):
            game_control.setChecked(bool(game_fullscreen))
        if normal_control is not None and normal_control.isChecked() != bool(fullscreen):
            normal_control.setChecked(bool(fullscreen))


    def _fullscreen_setting_clicked(self, checked):
        """Apply ordinary fullscreen immediately while preserving mode exclusivity."""
        if self.immersive_fullscreen:
            self.exit_immersive_fullscreen()
        self._sync_fullscreen_setting_controls(game_fullscreen=False, fullscreen=bool(checked))
        if checked and not self.isFullScreen():
            self.showFullScreen()
        elif not checked and self.isFullScreen():
            self.showNormal()
        self.side_bar.show()
        self.status_label.show()
        self.title_bar.show()
        self.screen_label.set_keep_aspect_ratio(bool(checked))
        self.setFocus()


    def _game_fullscreen_setting_clicked(self, checked):
        """Toggle the same clean game-only fullscreen used by double-click."""
        if checked:
            self.enter_immersive_fullscreen()
        else:
            self.exit_immersive_fullscreen()


    def toggle_fullscreen(self):
        # F11 / title-bar button = ordinary Fullscreen with the GUI sidebar.
        # Immersive mode is intentionally handled separately by double-click/Overscan.
        if self.immersive_fullscreen:
            self.exit_immersive_fullscreen()
            return
        if self.isFullScreen():
            self.showNormal()
            self.side_bar.show()
            self.status_label.show()
            self.title_bar.show()
            self.screen_label.set_keep_aspect_ratio(False)
        else:
            self.showFullScreen()
            self.side_bar.show()
            self.status_label.show()
            self.title_bar.show()
            self.screen_label.set_keep_aspect_ratio(True)
        self._sync_fullscreen_setting_controls(game_fullscreen=False, fullscreen=self.isFullScreen())
        self._apply_saves_page_presentation()
        self.setFocus()


    def _set_immersive_viewport(self, enabled: bool):
        """Toggle logical fullscreen presentation only; never resize widgets."""
        self.screen_label.set_immersive_fullscreen(bool(enabled))
        self.screen_label.updateGeometry()
        self.screen_label.update()


    def _prewarm_first_frame_video_resources(self):
        """Prepare shader resources before the new game's frame timer starts."""
        screen = getattr(self, "screen_label", None)
        bridge = getattr(self, "bridge", None)
        if not isinstance(screen, EmulatorOpenGLWidget):
            return False
        if getattr(screen, "shader_path", "__NONE__") == "__NONE__":
            return False
        # A QOpenGLWidget can have a pending repaint from the old title when the
        # Library page switches back to Game. Clear that image so it cannot resize
        # the just-prewarmed texture back to the previous title's dimensions.
        screen.begin_new_content_frame()
        size_reader = getattr(bridge, "get_runtime_base_size", None)
        if not callable(size_reader):
            # Keep compatibility with older external bridge adapters. Lazy GL
            # setup remains safe, just not prewarmed for the first frame.
            return False
        try:
            width, height = size_reader()
            return bool(screen.prepare_first_frame_resources(width, height))
        except Exception as exc:
            print(f"[VIDEO][FIRST_FRAME] prewarm deferred: {exc!r}")
            return False


    def _refresh_video_surface(self):
        """Refresh the PyQt5 video widget after a native window mode change."""
        self.screen_label.update()
        if self.is_rom_loaded and not self.game_paused:
            self.update_frame()


    def enter_immersive_fullscreen(self):
        """Enter real monitor fullscreen; Resolution is only a logical paint viewport."""
        if self.immersive_fullscreen:
            return
        was_fullscreen = self.isFullScreen()
        normal_geometry = self.normalGeometry() if was_fullscreen else self.geometry()
        if normal_geometry is not None and normal_geometry.isValid():
            self._pre_immersive_geometry = normal_geometry
        else:
            self._pre_immersive_geometry = self.geometry()
        # If the user enters immersive mode from ordinary fullscreen, first
        # restore the normal geometry so exiting immersive mode returns to the
        # same window size rather than the monitor-sized rectangle.
        if was_fullscreen:
            self.showNormal()
            if self._pre_immersive_geometry.isValid():
                self.setGeometry(self._pre_immersive_geometry)
        self._sync_fullscreen_setting_controls(game_fullscreen=True, fullscreen=False)
        self.immersive_fullscreen = True
        self._apply_saves_page_presentation()
        self._set_fullscreen_status_badges(True)
        if hasattr(self, "body_layout"):
            self._pre_immersive_body_margins = self.body_layout.getContentsMargins()
            self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.title_bar.hide()
        self.side_bar.hide()
        self.status_label.hide()
        self._hide_fullscreen_status()
        self.showFullScreen()
        self._set_immersive_viewport(True)
        self.screen_label.set_keep_aspect_ratio(True)
        self.activateWindow()
        self.screen_label.setFocus(Qt.MouseFocusReason)
        QTimer.singleShot(0, self._refresh_video_surface)
        QTimer.singleShot(50, self._refresh_video_surface)
        if os.environ.get("BBE_VIDEO_DIAGNOSTIC") == "1":
            screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
            sg = screen.geometry() if screen else None
            print(f"[VIDEO TEST] ENTER fullscreen screen={sg.width()}x{sg.height()} window={self.width()}x{self.height()}")


    def exit_immersive_fullscreen(self):
        """Leave fullscreen without resizing the game widget or altering Resolution."""
        if not self.immersive_fullscreen:
            self._set_fullscreen_status_badges(False)
            self._sync_fullscreen_setting_controls(game_fullscreen=False, fullscreen=self.isFullScreen())
            return
        self.immersive_fullscreen = False
        self._set_fullscreen_status_badges(False)
        self._sync_fullscreen_setting_controls(game_fullscreen=False, fullscreen=False)
        self._set_immersive_viewport(False)
        previous = getattr(self, "_pre_immersive_geometry", None)

        # Restore the normal widget/layout state in one pass.  The old code
        # changed margins, window state and geometry in a sequence that could
        # leave the layout one pass out of sync, visibly shifting the GUI to
        # the right after a fullscreen double-click round trip.
        self.showNormal()
        self._apply_saves_page_presentation()
        self.title_bar.show()
        self.side_bar.show()
        self.status_label.show()
        self._fullscreen_status_timer.stop()
        self._hide_fullscreen_status()
        saved_margins = getattr(self, "_pre_immersive_body_margins", (10, 10, 10, 10))
        if hasattr(self, "body_layout"):
            self.body_layout.setContentsMargins(*saved_margins)
            self.body_layout.invalidate()
            self.body_layout.activate()

        # Let Qt reflow the normal layout before restoring the exact previous
        # top-level window geometry, then repeat once on the next event pass.
        QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        if previous is not None and previous.isValid():
            self.setGeometry(previous)

        self.screen_label.set_keep_aspect_ratio(False)
        self.position_game_menu()
        self._position_disk_control()
        self.activateWindow()
        self.raise_()
        self.screen_label.setFocus(Qt.MouseFocusReason)
        if previous is not None and previous.isValid():
            QTimer.singleShot(0, lambda g=previous: self._restore_normal_window_geometry(g))
        if os.environ.get("BBE_VIDEO_DIAGNOSTIC") == "1":
            print(f"[VIDEO TEST] EXIT fullscreen restored window={self.width()}x{self.height()}")
        # Let Qt finish the native fullscreen -> normal transition before
        # forcing the first repaint.
        QTimer.singleShot(0, self._refresh_video_surface)
        QTimer.singleShot(50, self._refresh_video_surface)


    def _restore_normal_window_geometry(self, geometry):
        if not self.immersive_fullscreen and geometry is not None and geometry.isValid():
            self.setGeometry(geometry)
            if hasattr(self, "body_layout"):
                self.body_layout.invalidate()
                self.body_layout.activate()
            self.position_game_menu()
            self._position_disk_control()
