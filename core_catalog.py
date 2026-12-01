from dataclasses import dataclass
import re
from typing import Tuple


@dataclass(frozen=True)
class SystemSpec:
    key: str
    ru: str
    en: str
    engine: str
    extensions: Tuple[str, ...]


# Core filenames are deliberately centralized. The manifest verifies each
# bundled binary before the native bridge activates it.
ENGINE_CORE_FILES = {
    "genesis": "genesis_plus_gx_libretro.dll",
    "bsnes": "bsnes_libretro.dll",
    "nestopia": "nestopia_libretro.dll",
    "mgba": "mgba_libretro.dll",
}

ENGINE_LABELS_RU = {
    "genesis": "Genesis Plus GX",
    "bsnes": "bsnes",
    "nestopia": "Nestopia",
    "mgba": "mGBA",
}

ENGINE_LABELS_EN = {
    "genesis": "Genesis Plus GX",
    "bsnes": "bsnes",
    "nestopia": "Nestopia",
    "mgba": "mGBA",
}


# One shared region/system selector for the whole frontend. At runtime the bridge
# translates a shared choice only into tokens supported by the active core.
# The bundled bsnes DLL does not expose a region-override option; it remains on
# cartridge/core detection and the UI explains this instead of pretending otherwise.
SHARED_REGION_CHOICES = (
    ("auto", "Автоматически — по игре", "Automatic — from game"),
    ("ntsc-u", "NTSC-U — США — 60 Гц", "NTSC-U — USA — 60 Hz"),
    ("pal", "PAL — Европа — 50 Гц", "PAL — Europe — 50 Hz"),
    ("ntsc-j", "NTSC-J — Япония — 60 Гц", "NTSC-J — Japan — 60 Hz"),
    ("famicom", "Famicom — Япония (NES)", "Famicom — Japan (NES)"),
    ("dendy", "Dendy — 50 Гц (NES-совместимая)", "Dendy — 50 Hz (NES-compatible)"),
)

# Kept as a module-level compatibility alias for older imports. All four
# cores use the same UI list; the bridge performs per-core translation.
REGION_CHOICES = {engine: SHARED_REGION_CHOICES for engine in ("genesis", "bsnes", "nestopia", "mgba")}


def region_engine_for_selection(selected_engine: str, selected_system: str) -> str:
    """Resolve which core's region menu should be shown for current preferences."""
    engine = canonical_engine(selected_engine)
    if engine in ENGINE_CORE_FILES:
        return engine
    system_engine = engine_for_system(selected_system)
    return system_engine if system_engine in ENGINE_CORE_FILES else "genesis"


def region_choices_for_engine(engine: str, language: str = "RU"):
    """Return the same shared region/system menu for every bundled engine."""
    use_ru = str(language or "RU").upper() == "RU"
    return [(value, ru if use_ru else en) for value, ru, en in SHARED_REGION_CHOICES]


def migrate_legacy_region_preferences(data: dict) -> dict:
    """Fold former per-core region settings into one shared region preference."""
    if not isinstance(data, dict):
        return data

    def normalize_legacy(value):
        key = str(value or "auto").strip().casefold()
        if key.startswith("ntsc-u"):
            return "ntsc-u"
        if key.startswith("ntsc-j"):
            return "ntsc-j"
        if key.startswith("pal") or key.startswith("nes-pal"):
            return "pal"
        if "famicom" in key:
            return "famicom"
        if "dendy" in key:
            return "dendy"
        aliases = {
            "automatic": "auto", "автоматически": "auto", "auto": "auto",
            "usa": "ntsc-u", "us": "ntsc-u", "ntsc": "ntsc-u", "nes-ntsc": "ntsc-u",
            "europe": "pal", "europa": "pal", "japan": "ntsc-j", "jpn": "ntsc-j",
        }
        return aliases.get(key, "auto")

    shared_raw = str(data.get("system_region", "auto") or "auto").strip()
    shared = normalize_legacy(shared_raw)
    legacy_nestopia = normalize_legacy(data.get("nestopia_system_region", "auto"))
    # Historical system_region was Genesis-only. If it is Auto, preserve a
    # previously selected Nestopia mode instead of silently losing Dendy/Famicom.
    if shared == "auto" and legacy_nestopia != "auto":
        shared = legacy_nestopia
    data["system_region"] = shared
    data.pop("nestopia_system_region", None)
    data.pop("nestopia_favored_system", None)
    return data


