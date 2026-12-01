#!/usr/bin/env python3
"""Run BlackBoxEmu's source-level regression suite and keep a complete log.

Default: serially execute every tools/test_*.py. Use --list to inspect discovery,
--only name1.py,name2.py to select tests, and --timeout 120 to set each test's
per-process timeout. The runner does not replace a Windows GUI/native-runtime test.
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = ROOT / "tools"
LOG_PATH = ROOT / "build" / "logs" / "audit_test_pack_latest.log"


def discover() -> list[Path]:
    return sorted(p for p in TEST_DIR.glob("test_*.py") if p.is_file())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="list tests without running them")
    parser.add_argument("--only", default="", help="comma-separated test filenames (or names without .py)")
    parser.add_argument("--timeout", type=int, default=120, help="timeout in seconds for each individual test (default: 120)")
    args = parser.parse_args()
    if args.timeout < 1:
        parser.error("--timeout must be positive")

    tests = discover()
    if args.only.strip():
        requested = [item.strip() for item in args.only.split(",") if item.strip()]
        normalized = {name if name.endswith(".py") else name + ".py" for name in requested}
        by_name = {p.name: p for p in tests}
        unknown = sorted(normalized - by_name.keys())
        if unknown:
            parser.error("unknown test(s): " + ", ".join(unknown))
        tests = [by_name[name] for name in sorted(normalized)]

    if args.list:
        for path in tests:
            print(path.name)
        print(f"Total: {len(tests)} test scripts")
        return 0

    if not tests:
        print("[FAIL] No test_*.py scripts were discovered.", file=sys.stderr)
        return 2

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    started = time.monotonic()
    log_lines: list[str] = [
        "BlackBoxEmu V2.0 — source regression test pack",
        f"Started: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"Python: {sys.version.replace(chr(10), ' ')}",
        f"Root: {ROOT}",
        f"Selected tests: {len(tests)}",
        "Note: source-level/platform-adapted checks only; Windows native GUI/audio/GPU runtime requires a separate Windows run.",
        "",
    ]
    LOG_PATH.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    failures: list[str] = []

    for index, path in enumerate(tests, 1):
        label = f"[{index:02d}/{len(tests):02d}] {path.name}"
        print(f"[RUN ] {label}", flush=True)
        test_started = time.monotonic()
        output_error = ""
        # Stream test output straight to the report file. Capturing every child
        # in PIPE can hang when a test launches a helper that inherits stdout;
        # a regular file keeps the runner independent of pipe EOF propagation.
        try:
            with LOG_PATH.open("a", encoding="utf-8", newline="\n") as log:
                log.write(f"\n===== {label} =====\n")
                log.flush()
                process_options = {
                    "cwd": ROOT,
                    "stdout": log,
                    "stderr": subprocess.STDOUT,
                    "env": env,
                }
                if os.name == "nt":
                    process_options["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                else:
                    process_options["start_new_session"] = True
                proc = subprocess.Popen([sys.executable, str(path)], **process_options)
                try:
                    return_code = proc.wait(timeout=args.timeout)
                except subprocess.TimeoutExpired:
                    # A test can launch a helper that inherits the log handle.
                    # Terminate the full test process group so a child cannot
                    # outlive the timed-out test and stall the pack runner.
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=10, check=False,
                        )
                    else:
                        try:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)
                    raise
            elapsed = time.monotonic() - test_started
            status = "PASS" if return_code == 0 else f"FAIL (exit {return_code})"
        except subprocess.TimeoutExpired:
            elapsed = time.monotonic() - test_started
            status = f"TIMEOUT (>{args.timeout}s)"
            output_error = f"Runner: terminated test process group after {args.timeout} seconds.\n"
        except OSError as exc:
            elapsed = time.monotonic() - test_started
            status = f"ERROR ({exc})"
            output_error = f"Runner failed to launch test: {exc}\n"

        record = f"{status} | {path.name} | {elapsed:.2f}s"
        print(f"[{ 'PASS' if status == 'PASS' else 'FAIL'}] {path.name} ({elapsed:.1f}s)", flush=True)
        with LOG_PATH.open("a", encoding="utf-8", newline="\n") as log:
            log.write(record + "\n")
            if output_error:
                log.write(output_error)
            log.write("\n")
        if status != "PASS":
            failures.append(record)

    elapsed = time.monotonic() - started
    passed = len(tests) - len(failures)
    final_lines = [
        "",
        f"Finished: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"Summary: {passed}/{len(tests)} passed; {len(failures)} failed; elapsed {elapsed:.1f}s",
    ]
    if failures:
        final_lines.extend(["Failures:", *failures])
    with LOG_PATH.open("a", encoding="utf-8", newline="\n") as log:
        log.write("\n".join(final_lines) + "\n")
    print(final_lines[-1], flush=True)
    print(f"Full log: {LOG_PATH}", flush=True)
    if failures:
        for item in failures:
            print("  " + item, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
