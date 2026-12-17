// BlackBoxEmu - Libretro bridge
// Shared native frontend bridge for Genesis Plus GX, the standard core and bsnes.
// Controller profiles are applied by gui/bridge.py after successful native init;
// the wrapper must never force Genesis-specific device 513 into non-Genesis cores.

#include <windows.h>
#include <mmsystem.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdarg.h>
#include <wchar.h>

#pragma comment(lib, "winmm.lib")

/* SDL2 provides the mature Windows WASAPI shared-mode driver. Resolve the
   audio API dynamically so bridge_wrapper.dll keeps no new link-time dependency. */
typedef uint32_t SDL_AudioDeviceID_BB;
typedef uint16_t SDL_AudioFormat_BB;
typedef uint8_t SDL_Uint8_BB;
typedef uint16_t SDL_Uint16_BB;
typedef uint32_t SDL_Uint32_BB;
typedef void (__cdecl *SDL_AudioCallback_BB)(void *, SDL_Uint8_BB *, int);
typedef struct SDL_AudioSpec_BB {
    int freq;
    SDL_AudioFormat_BB format;
    SDL_Uint8_BB channels;
    SDL_Uint8_BB silence;
    SDL_Uint16_BB samples;
    SDL_Uint16_BB padding;
    SDL_Uint32_BB size;
    SDL_AudioCallback_BB callback;
    void *userdata;
} SDL_AudioSpec_BB;

typedef int (__cdecl *SDL_AudioInit_BB)(const char *);
typedef void (__cdecl *SDL_AudioQuit_BB)(void);
typedef const char * (__cdecl *SDL_GetCurrentAudioDriver_BB)(void);
typedef int (__cdecl *SDL_GetNumAudioDevices_BB)(int);
typedef const char * (__cdecl *SDL_GetAudioDeviceName_BB)(int, int);
typedef SDL_AudioDeviceID_BB (__cdecl *SDL_OpenAudioDevice_BB)(const char *, int, const SDL_AudioSpec_BB *, SDL_AudioSpec_BB *, int);
typedef void (__cdecl *SDL_CloseAudioDevice_BB)(SDL_AudioDeviceID_BB);
typedef void (__cdecl *SDL_PauseAudioDevice_BB)(SDL_AudioDeviceID_BB, int);
typedef int (__cdecl *SDL_QueueAudio_BB)(SDL_AudioDeviceID_BB, const void *, SDL_Uint32_BB);
typedef SDL_Uint32_BB (__cdecl *SDL_GetQueuedAudioSize_BB)(SDL_AudioDeviceID_BB);
typedef int (__cdecl *SDL_GetAudioDeviceStatus_BB)(SDL_AudioDeviceID_BB);
typedef void (__cdecl *SDL_ClearQueuedAudio_BB)(SDL_AudioDeviceID_BB);
typedef const char * (__cdecl *SDL_GetError_BB)(void);

#define SDL_AUDIO_S16LSB_BB 0x8010u
#define SDL_AUDIO_PLAYING_BB 1

typedef void (*retro_init_t)(void);
typedef void (*retro_run_t)(void);
typedef bool (*retro_load_game_t)(const void*);
typedef void (*retro_unload_game_t)(void);
typedef void (*retro_deinit_t)(void);
typedef void (*retro_set_controller_port_device_t)(unsigned, unsigned);
typedef void (*retro_get_system_av_info_t)(void*);
typedef void (*retro_cheat_reset_t)(void);
typedef void (*retro_cheat_set_t)(unsigned, bool, const char*);

typedef void (*retro_set_environment_t)(bool (*)(unsigned, void*));
typedef void (*retro_set_video_refresh_t)(void (*)(const void*, unsigned, unsigned, size_t));
typedef void (*retro_set_audio_sample_batch_t)(size_t (*)(const int16_t*, size_t));
typedef void (*retro_set_input_poll_t)(void (*)(void));
typedef void (*retro_set_input_state_t)(int16_t (*)(unsigned, unsigned, unsigned, unsigned));

typedef struct {
    void (*log)(int, const char*, ...);
} retro_log_callback;

typedef struct {
    const char* path;
    const void* data;
    size_t size;
    const char* meta;
} retro_game_info;

typedef struct {
    bool (*set_eject_state)(bool);
    bool (*get_eject_state)(void);
    unsigned (*get_image_index)(void);
    bool (*set_image_index)(unsigned);
    unsigned (*get_num_images)(void);
    bool (*replace_image_index)(unsigned, const retro_game_info*);
    bool (*add_image_index)(void);
} retro_disk_control_callback;

typedef struct {
    bool (*set_eject_state)(bool);
    bool (*get_eject_state)(void);
    unsigned (*get_image_index)(void);
    bool (*set_image_index)(unsigned);
    unsigned (*get_num_images)(void);
    bool (*replace_image_index)(unsigned, const retro_game_info*);
    bool (*add_image_index)(void);
    bool (*set_initial_image)(unsigned, const retro_game_info*);
    bool (*get_image_path)(unsigned, char*, size_t);
    bool (*get_image_label)(unsigned, char*, size_t);
} retro_disk_control_ext_callback;


typedef struct {
    unsigned base_width;
    unsigned base_height;
    unsigned max_width;
    unsigned max_height;
    float aspect_ratio;
} retro_game_geometry;

typedef struct {
    double fps;
    double sample_rate;
} retro_system_timing;

typedef struct {
    retro_game_geometry geometry;
    retro_system_timing timing;
} retro_system_av_info;

/* Libretro constants */
#define RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY 9
#define RETRO_ENVIRONMENT_SET_PIXEL_FORMAT 10
#define RETRO_ENVIRONMENT_GET_CAN_DUPE 3
#define RETRO_ENVIRONMENT_GET_LOG_INTERFACE 27
#define RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY 31
#define RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS 11
#define RETRO_ENVIRONMENT_SET_CONTROLLER_INFO 35
#define RETRO_ENVIRONMENT_SET_GEOMETRY 37
#define RETRO_ENVIRONMENT_EXPERIMENTAL 0x10000u
#define RETRO_ENVIRONMENT_GET_INPUT_BITMASKS 51u
#define RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE 13
#define RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION 57
#define RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE 58

#define RETRO_PIXEL_FORMAT_0RGB1555 0
#define RETRO_PIXEL_FORMAT_XRGB8888 1
#define RETRO_PIXEL_FORMAT_RGB565   2

#define RETRO_DEVICE_NONE 0
#define RETRO_DEVICE_JOYPAD 1
#define RETRO_DEVICE_MOUSE 2
#define RETRO_DEVICE_KEYBOARD 3
#define RETRO_DEVICE_LIGHTGUN 4
#define RETRO_DEVICE_ANALOG 5
#define RETRO_DEVICE_POINTER 6
#define RETRO_DEVICE_MASK 0xFFu
#define RETRO_DEVICE_SUBCLASS(base, id) (((id + 1) << 8) | (base))
#define RETRO_DEVICE_GAMEPAD RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_JOYPAD, 0) /* 257; Nestopia Gamepad */
#define RETRO_DEVICE_MDPAD_6B RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_JOYPAD, 1) /* 513 */
#define RETRO_DEVICE_ARKANOID RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_MOUSE, 0) /* 258; Nestopia paddle */
#define RETRO_DEVICE_ZAPPER RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_POINTER, 0) /* Nestopia Zapper */

#define RETRO_DEVICE_ID_ANALOG_X 0
#define RETRO_DEVICE_ID_ANALOG_Y 1
#define RETRO_DEVICE_INDEX_ANALOG_LEFT 0
#define RETRO_DEVICE_INDEX_ANALOG_RIGHT 1
#define RETRO_DEVICE_ID_MOUSE_X 0
#define RETRO_DEVICE_ID_MOUSE_Y 1
#define RETRO_DEVICE_ID_MOUSE_LEFT 2
#define RETRO_DEVICE_ID_MOUSE_RIGHT 3
#define RETRO_DEVICE_ID_MOUSE_WHEELUP 4
#define RETRO_DEVICE_ID_MOUSE_WHEELDOWN 5
#define RETRO_DEVICE_ID_MOUSE_MIDDLE 6
#define RETRO_DEVICE_ID_MOUSE_HORIZ_WHEELUP 7
#define RETRO_DEVICE_ID_MOUSE_HORIZ_WHEELDOWN 8
#define RETRO_DEVICE_ID_MOUSE_BUTTON_4 9
#define RETRO_DEVICE_ID_MOUSE_BUTTON_5 10
#define RETRO_DEVICE_ID_LIGHTGUN_X 0
#define RETRO_DEVICE_ID_LIGHTGUN_Y 1
#define RETRO_DEVICE_ID_LIGHTGUN_TRIGGER 2
#define RETRO_DEVICE_ID_LIGHTGUN_AUX_A 3
#define RETRO_DEVICE_ID_LIGHTGUN_AUX_B 4
#define RETRO_DEVICE_ID_LIGHTGUN_AUX_C 8
#define RETRO_DEVICE_ID_LIGHTGUN_START 6
#define RETRO_DEVICE_ID_LIGHTGUN_SELECT 7
#define RETRO_DEVICE_ID_LIGHTGUN_IS_OFFSCREEN 15
#define RETRO_DEVICE_ID_LIGHTGUN_RELOAD 16
#define RETRO_DEVICE_ID_LIGHTGUN_SCREEN_X 13
#define RETRO_DEVICE_ID_LIGHTGUN_SCREEN_Y 14
#define RETRO_DEVICE_ID_POINTER_X 0
#define RETRO_DEVICE_ID_POINTER_Y 1
#define RETRO_DEVICE_ID_POINTER_PRESSED 2
#define RETRO_DEVICE_ID_POINTER_IS_OFFSCREEN 15

#define RETRO_DEVICE_ID_JOYPAD_B      0
#define RETRO_DEVICE_ID_JOYPAD_Y      1
#define RETRO_DEVICE_ID_JOYPAD_SELECT 2
#define RETRO_DEVICE_ID_JOYPAD_START  3
#define RETRO_DEVICE_ID_JOYPAD_UP     4
#define RETRO_DEVICE_ID_JOYPAD_DOWN   5
#define RETRO_DEVICE_ID_JOYPAD_LEFT   6
#define RETRO_DEVICE_ID_JOYPAD_RIGHT  7
#define RETRO_DEVICE_ID_JOYPAD_A      8
#define RETRO_DEVICE_ID_JOYPAD_X      9
#define RETRO_DEVICE_ID_JOYPAD_L      10
#define RETRO_DEVICE_ID_JOYPAD_R      11
#define RETRO_DEVICE_ID_JOYPAD_MASK   256

static HMODULE core_handle = NULL;
static retro_run_t retro_run_ptr = NULL;
/* Prevent overlapping/reentrant retro_run calls through step_frame. */
static volatile LONG step_frame_active = 0;
static retro_load_game_t retro_load_game_ptr = NULL;
static retro_unload_game_t retro_unload_game_ptr = NULL;
static retro_deinit_t retro_deinit_ptr = NULL;
static retro_set_controller_port_device_t retro_set_controller_port_device_ptr = NULL;
static retro_get_system_av_info_t retro_get_system_av_info_ptr = NULL;
static retro_cheat_reset_t retro_cheat_reset_ptr = NULL;
static retro_cheat_set_t retro_cheat_set_ptr = NULL;

static void* rom_memory = NULL;
/* rom_loaded gates the frontend's frame/audio path. core_content_loaded tracks
   whether the libretro core actually owns loaded game content. They normally
   move together, but special subsystems unload a bootstrap ROM before calling
   retro_load_game_special() while keeping the frontend runtime initialized. */
static bool rom_loaded = false;
static bool core_content_loaded = false;
/* bsnes HD Mode 7 can emit frames up to 2048x1920. Keep enough capacity for
   the documented maximum instead of clipping those frames to SD dimensions. */
#define FRAMEBUFFER_MAX_WIDTH  2048u
#define FRAMEBUFFER_MAX_HEIGHT 1920u
static uint32_t framebuffer[FRAMEBUFFER_MAX_WIDTH * FRAMEBUFFER_MAX_HEIGHT];
static unsigned frame_width = 320;
static unsigned frame_height = 224;
static retro_game_geometry runtime_geometry = {
    320u, 224u, FRAMEBUFFER_MAX_WIDTH, FRAMEBUFFER_MAX_HEIGHT, 4.0f / 3.0f
};
static volatile LONG runtime_geometry_revision = 0;
static int current_pixel_format = RETRO_PIXEL_FORMAT_RGB565;
#define MAX_INPUT_PORTS 16u
static volatile LONG key_state[MAX_INPUT_PORTS][16];
static volatile LONG mouse_pending_dx[MAX_INPUT_PORTS];
static volatile LONG mouse_pending_dy[MAX_INPUT_PORTS];
static volatile LONG mouse_frame_dx[MAX_INPUT_PORTS];
static volatile LONG mouse_frame_dy[MAX_INPUT_PORTS];
static volatile LONG mouse_buttons[MAX_INPUT_PORTS];
static volatile LONG pointer_x[MAX_INPUT_PORTS];
static volatile LONG pointer_y[MAX_INPUT_PORTS];
static volatile LONG pointer_pressed[MAX_INPUT_PORTS];
static volatile LONG pointer_offscreen[MAX_INPUT_PORTS];
static volatile LONG lightgun_x[MAX_INPUT_PORTS];
static volatile LONG lightgun_y[MAX_INPUT_PORTS];
static volatile LONG lightgun_buttons[MAX_INPUT_PORTS];
static volatile LONG lightgun_offscreen[MAX_INPUT_PORTS];
static volatile LONG analog_state[MAX_INPUT_PORTS][2][2];

