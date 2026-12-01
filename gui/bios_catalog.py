"""Unified BIOS / firmware catalog for BlackBoxEmu.

The catalog identifies known firmware by content fingerprints first and keeps
canonical-filename fallback for compatible alternate revisions. It is used for
user-facing discovery and safe runtime alias staging; the core remains authoritative
about whether a firmware image is required, optional, or has an HLE fallback.
"""
from __future__ import annotations

import hashlib
import os
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class BiosSpec:
    family: str
    label_ru: str
    label_en: str
    names: tuple[str, ...]
    short_code: str = ""
    size_bytes: int | None = None
    md5: str = ""
    optional: bool = False


FDS_BIOS_MD5 = "ca30b50f880eb660a320674ed365ef7a"
FDS_BIOS_SIZE = 8192
MGBA_BIOS_MD5 = {
    "gba_bios": "a860e8c0b6d573d191e4ec7db1b1e4f6",
    "gb_bios": "32fbbd84168d3482956eb3c5051637f5",
    "gbc_bios": "dbfce9db9deaa2567f6a84fde55f9680",
    "sgb_bios": "d574d4f9c12f305074798f54c091a8b4",
}
MGBA_BIOS_CANONICAL = {
    "gba_bios": "gba_bios.bin", "gb_bios": "gb_bios.bin",
    "gbc_bios": "gbc_bios.bin", "sgb_bios": "sgb_bios.bin",
}
# Sizes and identities are part of the mGBA firmware contract, not just hints.
# This prevents a file named gba_bios.bin containing arbitrary data from being
# reported as a valid BIOS or copied into the core's system directory.
MGBA_BIOS_SIZES = {
    "gba_bios": 16_384,
    "gb_bios": 256,
    "gbc_bios": 2_304,
    "sgb_bios": 256,
}
MGBA_BIOS_FAMILY_KEYS = {
    "gba_bios": "mgba_gba",
    "gb_bios": "mgba_gb",
    "gbc_bios": "mgba_gbc",
    "sgb_bios": "mgba_sgb",
}

SEGA_CD_BIOS_SHA1_TO_REGION = {
    "4846f448160059a7da0215a5df12ca160f26dd69": "J",
    "0cba6b33b306a293471d3697cf30f2a4d20673eb": "E",
    "830b414197f388da0abf2b5ff55dafc84781d9e5": "U",
    "f891e0ea651e2232af0c5c4cb46a0cae2ee8f356": "E",
    "f4f315adcef9b8feb0364c21ab7f0eaf5457f3ed": "U",
}
SEGA_CD_BIOS_SHA1 = set(SEGA_CD_BIOS_SHA1_TO_REGION)
SEGA_CD_BIOS_MD5_TO_REGION = {
    "e66fa1dc5820d254611fdcdba0662372": "E",
    "854b9150240a198070150e4566ae1290": "U",
    "278a9397d192149e84e820ac621a8edd": "J",
}
SEGA_CD_BIOS_REGION_ALIASES = {
    "J": "bios_CD_J.bin", "E": "bios_CD_E.bin", "U": "bios_CD_U.bin",
}

# Fingerprints allow the frontend to recognize a valid firmware image even if
# its source file has a numeric, Cyrillic, CJK, or otherwise arbitrary name.
# MD5 values below are published by the corresponding Libretro core/database
# references; they identify known dumps, not every possible unofficial patch.
BIOS_CONTENT_MD5_ALIASES: dict[str, tuple[str, ...]] = {
    # Genesis Plus GX: Mega Drive, Master System and Game Gear firmware.
    "45e298905a08f9cfb38fd504cd6dbc84": ("bios_MD.bin",),
    "840481177270d5642a14ca71ee72844c": ("bios_E.sms", "bios_U.sms"),
    "24a519c53f67b00640d0048ef7089105": ("bios_J.sms",),
    "672e104c3be3a238301aceffc3b23fd6": ("bios.gg",),
    # Genesis Plus GX lock-on / utility ROMs accepted by the core.
    "4ea493ea4e9f6c9ebfccbdb15110367e": ("sk.bin",),
    "b4e76e416b887f4e7413ba76fa735f16": ("sk2chip.bin",),
    "a0028b3043f9d59ceeb03da5b073b30d": ("areplay.bin",),
    "e8af7fe115a75c849f6aab3701e7799b": ("ggenie.bin",),
    # Sega / Mega CD standard regional images.
    **{digest: (SEGA_CD_BIOS_REGION_ALIASES[region],)
       for digest, region in SEGA_CD_BIOS_MD5_TO_REGION.items()},
    # Nestopia Famicom Disk System BIOS.
    FDS_BIOS_MD5: ("disksys.rom",),
    # bsnes special-system firmware and program ROMs.
    "b15ddb15721c657d82c5bab6db982ee9": ("SGB1.sfc",),
    "8ecd73eb4edf7ed7e81aef1be80031d5": ("SGB2.sfc",),
    "fed4d8242cfbed61343d53d48432aced": ("BS-X.bin",),
    "33b62505da6ca4525e3839db4e1a7bca": ("BS-X (En).bin",),
    "4ed9648505ab33a4daec93707b16caba": ("BS-X (En) (DRM-Free).bin",),
    "d3a44ba7d42a74d3ac58cb9c14c6a5ca": ("STBIOS.bin",),
    # mGBA's official four optional boot ROMs.
    **{digest: (MGBA_BIOS_CANONICAL[key],) for key, digest in MGBA_BIOS_MD5.items()},
}


