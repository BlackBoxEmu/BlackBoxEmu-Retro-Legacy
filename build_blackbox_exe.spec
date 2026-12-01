# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

ROOT = Path(SPECPATH)

# Bundled runtime payload is embedded in the ONEFILE executable and extracted by
# PyInstaller into its private _MEIPASS directory at launch. Writable user data
# continues to live beside BlackBoxEmu.exe (see gui/bridge.py).
binaries = [
    (str(ROOT / 'SDL2.dll'), '.'),
    (str(ROOT / 'cores' / 'bridge_wrapper.dll'), 'cores'),
    (str(ROOT / 'cores' / 'genesis_plus_gx_libretro.dll'), 'cores'),
]

for _core_name in ('bsnes_libretro.dll', 'nestopia_libretro.dll', 'mgba_libretro.dll'):
    _core_path = ROOT / 'cores' / _core_name
    if not _core_path.is_file():
        raise SystemExit(f'Missing bundled core: {_core_path}')
    binaries.append((str(_core_path), 'cores'))

# Archive helpers are bundled so that the single EXE retains ZIP/7z/RAR support.
unrar_dll = ROOT / 'tools' / 'unrar' / 'UnRAR64.dll'
if not unrar_dll.is_file():
    raise SystemExit(f'Missing bundled UnRAR64.dll: {unrar_dll}')
binaries.append((str(unrar_dll), 'tools/unrar'))
for _name in ('7za.exe', '7za.dll', '7zxa.dll'):
    _path = ROOT / 'tools' / '7z' / _name
    if not _path.is_file():
        raise SystemExit(f'Missing bundled 7-Zip runtime file: {_path}')
    binaries.append((str(_path), 'tools/7z'))

# Ship canonical legal texts, user-facing source/relink instructions and machine-readable
# provenance with the EXE. Internal build logs and regression tests remain source-only.
RUNTIME_LICENSE_FILES = (
    '7ZIP_EXTRA_LICENSE.txt',
    '7ZIP_EXTRA_SOURCE_OFFER.txt',
    'BLACKBOXEMU_LICENSE_AND_COMPONENTS.txt',
    'APACHE-2.0.txt',
    'BLACKBOXEMU_COPYRIGHT_NOTICE.txt',
    'BLACKBOXEMU_TRADEMARK_NOTICE.txt',
    'BLACKBOXEMU_SOURCE_LICENSE.txt',
    'BSNES_BLARGG_NTSC_NOTICE.txt',
    'BSNES_UPSTREAM_LICENSE.txt',
    'CC0-1.0.txt',
    'GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt',
    'GPL-2.0.txt',
    'GPL-3.0.txt',
    'LEGAL_README_RU.txt',
    'LGPL-2.1.txt',
    'LGPL-3.0.txt',
    'MPL-2.0.txt',
    'MGBA_UPSTREAM_CORE_NOTICE.txt',
    'LIBRETRO_API_MIT_LICENSE.txt',
    'MIT_HYLLIAN_XBR.txt',
    'PSF-2.0.txt',
    'PYINSTALLER_LICENSE_NOTICE.txt',
    'PYQT5_LICENSE_NOTICE.txt',
    'QT_LICENSE_NOTICE.txt',
    'ONEFILE_QT_RELINK_GUIDE_RU.txt',
    'SOURCE_REVISION_REGISTER_RU.txt',
    'SAMEBOY_EXPAT_LICENSE.txt',
    'SDL2_ZLIB_LICENSE.txt',
    'SEGA_TRADEMARK_NOTICE.txt',
    'SHADERS_XBRZ_NOTICE.txt',
    'THIRD_PARTY_NOTICES.txt',
    'UNRAR_LICENSE.txt',
)
if len(RUNTIME_LICENSE_FILES) != len(set(RUNTIME_LICENSE_FILES)):
    raise SystemExit('Duplicate entries in RUNTIME_LICENSE_FILES')
