"""Small reusable drag handler for frameless BlackBoxEmu dialogs.

Only widgets explicitly passed as drag handles move the parent dialog. Buttons,
text fields, lists, sliders and other controls keep their normal mouse behavior.
"""
from __future__ import annotations

from PyQt5.QtCore import QEvent, QObject, Qt


class _DialogDragFilter(QObject):
    def __init__(self, dialog, handles):
        super().__init__(dialog)
        self._dialog = dialog
        self._handles = tuple(widget for widget in handles if widget is not None)
        self._offset = None
        for widget in self._handles:
            widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched not in self._handles:
            return False

        event_type = event.type()
        if event_type in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if event.button() == Qt.LeftButton:
                self._offset = event.globalPos() - self._dialog.frameGeometry().topLeft()
                event.accept()
                return True
        elif event_type == QEvent.MouseMove:
            if self._offset is not None and (event.buttons() & Qt.LeftButton):
                self._dialog.move(event.globalPos() - self._offset)
                event.accept()
                return True
        elif event_type == QEvent.MouseButtonRelease:
            if event.button() == Qt.LeftButton and self._offset is not None:
                self._offset = None
                event.accept()
                return True
        return False


def enable_dialog_drag(dialog, *handles):
    """Enable dragging the frameless dialog from the supplied title-bar widgets."""
    if dialog is None or not handles:
        return None
    drag_filter = _DialogDragFilter(dialog, handles)
    # Keep an explicit Python reference as well as the QObject parent ownership.
    dialog._bb_dialog_drag_filter = drag_filter
    return drag_filter