def classify_sega_cd_bios_region(
    md5_hex: str = "", sha1_hex: str = "", head_bytes: bytes | bytearray = b"",
) -> str | None:
    """Return J/E/U using the single catalog fingerprint/marker contract."""
    region = SEGA_CD_BIOS_SHA1_TO_REGION.get(str(sha1_hex or "").casefold())
    if region is None:
        region = SEGA_CD_BIOS_MD5_TO_REGION.get(str(md5_hex or "").casefold())
    if region:
        return region
    text = bytes(head_bytes).decode("latin1", errors="ignore")
    markers = (
        ("EXCLUSIVE USE IN JAPAN", "NTSC-COMPATIBLE", "J"),
        ("PAL/SECAM-COMPATIBLE", "WILL NOT OPERATE IN NTSC REGIONS", "E"),
        ("NTSC-COMPATIBLE SEGA-CD", "OTHER THAN", "U"),
    )
    for first, second, marker_region in markers:
        if first in text and second in text:
            return marker_region
    return None


def _sega_cd_alias_from_fingerprints(md5_hex: str, sha1_hex: str, head_bytes: bytes | bytearray) -> str | None:
    region = classify_sega_cd_bios_region(md5_hex, sha1_hex, head_bytes)
    return SEGA_CD_BIOS_REGION_ALIASES.get(region) if region else None


def detect_sega_cd_bios_alias(path: str | os.PathLike[str] | Path) -> str | None:
    """Detect known or recognizable Sega CD firmware by bytes, not filename."""
    candidate = Path(path)
    try:
        size = candidate.stat().st_size
        if not candidate.is_file() or size < 64 * 1024 or size > 2 * 1024 * 1024:
            return None
        sha1 = hashlib.sha1()
        md5 = hashlib.md5()
        head = bytearray()
        with candidate.open("rb") as stream:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                sha1.update(chunk)
                md5.update(chunk)
                if len(head) < 256 * 1024:
                    head.extend(chunk[:256 * 1024 - len(head)])
        return _sega_cd_alias_from_fingerprints(md5.hexdigest(), sha1.hexdigest(), head)
    except OSError:
        return None


def _is_known_sega_cd_bios(path: Path) -> bool:
    return detect_sega_cd_bios_alias(path) is not None


def resolve_bios_directory(value: str | os.PathLike[str] | None, base_dir: str | os.PathLike[str]) -> str:
    """Resolve a BIOS directory without imposing the portable-data path policy.

    Other writable data paths stay confined to the project; the user-selected
    BIOS directory is read-only input and may live anywhere, including paths
    containing Cyrillic, CJK, or other Unicode characters.
    """
    raw = str(value or "bios").strip() or "bios"
    root = os.path.abspath(os.fspath(base_dir))
    if raw.casefold() == "bios":
        return os.path.abspath(os.path.join(root, "bios"))
    return os.path.abspath(raw if os.path.isabs(raw) else os.path.join(root, raw))


def detect_mgba_bios_family(path: str | os.PathLike[str] | Path) -> str | None:
    """Return the canonical mGBA BIOS key after size and MD5 verification.

    The result is one of ``gba_bios``, ``gb_bios``, ``gbc_bios`` or
    ``sgb_bios``. The filename is deliberately ignored; a correctly dumped
    BIOS remains recognizable after renaming, while a misleading canonical
    filename never passes as valid firmware.
    """
    candidate = Path(path)
    try:
        if not candidate.is_file():
            return None
        size = candidate.stat().st_size
        matching = [family for family, expected_size in MGBA_BIOS_SIZES.items()
                    if size == expected_size]
        if not matching:
            return None
        digest = hashlib.md5()
        with candidate.open("rb") as stream:
            for chunk in iter(lambda: stream.read(65536), b""):
                digest.update(chunk)
        value = digest.hexdigest().casefold()
        return next((family for family in matching if value == MGBA_BIOS_MD5[family]), None)
    except OSError:
        return None


