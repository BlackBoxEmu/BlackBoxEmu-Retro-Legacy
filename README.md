# BlackBoxEmu Retro Legacy V2.0.1

**BlackBoxEmu** is a Windows x64 desktop frontend for classic game systems, built with Python, PyQt5/Qt, SDL2 and Libretro cores.

This repository is the **GitHub source-only publication** of `BlackBoxEmu_V2.0.1_CORE_REFRESH_READY`, dated **2026-12-18**. It contains the application source, build recipe, project resources, license notices, baseline binary inventory and regression tests. It intentionally does **not** contain native runtime DLLs or executable binaries.

Russian project/build notes: [`README_RU.txt`](README_RU.txt) and [`START_HERE_RU.txt`](START_HERE_RU.txt).

## Repository contents

- Application source: `main.py`, `core_catalog.py`, `gui/` and `bridge.c`
- UI resources: `config/`, `shaders/`, logo and icon assets
- Windows x64 build recipe: `build_blackbox_exe.bat`, `build_blackbox_exe.spec`, `requirements-build.txt`
- Native bridge build helper: `rebuild_video_bridge.bat` and `tools/rebuild_native_bridge.py`
- Regression suite: `tools/test_*.py` (90 test scripts in this checkpoint)
- License texts, copyright notices and upstream source/revision references: `LICENSES/`
- Baseline SHA-256 inventory: [`build/release/BINARY_SHA256.txt`](build/release/BINARY_SHA256.txt); replaceable Libretro core hashes are also held in `config/core_manifest.json`
- Source-only validation: `verify_source_only.bat` / `tools/source_only_preflight.py`

## Runtime binaries intentionally excluded

The following native files must be supplied locally for a full Windows x64 build. The versions below are the verified baselines associated with this checkpoint, not a claim that they are the latest upstream releases or permanent minimum versions. The GitHub repository intentionally omits these files. Newer upstream releases may be adopted only after compatibility, provenance, licensing and hash records are deliberately revalidated and updated; see **Adopting newer upstream releases** below.

| Component | Purpose | Verified checkpoint baseline / update policy | Required local file(s) |
|---|---|---|---|
| Genesis Plus GX Libretro core | Sega Mega Drive/Genesis, Master System, Game Gear and Sega CD emulation | **v1.7.4 baseline** · later compatible x64 Libretro releases are accepted after regression checks; upstream commit `b7e79b3` identifies this checkpoint | `cores/genesis_plus_gx_libretro.dll` |
| bsnes Libretro core | SNES/Super Famicom, Super Game Boy, BS-X and Sufami Turbo | **115.1 baseline** · later compatible x64 Libretro releases are accepted after regression checks; source anchor `78474e5`* identifies this checkpoint | `cores/bsnes_libretro.dll` |
| Nestopia Libretro core | NES/Famicom, Famicom Disk System and NSF playback | **2.0.0 baseline** · later compatible x64 Libretro releases are accepted after regression checks; upstream commit `b9fdc9c` identifies this checkpoint | `cores/nestopia_libretro.dll` |
| mGBA Libretro core | Game Boy, Game Boy Color and Game Boy Advance | **0.11-212 baseline** · later compatible x64 Libretro releases are accepted after regression checks; upstream commit `7a12d6d` identifies this checkpoint | `cores/mgba_libretro.dll` |
| SDL2 x64 runtime | Windowing, video, audio and input/controller backend | **2.32.10** | `SDL2.dll` |
| 7-Zip Extra x64 | 7z archive support and bundled console/archive engine | **26.06** | `tools/7z/7za.exe`, `tools/7z/7za.dll`, `tools/7z/7zxa.dll` |
| UnRAR x64 | RAR archive extraction backend | **7.23.0** | `tools/unrar/UnRAR64.dll` |
| BlackBoxEmu Native Bridge | C bridge between the frontend and the Libretro core API; rebuilt for each release build | **Built from this checkpoint's `bridge.c`** · 51 required exports | Generated locally as `cores/bridge_wrapper.dll`; do not download or commit it |

*The bsnes DLL reports version 115.1 and its source anchor is recorded in [`LICENSES/SOURCE_REVISION_REGISTER_RU.txt`](LICENSES/SOURCE_REVISION_REGISTER_RU.txt). The DLL does not embed a Git commit ID, so the exact source-to-binary match is **not claimed as independently proven**.

The four Libretro core versions and upstream revisions are documented in `LICENSES/SOURCE_REVISION_REGISTER_RU.txt` and the historical source index [`build/release/SOURCE_ACCESS_2026-12-01_RU.txt`](build/release/SOURCE_ACCESS_2026-12-01_RU.txt). SDL2 and 7-Zip upstream release details remain in their component metadata/notices under `LICENSES/`; UnRAR's license and provenance caveat remain in `LICENSES/UNRAR_LICENSE.txt`.

Exact baseline SHA-256 values and file sizes for all supplied PE files are recorded in [`build/release/BINARY_SHA256.txt`](build/release/BINARY_SHA256.txt). The four Libretro core hashes and Native Bridge hash are refreshed automatically by the ordinary Windows build and mirrored in `config/core_manifest.json`. SDL2, UnRAR and 7-Zip are protected pinned dependencies and are **not** silently re-hashed when replaced. A SHA-256 identifies exact bytes; it does not by itself prove a binary's upstream origin.

### Adopting newer upstream releases