static retro_disk_control_callback disk_control_cb;
static retro_disk_control_ext_callback disk_control_ext_cb;
static bool disk_control_available_flag = false;
static bool disk_control_ext_available_flag = false;
static bool current_content_is_cd = false;


/* -------------------- WASAPI Shared audio (SDL2) + waveOut fallback -------------------- */
#define AUDIO_BUFFER_COUNT 12
#define AUDIO_FRAMES_PER_BUFFER_MAX 4096
#define AUDIO_FRAMES_PER_BUFFER 2048

/* Audio latency is bounded in queued PCM frames for either backend. */
static unsigned audio_latency_buffer_count = AUDIO_BUFFER_COUNT;
static bool audio_buffer_sync_enabled = true;
#define AUDIO_CHANNELS 2

static HWAVEOUT audio_out = NULL;
static WAVEHDR audio_hdr[AUDIO_BUFFER_COUNT];
static unsigned audio_buffer_frames = AUDIO_FRAMES_PER_BUFFER;
static unsigned audio_stereo_separation = 100;
static unsigned audio_channels_mono = 0;
static unsigned audio_filter_mode = 0; /* 0=off, 1=low, 2=medium, 3=high */
static unsigned audio_fm_psg_balance = 0; /* 0=normal, 1=FM+, 2=PSG+ */
static double audio_filter_prev_l = 0.0;
static double audio_filter_prev_r = 0.0;
static double audio_balance_prev_l = 0.0;
static double audio_balance_prev_r = 0.0;
static int16_t audio_data[AUDIO_BUFFER_COUNT][AUDIO_FRAMES_PER_BUFFER_MAX * AUDIO_CHANNELS];
static unsigned audio_rate = 44100;
static unsigned native_audio_rate = 44100;
static unsigned requested_audio_rate = 44100;
static double resample_step = 1.0;
static double resample_phase = 0.0;
static int16_t resample_prev_l = 0;
static int16_t resample_prev_r = 0;
static bool resample_have_prev = false;
static unsigned long long audio_callbacks = 0;
static unsigned long long audio_frames_submitted = 0;
static unsigned long long audio_frames_dropped = 0;
static unsigned audio_volume_percent = 100;
static bool audio_muted = false;

typedef enum {
    AUDIO_BACKEND_NONE = 0,
    AUDIO_BACKEND_WASAPI_SHARED = 1,
    AUDIO_BACKEND_WAVEOUT_FALLBACK = 2
} audio_backend_kind;
static audio_backend_kind audio_backend = AUDIO_BACKEND_NONE;
static HMODULE audio_sdl_module = NULL;
static bool audio_sdl_module_owned = false;
static bool audio_sdl_initialized = false;
static SDL_AudioDeviceID_BB audio_sdl_device = 0;
static SDL_AudioInit_BB sdl_audio_init = NULL;
static SDL_AudioQuit_BB sdl_audio_quit = NULL;
static SDL_GetCurrentAudioDriver_BB sdl_get_current_audio_driver = NULL;
static SDL_GetNumAudioDevices_BB sdl_get_num_audio_devices = NULL;
static SDL_GetAudioDeviceName_BB sdl_get_audio_device_name = NULL;
static SDL_OpenAudioDevice_BB sdl_open_audio_device = NULL;
static SDL_CloseAudioDevice_BB sdl_close_audio_device = NULL;
static SDL_PauseAudioDevice_BB sdl_pause_audio_device = NULL;
static SDL_QueueAudio_BB sdl_queue_audio = NULL;
static SDL_GetQueuedAudioSize_BB sdl_get_queued_audio_size = NULL;
static SDL_GetAudioDeviceStatus_BB sdl_get_audio_device_status = NULL;
static SDL_ClearQueuedAudio_BB sdl_clear_queued_audio = NULL;
static SDL_GetError_BB sdl_get_error = NULL;
/* A slot can be written by the emulation thread or the settings test-tone path.
   The reservation also avoids concurrent producers choosing the same buffer. */
static volatile LONG audio_slot_busy[AUDIO_BUFFER_COUNT];
static volatile LONG audio_slot_queued[AUDIO_BUFFER_COUNT];
static SRWLOCK audio_submit_lock = SRWLOCK_INIT;
static SRWLOCK audio_lifecycle_lock = SRWLOCK_INIT;
static bool audio_queue_warning_emitted = false;
/* Keep the known-good fallback for the rest of this process after a live WASAPI failure. */
static bool audio_wasapi_runtime_failed = false;
#define MAX_AUDIO_OUTPUT_DEVICES_BB 64
#define AUDIO_OUTPUT_NAME_BYTES_BB 512
static char audio_requested_device_name[AUDIO_OUTPUT_NAME_BYTES_BB] = {0};
static char audio_output_device_names[MAX_AUDIO_OUTPUT_DEVICES_BB][AUDIO_OUTPUT_NAME_BYTES_BB];
static unsigned audio_output_device_names_count = 0;

static bool audio_is_open(void);
static unsigned audio_queue_limit(void);
static unsigned audio_queue_capacity_frames(void);
static bool audio_open_unlocked(unsigned rate);
static bool audio_switch_wasapi_to_waveout_unlocked(const char *reason);

static bool audio_is_open(void)
{
    if (audio_backend == AUDIO_BACKEND_WASAPI_SHARED)
        return audio_sdl_device != 0;
    if (audio_backend == AUDIO_BACKEND_WAVEOUT_FALLBACK)
        return audio_out != NULL;
    return false;
}

static const char *audio_sdl_error_text(void)
{
    const char *error = (sdl_get_error != NULL) ? sdl_get_error() : NULL;
    return (error && *error) ? error : "no SDL error details";
}

static void audio_reset_sdl_api(void)
{
    sdl_audio_init = NULL;
    sdl_audio_quit = NULL;
    sdl_get_current_audio_driver = NULL;
    sdl_get_num_audio_devices = NULL;
    sdl_get_audio_device_name = NULL;
    sdl_open_audio_device = NULL;
    sdl_close_audio_device = NULL;
    sdl_pause_audio_device = NULL;
    sdl_queue_audio = NULL;
    sdl_get_queued_audio_size = NULL;
    sdl_get_audio_device_status = NULL;
    sdl_clear_queued_audio = NULL;
    sdl_get_error = NULL;
}

/* Resolve SDL2 beside the application payload, not through the process DLL
   search order. bridge_wrapper.dll lives in <payload>\cores, while SDL2.dll
   is staged in <payload> (also true for PyInstaller one-file extraction). */
