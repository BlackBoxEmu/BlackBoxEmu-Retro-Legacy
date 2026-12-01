"""Stable choices shared by the settings UI and JSON sanitizer.

Keep persisted tokens here so UI labels and validation use one definition.
"""

NESTOPIA_FDS_SAVE_CHOICES = [
    ("sav_ups", "SAV + UPS (по умолчанию)", "SAV + UPS (default)"),
    ("ups", "UPS (Nestopia Standalone)", "UPS (Nestopia Standalone)"),
    ("ips", "IPS (Mesen)", "IPS (Mesen)"),
]

NESTOPIA_PALETTE_CHOICES = [
    ("consumer", "Consumer", "Consumer"),
    ("canonical", "Canonical", "Canonical"),
    ("alternative", "Alternative", "Alternative"),
    ("cxa2025as", "CXA2025AS (US)", "CXA2025AS (US)"),
    ("cxa2025as_jp", "CXA2025AS (Japan)", "CXA2025AS (Japan)"),
    ("royaltea", "Royaltea (по умолчанию)", "Royaltea (default)"),
    ("digital-prime-fbx", "Digital Prime FBX", "Digital Prime FBX"),
    ("magnum-fbx", "Magnum FBX", "Magnum FBX"),
    ("smoothv2-fbx", "Smooth V2 FBX", "Smooth V2 FBX"),
    ("composite-direct-fbx", "Composite Direct FBX", "Composite Direct FBX"),
    ("pvm-style-d93-fbx", "PVM-style D93 FBX", "PVM-style D93 FBX"),
    ("ntsc-hardware-fbx", "NTSC Hardware FBX", "NTSC Hardware FBX"),
    ("nes-classic-fbx-fs", "NES Classic FBX", "NES Classic FBX"),
    ("restored-wii-vc", "Restored Wii VC", "Restored Wii VC"),
    ("wii-vc", "Wii Virtual Console", "Wii Virtual Console"),
    ("raw", "Raw", "Raw"),
    ("custom", "Custom (custom.pal)", "Custom (custom.pal)"),
]