For the four Libretro cores only, the versions in the table identify the binaries/source revisions used as the verified reference for this checkpoint. They are **not** permanent pins or minimum-version limits: a newer upstream core release may be used when its x64 build preserves the Libretro API/ABI expected by BlackBoxEmu and passes the project regression checks. A higher version number alone does not establish compatibility. SDL2, UnRAR and 7-Zip remain protected by exact baseline identity checks.

- **Libretro cores (Genesis Plus GX, bsnes, Nestopia and mGBA):** use the listed versions as checkpoint baselines, not as a ceiling. Newer x64 releases are allowed when they retain the expected Libretro API/ABI and pass the project regression suite. Keep the same required DLL filenames/paths. The ordinary `build_blackbox_exe.bat` automatically refreshes the four core SHA-256 values; it does not prove compatibility, upstream origin or license compliance. When adopting a newer core, update its version/commit and applicable license/provenance information in the existing source-revision records.
- **SDL2:** `2.32.10` is the checkpoint baseline. A later SDL2 release may be adopted only after checking x64 architecture, required exports and actual video/audio/input behavior, then updating the expected version, source commit, SHA-256 and export inventory in `tools/release_preflight.py`, the baseline size/hash in `tools/runtime_dependency_inventory.py` and `build/release/BINARY_SHA256.txt`, and the existing SDL2 metadata. SDL3 is a separate migration, not a drop-in SDL2 update.
- **7-Zip Extra:** `26.06` is the checkpoint baseline. A newer release may be adopted only by taking `7za.exe`, `7za.dll` and `7zxa.dll` together from the **same x64 release**, then updating the version/identity checks, sizes and hashes in `tools/runtime_dependency_inventory.py`, `tools/release_preflight.py`, `build/release/BINARY_SHA256.txt` and the existing `LICENSES/7ZIP_EXTRA_*` metadata/notices. Re-run archive regression tests.
- **UnRAR:** `7.23.0` is the checkpoint baseline. A newer x64 DLL may be adopted only after confirming compatibility with the UnRAR API used by the application and reviewing the new release's license/provenance. Update its size/SHA-256 pin in `tools/runtime_dependency_inventory.py` and `build/release/BINARY_SHA256.txt`, refresh the version/provenance notice and run RAR extraction tests.

**Important:** SDL2, UnRAR and 7-Zip Extra are intentionally protected by exact size/SHA-256 identity checks. Simply overwriting one of those files with a newer DLL will make the normal build stop. This is deliberate: a maintainer must explicitly approve the new release and refresh its identity records. The four Libretro core hashes are refreshed automatically, but the newer core still has to pass compatibility and license review.

The Qt/PyQt runtime modules are provided by the pinned Python build environment and collected by PyInstaller from `requirements-build.txt`; they are not additional hand-staged files in the table above.

Empty runtime folders are represented by tracked README placeholders. The repository does not automatically download these files. Obtain or build them lawfully from their respective upstream sources and preserve the applicable license conditions before redistribution.

## Build on Windows x64

1. Clone or download this repository and keep its directory structure intact.
2. Prepare Windows 10/11 x64 with Python 3.13 x64 (preferred; Python 3.14 x64 is the documented fallback), the Python Launcher, MinGW-w64 GCC x64 on `PATH`, and the dependencies pinned in `requirements-build.txt`.
3. Obtain the runtime files listed above from their upstream sources or build them from the corresponding upstream source under the terms of their licenses. Place them at the exact paths in the table. `cores/bridge_wrapper.dll` is generated by the build. Do not fetch a bridge DLL separately.
4. Install the Python dependencies in your prepared environment, for example:

   ```bat
   py -3.13 -m pip install -r requirements-build.txt
   ```

5. Run `build_blackbox_exe.bat` from the repository root. This is the ordinary and only main application-build BAT. It checks dependencies, rebuilds the native bridge from `bridge.c`, validates its exports, refreshes the replaceable core/bridge hashes and asks PyInstaller to produce `dist\BlackBoxEmu.exe` (ONEFILE). It does not download or install native runtime files.
6. Run the resulting EXE on a clean Windows x64 system and perform a runtime smoke test before redistributing it.

Run `verify_source_only.bat` before staging native binaries to validate the public repository layout. Run `verify_project.bat` after all required native runtime files have been staged to run the full project audit and regression suite. A source-only clone is not a ready-to-run binary bundle: the local runtime files listed above must be placed before a full Windows build. The regular builder remains strict and stops if required native payloads are absent or protected runtime files do not match their approved size/SHA-256 identities. Newer protected runtime releases require an explicit pin refresh as described above.

## License and project identity

The original BlackBoxEmu source code and original project assets are distributed under GNU GPLv3; see [`LICENSE`](LICENSE) and the detailed notices under `LICENSES/`. Third-party runtime components and Libretro cores retain their individual upstream licenses and notices. Keep the complete `LICENSES/` directory when redistributing source or binaries and follow all applicable GPL/MPL/LGPL obligations, including the Qt/PyQt relinking guidance for the ONEFILE build.

BlackBoxEmu is a free, non-commercial retro-emulation frontend. The user must obtain ROM images and BIOS files lawfully; none are included in this repository.

## Release metadata

- Application version: **2.0.1.0** (BlackBoxEmu Retro Legacy V2.0.1)
- GitHub source-only package date: **18.12.2026**
- Independent Libretro contract/release line: **2.0**
- Target: Windows x64 PyInstaller ONEFILE