def normalize_genesis_region(value: str) -> str:
    """Normalize labels and aliases to values accepted by Genesis Plus GX."""
    key = str(value or "auto").strip().casefold()
    aliases = {
        "автоматически": "auto", "automatic": "auto", "auto": "auto",
        "ntsc-u — сша": "ntsc-u", "ntsc-u — usa": "ntsc-u",
        "ntsc-u — сша — 60 гц": "ntsc-u", "ntsc-u — usa — 60 hz": "ntsc-u",
        "u": "ntsc-u", "us": "ntsc-u", "usa": "ntsc-u", "america": "ntsc-u", "ntsc": "ntsc-u", "ntsc-u": "ntsc-u",
        "pal — европа": "pal", "pal — europe": "pal", "pal — европа — 50 гц": "pal",
        "pal — europe — 50 hz": "pal", "e": "pal", "eu": "pal", "eur": "pal", "europe": "pal", "europa": "pal", "p": "pal", "pal": "pal",
        "ntsc-j — япония": "ntsc-j", "ntsc-j — japan": "ntsc-j",
        "ntsc-j — япония — 60 гц": "ntsc-j", "ntsc-j — japan — 60 hz": "ntsc-j",
        "j": "ntsc-j", "jp": "ntsc-j", "jpn": "ntsc-j", "japan": "ntsc-j", "japon": "ntsc-j", "ntsc-j": "ntsc-j",
        "famicom": "ntsc-j", "dendy": "pal",
    }
    normalized = aliases.get(key, key)
    return normalized if normalized in {"auto", "ntsc-u", "pal", "ntsc-j"} else "auto"


def normalize_nestopia_system(value: str) -> str:
    """Normalize a manual NES/Famicom system override to Nestopia's exact tokens."""
    key = str(value or "auto").strip().casefold()
    aliases = {
        "automatic": "auto", "автоматически": "auto", "auto": "auto",
        "ntsc-u": "ntsc", "usa": "ntsc", "us": "ntsc", "ntsc": "ntsc",
        "europe": "pal", "europa": "pal", "pal": "pal",
        "japan": "famicom", "japan/famicom": "famicom", "ntsc-j": "famicom", "famicom": "famicom",
        "dendy": "dendy",
    }
    normalized = aliases.get(key, key)
    return normalized if normalized in {"auto", "ntsc", "pal", "famicom", "dendy"} else "auto"


def normalize_region_override(value: str) -> str | None:
    """Normalize CLI aliases to the shared region keys; ``None`` means invalid.

    The bridge translates these canonical keys into each core's actual option
    tokens (for example, ``ntsc-j`` becomes Nestopia's ``famicom``). Keep the
    shared representation here instead of mixing core-specific tokens.
    """
    key = str(value or "").strip().casefold()
    if not key:
        return None
    aliases = {
        "e": "pal", "eu": "pal", "eur": "pal", "europe": "pal", "europa": "pal", "p": "pal", "pal": "pal",
        "u": "ntsc-u", "us": "ntsc-u", "usa": "ntsc-u", "america": "ntsc-u", "ntsc": "ntsc-u", "nes-ntsc": "ntsc-u", "ntsc-u": "ntsc-u",
        "j": "ntsc-j", "jp": "ntsc-j", "jpn": "ntsc-j", "japan": "ntsc-j", "japon": "ntsc-j", "ntsc-j": "ntsc-j",
        "famicom": "famicom", "dendy": "dendy",
        "auto": "auto", "automatic": "auto",
    }
    normalized = aliases.get(key)
    return normalized

