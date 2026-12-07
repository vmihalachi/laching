#!/usr/bin/env python3
"""Stamps: what each shot was rendered from, so the screenshot tools and the layout checks skip the shots whose inputs
haven't changed. screenshots.sh (and so check-layout.sh and store-screenshots.py's Mac captures), check-layout-ios.py
and check-layout-android.py use it; an app's own capture script can too, through the two commands below.

    python3 laching/tools/stamps.py check OUT APP LANGUAGE [--select KEY] [--setting NAME=VALUE]... [--force]
    python3 laching/tools/stamps.py record OUT APP LANGUAGE [--select KEY] [--setting NAME=VALUE]... SHOT...

A shot's stamp has three parts: the built app without its strings (a Mac or iOS `.app`: every file but the `.lproj`
folders and the code signatures, an executable up to its signature, which a strings change rewrites), the language's
strings in it (the language itself, its own `.lproj` folders, at any depth, and the ones it falls back to: its base
language's, `Base`'s and the development region's), and the run's settings (`--setting`, plus the Mac's system
version). An Android APK keeps every language's strings in one file (`resources.arsc`), so its stamp is the whole APK
(its entries' checksums, the signature left out; any other file, its bytes): a string changed in one language renders
every language there.

`check` exits 0 and prints `<language>: skipped, <n> shot(s) unchanged since <when> (…)` when the last run into OUT
with the same `--select` (which shots: the run's --only and --themes) wrote shots that are all still there, unchanged
since, with this stamp; otherwise it exits 1 and prints why it renders (first render, the app changed, the strings
changed, the settings changed, a shot missing or edited since, --force). `record` notes the shots a run wrote (paths or
names in OUT): call it only after a run without problems, so a failed check is never skipped. The stamps live in
`<work dir>/stamps/` (companion.json's mac.dir/build), one file per output folder, never beside the shots, which may be
committed. Standard library only.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import platform
import plistlib
import struct
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import companion  # noqa: E402

VERSION = 1  # bump when what goes into a stamp changes, so every earlier one stops matching
LC_CODE_SIGNATURE = 0x1D
THIN = {b"\xcf\xfa\xed\xfe": 32, b"\xce\xfa\xed\xfe": 28}  # a little-endian Mach-O's magic → its header's size
FAT = {b"\xca\xfe\xba\xbe": 20, b"\xca\xfe\xba\xbf": 32}  # a universal binary's magic → each fat_arch's size
PARTS = (("app", "the app changed"), ("strings", "the {language} strings changed"), ("settings", "the settings changed"))


def unsigned(data: bytes) -> bytes:
    """A Mach-O file without its code signature (each slice's, for a universal one): ad-hoc signing seals the bundle's
    resources into it, so a strings change rewrites it. The fields that follow the signature's size (its load command's,
    __LINKEDIT's, a slice's offset and size) are zeroed. Anything else as it is."""
    if data[:4] in FAT and len(data) >= 8:
        entry = FAT[data[:4]]
        count = struct.unpack_from(">I", data, 4)[0]
        if count > 16 or 8 + count * entry > len(data):  # a Java class file shares the magic
            return data
        parts = [data[:8]]
        for index in range(count):
            at = 8 + index * entry
            offset, size = struct.unpack_from(">QQ" if entry == 32 else ">II", data, at + 8)
            parts += [data[at:at + 8], unsigned(data[offset:offset + size])]  # the slice's CPU, then the slice
        return b"".join(parts)
    header = THIN.get(data[:4])
    if header is None or len(data) < header:
        return data
    wide = header == 32
    head = bytearray()
    at = header
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        if at + 16 > len(data):
            break
        command, size = struct.unpack_from("<II", data, at)
        if size < 8 or at + size > len(data):
            break
        if command == LC_CODE_SIGNATURE:
            end = struct.unpack_from("<I", data, at + 8)[0]
            if not header + struct.unpack_from("<I", data, 20)[0] <= end <= len(data):  # not a signature after them
                return data
            head = bytearray(data[:end])
            struct.pack_into("<I", head, at + 12, 0)  # datasize
            break
        at += size
    if not head:
        return data
    at = header
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        command, size = struct.unpack_from("<II", data, at)
        if command in (0x19, 0x1) and data[at + 8:at + 24].rstrip(b"\0") == b"__LINKEDIT":
            if wide:  # vmsize at 32, filesize at 48 (64-bit each)
                struct.pack_into("<Q", head, at + 32, 0)
                struct.pack_into("<Q", head, at + 48, 0)
            else:  # vmsize at 28, filesize at 36
                struct.pack_into("<I", head, at + 28, 0)
                struct.pack_into("<I", head, at + 36, 0)
        if command == LC_CODE_SIGNATURE:
            break
        at += size
    return bytes(head)


def file_digest(path: Path) -> str:
    """A file's SHA-256, a Mach-O one's without its signature; a link's target, never followed."""
    if path.is_symlink():
        return "link:" + os.readlink(path)
    return hashlib.sha256(unsigned(path.read_bytes())).hexdigest()


