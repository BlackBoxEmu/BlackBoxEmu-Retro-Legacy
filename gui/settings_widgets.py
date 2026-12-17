"""Reusable presentation-only widgets used by settings and other UI surfaces.

The widget implementations live here. ``gui.settings_panel`` re-exports the
legacy names for compatibility with existing imports and settings-page factories.
"""

from PyQt5.QtCore import (
    Qt, QPropertyAnimation, QEasingCurve, pyqtProperty, pyqtSignal,
    QPoint, QEvent, QTimer, QSize,
)
from PyQt5.QtGui import QPainter, QPen, QColor
from PyQt5.QtWidgets import (
    QCheckBox, QSlider, QWidget, QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QSizePolicy,
    QApplication, QTabBar, QListWidget, QListWidgetItem, QAbstractItemView, QScrollBar,
)

class StickSettingsSlider(QSlider):
    """Stick-settings slider that consumes mouse-wheel events at its bounds.

    QAbstractSlider can leave a wheel event unaccepted when the current value
    is already at the minimum/maximum. In a QScrollArea that lets the same
    wheel event bubble up and scroll the page. Stick sliders should keep the
    wheel interaction local, including at 0%/maximum, without changing the
    normal QSlider stepping behavior.
    """

    def wheelEvent(self, event):
        super().wheelEvent(event)
        event.accept()


