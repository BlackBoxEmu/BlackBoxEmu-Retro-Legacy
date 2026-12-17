import ctypes
import os

ERAR_SUCCESS = 0
ERAR_END_ARCHIVE = 10
RAR_OM_LIST = 0
RAR_OM_EXTRACT = 1
RAR_SKIP = 0
RAR_EXTRACT = 2

# UnRAR's public DLL structures use #pragma pack(push, 1), including on x64.
# Keep this packing: several RARHeaderDataEx pointer fields are intentionally
# unaligned in the native ABI.
class RAROpenArchiveDataEx(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ('ArcName', ctypes.c_char_p),
        ('ArcNameW', ctypes.c_wchar_p),
        ('OpenMode', ctypes.c_uint),
        ('OpenResult', ctypes.c_uint),
        ('CmtBuf', ctypes.c_void_p),
        ('CmtBufSize', ctypes.c_uint),
        ('CmtSize', ctypes.c_uint),
        ('CmtState', ctypes.c_uint),
        ('Flags', ctypes.c_uint),
        ('Reserved', ctypes.c_uint * 32),
    ]


class RARHeaderDataEx(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ('ArcName', ctypes.c_char * 1024),
        ('ArcNameW', ctypes.c_wchar * 1024),
        ('FileName', ctypes.c_char * 1024),
        ('FileNameW', ctypes.c_wchar * 1024),
        ('Flags', ctypes.c_uint),
        ('PackSize', ctypes.c_uint),
        ('PackSizeHigh', ctypes.c_uint),
        ('UnpSize', ctypes.c_uint),
        ('UnpSizeHigh', ctypes.c_uint),
        ('HostOS', ctypes.c_uint),
        ('FileCRC', ctypes.c_uint),
        ('FileTime', ctypes.c_uint),
        ('UnpVer', ctypes.c_uint),
        ('Method', ctypes.c_uint),
        ('FileAttr', ctypes.c_uint),
        ('CmtBuf', ctypes.c_void_p),
        ('CmtBufSize', ctypes.c_uint),
        ('CmtSize', ctypes.c_uint),
        ('CmtState', ctypes.c_uint),
        # UnRAR stores these extended fields in the legacy Reserved area.
        # Exposing RedirType lets the caller reject links before extraction.
        ('DictSize', ctypes.c_uint),
        ('HashType', ctypes.c_uint),
        ('Hash', ctypes.c_char * 32),
        ('RedirType', ctypes.c_uint),
        ('RedirName', ctypes.c_wchar_p),
        ('RedirNameSize', ctypes.c_uint),
        ('DirTarget', ctypes.c_uint),
        ('MtimeLow', ctypes.c_uint),
        ('MtimeHigh', ctypes.c_uint),
        ('CtimeLow', ctypes.c_uint),
        ('CtimeHigh', ctypes.c_uint),
        ('AtimeLow', ctypes.c_uint),
        ('AtimeHigh', ctypes.c_uint),
        ('ArcNameEx', ctypes.c_wchar_p),
        ('ArcNameExSize', ctypes.c_uint),
        ('FileNameEx', ctypes.c_wchar_p),
        ('FileNameExSize', ctypes.c_uint),
        # Keep the allocation larger than the currently documented structure
        # so older bundled UnRAR builds still have sufficient reserved space.
        ('Reserved', ctypes.c_uint * 1024),
    ]


def _posix_file_type(header):
    """Return a recognized POSIX file type, when the RAR header uses st_mode."""
    if int(header.HostOS) not in (1, 3):
        return None
    file_type = int(header.FileAttr) & 0xF000
    if file_type in (0x8000, 0x4000, 0xA000, 0x2000, 0x6000, 0x1000, 0xC000):
        return file_type
    return None