def tag(language: str) -> str:
    return language.lower().replace("_", "-")


def fallbacks(app: Path, language: str) -> set[str]:
    """The `.lproj` names (lowercase) a language's strings come from: its own, its base language's (pt for pt-BR), Base
    and the development region's, where a missing translation falls back."""
    own = tag(language).split("-")
    names = {"-".join(own[:count]) for count in range(1, len(own) + 1)} | {"base"}
    for info in (app / "Contents" / "Info.plist", app / "Info.plist"):
        if info.is_file():
            try:
                names.add(tag(plistlib.loads(info.read_bytes()).get("CFBundleDevelopmentRegion", "en")))
            except Exception:  # noqa: BLE001  # an unreadable Info.plist: the usual default
                names.add("en")
            break
    else:
        names.add("en")
    return names


@functools.lru_cache(maxsize=4)
def bundle_files(app: str) -> tuple[tuple[str, str | None, str], ...]:
    """Every file of an `.app` folder but its code signatures: (path, the language tag of the `.lproj` it's in or None,
    digest), in order. Read once per process: a run stamps many languages of one build."""
    found = []
    root = Path(app)
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != "_CodeSignature")
        here = Path(folder)
        relative = here.relative_to(root).as_posix()
        lproj = next((part for part in reversed(Path(relative).parts) if part.endswith(".lproj")), None)
        language = tag(lproj[:-len(".lproj")]) if lproj else None
        for name in sorted(files + [d for d in dirs if (here / d).is_symlink()]):
            found.append((f"{relative}/{name}", language, file_digest(here / name)))
    return tuple(found)


def bundle_parts(app: Path, language: str) -> tuple[str, str]:
    """(the app without its strings, the language's strings) of an `.app` folder."""
    wanted = fallbacks(app, language)
    core, strings = hashlib.sha256(), hashlib.sha256(f"language\0{tag(language)}\n".encode())
    for path, lproj, digest in bundle_files(str(Path(app).resolve())):
        if lproj is None or lproj in wanted:
            (core if lproj is None else strings).update(f"{path}\0{digest}\n".encode())
    return core.hexdigest(), strings.hexdigest()


def apk_part(apk: Path) -> str:
    """An APK's entries (name, CRC-32, size) without its v1 signature (META-INF/); the v2+ signature lives outside the
    entries."""
    digest = hashlib.sha256()
    try:
        with zipfile.ZipFile(apk) as archive:
            for info in sorted(archive.infolist(), key=lambda info: info.filename):
                if not info.filename.startswith("META-INF/"):
                    digest.update(f"{info.filename}\0{info.CRC:08x}\0{info.file_size}\n".encode())
    except zipfile.BadZipFile:  # not a zip: the whole file
        return hashlib.sha256(apk.read_bytes()).hexdigest()
    return digest.hexdigest()


def stamp(app: Path, language: str, settings: dict[str, str] | None = None) -> dict[str, str]:
    """The stamp of the shots `app` draws in `language` with `settings`: {app, strings, settings}, each a hash."""
    app = Path(app)
    if not app.exists():
        raise FileNotFoundError(f"no built app at {app}")
    if app.is_dir():
        core, strings = bundle_parts(app, language)
    else:
        core, strings = apk_part(app), hashlib.sha256(f"language\0{tag(language)}\n".encode()).hexdigest()
    every = {"version": str(VERSION), "host": f"{platform.system()} {platform.mac_ver()[0]}".strip(), **(settings or {})}
    return {"app": core, "strings": strings,
            "settings": hashlib.sha256(json.dumps(every, sort_keys=True).encode()).hexdigest()}