SYSTEMS = (
    SystemSpec("auto", "Автоматически", "Automatic", "auto", ()),
    # Genesis Plus GX — existing Sega compatibility preserved.
    SystemSpec("mega drive / genesis", "Mega Drive / Genesis", "Mega Drive / Genesis", "genesis", (".gen", ".md", ".mdx", ".smd", ".bin", ".bms", ".sgd")),
    SystemSpec("master system", "Master System", "Master System", "genesis", (".sms", ".bin")),
    SystemSpec("master system II", "Master System II", "Master System II", "genesis", (".sms", ".bin")),
    SystemSpec("game gear", "Game Gear", "Game Gear", "genesis", (".gg", ".bin")),
    SystemSpec("sg-1000", "SG-1000", "SG-1000", "genesis", (".sg", ".bin")),
    SystemSpec("sg-1000 ii + ram ext.", "SG-1000 II + RAM Ext.", "SG-1000 II + RAM Ext.", "genesis", (".sg", ".bin")),
    SystemSpec("mark-III", "Mark III", "Mark III", "genesis", (".sms", ".bin")),
    # Genesis Plus GX supports Sega PICO by ROM auto-detection; its documented
    # system-hardware option has no dedicated PICO token, so the bridge sends Auto.
    SystemSpec("pico", "Sega PICO", "Sega PICO", "genesis", (".68k",)),
    SystemSpec("sega cd", "Mega CD / Sega CD", "Mega CD / Sega CD", "genesis", (".cue", ".iso", ".chd", ".m3u")),
    # bsnes — existing SNES/SFC and its native subsystems preserved.
    SystemSpec("snes / super famicom", "SNES / Super Famicom", "SNES / Super Famicom", "bsnes", (".sfc", ".smc", ".swc", ".fig")),
    # Explicit SGB selection remains on bsnes' special subsystem. In Auto mode,
    # ordinary .gb/.gbc cartridges are routed to mGBA below.
    SystemSpec("super game boy", "Super Game Boy (SGB)", "Super Game Boy (SGB)", "bsnes", (".gb", ".gbc")),
    SystemSpec("bs-x satellaview", "BS-X Satellaview", "BS-X Satellaview", "bsnes", (".bs",)),
    SystemSpec("sufami turbo", "Sufami Turbo", "Sufami Turbo", "bsnes", (".st",)),
    # Nestopia UE libretro core: NES/Famicom cartridges, FDS, UNIF and NSF.
    SystemSpec("nes / famicom", "NES / Famicom", "NES / Famicom", "nestopia", (".nes", ".unf", ".unif")),
    SystemSpec("famicom disk system", "Famicom Disk System (FDS)", "Famicom Disk System (FDS)", "nestopia", (".fds",)),
    SystemSpec("nsf music", "NSF — музыка NES", "NSF — NES Music", "nestopia", (".nsf",)),
    # mGBA: native GB/GBC/GBA cartridge loading (not a libretro subsystem).
    SystemSpec("game boy", "Game Boy", "Game Boy", "mgba", (".gb",)),
    SystemSpec("game boy color", "Game Boy Color", "Game Boy Color", "mgba", (".gbc",)),
    SystemSpec("game boy advance", "Game Boy Advance", "Game Boy Advance", "mgba", (".gba",)),
)

_BY_KEY = {s.key: s for s in SYSTEMS}
# Preserve canonical key spelling while making direct key lookup case-insensitive.
# Some upstream-facing keys intentionally retain Roman numeral casing (e.g. II/III).
_BY_KEY_CASEFOLD = {s.key.casefold(): s.key for s in SYSTEMS}
_BY_LABEL = {}
for spec in SYSTEMS:
    _BY_LABEL[spec.ru.casefold()] = spec.key
    _BY_LABEL[spec.en.casefold()] = spec.key

GENESIS_EXTENSIONS = {ext for spec in SYSTEMS if spec.engine == "genesis" for ext in spec.extensions}
BSNES_EXTENSIONS = {ext for spec in SYSTEMS if spec.engine == "bsnes" for ext in spec.extensions}
NESTOPIA_EXTENSIONS = {ext for spec in SYSTEMS if spec.engine == "nestopia" for ext in spec.extensions}
MGBA_EXTENSIONS = {ext for spec in SYSTEMS if spec.engine == "mgba" for ext in spec.extensions}
ALL_CONTENT_EXTENSIONS = tuple(sorted(GENESIS_EXTENSIONS | BSNES_EXTENSIONS | NESTOPIA_EXTENSIONS | MGBA_EXTENSIONS | {".zip", ".rar", ".7z"}))
ARCHIVE_EXTENSIONS = (".zip", ".rar", ".7z")
# Kept under its former name for any internal compatibility checks/imports.
UNSUPPORTED_NES_EXTENSIONS = set()


