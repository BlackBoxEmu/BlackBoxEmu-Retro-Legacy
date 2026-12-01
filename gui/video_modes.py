"""Shared video-mode schema used by settings validation and both renderers.

Resolution entries are logical fullscreen viewports. They never switch the
physical Windows display mode or resize the normal application window.
"""
from __future__ import annotations

RESOLUTION_AUTO = "Автоматически"
RESOLUTION_DIMENSIONS = (
    "1280×720",
    "1280×800",
    "1280×1024",
    "1366×768",
    "1600×900",
    "1920×1080",
    "2560×1440",
    "3840×2160",
)
RESOLUTION_CHOICES_RU = (RESOLUTION_AUTO, *RESOLUTION_DIMENSIONS)
RESOLUTION_CHOICES_EN = ("Automatic", *RESOLUTION_DIMENSIONS)
RESOLUTION_VIEWPORTS = {
    "1280×720": (1280, 720),
    "1280×800": (1280, 800),
    "1280×1024": (1280, 1024),
    "1366×768": (1366, 768),
    "1600×900": (1600, 900),
    "1920×1080": (1920, 1080),
    "2560×1440": (2560, 1440),
    "3840×2160": (3840, 2160),
}


def normalize_resolution_mode(value: object) -> str:
    """Return a canonical logical viewport value.

    ``System``/``Системное`` was accepted by early validators but never had a
    distinct renderer behavior. Migrate it (and other automatic aliases) to
    Automatic instead of preserving an invisible, ambiguous setting.
    Unknown or malformed values also fall back safely to Automatic.
    """
    raw = str(value or "").strip()
    key = raw.casefold()
    if key in {"", "auto", "automatic", "авто", "автоматически", "system", "системное"}:
        return RESOLUTION_AUTO

    # Tolerate legacy dimensions written with ASCII x and optional spaces.
    compact = raw.lower().replace(" ", "").replace("×", "x")
    for label in RESOLUTION_DIMENSIONS:
        if label.lower().replace("×", "x") == compact:
            return label
    return RESOLUTION_AUTO
