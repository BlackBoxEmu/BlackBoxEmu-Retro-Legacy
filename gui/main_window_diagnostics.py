# -*- coding: utf-8 -*-
"""System information, legal notices and licensing dialogs for MainWindow.

The methods are kept as a mixin so MainWindow remains the public window class.
"""
from __future__ import annotations

from pathlib import Path
import ctypes
import os
import platform
import re
import subprocess
import sys

from PyQt5.QtWidgets import (
    QApplication, QOpenGLWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QDialog, QTextBrowser, QTextEdit,
)
from PyQt5.QtCore import Qt, qVersion
from PyQt5.QtGui import QTextOption
from core_catalog import canonical_system, spec_for, system_for_path
from gui.dialog_drag import enable_dialog_drag



class MainWindowDiagnosticsMixin:
    """System information, legal notices and licensing dialogs for MainWindow."""

    def _refresh_status_context(self):
        """Update persistent ROM/core/region context and compact status badges."""
        bar = getattr(self, "status_bar", None)
        if bar is None:
            return
        ru = str(getattr(self, "current_lang", "RU")).upper() == "RU"
        bridge = getattr(self, "bridge", None)
        loaded = bool(bridge is not None and getattr(bridge, "rom_loaded", False))
        rom_path = getattr(bridge, "current_rom_path", None) if loaded else None
        engine = getattr(bridge, "_active_engine", None) if loaded else None
        core_names = {"genesis": "Genesis Plus GX", "bsnes": "bsnes", "nestopia": "Nestopia", "mgba": "mGBA"}
        core = core_names.get(str(engine), "") if loaded else ""

        # The persistent status strip is technical context only. The game title
        # belongs exclusively to the short-lived "Loaded game: …" notification.
        system = ""
        if loaded:
            system_key = system_for_path(str(rom_path or ""))
            if not system_key:
                # Prefer an explicit console profile if path-based detection is
                # unavailable; never show the generic Auto selector as a system.
                selected_getter = getattr(bridge, "get_selected_system", None)
                try:
                    selected_key = canonical_system(selected_getter()) if callable(selected_getter) else "auto"
                except Exception:
                    selected_key = "auto"
                if selected_key and selected_key != "auto":
                    system_key = selected_key
            if system_key and system_key != "auto":
                try:
                    system_spec = spec_for(system_key)
                    system = system_spec.ru if ru else system_spec.en
                except (KeyError, TypeError, ValueError):
                    system = ""

        data = getattr(getattr(self, "settings_panel", None), "data", {}) or {}
        region_token = str(data.get("system_region", "auto") or "auto").strip().casefold()
        region_names = {
            "auto": "Авто" if ru else "Auto", "ntsc": "NTSC", "ntsc-u": "NTSC-U",
            "ntsc_u": "NTSC-U", "ntsc-j": "NTSC-J", "ntsc_j": "NTSC-J",
            "pal": "PAL", "dendy": "Dendy",
        }
        region = region_names.get(region_token, region_token.upper() if region_token else ("Авто" if ru else "Auto")) if loaded else ""
        bar.update_context(core, region, system)
        panel = getattr(self, "settings_panel", None)
        found = getattr(panel, "bios_scan_result", None) if panel is not None else None
        if isinstance(found, dict):
            # The status-bar BIOS indicator covers only the two firmware
            # families used by supported CD/FDS paths. SMS, Game Gear and
            # SG-1000 firmware must not affect its state or tooltip.
            families = ("sega_cd", "nes_fds")
            family_labels = {
                "sega_cd": "Sega CD",
                "nes_fds": "Famicom Disk System",
            }
            present_families = [name for name in families if bool(found.get(name))]
            bios_state = len(present_families) == len(families)
            # Keep the badge tooltip short: named BIOS families and their counts,
            # without a paragraph explaining the color semantics.
            bios_details = "BIOS: " + ", ".join(
                f"{family_labels[name]}={len(found.get(name, []))}" for name in families
            )
        else:
            bios_state = None
            bios_details = "BIOS scan has not completed" if not ru else "Проверка BIOS не выполнена"
        screen = getattr(self, "screen_label", None)
        shader_error = str(getattr(screen, "_shader_error", "") or "") if screen is not None else ""
        shader_active = bool(screen is not None and getattr(screen, "shader_path", "__NONE__") != "__NONE__" and not shader_error)
        vsync_active = bool(screen is not None and getattr(screen, "vsync", False))
        vsync_apply_ok = bool(screen is not None and getattr(screen, "_last_vsync_apply_ok", False))
        vsync_apply_attempted = bool(screen is not None and getattr(screen, "_vsync_apply_attempted", False))
        vsync_effective = getattr(screen, "_vsync_effective", None) if screen is not None else None
        vsync_matches_request = (
            None if vsync_effective is None else bool(vsync_effective) == vsync_active
        )
        details = {
            "bios": bios_details,
            "shader": (("Ошибка шейдера: " if ru else "Shader error: ") + shader_error) if shader_error else (("Шейдер включён" if ru else "Shader enabled") if shader_active else ("Шейдер выключен" if ru else "Shader disabled")),
            "vsync": (
                ("VSync включён" if ru else "VSync enabled") if vsync_matches_request is True and vsync_active else
                ("VSync выключен" if ru else "VSync disabled") if vsync_matches_request is True and not vsync_active else
                ("Состояние WGL не совпадает с настройкой VSync" if ru else "WGL VSync state differs from setting") if vsync_matches_request is False else
                ("VSync включён в настройках; ожидается создание OpenGL-контекста" if ru else "VSync enabled in settings; waiting for OpenGL context") if not vsync_apply_attempted else
                ("Запрос VSync применён, но состояние WGL недоступно для чтения" if ru else "VSync request applied; WGL state readback unavailable") if vsync_apply_ok else
                ("Не удалось применить VSync к WGL-контексту" if ru else "Failed to apply VSync to the WGL context")
            ),
        }
        shader_badge_state = "error" if shader_error else shader_active
        if vsync_matches_request is True:
            vsync_badge_state = bool(vsync_effective)
        elif vsync_matches_request is False:
            vsync_badge_state = "warn"
        elif not vsync_apply_attempted or vsync_apply_ok:
            # Pending initialization and a successful setter without a driver
            # readback must not paint an enabled user request as an error.
            vsync_badge_state = bool(vsync_active)
        else:
            vsync_badge_state = "warn"
        # The badge reports configured audio state and the native software queue
        # estimate only; it does not claim end-to-end hardware latency.
        audio_enabled = bool(data.get("sound", True))
        selected_device = str(data.get("audio_output_device", "") or "").strip()
        device_label = selected_device or ("системное устройство по умолчанию" if ru else "system default output")
        audio_rate = int(getattr(bridge, "_audio_rate", 0) or 0) if bridge is not None else 0
        audio_queue_ms = None
        if loaded and audio_enabled and bridge is not None:
            queue_reader = getattr(bridge, "get_audio_queue_frames", None)
            if callable(queue_reader) and audio_rate > 0:
                try:
                    queued_frames = max(0, int(queue_reader()))
                    audio_queue_ms = queued_frames * 1000.0 / audio_rate
                except Exception:
                    audio_queue_ms = None
        audio_detail_parts = [
            (("Звук включён" if ru else "Audio enabled") if audio_enabled else
             ("Звук выключен настройками" if ru else "Audio disabled in settings")),
            (("Выход: " if ru else "Output: ") + device_label),
        ]
        if audio_queue_ms is not None:
            audio_detail_parts.append((f"Очередь: ~{audio_queue_ms:.0f} мс (без задержки ОС/устройства)" if ru else
                                       f"Queue: ~{audio_queue_ms:.0f} ms (excludes OS/device latency)"))
        audio_errors = None
        for method_name in ("get_audio_underrun_count", "get_audio_xrun_count", "get_audio_buffer_error_count"):
            reader = getattr(bridge, method_name, None) if bridge is not None else None
            if callable(reader):
                try:
                    audio_errors = max(0, int(reader()))
                    break
                except Exception:
                    continue
        if audio_errors is not None:
            audio_detail_parts.append((f"Сбои буфера: {audio_errors}" if ru else f"Buffer errors: {audio_errors}"))
        else:
            audio_detail_parts.append(("Счётчик сбоев не предоставляется аудиобэкендом" if ru else
                                       "Backend does not expose a buffer-error counter"))
        controller_handles = getattr(self, "controllers", {}) or {}
        if not isinstance(controller_handles, dict):
            controller_handles = {}

        def controller_status(slot, player):
            controller = controller_handles.get(slot)
            if controller is None:
                return False, (f"Геймпад игрока {player}: не подключён" if ru else
                               f"Player {player} controller: not connected")
            try:
                name = str(self._controller_display_name(controller) or "").strip()
            except Exception:
                name = ""
            detail = (f"Геймпад игрока {player}: {name}" if ru else
                      f"Player {player} controller: {name}") if name else (
                      f"Геймпад игрока {player} подключён" if ru else
                      f"Player {player} controller connected")
            return True, detail

        controller_1_state, controller_1_detail = controller_status(0, 1)
        controller_2_state, controller_2_detail = controller_status(1, 2)
        details.update({
            "audio": " · ".join(audio_detail_parts),
            "controller": controller_1_detail,
            "controller_2": controller_2_detail,
        })
        bar.set_controller_indicators_enabled(
            bool(getattr(self, "controller_status_visible", data.get("show_controller_status", True)))
        )
        bar.update_badges(
            bios_state, shader_badge_state, vsync_badge_state, details,
            audio_state=audio_enabled, controller_state=controller_1_state,
            controller_2_state=controller_2_state,
        )


    def _read_legal_text(self):
        parts = []
        base = Path(self.bridge.base_dir)
        licenses_dir = base / "LICENSES"
        if licenses_dir.is_dir():
            # Expose the complete bundled notice/license set in a deliberate legal
            # order: BlackBoxEmu first, then emulator cores, then runtime/utility
            # dependencies, then remaining notices. Alphabetical ordering put
            # "7ZIP_EXTRA_LICENSE.txt" first simply because 7 sorts before B;
            # that was technically deterministic but misleading to the user.
            legal_files = list(licenses_dir.glob("*.txt"))
            preferred = [
                "BLACKBOXEMU_SOURCE_LICENSE.txt",
                "BLACKBOXEMU_COPYRIGHT_NOTICE.txt",
                "GPL-3.0.txt",
                "GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt",
                "BSNES_UPSTREAM_LICENSE.txt",
                "GPL-2.0.txt",
                "LIBRETRO_API_MIT_LICENSE.txt",
                "SDL2_ZLIB_LICENSE.txt",
                "7ZIP_EXTRA_LICENSE.txt",
                "7ZIP_EXTRA_SOURCE_OFFER.txt",
                "7ZIP_EXTRA_HISTORY.txt",
                "UNRAR_LICENSE.txt",
                "SHADERS_XBRZ_NOTICE.txt",
                "MIT_HYLLIAN_XBR.txt",
                "SAMEBOY_EXPAT_LICENSE.txt",
                "LGPL-2.1.txt",
                "LGPL-3.0.txt",
                "CC0-1.0.txt",
                "PYQT5_LICENSE_NOTICE.txt",
                "QT_LICENSE_NOTICE.txt",
                "PYINSTALLER_LICENSE_NOTICE.txt",
                "PSF-2.0.txt",
                "APACHE-2.0.txt",
                "SEGA_TRADEMARK_NOTICE.txt",
                "LEGAL_README_RU.txt",
                "THIRD_PARTY_NOTICES.txt",
            ]
            by_name = {p.name: p for p in legal_files}
            ordered_names = [name for name in preferred if name in by_name]
            ordered_names.extend(sorted((name for name in by_name if name not in set(preferred)), key=str.casefold))
            for file_name in ordered_names:
                file_path = by_name[file_name]
                try:
                    parts.append(f"\n===== {file_path.name} =====\n\n{file_path.read_text(encoding='utf-8')}")
                except (OSError, UnicodeError) as exc:
                    parts.append(f"\n===== {file_path.name} =====\n\n[Не удалось прочитать файл: {exc}]")
        if not parts:
            parts.append("Папка LICENSES не найдена. Юридические материалы доступны только в исходном дистрибутиве.")
        return "\n".join(parts)


    @staticmethod
    def _physical_memory_total_bytes():
        """Return installed RAM bytes using built-in OS APIs only, or None."""
        try:
            if os.name == "nt":
                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]
                status = MEMORYSTATUSEX()
                status.dwLength = ctypes.sizeof(status)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                    return int(status.ullTotalPhys)
            if sys.platform.startswith("linux"):
                with open("/proc/meminfo", "r", encoding="ascii", errors="replace") as stream:
                    for line in stream:
                        if line.startswith("MemTotal:"):
                            return int(line.split()[1]) * 1024
            if hasattr(os, "sysconf"):
                pages = int(os.sysconf("SC_PHYS_PAGES"))
                page_size = int(os.sysconf("SC_PAGE_SIZE"))
                if pages > 0 and page_size > 0:
                    return pages * page_size
        except (OSError, ValueError, TypeError, AttributeError, OverflowError):
            pass
        return None


    @staticmethod
    def _system_cpu_model():
        """Return the CPU model name reported by the operating system, or None.

        Windows' ProcessorNameString registry value is the same friendly model
        string displayed by system tools. Unix-like systems use their native
        cpuinfo/sysctl source. The method deliberately never guesses a model
        from core counts or substitutes a different machine's model.
        """
        def clean_model(value):
            if not isinstance(value, str):
                return None
            value = re.sub(r"\s+", " ", value.replace("\x00", " ")).strip()
            if not value or value.isdigit() or value.casefold() in {
                "unknown", "none", "not specified", "to be filled by o.e.m."
            }:
                return None
            return value

        if os.name == "nt":
            try:
                import winreg
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                    0,
                    winreg.KEY_READ,
                ) as key:
                    value, _value_type = winreg.QueryValueEx(key, "ProcessorNameString")
                return clean_model(value)
            except (ImportError, OSError, AttributeError, TypeError, ValueError):
                return None

        if sys.platform.startswith("linux"):
            try:
                with open("/proc/cpuinfo", "r", encoding="utf-8", errors="replace") as stream:
                    records = {}
                    for line in stream:
                        key, separator, value = line.partition(":")
                        if not separator:
                            continue
                        key = key.strip().casefold()
                        if key in {"model name", "hardware", "model", "processor"} and key not in records:
                            candidate = clean_model(value)
                            if candidate:
                                records[key] = candidate
                    for key in ("model name", "hardware", "model", "processor"):
                        if records.get(key):
                            return records[key]
            except (OSError, UnicodeError, ValueError, TypeError):
                pass
            return None

        if sys.platform == "darwin":
            try:
                result = subprocess.run(
                    ["sysctl", "-n", "machdep.cpu.brand_string"],
                    capture_output=True, text=True, check=True, timeout=2,
                )
                return clean_model(result.stdout)
            except (OSError, subprocess.SubprocessError, ValueError, TypeError):
                return None

        # Last-resort platform-specific string, only when it looks like a model
        # name and not an architecture or a numeric processor index.
        try:
            candidate = clean_model(platform.processor())
            if candidate and not re.fullmatch(r"(?i)(x86_64|amd64|aarch64|arm64|i[3-6]86)", candidate):
                return candidate
        except (AttributeError, TypeError, ValueError):
            pass
        return None


    @staticmethod
    def _system_cpu_topology_counts():
        """Return (physical_core_count, logical_thread_count) from native OS data.

        Physical cores are never guessed from logical CPU count. On Windows we
        use GetLogicalProcessorInformationEx(RelationProcessorCore), which is
        supported by the application's Windows 10 target. On Linux we read the
        kernel's per-CPU topology; on macOS we query sysctl. If physical topology
        cannot be determined, return None for that field instead of inventing it.
        """
        logical_count = os.cpu_count()
        physical_count = None

        if os.name == "nt":
            try:
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                query = kernel32.GetLogicalProcessorInformationEx
                query.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
                query.restype = ctypes.c_int
                required = ctypes.c_ulong(0)
                # RelationProcessorCore == 0: request native physical-core topology.
                query(0, None, ctypes.byref(required))
                if required.value:
                    buffer = ctypes.create_string_buffer(required.value)
                    if query(0, buffer, ctypes.byref(required)):
                        offset = 0
                        count = 0
                        raw = buffer.raw
                        total = min(int(required.value), len(raw))
                        while offset + 8 <= total:
                            relationship = int.from_bytes(raw[offset:offset + 4], sys.byteorder)
                            record_size = int.from_bytes(raw[offset + 4:offset + 8], sys.byteorder)
                            if record_size < 8 or offset + record_size > total:
                                break
                            if relationship == 0:
                                count += 1
                            offset += record_size
                        if count > 0:
                            physical_count = count
            except (AttributeError, OSError, TypeError, ValueError, OverflowError, ctypes.ArgumentError):
                physical_count = None

        elif sys.platform.startswith("linux"):
            try:
                topology_root = Path("/sys/devices/system/cpu")
                core_ids = set()
                for cpu_dir in topology_root.glob("cpu[0-9]*"):
                    if not re.fullmatch(r"cpu\d+", cpu_dir.name):
                        continue
                    try:
                        online_file = cpu_dir / "online"
                        if online_file.exists() and online_file.read_text(encoding="ascii").strip() == "0":
                            continue
                        package_id = (cpu_dir / "topology" / "physical_package_id").read_text(encoding="ascii").strip()
                        core_id = (cpu_dir / "topology" / "core_id").read_text(encoding="ascii").strip()
                        core_ids.add((package_id, core_id))
                    except (OSError, UnicodeError):
                        continue
                if core_ids:
                    physical_count = len(core_ids)
            except (OSError, ValueError, TypeError):
                physical_count = None

            # Some containers expose /proc/cpuinfo but not per-CPU sysfs topology.
            if physical_count is None:
                try:
                    cpuinfo = Path("/proc/cpuinfo").read_text(encoding="ascii", errors="replace")
                    core_ids = set()
                    for block in re.split(r"\n\s*\n", cpuinfo):
                        package = re.search(r"^physical id\s*:\s*(\d+)", block, re.MULTILINE)
                        core = re.search(r"^core id\s*:\s*(\d+)", block, re.MULTILINE)
                        if package and core:
                            core_ids.add((package.group(1), core.group(1)))
                    if core_ids:
                        physical_count = len(core_ids)
                except (OSError, ValueError, TypeError):
                    physical_count = None

        elif sys.platform == "darwin":
            try:
                result = subprocess.run(
                    ["sysctl", "-n", "hw.physicalcpu"],
                    capture_output=True, text=True, check=True, timeout=2,
                )
                value = int(result.stdout.strip())
                if value > 0:
                    physical_count = value
            except (OSError, subprocess.SubprocessError, ValueError):
                physical_count = None

        # If a native implementation above could not read the topology, an
        # optional psutil installation may still provide it. It is not required.
        if physical_count is None:
            try:
                import psutil  # optional; do not make this a runtime dependency
                value = psutil.cpu_count(logical=False)
                if value and int(value) > 0:
                    physical_count = int(value)
            except (ImportError, AttributeError, OSError, TypeError, ValueError):
                pass

        return physical_count, logical_count


    @staticmethod
    def _format_memory_size(size_bytes, unavailable="unavailable"):
        if size_bytes is None or int(size_bytes) <= 0:
            return str(unavailable)
        gib = float(size_bytes) / (1024 ** 3)
        return f"{gib:.1f} GiB"


    def _active_opengl_system_info(self):
        """Query GPU/GL strings only from a real, current QOpenGLWidget context."""
        surface = getattr(self, "screen_label", None)
        if not isinstance(surface, QOpenGLWidget) or not surface.isValid():
            return {
                "gpu": "недоступно: сейчас не активна OpenGL-поверхность" if self.current_lang == "RU" else "unavailable: OpenGL surface is not active",
                "opengl": "не активен / недоступен" if self.current_lang == "RU" else "inactive / unavailable",
            }
        made_current = False
        try:
            surface.makeCurrent()
            made_current = True
            context = surface.context()
            if context is None or not context.isValid():
                raise RuntimeError("OpenGL context is invalid")
            # Some PyQt5 builds do not expose QOpenGLContext.functions(), even
            # though the underlying Qt API has it. Resolve glGetString from the
            # active context instead of depending on that binding.
            get_proc_address = getattr(context, "getProcAddress", None)
            get_string_pointer = None
            if callable(get_proc_address):
                try:
                    get_string_pointer = get_proc_address(b"glGetString")
                except (TypeError, ValueError):
                    get_string_pointer = None
                if not get_string_pointer:
                    try:
                        # The char* overload is accepted by some PyQt builds
                        # where QByteArray conversion of bytes is not.
                        get_string_pointer = get_proc_address("glGetString")
                    except (TypeError, ValueError):
                        get_string_pointer = None
            try:
                get_string_address = int(get_string_pointer) if get_string_pointer else 0
            except (TypeError, ValueError, OverflowError):
                get_string_address = 0

            def gl_string(token):
                if not get_string_address:
                    return ""
                try:
                    function_type = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
                    get_string = function_type(ctypes.c_void_p, ctypes.c_uint)(get_string_address)
                    value_pointer = get_string(token)
                    if not value_pointer:
                        return ""
                    return ctypes.string_at(value_pointer).decode("utf-8", errors="replace").strip()
                except (OSError, TypeError, ValueError, ctypes.ArgumentError):
                    return ""

            vendor = gl_string(0x1F00)  # GL_VENDOR
            renderer = gl_string(0x1F01)  # GL_RENDERER
            version = gl_string(0x1F02)  # GL_VERSION
            fmt = context.format()
            unavailable = "недоступно" if self.current_lang == "RU" else "unavailable"
            if not version and fmt is not None:
                version = f"{fmt.majorVersion()}.{fmt.minorVersion()} (Qt context format)"
            gpu = " / ".join(x for x in (vendor, renderer) if x)
            if not gpu:
                gpu = ("драйвер не предоставил GL_VENDOR/GL_RENDERER" if self.current_lang == "RU"
                       else "driver did not provide GL_VENDOR/GL_RENDERER")
            return {
                "gpu": gpu,
                "opengl": version or unavailable,
            }
        except Exception:
            # Keep diagnostics useful to the user; never print an internal
            # Python binding exception as if it were a GPU/driver name.
            unavailable = "недоступно" if self.current_lang == "RU" else "unavailable"
            return {
                "gpu": unavailable,
                "opengl": unavailable,
            }
        finally:
            if made_current:
                try:
                    surface.doneCurrent()
                except Exception:
                    pass


    def show_system_information(self):
        """Show copyable system diagnostics in the active BlackBoxEmu theme."""
        ru = self.current_lang == "RU"
        ram = self._format_memory_size(self._physical_memory_total_bytes(), "не определено" if ru else "unavailable")
        gl = self._active_opengl_system_info()
        cpu_model = self._system_cpu_model()
        physical_cores, logical_threads = self._system_cpu_topology_counts()
        cpu_unavailable = "не определено" if ru else "unknown"
        cpu_model_text = cpu_model or cpu_unavailable
        physical_text = str(physical_cores) if physical_cores else cpu_unavailable
        logical_text = str(logical_threads) if logical_threads else cpu_unavailable
        os_name = platform.system().strip() or ("Неизвестно" if ru else "Unknown")
        os_release = platform.release().strip()
        os_version = platform.version().strip()
        os_display = (os_name + (" " + os_release if os_release else "")).strip()
        if os_version and os_version != os_release:
            os_display += " (" + os_version + ")"
        rows = [
            ("Приложение" if ru else "Application") + ": BlackBoxEmu Retro Legacy V2.0.1",
            ("ОС" if ru else "OS") + ": " + os_display,
            ("Архитектура процесса" if ru else "Process architecture") + ": " + platform.architecture()[0],
            ("Процессор" if ru else "CPU") + ": " + cpu_model_text,
            ("Физические ядра / логические потоки" if ru else "Physical cores / logical threads") + ": " + physical_text + " / " + logical_text,
            ("Оперативная память" if ru else "RAM") + ": " + ram,
            "Python: " + platform.python_version(),
            "Qt: " + qVersion(),
            ("GPU / active OpenGL renderer" if not ru else "Видеокарта / активный OpenGL-рендерер") + ": " + gl["gpu"],
            "OpenGL: " + gl["opengl"],
        ]
        palettes = {
            "TEAL": {"window": "#111827", "panel": "#0E3540", "panel2": "#0B5960", "border": "#159AA5", "accent": "#00F2FE", "hover": "#087A7E", "pressed": "#06494E", "text": "#F4FFFF", "muted": "#DDFBFF"},
            "GRAPHITE": {"window": "#1C1C1E", "panel": "#242426", "panel2": "#2C2C2E", "border": "#0A84FF", "accent": "#0A84FF", "hover": "#245F91", "pressed": "#123F6A", "text": "#F2F2F7", "muted": "#D9E8FF"},
            "STEEL_AQUA": {"window": "#1A2433", "panel": "#233245", "panel2": "#2A3A4E", "border": "#56C4DC", "accent": "#56C4DC", "hover": "#40556C", "pressed": "#2A3A4E", "text": "#F3F7FB", "muted": "#E1EBF5"},
        }
        c = palettes.get(str(self.current_theme).upper(), palettes["TEAL"])
        dialog = QDialog(self, Qt.Dialog | Qt.FramelessWindowHint)
        dialog.setObjectName("SystemInformationDialog")
        dialog.setWindowTitle("Системная информация" if ru else "System information")
        dialog.setAttribute(Qt.WA_TranslucentBackground, True)
        dialog.resize(495, 320)
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        surface = QFrame(dialog)
        surface.setObjectName("SystemInformationSurface")
        surface.setStyleSheet(
            f"QFrame#SystemInformationSurface {{ background: {c['window']}; border: 1px solid {c['border']}; border-radius: 12px; }}"
            f"QLabel {{ color: {c['text']}; background: transparent; border: none; }}"
            f"QTextBrowser#SystemInformationText {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 5px; font-size: 12px; }}"
            f"QPushButton {{ background: {c['panel2']}; color: {c['text']}; border: 1px solid {c['accent']}; border-radius: 7px; padding: 3px 10px; font-size: 10px; font-weight: 700; min-height: 22px; }}"
            f"QPushButton:hover {{ background: {c['hover']}; }} QPushButton:pressed {{ background: {c['pressed']}; }}"
        )
        outer.addWidget(surface)
        root_layout = QVBoxLayout(surface)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        title_bar = QFrame(surface)
        title_bar.setObjectName("SystemInformationTitleBar")
        title_bar.setStyleSheet(f"QFrame#SystemInformationTitleBar {{ background: {c['panel2']}; border: none; border-top-left-radius: 11px; border-top-right-radius: 11px; }}")
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(12, 5, 5, 5)
        title_layout.setSpacing(6)
        title_label = QLabel("Системная информация" if ru else "System information")
        title_label.setStyleSheet(f"font-size: 12px; font-weight: 800; color: {c['text']};")
        title_layout.addWidget(title_label, 1)
        close_title = QPushButton("✕")
        close_title.setObjectName("SystemInformationCloseButton")
        close_title.setFixedSize(28, 28)
        close_title.setFocusPolicy(Qt.NoFocus)
        close_title.setToolTip("Закрыть" if ru else "Close")
        close_title.setStyleSheet(
            f"QPushButton#SystemInformationCloseButton {{ color: {c['text']}; background: transparent; "
            "border: none; border-radius: 5px; padding: 0px; margin: 0px; "
            "min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; "
            "font-family: 'Segoe UI Symbol'; font-size: 15px; font-weight: 600; }"
            f"QPushButton#SystemInformationCloseButton:hover {{ background: {c['hover']}; }}"
            f"QPushButton#SystemInformationCloseButton:pressed {{ background: {c['pressed']}; }}"
        )
        close_title.clicked.connect(dialog.reject)
        title_layout.addWidget(close_title, 0, Qt.AlignRight | Qt.AlignVCenter)
        root_layout.addWidget(title_bar)
        enable_dialog_drag(dialog, title_bar, title_label)

        body = QVBoxLayout()
        body.setContentsMargins(10, 9, 10, 9)
        body.setSpacing(7)
        root_layout.addLayout(body, 1)
        info = QTextBrowser()
        info.setObjectName("SystemInformationText")
        info.setPlainText("\n".join(rows))
        info.setReadOnly(True)
        info.setOpenLinks(False)
        info.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        info.setLineWrapMode(QTextEdit.WidgetWidth)
        info.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        info.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        info.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        body.addWidget(info, 1)
        actions = QHBoxLayout()
        actions.addStretch(1)
        copy_button = QPushButton("Копировать" if ru else "Copy")
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText("\n".join(rows)))
        close_button = QPushButton("Закрыть" if ru else "Close")
        close_button.clicked.connect(dialog.accept)
        actions.addWidget(copy_button)
        actions.addWidget(close_button)
        body.addLayout(actions)
        dialog.exec_()


    def show_licenses_dialog(self):
        dialog = QDialog(self)
        dialog.setObjectName("LicensesDialog")
        dialog.setWindowTitle("Лицензии и правовая информация" if self.current_lang == "RU" else "Licenses & Legal Information")
        dialog.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        dialog.setAttribute(Qt.WA_TranslucentBackground, True)
        dialog.resize(820, 590)

        # License dialog follows the active BlackBoxEmu theme.
        palettes = {
            "TEAL": {
                "window": "#111827", "panel": "#0E3540", "panel2": "#0B5960",
                "border": "#159AA5", "accent": "#00F2FE", "hover": "#087A7E",
                "pressed": "#06494E", "text": "#F4FFFF", "muted": "#DDFBFF",
                "scroll_bg": "#0B2026", "scroll": "#159AA5", "scroll_hover": "#00C8D3",
            },
            "GRAPHITE": {
                "window": "#1C1C1E", "panel": "#242426", "panel2": "#2C2C2E",
                "border": "#0A84FF", "accent": "#0A84FF", "hover": "#245F91",
                "pressed": "#123F6A", "text": "#F2F2F7", "muted": "#D9E8FF",
                "scroll_bg": "#151517", "scroll": "#3B3B40", "scroll_hover": "#505055",
            },
            "STEEL_AQUA": {
                "window": "#1A2433", "panel": "#233245", "panel2": "#2A3A4E",
                "border": "#56C4DC", "accent": "#56C4DC", "hover": "#40556C",
                "pressed": "#2A3A4E", "text": "#F3F7FB", "muted": "#E1EBF5",
                "scroll_bg": "#17202C", "scroll": "#244A5A", "scroll_hover": "#3B6578",
            },
        }
        c = palettes.get(self.current_theme, palettes["TEAL"])

        surface = QFrame(dialog)
        surface.setObjectName("LicensesSurface")
        surface.setGeometry(dialog.rect())
        root = QVBoxLayout(surface)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        title_bar = QFrame()
        title_bar.setObjectName("LicensesTitleBar")
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(16, 8, 8, 8)
        title_layout.setSpacing(8)
        title_label = QLabel("Лицензии и правовая информация" if self.current_lang == "RU" else "Licenses & Legal Information")
        title_label.setObjectName("LicensesTitleLabel")
        title_layout.addWidget(title_label, 1)
        title_close = QPushButton("×")
        title_close.setObjectName("LicensesTitleClose")
        title_close.setFixedSize(34, 30)
        title_close.clicked.connect(dialog.reject)
        title_layout.addWidget(title_close, 0, Qt.AlignRight)
        root.addWidget(title_bar)

        layout = QVBoxLayout()
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(10)
        root.addLayout(layout, 1)

        browser = QTextBrowser()
        browser.setObjectName("LicensesBrowser")
        browser.setOpenExternalLinks(True)
        browser.setPlainText(self._read_legal_text())
        browser.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        # Use the exact same vertical scrollbar treatment as the main Settings page.
        # Apply it directly to the scrollbar widget so native Windows styling cannot
        # replace the BlackBoxEmu scrollbar inside the license dialog.
        scroll_css = f"""
            QScrollBar:vertical {{
                background: transparent;
                width: 7px;
                min-width: 7px;
                max-width: 7px;
                margin: 2px 4px 2px 0px;
                border: none;
                border-radius: 3px;
                outline: none;
            }}
            QScrollBar::handle:vertical {{
                min-height: 44px;
                background: {c['scroll']};
                border: none;
                border-radius: 3px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {c['scroll_hover']};
            }}
            QScrollBar::handle:vertical:pressed {{
                background: {c['scroll_hover']};
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {{
                background: transparent;
                border: none;
                height: 0px;
                width: 0px;
            }}
            QScrollBar:focus,
            QScrollBar::handle:vertical:focus {{
                outline: none;
            }}
        """
        browser.verticalScrollBar().setStyleSheet(scroll_css)
        layout.addWidget(browser, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch()
        close_button = QPushButton("Закрыть" if self.current_lang == "RU" else "Close")
        close_button.setObjectName("LicensesCloseButton")
        close_button.setFixedHeight(30)
        close_button.clicked.connect(dialog.reject)
        footer.addWidget(close_button)
        layout.addLayout(footer)

        dialog.setStyleSheet(
            f"""
            QDialog#LicensesDialog {{
                background: transparent;
                border: none;
            }}
            QFrame#LicensesSurface {{
                background: {c['window']};
                color: {c['text']};
                border: 1px solid {c['border']};
                border-radius: 12px;
            }}
            QFrame#LicensesTitleBar {{
                background: {c['panel2']};
                border-bottom: 1px solid {c['border']};
                border-top-left-radius: 12px;
                border-top-right-radius: 12px;
            }}
            QLabel#LicensesTitleLabel {{
                color: {c['text']};
                font-size: 13px;
                font-weight: 800;
            }}
            QPushButton#LicensesTitleClose {{
                background: transparent;
                color: {c['text']};
                border: 1px solid transparent;
                border-radius: 7px;
                font-size: 18px;
                font-weight: 700;
            }}
            QPushButton#LicensesTitleClose:hover {{
                background: {c['hover']};
                border: 1px solid {c['accent']};
                color: #FFFFFF;
            }}
            QTextBrowser#LicensesBrowser {{
                background: {c['panel']};
                color: {c['text']};
                border: 1px solid {c['border']};
                border-radius: 10px;
                padding: 10px;
                selection-background-color: {c['hover']};
                selection-color: #FFFFFF;
                font-size: 12px;
            }}
            QTextBrowser#LicensesBrowser QScrollBar:vertical {{
                background: {c['scroll_bg']};
                width: 7px;
                min-width: 7px;
                max-width: 7px;
                margin: 2px 4px 2px 0px;
                border: none;
                border-radius: 3px;
            }}
            QTextBrowser#LicensesBrowser QScrollBar::handle:vertical {{
                background: {c['scroll']};
                min-height: 44px;
                border: none;
                border-radius: 3px;
                margin: 0px;
            }}
            QTextBrowser#LicensesBrowser QScrollBar::handle:vertical:hover {{
                background: {c['scroll_hover']};
            }}
            QTextBrowser#LicensesBrowser QScrollBar::add-line:vertical,
            QTextBrowser#LicensesBrowser QScrollBar::sub-line:vertical,
            QTextBrowser#LicensesBrowser QScrollBar::add-page:vertical,
            QTextBrowser#LicensesBrowser QScrollBar::sub-page:vertical {{
                background: transparent;
                border: none;
                height: 0px;
                width: 0px;
            }}
            QTextBrowser#LicensesBrowser QScrollBar:focus,
            QTextBrowser#LicensesBrowser QScrollBar::handle:vertical:focus {{
                outline: none;
            }}
            QPushButton#LicensesCloseButton {{
                background: {c['panel2']};
                color: {c['text']};
                border: 1px solid {c['accent']};
                border-radius: 7px;
                min-width: 92px;
                max-width: 92px;
                padding: 3px 12px;
                font-size: 11px;
                font-weight: 800;
            }}
            QPushButton#LicensesCloseButton:hover {{
                background: {c['hover']};
                border: 1px solid {c['accent']};
                color: #FFFFFF;
            }}
            QPushButton#LicensesCloseButton:pressed {{
                background: {c['pressed']};
                border: 1px solid {c['accent']};
                color: #FFFFFF;
            }}
            """
        )

        drag_state = {"pos": None}
        def _press(event):
            if event.button() == Qt.LeftButton:
                drag_state["pos"] = event.globalPos() - dialog.frameGeometry().topLeft()
                event.accept()
        def _move(event):
            if drag_state["pos"] is not None and (event.buttons() & Qt.LeftButton):
                dialog.move(event.globalPos() - drag_state["pos"])
                event.accept()
        def _release(event):
            drag_state["pos"] = None
            event.accept()
        title_bar.mousePressEvent = _press
        title_bar.mouseMoveEvent = _move
        title_bar.mouseReleaseEvent = _release
        title_label.mousePressEvent = _press
        title_label.mouseMoveEvent = _move
        title_label.mouseReleaseEvent = _release

        dialog.exec_()


    def open_licenses_folder(self):
        folder = Path(self.bridge.base_dir) / "LICENSES"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if sys.platform.startswith("win"):
                os.startfile(str(folder))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except (OSError, subprocess.SubprocessError) as exc:
            self.menu_action(f"Не удалось открыть LICENSES: {exc}" if self.current_lang == "RU" else f"Could not open LICENSES: {exc}")