def canonical_system(value: str) -> str:
    text = str(value or "auto").strip()
    folded = text.casefold()
    # UI combo boxes store SystemSpec.key rather than its translated display
    # label. Resolve both forms case-insensitively, then return the catalogue's
    # canonical key spelling so later comparisons and core-option mapping work.
    key = _BY_LABEL.get(folded)
    if key is None:
        key = _BY_KEY_CASEFOLD.get(folded, folded)
    return key if key in _BY_KEY else "auto"


def spec_for(value: str) -> SystemSpec:
    return _BY_KEY[canonical_system(value)]


def engine_for_system(value: str) -> str:
    return spec_for(value).engine


def canonical_engine(value: str) -> str:
    text = str(value or "auto").strip().casefold()
    aliases = {
        "auto": "auto", "automatic": "auto", "автовыбор": "auto",
        "genesis": "genesis", "genesis plus gx": "genesis",
        "bsnes": "bsnes",
        "nestopia": "nestopia", "nestopia ue": "nestopia", "nes": "nestopia", "famicom": "nestopia",
        "mgba": "mgba", "m gba": "mgba", "game boy": "mgba", "game boy color": "mgba", "game boy advance": "mgba",
    }
    return aliases.get(text, "auto")


def engine_for_path(path: str, selected_system: str = "auto", selected_engine: str = "auto") -> str:
    forced_engine = canonical_engine(selected_engine)
    if forced_engine in ENGINE_CORE_FILES:
        return forced_engine
    selected = spec_for(selected_system)
    if selected.engine in ENGINE_CORE_FILES:
        return selected.engine
    ext = str(path or "").lower()
    suffix = "." + ext.rsplit(".", 1)[-1] if "." in ext else ""
    # Explicitly selected SGB remains on bsnes, but Auto prefers mGBA for
    # standalone GB/GBC/GBA cartridges. This avoids routing ordinary .gb/.gbc
    # ROMs into bsnes' SGB subsystem unless the user asks for SGB explicitly.
    if suffix in MGBA_EXTENSIONS:
        return "mgba"
    # NES extensions route to Nestopia first; ambiguous .bin stays on Genesis.
    if suffix in NESTOPIA_EXTENSIONS:
        return "nestopia"
    if suffix in GENESIS_EXTENSIONS:
        return "genesis"
    if suffix in BSNES_EXTENSIONS:
        return "bsnes"
    return "genesis"



def system_for_path(path: str) -> str | None:
    """Return the most specific bundled-console family for a ROM/disc path.

    This is presentation metadata only; core routing remains governed by
    ``engine_for_path``. Ambiguous ``.bin`` files retain the historical
    Mega Drive/Genesis default unless an archive's selected cue sheet
    identifies the content as Sega CD.
    """
    text = str(path or "").replace("\\", "/").strip()
    suffix = "." + text.rsplit(".", 1)[-1].casefold() if "." in text.rsplit("/", 1)[-1] else ""
    suffix_map = {
        # Explicit Sega CD descriptors / images must win over ambiguous track .bin files.
        ".cue": "sega cd", ".iso": "sega cd", ".chd": "sega cd", ".m3u": "sega cd",
        ".nes": "nes / famicom", ".unf": "nes / famicom", ".unif": "nes / famicom",
        ".fds": "famicom disk system", ".nsf": "nsf music",
        ".sfc": "snes / super famicom", ".smc": "snes / super famicom",
        ".swc": "snes / super famicom", ".fig": "snes / super famicom",
        ".gb": "game boy", ".gbc": "game boy color", ".gba": "game boy advance",
        ".bs": "bs-x satellaview", ".st": "sufami turbo",
        ".gg": "game gear", ".sg": "sg-1000", ".sms": "master system",
        ".gen": "mega drive / genesis", ".md": "mega drive / genesis",
        ".mdx": "mega drive / genesis", ".smd": "mega drive / genesis",
        ".bms": "mega drive / genesis", ".68k": "pico",
        ".sgd": "mega drive / genesis", ".bin": "mega drive / genesis",
    }
    # Mark III and Master System share .sms/.bin. Do not pretend the extension
    # uniquely identifies the console; accept explicit metadata in the file or
    # parent-folder name, and otherwise keep the neutral Master System family.
    if suffix in {".sms", ".bin"} and path_suggests_mark_iii(text):
        return "mark-III"
    return suffix_map.get(suffix)


