"""Read and write Libretro Database .cht cheat files without GUI dependencies."""
from __future__ import annotations

import os
import re

_CHT_ENTRY_RE = re.compile(r"^\s*cheat(\d+)_(desc|code|enable)\s*=\s*(.*?)\s*$", re.IGNORECASE)


def _unquote(value: str) -> str:
    text = str(value or "").strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1]
    return text.replace(r'\"', '"').replace(r'\\', '\\').replace(r'\n', '\n')


def _quote(value: str) -> str:
    text = str(value or "").replace("\\", "\\\\").replace('"', r'\"').replace("\n", r"\n")
    return f'"{text}"'


def parse_libretro_cht_text(source: str) -> list[dict]:
    """Parse the indexed cheat0_desc/code/enable entries from a .cht file."""
    parsed = {}
    for line in str(source or "").splitlines():
        match = _CHT_ENTRY_RE.match(line)
        if not match:
            continue
        index, field, raw_value = int(match.group(1)), match.group(2).casefold(), match.group(3)
        parsed.setdefault(index, {})[field] = _unquote(raw_value)

    result = []
    for index in sorted(parsed):
        record = parsed[index]
        code = str(record.get("code", "")).strip()
        if not code:
            continue
        enabled_token = str(record.get("enable", "false")).strip().casefold()
        result.append({
            "description": str(record.get("desc", "")).strip() or f"Cheat {index + 1}",
            "code": code,
            "enabled": enabled_token in {"true", "1", "yes", "on"},
        })
    if not result:
        raise ValueError("No compatible cheat0_desc/cheat0_code entries found")
    return result


def read_libretro_cht(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
        return parse_libretro_cht_text(handle.read())


def write_libretro_cht(path: str, entries) -> None:
    normalized = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        code = str(entry.get("code", "") or "").strip()
        if not code:
            continue
        normalized.append({
            "description": str(entry.get("description", "") or f"Cheat {len(normalized) + 1}").strip(),
            "code": code,
            "enabled": bool(entry.get("enabled", True)),
        })
    lines = [f'cheats = "{len(normalized)}"']
    for index, entry in enumerate(normalized):
        lines.append(f'cheat{index}_desc = {_quote(entry["description"])}')
        lines.append(f'cheat{index}_code = {_quote(entry["code"])}')
        lines.append(f'cheat{index}_enable = {"true" if entry["enabled"] else "false"}')
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