static bool audio_resolve_bundled_sdl_path(wchar_t *out_path, size_t out_capacity)
{
    wchar_t module_path[32768];
    HMODULE bridge_module = NULL;
    DWORD length;
    wchar_t *separator;
    size_t root_length;
    static const wchar_t suffix[] = L"\\SDL2.dll";
    const size_t module_capacity = sizeof(module_path) / sizeof(module_path[0]);

    if (!out_path || out_capacity == 0)
        return false;

    if (!GetModuleHandleExW(
            GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
            GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
            (LPCWSTR)(uintptr_t)&audio_resolve_bundled_sdl_path,
            &bridge_module))
        return false;

    length = GetModuleFileNameW(bridge_module, module_path, (DWORD)module_capacity);
    if (length == 0 || length >= module_capacity)
        return false;

    separator = wcsrchr(module_path, L'\\');
    if (!separator)
        separator = wcsrchr(module_path, L'/');
    if (!separator)
        return false;
    *separator = L'\0'; /* <payload>\cores */

    separator = wcsrchr(module_path, L'\\');
    if (!separator)
        separator = wcsrchr(module_path, L'/');
    if (!separator || _wcsicmp(separator + 1, L"cores") != 0)
        return false;
    *separator = L'\0'; /* <payload> */

    root_length = wcslen(module_path);
    if (root_length + (sizeof(suffix) / sizeof(suffix[0])) > out_capacity)
        return false;

    memcpy(out_path, module_path, root_length * sizeof(wchar_t));
    memcpy(out_path + root_length, suffix, sizeof(suffix));

    {
        DWORD attributes = GetFileAttributesW(out_path);
        if (attributes == INVALID_FILE_ATTRIBUTES ||
            (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0)
            return false;
    }
    return true;
}

static bool audio_load_sdl_api(void)
{
    if (!audio_sdl_module)
    {
        wchar_t sdl_path[32768];
        if (!audio_resolve_bundled_sdl_path(
                sdl_path, sizeof(sdl_path) / sizeof(sdl_path[0])))
            return false;
        audio_sdl_module = LoadLibraryW(sdl_path);
        audio_sdl_module_owned = (audio_sdl_module != NULL);
    }
    if (!audio_sdl_module)
        return false;

    sdl_audio_init = (SDL_AudioInit_BB)GetProcAddress(audio_sdl_module, "SDL_AudioInit");
    sdl_audio_quit = (SDL_AudioQuit_BB)GetProcAddress(audio_sdl_module, "SDL_AudioQuit");
    sdl_get_current_audio_driver = (SDL_GetCurrentAudioDriver_BB)GetProcAddress(audio_sdl_module, "SDL_GetCurrentAudioDriver");
    /* Device enumeration is optional: playback must still work on a driver
       implementation that lacks these listing APIs. */
    sdl_get_num_audio_devices = (SDL_GetNumAudioDevices_BB)GetProcAddress(audio_sdl_module, "SDL_GetNumAudioDevices");
    sdl_get_audio_device_name = (SDL_GetAudioDeviceName_BB)GetProcAddress(audio_sdl_module, "SDL_GetAudioDeviceName");
    sdl_open_audio_device = (SDL_OpenAudioDevice_BB)GetProcAddress(audio_sdl_module, "SDL_OpenAudioDevice");
    sdl_close_audio_device = (SDL_CloseAudioDevice_BB)GetProcAddress(audio_sdl_module, "SDL_CloseAudioDevice");
    sdl_pause_audio_device = (SDL_PauseAudioDevice_BB)GetProcAddress(audio_sdl_module, "SDL_PauseAudioDevice");
    sdl_queue_audio = (SDL_QueueAudio_BB)GetProcAddress(audio_sdl_module, "SDL_QueueAudio");
    sdl_get_queued_audio_size = (SDL_GetQueuedAudioSize_BB)GetProcAddress(audio_sdl_module, "SDL_GetQueuedAudioSize");
    /* Optional health signal; explicit queue errors remain a fallback trigger if absent. */
    sdl_get_audio_device_status = (SDL_GetAudioDeviceStatus_BB)GetProcAddress(audio_sdl_module, "SDL_GetAudioDeviceStatus");
    sdl_clear_queued_audio = (SDL_ClearQueuedAudio_BB)GetProcAddress(audio_sdl_module, "SDL_ClearQueuedAudio");
    sdl_get_error = (SDL_GetError_BB)GetProcAddress(audio_sdl_module, "SDL_GetError");

    if (!sdl_audio_init || !sdl_audio_quit || !sdl_get_current_audio_driver ||
        !sdl_open_audio_device || !sdl_close_audio_device || !sdl_pause_audio_device ||
        !sdl_queue_audio || !sdl_get_queued_audio_size || !sdl_clear_queued_audio || !sdl_get_error)
    {
        audio_reset_sdl_api();
        if (audio_sdl_module_owned && audio_sdl_module)
            FreeLibrary(audio_sdl_module);
        audio_sdl_module = NULL;
        audio_sdl_module_owned = false;
        return false;
    }
    return true;
}

static void audio_shutdown_sdl(void)
{
    if (audio_sdl_device && sdl_clear_queued_audio)
        sdl_clear_queued_audio(audio_sdl_device);
    if (audio_sdl_device && sdl_close_audio_device)
        sdl_close_audio_device(audio_sdl_device);
    audio_sdl_device = 0;
    if (audio_sdl_initialized && sdl_audio_quit)
        sdl_audio_quit();
    audio_sdl_initialized = false;
    if (audio_sdl_module_owned && audio_sdl_module)
        FreeLibrary(audio_sdl_module);
    audio_sdl_module = NULL;
    audio_sdl_module_owned = false;
    audio_reset_sdl_api();
}

static int audio_find_free_slot(void)
{
    if (!audio_is_open()) return -1;

    /* Detect a WASAPI device that has stopped/paused despite having been
       unpaused at open. Do this before the queue-capacity early return so a
       dead/full queue cannot prevent the fallback from being reached. */
    if (audio_backend == AUDIO_BACKEND_WASAPI_SHARED && sdl_get_audio_device_status)
    {
        const int status = sdl_get_audio_device_status(audio_sdl_device);
        if (status != SDL_AUDIO_PLAYING_BB &&
            !audio_switch_wasapi_to_waveout_unlocked("SDL audio device stopped or paused"))
            return -1;
    }

    if (audio_backend == AUDIO_BACKEND_WASAPI_SHARED && sdl_get_queued_audio_size)
    {
        const unsigned queued = sdl_get_queued_audio_size(audio_sdl_device) /
            (AUDIO_CHANNELS * (unsigned)sizeof(int16_t));
        if (queued >= audio_queue_capacity_frames())
            return -1;
    }

    unsigned limit = audio_queue_limit();
    for (unsigned i = 0; i < limit; ++i)
    {
        if (audio_backend == AUDIO_BACKEND_WAVEOUT_FALLBACK)
        {
            /* waveOut releases a header asynchronously. Retire our reservation
               only after the device has cleared WHDR_INQUEUE. */
            if (InterlockedCompareExchange(&audio_slot_queued[i], 0, 0) != 0 &&
                (audio_hdr[i].dwFlags & WHDR_INQUEUE) == 0)
            {
                if (InterlockedCompareExchange(&audio_slot_queued[i], 0, 1) == 1)
                    InterlockedExchange(&audio_slot_busy[i], 0);
            }
        }
        if (InterlockedCompareExchange(&audio_slot_busy[i], 1, 0) != 0)
            continue;
        if (audio_backend == AUDIO_BACKEND_WAVEOUT_FALLBACK &&
            (audio_hdr[i].dwFlags & WHDR_INQUEUE) != 0)
        {
            InterlockedExchange(&audio_slot_busy[i], 0);
            continue;
        }
        return (int)i;
    }
    return -1;
}

static void audio_apply_volume(void)
{
    if (audio_backend != AUDIO_BACKEND_WAVEOUT_FALLBACK || !audio_out) return;
    unsigned percent = audio_volume_percent > 100 ? 100 : audio_volume_percent;
    unsigned value = (unsigned)((0xFFFFu * percent) / 100u);
    unsigned packed = audio_muted ? 0u : ((value << 16) | value);
    waveOutSetVolume(audio_out, packed);
}

static void audio_scale_volume(int16_t *buffer, size_t frames)
{
    if (!buffer || frames == 0) return;
    const unsigned percent = audio_volume_percent > 100 ? 100 : audio_volume_percent;
    if (!audio_muted && percent >= 100) return;
    for (size_t i = 0; i < frames * AUDIO_CHANNELS; ++i)
    {
        int value = audio_muted ? 0 : ((int)buffer[i] * (int)percent) / 100;
        if (value > 32767) value = 32767;
        if (value < -32768) value = -32768;
        buffer[i] = (int16_t)value;
    }
}

/* Submit a copied PCM chunk. SDL_QueueAudio copies the samples before it
   returns, so the producer-owned slot can be released immediately; waveOut
   retains slot ownership until WHDR_INQUEUE clears. */
static size_t audio_submit_slot(int slot, size_t frames)
{
    if (slot < 0 || slot >= AUDIO_BUFFER_COUNT || frames == 0 || !audio_is_open())
    {
        if (slot >= 0 && slot < AUDIO_BUFFER_COUNT)
            InterlockedExchange(&audio_slot_busy[slot], 0);
        return 0;
    }

    if (audio_backend == AUDIO_BACKEND_WASAPI_SHARED)
    {
        AcquireSRWLockExclusive(&audio_submit_lock);
        const unsigned capacity = audio_queue_capacity_frames();
        const unsigned queued = sdl_get_queued_audio_size(audio_sdl_device) /
            (AUDIO_CHANNELS * (unsigned)sizeof(int16_t));
        if (queued >= capacity)
        {
            ReleaseSRWLockExclusive(&audio_submit_lock);
            InterlockedExchange(&audio_slot_busy[slot], 0);
            return 0;
        }
        size_t accepted = frames;
        const unsigned available = capacity - queued;
        if (accepted > available) accepted = available;
        if (accepted == 0)
        {
            ReleaseSRWLockExclusive(&audio_submit_lock);
            InterlockedExchange(&audio_slot_busy[slot], 0);
            return 0;
        }
        audio_scale_volume(audio_data[slot], accepted);
        const SDL_Uint32_BB bytes = (SDL_Uint32_BB)(accepted * AUDIO_CHANNELS * sizeof(int16_t));
        if (sdl_queue_audio(audio_sdl_device, audio_data[slot], bytes) != 0)
        {
            if (!audio_queue_warning_emitted)
            {
                printf("[AUDIO][ERROR] SDL WASAPI queue failed: %s\n", audio_sdl_error_text());
                fflush(NULL);
                audio_queue_warning_emitted = true;
            }
            ReleaseSRWLockExclusive(&audio_submit_lock);
            (void)audio_switch_wasapi_to_waveout_unlocked("SDL_QueueAudio returned an error");
            /* The failed queue call's chunk is dropped once. Future chunks use waveOut.
               Do not resubmit it: volume scaling already touched its producer-owned buffer. */
            InterlockedExchange(&audio_slot_busy[slot], 0);
            return 0;
        }
        else
        {
            ReleaseSRWLockExclusive(&audio_submit_lock);
            InterlockedExchange(&audio_slot_busy[slot], 0);
            return accepted;
        }
    }

    audio_hdr[slot].dwBufferLength = (DWORD)(frames * AUDIO_CHANNELS * sizeof(int16_t));
    audio_hdr[slot].dwFlags &= ~WHDR_DONE;
    MMRESULT result = waveOutWrite(audio_out, &audio_hdr[slot], sizeof(WAVEHDR));
    if (result != MMSYSERR_NOERROR)
    {
        InterlockedExchange(&audio_slot_busy[slot], 0);
        return 0;
    }
    InterlockedExchange(&audio_slot_queued[slot], 1);
    return frames;
}

static unsigned audio_queue_limit(void)
{
    return audio_buffer_sync_enabled ? audio_latency_buffer_count : AUDIO_BUFFER_COUNT;
}

static unsigned audio_queue_capacity_frames(void)
{
    return audio_queue_limit() * audio_buffer_frames;
}

static void audio_reset_resampler(void)
{
    resample_phase = 0.0;
    resample_prev_l = 0;
    resample_prev_r = 0;
    resample_have_prev = false;

    /* Match the validated core/output sample-rate contract used by audio_open
       and configure_audio. Never let invalid core metadata create a zero step. */
    if (native_audio_rate < 8000 || native_audio_rate > 192000)
    {
        printf("[AUDIO][WARN] Invalid native sample rate %u Hz; falling back to 44100 Hz\n",
               native_audio_rate);
        native_audio_rate = 44100;
    }
    if (requested_audio_rate < 8000 || requested_audio_rate > 192000)
    {
        printf("[AUDIO][WARN] Invalid requested sample rate %u Hz; using output rate\n",
               requested_audio_rate);
        requested_audio_rate = (audio_rate >= 8000 && audio_rate <= 192000)
            ? audio_rate : 44100;
    }
    resample_step = (double)native_audio_rate / (double)requested_audio_rate;
}

static void audio_close_unlocked(void)
{
    if (audio_sdl_device || audio_sdl_initialized || audio_sdl_module)
        audio_shutdown_sdl();

    if (audio_out)
    {
        waveOutReset(audio_out);
        for (int i = 0; i < AUDIO_BUFFER_COUNT; ++i)
        {
            if (audio_hdr[i].dwFlags & WHDR_PREPARED)
                waveOutUnprepareHeader(audio_out, &audio_hdr[i], sizeof(WAVEHDR));
            memset(&audio_hdr[i], 0, sizeof(WAVEHDR));
        }
        waveOutClose(audio_out);
        audio_out = NULL;
    }
    audio_backend = AUDIO_BACKEND_NONE;
    for (int i = 0; i < AUDIO_BUFFER_COUNT; ++i)
    {
        InterlockedExchange(&audio_slot_busy[i], 0);
        InterlockedExchange(&audio_slot_queued[i], 0);
        memset(&audio_hdr[i], 0, sizeof(WAVEHDR));
    }
    audio_callbacks = 0;
    audio_frames_submitted = 0;
    audio_frames_dropped = 0;
    audio_queue_warning_emitted = false;
}

static void audio_close(void)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    audio_close_unlocked();
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

static bool audio_try_wasapi_shared_device(const char *device_name)
{
    if (!audio_load_sdl_api())
    {
        printf("[AUDIO][WARN] SDL2 audio API unavailable; using waveOut fallback\n");
        return false;
    }

    if (sdl_audio_init("wasapi") != 0)
    {
        printf("[AUDIO][WARN] SDL WASAPI initialization failed: %s; using waveOut fallback\n",
               audio_sdl_error_text());
        audio_shutdown_sdl();
        return false;
    }
    audio_sdl_initialized = true;

    SDL_AudioSpec_BB desired;
    SDL_AudioSpec_BB obtained;
    memset(&desired, 0, sizeof(desired));
    memset(&obtained, 0, sizeof(obtained));
    desired.freq = (int)audio_rate;
    desired.format = (SDL_AudioFormat_BB)SDL_AUDIO_S16LSB_BB;
    desired.channels = AUDIO_CHANNELS;
    desired.samples = (SDL_Uint16_BB)audio_buffer_frames;
    desired.callback = NULL; /* queue mode: SDL owns the render/event thread */
    desired.userdata = NULL;

    audio_sdl_device = sdl_open_audio_device(device_name, 0, &desired, &obtained, 0);
    if (!audio_sdl_device)
    {
        if (device_name)
            printf("[AUDIO][WARN] SDL could not open requested output device '%s': %s\n", device_name, audio_sdl_error_text());
        else
            printf("[AUDIO][WARN] SDL could not open WASAPI shared output: %s; using waveOut fallback\n", audio_sdl_error_text());
        audio_shutdown_sdl();
        return false;
    }

    if (obtained.freq != (int)audio_rate ||
        obtained.format != (SDL_AudioFormat_BB)SDL_AUDIO_S16LSB_BB ||
        obtained.channels != AUDIO_CHANNELS)
    {
        printf("[AUDIO][WARN] WASAPI output format mismatch (requested %u Hz S16 stereo, got %d Hz format=0x%04x channels=%u); using waveOut fallback\n",
               audio_rate, obtained.freq, (unsigned)obtained.format, (unsigned)obtained.channels);
        audio_shutdown_sdl();
        return false;
    }

    const char *driver = sdl_get_current_audio_driver();
    if (!driver || _stricmp(driver, "wasapi") != 0)
    {
        printf("[AUDIO][WARN] SDL selected unexpected audio driver '%s'; using waveOut fallback\n",
               driver ? driver : "(none)");
        audio_shutdown_sdl();
        return false;
    }

    audio_backend = AUDIO_BACKEND_WASAPI_SHARED;
    sdl_pause_audio_device(audio_sdl_device, 0);
    printf("[AUDIO] Output opened: %u Hz stereo 16-bit, backend=WASAPI Shared (SDL2 queue), buffer=%u frames\n",
           audio_rate, audio_buffer_frames);
    fflush(NULL);
    return true;
}

/* Try the saved endpoint first. Any failure, including an incompatible format
   or unexpected SDL driver, retries the Windows system default before the legacy
   waveOut fallback is considered. */
static bool audio_try_wasapi_shared(void)
{
    const char *requested = audio_requested_device_name[0] ? audio_requested_device_name : NULL;
    if (requested && audio_try_wasapi_shared_device(requested))
        return true;
    if (requested)
        printf("[AUDIO][WARN] Selected output device unavailable or incompatible; retrying system default\n");
    return audio_try_wasapi_shared_device(NULL);
}

static bool audio_open_unlocked(unsigned rate)
{
    audio_close_unlocked();
    if (rate < 8000 || rate > 192000)
        rate = 44100;
    audio_rate = rate;
    audio_reset_resampler();

    if (!audio_wasapi_runtime_failed && audio_try_wasapi_shared())
    {
        audio_apply_volume();
        return true;
    }

    WAVEFORMATEX fmt;
    memset(&fmt, 0, sizeof(fmt));
    fmt.wFormatTag = WAVE_FORMAT_PCM;
    fmt.nChannels = AUDIO_CHANNELS;
    fmt.nSamplesPerSec = audio_rate;
    fmt.wBitsPerSample = 16;
    fmt.nBlockAlign = (WORD)(fmt.nChannels * fmt.wBitsPerSample / 8);
    fmt.nAvgBytesPerSec = fmt.nSamplesPerSec * fmt.nBlockAlign;

    /* Last-resort compatibility path for systems where SDL WASAPI cannot open. */
    MMRESULT r = waveOutOpen(&audio_out, WAVE_MAPPER, &fmt, 0, 0, CALLBACK_NULL);
    if (r != MMSYSERR_NOERROR)
    {
        audio_out = NULL;
        audio_backend = AUDIO_BACKEND_NONE;
        printf("[AUDIO][ERROR] Both WASAPI Shared and waveOut fallback failed (waveOut=%u)\n", (unsigned)r);
        return false;
    }
    audio_backend = AUDIO_BACKEND_WAVEOUT_FALLBACK;
    audio_apply_volume();

    for (int i = 0; i < AUDIO_BUFFER_COUNT; ++i)
    {
        memset(&audio_hdr[i], 0, sizeof(WAVEHDR));
        audio_hdr[i].lpData = (LPSTR)audio_data[i];
        audio_hdr[i].dwBufferLength = (DWORD)(audio_buffer_frames * AUDIO_CHANNELS * sizeof(int16_t));
        r = waveOutPrepareHeader(audio_out, &audio_hdr[i], sizeof(WAVEHDR));
        if (r != MMSYSERR_NOERROR)
        {
            printf("[AUDIO][ERROR] waveOutPrepareHeader failed: %u\n", (unsigned)r);
            audio_close_unlocked();
            return false;
        }
    }

    printf("[AUDIO][WARN] Output opened via legacy waveOut fallback: %u Hz stereo 16-bit, %d buffers\n",
           audio_rate, AUDIO_BUFFER_COUNT);
    fflush(NULL);
    return true;
}

static bool audio_open(unsigned rate)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    bool opened = audio_open_unlocked(rate);
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
    return opened;
}

