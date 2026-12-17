"""Library scanning, async workers, persistence queue and list widgets.

The classes in this module are UI/support components consumed by MainWindow.
Disk enumeration and archive badge inspection remain in worker threads; only
Qt model/widget operations are performed by the owning GUI thread.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import zipfile

from PyQt5.QtCore import Qt, QSize, QThread, pyqtSignal, QRect, QEvent
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import (
    QAbstractItemView, QListWidget, QStyledItemDelegate, QStyle,
    QStyleOptionViewItem,
)

from gui.ui_metrics import (
    CARD_RADIUS, CARD_PADDING_H, CARD_ROW_HEIGHT_WINDOWED,
    CARD_ROW_HEIGHT_FULLSCREEN, CARD_TEXT_SIZE_PX, CARD_BADGE_TEXT_SIZE_PX,
    CARD_BORDER_SELECTED,
)
from gui.unrar_backend import list_rar_files
from core_catalog import (
    ALL_CONTENT_EXTENSIONS, ARCHIVE_EXTENSIONS, engine_for_archive_members, system_for_archive_members,
)

_RESOURCE_DIR = getattr(
    sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

class LibraryGameDelegate(QStyledItemDelegate):
    """Paint Library rows as compact theme-aware cards matching Save slots."""
    _BADGES = {
        # Badges show the detected console family, not only the chosen core.
        # Short labels keep each badge compact at the existing row height.
        "mega drive / genesis": ("GEN", "#176F69", "#E9FFFC"),
        "master system": ("SMS", "#176F69", "#E9FFFC"),
        "master system II": ("SMS2", "#176F69", "#E9FFFC"),
        "mark-III": ("MKIII", "#176F69", "#E9FFFC"),
        "game gear": ("GG", "#176F69", "#E9FFFC"),
        "pico": ("PICO", "#176F69", "#E9FFFC"),
        "sg-1000": ("SG1", "#176F69", "#E9FFFC"),
        "sg-1000 ii + ram ext.": ("SG1+R", "#176F69", "#E9FFFC"),
        "sega cd": ("SCD", "#176F69", "#E9FFFC"),
        "snes / super famicom": ("SNES", "#6845A1", "#F7F0FF"),
        "super game boy": ("SGB", "#6845A1", "#F7F0FF"),
        "bs-x satellaview": ("BSX", "#6845A1", "#F7F0FF"),
        "sufami turbo": ("ST", "#6845A1", "#F7F0FF"),
        "game boy": ("GB", "#4F7B45", "#F0F8EC"),
        "game boy color": ("GBC", "#4F7B45", "#F0F8EC"),
        "game boy advance": ("GBA", "#4F7B45", "#F0F8EC"),
        "nes / famicom": ("NES", "#9A5A16", "#FFF6E8"),
        "famicom disk system": ("FDS", "#9A5A16", "#FFF6E8"),
        "nsf music": ("NSF", "#9A5A16", "#FFF6E8"),
        "archive": ("ARC", "#536273", "#F2F5F8"),
    }
    # Values intentionally mirror SAVES_SLOTS_THEME_QSS exactly. Alpha values
    # are byte-scaled equivalents of the QSS 0..1 alpha used by Save slots.
    _THEMES = {
        "TEAL": {
            "card": (2, 103, 106, 87), "hover": (2, 103, 106, 148),
            "selected": (2, 103, 106, 255), "border": (0, 242, 254, 41),
            "hover_border": (0, 242, 254, 87), "accent": "#00F2FE",
            "text": "#E5FFFF", "selected_text": "#FFFFFF",
        },
        "GRAPHITE": {
            "card": (58, 58, 60, 133), "hover": (70, 70, 74, 209),
            "selected": (58, 58, 60, 255), "border": (255, 255, 255, 20),
            "hover_border": (10, 132, 255, 77), "accent": "#0A84FF",
            "text": "#F2F2F7", "selected_text": "#FFFFFF",
        },
        "STEEL_AQUA": {
            "card": (42, 58, 78, 148), "hover": (42, 58, 78, 214),
            "selected": (39, 77, 96, 255), "border": (86, 196, 220, 38),
            "hover_border": (86, 196, 220, 87), "accent": "#56C4DC",
            "text": "#E1EBF5", "selected_text": "#FFFFFF",
        },
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color_cache = {}
        self._pen_cache = {}
        self._font_cache = {}
        self._metric_cache = {}

    def _color(self, value):
        key = tuple(value) if isinstance(value, (tuple, list)) else str(value)
        color = self._color_cache.get(key)
        if color is None:
            color = QColor(*key) if isinstance(key, tuple) else QColor(key)
            self._color_cache[key] = color
        return color

    def _pen(self, color, width=1):
        key = (int(color.rgba()), int(width))
        pen = self._pen_cache.get(key)
        if pen is None:
            pen = QPen(color, width)
            self._pen_cache[key] = pen
        return pen

    def _font(self, base_font, size_px, bold=False, medium=False):
        key = (base_font.toString(), int(size_px), bool(bold), bool(medium))
        font = self._font_cache.get(key)
        if font is None:
            font = QFont(base_font)
            font.setPixelSize(int(size_px))
            if bold:
                font.setBold(True)
            elif medium:
                font.setWeight(QFont.Medium)
            self._font_cache[key] = font
        return font

    def _metrics(self, font):
        key = font.toString()
        metrics = self._metric_cache.get(key)
        if metrics is None:
            metrics = QFontMetrics(font)
            self._metric_cache[key] = metrics
        return metrics

    def sizeHint(self, option, index):
        widget = option.widget
        host = widget.window() if widget is not None else None
        is_fullscreen = getattr(host, "_saves_page_is_fullscreen", None) if host is not None else None
        if callable(is_fullscreen):
            fullscreen = bool(is_fullscreen())
        else:
            fullscreen = bool(host is not None and hasattr(host, "isFullScreen") and host.isFullScreen())
        height = CARD_ROW_HEIGHT_FULLSCREEN if fullscreen else CARD_ROW_HEIGHT_WINDOWED
        return QSize(max(120, option.rect.width()), height)

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        # A QListWidgetItem is model data, not a QWidget, so selection styling is
        # rendered from the view state here (the same selected-card treatment as Save).
        selected = bool(opt.state & QStyle.State_Selected)
        hovered = bool(opt.state & QStyle.State_MouseOver)
        rect = opt.rect.adjusted(1, 1, -2, -2)
        engine = str(index.data(Qt.UserRole + 1) or "archive")
        title = opt.text
        badge, badge_bg, badge_fg = self._BADGES.get(engine, ("ROM", "#586575", "#F2F5F8"))
        widget = opt.widget
        host = widget.window() if widget is not None else None
        theme_name = str(getattr(host, "current_theme", "TEAL") or "TEAL").upper()
        theme = self._THEMES.get(theme_name, self._THEMES["TEAL"])

        painter.save()
        try:
            painter.setRenderHint(QPainter.Antialiasing, True)
            if selected:
                border_color = self._color(theme["accent"])
            elif hovered:
                border_color = self._color(theme["hover_border"])
            else:
                border_color = self._color(theme["border"])
            painter.setPen(self._pen(border_color, CARD_BORDER_SELECTED if selected else 1))
            if selected:
                fill = self._color(theme["selected"])
            elif hovered:
                fill = self._color(theme["hover"])
            else:
                fill = self._color(theme["card"])
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, CARD_RADIUS, CARD_RADIUS)

            badge_height = min(18, max(15, rect.height() - 6))
            badge_font = self._font(opt.font, CARD_BADGE_TEXT_SIZE_PX, bold=True)
            badge_width = max(44 if badge == "SNES" else 40, self._metrics(badge_font).horizontalAdvance(badge) + 12)
            badge_rect = QRect(
                rect.left() + CARD_PADDING_H,
                rect.top() + (rect.height() - badge_height) // 2,
                badge_width,
                badge_height,
            )
            painter.setPen(Qt.NoPen)
            painter.setBrush(self._color(badge_bg))
            painter.drawRoundedRect(badge_rect, 4, 4)
            painter.setFont(badge_font)
            painter.setPen(self._color(badge_fg))
            painter.drawText(badge_rect, Qt.AlignCenter, badge)

            text_left = badge_rect.right() + CARD_PADDING_H
            text_rect = QRect(text_left, rect.top(), max(0, rect.right() - text_left - CARD_PADDING_H), rect.height())
            font = self._font(opt.font, CARD_TEXT_SIZE_PX, medium=True)
            painter.setFont(font)
            painter.setPen(self._color(theme["selected_text"] if selected else theme["text"]))
            text = self._metrics(font).elidedText(title, Qt.ElideRight, text_rect.width())
            painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, text)
        finally:
            painter.restore()

class LibraryGamesDropList(QListWidget):
    """ROM/folder drop target for the Library's game list.

    Dropping a ROM/archive adds its containing directory as a library root. It
    never copies or moves user files; the scan is queued by MainWindow after
    this native Qt drop handler returns.
    """
    roots_dropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        # Suppress native QToolTip help on the list and viewport. The list is
        # self-explanatory from its toolbar; the old long white drag instruction
        # was intrusive and Qt could also surface model ToolTipRole text here.
        # QEvent.ToolTip is consumed without affecting drag/drop events.
        # QListWidget is a QAbstractScrollArea: external drag events are
        # delivered through its viewport. Set both explicitly per Qt's
        # model/view drag-and-drop guidance, rather than relying on the
        # acceptDrops property propagation timing.
        self.viewport().setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DropOnly)

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            event.accept()
            return True
        return super().event(event)

    def viewportEvent(self, event):
        if event.type() == QEvent.ToolTip:
            event.accept()
            return True
        return super().viewportEvent(event)

    @staticmethod
    def _library_roots(mime_data):
        if mime_data is None or not mime_data.hasUrls():
            return []
        roots = []
        seen = set()
        for url in mime_data.urls():
            if not url.isLocalFile():
                continue
            path = os.path.abspath(url.toLocalFile())
            if os.path.isdir(path):
                root = path
            elif os.path.isfile(path) and path.casefold().endswith(ALL_CONTENT_EXTENSIONS):
                root = os.path.dirname(path)
            else:
                continue
            key = os.path.normcase(root)
            if key not in seen:
                seen.add(key)
                roots.append(root)
        return roots

    def dragEnterEvent(self, event):
        # Do not resolve local paths or stat files on every OLE drag-hover event.
        # Full path/type validation is deferred until the actual drop.
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        roots = self._library_roots(event.mimeData())
        if not roots:
            event.ignore()
            return
        # Emit only; all scanning and model updates occur after Qt's drop event.
        self.roots_dropped.emit(roots)
        event.acceptProposedAction()


class LibraryFoldersDropList(QListWidget):
    """Folder-only drop target for adding ROM roots to the Library."""
    folders_dropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            event.accept()
            return True
        return super().event(event)

    def viewportEvent(self, event):
        if event.type() == QEvent.ToolTip:
            event.accept()
            return True
        return super().viewportEvent(event)

    @staticmethod
    def _local_folders(mime_data):
        if mime_data is None or not mime_data.hasUrls():
            return []
        folders = []
        seen = set()
        for url in mime_data.urls():
            if not url.isLocalFile():
                continue
            path = os.path.abspath(url.toLocalFile())
            if not os.path.isdir(path):
                continue
            key = os.path.normcase(path)
            if key not in seen:
                seen.add(key)
                folders.append(path)
        return folders

    def dragEnterEvent(self, event):
        # Folder/file classification belongs in dropEvent, not during hover.
        # This keeps Explorer OLE drag-enter/move handling independent of disk I/O.
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        folders = self._local_folders(event.mimeData())
        if not folders:
            event.ignore()
            return
        self.folders_dropped.emit(folders)
        event.acceptProposedAction()

def _archive_member_names_for_badge_path(archive_path, resource_dir, should_cancel=None):
    """List archive members off-thread, with a 7-Zip fallback for ZIP/RAR/7Z."""
    if should_cancel is not None and should_cancel():
        return None
    archive_path = os.path.abspath(str(archive_path))
    ext = os.path.splitext(archive_path)[1].casefold()
    resource_dir = os.path.abspath(str(resource_dir or _RESOURCE_DIR))

    def list_with_7zip():
        extractor = os.path.join(resource_dir, "tools", "7z", "7za.exe")
        if not os.path.isfile(extractor):
            return []
        if should_cancel is not None and should_cancel():
            return None
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            command = [extractor, "l", "-slt", "-sccUTF-8"]
            # Do not let renamed archive files select another 7-Zip handler
            # (notably CAB/LZX) during metadata probing.
            handler_by_extension = {".7z": "7z", ".zip": "zip"}
            handler = handler_by_extension.get(ext)
            if handler:
                command.append("-t" + handler)
            command.append(archive_path)
            result = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=10.0,
                creationflags=creationflags,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        if result.returncode != 0:
            return []
        listing = result.stdout.decode("utf-8", errors="replace")
        names = []
        record = {}
        records = []
        for line in listing.splitlines() + [""]:
            if not line.strip():
                if record:
                    records.append(record)
                    record = {}
                continue
            if " = " in line:
                key, value = line.split(" = ", 1)
                record[key.strip()] = value.strip()
        for item in records:
            # Skip archive headers, directories and non-regular entries. Some
            # 7-Zip handlers omit Folder for ordinary files, so a valid Size
            # field is the fallback signal when the attributes are regular.
            if item.get("Type", "").casefold() == "7z":
                continue
            folder = item.get("Folder")
            if folder == "+" or folder not in (None, "", "-"):
                continue
            if any(item.get(field, "").strip() for field in (
                    "Link", "Symbolic Link", "Hard Link", "Copy Link",
                    "Reparse Point", "Alternate Stream")):
                continue

            attributes = item.get("Attributes", "")
            unsafe_attributes = False
            is_directory = False
            for token in attributes.split():
                if token.isalpha() and "D" in token:
                    is_directory = True
                    break
                if len(token) == 10:
                    if token[0] == "d":
                        is_directory = True
                        break
                    if token[0] != "-":
                        unsafe_attributes = True
                        break
                elif "L" in token or "d" in token:
                    unsafe_attributes = True
                    break
            if unsafe_attributes or is_directory:
                continue

            if folder != "-":
                try:
                    if int(item.get("Size", "")) < 0:
                        continue
                except (TypeError, ValueError):
                    continue
            name = item.get("Path")
            if name:
                names.append(name)
                if len(names) >= 4096:
                    break
        return names

    if ext == ".zip":
        try:
            with zipfile.ZipFile(archive_path, "r") as archive:
                names = [info.filename for info in archive.infolist()[:4096] if not info.is_dir()]
            # Empty/corrupt or unusual ZIP index: try the bundled independent reader.
            return names if names else list_with_7zip()
        except (OSError, zipfile.BadZipFile, RuntimeError):
            return list_with_7zip()
    if ext == ".rar":
        try:
            names = list_rar_files(archive_path, base_dir=resource_dir, max_files=4096)
            if names:
                return names
        except Exception:
            # UnRAR can reject some compressed RAR variants; try 7-Zip next.
            pass
        return list_with_7zip()
    if ext == ".7z":
        return list_with_7zip()
    return []

def _scan_archive_badges(entries, resource_dir, cached_badges=None, should_cancel=None, progress_callback=None):
    """Precompute (mtime_ns, size, engine, system) for archives off the UI thread.

    Valid cache entries are reused when archive identity is unchanged. Returns
    ``None`` when cancellation is requested, otherwise ``(cache, failure_count)``.
    """
    cached_badges = cached_badges if isinstance(cached_badges, dict) else {}
    archives = [
        os.path.abspath(str(path)) for path in entries
        if os.path.splitext(str(path))[1].casefold() in ARCHIVE_EXTENSIONS
    ]
    result_cache = {}
    failures = 0
    total = len(archives)
    last_percent = None
    if progress_callback is not None:
        progress_callback(50)
    if total == 0:
        if progress_callback is not None:
            progress_callback(88)
        return result_cache, failures

    for index, path in enumerate(archives, 1):
        if should_cancel is not None and should_cancel():
            return None
        cache_key = os.path.normcase(path)
        try:
            stat = os.stat(path)
            signature = (int(stat.st_mtime_ns), int(stat.st_size))
        except OSError:
            # A file can disappear between os.walk and archive indexing.
            failures += 1
            continue

        cached = cached_badges.get(cache_key)
        # Successful classifications are reusable while the archive is unchanged.
        # Do not permanently memoize the generic ARC fallback: a transient locked
        # file, missing 7-Zip helper, or failed RAR probe must be retried next scan.
        if (cached and len(cached) >= 4 and tuple(cached[:2]) == signature
                and str(cached[2]) in {"genesis", "bsnes", "nestopia", "mgba"}
                and str(cached[3]) != "archive"):
            result_cache[cache_key] = tuple(cached[:4])
        else:
            engine = "archive"
            system = "archive"
            scan_failed = False
            try:
                names = _archive_member_names_for_badge_path(path, resource_dir, should_cancel)
                if names is None:
                    return None
                inferred_engine = engine_for_archive_members(names)
                inferred_system = system_for_archive_members(names)
                if inferred_engine in ("genesis", "bsnes", "nestopia", "mgba"):
                    engine = inferred_engine
                if inferred_system:
                    system = inferred_system

                # Strong archive-name hints are a final fallback only when member
                # inspection failed. A concrete member extension always wins.
                if system == "archive":
                    lower_path = path.casefold().replace("_", " ").replace("-", " ")
                    normalized = re.sub(r"[^a-z0-9]+", " ", lower_path)
                    if (re.search(r"\bgame\s*gear\b", normalized)
                            or re.search(r"\bgamegear\b", normalized)
                            or re.search(r"\bsega\s+gg\b", normalized)
                            or re.search(r"[\[({]\s*gg\s*[\])}]", lower_path)
                            or re.search(r"\bgg\s+(?:rom|game|edition)\b", normalized)):
                        system = "game gear"
                        engine = "genesis"
                    elif engine in ("genesis", "bsnes", "nestopia", "mgba"):
                        system = {
                            "genesis": "mega drive / genesis",
                            "bsnes": "snes / super famicom",
                            "nestopia": "nes / famicom",
                            "mgba": "game boy advance",
                        }[engine]
            except Exception:
                # Bad/corrupt/unavailable archives retain the generic fallback badge.
                scan_failed = True
            if scan_failed or engine == "archive" or system == "archive":
                failures += 1
            result_cache[cache_key] = (*signature, engine, system)

        if progress_callback is not None:
            percent = 50 + int(index * 38 / total)
            if percent != last_percent:
                progress_callback(percent)
                last_percent = percent

    if progress_callback is not None and last_percent != 88:
        progress_callback(88)
    return result_cache, failures

def _scan_library_tree(folders, supported_exts, should_cancel=None):
    """Scan library paths and signature without touching Qt widgets or emulator cores.

    The signature deliberately includes every directory and file name plus directory
    metadata, matching the previous synchronous scanner. Returns ``None`` when
    cancellation is requested so a closing window can stop a long filesystem walk.
    """
    records = []
    entries = []
    seen = set()
    exts = {str(ext).lower() for ext in supported_exts}

    for folder in sorted((str(x) for x in folders), key=str.casefold):
        if should_cancel is not None and should_cancel():
            return None
        folder = os.path.abspath(folder)
        if not os.path.isdir(folder):
            records.append(f"MISSING\0{os.path.normcase(folder)}")
            continue
        for root, dirs, files in os.walk(folder):
            if should_cancel is not None and should_cancel():
                return None
            dirs[:] = sorted((name for name in dirs if name not in {".git", "__pycache__"}), key=str.casefold)
            absolute_root = os.path.abspath(root)
            records.append(f"DIRS\0{absolute_root}\0{chr(0).join(dirs)}")
            for filename in sorted(files, key=str.casefold):
                if should_cancel is not None and should_cancel():
                    return None
                path = os.path.abspath(os.path.join(root, filename))
                records.append(f"FILE\0{path}")
                if os.path.splitext(filename)[1].lower() in exts:
                    key = os.path.normcase(path)
                    if key not in seen:
                        seen.add(key)
                        entries.append(path)
            try:
                stat = os.stat(root)
                records.append(
                    f"STAT\0{os.path.normcase(absolute_root)}\0{stat.st_mtime_ns}\0{stat.st_ctime_ns}"
                )
            except OSError:
                records.append(f"UNAVAILABLE\0{os.path.normcase(absolute_root)}")

    entries.sort(key=lambda path: (os.path.basename(path).casefold(), path.casefold()))
    payload = "\n".join(records).encode("utf-8", errors="surrogatepass")
    return entries, hashlib.sha256(payload).hexdigest()

class LibraryConfigSaveQueue:
    """Coalesce library-index snapshots and write them off the Qt UI thread."""

    def __init__(self):
        self._lock = threading.Lock()
        self._pending = None
        self._thread = None

    def submit(self, path, payload):
        # Copy the outer payload now: later UI mutations must not modify a write
        # already queued by a previous favorite/folder action. The costly JSON
        # serialization, fsync and atomic replace happen on the worker thread.
        snapshot = (str(path), dict(payload))
        with self._lock:
            self._pending = snapshot
            if self._thread is None:
                worker = threading.Thread(
                    target=self._run, name="BlackBoxEmuLibraryConfigWriter", daemon=True
                )
                self._thread = worker
                worker.start()

    def _run(self):
        import json

        while True:
            with self._lock:
                pending = self._pending
                self._pending = None
                if pending is None:
                    # Reset while holding the lock so submit() cannot lose a
                    # snapshot between the empty-queue check and thread exit.
                    self._thread = None
                    return

            path, payload = pending
            tmp = path + ".tmp"
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, ensure_ascii=False, indent=2)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, path)
            except Exception as exc:
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except OSError:
                    pass
                print(f"[Library] Config save warning: {exc}")

    def flush(self):
        """Wait for the latest queued snapshot; used only during shutdown/path migration."""
        while True:
            with self._lock:
                worker = self._thread
                pending = self._pending
            if worker is None:
                if pending is None:
                    return
                # Defensive recovery; submit() normally starts the worker.
                with self._lock:
                    if self._thread is None:
                        worker = threading.Thread(
                            target=self._run, name="BlackBoxEmuLibraryConfigWriter", daemon=True
                        )
                        self._thread = worker
                        worker.start()
                continue
            worker.join()

class LibraryScanThread(QThread):
    """Enumerate files and inspect archive members off the UI thread."""
    scan_completed = pyqtSignal(list, str, object, int)
    scan_failed = pyqtSignal(str)
    progress_changed = pyqtSignal(int)

    def __init__(self, folders, supported_exts, parent=None, resource_dir=None, cached_badges=None):
        super().__init__(parent)
        self._folders = tuple(str(folder) for folder in folders)
        self._supported_exts = tuple(str(ext) for ext in supported_exts)
        self._resource_dir = os.path.abspath(str(resource_dir or _RESOURCE_DIR))
        self._cached_badges = dict(cached_badges) if isinstance(cached_badges, dict) else {}

    def run(self):
        try:
            result = _scan_library_tree(
                self._folders, self._supported_exts, self.isInterruptionRequested
            )
            if result is None:
                self.scan_failed.emit("cancelled")
                return
            entries, signature = result
            badge_result = _scan_archive_badges(
                entries, self._resource_dir, self._cached_badges,
                self.isInterruptionRequested, self.progress_changed.emit,
            )
            if badge_result is None:
                self.scan_failed.emit("cancelled")
                return
            badge_cache, badge_failures = badge_result
            self.scan_completed.emit(entries, signature, badge_cache, int(badge_failures))
        except Exception as exc:
            self.scan_failed.emit(str(exc))

class LibraryGameLoadThread(QThread):
    """Извлечь архив и загрузить игру в рабочем потоке, передавая прогресс сигналами Qt.

    Обычные ROM запускаются без окна прогресса. При работе с архивом сигналы
    передают обновления в поток интерфейса, и только он меняет окно прогресса.
    Перед запуском рабочего потока останавливается таймер кадров, чтобы ядро не
    выполняло шаги одновременно с переходом между ROM и ядром.
    """
    progress_changed = pyqtSignal(int)
    progress_pulse = pyqtSignal()

    def _report_archive_progress(self, percent):
        """Не перегружать очередь событий интерфейса одинаковыми процентами распаковки."""
        try:
            number = max(0, min(99, int(percent)))
        except (TypeError, ValueError, OverflowError):
            return
        if number != getattr(self, "_last_archive_progress", None):
            self._last_archive_progress = number
            self.progress_changed.emit(number)

    def _report_archive_pulse(self):
        """Передать импульс прогресса RAR/7Z, не обращаясь к виджетам из рабочего потока."""
        self.progress_pulse.emit()
    def __init__(
        self, window, source_path, source_kind="library", parent=None, *,
        preferred_archive_member=None, expected_fingerprint=None, prefer_current_match=False,
    ):
        super().__init__(parent)
        self.window_ref = window
        self.bridge = window.bridge
        self.source_path = os.path.abspath(str(source_path))
        self.source_kind = str(source_kind or "library")
        self.preferred_archive_member = preferred_archive_member
        self.expected_fingerprint = str(expected_fingerprint or "")
        self.prefer_current_match = bool(prefer_current_match)
        self.rom_path = self.source_path
        self.success = False
        self.reuse_current = False
        self.rom_loaded = bool(getattr(self.bridge, "rom_loaded", False))
        self.load_status = "idle"
        self.error_kind = ""
        self.error_message = ""

    def run(self):
        window = self.window_ref
        try:
            # A Library save may refer to the currently loaded content through a
            # different path. Validate that identity off the GUI thread before
            # deciding whether the existing core can be reused.
            current_rom = getattr(self.bridge, "current_rom_path", None)
            if (self.prefer_current_match and self.expected_fingerprint and current_rom
                    and os.path.isfile(current_rom) and bool(getattr(self.bridge, "rom_loaded", False))):
                matcher = getattr(self.bridge, "rom_fingerprint_matches", None)
                if callable(matcher):
                    current_matches = bool(matcher(self.expected_fingerprint, current_rom))
                elif hasattr(self.bridge, "get_rom_fingerprint"):
                    current_fingerprint = self.bridge.get_rom_fingerprint(current_rom)
                    current_matches = bool(current_fingerprint and current_fingerprint == self.expected_fingerprint)
                else:
                    current_matches = False
                if current_matches:
                    self.rom_path = os.path.abspath(current_rom)
                    self.success = True
                    self.reuse_current = True
                    self.rom_loaded = bool(getattr(self.bridge, "rom_loaded", False))
                    return

            lower = self.source_path.lower()
            if lower.endswith(('.zip', '.rar', '.7z')):
                self.rom_path = window._extract_archive_impl(
                    self.source_path,
                    preferred_member=self.preferred_archive_member,
                    # Сигналы передают прогресс в поток интерфейса; рабочий поток
                    # не обращается к QWidget. ZIP сообщает реальные проценты по байтам,
                    # а для RAR/7Z индикатор плавно обновляется импульсами.
                    progress_callback=self._report_archive_progress,
                    pulse_callback=self._report_archive_pulse,
                )
                if not self.rom_path:
                    self.error_kind = "archive_no_rom"
                    self.error_message = ""
                    return

            self.rom_path = os.path.abspath(str(self.rom_path))
            if not os.path.isfile(self.rom_path):
                self.error_kind = "missing"
                return

            if self.expected_fingerprint:
                matcher = getattr(self.bridge, "rom_fingerprint_matches", None)
                if callable(matcher):
                    fingerprint_matches = bool(matcher(self.expected_fingerprint, self.rom_path))
                elif hasattr(self.bridge, "get_rom_fingerprint"):
                    source_fingerprint = self.bridge.get_rom_fingerprint(self.rom_path)
                    fingerprint_matches = bool(source_fingerprint and source_fingerprint == self.expected_fingerprint)
                else:
                    fingerprint_matches = False
                if not fingerprint_matches:
                    self.error_kind = "fingerprint_mismatch"
                    window._discard_archive_temp_for_path(self.rom_path)
                    return

            allowed, message = window._system_allows_rom(self.rom_path)
            if not allowed:
                self.error_kind = "system_mismatch"
                self.error_message = str(message or "")
                window._discard_archive_temp_for_path(self.rom_path)
                return

            self.success = bool(self.bridge.load_rom(self.rom_path)) if hasattr(self.bridge, "load_rom") else False
            self.load_status = str(getattr(self.bridge, "last_load_status", "load_failed") or "load_failed")
            # Some early validation failures (for example engine mismatch or
            # missing optional BIOS) leave the previously loaded core intact.
            # Read the bridge's authoritative state rather than equating every
            # false return with an unloaded core.
            self.rom_loaded = bool(getattr(self.bridge, "rom_loaded", False))
            if self.success:
                archive_member = window._get_archive_member_for_path(self.rom_path)
                if hasattr(self.bridge, "set_state_source"):
                    self.bridge.set_state_source(
                        self.source_path, self.source_kind, archive_member=archive_member
                    )
                # The previous core has been unloaded successfully; only now is
                # its former extracted archive safe to delete. Do cleanup here
                # instead of forcing the GUI thread to retry file removals.
                window._adopt_archive_temp_for_path(self.rom_path)
            else:
                window._discard_archive_temp_for_path(self.rom_path)
        except Exception as exc:
            self.error_kind = "exception"
            self.error_message = str(exc)
            self.load_status = str(getattr(self.bridge, "last_load_status", "load_failed") or "load_failed")
            self.rom_loaded = bool(getattr(self.bridge, "rom_loaded", False))
            try:
                window._discard_archive_temp_for_path(self.rom_path)
            except Exception:
                pass
