#!/usr/bin/env python3
"""Fail closed before a launcher writes project data from Windows/WinRAR Temp."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def is_temporary_project_root(project_root: str) -> bool:
    candidate = os.path.normcase(os.path.realpath(os.path.abspath(project_root)))
    roots = [os.environ.get("TEMP", ""), os.environ.get("TMP", "")]
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    roots.append(os.path.join(system_root, "Temp"))
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        roots.append(os.path.join(local_app_data, "Temp"))
    for value in roots:
        if not value:
            continue
        root = os.path.normcase(os.path.realpath(os.path.abspath(value)))
        try:
            if os.path.commonpath([root, candidate]) == root:
                return True
        except (ValueError, OSError):
            continue
    return any(part.casefold().startswith("rar$") for part in Path(candidate).parts)


def main() -> int:
    project_root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    if is_temporary_project_root(project_root):
        print(
            "[ERROR] BlackBoxEmu must not run or build from Windows Temp / a WinRAR Rar$ folder. "
            "Extract the complete ZIP into a permanent project directory first.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