/* Caller holds audio_lifecycle_lock exclusively. Reuse the existing open/cleanup
   path so runtime failover does not duplicate WaveOut header lifecycle handling. */
static bool audio_switch_wasapi_to_waveout_unlocked(const char *reason)
{
    if (audio_backend != AUDIO_BACKEND_WASAPI_SHARED)
        return false;

    audio_wasapi_runtime_failed = true;
    printf("[AUDIO][FAILOVER] WASAPI Shared failed during playback (%s); switching to waveOut for this process session\n",
           (reason && *reason) ? reason : "unknown runtime error");
    fflush(NULL);

    const bool opened = audio_open_unlocked(audio_rate);
    if (!opened || audio_backend != AUDIO_BACKEND_WAVEOUT_FALLBACK)
    {
        printf("[AUDIO][ERROR] Automatic WASAPI-to-waveOut failover failed; audio output is unavailable\n");
        fflush(NULL);
        return false;
    }

    return true;
}

static int16_t audio_resample_scratch[AUDIO_FRAMES_PER_BUFFER_MAX * AUDIO_CHANNELS];

static inline int16_t audio_filter_sample(int16_t sample, double *prev)
{
    if (audio_filter_mode == 0)
        return sample;

    /* One-pole low-pass: higher mode = stronger smoothing.
       State is kept between callbacks so there are no block-boundary clicks. */
    const double alpha = (audio_filter_mode == 1) ? 0.65 :
                         (audio_filter_mode == 2) ? 0.35 : 0.18;
    const double y = *prev + alpha * ((double)sample - *prev);
    *prev = y;
    int out = (int)(y >= 0.0 ? y + 0.5 : y - 0.5);
    if (out > 32767) out = 32767;
    else if (out < -32768) out = -32768;
    return (int16_t)out;
}

static inline int16_t audio_balance_sample(int16_t sample, double *prev)
{
    if (audio_fm_psg_balance == 0)
        return sample;

    /* The libretro audio callback exposes the already-mixed PCM stream, not
       separate FM and PSG buses. Therefore this control is intentionally a
       small tonal-balance approximation: FM+ adds some high-frequency
       content, while PSG+ favors the low/mid component. Normal is bit-for-bit
       unchanged. This keeps the Genesis Plus GX core untouched. */
    const double low_alpha = 0.12;
    const double low = *prev + low_alpha * ((double)sample - *prev);
    *prev = low;
    const double hf = (double)sample - low;
    double out = (double)sample;
    if (audio_fm_psg_balance == 1)
        out += hf * 0.25;
    else if (audio_fm_psg_balance == 2)
        out -= hf * 0.20;

    int value = (int)(out >= 0.0 ? out + 0.5 : out - 0.5);
    if (value > 32767) value = 32767;
    else if (value < -32768) value = -32768;
    return (int16_t)value;
}

static void audio_fm_psg_balance_buffer(int16_t *buffer, size_t frames)
{
    if (audio_fm_psg_balance == 0 || !buffer || frames == 0)
        return;
    for (size_t i = 0; i < frames; ++i)
    {
        buffer[i * 2 + 0] = audio_balance_sample(buffer[i * 2 + 0], &audio_balance_prev_l);
        buffer[i * 2 + 1] = audio_balance_sample(buffer[i * 2 + 1], &audio_balance_prev_r);
    }
}

static void audio_filter_buffer(int16_t *buffer, size_t frames)
{
    if (audio_filter_mode == 0 || !buffer || frames == 0)
        return;
    for (size_t i = 0; i < frames; ++i)
    {
        buffer[i * 2 + 0] = audio_filter_sample(buffer[i * 2 + 0], &audio_filter_prev_l);
        buffer[i * 2 + 1] = audio_filter_sample(buffer[i * 2 + 1], &audio_filter_prev_r);
    }
}

static size_t audio_cb(const int16_t* data, size_t frames)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    if (!audio_is_open() || !data || frames == 0)
    {
        ReleaseSRWLockExclusive(&audio_lifecycle_lock);
        return frames;
    }

    ++audio_callbacks;

    /* The core remains at its native sample rate. Only the frontend output
       rate is changed here. A small streaming linear resampler converts the
       core's stereo PCM to the configured frontend output rate. */
    if (native_audio_rate == audio_rate)
    {
        size_t submitted = 0;
        while (submitted < frames)
        {
            int slot = audio_find_free_slot();
            if (slot < 0)
            {
                /* Do not stall retro_run waiting for a waveOut slot. Queue
                   pressure is handled by dropping this callback chunk. */
                audio_frames_dropped += (unsigned long long)(frames - submitted);
                break;
            }

            size_t chunk = frames - submitted;
            if (chunk > audio_buffer_frames) chunk = audio_buffer_frames;
            if (audio_stereo_separation >= 100)
            {
                memcpy(audio_data[slot], data + submitted * AUDIO_CHANNELS,
                       chunk * AUDIO_CHANNELS * sizeof(int16_t));
            }
            else
            {
                const double sep = (double)audio_stereo_separation / 100.0;
                for (size_t j = 0; j < chunk; ++j)
                {
                    int l = data[(submitted + j) * AUDIO_CHANNELS + 0];
                    int r = data[(submitted + j) * AUDIO_CHANNELS + 1];
                    int out_l = (int)(((l + r) * 0.5) + ((l - r) * 0.5) * sep);
                    int out_r = (int)(((l + r) * 0.5) - ((l - r) * 0.5) * sep);
                    if (out_l > 32767) out_l = 32767; else if (out_l < -32768) out_l = -32768;
                    if (out_r > 32767) out_r = 32767; else if (out_r < -32768) out_r = -32768;
                    audio_data[slot][j * AUDIO_CHANNELS + 0] = (int16_t)out_l;
                    audio_data[slot][j * AUDIO_CHANNELS + 1] = (int16_t)out_r;
                }
            }
            if (audio_channels_mono)
            {
                for (size_t j = 0; j < chunk; ++j)
                {
                    int l = audio_data[slot][j * AUDIO_CHANNELS + 0];
                    int r = audio_data[slot][j * AUDIO_CHANNELS + 1];
                    int m = (l + r) / 2;
                    audio_data[slot][j * AUDIO_CHANNELS + 0] = (int16_t)m;
                    audio_data[slot][j * AUDIO_CHANNELS + 1] = (int16_t)m;
                }
            }
            audio_fm_psg_balance_buffer(audio_data[slot], chunk);
            audio_filter_buffer(audio_data[slot], chunk);
            size_t accepted = audio_submit_slot(slot, chunk);
            submitted += accepted;
            audio_frames_submitted += accepted;
            if (accepted < chunk)
            {
                /* SDL queue mode can accept only the tail capacity of a chunk.
                   Do not retry the remainder: filtering/balance state has
                   already advanced over this chunk, and retrying would process
                   the remaining source samples twice. Count the entire unqueued
                   tail of this callback and let the next callback resume cleanly. */
                audio_frames_dropped += (unsigned long long)(frames - submitted);
                break;
            }
        }
        ReleaseSRWLockExclusive(&audio_lifecycle_lock);
        return submitted;
    }

    size_t produced = 0;
    double phase = resample_phase;
    const double step = (resample_step > 0.0) ? resample_step : 1.0;
    bool queue_blocked = false;

    for (size_t i = 0; i < frames; ++i)
    {
        int16_t cur_l = data[i * 2 + 0];
        int16_t cur_r = data[i * 2 + 1];
        if (audio_stereo_separation < 100)
        {
            const double sep = (double)audio_stereo_separation / 100.0;
            int out_l = (int)(((cur_l + cur_r) * 0.5) + ((cur_l - cur_r) * 0.5) * sep);
            int out_r = (int)(((cur_l + cur_r) * 0.5) - ((cur_l - cur_r) * 0.5) * sep);
            if (out_l > 32767) out_l = 32767; else if (out_l < -32768) out_l = -32768;
            if (out_r > 32767) out_r = 32767; else if (out_r < -32768) out_r = -32768;
            cur_l = (int16_t)out_l;
            cur_r = (int16_t)out_r;
        }
        if (audio_channels_mono)
        {
            int m = ((int)cur_l + (int)cur_r) / 2;
            cur_l = (int16_t)m;
            cur_r = (int16_t)m;
        }

        if (!resample_have_prev)
        {
            resample_prev_l = cur_l;
            resample_prev_r = cur_r;
            resample_have_prev = true;
            phase = 0.0;
            continue;
        }

        /* Emit output samples between the previous and current input sample. */
        while (phase <= 1.0)
        {
            double a = phase;
            int out_l = (int)((1.0 - a) * resample_prev_l + a * cur_l);
            int out_r = (int)((1.0 - a) * resample_prev_r + a * cur_r);
            if (out_l > 32767) out_l = 32767; else if (out_l < -32768) out_l = -32768;
            if (out_r > 32767) out_r = 32767; else if (out_r < -32768) out_r = -32768;

            if (produced >= audio_buffer_frames)
            {
                /* Process every full resampler chunk before it leaves scratch
                   storage. Otherwise chunks flushed here bypass the configured
                   FM/PSG balance and audio filter while only the final partial
                   chunk receives them below. */
                audio_fm_psg_balance_buffer(audio_resample_scratch, produced);
                audio_filter_buffer(audio_resample_scratch, produced);

                int slot = audio_find_free_slot();
                if (slot < 0)
                {
                    /* A full output queue is one event, not one event per
                       remaining sample. Stop this callback immediately so a
                       transient queue stall can never inflate the drop
                       counter into hundreds or thousands of increments. */
                    audio_frames_dropped += (unsigned long long)produced;
                    produced = 0;
                    queue_blocked = true;
                    break;
                }
                memcpy(audio_data[slot], audio_resample_scratch, produced * AUDIO_CHANNELS * sizeof(int16_t));
                size_t accepted = audio_submit_slot(slot, produced);
                audio_frames_submitted += accepted;
                audio_frames_dropped += (unsigned long long)(produced - accepted);
                produced = 0;
            }
            audio_resample_scratch[produced * 2 + 0] = (int16_t)out_l;
            audio_resample_scratch[produced * 2 + 1] = (int16_t)out_r;
            ++produced;
            phase += step;
        }

        phase -= 1.0;
        resample_prev_l = cur_l;
        resample_prev_r = cur_r;
        if (queue_blocked)
            break;
    }

    /* CRITICAL: carry the fractional resampler phase into the next audio
       callback. Without this, every callback restarts at phase 0 and produces
       a small amount of excess output. The excess slowly fills waveOut and
       eventually caused queued audio back-pressure after several minutes. */
    resample_phase = phase;

    /* Apply balance/filter to the final partial output chunk. Full chunks are
       processed immediately before their in-loop flush above. Applying after
       resampling keeps the character consistent across output-rate modes. */
    audio_fm_psg_balance_buffer(audio_resample_scratch, produced);
    audio_filter_buffer(audio_resample_scratch, produced);

    /* Queue the produced samples. One callback normally fits in one 2048-frame
       buffer; the flush loop also handles unusual callback sizes safely. */
    size_t submitted = 0;
    if (!queue_blocked) while (submitted < produced)
    {
        int slot = audio_find_free_slot();
        if (slot < 0)
        {
            audio_frames_dropped += (unsigned long long)(produced - submitted);
            break;
        }
        size_t chunk = produced - submitted;
        if (chunk > audio_buffer_frames) chunk = audio_buffer_frames;
        memcpy(audio_data[slot], audio_resample_scratch + submitted * AUDIO_CHANNELS,
               chunk * AUDIO_CHANNELS * sizeof(int16_t));
        size_t accepted = audio_submit_slot(slot, chunk);
        submitted += accepted;
        audio_frames_submitted += accepted;
        if (accepted < chunk)
        {
            audio_frames_dropped += (unsigned long long)(produced - submitted);
            break;
        }
    }

    if ((audio_callbacks % 300) == 0)
    {
        printf("[AUDIO] callbacks=%llu submitted=%llu dropped=%llu output=%u Hz\n",
               audio_callbacks, audio_frames_submitted, audio_frames_dropped, audio_rate);
        fflush(NULL);
    }
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
    return frames;
}