class ToggleSwitch(QCheckBox):
    """Compact neon toggle with a restrained V1.6 slide animation."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setObjectName("ToggleSwitch")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(26)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._thumb_progress = 1.0 if self.isChecked() else 0.0
        self._toggle_anim = QPropertyAnimation(self, b"thumbProgress", self)
        self._toggle_anim.setDuration(125)
        self._toggle_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.stateChanged.connect(self._animate_toggle)

    def _get_thumb_progress(self):
        return float(self._thumb_progress)

    def _set_thumb_progress(self, value):
        self._thumb_progress = float(value)
        self.update()

    thumbProgress = pyqtProperty(float, fget=_get_thumb_progress, fset=_set_thumb_progress)

    def _animate_toggle(self, state):
        target = 1.0 if bool(state) else 0.0
        self._toggle_anim.stop()
        self._toggle_anim.setStartValue(self._thumb_progress)
        self._toggle_anim.setEndValue(target)
        self._toggle_anim.start()

    def _colors(self):
        theme = None
        try:
            central = self.window().centralWidget()
            if central is not None:
                theme = central.property("bbTheme")
        except RuntimeError:
            theme = None
        return {
            "TEAL": ("#08343A", "#00F2FE", "#0A8B91", "#EAFBFF"),
            "GRAPHITE": ("#24272D", "#0A84FF", "#176FD1", "#F2F7FF"),
            "STEEL_AQUA": ("#243842", "#56C4DC", "#347B8D", "#E6FAFF"),
        }.get(str(theme), ("#08343A", "#00F2FE", "#0A8B91", "#EAFBFF"))

    def sizeHint(self):
        base = super().sizeHint()
        return base.__class__(max(base.width(), 90), 28)

    def mousePressEvent(self, event):
        # Explicitly use QCheckBox.click() so custom painting cannot interfere
        # with the normal checked/clicked signal path. This keeps mouse behavior
        # identical to the original checkbox and the gamepad activation path.
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.setFocus(Qt.MouseFocusReason)
            self.click()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and self.isEnabled():
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        off_bg, accent, on_bg, text_color = self._colors()
        rect = self.rect().adjusted(1, 1, -1, -1)
        track_w, track_h = 42, 22
        tx = rect.right() - track_w - 4
        ty = rect.center().y() - track_h // 2
        track = rect.__class__(tx, ty, track_w, track_h)
        enabled = self.isEnabled()
        checked = self.isChecked()
        bg = QColor(on_bg if checked else off_bg)
        if not enabled:
            bg.setAlpha(120)
        selected = bool(self.property("gamepadSelected"))
        # Normal switch border stays subtle; the gamepad cursor is a crisp
        # contour around the switch itself, matching the navigation highlight
        # used by the Control tab.
        border = QColor(accent)
        border_width = 1.2
        border.setAlpha(255 if checked or self.hasFocus() or selected else 150)
        p.setPen(QPen(border, border_width))
        p.setBrush(bg)
        p.drawRoundedRect(track, track_h / 2, track_h / 2)

        thumb_d = 16
        left_x = track.left() + 3
        right_x = track.right() - thumb_d - 3
        thumb_x = int(round(left_x + (right_x - left_x) * self._thumb_progress))
        thumb_y = track.center().y() - thumb_d // 2
        thumb = rect.__class__(thumb_x, thumb_y, thumb_d, thumb_d)
        thumb_color = QColor("#FFFFFF" if checked else "#9AA7B5")
        if not enabled:
            thumb_color.setAlpha(130)
        p.setPen(Qt.NoPen)
        p.setBrush(thumb_color)
        p.drawEllipse(thumb)

        if selected:
            # Crisp controller cursor: a single sharp theme-colored contour
            # around the toggle itself. No outer blur/glow, so the focus ring
            # stays clean and readable even at small UI sizes.
            cursor_pen = QColor(accent)
            cursor_pen.setAlpha(255)
            p.setBrush(Qt.NoBrush)
            # The painted toggle contour is antialiased; a slightly heavier
            # 2.4px pen makes it read like the crisp 2px gamepad rings elsewhere.
            p.setPen(QPen(cursor_pen, 2.4))
            p.drawRoundedRect(track.adjusted(-1, -1, 1, 1), 13, 13)

        p.setPen(QColor(text_color))
        p.setFont(self.font())
        text_rect = rect.adjusted(0, 0, -(track_w + 12), 0)
        p.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, self.text())
        p.end()


class GamepadCursorOverlay(QWidget):
    """Small transparent neon cursor drawn over the checkbox indicator only."""
    def __init__(self, parent=None, accent="#00F2FE"):
        super().__init__(parent)
        self.accent = QColor(accent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(21, 21)
        self.setObjectName("GamepadCursorOverlay")
        self.hide()

    def set_accent(self, accent):
        self.accent = QColor(accent)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        # Outer soft glow, but keep the center fully transparent.
        for width, alpha in ((5, 45), (3, 90), (2, 255)):
            c = QColor(self.accent)
            c.setAlpha(alpha)
            pen = QPen(c, width)
            p.setPen(pen)
            inset = width / 2 + 1
            p.drawRoundedRect(self.rect().adjusted(int(inset), int(inset), -int(inset), -int(inset)), 5, 5)
        p.end()


class GamepadSelectionOverlay(QWidget):
    """Theme-colored selection outline painted above a control without affecting layout."""
    def __init__(self, parent=None, accent="#00F2FE"):
        super().__init__(parent)
        self.accent = QColor(accent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setObjectName("GamepadSelectionOverlay")
        self.hide()

    def set_accent(self, accent):
        color = QColor(accent)
        if color != self.accent:
            self.accent = color
            self.update()

    def paintEvent(self, event):
        if self.width() < 4 or self.height() < 4:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        color = QColor(self.accent)
        color.setAlpha(255)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color, 2.0))
        # Paint inside the target geometry. The overlay is not in any layout and
        # therefore cannot resize rows when the selected gamepad item changes.
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 5, 5)
        p.end()


class CoreOptionSlider(QWidget):
    """Compact slider for discrete values accepted by a libretro core option.

    The public value is the core's real token (for example 85), while the inner
    QSlider moves across a finite list of allowed values. That prevents the UI
    from writing unsupported percentages into a core option table.
    """
    valueChanged = pyqtSignal(int)

    def __init__(self, values, default, parent=None):
        super().__init__(parent)
        self._values = [int(value) for value in values]
        if not self._values:
            raise ValueError("CoreOptionSlider requires at least one value")
        self._slider = QSlider(Qt.Horizontal, self)
        self._slider.setObjectName("CoreOptionDiscreteSlider")
        self._slider.setRange(0, len(self._values) - 1)
        self._slider.setSingleStep(1)
        self._slider.setPageStep(max(1, len(self._values) // 10))
        self._value_label = QLabel()
        self._value_label.setObjectName("CoreOptionValueLabel")
        # These percentages belong to the Genesis/Nestopia advanced core
        # controls; keep them readable on every supported dark theme.
        self._value_label.setStyleSheet("color: #FFFFFF; background: transparent;")
        self._value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._value_label.setMinimumWidth(42)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self._slider, 1)
        row.addWidget(self._value_label, 0)
        self._slider.valueChanged.connect(self._on_index_changed)
        self.setValue(default)

    def _on_index_changed(self, index):
        value = self._values[max(0, min(len(self._values) - 1, int(index)))]
        self._value_label.setText(f"{value}%")
        self.valueChanged.emit(value)

    def value(self):
        return self._values[self._slider.value()]

    def setValue(self, value):
        try:
            requested = int(value)
        except (TypeError, ValueError, OverflowError):
            requested = self._values[0]
        index = min(range(len(self._values)), key=lambda i: abs(self._values[i] - requested))
        self._slider.setValue(index)


class FullWidthTabBar(QTabBar):
    """V1.6: compact tabs that evenly fill the complete settings width."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setExpanding(False)
        self.setUsesScrollButtons(False)
        self.setElideMode(Qt.ElideNone)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(26)

    def sizeHint(self):
        base = super().sizeHint()
        parent = self.parentWidget()
        width = parent.width() if parent is not None else base.width()
        return QSize(max(base.width(), width), 26)

    def tabSizeHint(self, index):
        count = self.count()
        if count <= 0:
            return super().tabSizeHint(index)
        # Before layout, both widget and parent widths can be zero. Fall back
        # to the base tab hint so initial tabs never collapse to a 1px strip.
        base_width = max(1, super().tabSizeHint(index).width())
        parent = self.parentWidget()
        parent_width = parent.width() if parent is not None else 0
        # Keep tiny, uniform 3px gaps while using the whole available row.
        gap = 3
        minimum_total = base_width * count + gap * (count - 1)
        total = max(self.width(), parent_width, minimum_total)
        usable = max(count, total - gap * (count - 1))
        width = usable // count
        if index == count - 1:
            width = max(1, usable - width * (count - 1))
        return QSize(width, 26)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.updateGeometry()
        self.update()