def store(out: Path, work_dir: Path) -> Path:
    """The file of the stamps of the shots in `out`: one per output folder, under `work_dir`/stamps."""
    key = hashlib.sha256(str(Path(out).resolve()).encode()).hexdigest()[:20]
    return Path(work_dir) / "stamps" / f"{key}.json"


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text("utf8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(out: Path, work_dir: Path, current: dict[str, str], select: str = "", language: str = "",
          force: bool = False) -> tuple[bool, str]:
    """(whether the shots `select` picks in `out` are current, why): True when the last run with that selection wrote
    shots that are all still there, unedited, with the `current` stamp."""
    if force:
        return False, "--force"
    data = _load(store(out, work_dir))
    names = data.get("runs", {}).get(select)
    if not names:
        return False, "no earlier render" + (" with these settings" if data.get("runs") else "")
    shots = data.get("shots", {})
    for name in names:
        path, recorded = Path(out) / name, shots.get(name, {})
        if not path.is_file():
            return False, f"{name} is missing"
        if recorded.get("sha256") != _sha(path):
            return False, f"{name} changed since its render"
        for part, why in PARTS:
            if recorded.get(part) != current[part]:
                return False, why.format(language=language or "language's")
    when = min(shots[name].get("at", "") for name in names)
    return True, f"{len(names)} shot(s) unchanged since {when}" if when else f"{len(names)} shot(s) unchanged"


def record(out: Path, work_dir: Path, current: dict[str, str], shots: list[str], select: str = "") -> None:
    """Notes `shots` (names or paths in `out`) as rendered with `current` by a run with selection `select`."""
    path = store(out, work_dir)
    data = _load(path)
    data["out"] = str(Path(out).resolve())
    names = sorted({Path(shot).name for shot in shots if (Path(out) / Path(shot).name).is_file()})
    at = time.strftime("%Y-%m-%d %H:%M")
    for name in names:
        data.setdefault("shots", {})[name] = {**current, "sha256": _sha(Path(out) / name), "at": at}
    data.setdefault("runs", {})[select] = names
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".json")
    with os.fdopen(handle, "w", encoding="utf8") as file:
        json.dump(data, file, indent=1, sort_keys=True)
    os.replace(temporary, path)


def skip_line(language: str, why: str) -> str:
    return f"{language}: skipped, {why} (--force renders it)"


def render_line(language: str, why: str) -> str:
    return f"{language}: rendering, {why}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "record"))
    parser.add_argument("out", type=Path, help="the folder the shots go to")
    parser.add_argument("app", type=Path, help="the built app: a .app folder or an APK")
    parser.add_argument("language")
    parser.add_argument("shots", nargs="*", help="record: the shots the run wrote")
    parser.add_argument("--select", default="", help="which shots the run asks for (its --only and --themes)")
    parser.add_argument("--setting", action="append", default=[], metavar="NAME=VALUE",
                        help="what else changes the pixels (repeatable)")
    parser.add_argument("--force", action="store_true", help="check: never skip")
    parser.add_argument("--work-dir", type=Path, help="default: companion.json's work dir (mac.dir/build)")
    args = parser.parse_intermixed_args(argv)  # record's shots come after the options
    settings = dict(setting.partition("=")[::2] for setting in args.setting)
    if args.work_dir:
        work_dir = args.work_dir
    else:
        work_dir = companion.load().work_dir
    try:
        current = stamp(args.app, args.language, settings)
    except FileNotFoundError as error:
        sys.exit(f"stamps: {error}")
    if args.command == "record":
        record(args.out, work_dir, current, args.shots, args.select)
        return 0
    fresh, why = check(args.out, work_dir, current, args.select, args.language, args.force)
    print(skip_line(args.language, why) if fresh else render_line(args.language, why))
    return 0 if fresh else 1


if __name__ == "__main__":
    companion.utf8_console()
    sys.exit(main(sys.argv[1:]))