/* -------------------- Libretro environment/input -------------------- */
static void core_log_cb(int level, const char* fmt, ...)
{
    const char* tag = (level == 0) ? "DEBUG" :
                      (level == 1) ? "INFO" :
                      (level == 2) ? "WARN" : "ERROR";
    va_list ap;
    va_start(ap, fmt);
    printf("[CORE][%s] ", tag);
    vprintf(fmt, ap);
    va_end(ap);
    fflush(NULL);
}

/* Let the Python option-aware environment callback reuse the native variadic
   logger. Passing the actual C function pointer preserves printf formatting; a
   fixed-signature ctypes callback cannot safely implement this ABI. */
__declspec(dllexport)
bool populate_core_log_interface(void* data)
{
    if (!data) return false;
    retro_log_callback cb;
    cb.log = core_log_cb;
    memcpy(data, &cb, sizeof(cb));
    return true;
}

static bool env_cb(unsigned cmd, void* data)
{
    /* libretro.h ORs this marker into experimental command IDs. The frontend
       must mask it out before dispatching the underlying environment command. */
    cmd &= ~RETRO_ENVIRONMENT_EXPERIMENTAL;
    switch (cmd)
    {
        case RETRO_ENVIRONMENT_GET_CAN_DUPE:
            if (data) { *(bool*)data = true; return true; }
            return false;

        case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
            if (data)
            {
                retro_log_callback cb;
                cb.log = core_log_cb;
                memcpy(data, &cb, sizeof(cb));
                return true;
            }
            return false;

        case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
            if (data)
            {
                static const char* system_dir = ".";
                *(const char**)data = system_dir;
                return true;
            }
            return false;

        case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
            if (data)
            {
                static const char* save_dir = ".";
                *(const char**)data = save_dir;
                return true;
            }
            return false;

        case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        {
            if (!data) return false;
            const int requested = *(const int*)data;
            if (requested != RETRO_PIXEL_FORMAT_RGB565 &&
                requested != RETRO_PIXEL_FORMAT_XRGB8888 &&
                requested != RETRO_PIXEL_FORMAT_0RGB1555)
                return false;
            current_pixel_format = requested;
            printf("[CORE] Pixel format accepted: %d\n", current_pixel_format);
            return true;
        }

        case RETRO_ENVIRONMENT_SET_GEOMETRY:
        {
            if (!data) return false;
            const retro_game_geometry* requested = (const retro_game_geometry*)data;
            const unsigned base_width = requested->base_width;
            const unsigned base_height = requested->base_height;
            float aspect = requested->aspect_ratio;
            if (base_width == 0 || base_height == 0 ||
                base_width > 16384u || base_height > 16384u)
                return false;
            if (aspect == 0.0f)
                aspect = (float)base_width / (float)base_height;
            /* These comparisons also reject NaN/infinity without depending on
               compiler-specific isfinite variants. */
            if (!(aspect >= 0.5f && aspect <= 3.0f))
                return false;

            /* libretro says max_width/max_height cannot be changed through
               SET_GEOMETRY. Preserve those limits and update only live fields. */
            if (runtime_geometry.base_width != base_width ||
                runtime_geometry.base_height != base_height ||
                runtime_geometry.aspect_ratio != aspect)
            {
                runtime_geometry.base_width = base_width;
                runtime_geometry.base_height = base_height;
                runtime_geometry.aspect_ratio = aspect;
                InterlockedIncrement(&runtime_geometry_revision);
            }
            return true;
        }

        case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
            /* The return value says the command is supported; the bool* also
               advertises that retro_input_state accepts JOYPAD_MASK (id 256). */
            if (data) { *(bool*)data = true; return true; }
            return false;

        case RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION:
            if (data)
            {
                *(unsigned*)data = 1;
                printf("[CORE] Disk control interface version requested -> 1\n");
                fflush(NULL);
                return true;
            }
            return false;

        case RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE:
            if (data)
            {
                memcpy(&disk_control_cb, data, sizeof(disk_control_cb));
                disk_control_available_flag = true;
                disk_control_ext_available_flag = false;
                printf("[CORE] Sega CD disk control v1 captured during init\n");
                fflush(NULL);
                return true;
            }
            disk_control_available_flag = false;
            return true;

        case RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE:
            if (data)
            {
                memcpy(&disk_control_ext_cb, data, sizeof(disk_control_ext_cb));
                disk_control_ext_available_flag = true;
                disk_control_available_flag = false;
                printf("[CORE] Sega CD disk control v2 captured during init\n");
                fflush(NULL);
                return true;
            }
            disk_control_ext_available_flag = false;
            return true;

        default:
            return false;
    }
}

/* Keep the native table used by load_rom_file/disk helpers in sync when the
   Python option-aware environment callback replaces env_cb before game load. */
__declspec(dllexport)
bool sync_disk_control_interface(unsigned interface_kind, void* data)
{
    if (interface_kind == 1u && data)
    {
        memcpy(&disk_control_cb, data, sizeof(disk_control_cb));
        memset(&disk_control_ext_cb, 0, sizeof(disk_control_ext_cb));
        disk_control_available_flag = true;
        disk_control_ext_available_flag = false;
        return true;
    }
    if (interface_kind == 2u && data)
    {
        memcpy(&disk_control_ext_cb, data, sizeof(disk_control_ext_cb));
        memset(&disk_control_cb, 0, sizeof(disk_control_cb));
        disk_control_ext_available_flag = true;
        disk_control_available_flag = false;
        return true;
    }
    memset(&disk_control_cb, 0, sizeof(disk_control_cb));
    memset(&disk_control_ext_cb, 0, sizeof(disk_control_ext_cb));
    disk_control_available_flag = false;
    disk_control_ext_available_flag = false;
    return true;
}

static LONG input_read(volatile LONG *value)
{
    return InterlockedCompareExchange(value, 0, 0);
}

static int16_t input_clamp_i16(LONG value)
{
    if (value < -32768L) value = -32768L;
    if (value > 32767L) value = 32767L;
    return (int16_t)value;
}

static void input_poll_cb(void)
{
    /* Mouse deltas are accumulated between frames and snapshotted once per
       libretro input poll. Every query made by the core during this frame sees
       the same delta rather than consuming it on the first query. */
    for (unsigned port = 0; port < MAX_INPUT_PORTS; ++port)
    {
        LONG dx = InterlockedExchange(&mouse_pending_dx[port], 0);
        LONG dy = InterlockedExchange(&mouse_pending_dy[port], 0);
        InterlockedExchange(&mouse_frame_dx[port], dx);
        InterlockedExchange(&mouse_frame_dy[port], dy);
    }
}

static int16_t input_state_cb(unsigned port, unsigned device, unsigned index, unsigned id)
{
    if (port >= MAX_INPUT_PORTS)
        return 0;

    /* Libretro controller subclasses encode the base device in the low byte.
       Keep the subclass for retro_set_controller_port_device(), but dispatch
       state queries by the base device as required by the API. */
    device &= RETRO_DEVICE_MASK;

    if (device == RETRO_DEVICE_JOYPAD)
    {
        if (id == RETRO_DEVICE_ID_JOYPAD_MASK)
        {
            uint16_t mask = 0;
            for (unsigned i = 0; i < 16; ++i)
                if (input_read(&key_state[port][i]))
                    mask |= (uint16_t)(1u << i);
            return (int16_t)mask;
        }
        if (id < 16)
            return (int16_t)(input_read(&key_state[port][id]) ? 1 : 0);
        return 0;
    }

    if (device == RETRO_DEVICE_MOUSE)
    {
        LONG buttons = input_read(&mouse_buttons[port]);
        switch (id)
        {
            case RETRO_DEVICE_ID_MOUSE_X: return input_clamp_i16(input_read(&mouse_frame_dx[port]));
            case RETRO_DEVICE_ID_MOUSE_Y: return input_clamp_i16(input_read(&mouse_frame_dy[port]));
            case RETRO_DEVICE_ID_MOUSE_LEFT: return (buttons & (1L << 0)) ? 1 : 0;
            case RETRO_DEVICE_ID_MOUSE_RIGHT: return (buttons & (1L << 1)) ? 1 : 0;
            case RETRO_DEVICE_ID_MOUSE_WHEELUP: return (buttons & (1L << 2)) ? 1 : 0;
            case RETRO_DEVICE_ID_MOUSE_WHEELDOWN: return (buttons & (1L << 3)) ? 1 : 0;
            case RETRO_DEVICE_ID_MOUSE_MIDDLE: return (buttons & (1L << 4)) ? 1 : 0;
            case RETRO_DEVICE_ID_MOUSE_HORIZ_WHEELUP: return (buttons & (1L << 5)) ? 1 : 0;
            case RETRO_DEVICE_ID_MOUSE_HORIZ_WHEELDOWN: return (buttons & (1L << 6)) ? 1 : 0;
            case RETRO_DEVICE_ID_MOUSE_BUTTON_4: return (buttons & (1L << 7)) ? 1 : 0;
            case RETRO_DEVICE_ID_MOUSE_BUTTON_5: return (buttons & (1L << 8)) ? 1 : 0;
            default: return 0;
        }
    }

    if (device == RETRO_DEVICE_POINTER)
    {
        switch (id)
        {
            case RETRO_DEVICE_ID_POINTER_X: return input_clamp_i16(input_read(&pointer_x[port]));
            case RETRO_DEVICE_ID_POINTER_Y: return input_clamp_i16(input_read(&pointer_y[port]));
            case RETRO_DEVICE_ID_POINTER_PRESSED: return input_read(&pointer_pressed[port]) ? 1 : 0;
            case RETRO_DEVICE_ID_POINTER_IS_OFFSCREEN: return input_read(&pointer_offscreen[port]) ? 1 : 0;
            default: return 0;
        }
    }

    if (device == RETRO_DEVICE_LIGHTGUN)
    {
        LONG buttons = input_read(&lightgun_buttons[port]);
        switch (id)
        {
            case RETRO_DEVICE_ID_LIGHTGUN_X: return input_clamp_i16(input_read(&mouse_frame_dx[port]));
            case RETRO_DEVICE_ID_LIGHTGUN_Y: return input_clamp_i16(input_read(&mouse_frame_dy[port]));
            case RETRO_DEVICE_ID_LIGHTGUN_SCREEN_X: return input_clamp_i16(input_read(&lightgun_x[port]));
            case RETRO_DEVICE_ID_LIGHTGUN_SCREEN_Y: return input_clamp_i16(input_read(&lightgun_y[port]));
            case RETRO_DEVICE_ID_LIGHTGUN_TRIGGER: return (buttons & (1L << 0)) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_AUX_A: return (buttons & (1L << 1)) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_AUX_B: return (buttons & (1L << 2)) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_AUX_C: return (buttons & (1L << 3)) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_START: return (buttons & (1L << 4)) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_SELECT: return (buttons & (1L << 5)) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_IS_OFFSCREEN: return input_read(&lightgun_offscreen[port]) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_RELOAD: return (buttons & (1L << 6)) ? 1 : 0;
            default: return 0;
        }
    }

    if (device == RETRO_DEVICE_ANALOG && index < 2 && id < 2)
        return input_clamp_i16(input_read(&analog_state[port][index][id]));

    return 0;
}

__declspec(dllexport)
bool set_pixel_format(int format)
{
    if (format != RETRO_PIXEL_FORMAT_RGB565 &&
        format != RETRO_PIXEL_FORMAT_XRGB8888 &&
        format != RETRO_PIXEL_FORMAT_0RGB1555)
        return false;
    current_pixel_format = format;
    return true;
}

