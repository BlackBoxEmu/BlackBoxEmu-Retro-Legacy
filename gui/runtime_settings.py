# -*- coding: utf-8 -*-
"""Pure helpers for comparing runtime settings snapshots.

Kept outside the Qt window module so this contract can be tested without importing the GUI.
"""

_MISSING = object()


def _runtime_settings_changed_keys(previous, current):
    """Return changed top-level setting keys; ``None`` means first application.

    Settings dictionaries contain nested controller profiles, shader parameters
    and runtime paths, so the caller stores a deep snapshot. Keeping this helper
    pure makes the diff contract testable without importing Qt/SDL.
    """
    if previous is None:
        return None
    previous = previous if isinstance(previous, dict) else {}
    current = current if isinstance(current, dict) else {}
    return {
        key for key in (set(previous) | set(current))
        if previous.get(key, _MISSING) != current.get(key, _MISSING)
    }
