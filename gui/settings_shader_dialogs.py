"""Shader-related settings dialogs and shader-list presentation.

The mixin intentionally leaves OpenGL context, shader compilation and frame
lifecycle in their existing runtime modules. It only owns SettingsPanel UI and
settings bindings for shader selection/parameters.
"""
from __future__ import annotations

import os

from PyQt5.QtCore import Qt, QTimer
from gui.dialog_drag import enable_dialog_drag
from PyQt5.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSlider,
    QVBoxLayout, QAbstractItemView, QListWidget, QListWidgetItem, QMessageBox,
)


_ABOUT_DIALOG_PALETTES = {
    "TEAL": {
        "window": "#111827", "panel": "#0E3540", "panel2": "#0B5960",
        "border": "#159AA5", "accent": "#00F2FE", "text": "#F4FFFF", "muted": "#DDFBFF",
    },
    "GRAPHITE": {
        "window": "#1C1C1E", "panel": "#242426", "panel2": "#2C2C2E",
        "border": "#0A84FF", "accent": "#0A84FF", "text": "#F2F2F7", "muted": "#D9E8FF",
    },
    "STEEL_AQUA": {
        "window": "#1A2433", "panel": "#233245", "panel2": "#2A3A4E",
        "border": "#56C4DC", "accent": "#56C4DC", "text": "#F3F7FB", "muted": "#E1EBF5",
    },
}


