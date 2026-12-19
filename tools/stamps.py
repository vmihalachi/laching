#!/usr/bin/env python3
"""Stamps: what each shot was rendered from, so the screenshot tools and the layout checks skip the shots whose inputs
haven't changed. screenshots.sh (and so check-layout.sh and store-screenshots.py's Mac captures), check-layout-ios.py
and check-layout-android.py use it; an app's own capture script can too, through the two commands below.

    python3 laching/tools/stamps.py check OUT APP LANGUAGE [--select KEY] [--setting NAME=VALUE]... [--force] [--begin] [--pending]
    python3 laching/tools/stamps.py record OUT APP LANGUAGE [--select KEY] [--setting NAME=VALUE]... SHOT...

A shot's stamp has three parts: the built app without its strings (a Mac or iOS `.app`: every file but the `.lproj`
folders and the code signatures, an executable up to its signature, which a strings change rewrites), the language's
strings in it (the language itself, its own `.lproj` folders, at any depth, and the ones it falls back to: its base
language's, `Base`'s and the development region's), and the run's settings (`--setting`, plus the Mac's system
version). For Android, the SDK's aapt2 separates each language's string values from the common APK entries
and default resources. If it cannot read the table, every language depends on the entire unsigned APK.

`check` exits 0 and prints `<language>: skipped, <n> shot(s) unchanged since <when> (…)` when the last run into OUT
with the same `--select` (which shots: the run's --only and --themes) wrote shots that are all still there, unchanged
since, with this stamp; otherwise it exits 1 and prints why it renders (first render, the app changed, the strings
changed, the settings changed, a shot missing or edited since, --force). `record` notes the shots a run wrote (paths or
names in OUT): call it only after a run without problems, so a failed check is never skipped. The stamps live in
`<work dir>/stamps/` (companion.json's mac.dir/build), one file per output folder, never beside the shots, which may be
committed. Standard library only.

`--begin` forgets the earlier success before starting a render. With `--pending` it prints the names of just
the missing or edited PNGs to stdout, one per line (empty means the whole selection), and the reason to stderr.
Record every name in the selection after all its repairs pass. A command error exits 2.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import plistlib
import struct
import sys
import tempfile
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import companion  # noqa: E402

VERSION = 2  # bump when what goes into a stamp changes, so every earlier one stops matching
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


def _aapt2() -> str | None:
    """The build tools come with the SDK needed to run the emulator."""
    if found := shutil.which("aapt2"):
        return found
    import avd
    name = "aapt2.exe" if os.name == "nt" else "aapt2"
    for root in avd.sdk_roots():
        tools = [file for file in (root / "build-tools").glob(f"*/{name}") if file.is_file()]
        if tools:
            return str(max(tools, key=lambda p: tuple(map(int, re.findall(r"\d+", p.parent.name)))))
    return None


def _android_language(language: str) -> str:
    """Include all regions of the same language: Android can fall back to a sibling region."""
    base = tag(language).partition("-")[0]
    return {"iw": "he", "in": "id", "ji": "yi", "tl": "fil", "no": "nb"}.get(base, base)


def _resources(dump: str) -> dict[str, str] | None:
    """Hash the common resource table and each locale's string values, with their resource IDs.

    Only split recognized localized strings. All default values, other qualifiers and resource types stay
    common. If the dump is absent or unfamiliar, keep using the checksum of resources.arsc instead.
    """
    if not dump.startswith("Binary APK\nPackage name="):
        return None
    common = hashlib.sha256()
    languages = {}
    resource = ""
    for line in dump.splitlines(keepends=True):
        if line.startswith("    resource "):
            resource = line if re.match(r"    resource 0x[0-9a-fA-F]+ string/", line) else ""
        if resource and (match := re.match(r'      \((?:b\+)?([a-z]{2}|fil)(?:[-+][\w+-]+)?\) "', line)):
            language = _android_language(match[1])
            languages.setdefault(language, hashlib.sha256()).update((resource + line).encode())
        else:
            common.update(line.encode())
    if not languages:
        return None
    return {"": common.hexdigest(), **{key: digest.hexdigest() for key, digest in languages.items()}}


@functools.lru_cache(maxsize=4)
def _apk_resources(apk: Path, crc: int, size: int, modified: int) -> dict[str, str] | None:
    """One dump per build. Include the table's CRC, size and modification time in the cache key."""
    if not (tool := _aapt2()):
        return None
    try:
        done = subprocess.run([tool, "dump", "resources", str(apk)], capture_output=True, encoding="utf8", timeout=30)
        if done.returncode == 0 and not done.stderr.strip():
            return _resources(done.stdout)
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        pass
    return None