static void video_cb(const void* data, unsigned width, unsigned height, size_t pitch)
{
    if (!data) return;

    const size_t bytes_per_pixel = (current_pixel_format == RETRO_PIXEL_FORMAT_XRGB8888)
        ? sizeof(uint32_t) : sizeof(uint16_t);
    unsigned h = height > FRAMEBUFFER_MAX_HEIGHT ? FRAMEBUFFER_MAX_HEIGHT : height;
    static volatile LONG pitch_warning_logged = 0;
    if ((size_t)width > ((size_t)-1 / bytes_per_pixel)
        || pitch < (size_t)width * bytes_per_pixel
        || (h > 1 && pitch > ((size_t)-1 / (size_t)(h - 1))))
    {
        if (InterlockedCompareExchange(&pitch_warning_logged, 1, 0) == 0)
            printf("[VIDEO][WARN] Invalid frame pitch: width=%u height=%u pitch=%zu bpp=%zu\n",
                   width, height, pitch, bytes_per_pixel);
        return;
    }

    unsigned w = width > FRAMEBUFFER_MAX_WIDTH ? FRAMEBUFFER_MAX_WIDTH : width;
    frame_width = w;
    frame_height = h;

    for (unsigned y = 0; y < h; ++y)
    {
        uint32_t* dst = &framebuffer[y * w];
        const uint8_t* row = (const uint8_t*)data + y * pitch;

        for (unsigned x = 0; x < w; ++x)
        {
            uint32_t out = 0xFF000000u;
            if (current_pixel_format == RETRO_PIXEL_FORMAT_RGB565)
            {
                uint16_t p;
                memcpy(&p, row + x * 2, sizeof(p));
                uint8_t r = (uint8_t)(((p >> 11) & 0x1F) * 255 / 31);
                uint8_t g = (uint8_t)(((p >> 5)  & 0x3F) * 255 / 63);
                uint8_t b = (uint8_t)((p & 0x1F) * 255 / 31);
                out |= ((uint32_t)r << 16) | ((uint32_t)g << 8) | b;
            }
            else if (current_pixel_format == RETRO_PIXEL_FORMAT_XRGB8888)
            {
                uint32_t p;
                memcpy(&p, row + x * 4, sizeof(p));
                out = p | 0xFF000000u;
            }
            else
            {
                uint16_t p;
                memcpy(&p, row + x * 2, sizeof(p));
                uint8_t r = (uint8_t)(((p >> 10) & 0x1F) * 255 / 31);
                uint8_t g = (uint8_t)(((p >> 5)  & 0x1F) * 255 / 31);
                uint8_t b = (uint8_t)((p & 0x1F) * 255 / 31);
                out |= ((uint32_t)r << 16) | ((uint32_t)g << 8) | b;
            }
            dst[x] = out;
        }
    }
}

static bool init_core_from_handle(HMODULE loaded_core, const char* display_path)
{
    core_handle = loaded_core;
    if (!core_handle)
    {
        printf("[CORE] DLL load failed: %lu\n", (unsigned long)GetLastError());
        return false;
    }
    printf("[CORE] Loading: %s\n", display_path ? display_path : "(path)");

    retro_set_environment_t set_env = (retro_set_environment_t)GetProcAddress(core_handle, "retro_set_environment");
    retro_set_video_refresh_t set_video = (retro_set_video_refresh_t)GetProcAddress(core_handle, "retro_set_video_refresh");
    retro_set_audio_sample_batch_t set_audio = (retro_set_audio_sample_batch_t)GetProcAddress(core_handle, "retro_set_audio_sample_batch");
    retro_set_input_poll_t set_input_poll = (retro_set_input_poll_t)GetProcAddress(core_handle, "retro_set_input_poll");
    retro_set_input_state_t set_input_state = (retro_set_input_state_t)GetProcAddress(core_handle, "retro_set_input_state");
    retro_init_t init = (retro_init_t)GetProcAddress(core_handle, "retro_init");

    retro_run_ptr = (retro_run_t)GetProcAddress(core_handle, "retro_run");
    retro_load_game_ptr = (retro_load_game_t)GetProcAddress(core_handle, "retro_load_game");
    retro_unload_game_ptr = (retro_unload_game_t)GetProcAddress(core_handle, "retro_unload_game");
    retro_deinit_ptr = (retro_deinit_t)GetProcAddress(core_handle, "retro_deinit");
    retro_set_controller_port_device_ptr = (retro_set_controller_port_device_t)GetProcAddress(core_handle, "retro_set_controller_port_device");
    retro_get_system_av_info_ptr = (retro_get_system_av_info_t)GetProcAddress(core_handle, "retro_get_system_av_info");
    retro_cheat_reset_ptr = (retro_cheat_reset_t)GetProcAddress(core_handle, "retro_cheat_reset");
    retro_cheat_set_ptr = (retro_cheat_set_t)GetProcAddress(core_handle, "retro_cheat_set");

    if (!init || !retro_run_ptr || !retro_load_game_ptr || !retro_unload_game_ptr || !set_env || !set_video || !set_audio || !set_input_poll || !set_input_state)
    {
        printf("[CORE] Missing required libretro export\n");
        FreeLibrary(core_handle);
        core_handle = NULL;
        return false;
    }

    memset((void*)key_state, 0, sizeof(key_state));
    memset((void*)mouse_pending_dx, 0, sizeof(mouse_pending_dx));
    memset((void*)mouse_pending_dy, 0, sizeof(mouse_pending_dy));
    memset((void*)mouse_frame_dx, 0, sizeof(mouse_frame_dx));
    memset((void*)mouse_frame_dy, 0, sizeof(mouse_frame_dy));
    memset((void*)mouse_buttons, 0, sizeof(mouse_buttons));
    memset((void*)pointer_x, 0, sizeof(pointer_x));
    memset((void*)pointer_y, 0, sizeof(pointer_y));
    memset((void*)pointer_pressed, 0, sizeof(pointer_pressed));
    memset((void*)pointer_offscreen, 0, sizeof(pointer_offscreen));
    memset((void*)lightgun_x, 0, sizeof(lightgun_x));
    memset((void*)lightgun_y, 0, sizeof(lightgun_y));
    memset((void*)lightgun_buttons, 0, sizeof(lightgun_buttons));
    memset((void*)lightgun_offscreen, 0, sizeof(lightgun_offscreen));
    memset((void*)analog_state, 0, sizeof(analog_state));
    rom_loaded = false;
    core_content_loaded = false;
    current_content_is_cd = false;
    current_pixel_format = RETRO_PIXEL_FORMAT_RGB565;
    runtime_geometry.base_width = 320u;
    runtime_geometry.base_height = 224u;
    runtime_geometry.max_width = FRAMEBUFFER_MAX_WIDTH;
    runtime_geometry.max_height = FRAMEBUFFER_MAX_HEIGHT;
    runtime_geometry.aspect_ratio = 4.0f / 3.0f;
    InterlockedExchange(&runtime_geometry_revision, 0);
    memset(&disk_control_cb, 0, sizeof(disk_control_cb));
    memset(&disk_control_ext_cb, 0, sizeof(disk_control_ext_cb));
    disk_control_available_flag = false;
    disk_control_ext_available_flag = false;

    set_env(env_cb);
    set_video(video_cb);
    set_audio(audio_cb);
    set_input_poll(input_poll_cb);
    set_input_state(input_state_cb);

    init();

    /* Controller profiles are applied by the Python frontend after native init.
       This keeps the standard core/bsnes on the standard JOYPAD device and prevents a
       Genesis-specific device=513 from reaching cores that do not implement it. */

    printf("[CORE] Initialized\n");
    return true;
}

__declspec(dllexport)
bool init_core(const char* path)
{
    if (!path) return false;
    return init_core_from_handle(LoadLibraryA(path), path);
}

__declspec(dllexport)
bool init_core_w(const wchar_t* path)
{
    if (!path) return false;
    HMODULE loaded_core = LoadLibraryW(path);
    if (!loaded_core)
    {
        printf("[CORE] Unicode DLL load failed: %lu\n", (unsigned long)GetLastError());
        fflush(NULL);
        return false;
    }
    return init_core_from_handle(loaded_core, "<Unicode core path>");
}

__declspec(dllexport)
bool disk_control_available(void)
{
    if (disk_control_available_flag) return true;
    if (disk_control_ext_available_flag) return true;
    return false;
}

__declspec(dllexport)
unsigned disk_get_num_images(void)
{
    if (disk_control_ext_available_flag && disk_control_ext_cb.get_num_images)
        return disk_control_ext_cb.get_num_images();
    if (disk_control_available_flag && disk_control_cb.get_num_images)
        return disk_control_cb.get_num_images();
    return 0;
}

__declspec(dllexport)
unsigned disk_get_image_index(void)
{
    if (disk_control_ext_available_flag && disk_control_ext_cb.get_image_index)
        return disk_control_ext_cb.get_image_index();
    if (disk_control_available_flag && disk_control_cb.get_image_index)
        return disk_control_cb.get_image_index();
    return 0;
}

__declspec(dllexport)
bool disk_get_eject_state(void)
{
    if (disk_control_ext_available_flag && disk_control_ext_cb.get_eject_state)
        return disk_control_ext_cb.get_eject_state();
    if (disk_control_available_flag && disk_control_cb.get_eject_state)
        return disk_control_cb.get_eject_state();
    return false;
}

__declspec(dllexport)
bool disk_set_eject_state(bool ejected)
{
    if (disk_control_ext_available_flag && disk_control_ext_cb.set_eject_state)
        return disk_control_ext_cb.set_eject_state(ejected);
    if (disk_control_available_flag && disk_control_cb.set_eject_state)
        return disk_control_cb.set_eject_state(ejected);
    return false;
}


static void native_eject_active_disk(const char* reason)
{
    if (!current_content_is_cd)
        return;
    if (!((disk_control_ext_available_flag || disk_control_available_flag) &&
          ((disk_control_ext_available_flag && disk_control_ext_cb.set_eject_state) ||
           (disk_control_available_flag && disk_control_cb.set_eject_state))))
        return;

    bool ejected = disk_set_eject_state(true);
    printf("[CORE] Sega CD disk eject %s: %s\n", reason, ejected ? "OK" : "FAILED");
    fflush(NULL);
}

__declspec(dllexport)
bool disk_set_image_index(unsigned index)
{
    if (disk_control_ext_available_flag && disk_control_ext_cb.set_image_index)
        return disk_control_ext_cb.set_image_index(index);
    if (disk_control_available_flag && disk_control_cb.set_image_index)
        return disk_control_cb.set_image_index(index);
    return false;
}

__declspec(dllexport)
bool load_rom_file(const char* path)
{
    if (!retro_load_game_ptr || !path) return false;

    const char* ext = strrchr(path, '.');
    bool is_cd = ext && (
        _stricmp(ext, ".cue") == 0 ||
        _stricmp(ext, ".iso") == 0 ||
        _stricmp(ext, ".chd") == 0 ||
        _stricmp(ext, ".m3u") == 0
    );

    retro_game_info info;
    memset(&info, 0, sizeof(info));
    info.path = path;
    info.meta = NULL;

    void* new_memory = NULL;
    size_t new_size = 0;

    if (is_cd)
    {
        info.data = NULL;
        info.size = 0;
        printf("[CORE] CD content: passing path directly (data=NULL)\n");
    }
    else
    {
        FILE* f = fopen(path, "rb");
        if (!f) { printf("[CORE] File open failed: %s\n", path); return false; }
        if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return false; }
        long end = ftell(f);
        if (end <= 0) { fclose(f); return false; }
        rewind(f);
        new_size = (size_t)end;
        new_memory = malloc(new_size);
        if (!new_memory) { fclose(f); return false; }
        if (fread(new_memory, 1, new_size, f) != new_size)
        {
            free(new_memory);
            fclose(f);
            return false;
        }
        fclose(f);
        info.data = new_memory;
        info.size = new_size;
        printf("[CORE] ROM size: %zu\n", new_size);
    }

    /* A libretro core must be cleanly unloaded before a new game is loaded.
       Keep the core DLL initialized so the established video/audio/input path
       remains unchanged. Crucially, keep new_memory alive until
       retro_load_game() returns: info.data must never point at freed memory. */
    if (core_content_loaded && retro_unload_game_ptr)
    {
        native_eject_active_disk("before game unload");
        retro_unload_game_ptr();
        core_content_loaded = false;
        rom_loaded = false;
        current_content_is_cd = false;
    }
    if (rom_memory)
    {
        free(rom_memory);
        rom_memory = NULL;
    }

    printf("[CORE] Calling retro_load_game\n");
    rom_loaded = retro_load_game_ptr(&info);
    core_content_loaded = rom_loaded;
    if (rom_loaded)
    {
        /* Commit ownership only after the core accepts the content. info.data
           remains backed by new_memory for the complete load callback. */
        rom_memory = new_memory;
        new_memory = NULL;
    }
    else if (new_memory)
    {
        free(new_memory);
        new_memory = NULL;
    }
    printf("[CORE] retro_load_game %s\n", rom_loaded ? "SUCCESS" : "FAILED");
    current_content_is_cd = rom_loaded && is_cd;

    if (rom_loaded)
    {
        unsigned rate = 44100;
        if (retro_get_system_av_info_ptr)
        {
            retro_system_av_info av;
            memset(&av, 0, sizeof(av));
            retro_get_system_av_info_ptr(&av);
            if (av.geometry.base_width > 0 && av.geometry.base_width <= 16384u &&
                av.geometry.base_height > 0 && av.geometry.base_height <= 16384u)
            {
                float aspect = av.geometry.aspect_ratio;
                if (aspect == 0.0f)
                    aspect = (float)av.geometry.base_width / (float)av.geometry.base_height;
                if (aspect >= 0.5f && aspect <= 3.0f)
                {
                    runtime_geometry.base_width = av.geometry.base_width;
                    runtime_geometry.base_height = av.geometry.base_height;
                    runtime_geometry.max_width = FRAMEBUFFER_MAX_WIDTH;
                    runtime_geometry.max_height = FRAMEBUFFER_MAX_HEIGHT;
                    runtime_geometry.aspect_ratio = aspect;
                    InterlockedIncrement(&runtime_geometry_revision);
                }
            }
            if (av.timing.sample_rate > 8000.0 && av.timing.sample_rate < 192000.0)
                rate = (unsigned)(av.timing.sample_rate + 0.5);
            native_audio_rate = rate;
            printf("[CORE] Timing: %.3f FPS, %.3f Hz audio\n", av.timing.fps, av.timing.sample_rate);
        }
        if (requested_audio_rate < 8000 || requested_audio_rate > 192000)
            requested_audio_rate = rate;
        audio_open(requested_audio_rate);
    }
    return rom_loaded;
}