# Compatibility alias for the first mGBA integration draft.
_mgba_bios_family = detect_mgba_bios_family


def _is_known_fds_bios(path: Path) -> bool:
    """Identify the known 8 KiB FDS BIOS by content, independent of filename."""
    try:
        if not path.is_file() or path.stat().st_size != FDS_BIOS_SIZE:
            return False
        digest = hashlib.md5()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(4096), b""):
                digest.update(chunk)
        return digest.hexdigest().casefold() == FDS_BIOS_MD5
    except OSError:
        return False


BIOS_SPECS = (
    BiosSpec(
        "sega_cd", "Sega CD", "Sega CD",
        ("bios_cd_e.bin", "bios_cd_u.bin", "bios_cd_j.bin"),
    ),
    BiosSpec(
        "sega_system", "Sega / SMS / GG", "Sega / SMS / GG",
        ("bios_MD.bin", "bios.gg", "bios_E.sms", "bios_U.sms", "bios_J.sms"),
    ),
    BiosSpec("sega_addons", "Sega · дополнительные ROM", "Sega · add-on ROMs", ("sk.bin", "sk2chip.bin", "areplay.bin", "ggenie.bin")),
    BiosSpec("nes_fds", "Famicom Disk System", "Famicom Disk System", ("disksys.rom",)),
    BiosSpec("bsnes_sgb", "bsnes · Super Game Boy", "bsnes · Super Game Boy", ("SGB1.sfc", "SGB2.sfc")),
    BiosSpec("bsnes_bsx", "bsnes · BS-X Satellaview", "bsnes · BS-X Satellaview", ("BS-X.bin", "BS-X (En).bin", "BS-X (En) (DRM-Free).bin")),
    BiosSpec("bsnes_sufami", "bsnes · Sufami Turbo", "bsnes · Sufami Turbo", ("STBIOS.bin", "STBIOS.sfc", "STBIOS.smc", "Sufami Turbo.sfc", "Sufami Turbo.smc")),
    BiosSpec(
        "mgba_gba", "mGBA · Game Boy Advance", "mGBA · Game Boy Advance",
        ("gba_bios.bin",), "GBA", MGBA_BIOS_SIZES["gba_bios"], MGBA_BIOS_MD5["gba_bios"], True,
    ),
    BiosSpec(
        "mgba_gb", "mGBA · Game Boy", "mGBA · Game Boy",
        ("gb_bios.bin",), "GB", MGBA_BIOS_SIZES["gb_bios"], MGBA_BIOS_MD5["gb_bios"], True,
    ),
    BiosSpec(
        "mgba_gbc", "mGBA · Game Boy Color", "mGBA · Game Boy Color",
        ("gbc_bios.bin",), "GBC", MGBA_BIOS_SIZES["gbc_bios"], MGBA_BIOS_MD5["gbc_bios"], True,
    ),
    BiosSpec(
        "mgba_sgb", "mGBA · Super Game Boy", "mGBA · Super Game Boy",
        ("sgb_bios.bin",), "SGB", MGBA_BIOS_SIZES["sgb_bios"], MGBA_BIOS_MD5["sgb_bios"], True,
    ),
)


def normalize_bios_name(name: str) -> str:
    """Normalize filenames consistently on Windows/Linux, including Unicode."""
    return unicodedata.normalize("NFKC", str(name or "")).strip().casefold()


def _normalized_names(names: Iterable[str]) -> set[str]:
    return {normalize_bios_name(name) for name in names if normalize_bios_name(name)}


_CANONICAL_BIOS_FAMILY = {
    normalize_bios_name(filename): spec.family
    for spec in BIOS_SPECS for filename in spec.names
}
_CANONICAL_BIOS_DISPLAY = {
    normalize_bios_name(filename): filename
    for spec in BIOS_SPECS for filename in spec.names
}
_CANONICAL_BIOS_FAMILY.update({
    normalize_bios_name("bios_cd_e.bin"): "sega_cd",
    normalize_bios_name("bios_cd_u.bin"): "sega_cd",
    normalize_bios_name("bios_cd_j.bin"): "sega_cd",
})