missing_license_files = [name for name in RUNTIME_LICENSE_FILES if not (ROOT / 'LICENSES' / name).is_file()]
if missing_license_files:
    raise SystemExit('Missing runtime license notices: ' + ', '.join(missing_license_files))

datas = [
    (str(ROOT / 'BLACKBOXEMU_LOGO.png'), '.'),
    (str(ROOT / 'LICENSES' / 'BLACKBOXEMU_LICENSE_AND_COMPONENTS.txt'), 'LICENSES'),
    (str(ROOT / 'LICENSES' / 'SDL2_RUNTIME_README.txt'), 'LICENSES'),
    (str(ROOT / 'LICENSES' / 'SOURCE_REVISION_MANIFEST.json'), 'LICENSES'),
    (str(ROOT / 'LICENSES' / 'SDL2_RELEASE_METADATA.txt'), 'LICENSES'),
    (str(ROOT / 'LICENSES' / '7ZIP_EXTRA_README.txt'), 'LICENSES'),
    (str(ROOT / 'LICENSES' / '7ZIP_EXTRA_METADATA.txt'), 'LICENSES'),
    (str(ROOT / 'LICENSES' / '7ZIP_EXTRA_HISTORY.txt'), 'LICENSES'),
    *((str(ROOT / 'LICENSES' / name), 'LICENSES') for name in RUNTIME_LICENSE_FILES),
    (str(ROOT / 'shaders'), 'shaders'),
    (str(ROOT / 'config' / 'core_manifest.json'), 'config'),
    (str(ROOT / 'config' / 'settings.json'), 'config'),
]

# Capture the exact Python and PyQt5/Qt license payload used by this build. Fail closed
# rather than silently producing an EXE missing notices for its actual runtime.
import hashlib
import platform
import re
import shutil
import sys
from importlib import metadata

_generated_licenses = ROOT / 'build' / 'generated_licenses'
_generated_licenses.mkdir(parents=True, exist_ok=True)

def _copy_legal_input(source: Path, index: int) -> None:
    _safe_name = re.sub(r'[^A-Za-z0-9._-]+', '_', source.name)
    _copy_path = _generated_licenses / f'RUNTIME_{index:03d}_{_safe_name}'
    try:
        shutil.copy2(source, _copy_path)
    except OSError as exc:
        raise SystemExit(f'Cannot bundle required license file {source}: {exc}')
    datas.append((str(_copy_path), 'LICENSES'))

# Pin the direct build dependencies even when the spec is invoked outside the BAT.
_EXPECTED_PACKAGES = {'PyQt5': '5.15.11', 'PyQt5-Qt5': '5.15.2', 'PySDL2': '0.9.17', 'PyInstaller': '6.22.3'}
_actual_packages = {}
for _package, _expected in _EXPECTED_PACKAGES.items():
    try:
        _actual = metadata.version(_package)
    except metadata.PackageNotFoundError as exc:
        raise SystemExit(f'Missing required build dependency {_package}=={_expected}') from exc
    _actual_packages[_package] = _actual
    if _actual != _expected:
        raise SystemExit(f'Build dependency mismatch: {_package}=={_expected} required, found {_actual}')

# PyQt5 5.15.11 declares PyQt5-sip<13,>=12.15; newer compatible wheel releases
# must not be rejected merely because they differ from the historical 12.17.1 pin.
try:
    _sip_actual = metadata.version('PyQt5-sip')
except metadata.PackageNotFoundError as exc:
    raise SystemExit('Missing required build dependency PyQt5-sip>=12.15,<13') from exc
_sip_match = re.fullmatch(r'(\d+)\.(\d+)(?:\.(\d+))?(?:\+[A-Za-z0-9.]+)?', _sip_actual)
if _sip_match is None:
    raise SystemExit(f'Invalid PyQt5-sip version: {_sip_actual}; expected >=12.15,<13')
_sip_version = tuple(int(part or 0) for part in _sip_match.groups())
if not ((12, 15, 0) <= _sip_version < (13, 0, 0)):
    raise SystemExit(f'Build dependency mismatch: PyQt5-sip>=12.15,<13 required, found {_sip_actual}')
