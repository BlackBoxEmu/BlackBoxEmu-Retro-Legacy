"""Console-specific Xbox controller layouts and libretro action routing.

Keyboard bindings are intentionally kept outside this module. These profiles
only describe the physical Xbox GameController tokens and how those tokens are
translated for the currently active libretro core.
"""
from __future__ import annotations

from copy import deepcopy

CONTROLLER_ACTION_KEYS = (
    "UP", "DOWN", "LEFT", "RIGHT",
    "A", "B", "C", "X", "Y", "Z",
    "L", "R", "SELECT", "START", "MODE",
)

DIRECTIONS = {
    "UP": "DPAD_UP",
    "DOWN": "DPAD_DOWN",
    "LEFT": "DPAD_LEFT",
    "RIGHT": "DPAD_RIGHT",
}

_COMMON = {
    **DIRECTIONS,
    "SELECT": "BACK",
    "START": "START",
    "MODE": "BACK",
}

# A field marked UNUSED stays visible in the shared controls editor for the
# keyboard profile, but is disabled in the gamepad column for cores that do not
# expose that native action.
UNUSED = "UNUSED"

_CONTROLLER_PROFILES = {
    "genesis": {
        "A": "X",       # Genesis A -> Xbox X
        "B": "A",       # Genesis B -> Xbox A
        "C": "B",       # Genesis C -> Xbox B
        "X": "LB",      # Genesis X -> Xbox LB
        "Y": "Y",       # Genesis Y -> Xbox Y
        "Z": "RB",      # Genesis Z -> Xbox RB
        "L": "LT",      # LT duplicates Genesis X (same RetroPad ID)
        "R": "RT",      # RT duplicates Genesis Z (same RetroPad ID)
    },
    "nestopia": {
        "A": "B",       # NES A -> Xbox B
        "B": "A",       # NES B -> Xbox A
        "C": UNUSED,
        "X": "X",       # Turbo B -> Xbox X (translated to RetroPad Y)
        "Y": "Y",       # Turbo A -> Xbox Y (translated to RetroPad X)
        "Z": UNUSED,
        "L": UNUSED,
        "R": UNUSED,
        "MODE": UNUSED,
    },
    "bsnes": {
        "A": "B",       # SNES A -> Xbox B
        "B": "A",       # SNES B -> Xbox A
        "C": UNUSED,
        "X": "Y",       # SNES X -> Xbox Y
        "Y": "X",       # SNES Y -> Xbox X
        "Z": UNUSED,
        "L": "LB",      # LB and LT both act as SNES L
        "R": "RB",      # RB and RT both act as SNES R
        "MODE": UNUSED,
    },
    "mgba": {
        "A": "B", "B": "A", "C": UNUSED,
        "X": UNUSED, "Y": UNUSED, "Z": UNUSED,
        "L": "LB", "R": "RB", "MODE": UNUSED,
    },
}


def make_default_controller_profiles() -> dict:
    """Return a fresh complete, two-player profile set."""
    result = {}
    for engine, actions in _CONTROLLER_PROFILES.items():
        players = {}
        for player in (1, 2):
            profile = dict(_COMMON)
            profile.update(actions)
            players[f"player{player}"] = profile
        result[engine] = players
    return result


DEFAULT_CONTROLLER_PROFILES = make_default_controller_profiles()

# These IDs are deliberately separate from the existing keyboard action map in
# MainWindow. They correspond to the console-native names used in each core.
CONTROLLER_RETRO_ACTION_IDS = {
    "genesis": {
        "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
        "A": 1, "B": 0, "C": 8, "X": 9, "Y": 10, "Z": 11,
        # Xbox LT/RT duplicate LB/RB for Sega X/Z, rather than introducing new
        # gameplay functions on the Genesis 6-button controller.
        "L": 9, "R": 11,
        "SELECT": 2, "MODE": 2, "START": 3,
    },
    "nestopia": {
        "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
        "A": 8, "B": 0,
        # Nestopia binds Turbo B to RetroPad Y (1) and Turbo A to RetroPad X (9).
        "X": 1, "Y": 9,
        "SELECT": 2, "MODE": 2, "START": 3,
    },
    "bsnes": {
        "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
        "B": 0, "Y": 1, "A": 8, "X": 9,
        "L": 10, "R": 11,
        "SELECT": 2, "MODE": 2, "START": 3,
    },
    "mgba": {
        "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
        "B": 0, "A": 8, "L": 10, "R": 11,
        "SELECT": 2, "START": 3,
    },
}

CONTROLLER_SUPPORTED_ACTIONS = {
    # Keep Genesis' stored Xbox mapping byte-for-byte unchanged. The physical
    # View/BACK button is exposed as MODE (RetroPad SELECT ID 2); the separate
    # SELECT row and L/R rows remain presentation-locked and ignored.
    "genesis": frozenset((
        "UP", "DOWN", "LEFT", "RIGHT", "A", "B", "C", "X", "Y", "Z", "START", "MODE",
    )),
    "nestopia": frozenset((
        "UP", "DOWN", "LEFT", "RIGHT", "A", "B", "X", "Y", "SELECT", "START",
    )),
    "bsnes": frozenset((
        "UP", "DOWN", "LEFT", "RIGHT", "A", "B", "X", "Y", "L", "R", "SELECT", "START",
    )),
    "mgba": frozenset((
        "UP", "DOWN", "LEFT", "RIGHT", "A", "B", "L", "R", "SELECT", "START",
    )),
}


def normalize_controller_profiles(value, defaults=None) -> dict:
    """Merge an untrusted persisted profile dictionary with known defaults."""
    base = deepcopy(defaults if isinstance(defaults, dict) else DEFAULT_CONTROLLER_PROFILES)
    if not isinstance(value, dict):
        return base
    for engine in ("genesis", "nestopia", "bsnes", "mgba"):
        engine_value = value.get(engine)
        if not isinstance(engine_value, dict):
            continue
        for player in ("player1", "player2"):
            player_value = engine_value.get(player)
            if not isinstance(player_value, dict):
                continue
            for action in CONTROLLER_ACTION_KEYS:
                token = player_value.get(action)
                if isinstance(token, str) and token.strip():
                    base[engine][player][action] = token.strip().upper() if token.strip().upper() == "UNUSED" else token.strip()
    return base