def detect_known_bios_aliases(path: str | os.PathLike[str] | Path) -> tuple[str, ...]:
    """Return canonical core filenames for known BIOS bytes, ignoring source name.

    Only small firmware-sized files are hashed. Recognized aliases are written to
    the private runtime staging directory; user source files are never renamed or
    modified. Unknown dumps can still be used under a core's canonical filename.
    """
    candidate = Path(path)
    try:
        if not candidate.is_file():
            return ()
        size = candidate.stat().st_size
        if size <= 0 or size > 16 * 1024 * 1024:
            return ()
        digest = hashlib.md5()
        sha1 = hashlib.sha1() if 64 * 1024 <= size <= 2 * 1024 * 1024 else None
        head = bytearray()
        with candidate.open("rb") as stream:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
                if sha1 is not None:
                    sha1.update(chunk)
                    if len(head) < 256 * 1024:
                        head.extend(chunk[:256 * 1024 - len(head)])
        md5_hex = digest.hexdigest().casefold()
        aliases = BIOS_CONTENT_MD5_ALIASES.get(md5_hex)
        if aliases:
            return aliases
        if sha1 is not None:
            sega_cd_alias = _sega_cd_alias_from_fingerprints(md5_hex, sha1.hexdigest(), head)
            if sega_cd_alias:
                return (sega_cd_alias,)
        return ()
    except OSError:
        return ()


def scan_bios_folder(path: str | Path) -> dict[str, list[str]]:
    """Discover BIOS recursively by content first, with canonical-name fallback.

    A valid dump may be named ``1.bin``, ``BIOS 02.rom``, ``БИОС.bin`` or use
    any Unicode filename: known content hashes map it to the core's canonical
    alias. Canonical-name fallback remains for alternate upstream revisions
    whose names are already correct but whose checksum is not in the catalog.
    mGBA remains content-only because it validates boot ROM identity strictly.
    """
    folder = Path(path)
    if not folder.is_dir():
        return {}
    try:
        files = [item for item in folder.rglob("*") if item.is_file()]
    except OSError:
        return {}

    found_sets: dict[str, set[str]] = {spec.family: set() for spec in BIOS_SPECS}
    for item in files:
        aliases = detect_known_bios_aliases(item)
        recognized_families: set[str] = set()
        # A canonical filename is reported with the catalog spelling even if
        # the user's filesystem entry uses different letter case. Renamed files
        # keep their actual source name in the internal catalog result.
        name_key = normalize_bios_name(item.name)
        canonical_family = _CANONICAL_BIOS_FAMILY.get(name_key)
        canonical_display = _CANONICAL_BIOS_DISPLAY.get(name_key, item.name)
        for alias in aliases:
            family = _CANONICAL_BIOS_FAMILY.get(normalize_bios_name(alias))
            if family:
                display_name = (canonical_display
                                if family == canonical_family else item.name)
                found_sets.setdefault(family, set()).add(display_name)
                recognized_families.add(family)

        # Keep compatibility for unusual revisions already carrying the exact
        # canonical core filename. Never let a misleading mGBA filename pass.
        if (canonical_family and not canonical_family.startswith("mgba_")
                and (not aliases or canonical_family in recognized_families)):
            found_sets.setdefault(canonical_family, set()).add(canonical_display)

    return {
        family: sorted(names, key=lambda value: (normalize_bios_name(value), value))
        for family, names in found_sets.items()
    }


def detected_count(found: dict[str, list[str]]) -> int:
    return len({str(name) for items in found.values() for name in items})


def _spec_map() -> dict[str, BiosSpec]:
    return {spec.family: spec for spec in BIOS_SPECS}


def format_bios_summary(found: dict[str, list[str]], language: str = "RU") -> str:
    """Return a compact BIOS status; technical hashes and expected filenames stay hidden."""
    ru = str(language or "RU").upper() == "RU"
    total = detected_count(found)
    if total == 0:
        return "🟡 BIOS / Boot ROM не найден" if ru else "🟡 No BIOS / Boot ROM found"

    labels = _spec_map()
    groups: list[str] = []
    family_order = (
        "sega_cd", "sega_system", "sega_addons", "nes_fds", "bsnes_sgb", "bsnes_bsx",
        "bsnes_sufami", "mgba_gba", "mgba_gb", "mgba_gbc", "mgba_sgb",
    )
    for family in family_order:
        count = len(found.get(family, []))
        if not count or family not in labels:
            continue
        label = labels[family].label_ru if ru else labels[family].label_en
        groups.append(f"{label} {count}")

    prefix = "🟢 BIOS обнаружено: " if ru else "🟢 BIOS detected: "
    return prefix + str(total) + (" · " + " · ".join(groups) if groups else "")

