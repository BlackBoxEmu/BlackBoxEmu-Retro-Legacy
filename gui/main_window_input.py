"""SDL controller polling and live input reconciliation for MainWindow.

This mixin contains the latency-sensitive SDL event drain and controller-state
reconciliation. It intentionally touches only the owning window's state and
keeps Qt widgets/signals under MainWindow's existing lifecycle.
"""
from __future__ import annotations

import ctypes
import time
import sdl2
from PyQt5.QtCore import Qt, QTimer, QEvent

SAVE_SLOT_COUNT = 20  # Must remain aligned with gui.main_window.SAVE_SLOT_COUNT.


class MainWindowInputMixin:
    def _forward_game_pointer_event(self, event):
        """Forward game-surface Mouse/Pointer/Lightgun state to Libretro ports."""
        if (not getattr(self, "is_rom_loaded", False)
                or getattr(self, "game_paused", False)
                or getattr(self, "_state_operation_pending", False)
                or getattr(self, "_game_load_busy", False)
                or getattr(self, "_busy_dialog", None) is not None
                or getattr(self, "pages", None) is None
                or self.pages.currentIndex() != 0):
            return False
        bridge = getattr(self, "bridge", None)
        screen = getattr(self, "screen_label", None)
        if bridge is None or screen is None:
            return False

        try:
            pos = event.pos()
            px, py = int(pos.x()), int(pos.y())
        except Exception:
            return False
        target = getattr(screen, "_last_target_rect", None)
        if target is None or not target.isValid() or target.width() < 1 or target.height() < 1:
            target = screen.rect()
        offscreen = not target.contains(px, py)
        bounded_x = max(target.left(), min(target.right(), px))
        bounded_y = max(target.top(), min(target.bottom(), py))
        norm_x = int(round(((bounded_x - target.left()) / max(1, target.width() - 1)) * 65534 - 32767))
        norm_y = int(round(((bounded_y - target.top()) / max(1, target.height() - 1)) * 65534 - 32767))

        previous = getattr(self, "_libretro_last_mouse_pos", None)
        dx = dy = 0
        if previous is not None:
            image = getattr(screen, "frame_image", None)
            source_w = max(1, int(image.width())) if image is not None and not image.isNull() else max(1, target.width())
            source_h = max(1, int(image.height())) if image is not None and not image.isNull() else max(1, target.height())
            dx = int(round((px - previous[0]) * source_w / max(1, target.width())))
            dy = int(round((py - previous[1]) * source_h / max(1, target.height())))
        self._libretro_last_mouse_pos = (px, py)

        buttons = int(getattr(self, "_libretro_mouse_buttons", 0))
        button_bits = {
            Qt.LeftButton: 1 << 0,
            Qt.RightButton: 1 << 1,
            Qt.MiddleButton: 1 << 4,
            getattr(Qt, "XButton1", Qt.NoButton): 1 << 7,
            getattr(Qt, "XButton2", Qt.NoButton): 1 << 8,
        }
        event_type = event.type()
        if event_type in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            mask = button_bits.get(event.button(), 0)
            if event_type == QEvent.MouseButtonPress:
                buttons |= mask
            else:
                buttons &= ~mask
        elif event_type == QEvent.MouseMove:
            try:
                held_qt = event.buttons()
                for qt_button, mask in button_bits.items():
                    if held_qt & qt_button:
                        buttons |= mask
                    else:
                        buttons &= ~mask
            except Exception:
                pass
        elif event_type == QEvent.Wheel:
            try:
                delta = event.angleDelta()
                if delta.y() > 0:
                    buttons |= 1 << 2
                elif delta.y() < 0:
                    buttons |= 1 << 3
                if delta.x() > 0:
                    buttons |= 1 << 5
                elif delta.x() < 0:
                    buttons |= 1 << 6
            except Exception:
                pass
        self._libretro_mouse_buttons = buttons

        # Feed the same physical pointer state to every Libretro port. Only
        # ports explicitly configured for Mouse/Pointer/Lightgun consume it;
        # this keeps the per-port device selector truthful for ports 1-16.
        trigger = bool(buttons & (1 << 0))
        reload_pressed = bool(buttons & (1 << 1))
        cursor_pressed = bool(buttons & (1 << 4))
        lightgun_buttons = ((1 << 1) if cursor_pressed else 0) | (1 if trigger else 0) | ((1 << 6) if reload_pressed else 0)
        for port in range(16):
            try:
                bridge.send_mouse_state(port, dx, dy, buttons)
                bridge.send_pointer_state(port, norm_x, norm_y, trigger, offscreen)
                bridge.send_lightgun_state(port, norm_x, norm_y, lightgun_buttons, offscreen)
            except Exception:
                return False

        if event_type == QEvent.Wheel:
            # Wheel inputs are pulses, not latches. Clear only their four bits;
            # preserve any held mouse buttons when the pulse expires.
            def clear_wheel_pulse():
                self._libretro_mouse_buttons = int(getattr(self, "_libretro_mouse_buttons", 0)) & ~((1 << 2) | (1 << 3) | (1 << 5) | (1 << 6))
                current = self._libretro_mouse_buttons
                bridge_now = getattr(self, "bridge", None)
                if bridge_now is not None:
                    for target_port in range(16):
                        try:
                            bridge_now.send_mouse_state(target_port, 0, 0, current)
                        except Exception:
                            pass
            QTimer.singleShot(90, clear_wheel_pulse)
        return True

    def _controller_device_path(self, device_index):
        """Return SDL's stable physical path, or an empty string if unavailable."""
        function = getattr(sdl2, "SDL_JoystickPathForIndex", None)
        if not callable(function):
            return ""
        try:
            raw = function(int(device_index))
            if raw is None:
                return ""
            if isinstance(raw, str):
                return raw.strip()
            if isinstance(raw, bytes):
                return raw.decode("utf-8", errors="replace").strip()
            value = getattr(raw, "value", None)
            if isinstance(value, bytes):
                return value.decode("utf-8", errors="replace").strip()
            if raw:
                value = ctypes.cast(raw, ctypes.c_char_p).value
                if value:
                    return value.decode("utf-8", errors="replace").strip()
        except Exception:
            # Some SDL/PySDL2 combinations do not expose a path for every backend.
            # Treat it as unknown; deduplication is only used when the inventory
            # explicitly reports a pathless alias alongside a matching real path.
            return ""
        return ""

    def _controller_device_descriptor(self, device_index, instance_id=None):
        """Capture cheap SDL identity fields for one current inventory entry."""
        if instance_id is None:
            function = getattr(sdl2, "SDL_JoystickGetDeviceInstanceID", None)
            if callable(function):
                try:
                    instance_id = int(function(int(device_index)))
                except Exception:
                    instance_id = None
        return {
            "device_index": int(device_index),
            "instance_id": instance_id,
            "vendor_id": self._sdl_uint16(
                getattr(sdl2, "SDL_JoystickGetDeviceVendor", None), device_index
            ),
            "product_id": self._sdl_uint16(
                getattr(sdl2, "SDL_JoystickGetDeviceProduct", None), device_index
            ),
            "path": self._controller_device_path(device_index),
        }

    def poll_sdl2_events(self):
        """Опрос событий кнопок, крестовины и аналоговых стиков"""
        event = sdl2.SDL_Event()
        while sdl2.SDL_PollEvent(event):
            # While a modal progress dialog is pumping Qt events, do not let
            # queued SDL button/axis events activate controls behind the dialog.
            # Hot-plug events still reconcile normally and remain non-blocking.
            if getattr(self, "_busy_dialog", None) is not None and event.type in (
                sdl2.SDL_CONTROLLERBUTTONDOWN,
                sdl2.SDL_CONTROLLERBUTTONUP,
                sdl2.SDL_CONTROLLERAXISMOTION,
            ):
                continue
            # Подключение джойстика на лету
            if event.type in (
                sdl2.SDL_CONTROLLERDEVICEADDED,
                getattr(sdl2, "SDL_JOYDEVICEADDED", -2),
            ):
                # The ADDED event's `which` field is a device index that can be
                # invalidated by another queued hot-plug event. Reconcile against
                # the current inventory instead of opening that stale index.
                self._reconcile_controllers()

            # Отключение джойстика — controller и low-level joystick event aliases.
            elif event.type in (
                sdl2.SDL_CONTROLLERDEVICEREMOVED,
                getattr(sdl2, "SDL_JOYDEVICEREMOVED", -2),
            ):
                instance_id = event.cdevice.which if event.type == sdl2.SDL_CONTROLLERDEVICEREMOVED else event.jdevice.which
                self._remove_controller_instance(instance_id)

            # Обработка обычных кнопок и D-Pad
            elif event.type in (sdl2.SDL_CONTROLLERBUTTONDOWN, sdl2.SDL_CONTROLLERBUTTONUP):
                is_pressed = (event.type == sdl2.SDL_CONTROLLERBUTTONDOWN)
                btn = event.cbutton.button
                instance_id = event.cbutton.which

                # GUIDE is a shell-level command, not a game/remap input. Handle
                # it before UI-token suppression or player-slot resolution so a
                # held GUIDE cannot be swallowed on menu close/release.
                if btn == getattr(sdl2, 'SDL_CONTROLLER_BUTTON_GUIDE', -1):
                    self._update_controller_guide_button_state(
                        instance_id, is_pressed, source="event"
                    )
                    continue

                # В режиме переназначения первым делом отдаём событие панели.
                # GUI-навигация и игровой ввод в этот момент не получают кнопку.
                event_slot = self._controller_player_index_for_event(instance_id)
                event_controller = self.controllers.get(event_slot) if event_slot is not None else None
                token = self._controller_token_for_button(btn, event_controller)
                # A button press handled by a GUI page/menu must remain UI-only
                # until its physical BUTTONUP. Otherwise closing Saves with B
                # can make the live-state poll see B still down on gameplay page
                # and trigger the game's mapped action (for example, jump).
                if token and self._consume_controller_ui_token_if_pending(event_slot, token, is_pressed):
                    continue
                if self.settings_panel.has_controller_capture():
                    # A button binding is the physical press, not its release.
                    # Otherwise a button held while opening Remap could be stored
                    # accidentally on BUTTONUP instead of waiting for a new press.
                    if is_pressed and token and self.settings_panel.controller_event(token):
                        continue

                if is_pressed and token and event_slot is not None:
                    try:
                        ui_owns_input = (
                            bool(self.game_menu_open)
                            or getattr(self, "disk_control_frame", None) is not None
                            or self.pages.currentIndex() != 0
                        )
                    except Exception:
                        ui_owns_input = False
                    if ui_owns_input:
                        self._mark_controller_ui_token_consumed(event_slot, token)

                player_index = self._controller_player_index_for_event(instance_id)
                if player_index is None:
                    continue
                # Small haptic confirmation for Start / Select-Mode presses while
                # a game is active. Unsupported controllers safely return False.
                if is_pressed and token in ("START", "BACK") and self.is_rom_loaded and self.pages.currentIndex() == 0:
                    self._rumble_controller(player_index, duration_ms=65, intensity=0x2400)

                # Когда открыто отдельное окно Disk Control, D-pad/A/B
                # управляют только его пунктами. Основное меню под ним
                # полностью блокируется.
                if getattr(self, "disk_control_frame", None):
                    if is_pressed:
                        if btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP:
                            self._disk_control_move(-1)
                        elif btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN:
                            self._disk_control_move(1)
                        elif btn in (
                            sdl2.SDL_CONTROLLER_BUTTON_A,
                            sdl2.SDL_CONTROLLER_BUTTON_X,
                            sdl2.SDL_CONTROLLER_BUTTON_Y,
                            sdl2.SDL_CONTROLLER_BUTTON_START
                        ):
                            self._disk_control_activate()
                        elif btn == sdl2.SDL_CONTROLLER_BUTTON_B:
                            self.close_disk_control()
                    continue

                # Когда открыто игровое меню, D-pad/A/B управляют самим GUI,
                # а не отправляются в эмулятор. Это важно: SDL-события не
                # становятся автоматически Qt-событиями для QPushButton.
                if self.game_menu_open:
                    if is_pressed:
                        if btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP:
                            self._menu_move(-1)
                        elif btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN:
                            self._menu_move(1)
                        elif btn in (
                            sdl2.SDL_CONTROLLER_BUTTON_A,
                            sdl2.SDL_CONTROLLER_BUTTON_X,
                            sdl2.SDL_CONTROLLER_BUTTON_Y,
                            sdl2.SDL_CONTROLLER_BUTTON_START
                        ):
                            self._menu_activate()
                        elif btn == sdl2.SDL_CONTROLLER_BUTTON_B:
                            self._menu_back()
                    continue

                # На странице сохранений геймпад управляет одной логической
                # сеткой: 10 слотов + 4 действия. Старые назначения кнопок
                # X/A/Y/B сохраняются; START дополнительно активирует
                # подсвеченное действие, когда курсор стоит на кнопке.
                if self.pages.currentIndex() == 2:
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP:
                        self._saves_gamepad_move(0, -1)
                    elif is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN:
                        self._saves_gamepad_move(0, 1)
                    elif is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_LEFT:
                        self._saves_gamepad_move(-1, 0)
                    elif is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_RIGHT:
                        self._saves_gamepad_move(1, 0)
                    elif is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_X:
                        self._saves_gamepad_save()
                    elif is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_A:
                        self._saves_gamepad_load()
                    elif is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_Y:
                        self._saves_gamepad_delete()
                    elif is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_START:
                        selected_index = int(getattr(self, "_saves_nav_index", 0))
                        actions = getattr(self, "_saves_action_buttons", ())
                        action_index = selected_index - SAVE_SLOT_COUNT
                        if 0 <= action_index < len(actions):
                            actions[action_index].click()
                    elif is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_B:
                        self.return_to_game_from_saves()
                    # START and all button-release events are consumed here so
                    # the paused game never receives an unintended controller action.
                    continue

                # Когда открыты настройки, один курсор управляет верхними вкладками,
                # текущими настройками и нижними кнопками.
                if self.pages.currentIndex() == 3:
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP:
                        self.settings_panel.gamepad_navigate(-1); continue
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN:
                        self.settings_panel.gamepad_navigate(1); continue
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_LEFT:
                        # На верхней строке — смена вкладки; внутри настройки — изменение значения.
                        if getattr(self.settings_panel, "_gamepad_cursor_region", "page") == "tabs":
                            self.settings_panel.gamepad_tab_move(-1)
                        else:
                            self.settings_panel.gamepad_adjust(-1)
                        continue
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_RIGHT:
                        if getattr(self.settings_panel, "_gamepad_cursor_region", "page") == "tabs":
                            self.settings_panel.gamepad_tab_move(1)
                        else:
                            self.settings_panel.gamepad_adjust(1)
                        continue
                    if is_pressed and btn in (
                        sdl2.SDL_CONTROLLER_BUTTON_A,
                        sdl2.SDL_CONTROLLER_BUTTON_X,
                        sdl2.SDL_CONTROLLER_BUTTON_START
                    ):
                        # The physical button that activates a Remap control must
                        # not also become the newly captured binding on its release.
                        # Quarantine it until BUTTONUP, then accept the next press.
                        if token and event_slot is not None:
                            self._mark_controller_ui_token_consumed(event_slot, token)
                        self.settings_panel.gamepad_activate(); continue
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_B:
                        # B closes an open BBSelect list first; only a second B
                        # leaves Settings and returns to the game.
                        if not self.settings_panel.gamepad_cancel_popup():
                            self.return_to_game_from_settings()
                        continue

                # Когда открыта основная GUI-навигация, геймпад листает левое меню.

                if self.pages.currentIndex() != 0:
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP:
                        self._gui_move(-1); continue
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN:
                        self._gui_move(1); continue
                    if is_pressed and btn in (sdl2.SDL_CONTROLLER_BUTTON_A, sdl2.SDL_CONTROLLER_BUTTON_X, sdl2.SDL_CONTROLLER_BUTTON_START):
                        self._gui_activate(); continue
                    if is_pressed and btn == sdl2.SDL_CONTROLLER_BUTTON_B:
                        self.switch_page(0); self.gui_nav_index = 0; self._update_gui_selection(); continue
                    # Unmapped GUI-page buttons belong to the UI context too;
                    # never fall through and trigger a gameplay action behind it.
                    continue

                # UI pages, pause/busy dialogs and state operations never send
                # controller gameplay actions into the core. GUI-owned presses are
                # already quarantined until their physical BUTTONUP above.
                if (getattr(self, "game_paused", False)
                        or getattr(self, "_state_operation_pending", False)
                        or getattr(self, "_busy_dialog", None) is not None):
                    continue
                if token:
                    action = self._controller_action_for_token(player_index, token)
                    if action:
                        self._send_controller_action(action, is_pressed, player_index, source_token=token)

            # Обработка движений аналоговых стиков
            elif event.type == sdl2.SDL_CONTROLLERAXISMOTION:
                axis = event.caxis.axis
                val = event.caxis.value
                instance_id = event.caxis.which

                player_index = self._controller_player_index_for_event(instance_id)
                if player_index is None:
                    continue

                if player_index not in self.stick_states:
                    self.stick_states[player_index] = {'up': False, 'down': False, 'left': False, 'right': False}

                st = self.stick_states[player_index]

                # Захват физического контроллера для переназначения:
                # левый/правый стик и аналоговые LT/RT.
                if self.settings_panel.has_controller_capture():
                    token = self._controller_token_for_axis(axis, val)
                    if token and self.settings_panel.controller_event(token):
                        continue

                # На странице сохранений левый стик управляет той же логической
                # сеткой, что и D-pad: слоты сверху, затем четыре действия.
                if self.pages.currentIndex() == 2:
                    if axis == sdl2.SDL_CONTROLLER_AXIS_LEFTY:
                        new_up = self._stick_axis_active(val, -1, st['up']); new_down = self._stick_axis_active(val, 1, st['down'])
                        if new_up and not st['up']:
                            self._saves_gamepad_move(0, -1)
                        elif new_down and not st['down']:
                            self._saves_gamepad_move(0, 1)
                        st['up'] = new_up; st['down'] = new_down
                        continue
                    if axis == sdl2.SDL_CONTROLLER_AXIS_LEFTX:
                        new_left = self._stick_axis_active(val, -1, st['left']); new_right = self._stick_axis_active(val, 1, st['right'])
                        if new_left and not st['left']:
                            self._saves_gamepad_move(-1, 0)
                        elif new_right and not st['right']:
                            self._saves_gamepad_move(1, 0)
                        st['left'] = new_left; st['right'] = new_right
                        continue

                # For right-stick and trigger axes, turn each axis into stable
                # press/release edges. Left-stick gameplay is handled below,
                # after the page-specific navigation guards.
                if axis not in (
                    getattr(sdl2, 'SDL_CONTROLLER_AXIS_LEFTX', -1),
                    getattr(sdl2, 'SDL_CONTROLLER_AXIS_LEFTY', -1),
                ):
                    player_axis_state = self.controller_axis_states.setdefault(player_index, {})
                    previous_axis_tokens = player_axis_state.get(int(axis), set())
                    active_axis_tokens = self._controller_active_axis_tokens(axis, val, previous_axis_tokens)
                    if active_axis_tokens != previous_axis_tokens:
                        player_axis_state[int(axis)] = set(active_axis_tokens)
                        if self.pages.currentIndex() == 0 and not self.game_menu_open and not getattr(self, "disk_control_frame", None):
                            for token in sorted(previous_axis_tokens - active_axis_tokens):
                                action = self._controller_action_for_token(player_index, token)
                                if action:
                                    self._send_controller_action(action, False, player_index, source_token=token)
                            for token in sorted(active_axis_tokens - previous_axis_tokens):
                                action = self._controller_action_for_token(player_index, token)
                                if action:
                                    self._send_controller_action(action, True, player_index, source_token=token)

                # В отдельном Disk Control левый стик листает только его
                # пункты и не затрагивает основное игровое меню.
                if getattr(self, "disk_control_frame", None) and axis == sdl2.SDL_CONTROLLER_AXIS_LEFTY:
                    new_up = self._stick_axis_active(val, -1, st['up'])
                    new_down = self._stick_axis_active(val, 1, st['down'])
                    if new_up and not st['up']:
                        self._disk_control_move(-1)
                    elif new_down and not st['down']:
                        self._disk_control_move(1)
                    st['up'] = new_up; st['down'] = new_down
                    continue

                # В игровом меню вертикальный левый стик листает пункты.
                # Срабатываем только на пересечении порога, чтобы один
                # длинный наклон не прокручивал меню десятки раз в секунду.
                if self.game_menu_open and axis == sdl2.SDL_CONTROLLER_AXIS_LEFTY:
                    new_up = self._stick_axis_active(val, -1, st['up'])
                    new_down = self._stick_axis_active(val, 1, st['down'])
                    if new_up and not st['up']:
                        self._menu_move(-1)
                    elif new_down and not st['down']:
                        self._menu_move(1)
                    st['up'] = new_up; st['down'] = new_down
                    continue

                # В настройках левый стик управляет текущим параметром.
                if self.pages.currentIndex() == 3:
                    if axis == sdl2.SDL_CONTROLLER_AXIS_LEFTY:
                        new_up = self._stick_axis_active(val, -1, st['up']); new_down = self._stick_axis_active(val, 1, st['down'])
                        if new_up and not st['up']: self.settings_panel.gamepad_navigate(-1)
                        elif new_down and not st['down']: self.settings_panel.gamepad_navigate(1)
                        st['up'] = new_up; st['down'] = new_down
                        continue
                    if axis == sdl2.SDL_CONTROLLER_AXIS_LEFTX:
                        new_left = self._stick_axis_active(val, -1, st['left']); new_right = self._stick_axis_active(val, 1, st['right'])
                        if new_left and not st['left']: self.settings_panel.gamepad_adjust(-1)
                        elif new_right and not st['right']: self.settings_panel.gamepad_adjust(1)
                        st['left'] = new_left; st['right'] = new_right
                        continue

                # Вне игровой страницы горизонтальный левый стик не должен
                # проваливаться в gameplay-bindings. На Library/Saves/About нет
                # gameplay-горизонтали, поэтому событие поглощается. Если ось
                # была зажата до смены страницы, сначала явно отпускаем action.
                if self.pages.currentIndex() != 0 and axis == sdl2.SDL_CONTROLLER_AXIS_LEFTX:
                    if st['left']:
                        action = self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('LSTICK_LEFT') or self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('DPAD_LEFT')
                        if action:
                            self._send_controller_action(action, False, player_index, source_token="LSTICK_LEFT")
                    if st['right']:
                        action = self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('LSTICK_RIGHT') or self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('DPAD_RIGHT')
                        if action:
                            self._send_controller_action(action, False, player_index, source_token="LSTICK_RIGHT")
                    st['left'] = False
                    st['right'] = False
                    continue

                # В основной GUI левый стик также листает левую навигацию.
                if self.pages.currentIndex() != 0 and axis == sdl2.SDL_CONTROLLER_AXIS_LEFTY:
                    new_up = self._stick_axis_active(val, -1, st['up']); new_down = self._stick_axis_active(val, 1, st['down'])
                    if new_up and not st['up']: self._gui_move(-1)
                    elif new_down and not st['down']: self._gui_move(1)
                    st['up'] = new_up; st['down'] = new_down
                    continue

                # Левый стик: горизонталь (Влево/Вправо).
                # Это отдельный путь игрового управления: вне игровой страницы
                # LEFTX уже поглощается GUI-навигацией выше.
                if axis == sdl2.SDL_CONTROLLER_AXIS_LEFTX:
                    new_left = self._stick_axis_active(val, -1, st['left'])
                    new_right = self._stick_axis_active(val, 1, st['right'])

                    if new_left != st['left']:
                        st['left'] = new_left
                        action = self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('LSTICK_LEFT') or self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('DPAD_LEFT')
                        if action: self._send_controller_action(action, new_left, player_index, source_token="LSTICK_LEFT")

                    if new_right != st['right']:
                        st['right'] = new_right
                        action = self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('LSTICK_RIGHT') or self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('DPAD_RIGHT')
                        if action: self._send_controller_action(action, new_right, player_index, source_token="LSTICK_RIGHT")

                # Левый стик: вертикаль (Вверх/Вниз).
                elif axis == sdl2.SDL_CONTROLLER_AXIS_LEFTY:
                    new_up = self._stick_axis_active(val, -1, st['up'])
                    new_down = self._stick_axis_active(val, 1, st['down'])

                    if new_up != st['up']:
                        st['up'] = new_up
                        action = self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('LSTICK_UP') or self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('DPAD_UP')
                        if action: self._send_controller_action(action, new_up, player_index, source_token="LSTICK_UP")

                    if new_down != st['down']:
                        st['down'] = new_down
                        action = self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('LSTICK_DOWN') or self.controller_bindings.get(player_index, self.controller_bindings.get(1, {})).get('DPAD_DOWN')
                        if action: self._send_controller_action(action, new_down, player_index, source_token="LSTICK_DOWN")

        # The GUIDE key may not generate SDL_CONTROLLERBUTTONDOWN on some
        # Windows Xbox One S connections. Poll only this one global button at
        # <= ~83 Hz; keep ordinary controller polling on the paced-frame path.
        self._poll_controller_guide_button_state()

    def _update_controller_guide_button_state(self, instance_id, is_pressed, source="event"):
        """Edge-detect GUIDE from either SDL events or live state without double toggles."""
        try:
            instance_id = int(instance_id)
        except (TypeError, ValueError):
            instance_id = str(instance_id or "unknown")

        states = getattr(self, "_controller_guide_button_states", None)
        if not isinstance(states, dict):
            states = {}
            self._controller_guide_button_states = states
        state = states.setdefault(instance_id, {
            "event_down": False, "poll_down": False, "last_event_at": 0.0,
        })
        was_pressed = bool(state["event_down"] or state["poll_down"])
        pressed = bool(is_pressed)
        now = time.perf_counter()
        if source == "event":
            state["event_down"] = pressed
            state["last_event_at"] = now
            if not pressed:
                # A physical release event is authoritative and prevents a
                # stale polling snapshot from keeping the key logically held.
                state["poll_down"] = False
        else:
            state["poll_down"] = pressed
            # Recover cleanly if the platform delivered the down event but
            # lost its matching up event. Do not clear it on the same tick.
            if (not pressed and state["event_down"]
                    and now - float(state["last_event_at"]) >= 0.25):
                state["event_down"] = False

        is_now_pressed = bool(state["event_down"] or state["poll_down"])
        if is_now_pressed and not was_pressed:
            pages = getattr(self, "pages", None)
            on_game_page = pages is not None and pages.currentIndex() == 0
            busy_dialog = getattr(self, "_busy_dialog", None) is not None
            state_busy_fn = getattr(self, "_state_operation_busy", None)
            state_busy = bool(state_busy_fn()) if callable(state_busy_fn) else bool(getattr(self, "_state_operation_pending", False))
            if (not on_game_page or busy_dialog or getattr(self, "_game_load_busy", False) or state_busy):
                return
            if getattr(self, "disk_control_frame", None):
                self.close_disk_control()
            elif getattr(self, "is_rom_loaded", False):
                self.toggle_game_menu()

    def _poll_controller_guide_button_state(self):
        """Fallback for GUIDE presses not delivered as SDL controller events."""
        now = time.perf_counter()
        last_poll = float(getattr(self, "_controller_guide_poll_last_at", 0.0) or 0.0)
        if now - last_poll < 0.012:
            return
        self._controller_guide_poll_last_at = now
        get_button = getattr(sdl2, "SDL_GameControllerGetButton", None)
        guide_button = getattr(sdl2, "SDL_CONTROLLER_BUTTON_GUIDE", None)
        if not callable(get_button) or guide_button is None:
            return
        for slot, controller in list(getattr(self, "controllers", {}).items()):
            if not controller:
                continue
            try:
                instance_id = self._controller_instance_id(controller)
            except Exception:
                instance_id = None
            if instance_id is None:
                # Negative synthetic keys cannot collide with valid SDL IDs.
                instance_id = -(int(slot) + 1)
            try:
                pressed = bool(get_button(controller, int(guide_button)))
            except Exception:
                continue
            self._update_controller_guide_button_state(
                instance_id, pressed, source="poll"
            )

    def _poll_controller_live_input_state(self):
        """Reconcile gameplay inputs with live SDL state to recover missed edges.

        SDL button/axis events remain the fast path. This lightweight state poll
        runs after each event drain and sends only state corrections through the
        same held-source tracker, so a lost BUTTONUP/neutral-axis event cannot
        leave movement or fire stuck until another event happens. Haptics are not
        called here and their timing/strength behavior is unchanged.
        """
        if (not getattr(self, "is_rom_loaded", False)
                or getattr(self, "game_paused", False)
                or getattr(self, "_state_operation_pending", False)
                or getattr(self, "game_menu_open", False)
                or getattr(self, "disk_control_frame", None)
                or getattr(self, "_busy_dialog", None) is not None):
            return
        pages = getattr(self, "pages", None)
        if pages is None:
            return
        try:
            if pages.currentIndex() != 0:
                return
        except Exception:
            return
        panel = getattr(self, "settings_panel", None)
        try:
            if panel is not None and panel.has_controller_capture():
                return
        except Exception:
            return

        get_button = getattr(sdl2, "SDL_GameControllerGetButton", None)
        get_axis = getattr(sdl2, "SDL_GameControllerGetAxis", None)
        if not callable(get_button) and not callable(get_axis):
            return
        # poll_sdl2_events() has just drained SDL_PollEvent(), which pumps the
        # event loop. With controller events enabled in init_sdl2(), SDL already
        # refreshed controller state; do not issue a second update here.
        button_names = (
            "SDL_CONTROLLER_BUTTON_A", "SDL_CONTROLLER_BUTTON_B",
            "SDL_CONTROLLER_BUTTON_X", "SDL_CONTROLLER_BUTTON_Y",
            "SDL_CONTROLLER_BUTTON_LEFTSHOULDER", "SDL_CONTROLLER_BUTTON_RIGHTSHOULDER",
            "SDL_CONTROLLER_BUTTON_LEFTSTICK", "SDL_CONTROLLER_BUTTON_RIGHTSTICK",
            "SDL_CONTROLLER_BUTTON_START", "SDL_CONTROLLER_BUTTON_BACK",
            "SDL_CONTROLLER_BUTTON_GUIDE", "SDL_CONTROLLER_BUTTON_DPAD_UP",
            "SDL_CONTROLLER_BUTTON_DPAD_DOWN", "SDL_CONTROLLER_BUTTON_DPAD_LEFT",
            "SDL_CONTROLLER_BUTTON_DPAD_RIGHT", "SDL_CONTROLLER_BUTTON_MISC1",
            "SDL_CONTROLLER_BUTTON_PADDLE1", "SDL_CONTROLLER_BUTTON_PADDLE2",
            "SDL_CONTROLLER_BUTTON_PADDLE3", "SDL_CONTROLLER_BUTTON_PADDLE4",
            "SDL_CONTROLLER_BUTTON_TOUCHPAD",
        )
        axis_names = (
            "SDL_CONTROLLER_AXIS_LEFTX", "SDL_CONTROLLER_AXIS_LEFTY",
            "SDL_CONTROLLER_AXIS_RIGHTX", "SDL_CONTROLLER_AXIS_RIGHTY",
            "SDL_CONTROLLER_AXIS_TRIGGERLEFT", "SDL_CONTROLLER_AXIS_TRIGGERRIGHT",
        )

        for player, controller in list(getattr(self, "controllers", {}).items()):
            if not controller:
                continue
            player = int(player)
            if callable(get_button):
                for constant_name in button_names:
                    button = getattr(sdl2, constant_name, None)
                    if button is None:
                        continue
                    try:
                        pressed = bool(get_button(controller, int(button)))
                    except Exception:
                        continue
                    token = self._controller_token_for_button(int(button), controller)
                    if token and self._consume_controller_ui_token_if_pending(player, token, pressed):
                        continue
                    action = self._controller_action_for_token(player, token) if token else None
                    held = getattr(self, "_controller_held_inputs", {}).get(player, {})
                    held_item = held.get(token) if token else None
                    if pressed and action and held_item is None:
                        # Recover a missing down without duplicating a held source.
                        self._send_controller_action(action, True, player, source_token=token)
                    elif not pressed and held_item is not None:
                        # Release with the recorded action even if a profile has
                        # since stopped exposing this token.
                        release_action = action or held_item[0]
                        self._send_controller_action(release_action, False, player, source_token=token)

            if not callable(get_axis):
                continue
            st = self.stick_states.setdefault(
                player, {"up": False, "down": False, "left": False, "right": False}
            )
            player_axis_state = self.controller_axis_states.setdefault(player, {})
            axis_values = {}
            for constant_name in axis_names:
                axis = getattr(sdl2, constant_name, None)
                if axis is None:
                    continue
                try:
                    axis_values[int(axis)] = int(get_axis(controller, int(axis)))
                except Exception:
                    continue

            # The native Libretro bridge exposes both analog sticks as
            # RETRO_DEVICE_ANALOG. Keep axes live even when no digital binding
            # crosses the configured dead-zone.
            bridge = getattr(self, "bridge", None)
            if bridge is not None and hasattr(bridge, "send_analog_state"):
                left_x_axis = getattr(sdl2, "SDL_CONTROLLER_AXIS_LEFTX", None)
                left_y_axis = getattr(sdl2, "SDL_CONTROLLER_AXIS_LEFTY", None)
                right_x_axis = getattr(sdl2, "SDL_CONTROLLER_AXIS_RIGHTX", None)
                right_y_axis = getattr(sdl2, "SDL_CONTROLLER_AXIS_RIGHTY", None)
                left_x_value = axis_values.get(int(left_x_axis), 0) if left_x_axis is not None else 0
                left_y_value = axis_values.get(int(left_y_axis), 0) if left_y_axis is not None else 0
                right_x_value = axis_values.get(int(right_x_axis), 0) if right_x_axis is not None else 0
                right_y_value = axis_values.get(int(right_y_axis), 0) if right_y_axis is not None else 0
                try:
                    bridge.send_analog_state(player, 0, left_x_value, left_y_value)
                    bridge.send_analog_state(player, 1, right_x_value, right_y_value)
                except Exception:
                    pass

            left_x = getattr(sdl2, "SDL_CONTROLLER_AXIS_LEFTX", None)
            left_y = getattr(sdl2, "SDL_CONTROLLER_AXIS_LEFTY", None)
            if left_x is not None and int(left_x) in axis_values:
                val = axis_values[int(left_x)]
                new_left = self._stick_axis_active(val, -1, st["left"])
                new_right = self._stick_axis_active(val, 1, st["right"])
                if new_left != st["left"]:
                    st["left"] = new_left
                    action = (self.controller_bindings.get(player, self.controller_bindings.get(1, {})).get("LSTICK_LEFT")
                              or self.controller_bindings.get(player, self.controller_bindings.get(1, {})).get("DPAD_LEFT"))
                    if action:
                        self._send_controller_action(action, new_left, player, source_token="LSTICK_LEFT")
                if new_right != st["right"]:
                    st["right"] = new_right
                    action = (self.controller_bindings.get(player, self.controller_bindings.get(1, {})).get("LSTICK_RIGHT")
                              or self.controller_bindings.get(player, self.controller_bindings.get(1, {})).get("DPAD_RIGHT"))
                    if action:
                        self._send_controller_action(action, new_right, player, source_token="LSTICK_RIGHT")

            if left_y is not None and int(left_y) in axis_values:
                val = axis_values[int(left_y)]
                new_up = self._stick_axis_active(val, -1, st["up"])
                new_down = self._stick_axis_active(val, 1, st["down"])
                if new_up != st["up"]:
                    st["up"] = new_up
                    action = (self.controller_bindings.get(player, self.controller_bindings.get(1, {})).get("LSTICK_UP")
                              or self.controller_bindings.get(player, self.controller_bindings.get(1, {})).get("DPAD_UP"))
                    if action:
                        self._send_controller_action(action, new_up, player, source_token="LSTICK_UP")
                if new_down != st["down"]:
                    st["down"] = new_down
                    action = (self.controller_bindings.get(player, self.controller_bindings.get(1, {})).get("LSTICK_DOWN")
                              or self.controller_bindings.get(player, self.controller_bindings.get(1, {})).get("DPAD_DOWN"))
                    if action:
                        self._send_controller_action(action, new_down, player, source_token="LSTICK_DOWN")

            for axis_name in axis_names[2:]:
                axis = getattr(sdl2, axis_name, None)
                if axis is None or int(axis) not in axis_values:
                    continue
                axis = int(axis)
                previous_tokens = player_axis_state.get(axis, set())
                active_tokens = self._controller_active_axis_tokens(
                    axis, axis_values[axis], previous_tokens
                )
                if active_tokens == previous_tokens:
                    continue
                player_axis_state[axis] = set(active_tokens)
                for token in sorted(previous_tokens - active_tokens):
                    action = self._controller_action_for_token(player, token)
                    if action:
                        self._send_controller_action(action, False, player, source_token=token)
                for token in sorted(active_tokens - previous_tokens):
                    action = self._controller_action_for_token(player, token)
                    if action:
                        self._send_controller_action(action, True, player, source_token=token)

    def _handle_libretro_rumble(self, port, effect, strength):
        """Translate libretro strong/weak rumble into SDL controller motors."""
        try:
            port = int(port)
            effect = int(effect)
            strength = max(0, min(65535, int(strength)))
        except (TypeError, ValueError, OverflowError):
            return False
        if port not in (0, 1) or effect not in (0, 1):
            return False
        levels = self._core_rumble_levels.setdefault(port, [0, 0])
        levels[effect] = strength
        return self._rumble_controller_motors(port, levels[0], levels[1])

    def _rumble_controller_motors(self, slot, strong_strength, weak_strength, duration_ms=None):
        """Set independent strong/weak motors from a libretro rumble request."""
        panel = getattr(self, "settings_panel", None)
        settings = getattr(panel, "data", {}) if panel is not None else {}
        enabled_widget = getattr(panel, "rumble_enabled", None)
        strength_widget = getattr(panel, "rumble_strength", None)
        duration_widget = getattr(panel, "rumble_duration", None)
        try:
            enabled = bool(enabled_widget.isChecked()) if enabled_widget is not None else bool(settings.get("rumble_enabled", False))
        except Exception:
            enabled = bool(settings.get("rumble_enabled", False))
        if not enabled:
            return False
        try:
            strength_pct = int(strength_widget.value()) if strength_widget is not None else int(settings.get("rumble_strength_pct", 80))
        except (TypeError, ValueError, OverflowError):
            strength_pct = 80
        try:
            configured_duration = int(duration_widget.value()) if duration_widget is not None else int(settings.get("rumble_duration_ms", 180))
        except (TypeError, ValueError, OverflowError):
            configured_duration = 180
        try:
            slot = int(slot)
            strong_strength = max(0, min(65535, int(strong_strength)))
            weak_strength = max(0, min(65535, int(weak_strength)))
        except (TypeError, ValueError, OverflowError):
            return False
        controller = getattr(self, "controllers", {}).get(slot)
        if not controller:
            return False
        strength_pct = max(0, min(100, strength_pct))
        duration_ms = max(40, min(500, int(duration_ms or configured_duration)))
        # SDL argument order is low-frequency (weak), then high-frequency (strong).
        weak_scaled = int(round(weak_strength * strength_pct / 100.0))
        strong_scaled = int(round(strong_strength * strength_pct / 100.0))
        rumble = getattr(sdl2, "SDL_GameControllerRumble", None)
        if not callable(rumble):
            return False
        has_rumble = getattr(sdl2, "SDL_GameControllerHasRumble", None)
        if callable(has_rumble):
            try:
                if not bool(has_rumble(controller)):
                    return False
            except Exception:
                pass
        try:
            rc = int(rumble(controller, weak_scaled, strong_scaled, duration_ms))
            if rc == 0:
                return True
            metadata = self._controller_metadata_for_handle(controller)
            key = metadata.get("key", "unknown")
            if key not in self._rumble_unavailable_ids:
                self._rumble_unavailable_ids.add(key)
                print(f"[SDL2] Core rumble unavailable for {metadata.get('name', 'controller')} ({key})")
            return False
        except Exception as exc:
            print(f"[SDL2] Core rumble request ignored: {exc!r}")
            return False

