#!/usr/bin/env python3
"""Regression checks for durable atomic save-state file replacement."""
from pathlib import Path
import ctypes
import tempfile
import ast
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.bridge import BlackBoxBridge
SRC = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
TREE = ast.parse(SRC)
CLS = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == "BlackBoxBridge")
METHODS = {n.name: n for n in CLS.body if isinstance(n, ast.FunctionDef)}

def source(name):
    node = METHODS[name]
    return "\n".join(SRC.splitlines()[node.lineno - 1:node.end_lineno])

def check(ok, what):
    if not ok: raise AssertionError(what)
    print("PASS:", what)

save = source("save_state")
metadata = source("_write_state_slots_metadata")
check("f.flush()" in save and "os.fsync(f.fileno())" in save and "os.replace(temp_path, path)" in save,
      "save-state bytes are flushed and fsynced before atomic replacement")
check(save.index("os.fsync(f.fileno())") < save.index("os.replace(temp_path, path)"),
      "state replacement happens only after fsync returns")
check("f.flush()" in metadata and "os.fsync(f.fileno())" in metadata and "os.replace(temp, self.state_slots_metadata_path)" in metadata,
      "save-slot metadata is flushed and fsynced before atomic replacement")
check(metadata.index("os.fsync(f.fileno())") < metadata.index("os.replace(temp, self.state_slots_metadata_path)"),
      "metadata replacement happens only after fsync returns")

with tempfile.TemporaryDirectory(prefix="bb-state-metadata-") as temp:
    bridge = BlackBoxBridge.__new__(BlackBoxBridge)
    metadata_path = Path(temp) / "slots.json"
    bridge.state_slots_metadata_path = str(metadata_path)

    loaded, readable = bridge._load_state_slots_metadata()
    check(readable and loaded == {}, "a missing slot index is a valid empty state")

    metadata_path.write_text('{"1": {"game_name": "existing"}}', encoding="utf-8")
    loaded, readable = bridge._load_state_slots_metadata()
    check(readable and loaded["1"]["game_name"] == "existing",
          "a valid existing slot index is loaded unchanged")

    corrupt_bytes = b'{not valid json'
    metadata_path.write_bytes(corrupt_bytes)
    loaded, readable = bridge._load_state_slots_metadata()
    check(not readable and loaded == {} and metadata_path.read_bytes() == corrupt_bytes,
          "a damaged slot index is reported without replacing the original file")

    bridge.current_rom_path = None
    bridge.current_source_path = None
    bridge.current_source_kind = "none"
    bridge.current_archive_member = None
    bridge._rom_fingerprint = lambda _path: None
    write_calls = []
    bridge._write_state_slots_metadata = lambda data: write_calls.append(data) or True
    check(not bridge._record_state_slot(1, str(Path(temp) / "game.state1")) and not write_calls,
          "saving metadata refuses to overwrite an unreadable existing index")

with tempfile.TemporaryDirectory(prefix="bb-state-save-corrupt-index-") as temp:
    bridge = BlackBoxBridge.__new__(BlackBoxBridge)
    bridge.rom_loaded = True
    metadata_path = Path(temp) / "slots.json"
    metadata_path.write_bytes(b"{broken index")
    bridge.state_slots_metadata_path = str(metadata_path)
    state_path = Path(temp) / "game.state1"
    state_path.write_bytes(b"ORIGINAL")
    serialize_calls = []

    class _CoreMustNotSerialize:
        @staticmethod
        def retro_serialize_size():
            serialize_calls.append("size")
            return 4
        @staticmethod
        def retro_serialize(_buffer, _size):
            serialize_calls.append("serialize")
            return True

    bridge._core_api = _CoreMustNotSerialize()
    bridge._state_path = lambda _slot: str(state_path)
    ok, saved_path, reason = bridge.save_state(1)
    check(not ok and saved_path == str(state_path) and reason == "metadata_unavailable"
          and not serialize_calls and state_path.read_bytes() == b"ORIGINAL",
          "a damaged slot index blocks serialization before an existing slot can be replaced")

with tempfile.TemporaryDirectory(prefix="bb-state-save-partial-") as temp:
    bridge = BlackBoxBridge.__new__(BlackBoxBridge)
    bridge.rom_loaded = True
    class _SerializableCore:
        @staticmethod
        def retro_serialize_size():
            return 4
        @staticmethod
        def retro_serialize(buffer, _size):
            ctypes.memmove(buffer, b"DATA", 4)
            return True
    bridge._core_api = _SerializableCore()
    bridge._load_state_slots_metadata = lambda: ({}, True)
    state_path = Path(temp) / "game.state1"
    bridge._state_path = lambda _slot: str(state_path)
    bridge._record_state_slot = lambda _slot, _path: False
    ok, saved_path, reason = bridge.save_state(1)
    check(not ok and saved_path == str(state_path) and reason == "metadata_failed"
          and state_path.read_bytes() == b"DATA",
          "save reports an index failure instead of falsely claiming a fully indexed slot")

print("TEST 17 save durability checks passed")