_actual_packages['PyQt5-sip'] = _sip_actual

# Python distribution license/notice files. Include the primary license plus every file
# placed in the CPython distribution's dedicated LICENSES directory when present.
_python_root = Path(sys.base_prefix)
_python_license_sources = set()
for _candidate in (_python_root / 'LICENSE.txt', _python_root / 'LICENSE'):
    if _candidate.is_file():
        _python_license_sources.add(_candidate)
for _license_dir in (_python_root / 'LICENSES', _python_root / 'licenses'):
    if _license_dir.is_dir():
        _python_license_sources.update(p for p in _license_dir.rglob('*') if p.is_file())
if not _python_license_sources:
    raise SystemExit(f'No Python distribution license/notice files found under {_python_root}')
for _index, _source in enumerate(sorted(_python_license_sources, key=lambda p: str(p).casefold()), 1):
    _copy_legal_input(_source, _index)

# Collect license/copying files from both the PyQt5 wheel and Qt's bundled Licenses tree.
_pyqt_license_sources = set()
for _package in ('PyQt5', 'PyQt5-Qt5', 'PyQt5-sip'):
    try:
        _dist = metadata.distribution(_package)
    except metadata.PackageNotFoundError:
        continue
    for _entry in (_dist.files or []):
        _entry_text = str(_entry).replace('\\', '/')
        if any(_marker in _entry_text.casefold() for _marker in ('license', 'licence', 'copying', 'notice')):
            _candidate = Path(_dist.locate_file(_entry))
            if _candidate.is_file():
                _pyqt_license_sources.add(_candidate)

if not _pyqt_license_sources:
    raise SystemExit('No license/copying/notice files found in the pinned PyQt5 distributions')

try:
    import PyQt5
    from PyQt5.QtCore import PYQT_VERSION_STR, QT_VERSION_STR
except Exception as exc:
    raise SystemExit(f'Cannot inspect the active PyQt5/Qt runtime: {exc}') from exc

# Keep the tested PyQt5/Qt runtime pins from requirements-build.txt.
# The actual QT_VERSION_STR and Qt DLL inventory are recorded in the runtime
# manifest below; security advisory scope is documented in LICENSES/QT_LICENSE_NOTICE.txt.
_qt_root = Path(PyQt5.__file__).resolve().parent / 'Qt5'
_qt_license_files = set()
for _license_dir in (_qt_root / 'Licenses', _qt_root / 'licenses', _qt_root / 'license'):
    if _license_dir.is_dir():
        _qt_license_files.update(p for p in _license_dir.rglob('*') if p.is_file())

# Some prepared Windows Python/PyQt environments ship the LGPL Qt runtime wheel
# without the optional Qt5/Licenses payload directory. In that case, accept only
# an explicit LGPLv3 declaration from the exact pinned PyQt5-Qt5 distribution and
# bundle the canonical LGPLv3 text plus the project's Qt-specific notice. If neither
# the upstream Qt license tree nor authoritative package metadata is available, fail.
_qt_package_license_sources = set()
_qt_package_license_metadata = []
try:
    _qt_dist = metadata.distribution('PyQt5-Qt5')
except metadata.PackageNotFoundError:
    _qt_dist = None
if _qt_dist is not None:
    for _entry in (_qt_dist.files or []):
        _entry_text = str(_entry).replace('\\', '/')
        if any(_marker in _entry_text.casefold() for _marker in ('license', 'licence', 'copying', 'notice')):
            _candidate = Path(_qt_dist.locate_file(_entry))
            if _candidate.is_file():
                _qt_package_license_sources.add(_candidate)
    for _field in ('License', 'License-Expression'):
        _qt_package_license_metadata.extend(_qt_dist.metadata.get_all(_field) or [])
    _qt_package_license_metadata.extend(
        value for value in (_qt_dist.metadata.get_all('Classifier') or [])
        if 'license' in value.casefold()
    )

