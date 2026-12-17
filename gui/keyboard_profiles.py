"""Per-core keyboard layouts for BlackBoxEmu.

Genesis defaults intentionally preserve the long-standing user-confirmed
layout. Nestopia and bsnes follow their native pad actions and expose only
buttons supported by the selected core. The four directional keys are copied
verbatim from the legacy map for every core.
"""
from __future__ import annotations

from copy import deepcopy

KEYBOARD_ACTION_KEYS = (
    "UP", "DOWN", "LEFT", "RIGHT",
    "A", "B", "C", "X", "Y", "Z",
    "L", "R", "SELECT", "START", "MODE",
)
KEYBOARD_UNUSED = "UNUSED"
KEYBOARD_ENGINES = ("genesis", "nestopia", "bsnes", "mgba")

DEFAULT_PLAYER_KEYS = {
    "player1": {
        "UP": "VK_UP", "DOWN": "VK_DOWN", "LEFT": "VK_LEFT", "RIGHT": "VK_RIGHT",
        "A": "A", "B": "S", "C": "D", "X": "Q", "Y": "W", "Z": "E",
        "L": "R", "R": "F", "SELECT": "Tab", "START": "Enter", "MODE": "Space",
    },
    "player2": {
        "UP": "NUM 5", "DOWN": "NUM 2", "LEFT": "NUM 1", "RIGHT": "NUM 3",
        "A": "L", "B": ";", "C": "'", "X": "P", "Y": "[", "Z": "]",
        "L": "U", "R": "I", "SELECT": "Backspace", "START": "Right Shift", "MODE": "Right Ctrl",
    },
}

KEYBOARD_SUPPORTED_ACTIONS = {
    # Preserve the user-fixed Genesis D-pad and ABC/XYZ layout. Genesis MODE
    # is a valid core input and is mapped to Space (P1) / Right Ctrl (P2).
    # The separate SELECT label and L/R rows remain unavailable for Genesis.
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


def make_default_keyboard_profiles(player_defaults=None) -> dict:
    """Create all per-core keyboard maps, optionally based on legacy per-player keys.

    ``player_defaults`` may contain player1/player2 maps from an older settings
    file. This makes the first migration preserve any user's Genesis layout and
    derives separate NES/SNES profiles from those keys.
    """
    supplied = player_defaults if isinstance(player_defaults, dict) else {}
    genesis = {}
    for player_name in ("player1", "player2"):
        source = supplied.get(player_name)
        if not isinstance(source, dict):
            source = DEFAULT_PLAYER_KEYS[player_name]
        normalized = {}
        for action in KEYBOARD_ACTION_KEYS:
            token = source.get(action, DEFAULT_PLAYER_KEYS[player_name][action])
            if not isinstance(token, str) or not token.strip():
                token = DEFAULT_PLAYER_KEYS[player_name][action]
            # Earlier builds locked Genesis MODE and wrote "UNUSED" into the
            # legacy flat settings. Since MODE is active again, migrate that
            # old sentinel to the documented default instead of displaying it
            # as a remappable-but-dead key.
            if action == "MODE" and token.strip().upper() == KEYBOARD_UNUSED:
                token = DEFAULT_PLAYER_KEYS[player_name][action]
            normalized[action] = token.strip()
        genesis[player_name] = normalized

    result = {"genesis": deepcopy(genesis), "nestopia": {}, "bsnes": {}, "mgba": {}}
    for player_name in ("player1", "player2"):
        base = genesis[player_name]
        # NES/SNES face-button order is B,A. Keep the player's existing physical
        # keys, but swap the logical A/B action slots to get B/A -> A/S (P1) and
        # the matching dedicated P2 pair. X/Y retain Q/W (P1) or P/[ (P2).
        nes = dict(base)
        nes["A"], nes["B"] = base["B"], base["A"]
        for action in ("C", "Z", "L", "R", "MODE"):
            nes[action] = KEYBOARD_UNUSED
        result["nestopia"][player_name] = nes

        snes = dict(base)
        snes["A"], snes["B"] = base["B"], base["A"]
        for action in ("C", "Z", "MODE"):
            snes[action] = KEYBOARD_UNUSED
        # L/R are intentionally unchanged: R/F for P1 and U/I for P2.
        result["bsnes"][player_name] = snes

        gba = dict(base)
        gba["A"], gba["B"] = base["B"], base["A"]
        for action in ("C", "X", "Y", "Z", "MODE"):
            gba[action] = KEYBOARD_UNUSED
        result["mgba"][player_name] = gba

    # Keep the shared editor rows explicit for every core. Unsupported rows
    # are visible as a red dot and are not remappable, even in default settings.
    for engine, engine_profiles in result.items():
        supported = KEYBOARD_SUPPORTED_ACTIONS[engine]
        for player_name in ("player1", "player2"):
            for action in KEYBOARD_ACTION_KEYS:
                if action not in supported:
                    engine_profiles[player_name][action] = KEYBOARD_UNUSED
    return result


DEFAULT_KEYBOARD_PROFILES = make_default_keyboard_profiles()


def normalize_keyboard_profiles(value, defaults=None) -> dict:
    """Normalize settings and force unsupported action slots to UNUSED."""
    base = deepcopy(defaults if isinstance(defaults, dict) else DEFAULT_KEYBOARD_PROFILES)
    if not isinstance(value, dict):
        value = {}
    for engine in KEYBOARD_ENGINES:
        engine_value = value.get(engine)
        if not isinstance(engine_value, dict):
            continue
        supported = KEYBOARD_SUPPORTED_ACTIONS[engine]
        for player_name in ("player1", "player2"):
            player_value = engine_value.get(player_name)
            if not isinstance(player_value, dict):
                continue
            target = base[engine][player_name]
            for action in KEYBOARD_ACTION_KEYS:
                if action not in supported:
                    target[action] = KEYBOARD_UNUSED
                    continue
                token = player_value.get(action)
                if isinstance(token, str) and token.strip() and token.strip().upper() != KEYBOARD_UNUSED:
                    target[action] = token.strip()
    # Even malformed persisted settings cannot reactivate a button the core
    # does not support or expose it as a remappable keyboard control.
    for engine in KEYBOARD_ENGINES:
        supported = KEYBOARD_SUPPORTED_ACTIONS[engine]
        for player_name in ("player1", "player2"):
            for action in KEYBOARD_ACTION_KEYS:
                if action not in supported:
                    base[engine][player_name][action] = KEYBOARD_UNUSED
    return base
