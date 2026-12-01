#!/usr/bin/env python3
"""Regression tests for per-core keyboard layouts and unsupported controls."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gui.keyboard_profiles import (
    KEYBOARD_ACTION_KEYS,
    KEYBOARD_SUPPORTED_ACTIONS,
    KEYBOARD_UNUSED,
    make_default_keyboard_profiles,
    normalize_keyboard_profiles,
)


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    settings = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    profiles = normalize_keyboard_profiles(settings.get("keyboard_profiles"))

    # The existing Genesis layout, including every direction, is a fixed baseline.
    p1 = profiles["genesis"]["player1"]
    p2 = profiles["genesis"]["player2"]
    check(tuple(p1[k] for k in ("A", "B", "C", "X", "Y", "Z")) == ("A", "S", "D", "Q", "W", "E"), "Genesis Player 1 ABC-ASD / XYZ-QWE changed")
    check(tuple(p2[k] for k in ("A", "B", "C", "X", "Y", "Z")) == ("L", ";", "'", "P", "[", "]"), "Genesis Player 2 keyboard layout changed")
    directions = ("UP", "DOWN", "LEFT", "RIGHT")
    for player in ("player1", "player2"):
        for engine in ("genesis", "nestopia", "bsnes", "mgba"):
            check(
                tuple(profiles[engine][player][k] for k in directions)
                == tuple(profiles["genesis"][player][k] for k in directions),
                f"{engine}/{player}: D-pad keys changed",
            )

    genesis_unsupported = ("L", "R", "SELECT")
    check(all(a not in KEYBOARD_SUPPORTED_ACTIONS["genesis"] for a in genesis_unsupported), "Genesis unused L/R/SELECT rows must be locked")
    check(all(profiles["genesis"][p][a] == KEYBOARD_UNUSED for p in ("player1", "player2") for a in genesis_unsupported), "Genesis unused rows must show UNUSED for both players")
    check("MODE" in KEYBOARD_SUPPORTED_ACTIONS["genesis"], "Genesis MODE must be a supported keyboard action")
    check((p1["MODE"], p2["MODE"]) == ("Space", "Right Ctrl"), "Genesis MODE defaults must be Space / Right Ctrl")
    # Existing installs may still persist MODE="UNUSED" from the prior build.
    migrated = make_default_keyboard_profiles({
        "player1": {"MODE": KEYBOARD_UNUSED},
        "player2": {"MODE": KEYBOARD_UNUSED},
    })
    check(migrated["genesis"]["player1"]["MODE"] == "Space", "Legacy Genesis Player 1 MODE=UNUSED was not migrated to Space")
    check(migrated["genesis"]["player2"]["MODE"] == "Right Ctrl", "Legacy Genesis Player 2 MODE=UNUSED was not migrated to Right Ctrl")
    legacy_saved = {"genesis": {"player1": {"MODE": KEYBOARD_UNUSED}, "player2": {"MODE": KEYBOARD_UNUSED}}}
    migrated_saved = normalize_keyboard_profiles(legacy_saved, migrated)
    check(migrated_saved["genesis"]["player1"]["MODE"] == "Space", "Old nested Player 1 MODE sentinel overrides the active default")
    check(migrated_saved["genesis"]["player2"]["MODE"] == "Right Ctrl", "Old nested Player 2 MODE sentinel overrides the active default")

    for engine in ("nestopia", "bsnes"):
        p1 = profiles[engine]["player1"]
        p2 = profiles[engine]["player2"]
        check((p1["A"], p1["B"], p1["X"], p1["Y"]) == ("S", "A", "Q", "W"), f"{engine}: Player 1 B/A -> A/S and X/Y -> Q/W mapping incorrect")
        check((p2["A"], p2["B"], p2["X"], p2["Y"]) == (";", "L", "P", "["), f"{engine}: Player 2 per-player key layout incorrect")
        check(all(p1[a] == KEYBOARD_UNUSED and p2[a] == KEYBOARD_UNUSED for a in ("C", "Z", "MODE")), f"{engine}: unsupported C/Z/MODE actions must be disabled for both players")
        check(all(a in KEYBOARD_SUPPORTED_ACTIONS[engine] for a in ("UP", "DOWN", "LEFT", "RIGHT", "A", "B", "X", "Y", "SELECT", "START")), f"{engine}: supported keyboard action mask incomplete")

    nes_p1 = profiles["nestopia"]["player1"]
    nes_p2 = profiles["nestopia"]["player2"]
    check(all(nes_p1[a] == KEYBOARD_UNUSED and nes_p2[a] == KEYBOARD_UNUSED for a in ("L", "R")), "Nestopia L/R must be marked unsupported")
    check(profiles["bsnes"]["player1"]["L"] == "R" and profiles["bsnes"]["player1"]["R"] == "F", "bsnes Player 1 L/R -> R/F changed")
    check(profiles["bsnes"]["player2"]["L"] == "U" and profiles["bsnes"]["player2"]["R"] == "I", "bsnes Player 2 L/R assignments changed")

    mgba_p1 = profiles["mgba"]["player1"]
    mgba_p2 = profiles["mgba"]["player2"]
    check((mgba_p1["A"], mgba_p1["B"], mgba_p1["L"], mgba_p1["R"]) == ("S", "A", "R", "F"), "mGBA Player 1 A/B/L/R defaults incorrect")
    check((mgba_p2["A"], mgba_p2["B"], mgba_p2["L"], mgba_p2["R"]) == (";", "L", "U", "I"), "mGBA Player 2 A/B/L/R defaults incorrect")
    check(all(mgba_p1[a] == KEYBOARD_UNUSED and mgba_p2[a] == KEYBOARD_UNUSED for a in ("C", "X", "Y", "Z", "MODE")), "mGBA unsupported keyboard actions must be disabled")
    check(all(a in KEYBOARD_SUPPORTED_ACTIONS["mgba"] for a in ("UP", "DOWN", "LEFT", "RIGHT", "A", "B", "L", "R", "SELECT", "START")), "mGBA keyboard action mask incomplete")

    # Deliberately malicious saved values cannot enable unsupported actions.
    tampered = json.loads(json.dumps(profiles))
    for engine in ("genesis", "nestopia", "bsnes", "mgba"):
        for action in KEYBOARD_ACTION_KEYS:
            if action not in KEYBOARD_SUPPORTED_ACTIONS[engine]:
                tampered[engine]["player1"][action] = "F12"
                tampered[engine]["player2"][action] = "F11"
    normalized = normalize_keyboard_profiles(tampered)
    for engine in ("genesis", "nestopia", "bsnes", "mgba"):
        for action in KEYBOARD_ACTION_KEYS:
            if action not in KEYBOARD_SUPPORTED_ACTIONS[engine]:
                check(normalized[engine]["player1"][action] == KEYBOARD_UNUSED, f"{engine}/{action}: unsupported mapping bypassed lock")
                check(normalized[engine]["player2"][action] == KEYBOARD_UNUSED, f"{engine}/P2/{action}: unsupported mapping bypassed lock")

    print("[PASS] Legacy profiles preserved; mGBA keyboard actions and both players verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
