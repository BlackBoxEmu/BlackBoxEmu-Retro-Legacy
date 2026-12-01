#!/usr/bin/env python3
"""Launch BlackBoxEmu from source with opt-in UI/frame profiling and capture a report.

This helper and the BAT wrapper are developer tools. build_blackbox_exe.spec does not
bundle this script, other tests, or any BAT file into dist/BlackBoxEmu.exe.
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    app = ROOT / "main.py"
    if not app.is_file():
        print(f"[ERROR] Source entrypoint missing: {app}", file=sys.stderr)
        return 2

    log_dir = ROOT / "build" / "logs"
    temp_dir = ROOT / "build" / "temp"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        temp_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"[ERROR] Cannot create project-local diagnostics folders: {exc}", file=sys.stderr)
        return 2

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = log_dir / f"full_diagnostics_{stamp}.log"
    env = os.environ.copy()
    env.update({
        "BLACKBOXEMU_DIAGNOSTICS": "1",
        "BLACKBOXEMU_FRAME_PROFILE": "1",
        "PYTHONUTF8": "1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "TEMP": str(temp_dir),
        "TMP": str(temp_dir),
        "TMPDIR": str(temp_dir),
    })
    command = [sys.executable, str(app), *sys.argv[1:]]

    print(f"[INFO] Launching source application with opt-in diagnostics.")
    print(f"[INFO] Report: {report}")
    print("[INFO] Use the app normally, reproduce the issue, and close the app to finish logging.")
    try:
        with report.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write("BlackBoxEmu V2.0 runtime/frame diagnostics\n")
            stream.write(f"Started: {datetime.now().isoformat(timespec='seconds')}\n")
            stream.write(f"Project: {ROOT}\n")
            stream.write(f"Python: {sys.version.replace(os.linesep, ' ')}\n")
            stream.write(f"Command: {command!r}\n\n")
            stream.flush()
            result = subprocess.run(
                command,
                cwd=ROOT,
                env=env,
                stdout=stream,
                stderr=subprocess.STDOUT,
                check=False,
            )
            stream.write(f"\nExit code: {result.returncode}\n")
            stream.write(f"Finished: {datetime.now().isoformat(timespec='seconds')}\n")
    except OSError as exc:
        print(f"[ERROR] Could not start/record diagnostic run: {exc}", file=sys.stderr)
        return 2

    print(f"[INFO] Diagnostic report saved: {report}")
    return int(result.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