def _header_is_unsupported_link(header):
    """Reject links and Unix special files before passing entries to UnRAR."""
    if int(header.RedirType):
        return True

    file_type = _posix_file_type(header)
    if file_type is not None:
        # Only regular files and directories are valid ROM archive members.
        # This also avoids interpreting POSIX permission bits as Win32 flags.
        return file_type not in (0x8000, 0x4000)

    # RAR 3.x reports Win32 as HostOS=2; RAR 5.x reports Windows as 0.
    # Do not interpret OS/2 or Unix mode bits as Win32 reparse attributes.
    host_os = int(header.HostOS)
    return host_os in (0, 2) and bool(int(header.FileAttr) & 0x0400)


def _header_is_directory(header):
    """Interpret directory attributes according to the archive's host OS."""
    file_type = _posix_file_type(header)
    if file_type is not None:
        return file_type == 0x4000
    return bool(int(header.FileAttr) & 0x10)


def _dll_path(base_dir):
    return os.path.join(base_dir, 'tools', 'unrar', 'UnRAR64.dll')


def _load_dll(base_dir):
    path = _dll_path(base_dir)
    if not os.path.isfile(path):
        raise FileNotFoundError(f'UnRAR64.dll not found: {path}')
    dll = ctypes.WinDLL(path)
    dll.RAROpenArchiveEx.argtypes = [ctypes.POINTER(RAROpenArchiveDataEx)]
    dll.RAROpenArchiveEx.restype = ctypes.c_void_p
    dll.RARReadHeaderEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(RARHeaderDataEx)]
    dll.RARReadHeaderEx.restype = ctypes.c_int
    dll.RARProcessFileW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p, ctypes.c_wchar_p]
    dll.RARProcessFileW.restype = ctypes.c_int
    dll.RARCloseArchive.argtypes = [ctypes.c_void_p]
    dll.RARCloseArchive.restype = ctypes.c_int
    if hasattr(dll, 'RARGetDllVersion'):
        dll.RARGetDllVersion.argtypes = []
        dll.RARGetDllVersion.restype = ctypes.c_int
    return dll