class _BBSelectPopup(QWidget):
    """In-window popup list for BBSelect/FixedPopupComboBox.

    It is deliberately a normal child widget of the main window rather than a
    native popup window. This keeps it above QOpenGLWidget in fullscreen on
    Windows and avoids native Z-order/DirectComposition issues.
    """
    def __init__(self, owner, accent="#00F2FE"):
        super().__init__(owner.window())
        self.owner = owner
        self.accent = QColor(accent)
        self.setObjectName("BBSelectPopup")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setWindowFlags(Qt.Widget)
        self.list = QListWidget(self)
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setMouseTracking(True)
        # Keep a visible, predictable pointer over the Library filter popup.
        # The list is a sibling overlay of its combo, so it cannot inherit the
        # combo cursor automatically. Other settings BBSelects retain the
        # standard arrow cursor, matching their existing behavior.
        self.list.setCursor(Qt.PointingHandCursor if owner.objectName() == "LibrarySystemFilter" else Qt.ArrowCursor)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list.setUniformItemSizes(True)
        self.list.setSpacing(0)
        # Own the scrollbar from the moment the list is created. This prevents
        # the native Windows scrollbar from flashing on the first popup show.
        self._scrollbar = QScrollBar(Qt.Vertical, self.list)
        self.list.setVerticalScrollBar(self._scrollbar)
        self.list.itemClicked.connect(self._activate_item)
        # BBSelect must paint fully on its first visible frame.  The popup is an
        # in-window child used specifically to avoid native-popup/OpenGL issues;
        # animating its opacity can leave a transient transparent/stacked frame
        # while Qt/Windows polishes the child.  Keep the Visual Polish animations
        # elsewhere, but show BBSelect at full opacity immediately.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(0)
        layout.addWidget(self.list)
        self.hide()
        self._apply_style()

    def _theme_colors(self):
        # BBSelect is an in-window child, while bbTheme is stored on the
        # top-level central widget. Read the live property directly so every
        # popup always follows the currently selected theme.
        theme = None
        try:
            window = self.owner.window()
            central = window.centralWidget() if window is not None else None
            if central is not None:
                theme = central.property("bbTheme")
        except RuntimeError:
            theme = None
        if not theme:
            theme = self.owner.property("bbTheme") or "TEAL"
        colors = {
            # popup/list colors + exact scrollbar colors used by the main Controls scrollbar
            "TEAL": ("#08151A", "#00F2FE", "#0D3036", "#EAFBFF", "#075B5E", "#00C8D3", "#00A8B0"),
            "GRAPHITE": ("#111317", "#5FA8FF", "#202733", "#F3F7FF", "#3B3B40", "#0A84FF", "#0066CC"),
            "STEEL_AQUA": ("#0C1821", "#56C4DC", "#213943", "#E6FAFF", "#244A5A", "#56C4DC", "#3E9CB4"),
        }
        return colors.get(str(theme), colors["TEAL"])

    def _apply_style(self):
        bg, accent, hover, text, scrollbar_normal, scrollbar_hover, scrollbar_pressed = self._theme_colors()
        self.accent = QColor(accent)
        # Apply the popup and the list style before the widget can ever be shown.
        # The scrollbar also gets its own stylesheet so Qt/Windows cannot paint
        # the native white scrollbar during the first show/polish pass.
        popup_list_font = "13px" if self.owner.objectName() == "ShaderComboBox" else "9pt"
        popup_qss = f"""
            QWidget#BBSelectPopup {{
                background: {bg};
                border: 1px solid {accent};
                border-radius: 4px;
            }}
            QListWidget {{
                background: transparent;
                color: {text};
                border: none;
                outline: none;
                padding: 0px;
                font-size: {popup_list_font};
            }}
            QListWidget::item {{
                background: transparent;
                padding: 4px 8px;
                margin: 0px;
                border: none;
                border-radius: 0px;
            }}
            QListWidget::item:hover {{
                background: {hover};
            }}
            QListWidget::item:selected {{
                background: {hover};
                color: {accent};
                font-weight: 700;
            }}
        """
        scrollbar_qss = f"""
            QScrollBar:vertical {{
                background: transparent;
                width: 7px;
                min-width: 7px;
                max-width: 7px;
                margin: 2px 4px 2px 0px;
                border: none;
                outline: none;
            }}
            QScrollBar::handle:vertical {{
                background: {scrollbar_normal};
                min-height: 44px;
                border-radius: 3px;
                border: none;
                margin: 0px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {scrollbar_hover};
            }}
            QScrollBar::handle:vertical:pressed {{
                background: {scrollbar_pressed};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px; width: 0px; border: none; background: transparent;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent; border: none;
            }}
        """
        self.setStyleSheet(popup_qss)
        self.list.setStyleSheet(popup_qss + scrollbar_qss)
        self._scrollbar.setStyleSheet(scrollbar_qss)
        # Force Qt to polish the already-owned scrollbar now, not on first show.
        self._scrollbar.style().unpolish(self._scrollbar)
        self._scrollbar.style().polish(self._scrollbar)
        self._scrollbar.update()

    def populate(self):
        # Theme is applied by _apply_style() when the popup is created or the
        # owner theme changes. Do not re-polish the whole popup on every open.
        self.list.clear()
        for i in range(self.owner.count()):
            item = QListWidgetItem(self.owner.itemText(i))
            item.setData(Qt.UserRole, i)
            self.list.addItem(item)
        self.list.setCurrentRow(max(0, self.owner.currentIndex()))
        current = self.list.currentItem()
        if current is not None:
            self.list.scrollToItem(current, QAbstractItemView.EnsureVisible)
        self._scrollbar.update()

    def move_selection(self, delta):
        """Move the highlighted row without changing the owner's committed value."""
        if not self.isVisible() or self.owner.count() <= 0:
            return False
        current = self.list.currentRow()
        if current < 0:
            current = max(0, self.owner.currentIndex())
        target = max(0, min(self.owner.count() - 1, current + (1 if delta > 0 else -1)))
        if target != current:
            self.list.setCurrentRow(target)
        item = self.list.currentItem()
        if item is not None:
            self.list.scrollToItem(item, QAbstractItemView.EnsureVisible)
        return True

    def activate_current(self, focus_reason=Qt.OtherFocusReason):
        """Commit the highlighted popup row from keyboard/gamepad navigation."""
        if not self.isVisible():
            return False
        item = self.list.currentItem()
        if item is None:
            return False
        self._activate_item(item, focus_reason=focus_reason)
        return True

    def _activate_item(self, item, focus_reason=Qt.MouseFocusReason):
        try:
            idx = int(item.data(Qt.UserRole))
        except (TypeError, ValueError):
            idx = -1
        # The owner combo can be repopulated (for example, after a language
        # change) while this popup is still open. A stale row must never select
        # an out-of-range index or blank out the combo.
        if idx < 0 or idx >= self.owner.count() or self.owner.itemText(idx) != item.text():
            self.hide()
            self.owner._custom_popup_open = False
            return
        self.owner._custom_popup_index = idx
        self.owner.setCurrentIndex(idx)
        self.hide()
        self.owner._custom_popup_open = False
        self.owner.setFocus(focus_reason)

    def _calculate_geometry(self):
        # Calculate geometry without changing parent/window flags. Reusing this
        # path prevents native-window recreation during Move/Resize events.
        top = self.owner.window()
        fm = self.list.fontMetrics()
        longest = max((self.owner.itemText(i) for i in range(self.owner.count())), key=len, default="")
        content_w = fm.horizontalAdvance(longest) + 24
        width = max(self.owner.width(), min(380, content_w))
        row_h = max(22, self.list.sizeHintForRow(0) if self.owner.count() else fm.height() + 4)
        visible_rows = min(max(self.owner.count(), 1), 8)
        desired_h = row_h * visible_rows + 4
        popup = top.rect()
        anchor = self.owner.mapTo(top, QPoint(0, self.owner.height()))
        max_x = max(0, popup.width() - width)
        x = max(0, min(anchor.x(), max_x))
        y = anchor.y()
        if y + desired_h > popup.height():
            y = self.owner.mapTo(top, QPoint(0, 0)).y() - desired_h
        max_y = max(0, popup.height() - desired_h)
        y = max(0, min(y, max_y))
        return x, y, width, desired_h

    def show_for_owner(self):
        # Re-apply the theme at open time so an already-created BBSelect also
        # updates immediately after switching themes.
        self._apply_style()
        self.populate()
        top = self.owner.window()
        # The popup is created as a child of the top-level window and must keep
        # that parent/window type. Reparenting + setWindowFlags on every open can
        # recreate the native handle on Windows and make a frameless/OpenGL
        # window visibly jump. Only repair the parent if it truly changed.
        if self.parentWidget() is not top:
            self.setParent(top, Qt.Widget)
        self.setGeometry(*self._calculate_geometry())
        self.raise_()
        self.show()
        self._scrollbar.update()
        self.owner._custom_popup_open = True