def path_suggests_mark_iii(path: str) -> bool:
    """Whether the path explicitly labels content/folder as Sega Mark III."""
    text = str(path or "").replace("\\", "/")
    return bool(re.search(r"(?<![a-z0-9])mark[\s._-]*(?:iii|3)(?![a-z0-9])", text, re.IGNORECASE))


def system_for_archive_members(member_paths) -> str | None:
    """Infer a specific console badge from the archive member chosen for launch.

    Uses the same deterministic supported-member and CD-descriptor preference
    as ``engine_for_archive_members`` without extracting or opening ROM data.
    """
    candidates = []
    content_extensions = GENESIS_EXTENSIONS | BSNES_EXTENSIONS | NESTOPIA_EXTENSIONS | MGBA_EXTENSIONS
    for raw_path in member_paths or ():
        path = str(raw_path or "").replace("\\", "/")
        suffix = "." + path.rsplit(".", 1)[-1].casefold() if "." in path.rsplit("/", 1)[-1] else ""
        if suffix in content_extensions:
            candidates.append(path)
    if not candidates:
        return None
    cd_files = [p for p in candidates if ("." + p.rsplit(".", 1)[-1].casefold()) in {".cue", ".iso", ".chd", ".m3u"}]
    if cd_files:
        chosen = sorted(cd_files, key=lambda p: (0 if p.casefold().endswith(".cue") else
                                                  1 if p.casefold().endswith(".m3u") else 2,
                                                  p.casefold()))[0]
    else:
        chosen = sorted(candidates, key=lambda p: p.casefold())[0]
    return system_for_path(chosen)

def engine_for_archive_members(member_paths) -> str | None:
    """Resolve the core for the same ROM member the frontend extracts by default.

    Archive names/extensions are not systems: a ZIP/RAR/7Z can contain a ROM
    for any bundled core. Pick a supported inner member deterministically using
    the same CD-first, then lexicographic policy as MainWindow._extract_archive_impl.
    """
    candidates = []
    content_extensions = GENESIS_EXTENSIONS | BSNES_EXTENSIONS | NESTOPIA_EXTENSIONS | MGBA_EXTENSIONS
    for raw_path in member_paths or ():
        path = str(raw_path or '').replace('\\', '/')
        suffix = "." + path.rsplit('.', 1)[-1].casefold() if '.' in path else ''
        if suffix in content_extensions:
            candidates.append(path)
    if not candidates:
        return None
    cd_files = [p for p in candidates if ('.' + p.rsplit('.', 1)[-1].casefold()) in {'.cue', '.iso', '.chd', '.m3u'}]
    if cd_files:
        chosen = sorted(cd_files, key=lambda p: (0 if p.casefold().endswith('.cue') else
                                                  1 if p.casefold().endswith('.m3u') else 2,
                                                  p.casefold()))[0]
    else:
        chosen = sorted(candidates, key=lambda p: p.casefold())[0]
    return engine_for_path(chosen)


def engine_supports_path(engine: str, path: str) -> bool:
    engine = canonical_engine(engine)
    if engine == "auto":
        return True
    ext = str(path or "").lower()
    suffix = "." + ext.rsplit(".", 1)[-1] if "." in ext else ""
    extensions = {
        "genesis": GENESIS_EXTENSIONS,
        "bsnes": BSNES_EXTENSIONS,
        "nestopia": NESTOPIA_EXTENSIONS,
        "mgba": MGBA_EXTENSIONS,
    }.get(engine, set())
    return suffix in extensions


def engine_display_items(language: str = "RU"):
    use_ru = str(language or "RU").upper() == "RU"
    labels = ENGINE_LABELS_RU if use_ru else ENGINE_LABELS_EN
    auto = "Автоматически" if use_ru else "Automatic"
    return [auto, labels["genesis"], labels["bsnes"], labels["nestopia"], labels["mgba"]]


def system_specs_for_engine(engine: str):
    """Return the System combo contents for the selected engine."""
    key = canonical_engine(engine)
    auto_spec = _BY_KEY["auto"]
    if key == "auto":
        return list(SYSTEMS)
    return [auto_spec] + [spec for spec in SYSTEMS if spec.engine == key]
