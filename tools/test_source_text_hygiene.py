#!/usr/bin/env python3
"""Keep project source files consistently encoded and free of trailing whitespace."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SUFFIXES = {".py", ".c", ".h", ".bat", ".spec", ".json"}
UTF8_BOM = b"\xef\xbb\xbf"


def main() -> int:
    errors: list[str] = []
    checked = 0

    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SOURCE_SUFFIXES:
            continue
        if any(part in {"__pycache__", ".git"} for part in path.parts):
            continue

        relative = path.relative_to(ROOT)
        content = path.read_bytes()
        checked += 1

        if content.startswith(UTF8_BOM):
            errors.append(f"{relative}: UTF-8 BOM is not used in project source files")

        try:
            content.decode("utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"{relative}: source is not valid UTF-8 ({exc})")
            continue

        for line_number, line in enumerate(content.splitlines(keepends=True), 1):
            body = line.rstrip(b"\r\n")
            if body.endswith((b" ", b"\t")):
                errors.append(f"{relative}:{line_number}: trailing whitespace")

    if errors:
        for error in errors:
            print(f"[FAIL] {error}")
        print(f"Source text hygiene: {len(errors)} issue(s) in {checked} files")
        return 1

    print(f"[PASS] Source text hygiene: {checked} files, UTF-8, no BOM, no trailing whitespace")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