static unsigned audio_mode_to_frames(unsigned mode)
{
    switch (mode) {
        case 1: return 512;
        case 2: return 1024;
        case 3: return 2048;
        case 4: return 4096;
        default: return AUDIO_FRAMES_PER_BUFFER;
    }
}

static unsigned audio_mode_to_latency_count(unsigned latency_mode)
{
    if (latency_mode == 1) return 4;
    if (latency_mode == 2) return 8;
    if (latency_mode == 3) return 12;
    return AUDIO_BUFFER_COUNT;
}

__declspec(dllexport)
void configure_audio(unsigned rate, unsigned latency_mode, unsigned buffer_mode, unsigned sync_enabled)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    if (rate < 8000 || rate > 192000) rate = 44100;
    unsigned frames = audio_mode_to_frames(buffer_mode);
    unsigned count = audio_mode_to_latency_count(latency_mode);
    bool reopen = (requested_audio_rate != rate)
               || (audio_buffer_frames != frames)
               || (audio_latency_buffer_count != count)
               || (audio_buffer_sync_enabled != (sync_enabled != 0));
    requested_audio_rate = rate;
    audio_buffer_frames = frames;
    audio_latency_buffer_count = count;
    audio_buffer_sync_enabled = sync_enabled ? true : false;
    if (reopen && rom_loaded && audio_is_open())
        audio_open_unlocked(requested_audio_rate);
    printf("[AUDIO] Config: %u Hz, %u-frame buffers, %u queue buffers, sync=%s\n",
           requested_audio_rate, audio_buffer_frames, audio_queue_limit(),
           audio_buffer_sync_enabled ? "ON" : "OFF");
    fflush(NULL);
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_buffer_size(unsigned mode)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    unsigned frames = audio_mode_to_frames(mode);
    if (frames != audio_buffer_frames)
    {
        audio_buffer_frames = frames;
        if (rom_loaded && audio_is_open()) audio_open_unlocked(requested_audio_rate);
    }
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_latency(unsigned latency_mode)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    unsigned count = audio_mode_to_latency_count(latency_mode);
    if (count != audio_latency_buffer_count)
    {
        audio_latency_buffer_count = count;
        if (rom_loaded && audio_is_open()) audio_open_unlocked(requested_audio_rate);
    }
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_buffer_sync(unsigned enabled)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    bool value = enabled != 0;
    if (audio_buffer_sync_enabled != value)
    {
        audio_buffer_sync_enabled = value;
        if (rom_loaded && audio_is_open()) audio_open_unlocked(requested_audio_rate);
    }
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_volume(unsigned percent)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    audio_volume_percent = percent > 100 ? 100 : percent;
    audio_apply_volume();
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_mute(unsigned muted)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    audio_muted = muted != 0;
    audio_apply_volume();
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

/* Exported backend identity is also a rebuild sentinel: an older bridge DLL
   must not pass the release export gate after this WASAPI implementation lands. */
__declspec(dllexport)
const char *get_audio_backend_name(void)
{
    const char *name = "uninitialized";
    AcquireSRWLockShared(&audio_lifecycle_lock);
    if (audio_backend == AUDIO_BACKEND_WASAPI_SHARED)
        name = "WASAPI Shared (SDL2)";
    else if (audio_backend == AUDIO_BACKEND_WAVEOUT_FALLBACK)
        name = "waveOut fallback";
    ReleaseSRWLockShared(&audio_lifecycle_lock);
    return name;
}

/* Read-only device enumeration. A temporary SDL audio init is shut down before
   returning, and enumeration never resets an already-running audio stream. */
__declspec(dllexport)
unsigned get_audio_output_device_count(void)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    audio_output_device_names_count = 0;
    bool temporary_init = false;
    bool api_ok = audio_load_sdl_api();
    if (api_ok && !audio_sdl_initialized)
    {
        if (sdl_audio_init("wasapi") == 0)
        {
            audio_sdl_initialized = true;
            temporary_init = true;
        }
        else
        {
            printf("[AUDIO][WARN] Could not initialize WASAPI to enumerate outputs: %s\n", audio_sdl_error_text());
            audio_shutdown_sdl();
            api_ok = false;
        }
    }
    if (api_ok && audio_sdl_initialized && sdl_get_num_audio_devices && sdl_get_audio_device_name)
    {
        int count = sdl_get_num_audio_devices(0);
        if (count < 0) count = 0;
        if (count > MAX_AUDIO_OUTPUT_DEVICES_BB) count = MAX_AUDIO_OUTPUT_DEVICES_BB;
        for (int i = 0; i < count; ++i)
        {
            const char *name = sdl_get_audio_device_name(i, 0);
            if (!name || !*name) continue;
            strncpy(audio_output_device_names[audio_output_device_names_count], name, AUDIO_OUTPUT_NAME_BYTES_BB - 1);
            audio_output_device_names[audio_output_device_names_count][AUDIO_OUTPUT_NAME_BYTES_BB - 1] = '\0';
            ++audio_output_device_names_count;
        }
    }
    if (temporary_init && !audio_sdl_device)
        audio_shutdown_sdl();
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
    return audio_output_device_names_count;
}

__declspec(dllexport)
const char *get_audio_output_device_name(unsigned index)
{
    const char *name = NULL;
    AcquireSRWLockShared(&audio_lifecycle_lock);
    if (index < audio_output_device_names_count)
        name = audio_output_device_names[index];
    ReleaseSRWLockShared(&audio_lifecycle_lock);
    return name;
}