class SettingsShaderDialogsMixin:
        def _shader_theme_palette(self):
            return _ABOUT_DIALOG_PALETTES.get(self._theme_name(), _ABOUT_DIALOG_PALETTES["TEAL"])

        def _show_themed_info_dialog(self, title, message, ru=True):
            """Win11-like themed modal for compact informational messages."""
            c = self._shader_theme_palette()
            dialog = QDialog(self)
            dialog.setObjectName("Win11MessageDialog")
            dialog.setWindowTitle(title)
            dialog.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
            dialog.setAttribute(Qt.WA_TranslucentBackground, True)
            dialog.setModal(True)
            dialog.setMinimumSize(390, 170)
            dialog.setMaximumSize(760, 420)

            surface = QFrame(dialog)
            surface.setObjectName("Win11MessageSurface")
            surface.setGeometry(dialog.rect())
            root = QVBoxLayout(surface)
            root.setContentsMargins(0, 0, 0, 0)
            root.setSpacing(0)

            title_bar = QFrame()
            title_bar.setObjectName("Win11MessageTitleBar")
            tl = QHBoxLayout(title_bar)
            tl.setContentsMargins(14, 7, 7, 7)
            tl.setSpacing(8)
            title_label = QLabel(title)
            title_label.setObjectName("Win11MessageTitle")
            tl.addWidget(title_label, 1)
            close_btn = QPushButton("×")
            close_btn.setObjectName("Win11MessageClose")
            close_btn.setFixedSize(28, 26)
            close_btn.setFocusPolicy(Qt.NoFocus)
            close_btn.clicked.connect(dialog.reject)
            tl.addWidget(close_btn)
            root.addWidget(title_bar)
            enable_dialog_drag(dialog, title_bar, title_label)

            body = QHBoxLayout()
            body.setContentsMargins(18, 14, 18, 6)
            body.setSpacing(14)
            icon = QLabel("i")
            icon.setObjectName("Win11MessageIcon")
            icon.setAlignment(Qt.AlignCenter)
            icon.setFixedSize(34, 34)
            body.addWidget(icon, 0, Qt.AlignTop)
            text = QLabel(message)
            text.setObjectName("Win11MessageText")
            text.setWordWrap(True)
            text.setMinimumWidth(320)
            body.addWidget(text, 1, Qt.AlignVCenter)
            root.addLayout(body, 1)

            footer = QHBoxLayout()
            footer.setContentsMargins(18, 2, 18, 12)
            footer.addStretch()
            ok = QPushButton("ОК" if ru else "OK")
            ok.setObjectName("Win11MessageOk")
            ok.setFixedSize(82, 30)
            ok.clicked.connect(dialog.accept)
            footer.addWidget(ok)
            root.addLayout(footer)

            # Grow the compact dialog only when the wrapped message actually needs it.
            # Use an explicit width for the wrapped-height calculation; sizeHint() can
            # still describe a one-line label before the layout has assigned a width.
            wrapped_height = text.heightForWidth(320)
            if wrapped_height <= 0:
                wrapped_height = text.sizeHint().height()
            desired_height = max(170, min(420, wrapped_height + 92))
            dialog.resize(390, desired_height)
            surface.setGeometry(dialog.rect())

            dialog.setStyleSheet(f"""
                QDialog#Win11MessageDialog {{ background: transparent; border: none; }}
                QFrame#Win11MessageSurface {{ background: {c['window']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 14px; }}
                QFrame#Win11MessageTitleBar {{ background: {c['panel2']}; border-bottom: 1px solid {c['border']}; border-top-left-radius: 14px; border-top-right-radius: 14px; }}
                QLabel#Win11MessageTitle {{ color: {c['text']}; font-size: 12px; font-weight: 800; }}
                QPushButton#Win11MessageClose {{ background: transparent; color: {c['muted']}; border: 1px solid transparent; border-radius: 7px; font-size: 17px; font-weight: 700; }}
                QPushButton#Win11MessageClose:hover {{ background: {c['panel']}; color: {c['text']}; border-color: {c['border']}; }}
                QLabel#Win11MessageIcon {{ background: {c['accent']}; color: {c['window']}; border-radius: 17px; font-size: 18px; font-weight: 900; }}
                QLabel#Win11MessageText {{ color: {c['text']}; font-size: 12px; font-weight: normal; }}
                QPushButton#Win11MessageOk {{ background: {c['accent']}; color: {c['window']}; border: none; border-radius: 7px; font-weight: 800; }}
                QPushButton#Win11MessageOk:hover {{ background: {c['text']}; color: {c['window']}; }}
            """)
            dialog.exec_()

        def _open_shader_settings_info(self):
            selected = self.shader_combo.currentData() if hasattr(self, "shader_combo") else "__NONE__"
            ru = self.current_lang == "RU"
            if not selected or selected == "__NONE__":
                self._show_themed_info_dialog(
                    "BlackBoxEmu",
                    "Сначала выберите шейдер." if ru else "Select a shader first.",
                    ru=ru,
                )
                return

            info = self.shader_manager.describe(selected)
            params = list(info.get("parameters", ()))
            title = f"Настройки: {self.shader_combo.currentText()}" if ru else f"Settings: {self.shader_combo.currentText()}"
            c = self._shader_theme_palette()

            dialog = QDialog(self)
            dialog.setObjectName("ShaderSettingsDialog")
            dialog.setWindowTitle(title)
            dialog.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
            dialog.setAttribute(Qt.WA_TranslucentBackground, True)
            dialog.setModal(True)
            dialog.resize(430, max(180, 150 + len(params) * 48))

            debounce = QTimer(self)
            debounce.setSingleShot(True)
            debounce.setInterval(50)
            debounce.timeout.connect(lambda: self.settings_changed.emit(self._collect()))

            surface = QFrame(dialog)
            surface.setObjectName("ShaderSettingsSurface")
            surface.setGeometry(dialog.rect())
            root = QVBoxLayout(surface)
            root.setContentsMargins(0, 0, 0, 0)
            root.setSpacing(0)

            title_bar = QFrame()
            title_bar.setObjectName("ShaderSettingsTitleBar")
            tl = QHBoxLayout(title_bar)
            tl.setContentsMargins(12, 5, 6, 5)
            tl.setSpacing(8)
            title_label = QLabel(title)
            title_label.setObjectName("ShaderSettingsTitleLabel")
            tl.addWidget(title_label, 1)
            close_btn = QPushButton("×")
            close_btn.setObjectName("ShaderSettingsClose")
            close_btn.setFixedSize(28, 26)
            close_btn.setFocusPolicy(Qt.NoFocus)
            close_btn.clicked.connect(dialog.reject)
            tl.addWidget(close_btn)
            root.addWidget(title_bar)
            enable_dialog_drag(dialog, title_bar, title_label)

            body = QVBoxLayout()
            body.setContentsMargins(12, 10, 12, 10)
            body.setSpacing(6)
            if not params:
                msg = QLabel("У этого шейдера нет пользовательских параметров." if ru else "This shader has no user-adjustable parameters.")
                msg.setObjectName("ShaderSettingsMuted")
                msg.setWordWrap(True)
                body.addWidget(msg)
            else:
                self.data.setdefault("shader_params", {})
                stored = self.data["shader_params"].setdefault(selected, {})
                for param in params:
                    value = stored.get(param.name, param.default)
                    try:
                        value = min(param.maximum, max(param.minimum, float(value)))
                    except (TypeError, ValueError):
                        value = param.default
                    stored[param.name] = value

                    row = QFrame()
                    row.setObjectName("ShaderParameterRow")
                    rl = QVBoxLayout(row)
                    rl.setContentsMargins(7, 5, 7, 5)
                    rl.setSpacing(3)
                    head = QHBoxLayout()
                    head.setContentsMargins(0, 0, 0, 0)
                    label = QLabel(self.shader_manager.localize_parameter_label(param.label, self.current_lang))
                    label.setObjectName("ShaderParameterLabel")
                    value_label = QLabel(self._format_shader_value(value, param.step))
                    value_label.setObjectName("ShaderParameterValue")
                    head.addWidget(label, 1)
                    head.addWidget(value_label, 0, Qt.AlignRight)
                    rl.addLayout(head)
                    slider = QSlider(Qt.Horizontal)
                    slider.setObjectName("ShaderParameterSlider")
                    steps = max(1, int(round((param.maximum - param.minimum) / param.step)))
                    slider.setRange(0, steps)
                    slider.setValue(max(0, min(steps, int(round((value - param.minimum) / param.step)))))

                    def on_value_changed(pos, p=param, lab=value_label):
                        actual = p.minimum + pos * p.step
                        actual = min(p.maximum, max(p.minimum, actual))
                        stored[p.name] = actual
                        lab.setText(self._format_shader_value(actual, p.step))
                        mark_dirty = getattr(self, "_mark_dirty", None)
                        if callable(mark_dirty):
                            mark_dirty("shader_params")
                        debounce.start()

                    slider.valueChanged.connect(on_value_changed)
                    rl.addWidget(slider)
                    body.addWidget(row)

            footer = QHBoxLayout()
            footer.addStretch()
            ok = QPushButton("Готово" if ru else "Done")
            ok.setObjectName("ShaderSettingsOk")
            ok.setFixedHeight(28)
            ok.setMinimumWidth(86)
            ok.clicked.connect(dialog.accept)
            footer.addWidget(ok)
            body.addLayout(footer)
            root.addLayout(body, 1)

            dialog.setStyleSheet(f"""
                QDialog#ShaderSettingsDialog {{ background: transparent; border: none; }}
                QFrame#ShaderSettingsSurface {{ background: {c['window']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 12px; }}
                QFrame#ShaderSettingsTitleBar {{ background: {c['panel2']}; border-bottom: 1px solid {c['border']}; border-top-left-radius: 12px; border-top-right-radius: 12px; }}
                QLabel#ShaderSettingsTitleLabel {{ color: {c['text']}; font-size: 12px; font-weight: 800; }}
                QPushButton#ShaderSettingsClose {{ background: transparent; color: {c['text']}; border: 1px solid transparent; border-radius: 7px; font-size: 16px; font-weight: 700; }}
                QPushButton#ShaderSettingsClose:hover {{ background: {c['panel']}; border-color: {c['border']}; }}
                QLabel#ShaderSettingsMuted {{ color: {c['muted']}; font-size: 11px; font-weight: normal; padding: 8px; }}
                QFrame#ShaderParameterRow {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 8px; }}
                QLabel#ShaderParameterLabel {{ color: {c['text']}; font-size: 10px; font-weight: 500; }}
                QLabel#ShaderParameterValue {{ color: {c['accent']}; font-size: 10px; font-weight: 800; min-width: 48px; }}
                QSlider#ShaderParameterSlider {{ height: 18px; }}
                QSlider#ShaderParameterSlider::groove:horizontal {{ height: 4px; background: {c['panel2']}; border: 1px solid {c['border']}; border-radius: 2px; }}
                QSlider#ShaderParameterSlider::handle:horizontal {{ width: 12px; margin: -5px 0; background: {c['accent']}; border: 2px solid {c['text']}; border-radius: 6px; }}
                QPushButton#ShaderSettingsOk {{ background: {c['panel2']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; font-weight: 700; }}
                QPushButton#ShaderSettingsOk:hover {{ background: {c['border']}; color: {c['window']}; }}
            """)
            surface.resize(dialog.size())
            dialog.exec_()
            if debounce.isActive():
                debounce.stop()
                self.settings_changed.emit(self._collect())
            debounce.deleteLater()

        @staticmethod
        def _format_shader_value(value, step=0.01):
            try:
                value = float(value)
                step = float(step)
            except (TypeError, ValueError):
                return str(value)
            if step >= 1.0:
                return str(int(round(value)))
            if step >= 0.1:
                return f"{value:.1f}"
            if step >= 0.01:
                return f"{value:.2f}"
            return f"{value:.3f}"

        def _theme_name(self):
            try:
                central = self.window().centralWidget()
                if central is not None:
                    return str(central.property("bbTheme") or "TEAL")
            except RuntimeError:
                pass
            return "TEAL"

        def _shader_selection_changed(self, index):
            selected = self.shader_combo.itemData(index) if hasattr(self, "shader_combo") else "__NONE__"
            selected = selected or "__NONE__"
            if selected != "__NONE__":
                try:
                    info = self.shader_manager.describe(selected)
                    defaults = {p.name: p.default for p in info.get("parameters", ())}
                    stored = self.data.setdefault("shader_params", {}).setdefault(selected, {})
                    for name, value in defaults.items():
                        try:
                            stored[name] = float(stored.get(name, value))
                        except (TypeError, ValueError):
                            stored[name] = value
                except OSError:
                    pass
            self.data["shader"] = selected
            self._update_shader_info()
            self._mark_dirty()
            # Apply after a short quiet period so rapid D-pad left/right changes
            # compile only the final shader instead of every intermediate choice.
            self._shader_emit_timer.start()

        def _emit_shader_settings_changed_now(self):
            self.settings_changed.emit(self._collect())

        def _shader_folder(self):
            configured = str(self.data.get("paths", {}).get("shaders", "shaders") or "shaders")
            return configured if os.path.isabs(configured) else os.path.join(self.store.base_dir, configured)

        def _refresh_shader_list(self, selected_token=None, show_unsupported=False):
            selected_token = selected_token or "__NONE__"
            items, rejected = self.shader_manager.scan_report(self._shader_folder())
            self._last_shader_rejections = rejected
            valid_paths = {item.path for item in items}
            if selected_token != "__NONE__" and selected_token not in valid_paths:
                selected_token = "__NONE__"
                self.data["shader"] = "__NONE__"
            self.shader_combo.blockSignals(True)
            self.shader_combo.clear()
            self.shader_combo.addItem("Без шейдера" if self.current_lang == "RU" else "No shader", "__NONE__")
            for item in items:
                self.shader_combo.addItem(item.display_name, item.path)
            idx = self.shader_combo.findData(selected_token)
            self.shader_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self.shader_combo.blockSignals(False)
            self._update_shader_info()

            if show_unsupported and rejected:
                self._show_shader_rejections_dialog(rejected)

        def _show_shader_rejections_dialog(self, rejected):
            """Theme-matched dialog for skipped/unsupported shaders.

            This intentionally avoids native QMessageBox so the diagnostic window
            follows the active BlackBoxEmu theme instead of using the Windows default.
            """
            ru = self.current_lang == "RU"
            c = self._shader_theme_palette()
            title = "Несовместимые шейдеры" if ru else "Unsupported shaders"
            intro = (
                "Некоторые файлы в папке shaders пропущены, потому что они не "
                "соответствуют интерфейсу BlackBoxEmu. Программа продолжает работу."
                if ru else
                "Some shaders in the shaders folder were skipped because they do not "
                "match the BlackBoxEmu shader interface. The emulator continues running."
            )

            dialog = QDialog(self)
            dialog.setObjectName("ShaderRejectDialog")
            dialog.setWindowTitle(title)
            dialog.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
            dialog.setAttribute(Qt.WA_TranslucentBackground, True)
            dialog.setModal(True)
            visible = min(len(rejected), 12)
            dlg_h = min(450, 213 + visible * 25 + (24 if len(rejected) > visible else 0))
            dialog.setFixedSize(520, dlg_h)

            surface = QFrame(dialog)
            surface.setObjectName("ShaderRejectSurface")
            surface.setGeometry(dialog.rect())
            root = QVBoxLayout(surface)
            root.setContentsMargins(0, 0, 0, 0)
            root.setSpacing(0)

            title_bar = QFrame()
            title_bar.setObjectName("ShaderRejectTitleBar")
            tl = QHBoxLayout(title_bar)
            tl.setContentsMargins(14, 7, 7, 7)
            tl.setSpacing(8)
            icon = QLabel("!")
            icon.setObjectName("ShaderRejectTitleIcon")
            icon.setAlignment(Qt.AlignCenter)
            icon.setFixedSize(24, 24)
            tl.addWidget(icon, 0, Qt.AlignVCenter)
            title_label = QLabel(title)
            title_label.setObjectName("ShaderRejectTitle")
            tl.addWidget(title_label, 1)
            close_btn = QPushButton("×")
            close_btn.setObjectName("ShaderRejectClose")
            close_btn.setFixedSize(28, 26)
            close_btn.setFocusPolicy(Qt.NoFocus)
            close_btn.clicked.connect(dialog.reject)
            tl.addWidget(close_btn)
            root.addWidget(title_bar)
            enable_dialog_drag(dialog, title_bar, title_label, icon)

            body = QVBoxLayout()
            body.setContentsMargins(16, 12, 16, 8)
            body.setSpacing(8)

            intro_label = QLabel(intro)
            intro_label.setObjectName("ShaderRejectIntro")
            intro_label.setWordWrap(True)
            intro_label.setStyleSheet("font-size: 11px; font-weight: normal;")
            body.addWidget(intro_label)

            count_label = QLabel(
                (f"Пропущено файлов: {len(rejected)}" if ru else f"Skipped files: {len(rejected)}")
            )
            count_label.setObjectName("ShaderRejectCount")
            count_label.setStyleSheet("font-size: 11px; font-weight: normal;")
            body.addWidget(count_label)

            list_widget = QListWidget()
            list_widget.setObjectName("ShaderRejectList")
            list_widget.setFocusPolicy(Qt.NoFocus)
            list_widget.setSelectionMode(QAbstractItemView.NoSelection)
            list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            for item in rejected[:12]:
                name = item.get("display_name", item.get("path", "shader"))
                reason = item.get("reason_ru" if ru else "reason", "unsupported shader")
                row = QListWidgetItem(f"• {name} — {reason}")
                list_widget.addItem(row)
            if len(rejected) > 12:
                extra = len(rejected) - 12
                list_widget.addItem(
                    QListWidgetItem(f"… и ещё {extra}" if ru else f"… and {extra} more")
                )
            body.addWidget(list_widget, 1)
            root.addLayout(body, 1)

            footer = QHBoxLayout()
            footer.setContentsMargins(16, 4, 16, 12)
            footer.addStretch()
            ok = QPushButton("ОК" if ru else "OK")
            ok.setObjectName("ShaderRejectOk")
            ok.setFixedSize(84, 30)
            ok.clicked.connect(dialog.accept)
            footer.addWidget(ok)
            root.addLayout(footer)

            dialog.setStyleSheet(f"""
                QDialog#ShaderRejectDialog {{ background: transparent; border: none; }}
                QFrame#ShaderRejectSurface {{
                    background: {c['window']}; color: {c['text']};
                    border: 1px solid {c['border']}; border-radius: 14px;
                }}
                QFrame#ShaderRejectTitleBar {{
                    background: {c['panel2']};
                    border-bottom: 1px solid {c['border']};
                    border-top-left-radius: 14px; border-top-right-radius: 14px;
                }}
                QLabel#ShaderRejectTitleIcon {{
                    background: {c['accent']}; color: {c['window']};
                    border-radius: 12px; font-size: 13px; font-weight: 900;
                }}
                QLabel#ShaderRejectTitle {{
                    color: {c['text']}; font-size: 12px; font-weight: 800;
                }}
                QPushButton#ShaderRejectClose {{
                    background: transparent; color: {c['muted']};
                    border: 1px solid transparent; border-radius: 7px;
                    font-size: 17px; font-weight: 700;
                }}
                QPushButton#ShaderRejectClose:hover {{
                    background: {c['panel']}; color: {c['text']}; border-color: {c['border']};
                }}
                QLabel#ShaderRejectIntro {{
                    color: {c['text']}; font-size: 11px; font-weight: normal;
                }}
                QLabel#ShaderRejectCount {{
                    color: {c['accent']}; font-size: 11px; font-weight: normal;
                }}
                QListWidget#ShaderRejectList {{
                    background: {c['panel']}; color: {c['text']};
                    border: 1px solid {c['border']}; border-radius: 8px;
                    padding: 5px; font-size: 10px;
                    outline: none;
                }}
                QListWidget#ShaderRejectList::item {{
                    padding: 3px 6px; border-radius: 5px;
                }}
                QListWidget#ShaderRejectList::item:hover {{
                    background: {c['panel2']};
                }}
                QPushButton#ShaderRejectOk {{
                    background: {c['accent']}; color: {c['window']};
                    border: none; border-radius: 7px; font-size: 11px; font-weight: 800;
                }}
                QPushButton#ShaderRejectOk:hover {{
                    background: {c['text']}; color: {c['window']};
                }}
            """)
            dialog.exec_()

        def _rescan_shaders(self):
            selected = self.shader_combo.currentData() or "__NONE__"
            invalidate = getattr(self.shader_manager, "invalidate_caches", None)
            if callable(invalidate):
                invalidate()
            self._refresh_shader_list(selected, show_unsupported=True)
            if selected != "__NONE__" and self.shader_combo.currentData() == selected:
                self._shader_force_reload_pending = True
                self.settings_changed.emit(self._collect())

        def _open_shader_folder(self):
            folder = self._shader_folder()
            self.shader_manager.ensure_directory(folder)
            try:
                os.startfile(folder)
            except OSError as exc:
                QMessageBox.information(self, "BlackBoxEmu", str(exc))

        def _update_shader_info(self):
            count = max(0, self.shader_combo.count() - 1) if hasattr(self, "shader_combo") else 0
            selected = self.shader_combo.currentData() if hasattr(self, "shader_combo") else "__NONE__"
            name = self.shader_combo.currentText() if hasattr(self, "shader_combo") else ""
            ru = self.current_lang == "RU"
            if selected and selected != "__NONE__":
                info = self.shader_manager.describe(selected)
                state = info.get("kind", "shader")
                deps = info.get("passes")
                tail = f" · passes: {deps}" if deps is not None else ""
                pcount = len(info.get("parameters", ()))
                self.shader_info.setText(
                    (f"Найдено: {count} · выбран: {name} · OpenGL · {state} · параметров: {pcount}{tail}\n\n"
                     "Работает через текущий OpenGL shader pipeline. Настройки меняют только реальные uniform-параметры shader.") if ru else
                    (f"Found: {count} · selected: {name} · OpenGL · {state} · parameters: {pcount}{tail}\n\n"
                     "Uses the existing OpenGL shader pipeline. Settings change only real shader uniform parameters.")
                )
            else:
                self.shader_info.setText(
                    (f"Найдено: {count} · совместимые .glsl/.frag · папка shaders\n\n"
                     "Несовместимые или повреждённые shader-файлы пропускаются и не завершают программу.\n"
                     "Рабочий OpenGL pipeline не изменён.") if ru else
                    (f"Found: {count} · compatible .glsl/.frag · shaders folder\n\n"
                     "Incompatible or damaged shader files are skipped and cannot terminate the emulator.\n"
                     "The working OpenGL pipeline is unchanged.")
                )

