# BlackBoxEmu Retro Legacy V2.0

**BlackBoxEmu** is a Windows x64 desktop frontend for classic game systems, built with Python, PyQt5/Qt, SDL2 and Libretro cores.

This repository is the public source-code publication for the BlackBoxEmu V2.0 `RELEASE FINISH` snapshot dated **2026-12-01**. It contains the application source, build recipe, project resources, release notices and regression tests. Internal project-planning notes and release-audit reports are not part of the public tree.

Russian instructions: [`README_RU.txt`](README_RU.txt) and [`START_HERE_RU.txt`](START_HERE_RU.txt).

## Repository contents

- Application source: `main.py`, `core_catalog.py`, `gui/` and `bridge.c`
- UI resources: `config/`, `shaders/`, logo and icon assets
- Windows x64 ONEFILE build recipe: `build_blackbox_exe.bat`, `build_blackbox_exe.spec`, `requirements-build.txt`
- The four supported root launchers: `build_blackbox_exe.bat`, `rebuild_video_bridge.bat`, `verify_project.bat`, `run_full_diagnostics.bat`
- Regression suite: `tools/test_*.py` (86 scripts in this release snapshot)
- License texts, copyright/brand notices and upstream source/revision references: `LICENSES/`
- Static SHA-256 and source-access sidecars: `release/`; canonical core hashes: `config/core_manifest.json`

The `build/` directory is deliberately not shipped as a static project folder. The BAT launchers create it only when needed for project-local compiler scratch files and diagnostic/build logs. The versioned release manifests are stored in `release/`.

## Runtime binaries

The GitHub source repository does not track third-party runtime binaries. `.gitignore` excludes `*.dll`, `*.exe` and related native build outputs. The source regression suite can run without these files; the Windows ONEFILE builder cannot. A local build-ready copy must have the following runtime files at their exact paths before running `build_blackbox_exe.bat`:

| Required file | Repository-relative path |
|---|---|
| Genesis Plus GX Libretro core | `cores/genesis_plus_gx_libretro.dll` |
| bsnes Libretro core | `cores/bsnes_libretro.dll` |
| Nestopia Libretro core | `cores/nestopia_libretro.dll` |
| mGBA Libretro core | `cores/mgba_libretro.dll` |
| Native bridge (rebuilt from `bridge.c`) | `cores/bridge_wrapper.dll` |
| SDL2 x64 runtime | `SDL2.dll` |
| 7-Zip Extra x64 files | `tools/7z/7za.exe`, `tools/7z/7za.dll`, `tools/7z/7zxa.dll` |
| UnRAR x64 runtime | `tools/unrar/UnRAR64.dll` |

Obtain or build these components from permitted upstream sources and observe their own licenses. The repository does not automatically download them. See `LICENSES/SOURCE_REVISION_REGISTER_RU.txt`, `LICENSES/SOURCE_REVISION_MANIFEST.json` and `release/SOURCE_ACCESS_2026-12-01_RU.txt` for references and provenance notes. A SHA-256 digest identifies binary bytes; it does not replace corresponding source code or license obligations.

## Build on Windows x64

1. Extract/clone the project to a permanent writable folder. Do not run it directly from a ZIP, WinRAR or a temporary directory.
2. Prepare Windows x64 with Python 3.13 x64 (preferred; Python 3.14 x64 is the documented fallback), MinGW-w64 GCC x64 on `PATH`, and the dependencies pinned in `requirements-build.txt`.
3. Restore the runtime files listed above if they are absent from your local copy.
4. Install the Python dependencies in the prepared environment, for example:

   ```bat
   py -3.13 -m pip install -r requirements-build.txt
   ```

5. Run `verify_project.bat` to execute the 86 source regression scripts and source-only release preflight. When a complete local runtime payload is present, the audit also checks the actual native binary hashes and PE exports. Then run `build_blackbox_exe.bat`. The builder does not download or install software: it requires the local runtime files listed above, rebuilds the native bridge from `bridge.c`, validates exports, refreshes the applicable hashes and asks PyInstaller to produce `dist\BlackBoxEmu.exe` (ONEFILE).
6. Run the resulting EXE on a clean Windows x64 system and perform a runtime smoke test before redistributing it.

Use `rebuild_video_bridge.bat` only when you need to rebuild the native bridge separately. `run_full_diagnostics.bat` is an opt-in runtime diagnostics launcher; its logs are stored under the generated `build/logs/` folder.

## License and project identity

The original BlackBoxEmu source code and original project materials, except files explicitly identified as third-party, are licensed under **GNU GPL v3.0**. The full license is available in [`LICENSE`](LICENSE) and `LICENSES/GPL-3.0.txt`. Third-party code and assets retain their own licenses and notices in `LICENSES/`.

GPLv3 permits redistribution, modification and forks of GPL-covered source under its terms. It does not relicense third-party components. In particular, review `LICENSES/GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt` before obtaining or redistributing that core.

The BlackBoxEmu name and logo identify this project. The brand notice does not prohibit GPL-compliant forks or renaming; modified forks must not falsely claim to be the unmodified official BlackBoxEmu release or imply endorsement. See `LICENSES/BLACKBOXEMU_COPYRIGHT_NOTICE.txt` and `LICENSES/BLACKBOXEMU_TRADEMARK_NOTICE.txt`.

## Contributing and reporting issues

Preserve copyright and license notices. For bug reports, include the project version, Windows version, exact reproduction steps and relevant logs. Remove local paths, account names, ROM/BIOS details and other private information before posting.

---

**Source snapshot:** BlackBoxEmu V2.0 `RELEASE FINISH`, 2026-12-01.