_qt_license_source_mode = 'Qt5/Licenses directory'
if not _qt_license_files:
    _qt_declares_lgpl3 = any(
        'lgpl' in value.casefold() and ('3' in value or 'three' in value.casefold())
        for value in _qt_package_license_metadata
    )
    _canonical_lgpl = ROOT / 'LICENSES' / 'LGPL-3.0.txt'
    _qt_notice = ROOT / 'LICENSES' / 'QT_LICENSE_NOTICE.txt'
    if not (_qt_declares_lgpl3 and _canonical_lgpl.is_file() and _qt_notice.is_file()):
        raise SystemExit(
            f'Qt license files are unavailable: {_qt_root / "Licenses"} is missing/empty, '
            'and the pinned PyQt5-Qt5 distribution does not explicitly identify an LGPLv3 '
            'license with the canonical LGPLv3 text and Qt notice present. Restore the '
            'complete prepared build environment; packaging was aborted.'
        )
    _qt_license_files = {_canonical_lgpl, _qt_notice}
    _qt_license_source_mode = 'pinned PyQt5-Qt5 package metadata (LGPLv3) + canonical project LGPLv3 text and Qt notice'

_runtime_legal_sources = _pyqt_license_sources | _qt_package_license_sources | _qt_license_files
for _index, _source in enumerate(sorted(_runtime_legal_sources, key=lambda p: str(p).casefold()), len(_python_license_sources) + 1):
    _copy_legal_input(_source, _index)

# Include a machine-readable record of the exact build/runtime versions in the legal payload.
for _package in ('PyQt5-Qt5', 'PyQt5-sip'):
    try:
        _actual_packages[_package] = metadata.version(_package)
    except metadata.PackageNotFoundError as exc:
        raise SystemExit(f'Missing PyQt5 runtime dependency distribution: {_package}') from exc
_sdl_metadata = (ROOT / 'LICENSES' / 'SDL2_RELEASE_METADATA.txt').read_text(encoding='utf-8')
_sdl_version_match = re.search(r'(?m)^Version: ([0-9.]+)$', _sdl_metadata)
_sdl_commit_match = re.search(r'(?m)^Upstream source commit: ([0-9a-f]{40})$', _sdl_metadata)
_sdl_hash_match = re.search(r'(?m)^SHA-256 \(SDL2\.dll\): ([0-9a-f]{64})$', _sdl_metadata)
_sdl_input_hash_match = re.search(r'(?m)^SHA-256 \(input archive SDL2\.zip\): ([0-9a-f]{64})$', _sdl_metadata)
_sdl_actual_hash = hashlib.sha256((ROOT / 'SDL2.dll').read_bytes()).hexdigest()
if not (_sdl_version_match and _sdl_version_match.group(1) == '2.32.10' and _sdl_commit_match and _sdl_hash_match and _sdl_input_hash_match):
    raise SystemExit('SDL2 release metadata is missing or malformed')
if _sdl_hash_match.group(1) != _sdl_actual_hash:
    raise SystemExit('SDL2.dll SHA-256 does not match SDL2_RELEASE_METADATA.txt')