def extract_rar(archive_path, temp_dir, safe_path_func, max_files=4096, max_bytes=4 * 1024 * 1024 * 1024):
    """Extract RAR with the bundled RARLAB UnRAR DLL."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
    dll = _load_dll(base_dir)

    comment_buf = ctypes.create_string_buffer(64 * 1024)
    open_data = RAROpenArchiveDataEx()
    open_data.ArcName = None
    open_data.ArcNameW = os.path.abspath(archive_path)
    open_data.OpenMode = RAR_OM_EXTRACT
    open_data.CmtBuf = ctypes.cast(comment_buf, ctypes.c_void_p)
    open_data.CmtBufSize = ctypes.sizeof(comment_buf)

    handle = dll.RAROpenArchiveEx(ctypes.byref(open_data))
    if not handle or open_data.OpenResult != ERAR_SUCCESS:
        raise ValueError(f'UnRAR: failed to open archive (code {open_data.OpenResult})')

    count = 0
    total = 0
    actual_total = 0
    seen_outputs = set()
    try:
        while True:
            comment_buf_h = ctypes.create_string_buffer(64 * 1024)
            header = RARHeaderDataEx()
            header.CmtBuf = ctypes.cast(comment_buf_h, ctypes.c_void_p)
            header.CmtBufSize = ctypes.sizeof(comment_buf_h)

            result = dll.RARReadHeaderEx(handle, ctypes.byref(header))
            if result == ERAR_END_ARCHIVE:
                break
            if result != ERAR_SUCCESS:
                raise ValueError(f'UnRAR: failed to read archive header (code {result})')

            name = header.FileNameW
            if not name:
                name = header.FileName.decode('mbcs', errors='replace').rstrip('\x00')
            name = str(name or '').rstrip('\x00')

            # RAR archives commonly store directory headers with a trailing
            # slash or backslash (for example ``games/``). The regular-file
            # path validator intentionally rejects trailing separators, so
            # validate the directory's relative path without that marker.
            # Keep validation before RAR_SKIP: traversal, rooted paths and
            # Win32 device names must be rejected even when the entry is a dir.
            is_dir = _header_is_directory(header) or name.endswith(('\\', '/'))
            validation_name = name.rstrip('\\/') if is_dir else name
            safe_rel = safe_path_func(validation_name)

            # Reject unsafe paths before UnRAR gets a chance to write them.
            if safe_rel is None:
                raise ValueError(f'Небезопасный путь в RAR: {name}')

            if _header_is_unsupported_link(header):
                raise ValueError(f'Ссылки и специальные типы файлов в RAR не поддерживаются: {name}')

            if is_dir:
                result = dll.RARProcessFileW(handle, RAR_SKIP, None, None)
                if result != ERAR_SUCCESS:
                    raise ValueError(f'UnRAR: failed to skip directory (code {result})')
                continue

            count += 1
            if count > max_files:
                raise ValueError('Архив содержит слишком много файлов.')
            size = int(header.UnpSize) | (int(header.UnpSizeHigh) << 32)
            total += size
            if total > max_bytes:
                raise ValueError('Распакованный RAR превышает допустимый размер.')

            os.makedirs(temp_dir, exist_ok=True)
            # Keep the archive's already-validated relative path. This avoids
            # relying on DestName path rewriting and matches the DLL API usage.
            out_path = os.path.abspath(os.path.join(temp_dir, safe_rel))
            output_key = os.path.normcase(os.path.abspath(out_path)).casefold()
            if output_key in seen_outputs:
                raise ValueError(f'Дублирующийся путь в RAR: {name}')
            seen_outputs.add(output_key)
            result = dll.RARProcessFileW(handle, RAR_EXTRACT, os.path.abspath(temp_dir), None)
            if result != ERAR_SUCCESS:
                raise ValueError(f'UnRAR: failed to extract "{name}" (code {result})')
            if not os.path.isfile(out_path):
                raise ValueError(f'UnRAR: extracted file not found at expected path: {out_path}')
            try:
                actual_size = os.path.getsize(out_path)
            except OSError as exc:
                raise ValueError(f'UnRAR: failed to verify extracted size for "{name}": {exc}')
            actual_total += actual_size
            if actual_total > max_bytes:
                raise ValueError('Фактически распакованный RAR превышает допустимый размер.')
    finally:
        dll.RARCloseArchive(handle)

def list_rar_files(archive_path, base_dir=None, max_files=4096):
    """List RAR member names without extracting data or changing filesystem state."""
    base_dir = os.path.abspath(base_dir or os.path.join(os.path.dirname(__file__), os.pardir))
    dll = _load_dll(base_dir)
    open_data = RAROpenArchiveDataEx()
    open_data.ArcName = None
    open_data.ArcNameW = os.path.abspath(archive_path)
    open_data.OpenMode = RAR_OM_LIST
    handle = dll.RAROpenArchiveEx(ctypes.byref(open_data))
    if not handle or open_data.OpenResult != ERAR_SUCCESS:
        raise ValueError(f'UnRAR: failed to list archive (code {open_data.OpenResult})')
    names = []
    try:
        while True:
            header = RARHeaderDataEx()
            result = dll.RARReadHeaderEx(handle, ctypes.byref(header))
            if result == ERAR_END_ARCHIVE:
                break
            if result != ERAR_SUCCESS:
                raise ValueError(f'UnRAR: failed to read archive header (code {result})')
            name = header.FileNameW
            if not name:
                name = header.FileName.decode('mbcs', errors='replace').rstrip('\x00')
            name = str(name or '').rstrip('\x00')
            if (name and not _header_is_unsupported_link(header)
                    and not _header_is_directory(header)
                    and not name.endswith(('\\', '/'))):
                names.append(name)
                if len(names) >= int(max_files):
                    break
            skip_result = dll.RARProcessFileW(handle, RAR_SKIP, None, None)
            if skip_result != ERAR_SUCCESS:
                raise ValueError(f'UnRAR: failed to advance archive listing (code {skip_result})')
    finally:
        dll.RARCloseArchive(handle)
    return names

