#!/usr/bin/env python3
"""Static integration checks for the SDL2 WASAPI Shared bridge path.

These checks verify source/build wiring only. Actual endpoint playback and
fallback behavior still require Windows runtime testing with audio hardware.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "bridge.c").read_text(encoding="utf-8")
CHECKER = (ROOT / "tools" / "check_native_bridge_exports.py").read_text(encoding="utf-8")
BUILD_BAT = (ROOT / "build_blackbox_exe.bat").read_text(encoding="utf-8")
REBUILD_BAT = (ROOT / "rebuild_video_bridge.bat").read_text(encoding="utf-8")


class WasapiSharedIntegrationTests(unittest.TestCase):
    def test_wasapi_is_explicitly_selected_as_primary_driver(self):
        self.assertIn('sdl_audio_init("wasapi")', SOURCE)
        self.assertIn('_stricmp(driver, "wasapi") != 0', SOURCE)
        self.assertIn('backend=WASAPI Shared', SOURCE)

    def test_sdl_queue_api_uses_signed_16_bit_stereo_and_bounded_queue(self):
        self.assertIn("SDL_AUDIO_S16LSB_BB 0x8010u", SOURCE)
        self.assertIn("desired.channels = AUDIO_CHANNELS", SOURCE)
        self.assertIn("sdl_queue_audio(audio_sdl_device", SOURCE)
        self.assertIn("audio_queue_capacity_frames()", SOURCE)
        self.assertIn("sdl_get_queued_audio_size(audio_sdl_device)", SOURCE)

    def test_legacy_waveout_is_only_fallback(self):
        self.assertIn("audio_try_wasapi_shared()", SOURCE)
        self.assertIn("AUDIO_BACKEND_WAVEOUT_FALLBACK", SOURCE)
        self.assertIn("waveOutOpen(&audio_out, WAVE_MAPPER", SOURCE)
        self.assertIn("Both WASAPI Shared and waveOut fallback failed", SOURCE)

    def test_runtime_wasapi_failure_switches_to_waveout_once_per_process(self):
        self.assertIn('GetProcAddress(audio_sdl_module, "SDL_GetAudioDeviceStatus")', SOURCE)
        self.assertIn("SDL_AUDIO_PLAYING_BB", SOURCE)
        self.assertIn("audio_switch_wasapi_to_waveout_unlocked(\"SDL audio device stopped or paused\")", SOURCE)
        self.assertIn("audio_wasapi_runtime_failed = true", SOURCE)
        self.assertIn("!audio_wasapi_runtime_failed && audio_try_wasapi_shared()", SOURCE)

    def test_queue_error_releases_submit_lock_before_runtime_reopen(self):
        submit = SOURCE.split("static size_t audio_submit_slot(int slot, size_t frames)", 1)[1].split("static unsigned audio_queue_limit", 1)[0]
        queue_error = submit.split("if (sdl_queue_audio(audio_sdl_device, audio_data[slot], bytes) != 0)", 1)[1].split("else", 1)[0]
        self.assertLess(queue_error.index("ReleaseSRWLockExclusive(&audio_submit_lock)"),
                        queue_error.index("audio_switch_wasapi_to_waveout_unlocked"))
        self.assertIn("The failed queue call's chunk is dropped once", queue_error)
        self.assertIn("return 0", queue_error)

    def test_runtime_status_check_precedes_queue_full_early_return(self):
        slot_picker = SOURCE.split("static int audio_find_free_slot(void)", 1)[1].split("static void audio_apply_volume", 1)[0]
        self.assertLess(slot_picker.index("sdl_get_audio_device_status"),
                        slot_picker.index("if (queued >= audio_queue_capacity_frames())"))

    def test_audio_shutdown_releases_sdl_device_without_quitting_global_sdl(self):
        self.assertIn("sdl_clear_queued_audio(audio_sdl_device)", SOURCE)
        self.assertIn("sdl_close_audio_device(audio_sdl_device)", SOURCE)
        self.assertIn("sdl_audio_quit()", SOURCE)
        self.assertNotIn("sdl_quit(", SOURCE.lower())
        self.assertIn("audio_resolve_bundled_sdl_path", SOURCE)
        self.assertIn("GetModuleHandleExW(", SOURCE)
        self.assertIn("LoadLibraryW(sdl_path)", SOURCE)
        self.assertNotIn('GetModuleHandleW(L"SDL2.dll")', SOURCE)
        self.assertNotIn('LoadLibraryW(L"SDL2.dll")', SOURCE)
        self.assertIn("audio_sdl_module_owned", SOURCE)

    def test_old_bridge_dll_forces_rebuild_via_backend_sentinel(self):
        self.assertIn('"get_audio_backend_name"', CHECKER)
        self.assertIn("get_audio_backend_name(void)", SOURCE)

    def test_test_tone_serializes_device_open_and_queue_access(self):
        body = SOURCE.split("void test_audio(void)", 1)[1].split("__declspec(dllexport)", 1)[0]
        self.assertLess(body.index("AcquireSRWLockExclusive(&audio_lifecycle_lock)"),
                        body.index("audio_is_open()"))
        self.assertNotIn("audio_open(requested_audio_rate)", body)

    def test_partial_wasapi_queue_acceptance_does_not_reprocess_filtered_samples(self):
        body = SOURCE.split("if (native_audio_rate == audio_rate)", 1)[1].split("size_t produced = 0;", 1)[0]
        self.assertIn("if (accepted < chunk)", body)
        self.assertIn("audio_frames_dropped += (unsigned long long)(frames - submitted);", body)
        self.assertIn("break;", body)

    def test_build_pipeline_includes_wasapi_integration_regression(self):
        self.assertIn(r"tools\test_wasapi_shared_audio.py", BUILD_BAT)

    def test_direct_rebuild_verifies_exports_before_refreshing_hashes(self):
        self.assertIn(r"tools\check_native_bridge_exports.py", REBUILD_BAT)
        self.assertLess(REBUILD_BAT.index("check_native_bridge_exports.py"),
                        REBUILD_BAT.index(r"tools\update_release_hashes.py"))
        self.assertIn("get_audio_backend_name", REBUILD_BAT)

    def test_release_build_always_recompiles_bridge_after_source_changes(self):
        build_gate = BUILD_BAT.split("echo [CHECK] Verifying native bridge exports against the current source...", 1)[1].split("\n:bridge_auto_rebuild\n", 1)[0]
        self.assertIn("if errorlevel 1 goto :bridge_auto_rebuild", build_gate)
        self.assertIn("goto :bridge_auto_rebuild", build_gate)
        self.assertIn("implementation changes are not hidden by an unchanged export set", BUILD_BAT)

    def test_audio_backend_and_rebuild_entrypoint_are_present_in_source(self):
        self.assertIn("WASAPI Shared", SOURCE)
        self.assertIn("waveOut", SOURCE)
        self.assertTrue((ROOT / "rebuild_video_bridge.bat").is_file())

    def test_existing_live_audio_options_still_have_exported_setters(self):
        names = (
            "configure_audio", "set_audio_buffer_size", "set_audio_latency",
            "set_audio_buffer_sync", "set_audio_volume", "set_audio_mute",
            "set_audio_rate", "set_audio_stereo_separation", "set_audio_channels",
            "set_audio_fm_psg_balance", "set_audio_filter", "test_audio",
        )
        for name in names:
            self.assertRegex(SOURCE, rf"__declspec\(dllexport\)\s+[^;{{}}]+\b{name}\s*\(")


if __name__ == "__main__":
    unittest.main(verbosity=2)
