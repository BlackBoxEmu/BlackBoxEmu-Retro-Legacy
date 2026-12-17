"""VID/PID-aware physical game-controller identification helpers.

SDL2's GameController database already maps raw device buttons to its canonical
A/B/X/Y/shoulder tokens. These helpers only correct the exceptional case where
an SDL mapping explicitly opts into Nintendo's printed face-button labels, so
BlackBoxEmu's existing position-based console layout stays intact by default.
"""
from __future__ import annotations

# Vendor/product IDs are USB IDs exposed by SDL2; zero means unavailable.
# Unknown devices keep SDL's normalized mapping and the project's locked profile.
_CONTROLLER_IDS = {
    (0x045E, 0x028E): {"name": "Xbox 360 Controller", "layout": "standard", "normalize_face_labels": False},
    (0x045E, 0x02EA): {"name": "Xbox One Controller", "layout": "standard", "normalize_face_labels": False},
    (0x054C, 0x05C4): {"name": "Sony DualShock 4", "layout": "standard", "normalize_face_labels": False},
    (0x054C, 0x09CC): {"name": "Sony DualShock 4", "layout": "standard", "normalize_face_labels": False},
    (0x054C, 0x0CE6): {"name": "Sony DualSense", "layout": "standard", "normalize_face_labels": False},
    (0x057E, 0x2009): {"name": "Nintendo Switch Pro Controller", "layout": "nintendo-label-aware", "normalize_face_labels": True},
}


def identify_controller(vendor_id: int, product_id: int, fallback_name: str = "") -> dict:
    """Return a fresh identity/layout descriptor without changing input bindings."""
    try:
        vendor = int(vendor_id) & 0xFFFF
        product = int(product_id) & 0xFFFF
    except (TypeError, ValueError):
        vendor, product = 0, 0
    known = _CONTROLLER_IDS.get((vendor, product), {})
    return {
        "vendor_id": vendor,
        "product_id": product,
        "key": f"{vendor:04X}:{product:04X}" if vendor and product else "unknown",
        "name": known.get("name") or str(fallback_name or "Unknown controller"),
        "layout": known.get("layout", "SDL-standard"),
        "normalize_face_labels": bool(known.get("normalize_face_labels", False)),
    }


def mapping_uses_physical_labels(mapping_text: str) -> bool:
    """True only when SDL's resolved mapping explicitly opts into physical labels."""
    mapping = str(mapping_text or "")
    return (
        "hint:SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1" in mapping
        and "hint:!SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1" not in mapping
    )


def normalize_face_button_token(token: str, identity: dict, mapping_text: str = "") -> str:
    """Normalize Nintendo printed-label maps back to position-based SDL tokens.

    This is conditional on both the Nintendo VID/PID and SDL's resolved mapping
    declaring the physical-label hint. Every other controller preserves tokens.
    """
    value = str(token or "")
    if not identity or not identity.get("normalize_face_labels") or not mapping_uses_physical_labels(mapping_text):
        return value
    return {"A": "B", "B": "A", "X": "Y", "Y": "X"}.get(value, value)



def find_pathless_xbox_duplicate_ids(devices) -> set[int]:
    """Return pathless SDL instance IDs shadowed by a pathful Microsoft pad.

    On Windows, SDL2 can briefly enumerate one Xbox controller twice through
    different input backends after reconnect: a pathless Windows.Gaming.Input
    entry and the same physical device through a normal HID/XInput-backed path.
    Only the pathless entry is suppressed, and only when a matching Microsoft
    VID/PID with a real device path is present in the same inventory snapshot.

    Two physical controllers with the same VID/PID and distinct non-empty paths
    are preserved. A pathless device is also preserved when no matching physical
    path is present, so devices that expose no path still work normally.
    """
    records = []
    pathful_ids = set()
    for device in devices or ():
        try:
            instance_id = int(device.get("instance_id"))
            vendor_id = int(device.get("vendor_id", 0)) & 0xFFFF
            product_id = int(device.get("product_id", 0)) & 0xFFFF
        except (AttributeError, TypeError, ValueError, OverflowError):
            continue
        if instance_id < 0 or vendor_id != 0x045E or product_id == 0:
            continue
        path = str(device.get("path") or "").strip()
        identity = (vendor_id, product_id)
        records.append((instance_id, identity, bool(path)))
        if path:
            pathful_ids.add(identity)

    return {
        instance_id
        for instance_id, identity, has_path in records
        if not has_path and identity in pathful_ids
    }
