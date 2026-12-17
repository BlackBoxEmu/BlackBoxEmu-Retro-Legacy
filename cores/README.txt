BLACKBOXEMU V2.0.1 — LOCAL LIBRETRO CORES
This public source-only repository intentionally does not include native DLL files.

For a full Windows x64 build, obtain compatible licensed Libretro core DLLs and place
them here with these exact filenames:
  genesis_plus_gx_libretro.dll
  bsnes_libretro.dll
  nestopia_libretro.dll
  mgba_libretro.dll

Use the checkpoint baseline versions and the update procedure in README.md /
build/release/CORE_UPDATE_WORKFLOW_RU.txt. Newer compatible x64 cores are permitted
after API/ABI, regression, provenance and license review. The bridge_wrapper.dll
is generated locally from bridge.c by build_blackbox_exe.bat; do not download it.