def apk_parts(apk: Path, language: str) -> tuple[str, str]:
    """The APK without signatures and the language's strings. v2+ signatures live outside the zip entries."""
    core, strings = hashlib.sha256(), hashlib.sha256(f"language\0{tag(language)}\n".encode())
    try:
        with zipfile.ZipFile(apk) as archive:
            for info in sorted(archive.infolist(), key=lambda info: info.filename):
                if info.filename.startswith("META-INF/"):
                    continue
                if info.filename == "resources.arsc":
                    resources = _apk_resources(apk.resolve(), info.CRC, info.file_size, apk.stat().st_mtime_ns)
                    if resources:
                        core.update(f"resources.arsc\0{resources['']}\n".encode())
                        strings.update(resources.get(_android_language(language), "").encode())
                        continue
                core.update(f"{info.filename}\0{info.CRC:08x}\0{info.file_size}\n".encode())
    except zipfile.BadZipFile:  # not a zip: the whole file
        core = hashlib.sha256(apk.read_bytes())
    return core.hexdigest(), strings.hexdigest()


def stamp(app: Path, language: str, settings: dict[str, str] | None = None) -> dict[str, str]:
    """The stamp of the shots `app` draws in `language` with `settings`: {app, strings, settings}, each a hash."""
    app = Path(app)
    if not app.exists():
        raise FileNotFoundError(f"no built app at {app}")
    if app.is_dir():
        core, strings = bundle_parts(app, language)
    else:
        core, strings = apk_parts(app, language)
    return parts(core, strings, settings)


def parts(core: str, strings: str, settings: dict | None) -> dict[str, str]:
    """The input, localized content and effective settings for either a capture or a composed image."""
    every = {"version": VERSION, "host": f"{platform.system()} {platform.mac_ver()[0]}".strip(), "settings": settings}
    return {"app": core, "strings": strings,
            "settings": hashlib.sha256(json.dumps(every, sort_keys=True).encode()).hexdigest()}


def store(out: Path, work_dir: Path) -> Path:
    """The file of the stamps of the shots in `out`: one per output folder, under `work_dir`/stamps."""
    key = hashlib.sha256(str(Path(out).resolve()).encode()).hexdigest()[:20]
    return Path(work_dir) / "stamps" / f"{key}.json"


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text("utf8"))
        if not isinstance(data, dict) or not all(isinstance(data.get(key), dict) for key in ("runs", "shots")):
            return {}
        for names in data["runs"].values():
            if not isinstance(names, list) or not all(isinstance(n, str) and Path(n).name == n
                                                      and isinstance(data["shots"].get(n), dict) for n in names):
                return {}
        return data
    except (OSError, ValueError):
        return {}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(out: Path, work_dir: Path, current: dict[str, str], select: str = "", language: str = "",
          force: bool = False, reasons: tuple = PARTS) -> tuple[bool, str]:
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
        for part, why in reasons:
            if recorded.get(part) != current[part]:
                return False, why.format(language=language or "language's")
    when = min(shots[name].get("at", "") for name in names)
    return True, f"{len(names)} shot(s) unchanged since {when}" if when else f"{len(names)} shot(s) unchanged"