class FixedPopupComboBox(QComboBox):
    """Compact BBSelect with an in-window popup safe over QOpenGLWidget."""
    CLOSED_FIELD_HEIGHT = 16

    def __init__(self, parent=None):
        super().__init__(parent)
        self._custom_popup = None
        self._custom_popup_open = False
        self._custom_popup_index = -1
        self.setCursor(Qt.PointingHandCursor)
        # QSS min-height is only a lower bound; font metrics and vertical
        # padding made 16px and 18px look identical. Fix the actual closed
        # control geometry. Popup rows use a separate widget and are untouched.
        self.setFixedHeight(self.CLOSED_FIELD_HEIGHT)

    def _ensure_custom_popup(self):
        if self._custom_popup is None:
            self._custom_popup = _BBSelectPopup(self)
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(self)
        return self._custom_popup

    def showPopup(self):
        popup = self._ensure_custom_popup()
        if self._custom_popup_open:
            self.hidePopup()
            return
        popup.show_for_owner()
        self._custom_popup_open = True

    def hidePopup(self):
        if self._custom_popup is not None:
            self._custom_popup.hide()
        self._custom_popup_open = False

    def _popup_contains_global(self, pos):
        popup = self._custom_popup
        if popup is None or not popup.isVisible():
            return False
        return popup.rect().contains(popup.mapFromGlobal(pos))

    def eventFilter(self, obj, event):
        # Each combo installs this filter on QApplication when its custom popup
        # is first created. Closed combos have no work to do for app-wide events.
        if not self._custom_popup_open:
            return False
        event_type = event.type()
        if event_type not in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Resize, QEvent.Move):
            return False
        if event_type == QEvent.MouseButtonPress:
            pos = event.globalPos()
            owner_hit = self.rect().contains(self.mapFromGlobal(pos))
            if not owner_hit and not self._popup_contains_global(pos):
                self.hidePopup()
        elif event_type == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self.hidePopup()
                self.setFocus(Qt.OtherFocusReason)
                return True
            if event.key() in (Qt.Key_Up, Qt.Key_Down):
                delta = -1 if event.key() == Qt.Key_Up else 1
                self.setCurrentIndex(max(0, min(self.count() - 1, self.currentIndex() + delta)))
                if self._custom_popup is not None:
                    self._custom_popup.list.setCurrentRow(self.currentIndex())
                    self._custom_popup.list.scrollToItem(self._custom_popup.list.currentItem(), QAbstractItemView.EnsureVisible)
                return True
            if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                self.hidePopup()
                return True
        elif event_type == QEvent.Resize:
            QTimer.singleShot(0, self._reposition_popup)
        elif event_type == QEvent.Move:
            QTimer.singleShot(0, self._reposition_popup)
        return False

    def _reposition_popup(self):
        if self._custom_popup_open and self._custom_popup is not None and self._custom_popup.isVisible():
            # Move only the child popup. Do not repopulate, reparent, recreate
            # window flags, or call show() while the top-level window is moving.
            self._custom_popup.setGeometry(*self._custom_popup._calculate_geometry())
            self._custom_popup.raise_()

    def setCurrentIndex(self, index):
        super().setCurrentIndex(index)
        if self._custom_popup is not None and self._custom_popup.isVisible():
            self._custom_popup.list.setCurrentRow(index)

    def gamepad_move_popup_selection(self, delta):
        """D-pad navigation for an opened BBSelect popup; never moves the page cursor."""
        popup = self._custom_popup
        return bool(self._custom_popup_open and popup is not None and popup.move_selection(delta))

    def gamepad_activate_popup_selection(self):
        popup = self._custom_popup
        return bool(self._custom_popup_open and popup is not None and popup.activate_current())

    def gamepad_cancel_popup_selection(self):
        if not self._custom_popup_open:
            return False
        self.hidePopup()
        self.setFocus(Qt.OtherFocusReason)
        return True

    def wheelEvent(self, event):
        # Keep normal combo scrolling when the popup is closed.
        if not self._custom_popup_open:
            super().wheelEvent(event)
        else:
            delta = 1 if event.angleDelta().y() < 0 else -1
            self.setCurrentIndex(max(0, min(self.count() - 1, self.currentIndex() + delta)))
            event.accept()

    def enterEvent(self, event):
        self.setCursor(Qt.PointingHandCursor)
        super().enterEvent(event)