__declspec(dllexport)
void set_audio_output_device(const char *utf8_name)
{
    char normalized[AUDIO_OUTPUT_NAME_BYTES_BB] = {0};
    if (utf8_name && *utf8_name)
    {
        strncpy(normalized, utf8_name, AUDIO_OUTPUT_NAME_BYTES_BB - 1);
        normalized[AUDIO_OUTPUT_NAME_BYTES_BB - 1] = '\0';
    }
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    if (strcmp(audio_requested_device_name, normalized) != 0)
    {
        strncpy(audio_requested_device_name, normalized, AUDIO_OUTPUT_NAME_BYTES_BB - 1);
        audio_requested_device_name[AUDIO_OUTPUT_NAME_BYTES_BB - 1] = '\0';
        audio_wasapi_runtime_failed = false;
        if (rom_loaded && audio_is_open())
            audio_open_unlocked(requested_audio_rate);
    }
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

/* Return queued PCM frames for the active output backend. This is read-only
   telemetry for the optional Audio/Video sync test; it does not touch the
   Genesis Plus GX core or video path. */
__declspec(dllexport)
unsigned get_audio_queue_frames(void)
{
    AcquireSRWLockShared(&audio_lifecycle_lock);
    unsigned total = 0;
    if (audio_backend == AUDIO_BACKEND_WASAPI_SHARED && audio_sdl_device && sdl_get_queued_audio_size)
        total = sdl_get_queued_audio_size(audio_sdl_device) /
            (AUDIO_CHANNELS * (unsigned)sizeof(int16_t));
    else if (audio_backend == AUDIO_BACKEND_WAVEOUT_FALLBACK && audio_out)
    {
        for (unsigned i = 0; i < AUDIO_BUFFER_COUNT; ++i)
        {
            if (audio_hdr[i].dwFlags & WHDR_INQUEUE)
                total += (unsigned)(audio_hdr[i].dwBufferLength / (AUDIO_CHANNELS * sizeof(int16_t)));
        }
    }
    ReleaseSRWLockShared(&audio_lifecycle_lock);
    return total;
}

__declspec(dllexport)
unsigned get_audio_queue_capacity_frames(void)
{
    AcquireSRWLockShared(&audio_lifecycle_lock);
    unsigned frames = audio_queue_capacity_frames();
    ReleaseSRWLockShared(&audio_lifecycle_lock);
    return frames;
}

__declspec(dllexport)
void set_audio_stereo_separation(unsigned percent)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    if (percent > 100) percent = 100;
    audio_stereo_separation = percent;
    printf("[AUDIO] Stereo separation: %u%%\n", audio_stereo_separation);
    fflush(NULL);
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_channels(unsigned mono)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    audio_channels_mono = mono ? 1u : 0u;
    printf("[AUDIO] Channels: %s\n", audio_channels_mono ? "mono" : "stereo");
    fflush(NULL);
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_fm_psg_balance(unsigned mode)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    if (mode > 2) mode = 0;
    audio_fm_psg_balance = mode;
    audio_balance_prev_l = 0.0;
    audio_balance_prev_r = 0.0;
    const char* name = (mode == 1) ? "FM+" :
                       (mode == 2) ? "PSG+" : "normal";
    printf("[AUDIO] FM/PSG balance: %s\n", name);
    fflush(NULL);
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_filter(unsigned mode)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    if (mode > 3) mode = 0;
    audio_filter_mode = mode;
    /* Reset state on mode changes to avoid carrying the previous filter's
       transient into a new mode. */
    audio_filter_prev_l = 0.0;
    audio_filter_prev_r = 0.0;
    const char* name = (mode == 1) ? "low" :
                       (mode == 2) ? "medium" :
                       (mode == 3) ? "high" : "off";
    printf("[AUDIO] Filter: %s\n", name);
    fflush(NULL);
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void set_audio_rate(unsigned rate)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    if (rate != 22050 && rate != 44100 && rate != 48000)
        rate = 44100;
    requested_audio_rate = rate;
    if (audio_is_open())
    {
        if (rom_loaded)
            printf("[AUDIO] Requested output rate: %u Hz (native core: %u Hz)\n",
                   requested_audio_rate, native_audio_rate);
        audio_open_unlocked(requested_audio_rate);
    }
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void test_audio(void)
{
    AcquireSRWLockExclusive(&audio_lifecycle_lock);
    if (!audio_is_open() && !audio_open_unlocked(requested_audio_rate))
    {
        ReleaseSRWLockExclusive(&audio_lifecycle_lock);
        return;
    }
    const unsigned total_frames = requested_audio_rate * 3 / 4;
    int16_t tone[AUDIO_FRAMES_PER_BUFFER_MAX * AUDIO_CHANNELS];
    unsigned generated = 0;
    unsigned wait_loops = 0;
    while (generated < total_frames)
    {
        int slot = audio_find_free_slot();
        if (slot < 0)
        {
            if (++wait_loops >= 2000)
            {
                printf("[AUDIO] Test tone queue did not drain within timeout\n");
                break;
            }
            Sleep(2);
            continue;
        }
        wait_loops = 0;
        unsigned chunk = total_frames - generated;
        if (chunk > audio_buffer_frames) chunk = audio_buffer_frames;
        for (unsigned i = 0; i < chunk; ++i)
        {
            double t = (double)(generated + i) / (double)requested_audio_rate;
            int16_t sample = (int16_t)(sin(t * 2.0 * 3.141592653589793 * 440.0) * 18000.0);
            tone[i * 2 + 0] = sample;
            tone[i * 2 + 1] = sample;
        }
        memcpy(audio_data[slot], tone, chunk * AUDIO_CHANNELS * sizeof(int16_t));
        size_t accepted = audio_submit_slot(slot, chunk);
        if (accepted == 0) {
            if (++wait_loops >= 2000) {
                printf("[AUDIO] Test tone queue did not accept data within timeout\n");
                break;
            }
            Sleep(2);
            continue;
        }
        generated += (unsigned)accepted;
    }
    printf("[AUDIO] Test tone queued: %u frames (%.3f sec)\n", generated,
           requested_audio_rate ? (double)generated / (double)requested_audio_rate : 0.0);
    fflush(NULL);
    ReleaseSRWLockExclusive(&audio_lifecycle_lock);
}

__declspec(dllexport)
void step_frame(void)
{
    /* Libretro cores generally expect retro_run() to be driven serially.
       Drop an overlapping/reentrant frame request rather than running the
       same core concurrently and corrupting its state or callback buffers. */
    if (InterlockedCompareExchange(&step_frame_active, 1, 0) != 0)
        return;

    if (rom_loaded && retro_run_ptr)
        retro_run_ptr();

    InterlockedExchange(&step_frame_active, 0);
}

__declspec(dllexport)
void* get_frame_buffer(void)
{
    return framebuffer;
}

/* button is a libretro JOYPAD id (0..15), not a Win32 virtual-key code. */
__declspec(dllexport)
void set_button_state_player(int player, int button, bool pressed)
{
    if (player >= 0 && (unsigned)player < MAX_INPUT_PORTS && button >= 0 && button < 16)
        InterlockedExchange(&key_state[player][button], pressed ? 1 : 0);
}

__declspec(dllexport)
bool set_core_controller_port_device(unsigned port, unsigned device)
{
    if (!core_handle || !retro_set_controller_port_device_ptr || port >= MAX_INPUT_PORTS)
        return false;
    retro_set_controller_port_device_ptr(port, device);
    return true;
}

/* Relative mouse deltas are accumulated until input_poll_cb snapshots them. */
__declspec(dllexport)
void set_mouse_state_player(int port, int dx, int dy, unsigned buttons)
{
    if (port < 0 || (unsigned)port >= MAX_INPUT_PORTS)
        return;
    if (dx) InterlockedExchangeAdd(&mouse_pending_dx[port], dx);
    if (dy) InterlockedExchangeAdd(&mouse_pending_dy[port], dy);
    InterlockedExchange(&mouse_buttons[port], (LONG)(buttons & 0x1FFu));
}

__declspec(dllexport)
void set_pointer_state_player(int port, int x, int y, bool pressed, bool offscreen)
{
    if (port < 0 || (unsigned)port >= MAX_INPUT_PORTS)
        return;
    InterlockedExchange(&pointer_x[port], (LONG)(x < -32768 ? -32768 : (x > 32767 ? 32767 : x)));
    InterlockedExchange(&pointer_y[port], (LONG)(y < -32768 ? -32768 : (y > 32767 ? 32767 : y)));
    InterlockedExchange(&pointer_pressed[port], pressed ? 1 : 0);
    InterlockedExchange(&pointer_offscreen[port], offscreen ? 1 : 0);
}

/* Lightgun buttons bit 0..6: trigger, aux-A/cursor, aux-B/turbo,
   aux-C, start, select, forced off-screen reload. */
__declspec(dllexport)
void set_lightgun_state_player(int port, int x, int y, unsigned buttons, bool offscreen)
{
    if (port < 0 || (unsigned)port >= MAX_INPUT_PORTS)
        return;
    InterlockedExchange(&lightgun_x[port], (LONG)(x < -32768 ? -32768 : (x > 32767 ? 32767 : x)));
    InterlockedExchange(&lightgun_y[port], (LONG)(y < -32768 ? -32768 : (y > 32767 ? 32767 : y)));
    InterlockedExchange(&lightgun_buttons[port], (LONG)(buttons & 0x7Fu));
    InterlockedExchange(&lightgun_offscreen[port], offscreen ? 1 : 0);
}

__declspec(dllexport)
void set_analog_state_player(int port, unsigned index, int x, int y)
{
    if (port < 0 || (unsigned)port >= MAX_INPUT_PORTS || index >= 2)
        return;
    InterlockedExchange(&analog_state[port][index][0], (LONG)(x < -32768 ? -32768 : (x > 32767 ? 32767 : x)));
    InterlockedExchange(&analog_state[port][index][1], (LONG)(y < -32768 ? -32768 : (y > 32767 ? 32767 : y)));
}

__declspec(dllexport)
bool core_cheat_api_available(void)
{
    return core_handle && retro_cheat_reset_ptr && retro_cheat_set_ptr;
}

__declspec(dllexport)
bool core_cheat_reset(void)
{
    if (!core_cheat_api_available() || !rom_loaded)
        return false;
    retro_cheat_reset_ptr();
    return true;
}

__declspec(dllexport)
bool core_cheat_set(unsigned index, bool enabled, const char* code)
{
    if (!core_cheat_api_available() || !rom_loaded || !code)
        return false;
    retro_cheat_set_ptr(index, enabled, code);
    return true;
}

__declspec(dllexport)
void set_button_state(int button, bool pressed)
{
    set_button_state_player(0, button, pressed);
}

static int map_vkey_to_id(int vkey, int player)
{
    if (player == 0)
    {
        switch (vkey)
        {
            case 0x26: return RETRO_DEVICE_ID_JOYPAD_UP;
            case 0x28: return RETRO_DEVICE_ID_JOYPAD_DOWN;
            case 0x25: return RETRO_DEVICE_ID_JOYPAD_LEFT;
            case 0x27: return RETRO_DEVICE_ID_JOYPAD_RIGHT;
            case 0x53: return RETRO_DEVICE_ID_JOYPAD_B;      /* S */
            case 0x41: return RETRO_DEVICE_ID_JOYPAD_Y;      /* A */
            case 0x44: return RETRO_DEVICE_ID_JOYPAD_A;      /* D */
            case 0x57: return RETRO_DEVICE_ID_JOYPAD_X;      /* W */
            case 0x51: return RETRO_DEVICE_ID_JOYPAD_L;      /* Q */
            case 0x45: return RETRO_DEVICE_ID_JOYPAD_R;      /* E */
            case 0x0D: return RETRO_DEVICE_ID_JOYPAD_START;  /* Enter */
            case 0x20: return RETRO_DEVICE_ID_JOYPAD_SELECT; /* Space */
        }
    }
    else
    {
        /* Player 2: I/K/J/L = D-pad, U/O/P = A/B/C, 7/8/9 = X/Y/Z,
           Right Shift = START, Right Ctrl = MODE. */
        switch (vkey)
        {
            case 0x49: return RETRO_DEVICE_ID_JOYPAD_UP;      /* I */
            case 0x4B: return RETRO_DEVICE_ID_JOYPAD_DOWN;    /* K */
            case 0x4A: return RETRO_DEVICE_ID_JOYPAD_LEFT;   /* J */
            case 0x4C: return RETRO_DEVICE_ID_JOYPAD_RIGHT;  /* L */
            case 0x55: return RETRO_DEVICE_ID_JOYPAD_Y;      /* U = Genesis A */
            case 0x4F: return RETRO_DEVICE_ID_JOYPAD_B;      /* O = Genesis B */
            case 0x50: return RETRO_DEVICE_ID_JOYPAD_A;      /* P = Genesis C */
            case 0x37: return RETRO_DEVICE_ID_JOYPAD_L;      /* 7 = Genesis X */
            case 0x38: return RETRO_DEVICE_ID_JOYPAD_X;      /* 8 = Genesis Y */
            case 0x39: return RETRO_DEVICE_ID_JOYPAD_R;      /* 9 = Genesis Z */
            case VK_RSHIFT: return RETRO_DEVICE_ID_JOYPAD_START;
            case VK_RCONTROL: return RETRO_DEVICE_ID_JOYPAD_SELECT;
        }
    }
    return -1;
}

__declspec(dllexport)
void keyboard_event_player(int player, int vkey, bool pressed)
{
    int id = map_vkey_to_id(vkey, player);
    if (id >= 0)
        set_button_state_player(player, id, pressed);
}

/* Backward-compatible entry point: Player 1. */
__declspec(dllexport)
void keyboard_event(int vkey, bool pressed)
{
    keyboard_event_player(0, vkey, pressed);
}

__declspec(dllexport)
unsigned get_frame_width(void)
{
    return frame_width;
}

__declspec(dllexport)
unsigned get_frame_height(void)
{
    return frame_height;
}

__declspec(dllexport)
float get_runtime_aspect_ratio(void)
{
    const float ratio = runtime_geometry.aspect_ratio;
    return (ratio >= 0.5f && ratio <= 3.0f) ? ratio : (4.0f / 3.0f);
}

__declspec(dllexport)
unsigned get_runtime_geometry_revision(void)
{
    return (unsigned)InterlockedCompareExchange(&runtime_geometry_revision, 0, 0);
}

/* Unload the bootstrap ROM before bsnes retro_load_game_special(), but leave
   the native frontend's run/audio path initialized. This separates actual core
   content ownership from rom_loaded, which continues to gate step_frame(). */
__declspec(dllexport)
bool unload_game_for_special_subsystem(void)
{
    if (!core_handle || !retro_unload_game_ptr)
        return false;

    if (core_content_loaded)
    {
        native_eject_active_disk("before special subsystem unload");
        retro_unload_game_ptr();
        core_content_loaded = false;
        current_content_is_cd = false;
    }
    /* The bootstrap ROM buffer is owned by the frontend, but the core may
       retain info.data until retro_unload_game() completes. Release it only
       after the core has relinquished that bootstrap content. */
    if (rom_memory)
    {
        free(rom_memory);
        rom_memory = NULL;
    }
    return true;
}

/* Commit a successful retro_load_game_special() to the native lifecycle state.
   This must be called immediately after the core reports successful loading so
   shutdown_core() unloads the special content exactly once. */
__declspec(dllexport)
bool mark_special_subsystem_loaded(void)
{
    if (!core_handle || !retro_unload_game_ptr)
        return false;
    core_content_loaded = true;
    rom_loaded = true;
    current_content_is_cd = false;
    return true;
}

__declspec(dllexport)
void shutdown_core(void)
{
    /* Shutdown order is intentional: stop audio first, then release the
       active Sega CD disk/content while the core and disk-control callbacks
       are still valid, then unload/deinit the core. This is required so a
       CHD opened through the core is not left locked when TEMP cleanup runs. */
    audio_close();

    native_eject_active_disk("during native shutdown");

    if (core_content_loaded && retro_unload_game_ptr)
        retro_unload_game_ptr();
    core_content_loaded = false;
    rom_loaded = false;
    current_content_is_cd = false;

    if (retro_deinit_ptr)
        retro_deinit_ptr();

    if (rom_memory)
    {
        free(rom_memory);
        rom_memory = NULL;
    }

    if (core_handle)
    {
        FreeLibrary(core_handle);
        core_handle = NULL;
    }

    retro_run_ptr = NULL;
    retro_load_game_ptr = NULL;
    retro_unload_game_ptr = NULL;
    retro_deinit_ptr = NULL;
    retro_set_controller_port_device_ptr = NULL;
    retro_get_system_av_info_ptr = NULL;
    retro_cheat_reset_ptr = NULL;
    retro_cheat_set_ptr = NULL;
    memset(&disk_control_cb, 0, sizeof(disk_control_cb));
    memset(&disk_control_ext_cb, 0, sizeof(disk_control_ext_cb));
    disk_control_available_flag = false;
    disk_control_ext_available_flag = false;
    memset((void*)key_state, 0, sizeof(key_state));
    memset((void*)mouse_pending_dx, 0, sizeof(mouse_pending_dx));
    memset((void*)mouse_pending_dy, 0, sizeof(mouse_pending_dy));
    memset((void*)mouse_frame_dx, 0, sizeof(mouse_frame_dx));
    memset((void*)mouse_frame_dy, 0, sizeof(mouse_frame_dy));
    memset((void*)mouse_buttons, 0, sizeof(mouse_buttons));
    memset((void*)pointer_x, 0, sizeof(pointer_x));
    memset((void*)pointer_y, 0, sizeof(pointer_y));
    memset((void*)pointer_pressed, 0, sizeof(pointer_pressed));
    memset((void*)pointer_offscreen, 0, sizeof(pointer_offscreen));
    memset((void*)lightgun_x, 0, sizeof(lightgun_x));
    memset((void*)lightgun_y, 0, sizeof(lightgun_y));
    memset((void*)lightgun_buttons, 0, sizeof(lightgun_buttons));
    memset((void*)lightgun_offscreen, 0, sizeof(lightgun_offscreen));
    memset((void*)analog_state, 0, sizeof(analog_state));
}
