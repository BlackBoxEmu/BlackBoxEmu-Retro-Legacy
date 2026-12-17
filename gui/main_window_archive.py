"""Обработка архивов и перетаскивания для главного окна BlackBoxEmu.

Модуль отвечает за проверку путей внутри архивов, безопасные ограничения
распаковки, владение и очистку временных файлов, проверку совместимости ROM
с системой и постановку перетаскиваний в очередь. Методы работают с экземпляром
MainWindow через ``self``; состояние и сигналы Qt принадлежат окну.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication

from core_catalog import (
    ALL_CONTENT_EXTENSIONS, ARCHIVE_EXTENSIONS, canonical_engine,
    engine_for_path, engine_supports_path, spec_for,
)
from gui.bridge import BlackBoxBridge
from gui.unrar_backend import extract_rar


_WINDOWS_RESERVED_DEVICE_NAMES = frozenset({
    "con", "prn", "aux", "nul", "conin$", "conout$",
    *(f"com{number}" for number in range(1, 10)),
    *(f"lpt{number}" for number in range(1, 10)),
    "com¹", "com²", "com³", "lpt¹", "lpt²", "lpt³",
})


class MainWindowArchiveMixin:
    """Реализация архивных операций, подключаемая к главному окну."""

    @staticmethod
    def _safe_archive_member_path(name):
        """Нормализовать имя элемента архива и запретить выход за пределы каталога."""
        if not isinstance(name, str):
            return None
        raw = name.replace("\\", "/")
        if not raw or raw.endswith("/"):
            return None
        # Reject absolute POSIX paths, drive-qualified paths and UNC paths.
        if raw.startswith("/") or raw.startswith("//") or re.match(r"^[A-Za-z]:", raw):
            return None
        parts = []
        for part in raw.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                return None
            # The application extracts archives on Windows. Reject names that
            # Win32 treats as device paths, alternate data streams, or aliases
            # with silently trimmed trailing dots/spaces. Checking each path
            # component is important: a harmless-looking parent directory can
            # otherwise redirect or hide a descendant file.
            if (part.endswith((".", " "))
                    or any(ord(char) < 32 for char in part)
                    or any(char in '<>":|?*' for char in part)):
                return None
            device_stem = part.split(".", 1)[0].rstrip(" .").casefold()
            if device_stem in _WINDOWS_RESERVED_DEVICE_NAMES:
                return None
            parts.append(part)
        return os.path.join(*parts) if parts else None

    @staticmethod
    def _is_unsafe_7z_entry(attributes="", link="", symbolic_link="", hard_link="",
                            copy_link="", reparse_point="", alternate_stream=""):
        """Reject non-regular 7-Zip members before the extractor writes them."""
        if any(str(value or "").strip() for value in (
                link, symbolic_link, hard_link, copy_link, reparse_point, alternate_stream)):
            return True

        attribute_tokens = str(attributes or "").split()
        for token in attribute_tokens:
            if len(token) == 10:
                if token[0].lower() not in "-d":
                    return True
            elif "L" in token or "d" in token:
                # In 7-Zip's Windows attribute notation, L is REPARSE_POINT
                # and lowercase d is DEVICE. Uppercase D means directory.
                return True
        return False

    @staticmethod
    def _classify_7z_listing_entry(folder, has_size, attributes="", entry_type=""):
        """Classify a 7-Zip -slt block, including regular files without Folder=."""
        if folder is True:
            return "directory"
        if folder is False:
            return "file"
        if str(entry_type or "").strip().casefold() == "7z" and not has_size:
            return "archive"

        # 7-Zip versions/handlers do not consistently emit Folder for every
        # ordinary member. A normal file still has a Size field. Directories
        # can be identified by their DOS D attribute or POSIX mode prefix.
        for token in str(attributes or "").split():
            # Windows attribute strings can combine flags (for example "AD").
            # POSIX permissions use a ten-character mode whose first letter is
            # the file type, so a lowercase leading "d" denotes a directory.
            if ((token.isalpha() and "D" in token)
                    or (len(token) == 10 and token[0] == "d")):
                return "directory"
        if has_size:
            return "file"
        return "unknown"

    @staticmethod
    def _path_is_within(root, candidate):
        # Archive members must remain inside the trusted extraction root even
        # when a path component is a symlink or Windows junction.
        root = os.path.normcase(os.path.realpath(root))
        candidate = os.path.normcase(os.path.realpath(candidate))
        try:
            return os.path.commonpath([root, candidate]) == root
        except (ValueError, OSError):
            return False

    def _validate_extracted_tree(self, root, max_files=4096, max_bytes=4 * 1024 * 1024 * 1024):
        """Validate a temporary extractor output before the ROM is loaded."""
        root = os.path.abspath(root)
        count = 0
        total = 0
        for current, dirs, names in os.walk(root, followlinks=False):
            current_abs = os.path.abspath(current)
            if not self._path_is_within(root, current_abs):
                return False, "Извлечённый путь выходит за пределы временной папки."
            # os.walk(followlinks=False) still lists symlinked directories in
            # `dirs`, but does not descend into them. Validate them explicitly
            # so a later preferred-member lookup cannot follow an archive link.
            for name in list(dirs):
                path = os.path.abspath(os.path.join(current, name))
                if not self._path_is_within(root, path):
                    return False, "Архив содержит небезопасный путь каталога."
                is_junction = getattr(os.path, "isjunction", None)
                if os.path.islink(path) or (is_junction is not None and is_junction(path)):
                    return False, "Архив содержит символьную ссылку на каталог, которая не поддерживается."
            for name in names:
                path = os.path.abspath(os.path.join(current, name))
                if not self._path_is_within(root, path):
                    return False, "Архив содержит небезопасный путь."
                if os.path.islink(path):
                    return False, "Архив содержит символьную ссылку, которая не поддерживается."
                try:
                    size = os.path.getsize(path)
                except OSError:
                    return False, "Не удалось проверить размер извлечённого файла."
                count += 1
                total += size
                if count > max_files:
                    return False, "Архив содержит слишком много файлов."
                if total > max_bytes:
                    return False, "Распакованный архив превышает допустимый размер."
        return True, ""

    @staticmethod
    def _archive_temp_pid_is_alive(name):
        parts = str(name).split("_")
        if len(parts) < 3 or parts[0] != "bbemu" or parts[1] != "archive":
            return False
        try:
            pid = int(parts[2])
        except (TypeError, ValueError):
            return False
        # Use the same conservative Win32/POSIX liveness check as the bridge's
        # other PID-scoped staging cleanup paths. In particular, access denied
        # must not be treated as proof that the process is dead.
        return BlackBoxBridge._pid_is_alive(pid)

    def _cleanup_stale_archive_temps(self):
        root = os.path.abspath(getattr(self.bridge, "runtime_temp_dir", os.path.join(self.bridge.base_dir, ".bb_runtime")))
        os.makedirs(root, exist_ok=True)
        now = time.time()
        prefix = "bbemu_archive_"
        try:
            for name in os.listdir(root):
                if not name.startswith(prefix):
                    continue
                path = os.path.join(root, name)
                if not os.path.isdir(path):
                    continue
                try:
                    if self._archive_temp_pid_is_alive(name):
                        continue
                    age = now - os.path.getmtime(path)
                    if age > 24 * 60 * 60:
                        shutil.rmtree(path, ignore_errors=True)
                except OSError:
                    pass
        except OSError:
            pass

    def _remember_archive_temp(self, rom_path, temp_dir):
        if rom_path and temp_dir:
            key = os.path.abspath(rom_path)
            self._archive_temp_for_path[key] = temp_dir
            try:
                self._archive_member_for_path[key] = os.path.relpath(key, os.path.abspath(temp_dir)).replace(os.sep, "/")
            except (OSError, ValueError):
                self._archive_member_for_path.pop(key, None)

    def _get_archive_member_for_path(self, rom_path):
        if not rom_path:
            return None
        return self._archive_member_for_path.get(os.path.abspath(rom_path))

    def _discard_archive_temp_for_path(self, rom_path):
        if not rom_path:
            return
        key = os.path.abspath(rom_path)
        temp_dir = self._archive_temp_for_path.pop(key, None)
        self._archive_member_for_path.pop(key, None)
        if temp_dir:
            self._remove_owned_archive_temp_dir(temp_dir)

    def _remove_owned_archive_temp_dir(self, temp_dir):
        """Retry cleanup for a direct child created by this process under .bb_runtime."""
        if not temp_dir:
            return False
        bridge = getattr(self, "bridge", None)
        root = os.path.abspath(getattr(
            bridge, "runtime_temp_dir",
            os.path.join(getattr(bridge, "base_dir", os.getcwd()), ".bb_runtime"),
        ))
        candidate = os.path.abspath(temp_dir)
        expected_prefix = f"bbemu_archive_{os.getpid()}_"
        # Only touch a direct archive-staging child owned by this process. A
        # path from settings, ROM files, WinRAR, or another process is never a
        # cleanup target here.
        if (os.path.dirname(candidate) != root
                or not os.path.basename(candidate).startswith(expected_prefix)
                or candidate == root):
            return False
        is_reparse_or_link = getattr(bridge, "_is_reparse_or_link", None)
        try:
            if os.path.islink(candidate) or (callable(is_reparse_or_link) and is_reparse_or_link(candidate)):
                print("[Archive] Refusing to recursively clean a linked runtime temp path:", candidate)
                return False
        except OSError:
            return False
        retry_remove = getattr(bridge, "_rmtree_retry", None)
        if callable(retry_remove):
            return bool(retry_remove(candidate, attempts=8, delay=0.10))
        last_error = None
        for attempt in range(8):
            try:
                if os.path.isdir(candidate):
                    shutil.rmtree(candidate)
                return not os.path.exists(candidate)
            except OSError as exc:
                last_error = exc
                if attempt < 7:
                    time.sleep(0.10)
        print("[Archive] Owned temporary directory cleanup failed:", candidate, repr(last_error))
        return False

    def _adopt_archive_temp_for_path(self, rom_path):
        path = os.path.abspath(rom_path) if rom_path else None
        if not path:
            return
        new_temp = self._archive_temp_for_path.pop(path, None)
        self._archive_member_for_path.pop(path, None)
        old_temp = self._active_archive_temp_dir
        if old_temp and old_temp != new_temp:
            self._remove_owned_archive_temp_dir(old_temp)
        self._active_archive_temp_dir = new_temp

    def _cleanup_active_archive_temp(self):
        # Called only after the core has been stopped/unloaded.
        for temp_dir in list(self._archive_temp_for_path.values()):
            self._remove_owned_archive_temp_dir(temp_dir)
        self._archive_temp_for_path.clear()
        self._archive_member_for_path.clear()
        if self._active_archive_temp_dir:
            self._remove_owned_archive_temp_dir(self._active_archive_temp_dir)
            self._active_archive_temp_dir = None
        # Also sweep failed/aborted archive extractions that were never added to
        # _archive_temp_for_path. Bridge cleanup deliberately skips the current
        # PID while its core may still be running; this method executes after
        # bridge.close(), so every matching directory is now safe to remove.
        bridge = getattr(self, "bridge", None)
        runtime_root = os.path.abspath(getattr(
            bridge, "runtime_temp_dir",
            os.path.join(getattr(bridge, "base_dir", os.getcwd()), ".bb_runtime"),
        ))
        try:
            for name in os.listdir(runtime_root):
                if not name.startswith(f"bbemu_archive_{os.getpid()}_"):
                    continue
                self._remove_owned_archive_temp_dir(os.path.join(runtime_root, name))
        except OSError:
            pass
        # bridge.close() runs before this method during normal shutdown, while
        # an active archive directory can keep .bb_runtime non-empty. Remove
        # the now-empty project-owned root after the last child is cleaned.
        remove_empty_runtime_root = getattr(bridge, "_remove_empty_runtime_temp_dir", None)
        if callable(remove_empty_runtime_root):
            try:
                remove_empty_runtime_root()
            except (OSError, RuntimeError) as exc:
                print("[Archive] Runtime temp cleanup warning:", repr(exc))

    @staticmethod
    def _finalize_extractor_process(proc_obj, wait_timeout):
        """Stop a child extractor cleanly and reap it after timeout/cancellation."""
        try:
            proc_obj.wait(timeout=wait_timeout)
        except Exception:
            try:
                proc_obj.kill()
            except Exception:
                pass
            try:
                proc_obj.wait(timeout=2)
            except Exception:
                pass
        try:
            proc_obj.communicate(timeout=1)
        except Exception:
            pass

    def _extract_archive_impl(self, archive_path, preferred_member=None, progress_callback=None, pulse_callback=None):
        """Распаковать во временный каталог приложения; обратные вызовы не дают рабочему потоку обращаться к Qt."""
        def report_progress(value):
            if callable(progress_callback):
                progress_callback(int(value))
            else:
                self._set_busy_progress(int(value), determinate=True)

        def pulse():
            if callable(pulse_callback):
                pulse_callback()
            else:
                self._pump_busy_indicator()

        ext = os.path.splitext(archive_path)[1].lower()
        rom_exts = tuple(ext for ext in ALL_CONTENT_EXTENSIONS if ext not in ARCHIVE_EXTENSIONS)
        MAX_ARCHIVE_FILES = 4096
        MAX_ARCHIVE_BYTES = 4 * 1024 * 1024 * 1024
        MAX_7Z_LISTING_BYTES = 32 * 1024 * 1024
        MAX_7Z_DIAGNOSTIC_BYTES = 4 * 1024 * 1024
        runtime_temp_dir = os.path.abspath(getattr(self.bridge, "runtime_temp_dir", os.path.join(self.bridge.base_dir, ".bb_runtime")))
        os.makedirs(runtime_temp_dir, exist_ok=True)
        temp_dir = tempfile.mkdtemp(prefix=f'bbemu_archive_{os.getpid()}_', dir=runtime_temp_dir)

        def fail(reason):
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise ValueError(reason)

        try:
            if ext == '.zip':
                with zipfile.ZipFile(archive_path, 'r') as z:
                    infos = [info for info in z.infolist() if not info.is_dir()]
                    if len(infos) > MAX_ARCHIVE_FILES:
                        return fail("Архив содержит слишком много файлов.")
                    total_uncompressed = 0
                    safe_infos = []
                    seen_archive_members = set()
                    for info in infos:
                        safe_rel = self._safe_archive_member_path(info.filename)
                        if safe_rel is None:
                            return fail(f"Небезопасный путь в ZIP: {info.filename}")
                        member_key = os.path.normcase(safe_rel).replace("\\", "/").casefold()
                        if member_key in seen_archive_members:
                            return fail(f"Дублирующийся путь в ZIP: {info.filename}")
                        seen_archive_members.add(member_key)
                        total_uncompressed += int(info.file_size)
                        if total_uncompressed > MAX_ARCHIVE_BYTES:
                            return fail("Распакованный ZIP превышает допустимый размер.")
                        safe_infos.append((info, safe_rel))

                    candidates = [(info, rel) for info, rel in safe_infos
                                  if os.path.splitext(rel)[1].lower() in rom_exts]
                    if not candidates:
                        shutil.rmtree(temp_dir, ignore_errors=True)
                        return None

                    total_written = 0
                    bytes_since_disk_check = 0
                    disk_check_interval = 8 * 1024 * 1024
                    # ZIP's declared uncompressed total lets the progress UI show a
                    # real percentage based on bytes written, not an indeterminate bar.
                    report_progress(0)
                    for info, rel in safe_infos:
                        out = os.path.abspath(os.path.join(temp_dir, rel))
                        if not self._path_is_within(temp_dir, out):
                            return fail("Архив содержит небезопасный путь.")
                        os.makedirs(os.path.dirname(out), exist_ok=True)
                        try:
                            with z.open(info) as src, open(out, 'wb') as dst:
                                while True:
                                    chunk = src.read(1 << 16)
                                    if not chunk:
                                        break
                                    total_written += len(chunk)
                                    if total_written > MAX_ARCHIVE_BYTES:
                                        return fail("Распакованный ZIP превышает допустимый размер.")
                                    bytes_since_disk_check += len(chunk)
                                    if total_uncompressed > 0:
                                        percent = int((total_written * 95) / total_uncompressed)
                                        report_progress(percent)
                                    elif len(safe_infos) > 0:
                                        # Zero-byte archives cannot provide a byte ratio;
                                        # the task completion still moves the card to 100%.
                                        pulse()
                                    if bytes_since_disk_check >= disk_check_interval:
                                        bytes_since_disk_check = 0
                                        try:
                                            free_bytes = shutil.disk_usage(temp_dir).free
                                        except OSError:
                                            free_bytes = None
                                        if free_bytes is not None and free_bytes < (1 << 20):
                                            return fail("Недостаточно свободного места для безопасной распаковки ZIP.")
                                    dst.write(chunk)
                        except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                            return fail(f"Не удалось распаковать ZIP: {exc}")

                    # Catch low-free-space conditions even when the final chunk
                    # did not cross the periodic ~8 MiB disk-check boundary.
                    try:
                        free_bytes = shutil.disk_usage(temp_dir).free
                    except OSError:
                        free_bytes = None
                    if free_bytes is not None and free_bytes < (1 << 20):
                        return fail("Недостаточно свободного места для безопасной распаковки ZIP.")

                    preferred_rel = None
                    if preferred_member:
                        preferred_rel = self._safe_archive_member_path(preferred_member)
                    preferred_candidate = next((pair for pair in candidates if preferred_rel and pair[1].casefold() == preferred_rel.casefold()), None)
                    if preferred_candidate is not None:
                        chosen_name = preferred_candidate[1]
                        out = os.path.abspath(os.path.join(temp_dir, chosen_name))
                    else:
                        cd_files = [(info, rel) for info, rel in candidates
                                    if os.path.splitext(rel)[1].lower() in ('.cue', '.iso', '.chd', '.m3u')]
                        if cd_files:
                            chosen_name = sorted(
                                cd_files,
                                key=lambda pair: (0 if pair[1].lower().endswith('.cue') else
                                                   1 if pair[1].lower().endswith('.m3u') else 2, pair[1].lower())
                            )[0][1]
                            out = os.path.abspath(os.path.join(temp_dir, chosen_name))
                        else:
                            chosen = sorted(candidates, key=lambda pair: pair[1].lower())[0][1]
                            out = os.path.abspath(os.path.join(temp_dir, chosen))

                    if not self._path_is_within(temp_dir, out):
                        return fail("Архив содержит небезопасный путь.")
                    self._remember_archive_temp(out, temp_dir)
                    return out

            if ext == '.rar':
                extract_rar(archive_path, temp_dir, self._safe_archive_member_path,
                            max_files=MAX_ARCHIVE_FILES, max_bytes=MAX_ARCHIVE_BYTES)

            elif ext == '.7z':
                # Fully autonomous 7Z extraction using the bundled official 7-Zip Extra
                # x64 console runtime. No WinRAR/7-Zip installation is required.
                base_dir = getattr(self.bridge, 'resource_dir', None) or os.path.abspath(
                    os.path.join(os.path.dirname(__file__), os.pardir)
                )
                extractor = os.path.join(base_dir, 'tools', '7z', '7za.exe')
                if not os.path.isfile(extractor):
                    return fail('Встроенный 7Z extractor не найден: 7za.exe')
                # Alternate NTFS streams are not ROM content and must not be
                # materialized during extraction.
                cmd = [extractor, 'x', '-y', '-t7z', '-sns-', archive_path, '-o' + temp_dir]
                creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
                # Preflight the uncompressed archive size before allowing 7-Zip
                # to write anything. The final tree-size check below remains the
                # authoritative post-extraction guard.
                # Listing can take a while for damaged, remote, or very large
                # archives. Avoid blocking the GUI in subprocess.run(): capture
                # both streams to files (never leave a child blocked on a full pipe)
                # and pump the existing busy dialog while the child is running.
                with tempfile.TemporaryFile(mode="w+b", dir=runtime_temp_dir) as listing_capture, \
                        tempfile.TemporaryFile(mode="w+b", dir=runtime_temp_dir) as listing_errors:
                    list_proc = subprocess.Popen(
                        [extractor, 'l', '-slt', '-sccUTF-8', '-t7z', '-sns', archive_path],
                        stdout=listing_capture,
                        stderr=listing_errors,
                        creationflags=creationflags,
                    )
                    def listing_output_exceeds_limit():
                        try:
                            listing_size = os.fstat(listing_capture.fileno()).st_size
                            error_size = os.fstat(listing_errors.fileno()).st_size
                        except OSError:
                            return True
                        return (listing_size > MAX_7Z_LISTING_BYTES
                                or error_size > MAX_7Z_DIAGNOSTIC_BYTES)

                    listing_started = time.monotonic()
                    while list_proc.poll() is None:
                        if time.monotonic() - listing_started > 120:
                            try:
                                list_proc.kill()
                            except OSError:
                                pass
                            self._finalize_extractor_process(list_proc, 2)
                            return fail('Проверка содержимого 7Z превысила допустимое время.')
                        if listing_output_exceeds_limit():
                            try:
                                list_proc.kill()
                            except OSError:
                                pass
                            self._finalize_extractor_process(list_proc, 2)
                            return fail('Список элементов 7Z превышает допустимый размер.')
                        time.sleep(0.05)
                        pulse()
                    if listing_output_exceeds_limit():
                        return fail('Список элементов 7Z превышает допустимый размер.')
                    listing_capture.seek(0)
                    listing_errors.seek(0)
                    listing_bytes = listing_capture.read()
                    listing_error_bytes = listing_errors.read()
                    list_return_code = list_proc.returncode
                if list_return_code != 0:
                    out = listing_bytes.decode('utf-8', errors='replace').strip()
                    err = listing_error_bytes.decode('utf-8', errors='replace').strip()
                    return fail(err or out or 'Не удалось проверить содержимое 7Z перед распаковкой.')
                listing = listing_bytes.decode('utf-8', errors='replace')
                entry_count = 0
                listed_bytes = 0
                seen_7z_members = set()
                current_path = None
                current_size = 0
                current_has_size = False
                current_folder = None
                current_type = None
                current_attributes = ""
                current_link = ""
                current_symbolic_link = ""
                current_hard_link = ""
                current_copy_link = ""
                current_reparse_point = ""
                current_alternate_stream = ""

                def flush_7z_listing_entry():
                    nonlocal entry_count, listed_bytes, current_path, current_size, current_has_size, current_folder, current_type
                    nonlocal current_attributes, current_link, current_symbolic_link, current_hard_link
                    nonlocal current_copy_link, current_reparse_point, current_alternate_stream
                    if current_path is None:
                        return None
                    entry_kind = self._classify_7z_listing_entry(
                        current_folder, current_has_size, current_attributes, current_type
                    )
                    if entry_kind != "archive":
                        if self._is_unsafe_7z_entry(
                                current_attributes, current_link, current_symbolic_link, current_hard_link,
                                current_copy_link, current_reparse_point, current_alternate_stream):
                            return fail(f'Ссылки, reparse points и alternate streams в 7Z не поддерживаются: {current_path}')
                        if entry_kind == "unknown":
                            return fail(f'Не удалось определить тип элемента 7Z: {current_path}')

                        is_directory = entry_kind == "directory"
                        member_path = current_path.rstrip('/\\') if is_directory else current_path
                        safe_rel = self._safe_archive_member_path(member_path)
                        if safe_rel is None:
                            return fail(f'Небезопасный путь в 7Z: {current_path}')
                        member_key = os.path.normcase(safe_rel).replace('\\', '/').casefold()
                        if member_key in seen_7z_members:
                            return fail(f'Дублирующийся путь в 7Z: {current_path}')
                        seen_7z_members.add(member_key)
                        if entry_kind == "file":
                            entry_count += 1
                            listed_bytes += max(0, current_size)
                            if entry_count > MAX_ARCHIVE_FILES:
                                return fail('Архив содержит слишком много файлов.')
                            if listed_bytes > MAX_ARCHIVE_BYTES:
                                return fail('Распакованный 7Z превышает допустимый размер.')
                    current_path = None
                    current_size = 0
                    current_has_size = False
                    current_folder = None
                    current_type = None
                    current_attributes = ""
                    current_link = ""
                    current_symbolic_link = ""
                    current_hard_link = ""
                    current_copy_link = ""
                    current_reparse_point = ""
                    current_alternate_stream = ""
                    return None

                for line in listing.splitlines():
                    if line.startswith('Path = '):
                        flush_7z_listing_entry()
                        current_path = line[7:]
                        current_size = 0
                        current_has_size = False
                        current_folder = None
                        current_type = None
                        current_attributes = ""
                        current_link = ""
                        current_symbolic_link = ""
                        current_hard_link = ""
                        current_copy_link = ""
                        current_reparse_point = ""
                        current_alternate_stream = ""
                    elif line.startswith('Size = '):
                        try:
                            current_size = int(line[7:].strip())
                            if current_size < 0:
                                raise ValueError("negative size")
                            current_has_size = True
                        except ValueError:
                            return fail(f'Некорректный размер элемента 7Z: {current_path}')
                    elif line.startswith('Folder = '):
                        folder_value = line[9:].strip()
                        if folder_value in {"+", "-"}:
                            current_folder = folder_value == "+"
                        else:
                            return fail(f'Некорректный признак каталога 7Z: {current_path}')
                    elif line.startswith('Type = '):
                        current_type = line[7:].strip().casefold()
                    elif line.startswith('Attributes = '):
                        current_attributes = line[13:].strip()
                    elif line.startswith('Link = '):
                        current_link = line[7:].strip()
                    elif line.startswith('Symbolic Link = '):
                        current_symbolic_link = line[16:].strip()
                    elif line.startswith('Hard Link = '):
                        current_hard_link = line[12:].strip()
                    elif line.startswith('Copy Link = '):
                        current_copy_link = line[12:].strip()
                    elif line.startswith('Reparse Point = '):
                        current_reparse_point = line[16:].strip()
                    elif line.startswith('Alternate Stream = '):
                        current_alternate_stream = line[19:].strip()
                    elif not line.strip():
                        flush_7z_listing_entry()
                flush_7z_listing_entry()

                # Keep stderr diagnostics without using an unread OS pipe.
                # With stderr=PIPE, 7za can block once the pipe buffer fills while
                # this UI loop is waiting in poll(); a temporary file removes that
                # back-pressure and still lets us report extraction errors. Keep
                # this transient capture inside the project-private runtime folder,
                # consistent with the app's staging policy.
                stderr_root = os.path.abspath(getattr(
                    self.bridge, "runtime_temp_dir",
                    os.path.join(self.bridge.base_dir, ".bb_runtime"),
                ))
                os.makedirs(stderr_root, exist_ok=True)
                with tempfile.TemporaryFile(mode="w+b", dir=stderr_root) as stderr_capture:
                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.DEVNULL,
                        stderr=stderr_capture,
                        creationflags=creationflags,
                    )
                    started = time.monotonic()
                    next_disk_check = started
                    while proc.poll() is None:
                        now = time.monotonic()
                        if now - started > 1800:
                            proc.kill()
                            self._finalize_extractor_process(proc, 5)
                            return fail('Встроенный 7Z extractor превысил допустимое время распаковки.')
                        if now >= next_disk_check:
                            next_disk_check = now + 0.5
                            try:
                                free_bytes = shutil.disk_usage(temp_dir).free
                            except OSError:
                                free_bytes = None
                            if free_bytes is not None and free_bytes < (1 << 20):
                                proc.terminate()
                                self._finalize_extractor_process(proc, 2)
                                return fail('Недостаточно свободного места для безопасной распаковки 7Z.')
                        time.sleep(0.10)
                        pulse()
                    stderr_capture.seek(0)
                    stderr_data = stderr_capture.read()
                    if proc.returncode != 0:
                        err = stderr_data.decode('utf-8', errors='replace').strip() if stderr_data else ''
                        return fail(err or 'Встроенный 7Z extractor не смог распаковать архив.')

            else:
                shutil.rmtree(temp_dir, ignore_errors=True)
                return None

            ok, reason = self._validate_extracted_tree(
                temp_dir, max_files=MAX_ARCHIVE_FILES, max_bytes=MAX_ARCHIVE_BYTES
            )
            if not ok:
                return fail(reason)

            files = []
            for root, _, names in os.walk(temp_dir, followlinks=False):
                for name in names:
                    path = os.path.abspath(os.path.join(root, name))
                    if os.path.splitext(name)[1].lower() in rom_exts:
                        files.append(path)
            if not files:
                shutil.rmtree(temp_dir, ignore_errors=True)
                return None

            preferred_path = None
            if preferred_member:
                preferred_rel = self._safe_archive_member_path(preferred_member)
                if preferred_rel:
                    candidate_path = os.path.abspath(os.path.join(temp_dir, preferred_rel))
                    if self._path_is_within(temp_dir, candidate_path) and os.path.isfile(candidate_path):
                        preferred_path = candidate_path
            if preferred_path is not None:
                chosen = preferred_path
            else:
                cd_files = [p for p in files if os.path.splitext(p)[1].lower() in ('.cue', '.iso', '.chd', '.m3u')]
                if cd_files:
                    chosen = sorted(
                        cd_files,
                        key=lambda p: (0 if p.lower().endswith('.cue') else
                                       1 if p.lower().endswith('.m3u') else 2, p.lower())
                    )[0]
                else:
                    chosen = sorted(files, key=lambda x: x.lower())[0]

            chosen = os.path.abspath(chosen)
            if not self._path_is_within(temp_dir, chosen):
                return fail('Извлечённый путь выходит за пределы временного каталога.')
            self._remember_archive_temp(chosen, temp_dir)
            return chosen
        except Exception:
            # Never leave failed/aborted extraction trees behind.
            if os.path.abspath(temp_dir) not in {
                os.path.abspath(p) for p in self._archive_temp_for_path.values()
            }:
                shutil.rmtree(temp_dir, ignore_errors=True)
            raise

    def _system_allows_rom(self, rom_path):
        """Validate a selected console against the shared core/system catalog."""
        try:
            selected = self.bridge.get_selected_system()
        except Exception:
            selected = "auto"
        selected_key = str(selected or "auto").strip().lower()
        ext = os.path.splitext(rom_path)[1].lower()
        if selected_key == "auto":
            auto_engine = engine_for_path(rom_path, selected_key, getattr(self.bridge, "_selected_engine", "auto"))
            if auto_engine == "unsupported":
                return False, (
                    "Формат ROM не поддерживается входящими локальными ядрами." if self.current_lang == "RU"
                    else "This ROM format is not supported by the bundled local cores."
                )
            engine = canonical_engine(getattr(self.bridge, "_selected_engine", "auto"))
            if engine != "auto" and not engine_supports_path(engine, rom_path):
                label = {"genesis": "Genesis Plus GX", "bsnes": "bsnes", "nestopia": "Nestopia", "mgba": "mGBA"}.get(engine, engine)
                return False, (
                    f"Выбранный движок {label} не поддерживает расширение {ext or 'ROM'}."
                    if self.current_lang == "RU" else
                    f"Selected engine {label} does not support extension {ext or 'ROM'}."
                )
            return True, ""
        spec = spec_for(selected_key)
        if ext not in set(spec.extensions):
            return self._system_mismatch_message(
                selected,
                spec.en,
                f"Extension {ext or 'ROM'} is not supported by the selected system." if self.current_lang != "RU" else
                f"Расширение {ext or 'ROM'} не соответствует выбранной системе."
            )
        return True, ""

    def _system_mismatch_message(self, selected, required_system, detail):
        if self.current_lang == "RU":
            return False, (
                f"Выбранная система не подходит для этой игры. "
                f"Нужно: {required_system}. Выбрано: {selected}. {detail}"
            )
        return False, (
            f"The selected system is not compatible with this game. "
            f"Required: {required_system}. Selected: {selected}. {detail}"
        )

    def _queue_dropped_paths(self, paths):
        if getattr(self, "_closing", False):
            return
        clean = []
        seen = set()
        for path in paths or []:
            if not path:
                continue
            key = os.path.normcase(os.path.abspath(path))
            if key in seen:
                continue
            seen.add(key)
            clean.append(path)
        if not clean:
            return

        # Do not keep duplicate drops queued while an identical item is
        # already waiting. This avoids an accidental Explorer double-drop
        # from starting the same extraction twice.
        queued_keys = set()
        for batch in getattr(self, "_drop_queue", []):
            for queued in batch:
                queued_keys.add(os.path.normcase(os.path.abspath(queued)))
        clean = [p for p in clean if os.path.normcase(os.path.abspath(p)) not in queued_keys]
        if not clean:
            return

        self._drop_queue.append(clean)
        self._process_next_drop()

    def _process_next_drop(self):
        if getattr(self, "_closing", False) or self._drop_processing:
            return
        if not self._drop_queue:
            return
        # A previous batch can finish its drop handler long before its worker
        # finishes loading the game. Keep the next batch queued instead of
        # popping and losing it while _start_library_game_load() is busy.
        # A direct call (for example, another Explorer drop) must not duplicate
        # a retry that is already waiting in the Qt event queue.
        state_busy_fn = getattr(self, "_state_operation_busy", None)
        state_busy = bool(state_busy_fn()) if callable(state_busy_fn) else bool(getattr(self, "_state_operation_pending", False))
        if getattr(self, "_game_load_busy", False) or state_busy:
            if not getattr(self, "_drop_retry_scheduled", False):
                self._drop_retry_scheduled = True
                QTimer.singleShot(100, self._on_drop_retry_timeout)
            return
        self._drop_processing = True
        paths = self._drop_queue.pop(0)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._handle_dropped_paths(paths)
        except Exception as exc:
            print("[DragDrop] processing error:", repr(exc))
            self.set_status("error", ("Ошибка обработки перетаскивания: " if self.current_lang == "RU"
                                else "Drag-and-drop processing error: ") + str(exc), 8000)
        finally:
            QApplication.restoreOverrideCursor()
            self._drop_processing = False
            if self._drop_queue and not getattr(self, "_closing", False):
                # Yield to the Qt/Windows event loop before processing the
                # next drop. This is important for Explorer's OLE drag state.
                QTimer.singleShot(0, self._process_next_drop)

    def _on_drop_retry_timeout(self):
        # Clear only when the scheduled timer actually fires. _process_next_drop
        # can also be called directly while this timer is pending.
        self._drop_retry_scheduled = False
        self._process_next_drop()

    def dropEvent(self, event):
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        if not urls:
            event.ignore()
            return
        paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if not paths:
            event.ignore()
            return

        # CRITICAL: accept the OLE drop and return from Qt's dropEvent BEFORE
        # doing any filesystem work, 7-Zip work, or ROM/core loading.
        # Previously _handle_dropped_paths() ran synchronously here and could
        # keep Windows Explorer's drag session open long enough to break
        # subsequent desktop/system drag-and-drop after repeated drops.
        event.acceptProposedAction()
        QTimer.singleShot(100, lambda p=paths: self._queue_dropped_paths(p))