class Render(NamedTuple):
    """What remains of a previous successful selection. No repair list means render the original request in full."""
    fresh: bool
    why: str
    repair: tuple[str, ...] = ()
    keep: tuple[str, ...] = ()

    @property
    def windows(self) -> list[str]:
        return list(dict.fromkeys(re.sub(r"-(?:light|dark)$", "", Path(name).stem) for name in self.repair))

    def themes(self, original: str) -> str:
        # Some apps capture both themes in one launch. Narrow the request only if every repair has the same theme.
        for mode in ("light", "dark"):
            if self.repair and all(name.endswith(f"-{mode}.png") for name in self.repair):
                return mode
        return original

    def describe(self, language: str) -> str:
        if self.fresh:
            return skip_line(language, self.why)
        line = render_line(language, self.why)
        if self.keep:
            line += f" (skipped {len(self.keep)} unchanged shot(s))"
        return line

    @contextmanager
    def destination(self, out: Path):
        """Simulators clear the destination. For a repair, move only the requested files back from a scratch run."""
        if not self.repair:
            yield out
            return
        with tempfile.TemporaryDirectory(dir=out.parent) as temp:
            scratch = Path(temp) / "shots"
            yield scratch
            for name in self.repair:
                source = scratch / name
                if not source.is_file() or not source.stat().st_size:
                    raise RuntimeError(f"{name}: not drawn")
            for name in self.repair:
                (scratch / name).replace(out / name)
            (out / "problems.txt").unlink(missing_ok=True)
            if (scratch / "problems.txt").is_file():
                (scratch / "problems.txt").replace(out / "problems.txt")


def begin(out: Path, work_dir: Path, current: dict[str, str], select: str, language: str, force: bool) -> Render:
    """Plan a capture. Only narrow a known, otherwise identical selection with missing or edited outputs.
    A new build can add or remove windows, so it must run the full selection again."""
    fresh, why = check(out, work_dir, current, select, language, force)
    if fresh:
        return Render(True, why)
    data = _load(store(out, work_dir))
    invalidate(out, work_dir, select)
    names = data.get("runs", {}).get(select, [])
    if force or not names:
        return Render(False, why)
    keep, repair = [], []
    for name in names:
        previous = data["shots"][name]
        if not re.fullmatch(r"[\w.-]+\.png", name) or any(previous.get(k) != v for k, v in current.items()):
            return Render(False, why)
        path = out / name
        (keep if path.is_file() and previous.get("sha256") == _sha(path) else repair).append(name)
    if not keep or not repair:
        return Render(False, why)
    return Render(False, why, tuple(repair), tuple(keep))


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
    _save(path, data)


def invalidate(out: Path, work_dir: Path, select: str) -> None:
    """Forget a success before starting its replacement, even if a failed retry leaves identical pixels."""
    path = store(out, work_dir)
    data = _load(path)
    runs = data.get("runs", {})
    if select in runs:
        # A failed retry of one window must not be hidden by a previous full pass over that window.
        changed = set(runs.pop(select))
        data["runs"] = {key: names for key, names in runs.items() if changed.isdisjoint(names)}
        _save(path, data)


def _save(path: Path, data: dict) -> None:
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
    parser.add_argument("--begin", action="store_true", help="check: forget a previous success before rendering")
    parser.add_argument("--pending", action="store_true", help="check --begin: list just the files to repair on stdout")
    parser.add_argument("--work-dir", type=Path, help="default: companion.json's work dir (mac.dir/build)")
    args = parser.parse_intermixed_args(argv)  # record's shots come after the options
    if args.pending and (not args.begin or args.command != "check"):
        parser.error("--pending needs check --begin")
    settings = dict(setting.partition("=")[::2] for setting in args.setting)
    if args.work_dir:
        work_dir = args.work_dir
    else:
        work_dir = companion.load().work_dir
    try:
        current = stamp(args.app, args.language, settings)
        if args.command == "record":
            record(args.out, work_dir, current, args.shots, args.select)
            return 0
        if args.begin:
            render = begin(args.out, work_dir, current, args.select, args.language, args.force)
        else:
            render = Render(*check(args.out, work_dir, current, args.select, args.language, args.force))
    except OSError as error:
        parser.error(str(error))
    print(render.describe(args.language), file=sys.stderr if args.pending else sys.stdout)
    if args.pending:
        for name in render.repair:
            print(name)
    return 0 if render.fresh else 1


if __name__ == "__main__":
    companion.utf8_console()
    sys.exit(main(sys.argv[1:]))
