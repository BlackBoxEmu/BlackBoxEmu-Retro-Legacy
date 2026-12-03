# BlackBoxEmu Retro Legacy V2.0

**BlackBoxEmu** is a Windows x64 desktop frontend for classic game systems, built with Python, PyQt5/Qt, SDL2 and Libretro cores.

This repository is the **source-code publication** for the BlackBoxEmu V2.0 `RELEASE FINISH` snapshot dated **2026-12-01**. It contains the application source, build recipe, project resources, license notices and regression tests. Internal project-planning and release-audit notes are not part of this public repository. It does **not** contain runtime DLLs or executable binaries.

Russian project/build notes: [`README_RU.txt`](README_RU.txt) and [`START_HERE_RU.txt`](START_HERE_RU.txt).

## Repository contents

- Application source: `main.py`, `core_catalog.py`, `gui/` and `bridge.c`
- UI resources: `config/`, `shaders/`, logo and icon assets
- Windows x64 build recipe: `build_blackbox_exe.bat`, `build_blackbox_exe.spec`, `requirements-build.txt`
- Native bridge build helper: `rebuild_video_bridge.bat` and `tools/rebuild_native_bridge.py`
- Regression suite: `tools/test_*.py` (89 test scripts in this release snapshot)
- License texts, copyright notices and upstream source/revision references: `LICENSES/`
- SHA-256 reference manifests: `config/core_manifest.json` and `release/`

## Runtime binaries intentionally excluded

To keep this repository source-focused and avoid publishing third-party runtime binaries, the following files are not tracked here. The release builder expects them at these paths after you have obtained or built them lawfully:

| Required file | Repository-relative path |
|---|---|
| Genesis Plus GX Libretro core | `cores/genesis_plus_gx_libretro.dll` |
| bsnes Libretro core | `cores/bsnes_libretro.dll` |
| Nestopia Libretro core | `cores/nestopia_libretro.dll` |
| mGBA Libretro core | `cores/mgba_libretro.dll` |
| SDL2 x64 runtime | `SDL2.dll` |
| 7-Zip Extra x64 files | `tools/7z/7za.exe`, `tools/7z/7za.dll`, `tools/7z/7zxa.dll` |
| UnRAR x64 runtime | `tools/unrar/UnRAR64.dll` |

`cores/bridge_wrapper.dll` is rebuilt by the release build process from the included `bridge.c`; it is not stored in Git. Empty runtime folders are represented by small README placeholders. See `LICENSES/SOURCE_REVISION_REGISTER_RU.txt`, `build/release/SOURCE_ACCESS_2026-12-01_RU.txt` and `LICENSES/SOURCE_REVISION_MANIFEST.json` for pinned upstream source references and recorded hashes.

**Important:** a SHA-256 value identifies a particular binary; it does not replace the corresponding source code, build materials or license notices required when you redistribute a third-party binary. The repository does not automatically download these files.

## Build on Windows x64

1. Clone or download this repository and keep its directory structure intact.
2. Prepare Windows 10/11 x64 with Python 3.13 x64 (preferred; Python 3.14 x64 is the documented fallback), the Python Launcher, MinGW-w64 GCC x64 on `PATH`, and the dependencies pinned in `requirements-build.txt`.
3. Obtain the runtime files listed above from their upstream sources or build them from the corresponding upstream source under the terms of their licenses. Place them at the exact paths in the table.
4. Install the Python dependencies in your prepared environment, for example:

   ```bat
   py -3.13 -m pip install -r requirements-build.txt
   ```

5. Run `build_blackbox_exe.bat` from the repository root. The script does not download or install software. It runs the release gates, rebuilds the native bridge from `bridge.c`, validates its exports, refreshes the applicable hashes and asks PyInstaller to produce `dist\BlackBoxEmu.exe` (ONEFILE).
6. Run the resulting EXE on a clean Windows x64 system and perform a runtime smoke test before redistributing it.

The repository includes 89 regression test scripts. Run `verify_project.bat` to execute the source-only audit and regression suite. The Windows ONEFILE builder also runs the full regression suite before packaging. A source-only clone is not a ready-to-run binary bundle: the untracked runtime files listed above must be placed locally before building.

## License and project identity

The original BlackBoxEmu source code and original project materials, except files explicitly identified as third-party, are licensed under **GNU GPL v3.0**. The complete license is available at [`LICENSE`](LICENSE). Third-party code and assets retain their own licenses and notices in `LICENSES/`.

GPLv3 permits redistribution, modification, forks and commercial use of the GPL-covered original project code, subject to GPLv3. It does not relicense third-party components. In particular, the Genesis Plus GX license notice in `LICENSES/GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt` documents separate conditions for that core when its binary or covered material is obtained or redistributed. This source repository does not include that core binary. Review the applicable upstream terms before including any third-party runtime component in a build or distribution.

The BlackBoxEmu name and logo identify this project. The project notice does not prohibit GPL-compliant forks or renaming; modified forks must not falsely claim to be the unmodified official BlackBoxEmu release or imply endorsement. See `LICENSES/BLACKBOXEMU_COPYRIGHT_NOTICE.txt` and `LICENSES/BLACKBOXEMU_TRADEMARK_NOTICE.txt`.

## Contributing and reporting issues

Preserve copyright and license notices. For bug reports, include the project version, Windows version, exact steps to reproduce and relevant logs; remove personal paths, account names, ROM/BIOS data and other private information before posting.

---

**Source snapshot:** BlackBoxEmu V2.0 `RELEASE FINISH`, 2026-12-01.
