BlackBoxEmu V2.0 — local runtime core payloads

This public GitHub repository intentionally contains source code and metadata only.
No runtime DLL/EXE files are tracked here.

For a local Windows x64 application build, provide these files from their permitted
upstream distributions at the exact paths below:
  genesis_plus_gx_libretro.dll
  bsnes_libretro.dll
  nestopia_libretro.dll
  mgba_libretro.dll

Place them in this cores/ directory. bridge_wrapper.dll is compiled locally from
../bridge.c by rebuild_video_bridge.bat or build_blackbox_exe.bat.

Expected core hashes are recorded in ../config/core_manifest.json. These hashes
identify bytes; they are not source code or a substitute for upstream license terms.
See LICENSES/SOURCE_REVISION_REGISTER_RU.txt and release/SOURCE_ACCESS_2026-12-01_RU.txt.