_7z_metadata_path = ROOT / 'LICENSES' / '7ZIP_EXTRA_METADATA.txt'
_7z_metadata = _7z_metadata_path.read_text(encoding='utf-8') if _7z_metadata_path.is_file() else ''
_7z_version_match = re.search(r'(?m)^Version: ([0-9.]+)$', _7z_metadata)
_7z_hash_paths = {
    'tools/7z/7za.exe': 'tools/7z/7za.exe',
    'tools/7z/7za.dll': 'tools/7z/7za.dll',
    'tools/7z/7zxa.dll': 'tools/7z/7zxa.dll',
    'LICENSES/7ZIP_EXTRA_LICENSE.txt': 'LICENSES/7ZIP_EXTRA_LICENSE.txt',
    'LICENSES/7ZIP_EXTRA_README.txt': 'LICENSES/7ZIP_EXTRA_README.txt',
    'LICENSES/7ZIP_EXTRA_HISTORY.txt': 'LICENSES/7ZIP_EXTRA_HISTORY.txt',
}
_7z_expected_hashes = {
    'tools/7z/7za.exe': 'dd3757f31c97e33776f2590317d4fb12f2da075db3dbb1e3f94d0f2a01d84ffa',
    'tools/7z/7za.dll': '2fcf9cea76d55f16c8c9113b63ffb82c66e96bc679b22459436031c252916551',
    'tools/7z/7zxa.dll': '25b19512a0482bca7db4b3e000f41ebe25bed40225dee4ccb86417b7e35a4f57',
    'LICENSES/7ZIP_EXTRA_LICENSE.txt': '39d2187b942cc88818dd959e53c6b7dddd152097a42061467c4d56050168d646',
    'LICENSES/7ZIP_EXTRA_README.txt': '2c4ff75bfd65fb994b51d68f579b8d64ba9199c72b4cd88af0103f8bea390d03',
    'LICENSES/7ZIP_EXTRA_HISTORY.txt': '48f1715bba8b10ef8f9d3acdb895f34b805f6814df93b4aef8f68d58cc1016e2',
}
_7z_actual_hashes = {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in _7z_hash_paths if (ROOT / rel).is_file()}
if not (_7z_version_match and _7z_version_match.group(1) == '26.06'):
    raise SystemExit('7-Zip Extra release metadata must identify version 26.06')
for _rel in _7z_hash_paths:
    _pattern = rf'(?m)^SHA-256 \({re.escape(_rel)}\): ([0-9a-f]{{64}})$'
    _match = re.search(_pattern, _7z_metadata)
    if not (_match and _rel in _7z_actual_hashes and _match.group(1) == _7z_actual_hashes[_rel] == _7z_expected_hashes[_rel]):
        raise SystemExit(f'7-Zip Extra SHA-256 mismatch for {_rel}')
if '7-Zip Extra 26.06' not in (ROOT / 'LICENSES' / '7ZIP_EXTRA_README.txt').read_text(encoding='utf-8'):
    raise SystemExit('Upstream 7-Zip Extra README is missing/malformed')
_runtime_manifest = _generated_licenses / 'RUNTIME_BUILD_MANIFEST.txt'
_runtime_manifest.write_text(
    'BlackBoxEmu V2.0 ONEFILE runtime dependency manifest\n'
    'Target: Windows x64\n'
    f'Python: {sys.version.split()[0]} ({platform.architecture()[0]})\n'
    f'PyQt binding: {PYQT_VERSION_STR}\n'
    f'Qt runtime: {QT_VERSION_STR}\n'
    f'Qt license source mode: {_qt_license_source_mode}\n'
    'Qt runtime DLL inventory (installed source tree):\n'
    + ''.join(f'  {p.relative_to(_qt_root).as_posix()}\n' for p in sorted(_qt_root.rglob('*.dll')))
    + 'SDL2 native runtime: 2.32.10\n'
    f'SDL2 upstream commit: {_sdl_commit_match.group(1)}\n'
    f'SDL2.dll SHA-256: {_sdl_actual_hash}\n'
    f'SDL2 input archive SHA-256: {_sdl_input_hash_match.group(1)}\n'
    '7-Zip Extra: 26.06\n'
    + ''.join(f'{rel}: {digest}\n' for rel, digest in sorted(_7z_actual_hashes.items()))
    + ''.join(f'{name}: {version}\n' for name, version in sorted(_actual_packages.items())),
    encoding='utf-8', newline='\n',
)
datas.append((str(_runtime_manifest), 'LICENSES'))

hiddenimports = [
    'PyQt5.QtOpenGL',
    'PyQt5.QtWidgets',
]

block_cipher = None
a = Analysis(
    [str(ROOT / 'main.py')], pathex=[str(ROOT)], binaries=binaries, datas=datas,
    hiddenimports=hiddenimports, hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['tkinter'], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [], name='BlackBoxEmu',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=False, argv_emulation=False,
    uac_admin=False, icon=str(ROOT / 'BlackBoxEmu_Logo.ico'),
    version=str(ROOT / 'version_info.txt'),
)
