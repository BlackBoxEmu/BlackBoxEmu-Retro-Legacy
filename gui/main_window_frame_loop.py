# -*- coding: utf-8 -*-
"""Adaptive frame scheduling, opt-in frame diagnostics and battery-memory autosave.

The methods are kept as a mixin so MainWindow remains the public window class.
"""
from __future__ import annotations

import time

from PyQt5.QtCore import Qt, QTimer
from gui.video_widgets import EmulatorOpenGLWidget



class MainWindowFrameLoopMixin:
    """Adaptive frame scheduling, opt-in frame diagnostics and battery-memory autosave."""

    def _update_fps_counter(self):
        # Hot-path only while the user has enabled the HUD. Sampling this point
        # measures actual completed video-frame cadence without adding work to
        # the default render path.
        if not self.fps_visible:
            return
        now = time.perf_counter()
        self._fps_frames += 1
        previous = getattr(self, "_fps_frame_last_at", None)
        self._fps_frame_last_at = now
        if previous is not None:
            frame_ms = (now - previous) * 1000.0
            # Discard stale intervals caused by pausing/switching pages, but
            # retain real hitches in the normal running cadence.
            if 0.0 < frame_ms <= 250.0:
                self._fps_frame_ms_sum += frame_ms
                self._fps_frame_ms_count += 1
                self._fps_frame_ms_max = max(self._fps_frame_ms_max, frame_ms)


    def _refresh_fps_overlay(self):
        """Publish FPS, sampled frame cadence and the requested/effective VSync."""
        if not self.fps_visible or not hasattr(self, "status_bar"):
            return
        now = time.perf_counter()
        elapsed = now - self._fps_last_time
        if elapsed <= 0.0:
            return

        self._fps_value = self._fps_frames / elapsed
        self._fps_frames = 0
        self._fps_last_time = now

        target_fps = float(getattr(self, "_target_fps", 0.0) or 0.0)
        nominal_frame_ms = 1000.0 / target_fps if target_fps > 0.0 else 0.0
        if self._fps_frame_ms_count:
            frame_ms = self._fps_frame_ms_sum / self._fps_frame_ms_count
            max_frame_ms = self._fps_frame_ms_max
        else:
            frame_ms = nominal_frame_ms
            max_frame_ms = nominal_frame_ms
        self._fps_frame_ms_sum = 0.0
        self._fps_frame_ms_count = 0
        self._fps_frame_ms_max = 0.0

        screen_widget = getattr(self, "screen_label", None)
        vsync_requested = bool(getattr(screen_widget, "vsync", False)) if screen_widget is not None else None
        vsync_effective = getattr(screen_widget, "_vsync_effective", None) if screen_widget is not None else None
        self.status_bar.set_fps_metrics(
            self._fps_value, target_fps, frame_ms, max_frame_ms,
            vsync_requested=vsync_requested, vsync_effective=vsync_effective,
        )


    def init_timer(self):
        self.render_timer = QTimer(self)
        self.render_timer.setTimerType(Qt.PreciseTimer)
        self.render_timer.timeout.connect(self._paced_frame)

        self._fps_update_timer = QTimer(self)
        self._fps_update_timer.setTimerType(Qt.CoarseTimer)
        self._fps_update_timer.setInterval(500)
        self._fps_update_timer.timeout.connect(self._refresh_fps_overlay)

        self._next_frame_time = time.perf_counter()
        if self._frame_profile_enabled:
            # Отдельный лёгкий сигнал активности цикла событий помогает отличить
            # зависания интерфейса от медленных кадров эмуляции. Он включается
            # только по запросу и не создаётся при обычном запуске.
            self._ui_profile_last_tick = time.perf_counter()
            self._ui_profile_timer = QTimer(self)
            self._ui_profile_timer.setTimerType(Qt.PreciseTimer)
            self._ui_profile_timer.setInterval(10)
            self._ui_profile_timer.timeout.connect(self._frame_profile_ui_heartbeat)
            self._ui_profile_timer.start()
        # Сохранённая настройка «Показывать FPS» применяется в init_ui() до того, как
        # init_timer() создаст таймер обновления. Запускаем его здесь повторно,
        # иначе после перезапуска FPS может отображаться, но не обновляться, хотя
        # переключение настройки во время работы продолжит действовать нормально.
        if getattr(self, "fps_visible", False):
            self._fps_frames = 0
            self._fps_value = 0
            self._fps_last_time = time.perf_counter()
            self._fps_update_timer.start(500)
        self._arm_render_timer()


    def _frame_profile_reset_stats(self):
        self._frame_profile_window_start = time.perf_counter()
        self._frame_profile_stats = {
            "timer_calls": 0,
            "frames": 0,
            "over_budget": 0,
            "event_poll_ms": [0.0, 0.0, 0],
            "controller_sync_ms": [0.0, 0.0, 0],
            "core_step_ms": [0.0, 0.0, 0],
            "frame_read_ms": [0.0, 0.0, 0],
            "frame_update_ms": [0.0, 0.0, 0],
            "active_work_ms": [0.0, 0.0, 0],
            "timer_tick_ms": [0.0, 0.0, 0],
            # Сигнал активности Qt используется только при профилировании: он
            # измеряет задержки цикла событий, в том числе на странице настроек,
            # когда эмуляция приостановлена.
            "ui_gap_ms": [0.0, 0.0, 0],
        }
        self._frame_profile_ui_stalls_16ms = 0
        self._frame_profile_ui_stalls_25ms = 0
        self._frame_profile_ui_stalls_33ms = 0
        self._frame_profile_mouse_moves = 0


    def _frame_profile_add(self, name, elapsed_ms):
        if not getattr(self, "_frame_profile_enabled", False):
            return
        metric = self._frame_profile_stats.get(name)
        if metric is None:
            return
        value = max(0.0, float(elapsed_ms))
        metric[0] += value
        metric[1] = max(metric[1], value)
        metric[2] += 1


    def _frame_profile_ui_heartbeat(self):
        """Измерять задержки цикла событий Qt только в режиме профилирования."""
        if not getattr(self, "_frame_profile_enabled", False):
            return
        now = time.perf_counter()
        previous = getattr(self, "_ui_profile_last_tick", now)
        self._ui_profile_last_tick = now
        gap_ms = max(0.0, (now - previous) * 1000.0)
        self._frame_profile_add("ui_gap_ms", gap_ms)
        if gap_ms > 16.7:
            self._frame_profile_ui_stalls_16ms += 1
        if gap_ms > 25.0:
            self._frame_profile_ui_stalls_25ms += 1
        if gap_ms > 33.3:
            self._frame_profile_ui_stalls_33ms += 1


    def _frame_profile_finish_tick(self, tick_started, frame_executed=False, over_budget=False):
        if not getattr(self, "_frame_profile_enabled", False):
            return
        now = time.perf_counter()
        if tick_started is not None:
            self._frame_profile_add("timer_tick_ms", (now - tick_started) * 1000.0)
        stats = self._frame_profile_stats
        stats["timer_calls"] += 1
        if frame_executed:
            stats["frames"] += 1
        if over_budget:
            stats["over_budget"] += 1
        elapsed = now - self._frame_profile_window_start
        if elapsed < 5.0:
            return

        def avg_max(name):
            total, maximum, count = stats[name]
            return (total / count if count else 0.0, maximum)

        fps = stats["frames"] / elapsed if elapsed > 0 else 0.0
        event_avg, event_max = avg_max("event_poll_ms")
        sync_avg, sync_max = avg_max("controller_sync_ms")
        core_avg, core_max = avg_max("core_step_ms")
        read_avg, read_max = avg_max("frame_read_ms")
        update_avg, update_max = avg_max("frame_update_ms")
        work_avg, work_max = avg_max("active_work_ms")
        tick_avg, tick_max = avg_max("timer_tick_ms")
        ui_gap_avg, ui_gap_max = avg_max("ui_gap_ms")
        ui_stalls_16 = self._frame_profile_ui_stalls_16ms
        ui_stalls_25 = self._frame_profile_ui_stalls_25ms
        ui_stalls_33 = self._frame_profile_ui_stalls_33ms
        mouse_moves = self._frame_profile_mouse_moves

        # These values are sampled only once per 5-second profile window. They
        # make a low emu_fps actionable: compare the core's requested cadence
        # with the actual display refresh and effective VSync/audio settings.
        # Do not infer a 50-Hz limiter from FPS alone.
        try:
            target_fps = float(getattr(self, "_target_fps", 0.0) or 0.0)
        except (TypeError, ValueError, OverflowError):
            target_fps = 0.0
        screen_widget = getattr(self, "screen_label", None)
        vsync_requested = bool(getattr(screen_widget, "vsync", False))
        vsync_apply_ok = bool(getattr(screen_widget, "_last_vsync_apply_ok", False))
        vsync_apply_attempted = bool(getattr(screen_widget, "_vsync_apply_attempted", False))
        vsync_apply_text = ("not_initialized" if not vsync_apply_attempted
                            else str(int(vsync_apply_ok)))
        vsync_effective = getattr(screen_widget, "_vsync_effective", None) if screen_widget is not None else None
        vsync_interval = getattr(screen_widget, "_vsync_wgl_interval", None) if screen_widget is not None else None
        vsync_requested_text = "ON" if vsync_requested else "OFF"
        vsync_effective_text = "unknown" if vsync_effective is None else ("ON" if vsync_effective else "OFF")
        vsync_interval_text = "unknown" if vsync_interval is None else str(int(vsync_interval))
        game_loaded = bool(getattr(self, "is_rom_loaded", False))
        # Do not surface stale pause/menu flags after a failed ROM load or unload.
        game_paused = bool(game_loaded and getattr(self, "game_paused", False))
        game_menu_open = bool(game_loaded and getattr(self, "game_menu_open", False))
        display_refresh_hz = 0.0
        try:
            current_screen = self.screen()
            if current_screen is not None:
                display_refresh_hz = float(current_screen.refreshRate() or 0.0)
        except Exception:
            # Some headless/remote-display configurations cannot report a rate.
            display_refresh_hz = 0.0
        try:
            audio_output_hz = int(getattr(self.bridge, "_audio_rate", 0) or 0)
        except (TypeError, ValueError, OverflowError):
            audio_output_hz = 0
        audio_sync_enabled = bool(getattr(self, "audio_video_sync", False))
        audio_queue_frames = -1
        audio_queue_target_frames = -1
        audio_queue_capacity_frames = -1
        try:
            queue_reader = getattr(self.bridge, "get_audio_queue_frames", None)
            if callable(queue_reader):
                audio_queue_frames = int(queue_reader())
        except Exception:
            pass
        try:
            target_reader = getattr(self.bridge, "get_audio_sync_target_frames", None)
            if callable(target_reader):
                audio_queue_target_frames = int(target_reader())
        except Exception:
            pass
        try:
            capacity_reader = getattr(self.bridge, "get_audio_queue_capacity_frames", None)
            if callable(capacity_reader):
                audio_queue_capacity_frames = int(capacity_reader())
        except Exception:
            pass

        print(
            "[PERF] window={:.1f}s emu_fps={:.2f} target_fps={:.3f} "
            "display_hz={:.2f} vsync_requested={} vsync_effective={} vsync_apply_ok={} wgl_interval={} "
            "game_loaded={} game_paused={} game_menu_open={} audio_output_hz={} av_sync={} "
            "audio_queue_frames={} audio_queue_target_frames={} audio_queue_capacity_frames={} "
            "timer_calls={} frames={} over_budget={} "
            "events_ms={:.3f}/{:.3f} input_sync_ms={:.3f}/{:.3f} "
            "core_step_ms={:.3f}/{:.3f} frame_read_ms={:.3f}/{:.3f} "
            "frame_update_ms={:.3f}/{:.3f} active_work_ms={:.3f}/{:.3f} tick_ms={:.3f}/{:.3f} "
            "ui_gap_ms={:.2f}/{:.2f} ui_gaps_gt16ms={} ui_gaps_gt25ms={} ui_gaps_gt33ms={} mouse_moves={}".format(
                elapsed, fps, target_fps, display_refresh_hz,
                vsync_requested_text, vsync_effective_text, vsync_apply_text, vsync_interval_text,
                int(game_loaded), int(game_paused), int(game_menu_open), audio_output_hz,
                int(audio_sync_enabled), audio_queue_frames, audio_queue_target_frames, audio_queue_capacity_frames,
                stats["timer_calls"], stats["frames"], stats["over_budget"],
                event_avg, event_max, sync_avg, sync_max, core_avg, core_max,
                read_avg, read_max, update_avg, update_max, work_avg, work_max,
                tick_avg, tick_max, ui_gap_avg, ui_gap_max, ui_stalls_16, ui_stalls_25, ui_stalls_33,
                mouse_moves,
            ),
            flush=True,
        )
        self._frame_profile_reset_stats()


    def set_frame_pacing_mode(self, mode):
        """Select scheduler aggressiveness without changing the core clock."""
        value = str(mode or "Автоматически")
        aliases = {
            "Automatic": "Автоматически",
            "Stable": "Стабильный",
            "Ultra Stable": "Ультра стабильный",
        }
        self.frame_pacing_mode = aliases.get(value, value)
        if self.frame_pacing_mode not in ("Автоматически", "Стабильный", "Ультра стабильный"):
            self.frame_pacing_mode = "Автоматически"
        if hasattr(self, "render_timer"):
            self._arm_render_timer()


    def _arm_render_timer(self):
        """Adaptive frame timer; keep SDL polling for paused modal game UI."""
        try:
            if not getattr(self, "is_rom_loaded", False):
                # GUI remains active before a ROM is loaded: SDL must keep being
                # polled for gamepad navigation, hot-plug and the main GUI.
                if (not self.render_timer.isActive()
                        or self.render_timer.interval() != 16):
                    self.render_timer.start(16)
                return

            if getattr(self, "game_paused", False):
                current_page = self.pages.currentIndex() if hasattr(self, "pages") else 0
                modal_input_active = bool(
                    getattr(self, "game_menu_open", False)
                    or getattr(self, "disk_control_frame", None)
                    or getattr(self, "settings_from_game", False)
                    or getattr(self, "saves_from_game", False)
                    or current_page in (1, 2, 4)
                )
                if modal_input_active:
                    # Input-pump only. _paced_frame never advances the core while paused.
                    if (not self.render_timer.isActive()
                            or self.render_timer.interval() != 16):
                        self.render_timer.start(16)
                elif self.render_timer.isActive():
                    self.render_timer.stop()
                return

            remaining = self._next_frame_time - time.perf_counter()
            pacing = getattr(self, "frame_pacing_mode", "Автоматически")
            if pacing == "Ультра стабильный":
                # Wake at 1 ms cadence and let _paced_frame enforce the exact
                # core deadline. This is the most aggressive scheduler mode.
                interval_ms = 1
            elif pacing == "Стабильный":
                # Keep a tighter wake-up window than Auto without changing the
                # emulation period itself.
                interval_ms = 1 if remaining <= 0.004 else max(1, min(3, int(remaining * 1000.0)))
            else:
                interval_ms = 1 if remaining <= 0.0025 else max(1, min(4, int(remaining * 1000.0)))
            # QTimer.start() restarts an active timer even when the interval is
            # unchanged; keep its current cadence instead of rearming every tick.
            if (not self.render_timer.isActive()
                    or self.render_timer.interval() != interval_ms):
                self.render_timer.start(interval_ms)
        except Exception:
            if (not self.render_timer.isActive()
                    or self.render_timer.interval() != 1):
                self.render_timer.start(1)


    def _paced_frame(self):
        # SDL events stay on the fast path at every adaptive timer wake-up.
        # Expensive live-state reconciliation is deferred until an emulation
        # frame is actually due, rather than repeating a full button/axis scan
        # during every early wake-up.
        profile_enabled = bool(getattr(self, "_frame_profile_enabled", False))
        tick_started = time.perf_counter() if profile_enabled else None
        event_started = time.perf_counter() if profile_enabled else None
        self.poll_sdl2_events()
        if event_started is not None:
            self._frame_profile_add("event_poll_ms", (time.perf_counter() - event_started) * 1000.0)

        if not self.is_rom_loaded or self.game_paused:
            self._arm_render_timer()
            self._frame_profile_finish_tick(tick_started)
            return

        now = time.perf_counter()
        pacing = getattr(self, "frame_pacing_mode", "Автоматически")
        early_margin = 0.00015 if pacing == "Ультра стабильный" else (0.00020 if pacing == "Стабильный" else 0.00025)
        if now + early_margin < self._next_frame_time:
            self._arm_render_timer()
            self._frame_profile_finish_tick(tick_started)
            return

        gl_vsync = (
            isinstance(getattr(self, "screen_label", None), EmulatorOpenGLWidget)
            and bool(getattr(self.screen_label, "vsync", False))
        )
        # Emulation timing follows the core-reported native rate. WGL VSync is
        # presentation control and must not replace a 50/59.92 Hz core clock
        # with a hard-coded 60 Hz emulation period.
        period = 1.0 / max(1.0, float(self._target_fps))

        # Preserve the existing tiny A/V clock correction only while VSync is
        # OFF; with driver VSync the display cadence should remain authoritative.
        if (not gl_vsync) and self.audio_video_sync and hasattr(self.bridge, "get_audio_queue_frames"):
            try:
                queued = int(self.bridge.get_audio_queue_frames())
                capacity = int(self.bridge.get_audio_queue_capacity_frames()) if hasattr(self.bridge, "get_audio_queue_capacity_frames") else 0
                if capacity <= 0:
                    capacity = 4096
                target_frames = int(self.bridge.get_audio_sync_target_frames()) if hasattr(self.bridge, "get_audio_sync_target_frames") else max(1, min(4096, max(1, capacity // 2)))
                # Audio Buffer Sync OFF deliberately disables queue-target telemetry.
                # Do not reinterpret target=0 as one frame here: doing so would make
                # the A/V clock fight a user setting that explicitly asked for an
                # unrestricted audio queue. Let the small integrator decay instead.
                if target_frames > 0:
                    target_frames = max(1, target_frames)
                    error = (queued - target_frames) / float(target_frames)
                    self._av_sync_integrator = max(-0.004, min(0.004,
                        self._av_sync_integrator * 0.98 + error * 0.00035))
                    period *= (1.0 + self._av_sync_integrator)
                else:
                    self._av_sync_integrator *= 0.98
            except Exception:
                pass

        active_work_started = time.perf_counter() if profile_enabled else None
        sync_started = time.perf_counter() if profile_enabled else None
        try:
            self._poll_controller_live_input_state()
        except Exception as exc:
            # A transient SDL/input failure must not suppress the emulation frame.
            print("[Input] controller poll error:", repr(exc))
        if sync_started is not None:
            self._frame_profile_add("controller_sync_ms", (time.perf_counter() - sync_started) * 1000.0)

        try:
            self.update_frame()
        except Exception as exc:
            # A failed due-frame must not leave the old deadline in the past:
            # otherwise every 1-4 ms timer wake retries the same failing work.
            print("[Frame] update error:", repr(exc))
            self._next_frame_time = time.perf_counter() + period
            self._arm_render_timer()
            self._frame_profile_finish_tick(tick_started, frame_executed=False, over_budget=False)
            return

        active_work_ms = 0.0
        if active_work_started is not None:
            active_work_ms = (time.perf_counter() - active_work_started) * 1000.0
            self._frame_profile_add("active_work_ms", active_work_ms)
        self._next_frame_time += period
        now = time.perf_counter()
        if self._next_frame_time < now - 0.100:
            self._next_frame_time = now + period
        self._arm_render_timer()
        self._frame_profile_finish_tick(
            tick_started,
            frame_executed=True,
            over_budget=(active_work_ms > period * 1000.0 if profile_enabled else False),
        )


    def update_frame(self):
        if not self.is_rom_loaded:
            return

        profile_enabled = bool(getattr(self, "_frame_profile_enabled", False))
        core_started = time.perf_counter() if profile_enabled else None
        self.bridge.step_frame()
        if core_started is not None:
            self._frame_profile_add("core_step_ms", (time.perf_counter() - core_started) * 1000.0)
        current_idx = self.pages.currentIndex()

        if current_idx == 0:
            read_started = time.perf_counter() if profile_enabled else None
            if hasattr(self.bridge, "get_frame"):
                w, h, frame_bytes = self.bridge.get_frame()
            else:
                w, h = self.bridge.get_frame_size()
                frame_bytes = self.bridge.get_frame_buffer()
            if read_started is not None:
                self._frame_profile_add("frame_read_ms", (time.perf_counter() - read_started) * 1000.0)
            expected = w * h * 4
            if frame_bytes and len(frame_bytes) >= expected:
                # Read a cheap geometry revision each frame, but query/apply the
                # actual aspect only after content or core geometry changes. This
                # keeps live resolution changes correct without extra AV queries.
                token = (
                    getattr(self.bridge, "_active_engine", None),
                    getattr(self.bridge, "current_rom_path", None),
                    (self.bridge.get_runtime_geometry_revision()
                     if hasattr(self.bridge, "get_runtime_geometry_revision") else 0),
                )
                if token != getattr(self, "_video_aspect_token", None):
                    is_nestopia = token[0] == "nestopia"
                    use_core_aspect = token[0] in ("bsnes", "nestopia", "mgba")
                    self.screen_label.set_use_core_aspect_ratio(use_core_aspect)
                    if hasattr(self.screen_label, "set_overscan_core_managed"):
                        self.screen_label.set_overscan_core_managed(is_nestopia)
                    if use_core_aspect:
                        aspect_getter = getattr(self.bridge, "get_runtime_aspect_ratio", None)
                        ratio = aspect_getter() if callable(aspect_getter) else (4.0 / 3.0)
                        self.screen_label.set_content_aspect_ratio(ratio)
                        print(f"[VIDEO][ASPECT] engine={token[0]} ratio={float(ratio):.4f} revision={token[2]} mode={self.screen_label.aspect_mode}")
                    else:
                        # Genesis keeps its established scaling path unchanged.
                        print(f"[VIDEO][ASPECT] engine={token[0]} mode=legacy_source_path")
                    self._video_aspect_token = token
                update_started = time.perf_counter() if profile_enabled else None
                self.screen_label.update_frame(frame_bytes, w, h)
                if update_started is not None:
                    self._frame_profile_add("frame_update_ms", (time.perf_counter() - update_started) * 1000.0)
                self._update_fps_counter()


    def _autosave_battery_memory(self):
        if getattr(self, "_closing", False) or not getattr(self, "is_rom_loaded", False):
            return
        # StateOperationThread can call retro_serialize/retro_unserialize at
        # the same time. CDLL calls release the GIL, so also check the actual
        # worker state during the signal/finished hand-off window.
        worker = getattr(self, "_state_worker", None)
        if getattr(self, "_state_operation_pending", False) or (worker is not None and worker.isRunning()):
            return
        try:
            self.bridge.save_battery_memory()
        except Exception as exc:
            print("[SRAM] autosave warning:", repr(exc))
