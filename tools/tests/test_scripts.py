#!/usr/bin/env python3
"""Tests for the shell scripts and the small tools of tools/: conformance.sh, screenshots.sh and install-dev.sh run
against fake `swift` / `xcodebuild` commands over the fixture app; fonts.py's plan comes from companion.json;
store-screenshots.py and dev-icon.swift run when Pillow 13 or later and a Mac with Swift are around."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import companion  # noqa: E402
import fonts  # noqa: E402
import pillowcheck  # noqa: E402
from support import (  # noqa: E402
    BASH, DOTNET_HOST, HERE, NO_SHELL, TOOLS, WINDOWS, FixtureAppTestCase, fixture_app, git, results, search_path, shell,
)


def png(path: Path, size: int, rgba=(255, 200, 0, 255)) -> None:
    raw = b"".join(b"\x00" + bytes(rgba) * size for _ in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class ScriptTests(FixtureAppTestCase):
    def setUp(self):
        super().setUp()
        self.bin = self.root / "fake-bin"
        self.bin.mkdir()
        self.log = self.root / "calls.log"
        # No test reaches a real Parallels VM: a run over a Windows path asks vm.sh, which would build there. A test
        # that wants a VM fakes its own prlctl over this one.
        self.fake("prlctl", 'echo "Failed to get VM config: The virtual machine could not be found."; exit 255\n')

    def fake(self, name: str, body: str) -> None:
        path = self.bin / name
        # LF on Windows too: sh reads a \r as part of its line.
        path.write_text("#!/bin/sh\n" + body, "utf8", newline="\n")
        path.chmod(0o755)

    def fake_python(self, name: str, script: Path) -> None:
        """A fake command that runs the Python `script`: a shell script on macOS and Linux, a `.cmd` on Windows, which
        can't start a `#!/bin/sh` file."""
        if WINDOWS:
            (self.bin / f"{name}.cmd").write_text(f'@"{sys.executable}" "{script}" %*\n', "utf8")
        else:
            self.fake(name, f'exec "{sys.executable}" "{script}" "$@"\n')

    def run_script(self, script: str, *args: str, env: dict | None = None, cwd: Path | None = None):
        if script.endswith(".sh") and BASH is None:
            self.skipTest(NO_SHELL)
        environment = {**os.environ, "PATH": search_path(self.bin), **(env or {})}
        return subprocess.run(
            [*shell(TOOLS / script), *args] if script.endswith(".sh") else [sys.executable, str(TOOLS / script), *args],
            cwd=cwd or self.root,
            env=environment, capture_output=True, encoding="utf8",
        )

    def test_utf8_console_survives_a_cp1252_console(self):
        result = subprocess.run(
            [sys.executable, "-c", "import companion; companion.utf8_console(); print('a \\u2192 b \\u2026')"],
            cwd=TOOLS, env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode("utf8").strip(), "a → b …")

    def test_conformance_runs_the_apps_generator(self):
        self.fake("swift", f'echo "$FIXTURE_WRITE_CONFORMANCE $*" > "{self.log}"\n')
        result = self.run_script("conformance.sh", cwd=self.root / "macos")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.log.read_text().strip(),
            "1 test --package-path macos/FixtureCore --filter ConformanceTests/testWriteVectors",
        )
        self.assertIn("Updated conformance/ from macos/FixtureCore", result.stdout)

    def test_screenshots_build_run_and_copy(self):
        # xcodebuild "builds" an app that writes its PNGs, one more than asked for, and prints the folder.
        self.fake("xcodebuild", f'''echo "$*" > "{self.log}"
while [ $# -gt 0 ]; do [ "$1" = -derivedDataPath ] && derived="$2"; shift; done
app="$derived/Build/Products/Debug/Fixture.app/Contents/MacOS"
mkdir -p "$app"
cat > "$app/Fixture" <<'APP'
#!/bin/sh
out="{self.root}/renders/screenshots-$$"
mkdir -p "$out"
echo "$LACHING_SCREENSHOT_MODE hidden=$LACHING_SCREENSHOT_HIDDEN skin=$LACHING_SCREENSHOT_SKIN themes=$LACHING_SCREENSHOT_THEMES $*" >> "{self.root / 'runs.log'}"
printf png > "$out/panel-light.png"
printf png > "$out/demo-light.png"
echo "$out"
APP
chmod +x "$app/Fixture"
''')
        out = self.root / "shots"
        result = self.run_script("screenshots.sh", "--only", "panel", str(out), "it")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-project Fixture.xcodeproj -scheme Fixture -configuration Debug", self.log.read_text())
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["panel-light.png"], "only the shots asked for")
        self.assertIn("1 screenshots in", result.stdout)
        # --only runs hidden unless --front; a full run comes forward; --skin wears one; --themes names the appearances;
        # --build-only doesn't run the app.
        self.run_script("screenshots.sh", "--only", "panel", "--front", str(out), "it")
        self.run_script("screenshots.sh", str(out), "it")
        self.run_script("screenshots.sh", "--skin", "auguste", str(out), "it")
        self.run_script("screenshots.sh", "--only", "panel", "--themes", "dark,light", str(out), "it")
        self.run_script("screenshots.sh", "--build-only")
        runs = (self.root / "runs.log").read_text().splitlines()
        self.assertEqual([line.split(" -Apple")[0] for line in runs],
                         ["panel hidden=1 skin= themes=", "panel hidden=0 skin= themes=", "all hidden=0 skin= themes=",
                          "all hidden=0 skin=auguste themes=", "panel hidden=1 skin= themes=dark,light"])

        # A demo app can render more than requested. Repair just the changed file and preserve the other one.
        self.run_script("screenshots.sh", "--force", str(out), "it")
        panel = out / "panel-light.png"
        os.utime(panel, (1, 1))
        (out / "demo-light.png").unlink()
        repaired = self.run_script("screenshots.sh", str(out), "it")
        self.assertEqual(repaired.returncode, 0, repaired.stderr)
        self.assertIn("demo-light.png is missing (skipped 1 unchanged shot(s))", repaired.stdout)
        self.assertIn("demo hidden=0 skin= themes=light", (self.root / "runs.log").read_text().splitlines()[-1])
        self.assertEqual(panel.stat().st_mtime, 1)
        self.assertIn("skipped, 2 shot(s)", self.run_script("screenshots.sh", str(out), "it").stdout)

    def test_screenshots_build_with_the_shared_compilation_cache_unless_turned_off(self):
        self.fake("xcodebuild", f'echo "$*" > "{self.log}"\n')
        self.assertEqual(self.run_script("screenshots.sh", "--build-only").returncode, 0)
        arguments = self.log.read_text().split()
        self.assertIn("COMPILATION_CACHE_ENABLE_CACHING=YES", arguments)
        self.assertIn(f"COMPILATION_CACHE_CAS_PATH={companion.COMPILATION_CACHE}", arguments)
        self.assertIn("SWIFT_ENABLE_PROJECT_PREFIX_MAPPING=YES", arguments, "a build that's only run maps its paths")
        self.assertEqual(self.run_script("screenshots.sh", "--build-only",
                                         env={"LACHING_COMPILATION_CACHE": "0"}).returncode, 0)
        self.assertNotIn("COMPILATION_CACHE", self.log.read_text())

    def fake_app(self, problems: dict[str, str] | None = None) -> None:
        """xcodebuild "builds" an app that writes a shot and prints its folder; in the languages named in `problems`
        it also writes that problems.txt, as ScreenshotCapture.finish() does."""
        cases = "".join(f'  {lang}) printf "%s\\n" "{text}" > "$out/problems.txt" ;;\n' for lang, text in (problems or {}).items())
        self.fake("xcodebuild", f'''echo build >> "{self.log}"
while [ $# -gt 0 ]; do [ "$1" = -derivedDataPath ] && derived="$2"; shift; done
app="$derived/Build/Products/Debug/Fixture.app/Contents/MacOS"
mkdir -p "$app"
cat > "$app/Fixture" <<'APP'
#!/bin/sh
out="{self.root}/renders/screenshots-$$"
mkdir -p "$out"
printf png > "$out/panel-light.png"
case "$4" in  # -AppleLanguages (xx) -AppleLocale xx
{cases}esac
echo "$out"
APP
chmod +x "$app/Fixture"
''')

    def test_screenshots_fail_on_the_problems_the_run_reports(self):
        self.fake_app({"it": "panel-light.png: the content needs 540 pt of height, the window has 520"})
        out = self.root / "shots"
        result = self.run_script("screenshots.sh", str(out), "it")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("Problems (it):", result.stderr)
        self.assertIn("the content needs 540 pt", result.stderr)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["panel-light.png", "problems.txt"],
                         "the shots are still copied, the problems beside them")
        self.assertIn("the content needs 540 pt", (out / "problems.txt").read_text())
        self.assertEqual(self.run_script("screenshots.sh", str(out), "en").returncode, 0)
        self.assertFalse((out / "problems.txt").exists(), "a clean run removes the last run's problems")

    def test_check_layout_runs_every_language_and_names_the_ones_that_fail(self):
        self.fake_app({"de": "panel-light.png: the content needs 540 pt of height, the window has 520"})
        result = self.run_script("check-layout.sh")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual([line for line in result.stdout.splitlines() if line.startswith("==")], ["== en", "== it", "== de"])
        self.assertIn("Layout problems in: de", result.stderr)
        self.assertTrue((self.root / "macos" / "build" / "layout-check" / "it" / "panel-light.png").exists())
        self.assertEqual(self.log.read_text().split(), ["build"], "one build for every language")
        self.assertIn("panel-light.png: the content needs 540 pt", result.stderr)
        passing = self.run_script("check-layout.sh", "--only", "panel", "en", "it")
        self.assertEqual(passing.returncode, 0, passing.stderr)
        self.assertIn("Every window fits in: en it", passing.stdout)

    def test_screenshots_skip_a_language_whose_inputs_have_not_changed(self):
        self.fake_app({"de": "panel-light.png: the content needs 540 pt of height, the window has 520"})
        out = self.root / "shots"
        first = self.run_script("screenshots.sh", str(out), "it")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("it: rendering, no earlier render", first.stdout)
        again = self.run_script("screenshots.sh", str(out), "it")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertRegex(again.stdout, r"it: skipped, 1 shot\(s\) unchanged since .+ \(--force renders it\)")
        self.assertNotIn("screenshots in", again.stdout, "the app didn't run")
        self.assertEqual(self.log.read_text().split(), ["build"] * 2, "the build still runs, and is current")
        forced = self.run_script("screenshots.sh", "--force", str(out), "it")
        self.assertIn("it: rendering, --force", forced.stdout)
        self.assertIn("1 screenshots in", forced.stdout)
        other = self.run_script("screenshots.sh", "--skin", "auguste", str(out), "it")
        self.assertIn("it: rendering, the settings changed", other.stdout)
        (out / "panel-light.png").write_bytes(b"edited")
        edited = self.run_script("screenshots.sh", "--skin", "auguste", str(out), "it")
        self.assertIn("it: rendering, panel-light.png changed since its render", edited.stdout)
        # A run with problems isn't stamped: the next one checks again.
        failing = self.root / "failing"
        self.assertEqual(self.run_script("screenshots.sh", str(failing), "de").returncode, 1)
        failed_again = self.run_script("screenshots.sh", str(failing), "de")
        self.assertEqual(failed_again.returncode, 1)
        self.assertIn("de: rendering, no earlier render", failed_again.stdout)
        self.assertFalse(any(out.glob("*.json")) or any(failing.glob("*.json")), "the stamps live in the work dir")
        self.assertTrue(any((self.root / "macos" / "build" / "stamps").glob("*.json")))

    def test_check_layout_says_which_languages_it_skipped(self):
        self.fake_app({"de": "panel-light.png: the content needs 540 pt of height, the window has 520"})
        self.assertEqual(self.run_script("check-layout.sh").returncode, 1)
        again = self.run_script("check-layout.sh")
        self.assertEqual(again.returncode, 1, again.stdout + again.stderr)
        report = again.stdout.splitlines()
        self.assertRegex(report[report.index("== en") + 1], r"^  en: skipped, 1 shot\(s\) unchanged since ")
        self.assertRegex(report[report.index("== it") + 1], r"^  it: skipped, ")
        self.assertEqual(report[report.index("== de") + 1], "  de: rendering, no earlier render")
        self.assertIn("Layout problems in: de", again.stderr)
        forced = self.run_script("check-layout.sh", "--force", "en")
        self.assertEqual(forced.returncode, 0, forced.stderr)
        self.assertIn("  en: rendering, --force", forced.stdout)

    @unittest.skipIf(WINDOWS, "the fake xcrun is a shell script")
    def test_check_layout_ios_runs_the_languages_on_clones_and_names_what_fails(self):
        state = self.root / "simulators.json"
        fake_simctl = self.root / "fake_simctl.py"
        # The Simulator in a JSON file: one runtime with an SE and an iPad, made and cloned devices, and an app that
        # writes a shot (plus problems.txt in German) and prints its folder with the pty's \r, as the real one does.
        fake_simctl.write_text(f"""import fcntl, json, os, sys, tempfile
from pathlib import Path
state = Path({str(state)!r})
# The clones boot side by side: one simctl at a time reads and writes the state.
lock = open(str(state) + ".lock", "w")
fcntl.flock(lock, fcntl.LOCK_EX)
data = json.loads(state.read_text()) if state.exists() else {{"devices": [], "next": 1}}
args = sys.argv[2:]
with open({str(self.log)!r}, "a") as log:
    log.write(" ".join(args[:1] + [a for a in args[1:2] if a in ("-j",)]) + "\\n")
def save():
    state.write_text(json.dumps(data))
def new(name):
    udid = f"UDID-{{data['next']}}"
    data["next"] += 1
    data["devices"].append({{"udid": udid, "name": name, "state": "Shutdown", "isAvailable": True}})
    save()
    print(udid)
command = args[0]
if command == "list" and "runtimes" in args:
    types = [{{"identifier": "com.apple.CoreSimulator.SimDeviceType." + t}}
             for t in ("iPhone-SE-3rd-generation", "iPad-Pro-13-inch-M5-12GB")]
    print(json.dumps({{"runtimes": [{{"identifier": "iOS-27-0", "name": "iOS 27.0", "version": "27.0",
                                     "isAvailable": True, "platform": "iOS", "supportedDeviceTypes": types}}]}}))
elif command == "list":
    print(json.dumps({{"devices": {{"iOS-27-0": data["devices"]}}}}))
elif command == "create":
    new(args[1])
elif command == "clone":
    new(args[2])
elif command == "delete":
    data["devices"] = [d for d in data["devices"] if d["udid"] != args[1]]
    save()
elif command == "launch":
    out = Path(tempfile.mkdtemp())
    requested = os.environ.get("SIMCTL_CHILD_LACHING_SCREENSHOT_MODE")
    if requested in ("all", "home"):
        (out / "home-light.png").write_bytes(b"png")
    if requested in ("all", "panel"):
        (out / "panel-light.png").write_bytes(b"png")
    language = args[args.index("-AppleLanguages") + 1].strip("()")
    locale = args[args.index("-AppleLocale") + 1]
    with open({str(self.log)!r}, "a") as log:
        log.write(f"run {{language}} {{locale}} {{os.environ.get('SIMCTL_CHILD_LACHING_SCREENSHOT_MODE')}} "
                  f"{{os.environ.get('SIMCTL_CHILD_LACHING_SCREENSHOT_ORIENTATION', '-')}}\\n")
    if language == "de":
        (out / "problems.txt").write_text("home-light.png: “Wiederholungen” is cut short\\n")
    sys.stdout.write(f"app.fixture.dev: 4242\\r\\n{{out}}\\r\\n")
""", "utf8")
        self.fake("xcrun", f'exec "{sys.executable}" "{fake_simctl}" "$@"\n')
        app = self.root / "Fixture.app"
        app.mkdir()
        (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "app.fixture.dev"}))

        result = self.run_script("check-layout-ios.py", "--app", str(app), "--devices", "se,ipad-landscape", "en", "de")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual([line for line in result.stdout.splitlines() if line.startswith("==")],
                         ["== ios-se en", "== ios-se de", "== ios-ipad-landscape en", "== ios-ipad-landscape de"])
        self.assertIn("“Wiederholungen” is cut short", result.stdout)
        self.assertIn("Layout problems in: ios-se/de ios-ipad-landscape/de", result.stderr)
        checked = self.root / "macos" / "build" / "layout-check"
        self.assertTrue((checked / "ios-ipad-landscape" / "en" / "home-light.png").exists())
        self.assertTrue((checked / "ios-se" / "de" / "problems.txt").exists())
        runs = sorted(line for line in self.log.read_text().splitlines() if line.startswith("run "))
        self.assertEqual(runs, ["run de de_DE all -", "run de de_DE all landscape", "run en en_US all -",
                                "run en en_US all landscape"])
        names = [d["name"] for d in json.loads(state.read_text())["devices"]]
        self.assertEqual(sorted(names), ["fixture layout: iPad-Pro-13-inch-M5-12GB", "fixture layout: iPhone-SE-3rd-generation"],
                         "the templates stay, the clones go")

        self.log.unlink()
        home = checked / "ios-se" / "en" / "home-light.png"
        os.utime(home, (1, 1))
        (home.parent / "panel-light.png").unlink()
        repaired = self.run_script("check-layout-ios.py", "--app", str(app), "--devices", "se", "en")
        self.assertEqual(repaired.returncode, 0, repaired.stderr)
        self.assertIn("run en en_US panel -", self.log.read_text())
        self.assertEqual(home.stat().st_mtime, 1)
        self.assertIn("skipped 1 unchanged shot(s)", repaired.stdout + repaired.stderr)

        self.log.unlink()
        passing = self.run_script("check-layout-ios.py", "--app", str(app), "--devices", "se", "--only", "home", "en")
        self.assertEqual(passing.returncode, 0, passing.stderr)
        self.assertIn("Every screen fits on se in: en", passing.stdout)
        self.assertNotIn("create", self.log.read_text().split(), "the template is made once")
        self.assertIn("run en en_US home -", self.log.read_text())

        self.log.unlink()
        skipped = self.run_script("check-layout-ios.py", "--app", str(app), "--devices", "se", "--only", "home", "en")
        self.assertEqual(skipped.returncode, 0, skipped.stderr)
        self.assertRegex(skipped.stdout + skipped.stderr, r"ios-se en: skipped, 1 shot\(s\) unchanged since ")
        self.assertFalse(self.log.exists() and "run " in self.log.read_text(), "nothing ran")
        self.assertFalse(self.log.exists() and "clone" in self.log.read_text().split(), "no simulator started")
        forced = self.run_script("check-layout-ios.py", "--app", str(app), "--devices", "se", "--only", "home", "--force",
                                 "en")
        self.assertEqual(forced.returncode, 0, forced.stderr)
        self.assertIn("run en en_US home -", self.log.read_text())
        larger = self.run_script("check-layout-ios.py", "--app", str(app), "--devices", "se", "--only", "home",
                                 "--text-size", "accessibility-large", "en")
        self.assertIn("ios-se en: rendering, the settings changed", larger.stdout + larger.stderr)

    def android_config(self, extra_shot: bool = True) -> None:
        """The fixture app with an Android side: `android/` and a `droid` platform captured on the AVD Pixel_8."""
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        data["android"] = {"dir": "android", "core": "core", "app": "app"}
        data["screens"]["platforms"]["droid"] = {"capture": "android", "label": "Android", "avd": "Pixel_8"}
        data["screens"]["list"]["home"]["android"] = "today"
        if extra_shot:
            data["screens"]["list"]["settings"]["droid"] = {"shot": "settings", "env": {"LACHING_SCREENSHOT_MODE": "two"}}
        config.write_text(json.dumps(data), "utf8")

    def test_check_layout_android_boots_an_emulator_and_runs_the_languages_on_it(self):
        self.android_config()
        state = self.root / "device"  # the emulator's files/screens, and the marker `emu kill` leaves
        state.mkdir()
        fake_adb = self.root / "fake_adb.py"
        # adb against a device that is up at once: the app writes its shots (plus problems.txt in German) into
        # files/screens when started in screenshot mode; `emu kill` tells the fake emulator to exit, `emu avd snapshot
        # save` keeps the device's properties (ram.json) as the snapshot's, for the fake emulator to load.
        fake_adb.write_text(f"""import json, shutil, sys, time
from pathlib import Path
state = Path({str(state)!r})
screens = state / "files" / "screens"
ram = state / "ram.json"
args = sys.argv[1:]
if args[:1] == ["-s"]:
    args = args[2:]
def log(line):
    with open({str(self.log)!r}, "a") as out:
        out.write(line + "\\n")
command = args[0]
if command == "install":
    log("install " + Path(args[-1]).name)
elif command == "emu" and args[1:2] == ["posture"]:
    log("posture " + args[2])
    print("OK")
elif command == "emu" and args[1:4] == ["avd", "snapshot", "save"]:
    (state / "snapshots").mkdir(exist_ok=True)
    shutil.copy(ram, state / "snapshots" / args[4])
    log("save " + args[4])
    print("OK")
elif command == "emu":
    (state / "killed").touch()
    log("kill")
elif command == "exec-out":
    sys.stdout.buffer.write((screens / Path(args[-1]).name).read_bytes())
elif command == "shell":
    words = args[1:]
    if words[:2] == ["getprop", "sys.boot_completed"]:
        print("1")
    elif words[:1] == ["date"]:
        print(int(time.time()))
    elif words[:1] == ["getprop"]:
        print(json.loads(ram.read_text()).get(words[1], ""))
    elif words[:1] == ["setprop"]:
        ram.write_text(json.dumps({{**json.loads(ram.read_text()), words[1]: words[2]}}))
    elif words[:3] == ["settings", "put", "system"]:
        log(" ".join(words[3:]))
    elif words[:2] == ["wm", "user-rotation"]:
        log(" ".join(words[1:]))
    elif words[:2] == ["wm", "size"]:
        print("Physical size: 2560x1600")
    elif words[:2] == ["cmd", "device_state"]:
        print("Committed state: DeviceState{{identifier=2, name='OPENED', app_accessible=true}}")
    elif words[:2] == ["cmd", "package"]:
        print("priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true")
        print("app.fixture.dev/.Main")
    elif words[:2] == ["am", "start"]:
        value = lambda key: words[words.index(key) + 1]
        language = value("LACHING_LANG")
        log(f"start {{language}} {{value('LACHING_REGION')}} {{value('LACHING_SCREENSHOT_MODE')}} {{value('LACHING_SCREENS')}}")
        screens.mkdir(parents=True, exist_ok=True)
        for shot in value("LACHING_SCREENS").split(","):
            for theme in ("light", "dark"):
                (screens / f"{{shot}}-{{theme}}.png").write_bytes(b"png")
        if language == "de":
            with open(screens / "problems.txt", "a", encoding="utf8") as problems:
                problems.write(f"{{value('LACHING_SCREENS')}}-light.png: “Wiederholungen” is cut short\\n")
        (screens / "done").touch()
    elif words[:1] == ["run-as"]:
        sub = words[2:]
        if sub[:2] == ["rm", "-rf"]:
            shutil.rmtree(screens, ignore_errors=True)
        elif sub == ["ls", "files/screens/done"]:
            sys.exit(0 if (screens / "done").exists() else 1)
        elif sub == ["ls", "files/screens"]:
            print("\\n".join(sorted(p.name for p in screens.iterdir())))
""", "utf8")
        fake_emulator = self.root / "fake_emulator.py"
        # The emulator starts with the properties of the snapshot it loads, else none.
        fake_emulator.write_text(f"""import shutil, sys, time
from pathlib import Path
state = Path({str(state)!r})
args = sys.argv[1:]
with open({str(self.log)!r}, "a") as out:
    out.write("emulator " + " ".join(args) + "\\n")
saved = state / "snapshots" / (args[args.index("-snapshot") + 1] if "-snapshot" in args else "-")
(state / "ram.json").write_bytes(saved.read_bytes() if saved.is_file() else b"{{}}")
while not (state / "killed").exists():
    time.sleep(0.1)
""", "utf8")
        self.fake_python("adb", fake_adb)
        self.fake_python("emulator", fake_emulator)
        apk = self.root / "app-debug.apk"
        apk.write_bytes(b"apk")

        avds = self.root / "avd"  # the AVD's folder, where the snapshot's marker goes
        (avds / "Pixel_8.avd").mkdir(parents=True)
        env = {"ANDROID_AVD_HOME": str(avds)}

        result = self.run_script("check-layout-android.py", "--apk", str(apk), "--devices", "Pixel_8", "--font-scale", "2.0",
                                 "--posture", "open", "--orientation", "portrait", "en", "de", env=env)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual([line for line in result.stdout.splitlines() if line.startswith("==")],
                         ["== android-Pixel_8 en", "== android-Pixel_8 de"])
        self.assertIn("settings-light.png: “Wiederholungen” is cut short", result.stdout, result.stderr)
        self.assertIn("today-light.png: “Wiederholungen” is cut short", result.stdout)
        self.assertIn("Layout problems in: android-Pixel_8/de", result.stderr)
        checked = self.root / "macos" / "build" / "layout-check" / "android-Pixel_8"
        self.assertTrue((checked / "en" / "today-light.png").exists())
        self.assertTrue((checked / "en" / "settings-dark.png").exists())
        self.assertEqual(len((checked / "de" / "problems.txt").read_text("utf8").splitlines()), 2,
                         "both launches' problems, one file")
        self.assertTrue((checked / "emulator.log").exists())
        lines = self.log.read_text().splitlines()
        self.assertEqual([line for line in lines if line.startswith("emulator ")], [
            "emulator -avd Pixel_8 -port 5554 -no-window -no-audio -no-boot-anim -no-snapshot-load -no-snapshot-save "
            "-gpu swiftshader_indirect"])
        self.assertEqual([line for line in lines if line.startswith(
            ("start", "install", "font_scale", "posture", "user-rotation", "kill", "save"))], [
            "font_scale 1.0", "save laching-screens", "install app-debug.apk", "font_scale 2.0", "posture 3",
            "user-rotation lock 1",  # portrait on a display that is landscape at rest
            "start en US screens today", "start en US two settings", "start de DE screens today", "start de DE two settings",
            "font_scale 1.0", "user-rotation free", "kill",
        ])

        self.log.unlink()
        (state / "killed").unlink()
        passing = self.run_script("check-layout-android.py", "--apk", str(apk), "--devices", "Pixel_8", "--only", "today", "en",
                                  env=env)
        self.assertEqual(passing.returncode, 0, passing.stdout + passing.stderr)
        self.assertIn("Every screen fits on Pixel_8 in: en", passing.stdout)
        lines = self.log.read_text().splitlines()
        self.assertEqual([line for line in lines if line.startswith(("emulator ", "font_scale", "save", "install", "start"))], [
            "emulator -avd Pixel_8 -port 5554 -no-window -no-audio -no-boot-anim -snapshot laching-screens "
            "-no-snapshot-save -gpu swiftshader_indirect",
            "font_scale 1.0", "install app-debug.apk", "start en US screens today",
        ], "a loaded snapshot also starts at normal text size")

        self.log.unlink()
        (state / "killed").unlink()
        cold = self.run_script("check-layout-android.py", "--apk", str(apk), "--devices", "Pixel_8", "--only", "today",
                               "--cold", "en", env=env)
        self.assertEqual(cold.returncode, 0, cold.stdout + cold.stderr)
        lines = self.log.read_text().splitlines()
        self.assertIn("-no-snapshot-load -no-snapshot-save", lines[0])
        self.assertLess(lines.index("font_scale 1.0"), lines.index("save laching-screens"))

        # The default and an explicit 1.0 use the same stamp, so no emulator boots.
        self.log.unlink()
        (state / "killed").unlink()
        skipped = self.run_script("check-layout-android.py", "--apk", str(apk), "--devices", "Pixel_8", "--only", "today",
                                  "--font-scale", "1.0", "en", env=env)
        self.assertEqual(skipped.returncode, 0, skipped.stdout + skipped.stderr)
        self.assertRegex(skipped.stdout + skipped.stderr, r"android-Pixel_8 en: skipped, 2 shot\(s\) unchanged since ")
        self.assertFalse(self.log.exists(), "no emulator, no adb")
        light = checked / "en" / "today-light.png"
        os.utime(light, (1, 1))
        (checked / "en" / "today-dark.png").unlink()
        repaired = self.run_script("check-layout-android.py", "--apk", str(apk), "--devices", "Pixel_8", "--only", "today",
                                   "en", env=env)
        self.assertEqual(repaired.returncode, 0, repaired.stdout + repaired.stderr)
        self.assertIn("skipped 1 unchanged shot(s)", repaired.stdout + repaired.stderr)
        self.assertEqual(light.stat().st_mtime, 1)
        self.log.unlink()
        (state / "killed").unlink()
        apk.write_bytes(b"another apk")
        rebuilt = self.run_script("check-layout-android.py", "--apk", str(apk), "--devices", "Pixel_8", "--only", "today",
                                  "en", env=env)
        self.assertEqual(rebuilt.returncode, 0, rebuilt.stdout + rebuilt.stderr)
        self.assertIn("android-Pixel_8 en: rendering, the app changed", rebuilt.stdout + rebuilt.stderr)
        self.assertIn("start en US screens today", self.log.read_text())

    def test_check_layout_android_needs_an_avd(self):
        self.android_config()
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        del data["screens"]["platforms"]["droid"]["avd"]
        config.write_text(json.dumps(data), "utf8")
        result = self.run_script("check-layout-android.py", "--apk", "x.apk", "en")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no AVD: --devices NAME", result.stderr)

    def test_check_layout_android_counts_an_empty_shot_as_not_drawn(self):
        spec = importlib.util.spec_from_file_location("check_layout_android", TOOLS / "check-layout-android.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        (self.root / "today-light.png").write_bytes(b"png")
        (self.root / "today-dark.png").write_bytes(b"")
        self.assertEqual(tool.problems_in(self.root, ["today", "help"]),
                         ["today-dark.png: not drawn", "help-light.png: not drawn", "help-dark.png: not drawn"])

    @unittest.skipIf(WINDOWS, "the fakes are sh scripts")
    def test_verify_runs_the_kotlin_checks(self):
        self.android_config(extra_shot=False)
        self.fake("ktlint", f'echo "ktlint $*" >> "{self.log}"\n')
        self.fake("java", f'echo "java $*" >> "{self.log}"\n')
        gradlew = self.root / "android" / "gradlew"
        gradlew.parent.mkdir()
        gradlew.write_text(f'#!/bin/sh\necho "gradlew $*" >> "{self.log}"\n', "utf8")
        gradlew.chmod(0o755)
        source = self.root / "android" / "core" / "src" / "main" / "kotlin" / "A.kt"
        source.parent.mkdir(parents=True)
        source.write_text("fun a() = 1\n", "utf8")

        fast = self.run_script("verify.sh", "--fast", "--", "android/core/src/main/kotlin/A.kt")
        self.assertEqual(fast.returncode, 0, fast.stdout + fast.stderr)
        self.assertIn("ok    ktlint", fast.stdout)
        self.assertIn("ktlint android/core/src/main/kotlin/A.kt", self.log.read_text())
        self.assertNotIn("gradlew", self.log.read_text(), "--fast leaves the tests")

        self.log.unlink()
        slow = self.run_script("verify.sh", "--", "android/core/src/main/kotlin/A.kt")
        self.assertEqual(slow.returncode, 0, slow.stdout + slow.stderr)
        self.assertIn("ok    gradlew :core:test", slow.stdout)
        self.assertIn("gradlew :core:test -q --console=plain", self.log.read_text())
        vectors = self.run_script("verify.sh", "--", "conformance/phrases.json")
        self.assertIn("ok    gradlew :core:test", vectors.stdout, "the vectors are what :core replays")

        (self.bin / "ktlint").unlink()
        gradlew.unlink()
        # $PATH without the folders that hold a real ktlint (Homebrew's, on the maintainer's Mac).
        without = [f for f in os.environ["PATH"].split(os.pathsep) if not (Path(f) / "ktlint").exists()]
        path = os.pathsep.join([str(self.bin), str(Path(sys.executable).parent), *without])
        skipped = self.run_script("verify.sh", "--", "android/core/src/main/kotlin/A.kt", env={"PATH": path})
        self.assertIn("skip  ktlint: brew install ktlint, or setup-linux.sh", skipped.stdout)
        self.assertIn("skip  gradlew :core:test: needs android/gradlew and a JDK 17 (setup-linux.sh)", skipped.stdout)

    @unittest.skipIf(WINDOWS, "the fakes are sh scripts")
    def test_setup_linux_hands_its_tools_on_to_the_next_steps(self):
        self.android_config(extra_shot=False)
        git(self.root, "init", "-q")
        home = self.root / "home"
        # An earlier run's SDK, which answers only the version checks.
        for tool, body in ((home / ".dotnet" / "dotnet",
                            'case "$1" in --version) echo 11.0.101 ;; --list-sdks) echo "11.0.101 [/x]" ;; esac\n'),
                           (home / ".local" / "bin" / "ktlint", "")):
            tool.parent.mkdir(parents=True)
            tool.write_text("#!/bin/sh\n" + body, "utf8")
            tool.chmod(0o755)
        # Everything already there: no download, no apt-get.
        self.fake("dotnet", 'echo "11.0.100 [/x]"\n')
        self.fake("java", 'echo \'openjdk version "17.0.1"\' >&2\n')
        self.fake("curl", "exit 1\n")
        self.fake("node", "echo v24.0.0\n")
        files = {name: self.root / name.lower() for name in ("GITHUB_ENV", "GITHUB_PATH")}
        # $PATH without the folders that hold a real ktlint (Homebrew's, on the maintainer's Mac).
        without = [f for f in os.environ["PATH"].split(os.pathsep) if not (Path(f) / "ktlint").exists()]
        path = os.pathsep.join([str(self.bin), str(Path(sys.executable).parent), *without])
        # A GitHub runner's own JDK 17 would answer instead of the fake java (test_setup_linux_hands_on_a_github_runners_jdk_17).
        done = self.run_script("setup-linux.sh", env={"HOME": str(home), "PATH": path, "JAVA_HOME_17_X64": "",
                                                      **{name: str(file) for name, file in files.items()}})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("Installing", done.stdout)
        # ~/.dotnet comes first on $PATH now: its dotnet answers.
        self.assertRegex(done.stdout, r"Linux setup done: 11\.0\.101, node v24\.0\.0, java 17\.0\.1")
        self.assertEqual(files["GITHUB_ENV"].read_text("utf8"),
                         f"DOTNET_ROOT={home}/.dotnet\nDOTNET_CLI_TELEMETRY_OPTOUT=1\n")
        self.assertEqual(files["GITHUB_PATH"].read_text("utf8"), f"{home}/.dotnet\n{home}/.local/bin\n")

    @unittest.skipIf(WINDOWS, "the fakes are sh scripts")
    def test_setup_linux_hands_on_a_github_runners_jdk_17(self):
        self.android_config(extra_shot=False)
        git(self.root, "init", "-q")
        # The runner's default java is newer; its JDK 17 sits at $JAVA_HOME_17_X64.
        self.fake("java", 'echo \'openjdk version "25.0.1"\' >&2\n')
        self.fake("apt-get", f'echo "apt-get $*" >> "{self.log}"\n')
        self.fake("ktlint", "exit 0\n")
        jdk = self.root / "jdk17"
        (jdk / "bin").mkdir(parents=True)
        (jdk / "bin" / "java").write_text("#!/bin/sh\necho 'openjdk version \"17.0.9\"' >&2\n", "utf8")
        (jdk / "bin" / "java").chmod(0o755)
        files = {name: self.root / name.lower() for name in ("GITHUB_ENV", "GITHUB_PATH")}
        path = os.pathsep.join([str(self.bin), str(Path(sys.executable).parent), *os.environ["PATH"].split(os.pathsep)])
        done = self.run_script("setup-linux.sh", env={"HOME": str(self.root / "home"), "PATH": path,
                                                      "JAVA_HOME_17_X64": str(jdk),
                                                      **{name: str(file) for name, file in files.items()}})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("Installing OpenJDK", done.stdout)
        self.assertFalse(self.log.exists() and "apt-get" in self.log.read_text(), "no apt-get")
        self.assertIn(f"JAVA_HOME={jdk}\n", files["GITHUB_ENV"].read_text("utf8"))
        self.assertIn(f"{jdk}/bin\n", files["GITHUB_PATH"].read_text("utf8"))
        self.assertIn("java 17.0.9", done.stdout)

    def test_verify_runs_what_the_paths_need(self):
        result = self.run_script("verify.sh", "--fast", "--", "conformance/phrases.json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            [line.split(None, 1)[1] for line in result.stdout.splitlines() if line.startswith("ok")],
            ["Laching pins agree", "Laching's tools, not copies (companion.py conform)", "phrases.py check", "voice.py check"],
        )
        strings = self.run_script("verify.sh", "--fast", "--", "macos/Fixture/Resources/Localizable.xcstrings")
        self.assertEqual(strings.returncode, 1, "the fixture's German has gaps")
        self.assertIn("FAIL  l10n.py check", strings.stdout)
        self.assertIn("de: app 3", strings.stdout)
        quiet = self.run_script("verify.sh", "--", "notes.md")
        self.assertEqual(quiet.returncode, 0, quiet.stdout)
        self.assertEqual(results(quiet),
                         ["ok    Laching pins agree", "ok    Laching's tools, not copies (companion.py conform)"])
        # Documentation beside the vectors leaves the app checks alone; the store listing's text is checked.
        docs = self.run_script("verify.sh", "--fast", "--", "conformance/README.md", "store-listing/en.md")
        self.assertEqual(docs.returncode, 0, docs.stdout + docs.stderr)
        self.assertEqual([line.split(None, 1)[1] for line in docs.stdout.splitlines() if line.startswith("ok")],
                         ["Laching pins agree", "Laching's tools, not copies (companion.py conform)",
                          "store listing (store/check.py)"])

    def test_verify_tests_the_core_package_on_vector_and_pin_changes(self):
        self.fake("swift", f'echo "swift $*" >> "{self.log}"\n')
        for path in ("macos/FixtureCore/Sources/FixtureCore/A.swift", "conformance/phrases.json", "laching"):
            if self.log.exists():
                self.log.unlink()
            result = self.run_script("verify.sh", "--", path)
            self.assertIn("ok    swift test (macos/FixtureCore)", result.stdout, path + result.stderr)
            self.assertIn("swift test --package-path macos/FixtureCore", self.log.read_text())
        self.assertNotIn("swift test", self.run_script("verify.sh", "--", "conformance/README.md").stdout)

    def test_verify_runs_the_apps_own_checks(self):
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        data["verify"] = {"checks": [
            {"name": "notes are short", "paths": "^notes/", "run": "test $(wc -l < notes/a.md) -lt 3", "docs": True},
            {"name": "the slow one", "paths": "^notes/", "run": "echo ran > slow.txt", "slow": True},
        ]}
        config.write_text(json.dumps(data), "utf8")
        (self.root / "notes").mkdir()
        (self.root / "notes" / "a.md").write_text("one\n", "utf8")
        fast = self.run_script("verify.sh", "--fast", "--", "notes/a.md")
        self.assertEqual(fast.returncode, 0, fast.stdout + fast.stderr)
        self.assertIn("ok    notes are short", fast.stdout)
        self.assertNotIn("the slow one", fast.stdout)
        other = self.run_script("verify.sh", "--fast", "--", "elsewhere.md")
        self.assertNotIn("notes are short", other.stdout, "only when its paths change")
        (self.root / "notes" / "a.md").write_text("1\n2\n3\n", "utf8")
        slow = self.run_script("verify.sh", "--", "notes/a.md")
        self.assertEqual(slow.returncode, 1)
        self.assertIn("FAIL  notes are short", slow.stdout)
        self.assertNotIn("the slow one", slow.stdout, "documentation counts only for a check marked docs")
        self.assertIn("ok    the slow one", self.run_script("verify.sh", "--", "notes/a.json").stdout)
        self.assertEqual((self.root / "slow.txt").read_text().strip(), "ran", "run from the app's root")

    def test_verify_checks_the_translations_style_with_style_guides(self):
        def ran(result):
            return [line for line in results(result) if "l10n-style" in line]
        listing = self.run_script("verify.sh", "--fast", "--", "store-listing/de.md")
        self.assertEqual(ran(listing), [], "no l10n.styleDir: nothing to check the text against")
        self.assertEqual(ran(self.run_script("verify.sh", "--all", "--fast")), [], "nor with --all")
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        data["l10n"]["styleDir"] = "macos/scripts/l10n-style"
        config.write_text(json.dumps(data), "utf8")
        guides = self.root / "macos" / "scripts" / "l10n-style"
        guides.mkdir()
        (guides / "it.md").write_text("# Italian\n\nSay tu.\n", "utf8")
        # A guide and the listing are Markdown, which the other app checks leave alone: here they are what is checked.
        guide = self.run_script("verify.sh", "--fast", "--", "macos/scripts/l10n-style/it.md")
        self.assertEqual(guide.returncode, 1, guide.stdout + guide.stderr)
        self.assertEqual(ran(guide)[:2], ["ok    l10n-style.py --self-test", "FAIL  l10n-style.py"])
        self.assertIn("de: no style guide (macos/scripts/l10n-style/de.md)", guide.stdout)
        (guides / "de.md").write_text("# German\n\nSay du.\n", "utf8")
        for path in ("store-listing/de.md", "macos/scripts/l10n-style/rules.json", "companion.json"):
            result = self.run_script("verify.sh", "--fast", "--", path)
            self.assertEqual(ran(result), ["ok    l10n-style.py --self-test", "ok    l10n-style.py"], path + result.stderr)
        self.assertEqual(ran(self.run_script("verify.sh", "--fast", "--", "macos/Fixture/A.swift", "notes.md")), [])
        listing = self.root / "store-listing" / "de.md"
        listing.write_text(listing.read_text("utf8").replace("Nichts verlässt deinen Mac.", "Nichts verlässt Ihren Mac."), "utf8")
        formal = self.run_script("verify.sh", "--fast", "--", "store-listing/de.md")
        self.assertEqual(formal.returncode, 1)
        self.assertIn("FAIL  l10n-style.py", formal.stdout)
        self.assertIn("formal-address: “Ihren” in “Nichts verlässt Ihren Mac.”", formal.stdout)

    def test_verify_all_skips_what_the_app_lacks(self):
        for tool in ("xcrun", "xcodegen", "dotnet"):
            self.fake(tool, "exit 0\n")
        def store_line(result):
            return [line for line in results(result) if "store listing" in line]
        self.assertEqual(store_line(self.run_script("verify.sh", "--all", "--fast")), ["ok    store listing (store/check.py)"])
        (self.root / "store-listing" / "en.md").unlink()
        self.assertEqual(
            store_line(self.run_script("verify.sh", "--all", "--fast")), ["skip  store listing: no store-listing/en.md yet"]
        )
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        del data["store"]
        config.write_text(json.dumps(data), "utf8")
        result = self.run_script("verify.sh", "--all", "--fast")
        self.assertIn("ok    Laching pins agree", result.stdout, result.stderr)
        self.assertEqual(store_line(result), [], "no store section: --all has no store check to run")

    def test_verify_checks_the_generators_outputs(self):
        from test_character import write_skin

        def ran(result):
            return [line for line in results(result) if "--check" in line]
        recipes = self.run_script("verify.sh", "--fast", "--", "macos/scripts/sounds.py")
        self.assertEqual(ran(recipes), ["FAIL  synth.py --check"], "the fixture's sounds aren't written yet")
        self.assertEqual(self.run_script("synth.py").returncode, 0)
        wav = "macos/Fixture/Resources/Sounds/blip.wav"
        self.assertEqual(ran(self.run_script("verify.sh", "--fast", "--", wav)), ["ok    synth.py --check"])
        (self.root / wav).write_bytes(b"RIFF")
        self.assertEqual(ran(self.run_script("verify.sh", "--fast", "--", wav)), ["FAIL  synth.py --check"])
        self.assertEqual(ran(self.run_script("verify.sh", "--fast", "--", "laching")), ["FAIL  synth.py --check"],
                         "a pin bump can change the generator")

        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        data["characters"] = {"design": "design/characters", "swiftOut": "macos/FixtureCore/Sources/FixtureCore/Art"}
        config.write_text(json.dumps(data), "utf8")
        write_skin(self.root / "design" / "characters", "tiny")
        self.assertEqual(self.run_script("character.py").returncode, 0)
        rig = "design/characters/tiny/tiny.rig.json"
        self.assertEqual(ran(self.run_script("verify.sh", "--fast", "--", rig)), ["ok    character.py --check"])
        art = "macos/FixtureCore/Sources/FixtureCore/Art/TinyArt.swift"
        (self.root / art).write_text("// edited by hand\n", "utf8")
        for path in (art, "conformance/characters/tiny.json", rig):
            self.assertEqual(ran(self.run_script("verify.sh", "--fast", "--", path)), ["FAIL  character.py --check"], path)
        self.assertEqual(ran(self.run_script("verify.sh", "--fast", "--", "notes.md")), [])

    def test_a_checks_progress_lines_are_not_its_result(self):
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        # A check past LACHING_PROGRESS_SECONDS, as a loaded machine makes synth.py --check: 3 s against 1 s gets its
        # progress line even when the loop that prints it falls a second behind.
        data["verify"] = {"checks": [{"name": "slow.py --check", "paths": "^notes/", "run": "sleep 3"}]}
        config.write_text(json.dumps(data), "utf8")
        result = self.run_script("verify.sh", "--fast", "--", "notes/a.json", env={"LACHING_PROGRESS_SECONDS": "1"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"(?m)^\.\.\.   slow\.py --check, running 0 min \d s \(since \d\d:\d\d\)$")
        self.assertEqual([line for line in results(result) if "--check" in line], ["ok    slow.py --check"])

    def test_verify_compares_only_the_files_an_export_writes(self):
        def ran():
            return [line for line in results(self.run_script("verify.sh", "--fast", "--", "companion.json"))
                    if "match the catalog" in line]
        self.assertEqual(self.run_script("l10n.py", "export-windows").returncode, 0)
        strings = self.root / "windows" / "Fixture.App" / "Strings"
        (strings / "Theme.xaml").write_text("<ResourceDictionary />\n", "utf8")
        self.assertEqual(ran(), ["ok    .resw files match the catalog"], "the app's own files can sit beside them")
        stale = strings / "fr" / "Resources.resw"
        stale.parent.mkdir()
        stale.write_text((strings / "de" / "Resources.resw").read_text("utf8"), "utf8")
        self.assertEqual(ran(), ["FAIL  .resw files match the catalog"], "a language the catalog dropped")
        stale.unlink()
        resw = strings / "de" / "Resources.resw"
        resw.write_text(resw.read_text("utf8").replace("</root>", "<!-- by hand --></root>"), "utf8")
        self.assertEqual(ran(), ["FAIL  .resw files match the catalog"], "an edited file")

    def commit_app(self) -> None:
        """The fixture app as a repository, with laching/ a checkout of its own on the pinned tag."""
        laching = self.root / "laching"
        laching.mkdir()
        git(laching, "init", "-q")
        git(laching, "commit", "-q", "--allow-empty", "-m", "release")
        git(laching, "tag", "v0.5.0")
        git(self.root, "init", "-q")
        (self.root / ".gitignore").write_text("laching/\nfake-bin/\ncalls.log\n", "utf8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "app")

    @unittest.skipUnless(WINDOWS, "Windows builds the WinUI app itself; elsewhere it's the VM's")
    def test_verify_builds_the_winui_app_itself_on_windows(self):
        self.commit_app()
        self.fake("dotnet", f'echo "$PWD: $*" >> "{self.log}"\n')
        result = self.run_script("verify.sh", "--", "windows/Fixture.App/Views/HomeView.xaml")
        self.assertIn("ok    WinUI app builds (Fixture.App)", result.stdout, result.stderr)
        # From windows/, where its global.json picks the SDK.
        self.assertRegex(self.log.read_text(), r"/windows: build Fixture\.App/Fixture\.App\.csproj -p:Platform=")

    @unittest.skipIf(WINDOWS, "on Windows verify.sh builds the WinUI app itself and never asks for the Mac's VM")
    def test_verify_builds_the_winui_app_in_the_vm_when_there_is_one(self):
        self.commit_app()
        self.fake("dotnet", "exit 0\n")
        app = "windows/Fixture.App/Views/HomeView.xaml"
        self.fake("prlctl", 'echo "Failed to get VM config: The virtual machine could not be found."; exit 255\n')
        result = self.run_script("verify.sh", "--", app, env={"HOME": str(self.root)})
        self.assertIn("skip  WinUI app: builds on Windows or in the Parallels VM (Parallels has no VM named "
                      "'Windows 11'", result.stdout, result.stderr)
        # With a VM, vm.sh builds it (this fake one runs nothing, so the copy into it fails).
        self.fake("prlctl", f'''printf '%s\\n' "$*" >> "{self.log}"
case "$1" in status) echo "VM $2 exist running" ;; exec) [ "$3" = --current-user ] && [ "$4" = cmd ] || exit 1 ;; esac
''')
        result = self.run_script("verify.sh", "--", app, env={"HOME": str(self.root)})
        self.assertIn("FAIL  WinUI app builds in the VM (Fixture.App)\n", result.stdout, result.stderr)
        self.assertIn("the copy into the VM failed", result.stdout)
        self.assertIn("powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File \\\\Mac\\AllFiles",
                      self.log.read_text())
        # The run wrote itself into the VM's lock: one platform, the VM's own, unless both are asked for.
        lock = self.root / "Library" / "Caches" / "laching-vm" / "Windows-11.lock"
        def asked():
            return json.loads(lock.read_text("utf8").split("\n")[0])["command"]
        self.assertEqual(asked(), "vm.sh build")
        result = self.run_script("verify.sh", "--both-platforms", "--", app, env={"HOME": str(self.root)})
        self.assertIn("FAIL  WinUI app builds in the VM (Fixture.App, x64 + ARM64)\n", result.stdout, result.stderr)
        self.assertEqual(asked(), "vm.sh build x64 ARM64")
        # A VM another run holds isn't waited for: the summary says the build was skipped, and why.
        import fcntl
        self.log.unlink()
        with lock.open("r+", encoding="utf8") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            held.write(json.dumps({"checkout": "/work/other", "command": "vm.sh smoke", "pid": 7, "since": "10:00:00"}))
            held.truncate()
            held.flush()
            result = self.run_script("verify.sh", "--", app, env={"HOME": str(self.root)})
        self.assertIn("skip  WinUI app build skipped: the VM is busy (vm.sh smoke from /work/other (pid 7, since "
                      "10:00:00)); run this again when it's free", result.stdout, result.stderr)
        self.assertNotIn("FAIL", result.stdout)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("exec", self.log.read_text(), "nothing ran in the VM")
        # --no-vm (or LACHING_NO_VM) leaves the VM to the session that holds it.
        self.log.unlink()
        for args, env in ((["--no-vm"], {}), ([], {"LACHING_NO_VM": "1"})):
            result = self.run_script("verify.sh", *args, "--", app, env={"HOME": str(self.root), **env})
            self.assertIn("skip  WinUI app: builds on Windows or in the Parallels VM (left alone: "
                          f"{'--no-vm' if args else 'LACHING_NO_VM=1'})", result.stdout, result.stderr)
            self.assertFalse(self.log.exists(), "the VM isn't asked")

    @unittest.skipIf(WINDOWS, "the fakes are sh scripts")
    def test_verify_runs_the_xcode_tests_of_the_platform_a_path_belongs_to(self):
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        data["mac"]["format"] = ["Fixture", "macOS", "iOS", "Shared"]
        config.write_text(json.dumps(data), "utf8")
        self.commit_app()
        self.fake("uname", "echo Darwin\n")
        self.fake("xcodegen", "exit 0\n")
        # With MEET, each test run waits for the other platform's to have started: they pass only side by side.
        self.fake("xcodebuild", f'''echo "xcodebuild $*" >> "{self.log}"
[ -n "${{MEET:-}}" ] || exit 0
case "$*" in *FixtureiOS*) mine=ios other=mac ;; *) mine=mac other=ios ;; esac
touch "{self.root}/$mine.started"
n=0
while [ ! -f "{self.root}/$other.started" ]; do
  n=$((n + 1)); [ $n -lt 100 ] || {{ echo "the $mine tests ran alone"; exit 1; }}
  sleep 0.1
done
''')
        self.fake("xcrun", f'''echo "xcrun $*" >> "{self.log}"
case "$*" in
  "simctl list runtimes -j") echo '{{"runtimes": [{{"identifier": "runtime", "version": "26.0"}}]}}' ;;
  "simctl list devices -j")
    echo '{{"devices": {{"runtime": [{{"name": "iPhone 17", "udid": "PHONE", "deviceTypeIdentifier": "phone"}}]}}}}' ;;
  simctl\\ create\\ *) echo OWN ;;
esac
''')
        mac, ios = "ok    xcodebuild test", "ok    xcodebuild test (iOS)"

        def ran(*args, **env):
            """The Xcode test lines of a run over `args`, and what it called."""
            if self.log.exists():
                self.log.unlink()
            result = self.run_script("verify.sh", *args, env={"LACHING_VERIFY_SERIAL": "", **env})
            self.assertNotIn("FAIL  xcodebuild", result.stdout, result.stderr)
            calls = self.log.read_text("utf8") if self.log.exists() else ""
            return [line for line in results(result) if "xcodebuild test" in line], calls

        # Without an iOS scheme there is one test run, whatever the folder.
        lines, calls = ran("--", "macos/iOS/Today.swift")
        self.assertEqual(lines, [mac])
        self.assertNotIn("simctl", calls)

        data["mac"]["iosScheme"] = "FixtureiOS"
        config.write_text(json.dumps(data), "utf8")
        for paths in (["macos/macOS/MenuBar.swift"], ["macos/macOS/MenuBar.swift", "notes.md", "windows/Fixture.Core/A.cs"]):
            lines, calls = ran("--", *paths)
            self.assertEqual(lines, [mac], paths)
            self.assertRegex(calls, r"xcodebuild -project Fixture\.xcodeproj -scheme Fixture -destination platform=macOS ")
            self.assertNotIn("simctl", calls, "a Mac-only file touches no simulator")
            self.assertNotIn("FixtureiOS", calls)

        lines, calls = ran("--", "macos/iOS/Today.swift")
        self.assertEqual(lines, [ios])
        self.assertIn("xcrun simctl create fixture verify phone runtime\n", calls, "a simulator of its own")
        self.assertRegex(calls, r"xcodebuild -project Fixture\.xcodeproj -scheme FixtureiOS -destination "
                                r"platform=iOS Simulator,id=OWN -derivedDataPath \S+/macos/build/dd-ios\.noindex ")
        self.assertNotIn("-scheme Fixture ", calls, "nor the Mac's tests")
        self.assertNotIn("simctl shutdown", calls, "the simulator stays booted for the next run")
        lines, calls = ran("--shutdown-simulator", "--", "macos/iOS/Today.swift")
        self.assertEqual(lines, [ios])
        self.assertEqual(calls.count("xcrun simctl shutdown OWN\n"), 2, "before the run and after it")

        # Shared sources, the project's spec, or files of both platforms: both, side by side.
        for paths in (["macos/Shared/Model.swift"], ["macos/project.yml"],
                      ["macos/macOS/MenuBar.swift", "macos/iOS/Today.swift"]):
            for name in ("mac.started", "ios.started"):
                (self.root / name).unlink(missing_ok=True)
            lines, calls = ran("--", *paths, MEET="1")
            self.assertEqual(lines, [mac, ios], paths)
        # --serial runs them one after the other, in the order they are printed.
        lines, calls = ran("--serial", "--", "macos/Shared/Model.swift")
        self.assertEqual(lines, [mac, ios])
        self.assertEqual(re.findall(r"^xcodebuild .*-scheme (\S+)", calls, re.M), ["Fixture", "FixtureiOS"])

    @unittest.skipIf(WINDOWS, "the fake dotnet is an sh script")
    def test_verify_runs_dotnet_in_the_windows_folder_so_its_global_json_picks_the_sdk(self):
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        data["windows"]["coreTests"] = "Fixture.Core.Tests"
        config.write_text(json.dumps(data), "utf8")
        source = self.root / "windows/Fixture.Core/Sub/A.cs"
        source.parent.mkdir()
        source.write_text("class A { }\n", "utf8")
        # The host with SDK 11.0.402 installed, and Git Bash's uname: the WinUI app builds here, not in the VM.
        self.fake("dotnet", DOTNET_HOST)
        self.fake("uname", "echo MINGW64_NT-10.0-26100\n")
        env = {"LOG": str(self.log), "FAKE_SDK": "11.0.402", "PROCESSOR_ARCHITECTURE": "AMD64"}
        checks = ("dotnet format whitespace", "dotnet test (Fixture.Core.Tests)", "dotnet test (Fixture.App.Tests)",
                  "WinUI app builds (Fixture.App)")

        def verify(*args: str):
            if self.log.exists():
                self.log.unlink()
            return self.run_script("verify.sh", *(args or ("--", str(source.relative_to(self.root)),
                                                            "windows/Fixture.App/Views/HomeView.xaml")), env=env)

        windows = self.root / "windows"
        result = verify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for check in checks:
            self.assertIn(f"ok    {check}\n", result.stdout)
        # From windows/, the paths relative to it: the format's workspace is the folder, its --include the file in it.
        self.assertEqual(sorted(self.log.read_text("utf8").splitlines()), sorted([
            f"{windows}: dotnet format whitespace . --folder --verify-no-changes --include Fixture.Core/Sub/A.cs",
            f"{windows}: dotnet test Fixture.Core.Tests/Fixture.Core.Tests.csproj -v q --nologo",
            f"{windows}: dotnet test Fixture.App.Tests/Fixture.App.Tests.csproj -v q --nologo",
            f"{windows}: dotnet build Fixture.App/Fixture.App.csproj -p:Platform=x64 -v q --nologo",
        ]))
        # windows/global.json pins an SDK that isn't installed: every check fails, as in CI, rather than passing on the
        # SDK the root picks.
        pin = windows / "global.json"
        pin.write_text('{"sdk": {"version": "11.0.999", "rollForward": "disable"}}\n', "utf8")
        result = verify()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for check in checks:
            self.assertIn(f"FAIL  {check}\n", result.stdout)
        self.assertIn("A compatible .NET SDK was not found", result.stdout)
        # The SDK it pins is installed.
        pin.write_text('{"sdk": {"version": "11.0.402", "rollForward": "disable"}}\n', "utf8")
        result = verify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for check in checks:
            self.assertIn(f"ok    {check}\n", result.stdout)
        # Every C# file: the folder.
        result = verify("--all", "--fast")
        self.assertIn("ok    dotnet format whitespace\n", result.stdout, result.stdout + result.stderr)
        self.assertIn(f"{windows}: dotnet format whitespace . --folder --verify-no-changes",
                      self.log.read_text("utf8").splitlines())

    @unittest.skipIf(WINDOWS, "the fake dotnet is an sh script")
    def test_verify_names_a_windows_dir_that_is_no_folder(self):
        config = self.root / "companion.json"
        data = json.loads(config.read_text("utf8"))
        data["windows"]["dir"] = "win"
        config.write_text(json.dumps(data), "utf8")
        self.fake("dotnet", DOTNET_HOST)
        self.fake("uname", "echo Linux\n")
        result = self.run_script("verify.sh", "--all", "--fast", env={"LOG": str(self.log)})
        self.assertIn("FAIL  dotnet format whitespace\n", result.stdout, result.stdout + result.stderr)
        self.assertIn("windows.dir (win) isn't a folder: check companion.json", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        self.assertFalse(self.log.exists(), "no dotnet ran")

    def test_verify_reads_the_submodules_under_a_git_hook(self):
        self.commit_app()
        # What git exports to a pre-commit hook in a linked worktree: absolute paths into the app's repository.
        hook = {"GIT_DIR": str(self.root / ".git"), "GIT_INDEX_FILE": str(self.root / ".git" / "index")}
        result = self.run_script("verify.sh", "--fast", "--", "notes.md", env=hook)
        self.assertEqual(results(result),
                         ["ok    Laching pins agree", "ok    Laching's tools, not copies (companion.py conform)"],
                         result.stdout + result.stderr)

    @unittest.skipUnless(sys.platform == "darwin", "verify.sh runs xcodegen on macOS only")
    def test_verify_names_a_group_named_after_the_checkout(self):
        project = self.root / "macos" / "Fixture.xcodeproj" / "project.pbxproj"
        project.parent.mkdir()
        project.write_text("// generated\n", "utf8")
        self.commit_app()
        # XcodeGen's group for a source outside mac.dir, named after the folder the app is checked out in ("app").
        self.fake("xcodegen", "printf '\\t\\tname = app;\\n' >> Fixture.xcodeproj/project.pbxproj\n")
        self.fake("xcrun", "exit 0\n")
        spec = self.root / "macos" / "project.yml"
        spec.write_text(spec.read_text("utf8") + "\n", "utf8")
        git(self.root, "add", "macos/project.yml")
        # The pre-commit hook generates from the index, in a copy named as the checkout.
        (self.root / "macos" / "Untracked.swift").write_text("// another session's\n", "utf8")
        result = self.run_script("verify.sh", "--fast", "--staged")
        self.assertIn("FAIL  xcodegen (project.pbxproj in sync)", result.stdout, result.stderr)
        self.assertIn("stale: macos/Fixture.xcodeproj/project.pbxproj", result.stdout)
        self.assertIn("named after this checkout's folder (app)", result.stdout)
        self.assertEqual(project.read_text("utf8"), "// generated\n", "the checkout's project is left alone")
        result = self.run_script("verify.sh", "--fast", "--", "macos/project.yml")
        self.assertIn("ok    xcodegen (project.pbxproj in sync)", result.stdout, result.stderr)
        self.assertIn("name = app;", project.read_text("utf8"), "regenerated in place")

    @unittest.skipUnless(sys.platform == "darwin", "ditto and lsregister are macOS tools")
    def test_install_dev_copies_only_the_configured_debug_build(self):
        built = self.root / "products"
        info = built / "Fixture.app" / "Contents" / "Info.plist"
        info.parent.mkdir(parents=True)
        info.write_bytes(plistlib.dumps({"CFBundleIdentifier": "app.fixture.dev"}, fmt=plistlib.FMT_BINARY))
        home = self.root / "home"
        installed = home / "Applications" / "Fixture Dev.app" / "Contents" / "Info.plist"
        env = {"CONFIGURATION": "Debug", "BUILT_PRODUCTS_DIR": str(built), "FULL_PRODUCT_NAME": "Fixture.app",
               "PROJECT_DIR": str(self.root / "macos"), "HOME": str(home), "CI": "", "PRODUCT_BUNDLE_IDENTIFIER": "app.fixture.dev"}
        result = self.run_script("install-dev.sh", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        original = info.read_bytes()
        self.assertEqual(installed.read_bytes(), original)
        for overrides in ({"CONFIGURATION": "Release"}, {"CI": "1"}):
            with self.subTest(overrides=overrides):
                result = self.run_script("install-dev.sh", env={**env, **overrides, "HOME": str(self.root / "h2")})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse((self.root / "h2").exists())

        # A custom product can disagree with the scheme's build settings. Check the finished bundle.
        for content in (plistlib.dumps({"CFBundleIdentifier": "app.fixture.qa"}), plistlib.dumps({}), b"malformed", None):
            with self.subTest(plist=content):
                if content is None:
                    info.unlink()
                else:
                    info.write_bytes(content)
                result = self.run_script("install-dev.sh", env=env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(installed.read_bytes(), original)


@unittest.skipIf(WINDOWS, "the fake dotnet is an sh script")
class LachingVerifyTests(unittest.TestCase):
    """Laching's own scripts/verify.sh, in a repository with only it and verify-lib.sh, and a C# file changed in web/."""

    def test_web_dotnet_runs_in_web_so_its_global_json_picks_the_sdk(self):
        temp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, temp)
        repo, fakes, log = temp / "repo", temp / "bin", temp / "calls.log"
        for path in ("scripts/verify.sh", "tools/verify-lib.sh"):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(TOOLS.parent / path, repo / path)
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "repo")
        web = repo / "web"
        (web / "src").mkdir(parents=True)
        (web / "src" / "A.cs").write_text("class A { }\n", "utf8")
        fakes.mkdir()
        (fakes / "dotnet").write_text("#!/bin/sh\n" + DOTNET_HOST, "utf8")
        (fakes / "dotnet").chmod(0o755)
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(PATH=os.pathsep.join([str(fakes), env["PATH"]]), LOG=str(log), FAKE_SDK="11.0.402")

        def verify():
            if log.exists():
                log.unlink()
            return subprocess.run(["bash", "scripts/verify.sh"], cwd=repo, env=env, capture_output=True, encoding="utf8")

        # The version strings it always compares aren't here, so the run fails on those; the web checks are what count.
        result = verify()
        for check in ("dotnet format whitespace (web)", "dotnet format (web)"):
            self.assertIn(f"ok    {check}\n", result.stdout, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"ok    dotnet build \+ test \(web(, without Jobs)?\)\n")
        calls = log.read_text("utf8").splitlines()
        self.assertIn(f"{web}: dotnet format whitespace . --folder --verify-no-changes", calls)
        self.assertIn(f"{web}: dotnet format Laching.Web.sln --verify-no-changes", calls)
        self.assertTrue([call for call in calls if call.startswith(f"{web}: dotnet test Laching.Web.sln -v q --nologo")],
                        calls)
        # web/global.json pins an SDK that isn't installed: refused, as in CI.
        (web / "global.json").write_text('{"sdk": {"version": "11.0.999", "rollForward": "disable"}}\n', "utf8")
        result = verify()
        for check in ("dotnet format whitespace (web)", "dotnet format (web)"):
            self.assertIn(f"FAIL  {check}\n", result.stdout, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"FAIL  dotnet build \+ test \(web(, without Jobs)?\)\n")

    def test_serial_stays_in_verify_and_out_of_the_checks_environment(self):
        """--serial is read by verify-lib.sh in verify.sh's own shell, so the checks' processes (the tools tests, and
        the scripts those run) don't see LACHING_VERIFY_SERIAL unless the caller set it. Each fake dotnet call logs it."""
        temp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, temp)
        repo, fakes, log = temp / "repo", temp / "bin", temp / "calls.log"
        for path in ("scripts/verify.sh", "tools/verify-lib.sh"):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(TOOLS.parent / path, repo / path)
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "repo")
        (repo / "dotnet").mkdir()
        (repo / "dotnet" / "A.cs").write_text("class A { }\n", "utf8")
        fakes.mkdir()
        (fakes / "dotnet").write_text('#!/bin/sh\necho "${LACHING_VERIFY_SERIAL-unset}" >>"$LOG"\n', "utf8")
        (fakes / "dotnet").chmod(0o755)
        env = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "LACHING_VERIFY_"))}
        env.update(PATH=os.pathsep.join([str(fakes), env["PATH"]]), LOG=str(log))

        def seen(*args, **extra):
            if log.exists():
                log.unlink()
            result = subprocess.run(["bash", "scripts/verify.sh", *args], cwd=repo, env={**env, **extra},
                                    capture_output=True, encoding="utf8")
            self.assertIn("dotnet build + test (Core, Companion, Companion.Shell, Testing)", result.stdout,
                          result.stdout + result.stderr)
            return set(log.read_text("utf8").splitlines())

        self.assertEqual(seen("--serial"), {"unset"})
        self.assertEqual(seen(), {"unset"})
        self.assertEqual(seen(LACHING_VERIFY_SERIAL="1"), {"1"})

    @unittest.skipIf(WINDOWS, "verify-lib.sh runs the queued checks one after another under Git Bash")
    def test_landing_does_not_hold_back_swift_test_behind_the_vectors_check(self):
        """@laching/landing doesn't read conformance/, so it runs after the vectors check, beside swift test, rather
        than beside the vectors check: swift test starts once the vectors check ends, however long the kit takes (in a
        fresh worktree its npm ci). Every fake appends to one log; the kit's takes two seconds."""
        temp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, temp)
        repo, fakes, log = temp / "repo", temp / "bin", temp / "calls.log"
        # The version sources too, so the run passes on them and its status is the checks'.
        for path in ("scripts/verify.sh", "tools/verify-lib.sh", "Sources/LachingCore/Laching.swift",
                     "kotlin/gradle.properties", "README.md", "site/index.html", "dotnet/Directory.Build.props",
                     "web/Directory.Build.props"):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(TOOLS.parent / path, repo / path)

        def script(path: Path, body: str) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#!/bin/sh\n" + body, "utf8")
            path.chmod(0o755)

        # The repository's own scripts the checks run, committed so they aren't changes themselves.
        script(repo / "scripts" / "conformance.sh", 'echo "vectors start" >>"$LOG"\necho "vectors end" >>"$LOG"\n')
        script(repo / "scripts" / "fixture-art.sh", "exit 0\n")
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "repo")
        for path in ("Sources/LachingCore/A.swift", "tools/landing/src/a.ts"):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text("\n", "utf8")
        # A Mac, so the vectors are checked; npm for the kit (no node_modules: its npm ci), whose tsc is the slow step.
        script(fakes / "uname", "echo Darwin\n")
        script(fakes / "xcrun", "exit 0\n")
        script(fakes / "swift", 'echo "swift $*" >>"$LOG"\n')
        script(fakes / "python3", "exit 0\n")
        script(fakes / "npm", "exit 0\n")
        script(fakes / "npx", 'case "$1" in tsc) echo "landing start" >>"$LOG"; sleep 2; echo "landing end" >>"$LOG" ;; esac\n')
        env = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "LACHING_VERIFY_"))}
        env.update(PATH=os.pathsep.join([str(fakes), env["PATH"]]), LOG=str(log))

        result = subprocess.run(["bash", "scripts/verify.sh"], cwd=repo, env=env, capture_output=True, encoding="utf8")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("ok    @laching/landing (types, lint, tests)\n", result.stdout)
        calls = log.read_text("utf8").splitlines()
        for call in ("vectors end", "swift test", "landing end"):
            self.assertEqual(calls.count(call), 1, calls)
        self.assertGreater(calls.index("swift test"), calls.index("vectors end"), calls)
        self.assertLess(calls.index("swift test"), calls.index("landing end"), f"swift test waited for the kit: {calls}")

    @unittest.skipIf(WINDOWS, "verify-lib.sh runs the queued checks one after another under Git Bash")
    def test_the_slow_checks_run_side_by_side_and_a_failure_still_fails_the_run(self):
        """dotnet/'s tests and web/'s run at once: each fake `dotnet test` waits for the other to start. A failure
        fails the run with the end of its log, and the other check is still reported."""
        temp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, temp)
        repo, fakes, meet = temp / "repo", temp / "bin", temp / "meet"
        # The version sources too, so the run passes on them and its status is the checks'.
        for path in ("scripts/verify.sh", "tools/verify-lib.sh", "Sources/LachingCore/Laching.swift",
                     "kotlin/gradle.properties", "README.md", "site/index.html", "dotnet/Directory.Build.props",
                     "web/Directory.Build.props"):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(TOOLS.parent / path, repo / path)
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "repo")
        (repo / "dotnet" / "A.cs").write_text("class A { }\n", "utf8")
        (repo / "web" / "src").mkdir(parents=True)
        (repo / "web" / "src" / "A.cs").write_text("class A { }\n", "utf8")
        fakes.mkdir()
        (fakes / "dotnet").write_text(r"""#!/bin/sh
case " $* " in *" test "*) ;; *) exit 0 ;; esac
mkdir -p "$MEET" && : >"$MEET/${PWD##*/}"
tries=0
while [ ! -f "$MEET/repo" ] || [ ! -f "$MEET/web" ]; do
  tries=$((tries + 1))
  [ "$tries" -le "$MEET_TRIES" ] || { echo "dotnet test in ${PWD##*/} ran alone"; exit 1; }
  sleep 0.1
done
if [ "${PWD##*/}" = web ] && [ -n "${FAIL_WEB:-}" ]; then
  n=1; while [ "$n" -le 40 ]; do echo "web test line $n"; n=$((n + 1)); done
  exit 1
fi
""", "utf8")
        (fakes / "dotnet").chmod(0o755)
        env = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "LACHING_VERIFY_"))}
        env.update(PATH=os.pathsep.join([str(fakes), env["PATH"]]), MEET=str(meet), MEET_TRIES="300")

        def verify(*args, **extra):
            shutil.rmtree(meet, ignore_errors=True)
            return subprocess.run(["bash", "scripts/verify.sh", *args], cwd=repo, env={**env, **extra},
                                  capture_output=True, encoding="utf8")

        dotnet_tests = "dotnet build + test (Core, Companion, Companion.Shell, Testing)"
        web_tests = re.compile(r"(ok|FAIL) +dotnet build \+ test \(web(, without Jobs)?\)\n")
        result = verify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"ok    {dotnet_tests}\n", result.stdout)
        self.assertEqual(web_tests.search(result.stdout)[1], "ok", result.stdout)

        result = verify(FAIL_WEB="1")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f"ok    {dotnet_tests}\n", result.stdout)
        failure = web_tests.search(result.stdout)
        self.assertEqual(failure[1], "FAIL", result.stdout)
        tail = result.stdout[failure.end():].splitlines()
        self.assertEqual(tail[:30], [f"      web test line {n}" for n in range(11, 41)], result.stdout)
        self.assertIn("1 check(s) failed.", result.stdout)

        # One after another, the first never meets the second.
        result = verify("--serial", MEET_TRIES="5")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"dotnet test in (repo|web) ran alone")

    @unittest.skipIf(WINDOWS, "verify-lib.sh runs the queued checks one after another under Git Bash")
    def test_the_checks_that_read_the_vectors_start_after_the_vectors_check_ends(self):
        """scripts/conformance.sh empties conformance/ and writes it again: swift test, dotnet test, Gradle and the
        fixture art, which read it, start only once the vectors check has ended. Every fake appends to one log; the
        vectors step takes a second, so a reader queued beside it would start before its end."""
        temp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, temp)
        repo, fakes, jdk, log = temp / "repo", temp / "bin", temp / "jdk", temp / "calls.log"
        # The version sources too, so the run passes on them and its status is the checks'.
        for path in ("scripts/verify.sh", "tools/verify-lib.sh", "Sources/LachingCore/Laching.swift",
                     "kotlin/gradle.properties", "README.md", "site/index.html", "dotnet/Directory.Build.props",
                     "web/Directory.Build.props"):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(TOOLS.parent / path, repo / path)

        def script(path: Path, body: str) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#!/bin/sh\n" + body, "utf8")
            path.chmod(0o755)

        # The repository's own scripts the checks run, committed so they aren't changes themselves.
        script(repo / "scripts" / "conformance.sh", 'echo "vectors start" >>"$LOG"\nsleep 1\necho "vectors end" >>"$LOG"\n')
        script(repo / "scripts" / "fixture-art.sh", 'echo "fixture art" >>"$LOG"\n')
        script(repo / "kotlin" / "gradlew", 'echo "gradle $*" >>"$LOG"\n')
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "repo")
        for path in ("Sources/LachingCore/A.swift", "dotnet/A.cs", "kotlin/A.kt", "tools/a.py"):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text("\n", "utf8")
        # A Mac, so the vectors are checked: swift-format and swift test, dotnet, a JDK 17 for Gradle, the tools tests.
        script(fakes / "uname", "echo Darwin\n")
        script(fakes / "xcrun", "exit 0\n")
        script(fakes / "swift", 'echo "swift $*" >>"$LOG"\n')
        script(fakes / "dotnet", 'case " $* " in *" test "*) echo "dotnet test" >>"$LOG" ;; esac\n')
        script(fakes / "python3", "exit 0\n")
        script(jdk / "bin" / "java", """echo 'openjdk version "17.0.1"' >&2\n""")
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("GIT_", "LACHING_VERIFY_")) and key not in ("ANDROID_HOME", "ANDROID_SDK_ROOT")}
        env.update(PATH=os.pathsep.join([str(fakes), env["PATH"]]), LOG=str(log), JAVA_HOME=str(jdk))

        result = subprocess.run(["bash", "scripts/verify.sh"], cwd=repo, env=env, capture_output=True, encoding="utf8")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        calls = log.read_text("utf8").splitlines()
        self.assertEqual(calls.count("vectors end"), 1, calls)
        end = calls.index("vectors end")
        for reader in ("swift test", "dotnet test", "gradle :core:test :testing:test --console=plain", "fixture art"):
            self.assertIn(reader, calls, output)
            self.assertGreater(calls.index(reader), end, f"{reader} started before the vectors check ended: {calls}")

    def test_a_slow_check_runs_for_its_inputs_and_not_for_paths_its_build_never_reads(self):
        """swift test and the vectors don't read .swift-format; the slnf's four test projects don't build Fixture.App or
        the Windows projects (Laching.Core.Tests links two files from Laching.Windows/, which still count); :core and
        :testing don't depend on :android. The lints still run for those paths. Every fake appends to one log."""
        temp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, temp)
        repo, fakes, jdk, log = temp / "repo", temp / "bin", temp / "jdk", temp / "calls.log"
        for path in ("scripts/verify.sh", "tools/verify-lib.sh", "Sources/LachingCore/Laching.swift",
                     "kotlin/gradle.properties", "README.md", "site/index.html", "dotnet/Directory.Build.props",
                     "web/Directory.Build.props"):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(TOOLS.parent / path, repo / path)

        def script(path: Path, body: str) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#!/bin/sh\n" + body, "utf8")
            path.chmod(0o755)

        script(repo / "scripts" / "conformance.sh", 'echo "vectors" >>"$LOG"\n')
        script(repo / "kotlin" / "gradlew", 'echo "gradle $1" >>"$LOG"\n')
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "repo")
        script(fakes / "uname", "echo Darwin\n")
        script(fakes / "xcrun", 'echo "swift-format" >>"$LOG"\n')
        script(fakes / "swift", 'echo "swift test" >>"$LOG"\n')
        script(fakes / "dotnet", 'case " $* " in *" test "*) echo "dotnet test" ;; *) echo "dotnet format" ;; esac >>"$LOG"\n')
        script(jdk / "bin" / "java", """echo 'openjdk version "17.0.1"' >&2\n""")
        env = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "LACHING_VERIFY_"))}
        env.update(PATH=os.pathsep.join([str(fakes), env["PATH"]]), LOG=str(log), JAVA_HOME=str(jdk),
                   ANDROID_HOME=str(temp))

        def ran(*changed: str) -> set:
            log.unlink(missing_ok=True)
            for path in changed:
                (repo / path).parent.mkdir(parents=True, exist_ok=True)
                (repo / path).write_text("\n", "utf8")
            # The run's status isn't asserted: an untracked vector fails the vectors check, as it should.
            subprocess.run(["bash", "scripts/verify.sh"], cwd=repo, env=env, capture_output=True, encoding="utf8")
            for path in changed:
                (repo / path).unlink()
            return set(log.read_text("utf8").splitlines()) if log.exists() else set()

        swift = {"swift-format", "vectors", "swift test"}
        self.assertEqual(ran(".swift-format"), {"swift-format"})
        for path in ("Sources/LachingCore/A.swift", "Tests/LachingCoreTests/A.swift", "Package.swift"):
            self.assertEqual(ran(path), swift, path)
        self.assertEqual(ran("conformance/a.json"), {"vectors", "swift test", "dotnet format", "dotnet test",
                                                     "gradle :core:test"})

        for path in ("dotnet/Fixture.App/A.cs", "dotnet/Laching.Windows.Companion/A.cs",
                     "dotnet/Laching.Windows.Companion.Tests/A.cs", "dotnet/Laching.Windows.Tests/A.cs"):
            self.assertEqual(ran(path), {"dotnet format"}, path)
        for path in ("dotnet/Laching.Windows/Shell/WindowLifetime.cs", "dotnet/Laching.Core/A.cs",
                     "dotnet/Laching.Companion.Shell.Tests/A.cs", "dotnet/Laching.Tests.slnf", "dotnet/.editorconfig",
                     "Tests/LachingCompanionTests/Resources/a.json"):
            self.assertIn("dotnet test", ran(path), path)

        self.assertEqual(ran("kotlin/android/src/A.kt"), {"gradle :android:testDebugUnitTest"})
        for path in ("kotlin/core/src/A.kt", "kotlin/testing/src/A.kt", "kotlin/build.gradle.kts",
                     "kotlin/android/build.gradle.kts"):  # Gradle configures every project, :android's script too
            self.assertEqual(ran(path), {"gradle :core:test", "gradle :android:testDebugUnitTest"}, path)

        # A long list with the match first: a grep that quit at it would kill the one before it (SIGPIPE, pipefail).
        many = [f"untouched/{'x' * 80}{i}.txt" for i in range(1500)]
        self.assertIn("dotnet test", ran("dotnet/Laching.Core/A.cs", *many))
        self.assertIn("swift test", ran("Sources/LachingCore/A.swift", *many))


class FontsPlanTests(unittest.TestCase):
    def test_the_plan_comes_from_companion_json(self):
        data = json.loads((HERE / "example.companion.json").read_text("utf8"))
        root = Path("/app").resolve()  # the Config resolves its paths: Q:\app on Windows
        plan = fonts.Plan(companion.Config(data, root))
        self.assertEqual(plan.out, root / "macos/SunnySays/Resources/Fonts")
        self.assertEqual(plan.path("Medium"), plan.out / "Fredoka-Medium.ttf")
        self.assertEqual(plan.weights, {"Medium": 500, "SemiBold": 600})
        self.assertEqual(plan.compose["Ș"], ["S", "comma", "below", "Ş"])
        self.assertEqual(plan.license_file, "OFL-Fredoka.txt")
        self.assertEqual(fonts.glyph_name("ț"), "uni021B")
        self.assertIn("for sunnysays", plan.description())
        self.assertIn("no kerning after the space", plan.description())

    def test_more_faces_share_the_license_and_the_checks(self):
        data = json.loads((HERE / "example.companion.json").read_text("utf8"))
        data["fonts"]["faces"] = [{"family": "FredokaUpright", "font": ["https://example.com/u.ttf", "0" * 64],
                                   "weights": {"Bold": 700}}]
        self.assertEqual(companion.validate(data), [])
        plan = fonts.Plan(companion.Config(data, Path("/app")))
        self.assertEqual([face.family for face in plan.faces], ["Fredoka", "FredokaUpright"])
        self.assertEqual(plan.faces[1].path("Bold"), plan.out / "FredokaUpright-Bold.ttf")
        self.assertEqual(plan.faces[1].font, ("https://example.com/u.ttf", "0" * 64))
        self.assertEqual(plan.weights, {"Medium": 500, "SemiBold": 600})
        self.assertIn("Modified version of FredokaUpright", plan.description("FredokaUpright"))
        data["fonts"]["faces"][0].pop("weights")
        self.assertIn("weights", "\n".join(companion.validate(data)))

    def test_no_fonts_section(self):
        with fixture_app():
            with self.assertRaises(SystemExit):
                fonts.Plan(companion.load())


# What store-screenshots.py would stop with in this Python (no Pillow, one older than 13, or a Python older than 3.11),
# else None.
NO_PILLOW = pillowcheck.problem("store-screenshots")
# A font every Mac has, else the one most Linux machines have.
FONT = next((font for font in (Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
                               Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                               Path("C:/Windows/Fonts/arial.ttf")) if font.exists()), None)


class StoreScreenshotTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("python3") and FONT, "needs Arial or DejaVu Sans")
    def test_composes_a_store_image(self):
        if NO_PILLOW:
            self.skipTest(NO_PILLOW)
        with fixture_app() as root:
            data = json.loads((root / "companion.json").read_text("utf8"))
            data["screenshots"]["store"] = {"captions": "captions.json", "out": "store", "size": [1440, 900], "font": str(FONT)}
            (root / "companion.json").write_text(json.dumps(data), "utf8")
            (root / "captions.json").write_text(json.dumps(
                {"en": [{"shot": "panel", "appearance": "dark", "headline": ["Fixy says hi"], "note": "A fixture."}],
                 "it": [{"shot": "panel", "appearance": "dark", "headline": ["Ciao da Fixy"], "note": "Una prova."}]}), "utf8")
            png(root / "screenshots" / "macos" / "panel-dark.png", 200)
            result = subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py")], cwd=root,
                                    capture_output=True, encoding="utf8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((root / "store" / "en" / "1-panel-dark.png").exists())

            # Another language from captures given; a captures folder is one language's; a language needs captions.
            italian = subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), "--lang", "it",
                                      str(root / "screenshots" / "macos")], cwd=root,
                                      capture_output=True, encoding="utf8")
            self.assertEqual(italian.returncode, 0, italian.stderr)
            self.assertEqual(italian.stdout.split(), ["store/it/1-panel-dark.png"])
            both = subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), "--lang", "all",
                                   str(root / "screenshots" / "macos")], cwd=root, capture_output=True, encoding="utf8")
            self.assertEqual(both.returncode, 2)
            self.assertIn("a captures folder is one language's", both.stderr)
            unknown = subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), "--lang", "fr"], cwd=root,
                                     capture_output=True, encoding="utf8")
            self.assertIn("no captions for fr in store.captions (it has en, it)", unknown.stderr)

            # The Android canvases from a phone's captures: the phone image is portrait, with Play's limits checked.
            from PIL import Image
            png(root / "build" / "screens" / "droid" / "en" / "panel-dark.png", 200)
            captures = str(root / "build" / "screens" / "droid" / "en")
            phone = subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), "--canvas", "android-phone", captures],
                                   cwd=root, capture_output=True, encoding="utf8")
            self.assertEqual(phone.returncode, 0, phone.stderr)
            self.assertEqual(Image.open(root / "store" / "android-phone" / "en" / "1-panel-dark.png").size, (1080, 1920))
            tablet = subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), "--canvas", "android-tablet",
                                     "--out", str(root / "tablet"), captures], cwd=root,
                                     capture_output=True, encoding="utf8")
            self.assertEqual(tablet.returncode, 0, tablet.stderr)
            self.assertEqual(Image.open(root / "tablet" / "en" / "1-panel-dark.png").size, (2560, 1600))
            data["screenshots"]["store"]["canvases"] = {"android-phone": [1080, 2400]}
            (root / "companion.json").write_text(json.dumps(data), "utf8")
            tall = subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), "--canvas", "android-phone", captures],
                                  cwd=root, capture_output=True, encoding="utf8")
            self.assertEqual(tall.returncode, 1)
            self.assertIn("1080×2400: Google Play takes no side more than 2× the other", tall.stderr)


class StoreScreenshotPillowTests(unittest.TestCase):
    """store-screenshots.py stops with pillowcheck's one line, as screens.py does, in a Python without Pillow 13 or
    later, before it imports any of PIL's modules (an older Pillow has heap overflows). A fake PIL package first on the
    path stands in for the Pillow this Python lacks or has too old."""

    MODULES = ("Image", "ImageChops", "ImageDraw", "ImageFilter", "ImageFont")

    def run_tool(self, pil_init: str):
        """The tool's run over a fake PIL whose __init__ is `pil_init`, and the PIL modules it imported."""
        with tempfile.TemporaryDirectory() as folder:
            fake, imported = Path(folder) / "PIL", Path(folder) / "imported.txt"
            fake.mkdir()
            (fake / "__init__.py").write_text(pil_init, "utf8")
            for name in self.MODULES:
                (fake / f"{name}.py").write_text(
                    f"with open({str(imported)!r}, 'a', encoding='utf8') as log:\n    log.write('{name}\\n')\n", "utf8")
            result = subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), "--canvas", "microsoft"],
                                    cwd=folder, env={**os.environ, "PYTHONPATH": folder}, capture_output=True,
                                    encoding="utf8")
            return result, imported.read_text("utf8").split() if imported.exists() else []

    def assert_stops(self, pil_init: str, why: str):
        result, imported = self.run_tool(pil_init)
        self.assertEqual(imported, [], "PIL's modules were imported before the check")
        self.assertEqual((result.returncode, result.stdout), (1, ""), result.stderr)
        line = result.stderr.rstrip("\n")
        self.assertNotIn("\n", line)
        self.assertTrue(line.startswith("store-screenshots: needs "), line)
        self.assertIn("'Pillow>=13'", line)
        self.assertIn("needs Python 3.11 or later" if sys.version_info < (3, 11) else why, line)

    def test_an_older_pillow_stops_before_pil_is_imported(self):
        self.assert_stops("__version__ = '12.3.0'\n", "has Pillow 12.3.0")

    def test_no_pillow_stops_naming_the_install_command(self):
        self.assert_stops("raise ImportError('no Pillow here')\n", "lacks")

    def test_an_older_python_is_told_to_run_this_file_from_the_venv(self):
        line = pillowcheck.problem("store-screenshots", (3, 9, 6), find=lambda: "11.3.0")
        self.assertTrue(line.startswith("store-screenshots: needs Python 3.11 or later"), line)
        self.assertIn("(~/.venvs/screens/bin/python laching/tools/store-screenshots.py ...)", line)
        self.assertIsNone(pillowcheck.problem("store-screenshots", (3, 14, 8), find=lambda: "13.0.0"))


class MicrosoftStoreScreenshotTests(FixtureAppTestCase):
    """--canvas microsoft: Windows captures centered unscaled on 3840 × 2160, from synthetic windows."""

    def setUp(self):
        if NO_PILLOW:
            self.skipTest(NO_PILLOW)
        from PIL import Image, ImageDraw
        super().setUp()
        self.Image, self.ImageDraw = Image, ImageDraw
        self.config_path = self.root / "companion.json"
        self.data = json.loads(self.config_path.read_text("utf8"))
        self.data["store"]["microsoft"].update({"shots": ["panel-light", "home-dark"], "backdrop": {"light": "#102030"}})
        self.write_config()
        self.captures = self.root / "screenshots" / "windows"
        self.window(self.captures / "panel-light.png", (400, 300))
        self.window(self.captures / "home-dark.png", (601, 451), body=(30, 30, 30))
        self.out = self.root / "store-listing" / "microsoft" / "screenshots"

    def write_config(self):
        self.config_path.write_text(json.dumps(self.data), "utf8")

    def window(self, path: Path, size, body=(250, 248, 240), content=True, border=None):
        """A window: a title band, a body and, unless `content` is off, something drawn in it; with a `border` color,
        edged like Windows 11's frame (a one-pixel border, transparent rounded corners)."""
        if border:
            image = self.Image.new("RGBA", size, (255, 255, 255, 0))
            self.ImageDraw.Draw(image).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), 16, fill=body, outline=border)
        else:
            image = self.Image.new("RGB", size, body)
        image.paste((200, 200, 200), (0, 0, size[0], 32))
        if content:
            image.paste((240, 180, 40), (size[0] // 3, size[1] // 2, size[0] // 2, size[1] - 20))
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)

    def run_tool(self, *args: str):
        return subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), "--canvas", "microsoft", *args],
                              cwd=self.root, capture_output=True, encoding="utf8")

    def test_microsoft_skips_composition_but_still_checks_the_captures(self):
        first = self.run_tool()
        self.assertEqual(first.returncode, 0, first.stderr)
        again = self.run_tool()
        self.assertEqual(again.stdout, first.stdout)
        self.assertEqual(again.stderr.count("skipped,"), 2, again.stderr)
        forced = self.run_tool("--only", "panel", "--force")
        self.assertEqual(forced.stderr.count("rendering, --force"), 1, forced.stderr)
        (self.captures / "home-dark.png").unlink()
        self.assertIn("capture it first", self.run_tool().stderr)

    def test_centers_each_capture_unscaled_in_upload_order(self):
        stale = self.out / "en" / "9-gone-light.png"
        self.window(stale, (100, 100))
        result = self.run_tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "store-listing/microsoft/screenshots/en/1-panel-light.png (400×300 window)",
            "store-listing/microsoft/screenshots/en/2-home-dark.png (601×451 window)",
        ])
        self.assertEqual(sorted(path.name for path in (self.out / "en").iterdir()), ["1-panel-light.png", "2-home-dark.png"])
        for name, capture, backdrop in (("1-panel-light", "panel-light", (0x10, 0x20, 0x30)),
                                        ("2-home-dark", "home-dark", (0x1C, 0x1C, 0x1E))):
            image = self.Image.open(self.out / "en" / f"{name}.png").convert("RGB")
            window = self.Image.open(self.captures / f"{capture}.png").convert("RGB")
            self.assertEqual(image.size, (3840, 2160))
            x, y = (3840 - window.width) // 2, (2160 - window.height) // 2
            self.assertEqual(image.crop((x, y, x + window.width, y + window.height)).tobytes(), window.tobytes(), name)
            # The backdrop of its appearance: store.microsoft.backdrop, else the store palette's paper.
            self.assertEqual(image.getpixel((0, 0)), backdrop)
            # A shadow under the window.
            self.assertLess(sum(image.getpixel((x + window.width // 2, y + window.height + 20))), sum(backdrop))

    def test_a_hard_shadow(self):
        self.data["store"]["microsoft"]["shadow"] = {"offset": 16, "light": "#FF4D9D", "dark": "#D8709F"}
        self.write_config()
        result = self.run_tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        image = self.Image.open(self.out / "en" / "1-panel-light.png").convert("RGB")
        window = self.Image.open(self.captures / "panel-light.png").convert("RGB")
        # The window and its shadow centered together, the shadow a block of the theme's color 16 px right and down.
        x, y = (3840 - window.width - 16) // 2, (2160 - window.height - 16) // 2
        self.assertEqual(image.crop((x, y, x + window.width, y + window.height)).tobytes(), window.tobytes())
        self.assertEqual(image.getpixel((x + window.width + 8, y + window.height + 8)), (0xFF, 0x4D, 0x9D))
        self.assertEqual(image.getpixel((x + window.width + 20, y + window.height + 20)), (0x10, 0x20, 0x30), "hard: no blur")
        dark = self.Image.open(self.out / "en" / "2-home-dark.png").convert("RGB")
        self.assertEqual(dark.getpixel(((3840 + 601 + 16) // 2 - 4, (2160 + 451 + 16) // 2 - 4)), (0xD8, 0x70, 0x9F))
        # The shadow counts against the canvas.
        self.window(self.captures / "home-dark.png", (3830, 400))
        large = self.run_tool()
        self.assertEqual(large.returncode, 1)
        self.assertIn("larger than the 3840×2160 canvas", large.stderr)

    def test_refuses_a_bad_capture_before_writing(self):
        first = self.run_tool()
        self.assertEqual(first.returncode, 0, first.stderr)
        made = sorted((self.out / "en").iterdir())

        # Captured before it drew: a title bar over one flat color.
        self.window(self.captures / "home-dark.png", (600, 450), body=(0, 0, 0), content=False)
        blank = self.run_tool()
        self.assertEqual(blank.returncode, 1)
        self.assertIn("screenshots/windows/home-dark.png is one flat color below its top quarter", blank.stderr)
        # The same, edged by the frame's border and rounded corners, which Windows draws before the content.
        self.window(self.captures / "home-dark.png", (600, 450), body=(0, 0, 0), content=False, border=(80, 80, 80))
        edged = self.run_tool()
        self.assertEqual(edged.returncode, 1)
        self.assertIn("is one flat color below its top quarter", edged.stderr)
        # Larger than the canvas (never scaled down).
        self.window(self.captures / "home-dark.png", (3900, 400))
        large = self.run_tool()
        self.assertEqual(large.returncode, 1)
        self.assertIn("is 3900×400, larger than the 3840×2160 canvas", large.stderr)
        # Missing.
        (self.captures / "home-dark.png").unlink()
        missing = self.run_tool()
        self.assertEqual(missing.returncode, 1)
        self.assertIn("no screenshots/windows/home-dark.png (store.microsoft.shots)", missing.stderr)
        self.assertEqual(sorted((self.out / "en").iterdir()), made, "nothing is touched until every capture is good")

    def test_folders_and_languages(self):
        # A captures folder for one other language, into --out.
        italian = self.root / "captures-it"
        for shot in ("panel-light", "home-dark"):
            self.window(italian / f"{shot}.png", (300, 200))
        given = self.run_tool("--lang", "it", "--out", str(self.root / "elsewhere"), str(italian))
        self.assertEqual(given.returncode, 0, given.stderr)
        self.assertTrue((self.root / "elsewhere" / "it" / "2-home-dark.png").exists())
        # store.microsoft.screenshots moves the folder, as import.py reads it.
        self.data["store"]["microsoft"]["screenshots"] = "ms/shots"
        self.write_config()
        moved = self.run_tool()
        self.assertEqual(moved.returncode, 0, moved.stderr)
        self.assertTrue((self.root / "store-listing" / "ms" / "shots" / "en" / "1-panel-light.png").exists())
        # A language must be the app's, a folder is one language's, and store.microsoft needs its shots.
        unknown = self.run_tool("--lang", "fr")
        self.assertEqual(unknown.returncode, 2)
        self.assertIn("fr isn't in languages.all (en, it, de)", unknown.stderr)
        both = self.run_tool("--lang", "all", str(italian))
        self.assertIn("a captures folder is one language's", both.stderr)
        del self.data["store"]["microsoft"]["shots"]
        self.write_config()
        unset = self.run_tool()
        self.assertEqual(unset.returncode, 1)
        self.assertIn("store.microsoft: missing shots", unset.stderr, "the schema wants them")

    def test_shots_are_checked_by_the_schema(self):
        self.assertEqual(companion.validate(self.data), [])
        self.data["store"]["microsoft"]["shots"] = ["panel"]
        self.data["store"]["microsoft"]["backdrop"] = {"light": "white"}
        problems = companion.validate(self.data)
        self.assertIn("store.microsoft.shots[0]: 'panel' doesn't match -(light|dark)$", problems)
        self.assertIn("store.microsoft.backdrop.light: 'white' doesn't match ^#[0-9A-Fa-f]{6}$", problems)

    def load_tool(self):
        spec = importlib.util.spec_from_file_location("store_screenshots", TOOLS / "store-screenshots.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_captures_another_language_first(self):
        tool = self.load_tool()
        config = companion.load(self.root)
        folder = self.root / "build" / "store-captures" / "microsoft" / "it"
        shots = ["panel-light", "home-dark", "panel-dark"]
        self.assertEqual(tool.windows_capture_command(config, folder, ["it"], shots, windows=False), [
            str(TOOLS / "windows" / "vm.sh"), "screenshots", str(folder), "--",
            "-Only", "panel,home", "-Front", "-Language", "it",
        ])
        on_windows = tool.windows_capture_command(config, folder, ["it"], shots, windows=True)
        self.assertEqual(on_windows[:6], ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                          str(TOOLS / "windows" / "screenshots.ps1")])
        self.assertEqual(on_windows[6:], ["-Out", str(folder), "-Only", "panel,home", "-Front", "-Language", "it"])
        own = self.root / "windows" / "scripts" / "screenshots.ps1"
        own.parent.mkdir(parents=True, exist_ok=True)
        own.write_text("# the app's own\n", "utf8")
        self.assertEqual(tool.windows_capture_command(config, folder, ["it"], shots, windows=True)[5], str(own.resolve()))

        # A run for Italian clears the old captures, captures, then composes from them.
        self.window(folder / "panel-light.png", (50, 50))
        calls = []

        def capture(command):
            calls.append(command)
            self.assertFalse(any(folder.glob("*.png")), "an old capture must not stand in for a new one")
            for shot in ("panel-light", "home-dark"):
                self.window(folder / f"{shot}.png", (320, 240))
            return subprocess.CompletedProcess(command, 0)

        with mock.patch.object(tool.subprocess, "run", capture), mock.patch.dict(os.environ, {"COMPANION_ROOT": str(self.root)}), \
                contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(tool.main(["--canvas", "microsoft", "--lang", "it"]), 0)
        self.assertEqual(len(calls), 1)
        self.assertIn("store-listing/microsoft/screenshots/it/1-panel-light.png (320×240 window)", printed.getvalue())

        def failing(command):
            return subprocess.CompletedProcess(command, 3)

        with mock.patch.object(tool.subprocess, "run", failing), mock.patch.dict(os.environ, {"COMPANION_ROOT": str(self.root)}):
            with self.assertRaises(SystemExit) as stop:
                tool.main(["--canvas", "microsoft", "--lang", "de"])
        self.assertEqual(str(stop.exception), "store-screenshots: capturing the de windows failed")

    def test_all_languages_are_captured_in_one_run(self):
        tool = self.load_tool()
        base = self.root / "build" / "store-captures" / "microsoft"
        calls = []

        def capture(command):
            calls.append(command)
            # Several languages land in <Out>/<language>.
            for language in ("it", "de"):
                for shot in ("panel-light", "home-dark"):
                    self.window(base / language / f"{shot}.png", (320, 240))
            return subprocess.CompletedProcess(command, 0)

        with mock.patch.object(tool.subprocess, "run", capture), mock.patch.object(tool.os, "name", "posix"), \
                mock.patch.dict(os.environ, {"COMPANION_ROOT": str(self.root)}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tool.main(["--canvas", "microsoft", "--lang", "all"]), 0)
        self.assertEqual(calls, [[str(TOOLS / "windows" / "vm.sh"), "screenshots", str(base), "--",
                                  "-Only", "panel,home", "-Front", "-Language", "it,de"]])
        for language in ("en", "it", "de"):
            self.assertEqual(sorted(path.name for path in (self.out / language).iterdir()),
                             ["1-panel-light.png", "2-home-dark.png"], language)

    def test_only_renders_those_shots_and_keeps_the_others(self):
        tool = self.load_tool()
        base = self.root / "build" / "store-captures" / "microsoft"
        for language in ("en", "it", "de"):
            for name in ("1-panel-light", "2-home-dark"):
                self.window(self.out / language / f"{name}.png", (10, 10))
        kept = {language: (self.out / language / "1-panel-light.png").read_bytes() for language in ("en", "it", "de")}
        calls = []

        def capture(command):
            calls.append(command)
            for language in ("it", "de"):
                self.window(base / language / "home-dark.png", (320, 240))
            return subprocess.CompletedProcess(command, 0)

        with mock.patch.object(tool.subprocess, "run", capture), mock.patch.object(tool.os, "name", "posix"), \
                mock.patch.dict(os.environ, {"COMPANION_ROOT": str(self.root)}), \
                contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(tool.main(["--canvas", "microsoft", "--lang", "all", "--only", "home"]), 0)
        # One run for the other languages, of that window alone.
        self.assertEqual(calls, [[str(TOOLS / "windows" / "vm.sh"), "screenshots", str(base), "--",
                                  "-Only", "home", "-Front", "-Language", "it,de"]])
        self.assertEqual(printed.getvalue().splitlines(), [
            f"store-listing/microsoft/screenshots/{language}/2-home-dark.png ({size} window)"
            for language, size in (("en", "601×451"), ("it", "320×240"), ("de", "320×240"))])
        for language in ("en", "it", "de"):
            self.assertEqual((self.out / language / "1-panel-light.png").read_bytes(), kept[language], "kept as it was")
            self.assertEqual(self.Image.open(self.out / language / "2-home-dark.png").size, (3840, 2160))

        # A capture's full name works too; a name that's none of the shots is a usage error.
        exact = self.run_tool("--only", "panel-light")
        self.assertEqual(exact.returncode, 0, exact.stderr)
        self.assertEqual(exact.stdout.splitlines(), ["store-listing/microsoft/screenshots/en/1-panel-light.png (400×300 window)"])
        unknown = self.run_tool("--only", "stats")
        self.assertEqual(unknown.returncode, 2)
        self.assertIn("--only stats: none of store.microsoft.shots (panel-light, home-dark)", unknown.stderr)

    def test_only_refuses_a_folder_that_cannot_keep_the_rest(self):
        self.window(self.out / "en" / "2-home-dark.png", (10, 10))
        missing = self.run_tool("--only", "home")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("store-listing/microsoft/screenshots/en lacks 1-panel-light.png: render en whole first", missing.stderr)
        self.window(self.out / "en" / "1-panel-light.png", (10, 10))
        self.window(self.out / "en" / "3-gone-light.png", (10, 10))
        extra = self.run_tool("--only", "home")
        self.assertEqual(extra.returncode, 1)
        self.assertIn("holds 3-gone-light.png, which the set doesn't", extra.stderr)
        # Nothing was written: the folder is as it was.
        self.assertEqual(self.Image.open(self.out / "en" / "2-home-dark.png").size, (10, 10))

    def captioned(self, style="zine"):
        """store.microsoft.captioned, with captions for en and it whose first entry Windows shows from another shot."""
        self.data["screenshots"]["store"] = {"captions": "captions.json", "out": "store", "font": str(FONT), "style": style,
                                             "palette": {"light": {"paper": "#F3EDE1", "ink": "#26336B", "accent": "#FF4D9D"}}}
        self.data["store"]["microsoft"]["captioned"] = True
        self.write_config()
        entry = {"shot": "menu", "headline": ["LIVES IN YOUR", "MENU BAR"], "note": "On your Mac.",
                 "windows": {"shot": "panel", "headline": ["LIVES IN YOUR", "TASKBAR"], "note": "On your PC."},
                 "ios": {"shot": "today"}}
        second = {"shot": "home", "appearance": "dark", "headline": ["HOME"], "note": "A note that wraps over lines."}
        (self.root / "captions.json").write_text(json.dumps({"en": [entry, second], "it": [entry, second]}), "utf8")

    def accent_pixels(self, path, right):
        left = self.Image.open(path).convert("RGB").crop((0, 0, right, 2160))
        return sum(count for count, color in left.getcolors(1 << 22) if color == (0xFF, 0x4D, 0x9D))

    @unittest.skipUnless(FONT, "needs Arial or DejaVu Sans")
    def test_captioned_lays_the_caption_beside_the_window(self):
        self.captioned()
        self.window(self.captures / "panel-light.png", (600, 1000))
        result = self.run_tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "store-listing/microsoft/screenshots/en/1-panel-light.png (600×1000 window)",
            "store-listing/microsoft/screenshots/en/2-home-dark.png (601×451 window)",
        ])
        path = self.out / "en" / "1-panel-light.png"
        image = self.Image.open(path).convert("RGB")
        self.assertEqual(image.size, (3840, 2160))
        self.assertEqual(image.getpixel((0, 0)), (0xF3, 0xED, 0xE1), "the palette's paper, not the backdrop")
        # The window on the right, enlarged no more than 1.5×, framed in ink over a hard shadow of ink on paper.
        width, height = 900, 1500
        x, y = 3840 - width - round(160 * 3840 / 2880), (2160 - height) // 2
        self.assertEqual(image.getpixel((x - 2, y + height // 2)), (0x26, 0x33, 0x6B))
        self.assertEqual(image.getpixel((x + width // 2, y + 4)), (200, 200, 200), "the title band, enlarged")
        self.assertEqual(image.getpixel((x + width + 20, y + height // 2)), (0xD2, 0xCF, 0xCE), "the ink at 16% on the paper")
        # The headline on the left, in ink over its accent offset.
        left = image.crop((0, 0, x - 160, 2160))
        self.assertIn((0x26, 0x33, 0x6B), {color for _, color in left.getcolors(1 << 22)})
        zine = self.accent_pixels(path, x - 160)
        # The dark shot takes the dark palette.
        self.assertEqual(self.Image.open(self.out / "en" / "2-home-dark.png").getpixel((0, 0))[:3], (0x1C, 0x1C, 0x1E))
        # The rule style: no offset copy, only the short rule in the accent.
        self.captioned("rule")
        self.assertEqual(self.run_tool().returncode, 0)
        self.assertLess(self.accent_pixels(path, x - 160), zine / 2)

    @unittest.skipUnless(FONT, "needs Arial or DejaVu Sans")
    def test_captioned_captions_go_one_to_one_with_the_shots(self):
        self.captioned()
        first = self.run_tool()
        self.assertEqual(first.returncode, 0, first.stderr)
        made = sorted((self.out / "en").iterdir())
        captions = json.loads((self.root / "captions.json").read_text("utf8"))
        del captions["en"][0]["windows"]
        (self.root / "captions.json").write_text(json.dumps(captions), "utf8")
        mismatched = self.run_tool()
        self.assertEqual(mismatched.returncode, 1)
        self.assertIn("the en captions show menu-light, home-dark, store.microsoft.shots panel-light, home-dark",
                      mismatched.stderr)
        self.assertEqual(sorted((self.out / "en").iterdir()), made, "nothing is touched")
        missing = self.run_tool("--lang", "de")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("no captions for de in store.captions (store.microsoft.captioned)", missing.stderr)
        # A captioned window is scaled to fit, so it may be larger than the canvas.
        captions["en"][0]["windows"] = {"shot": "panel"}
        (self.root / "captions.json").write_text(json.dumps(captions), "utf8")
        self.window(self.captures / "panel-light.png", (3900, 2400))
        large = self.run_tool()
        self.assertEqual(large.returncode, 0, large.stderr)

    def test_captioned_is_checked_by_the_schema(self):
        self.data["screenshots"]["store"] = {"captions": "c.json", "out": "store", "style": "zine",
                                             "cjkFonts": {"ja": "fonts/NotoSansJP-Bold.ttf"}}
        self.data["store"]["microsoft"]["captioned"] = True
        self.assertEqual(companion.validate(self.data), [])
        self.data["screenshots"]["store"]["style"] = "fancy"
        self.data["store"]["microsoft"]["captioned"] = "yes"
        problems = companion.validate(self.data)
        self.assertTrue(any(problem.startswith("screenshots.store.style") for problem in problems), problems)
        self.assertTrue(any(problem.startswith("store.microsoft.captioned") for problem in problems), problems)


class IosStoreScreenshotTests(FixtureAppTestCase):
    """--canvas iphone|ipad|duo: the App Store's portrait images from the simulator's screens."""

    def setUp(self):
        if NO_PILLOW:
            self.skipTest(NO_PILLOW)
        from PIL import Image
        if not FONT:
            self.skipTest("needs Arial or DejaVu Sans")
        super().setUp()
        self.Image = Image
        data = json.loads((self.root / "companion.json").read_text("utf8"))
        data["screenshots"]["store"] = {"captions": "captions.json", "out": "store", "font": str(FONT), "style": "zine",
                                        "palette": {"light": {"paper": "#F3EDE1", "ink": "#26336B", "accent": "#FF4D9D"}}}
        self.data = data
        self.write_config()
        entry = {"shot": "menu", "headline": ["LIVES IN YOUR", "MENU BAR"], "note": "On your Mac.",
                 "ios": {"shot": "today", "headline": ["NUDGES YOU"], "note": "Today shows your breaks."}}
        second = {"shot": "panel", "headline": ["PANEL"], "note": "A note."}
        (self.root / "captions.json").write_text(json.dumps({"en": [entry, second], "it": [entry, second]}), "utf8")

    def write_config(self):
        (self.root / "companion.json").write_text(json.dumps(self.data), "utf8")

    def screens(self, device, size, language="en"):
        """The simulator's screens: a black status bar over a body with a block drawn in it."""
        folder = self.root / "build" / "store-captures" / "ios" / device / language
        folder.mkdir(parents=True, exist_ok=True)
        for shot in ("today", "panel"):
            image = self.Image.new("RGB", size, (250, 248, 240))
            image.paste((0, 0, 0), (0, 0, size[0], 48))
            image.paste((240, 180, 40), (size[0] // 3, size[1] // 2, size[0] // 2, size[1] - 20))
            image.save(folder / f"{shot}-light.png")

    def run_tool(self, *args: str):
        return subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), *args], cwd=self.root,
                              capture_output=True, encoding="utf8")

    def test_only_the_affected_language_or_shared_portrait_height_is_redrawn(self):
        for language in ("it", "en"):
            self.screens("iphone", (500, 900), language)
        args = ("--canvas", "iphone", "--lang", "all")
        first = self.run_tool(*args)
        self.assertEqual(first.returncode, 0, first.stderr)
        path = self.root / "captions.json"
        data = json.loads(path.read_text("utf8"))
        data["it"][0]["ios"]["headline"] = ["OGGI"]
        data["en"][0]["note"] = "Hidden by the iOS copy."
        path.write_text(json.dumps(data), "utf8")
        again = self.run_tool(*args)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(again.stderr.count("skipped,"), 3, again.stderr)
        self.assertIn("it/1-today-light.png: rendering, the caption changed", again.stderr)
        data["it"][0]["ios"]["headline"] = ["OGGI", "DOMANI", "SEMPRE"]
        path.write_text(json.dumps(data), "utf8")
        changed = self.run_tool(*args)
        self.assertEqual(changed.returncode, 0, changed.stderr)
        self.assertEqual(changed.stderr.count("skipped,"), 2, changed.stderr)
        self.assertIn("it/2-panel-light.png: rendering, the layout changed", changed.stderr)

    def test_each_device_from_its_captures_to_push_pys_folder(self):
        out = self.root / "store-listing" / "apple"
        for device, size in (("iphone", (1320, 2868)), ("ipad", (2064, 2752)), ("duo", (1398, 2034))):
            self.screens(device, size)
            stale = out / device / "en" / "9-gone-light.png"
            stale.parent.mkdir(parents=True, exist_ok=True)
            stale.write_bytes(b"")
            result = self.run_tool("--canvas", device)
            self.assertEqual(result.returncode, 0, result.stderr)
            # The ios object over the entry; the images where push.py takes them, an earlier run's gone.
            self.assertEqual(result.stdout.split(), [f"store-listing/apple/{device}/en/1-today-light.png",
                                                     f"store-listing/apple/{device}/en/2-panel-light.png"])
            self.assertEqual(sorted(path.name for path in (out / device / "en").iterdir()),
                             ["1-today-light.png", "2-panel-light.png"])
            image = self.Image.open(out / device / "en" / "1-today-light.png").convert("RGB")
            self.assertEqual(image.size, size)
            self.assertEqual(image.getpixel((0, 0)), (0xF3, 0xED, 0xE1))
            # The screen centered below the caption, framed in ink; the iPad's status bar cut off, the others' kept.
            x, y = size[0] * 3 // 5, size[1] - 1
            for inside in (False, True, False):  # up to the bottom border, through it, up the screen to the top one
                while (image.getpixel((x, y)) == (0x26, 0x33, 0x6B)) == inside:
                    y -= 1
            self.assertEqual(image.getpixel((x, y + 1)), (250, 248, 240) if device == "ipad" else (0, 0, 0), device)

    def test_store_folders_and_missing_captures(self):
        self.data["store"]["apple"]["ios"] = {"iphoneScreenshots": "apple/phone"}
        self.write_config()
        self.screens("iphone", (1320, 2868))
        moved = self.run_tool("--canvas", "iphone")
        self.assertEqual(moved.returncode, 0, moved.stderr)
        self.assertTrue((self.root / "store-listing" / "apple" / "phone" / "en" / "1-today-light.png").exists())
        # Another language needs its own captures, and nothing is written without them.
        missing = self.run_tool("--canvas", "iphone", "--lang", "it")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("no build/store-captures/ios/iphone/it/today-light.png: capture the app's iOS screens first",
                      missing.stderr)
        self.assertFalse((self.root / "store-listing" / "apple" / "phone" / "it").exists())

    def test_only_replaces_those_images_and_keeps_the_others(self):
        out = self.root / "store-listing" / "apple" / "iphone" / "en"
        self.screens("iphone", (1320, 2868))
        self.assertEqual(self.run_tool("--canvas", "iphone").returncode, 0)
        whole = {path.name: path.read_bytes() for path in out.iterdir()}
        # The second screen changed: only its image is written, under its name in the whole set, and the first one's
        # capture isn't needed.
        captures = self.root / "build" / "store-captures" / "ios" / "iphone" / "en"
        self.Image.new("RGB", (1320, 2868), (10, 120, 200)).save(captures / "panel-light.png")
        (captures / "today-light.png").unlink()
        result = self.run_tool("--canvas", "iphone", "--only", "panel")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split(), ["store-listing/apple/iphone/en/2-panel-light.png"])
        self.assertEqual(sorted(path.name for path in out.iterdir()), sorted(whole))
        self.assertEqual((out / "1-today-light.png").read_bytes(), whole["1-today-light.png"])
        self.assertNotEqual((out / "2-panel-light.png").read_bytes(), whole["2-panel-light.png"])
        # A language never rendered whole can't take one image alone: push.py would upload a partial set.
        self.screens("iphone", (1320, 2868), "it")
        partial = self.run_tool("--canvas", "iphone", "--lang", "all", "--only", "panel-light")
        self.assertEqual(partial.returncode, 1)
        self.assertIn("store-listing/apple/iphone/it lacks 1-today-light.png: render it whole first", partial.stderr)
        self.assertFalse((out.parent / "it").exists())
        unknown = self.run_tool("--canvas", "iphone", "--only", "menu")
        self.assertEqual(unknown.returncode, 2, "the iPhone shows today, not the Mac's menu")
        self.assertIn("--only menu: none of the en captions (today-light, panel-light)", unknown.stderr)

    def test_rule_style_and_canvas_size(self):
        self.data["screenshots"]["store"].update({"style": "rule", "canvases": {"duo": [2007, 2853]}})
        self.write_config()
        self.screens("duo", (1398, 2034))
        result = self.run_tool("--canvas", "duo", "--out", str(self.root / "elsewhere"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.Image.open(self.root / "elsewhere" / "en" / "1-today-light.png").size, (2007, 2853))


class MacAndroidStoreScreenshotTests(FixtureAppTestCase):
    """--canvas mac and the Android canvases past StoreScreenshotTests: Google Play's limits, the Mac capture for
    another language, --only, and what the canvases share (the fonts, the portrait screens' line, the names)."""

    # The captures' one color, which no palette color or blend of one makes.
    SCREEN = (13, 151, 77)

    def setUp(self):
        if NO_PILLOW:
            self.skipTest(NO_PILLOW)
        from PIL import Image
        if not FONT:
            self.skipTest("needs Arial or DejaVu Sans")
        super().setUp()
        self.Image = Image
        self.data = json.loads((self.root / "companion.json").read_text("utf8"))
        self.data["screenshots"]["store"] = {"captions": "captions.json", "out": "store", "size": [1440, 900],
                                             "font": str(FONT)}
        self.write_config()
        tall = {"shot": "panel", "headline": ["A HEADLINE", "OVER", "THREE LINES"],
                "note": "A note long enough to wrap over more than one line, then over a few more words."}
        short = {"shot": "home", "appearance": "dark", "headline": ["HOME"], "note": "Short."}
        self.captions = {"en": [tall, short], "it": [tall, short], "de": [short]}
        (self.root / "captions.json").write_text(json.dumps(self.captions), "utf8")
        self.captures = self.root / "screenshots" / "macos"
        for shot in ("panel-light", "home-dark"):
            self.screen(self.captures / f"{shot}.png", (1080, 1920))

    def write_config(self):
        (self.root / "companion.json").write_text(json.dumps(self.data), "utf8")

    def screen(self, path: Path, size, color=SCREEN):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.Image.new("RGB", size, color).save(path)

    def screen_top(self, path: Path) -> int:
        """The first row of the screen in an image's middle column."""
        image = self.Image.open(path).convert("RGB")
        return next(y for y in range(image.height) if image.getpixel((image.width // 2, y)) == self.SCREEN)

    def run_tool(self, *args: str):
        return subprocess.run([sys.executable, str(TOOLS / "store-screenshots.py"), *args], cwd=self.root,
                              capture_output=True, encoding="utf8")

    def load_tool(self):
        spec = importlib.util.spec_from_file_location("store_screenshots", TOOLS / "store-screenshots.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_store_images_skip_only_unchanged_inputs_and_outputs(self):
        first = self.run_tool()
        self.assertEqual(first.returncode, 0, first.stderr)
        panel, home = [self.root / name for name in first.stdout.splitlines()]
        for path in panel, home:
            os.utime(path, (1, 1))
        self.captions["en"][0]["note"] = "One correction."
        (self.root / "captions.json").write_text(json.dumps(self.captions), "utf8")
        edited = self.run_tool()
        self.assertEqual(edited.returncode, 0, edited.stderr)
        self.assertEqual(edited.stdout, first.stdout, "stdout still lists every requested image in upload order")
        self.assertIn("1-panel-light.png: rendering, the caption changed", edited.stderr)
        self.assertIn("2-home-dark.png: skipped, 1 shot(s) unchanged", edited.stderr)
        self.assertGreater(panel.stat().st_mtime, 1)
        self.assertEqual(home.stat().st_mtime, 1)
        self.screen(self.captures / "panel-light.png", (900, 600))
        home.write_bytes(b"edited")
        repaired = self.run_tool()
        self.assertEqual(repaired.returncode, 0, repaired.stderr)
        self.assertIn("the capture changed", repaired.stderr)
        self.assertIn("2-home-dark.png changed since its render", repaired.stderr)
        self.assertEqual(self.run_tool().stderr.count("skipped,"), 2)
        forced = self.run_tool("--force")
        self.assertEqual(forced.returncode, 0, forced.stderr)
        self.assertEqual(forced.stderr.count("rendering, --force"), 2)
        self.data["screenshots"]["store"]["palette"] = {"dark": {"paper": "#202020"}}
        self.write_config()
        changed = self.run_tool()
        self.assertIn("1-panel-light.png: skipped", changed.stderr)
        self.assertIn("2-home-dark.png: rendering, the layout changed", changed.stderr)

    def test_google_play_limits_each_side(self):
        tool = self.load_tool()
        sides = "Google Play takes each side between 320 and 3840 px"
        ratio = "Google Play takes no side more than 2× the other"
        for size, problem in (((2000, 4000), sides), ((4000, 2000), sides), ((300, 500), sides), ((1080, 2400), ratio),
                              ((320, 640), None), ((1920, 3840), None), ((1080, 1920), None)):
            with self.subTest(size=size):
                found = tool.play_problem(self.Image.new("RGB", size))
                if problem:
                    self.assertEqual(found, f"{size[0]}×{size[1]}: {problem}")
                else:
                    self.assertIsNone(found)
        # A store.canvases side over the limit stops the run before the image is written.
        self.data["screenshots"]["store"]["canvases"] = {"android-tablet": [4000, 2000]}
        self.write_config()
        result = self.run_tool("--canvas", "android-tablet")
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"1-panel-light.png 4000×2000: {sides} (store.canvases)", result.stderr)
        self.assertEqual(list((self.root / "store" / "android-tablet" / "en").iterdir()), [])

    def screenshots_sh(self, calls: list, fails=lambda command: False):
        """A subprocess.run for screenshots.sh: it notes the command line and, for a capture that works, leaves the two
        windows in the folder the command names."""
        def run(command):
            calls.append(command)
            if fails(command):
                return subprocess.CompletedProcess(command, 1)
            if "--build-only" not in command:
                for shot in ("panel-light", "home-dark"):
                    self.screen(Path(command[-2]) / f"{shot}.png", (800, 600))
            return subprocess.CompletedProcess(command, 0)
        return run

    def compose(self, tool, runs, *args: str):
        """main() with screenshots.sh replaced by `runs`: its exit code and the images it printed."""
        with mock.patch.object(tool.subprocess, "run", runs), contextlib.redirect_stdout(io.StringIO()) as printed:
            return tool.main([*args]), printed.getvalue().split()

    @unittest.skipIf(BASH is None, NO_SHELL)
    def test_mac_captures_another_language_first(self):
        tool = self.load_tool()
        folder = self.root / "build" / "store-captures" / "apple" / "it"
        script = companion.shell_command(TOOLS / "screenshots.sh")
        build = [*script, "--build-only"]
        calls = []
        works = self.screenshots_sh(calls)

        # The app is built, then the windows are captured from that build.
        self.assertEqual(self.compose(tool, works, "--lang", "it"),
                         (0, ["store/it/1-panel-light.png", "store/it/2-home-dark.png"]))
        self.assertEqual(calls, [build, [*script, "--only", "panel,home", "--front", "--no-build", str(folder), "it"]])
        # --only captures its windows alone.
        self.assertEqual(self.compose(tool, works, "--lang", "it", "--only", "home"), (0, ["store/it/2-home-dark.png"]))
        self.assertEqual(calls[2:], [build, [*script, "--only", "home", "--front", "--no-build", str(folder), "it"]])
        # A failed capture stops the run, as does no bash to run it (a Windows without Git for Windows).
        del calls[:]
        with self.assertRaises(SystemExit) as stop:
            self.compose(tool, self.screenshots_sh(calls, lambda command: "--no-build" in command), "--lang", "it")
        self.assertEqual(str(stop.exception), "store-screenshots: capturing the it windows failed")
        self.assertEqual(len(calls), 2)
        no_bash = mock.patch.object(tool.companion, "shell_command", return_value=None)
        with no_bash, self.assertRaises(SystemExit) as stop:
            self.compose(tool, works, "--lang", "it")
        self.assertEqual(str(stop.exception),
                         "store-screenshots: capturing needs bash (Git for Windows); pass a captures folder")
        self.assertEqual(len(calls), 2)

    @unittest.skipIf(BASH is None, NO_SHELL)
    def test_mac_builds_the_app_once_for_every_language(self):
        tool = self.load_tool()
        apple = self.root / "build" / "store-captures" / "apple"
        script = companion.shell_command(TOOLS / "screenshots.sh")
        build = [*script, "--build-only"]
        italian = [*script, "--only", "panel,home", "--front", "--no-build", str(apple / "it"), "it"]
        german = [*script, "--only", "home", "--front", "--no-build", str(apple / "de"), "de"]
        calls = []

        # Every language: the source's committed captures need no build, the others share one.
        self.assertEqual(self.compose(tool, self.screenshots_sh(calls), "--lang", "all"),
                         (0, ["store/en/1-panel-light.png", "store/en/2-home-dark.png", "store/it/1-panel-light.png",
                              "store/it/2-home-dark.png", "store/de/1-home-dark.png"]))
        self.assertEqual(calls, [build, italian, german])
        # The first capture that fails stops the run and names its language: the ones after it aren't captured.
        del calls[:]
        with self.assertRaises(SystemExit) as stop:
            self.compose(tool, self.screenshots_sh(calls, lambda command: command[-1] == "it"), "--lang", "all")
        self.assertEqual(str(stop.exception), "store-screenshots: capturing the it windows failed")
        self.assertEqual(calls, [build, italian])
        # A build that fails stops it before any capture.
        del calls[:]
        with self.assertRaises(SystemExit) as stop:
            self.compose(tool, self.screenshots_sh(calls, lambda command: command == build), "--lang", "all")
        self.assertEqual(str(stop.exception),
                         "store-screenshots: building the app for the captures failed, so no windows were captured")
        self.assertEqual(calls, [build])
        # Nothing is built when nothing is captured: the source language alone, or a captures folder.
        del calls[:]
        self.assertEqual(self.compose(tool, self.screenshots_sh(calls))[0], 0)
        self.assertEqual(self.compose(tool, self.screenshots_sh(calls), "--lang", "it", str(apple / "it"))[0], 0)
        self.assertEqual(calls, [])

    def test_only_keeps_a_mac_or_android_folders_others(self):
        for canvas, folder in (("mac", "store/en"), ("android-phone", "store/android-phone/en"),
                               ("android-tablet", "store/android-tablet/en")):
            with self.subTest(canvas=canvas):
                out = self.root / folder
                self.screen(self.captures / "home-dark.png", (1080, 1920))
                self.assertEqual(self.run_tool("--canvas", canvas).returncode, 0)
                whole = {path.name: path.read_bytes() for path in out.iterdir()}
                # These folders aren't emptied by a whole render, so a PNG the set doesn't have is no reason to stop.
                (out / "9-old-light.png").write_bytes(b"old")
                self.screen(self.captures / "home-dark.png", (1080, 1920), (200, 60, 30))
                result = self.run_tool("--canvas", canvas, "--only", "home")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.split(), [f"{folder}/2-home-dark.png"])
                self.assertEqual((out / "1-panel-light.png").read_bytes(), whole["1-panel-light.png"], "kept as it was")
                self.assertNotEqual((out / "2-home-dark.png").read_bytes(), whole["2-home-dark.png"])
                self.assertEqual((out / "9-old-light.png").read_bytes(), b"old")
                # A kept image that's missing stops the run before anything is written.
                (out / "1-panel-light.png").unlink()
                written = (out / "2-home-dark.png").read_bytes()
                missing = self.run_tool("--canvas", canvas, "--only", "home")
                self.assertEqual(missing.returncode, 1)
                self.assertIn(f"{folder} lacks 1-panel-light.png: render en whole first", missing.stderr)
                self.assertEqual((out / "2-home-dark.png").read_bytes(), written)

    def test_cjk_fonts_replace_both_faces_and_note_font_sets_the_note(self):
        tool = self.load_tool()
        note, cjk = self.root / "fonts" / "Note.ttf", self.root / "fonts" / "CJK.ttf"
        note.parent.mkdir()
        for copy in (note, cjk):
            shutil.copyfile(FONT, copy)
        self.data["screenshots"]["store"].update({"style": "zine", "noteFont": "fonts/Note.ttf",
                                                  "cjkFonts": {"ja": "fonts/CJK.ttf"}})
        self.write_config()
        config = companion.load(self.root)
        headline, note, cjk = FONT.resolve(), note.resolve(), cjk.resolve()
        real = tool.ImageFont.truetype
        # The zine note is 120 on the 2880-wide canvas, 0.7 of that in a CJK face; this canvas is 1440 wide.
        for language, faces, note_size in (("en", (headline, note), 60), ("ja", (cjk, cjk), 42)):
            with self.subTest(language=language):
                calls = []

                def truetype(font, size):
                    calls.append((Path(font), size))
                    return real(font, size)

                settings = tool.Settings(config, "mac", self.captures, self.root / "out", language)
                with mock.patch.object(tool.ImageFont, "truetype", truetype):
                    settings.compose(self.captions["en"][0])
                # The headline's face first (shrunk to fit), then the note's.
                self.assertEqual({font for font, _ in calls[:-1]}, {faces[0]})
                self.assertEqual(calls[-1], (faces[1], note_size))
        # Without noteFont the note takes the headline's face.
        del self.data["screenshots"]["store"]["noteFont"]
        self.write_config()
        settings = tool.Settings(companion.load(self.root), "mac", self.captures, self.root / "out", "en")
        self.assertEqual((settings.headline_font, settings.note_font, settings.note_size), (headline, headline, 120))

    def test_portrait_screens_line_up_whatever_the_caption(self):
        for language in ("en", "de"):
            for shot in ("panel-light", "home-dark"):
                self.screen(self.root / "build" / "store-captures" / "ios" / "iphone" / language / f"{shot}.png",
                            (1320, 2868))
        for canvas, folder in (("android-phone", "store/android-phone"), ("iphone", "store-listing/apple/iphone")):
            with self.subTest(canvas=canvas):
                out = self.root / folder
                whole = self.run_tool("--canvas", canvas, "--lang", "en", "--lang", "de")
                self.assertEqual(whole.returncode, 0, whole.stderr)
                top = self.screen_top(out / "en" / "1-panel-light.png")
                self.assertEqual(self.screen_top(out / "en" / "2-home-dark.png"), top, "under the short caption too")
                # Alone, the short caption leaves its screen higher: the line is the language's tallest caption's.
                self.assertLess(self.screen_top(out / "de" / "1-home-dark.png"), top)
                # --only renders the short one alone, on the same line.
                (out / "en" / "2-home-dark.png").unlink()
                only = self.run_tool("--canvas", canvas, "--only", "home")
                self.assertEqual(only.returncode, 0, only.stderr)
                self.assertEqual(only.stdout.split(), [f"{folder}/en/2-home-dark.png"])
                self.assertEqual(self.screen_top(out / "en" / "2-home-dark.png"), top)

    def test_ios_names_past_nine_take_two_digits(self):
        tool = self.load_tool()
        config = companion.load(self.root)
        ten = [{"shot": f"s{i}", "headline": ["H"], "note": "N."} for i in range(1, 11)]
        for canvas in ("iphone", "ipad", "duo"):
            names = tool.Settings(config, canvas, Path(), Path(), "en").names(ten)
            self.assertEqual((names[0], names[8], names[9]), ("01-s1-light.png", "09-s9-light.png", "10-s10-light.png"))
            self.assertEqual(tool.Settings(config, canvas, Path(), Path(), "en").names(ten[:9])[0], "1-s1-light.png")
        # The Mac's and Android's keep one.
        for canvas in ("mac", "android-phone"):
            self.assertEqual(tool.Settings(config, canvas, Path(), Path(), "en").names(ten)[0], "1-s1-light.png")


class CaptionWrapTests(unittest.TestCase):
    """store-screenshots.py's line breaking, measured by a fake draw: every character 10 px wide."""

    class Draw:
        @staticmethod
        def textlength(text, font=None):
            return 10 * len(text)

    @classmethod
    def setUpClass(cls):
        if NO_PILLOW:
            raise unittest.SkipTest(NO_PILLOW)
        spec = importlib.util.spec_from_file_location("store_screenshots", TOOLS / "store-screenshots.py")
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def wrap(self, text, width, language):
        return self.tool.wrap(self.Draw(), text, None, width, language)

    def test_latin_and_korean_wrap_at_spaces_balanced(self):
        self.assertEqual(self.wrap("Pick the interval, hours and days.", 250, "en"),
                         ["Pick the interval,", "hours and days."])
        self.assertEqual(self.wrap("간격, 시간, 요일을 고르세요.", 100, "ko"), ["간격, 시간,", "요일을 고르세요."])

    def test_japanese_breaks_at_a_comma_else_after_a_particle(self):
        self.assertEqual(self.wrap("連続記録、週間のふり返り、CSV書き出し。", 130, "ja"),
                         ["連続記録、週間のふり返り、", "CSV書き出し。"])
        # No comma: after the particle that ends a phrase, and never inside a katakana word.
        self.assertEqual(self.wrap("休憩はリマインダーで知らせます", 80, "ja"), ["休憩は", "リマインダーで", "知らせます"])
        self.assertEqual(self.tool.pieces("「はい」。", "ja"), [("「は", ""), ("い」。", "")])

    def test_chinese_keeps_particles_and_spaced_words(self):
        self.assertEqual([piece for piece, _ in self.tool.pieces("CSV 导出的", "zh-Hans")], ["CSV", "导", "出的"])
        self.assertEqual(self.tool.pieces("CSV 导出", "zh-Hans")[1], ("导", " "))

    def test_platform_overrides(self):
        captions = [{"shot": "menu", "note": "Mac", "windows": {"note": "PC"}, "android": {"shot": "home"}}]
        self.assertEqual(self.tool.for_platform(captions, "microsoft")[0]["note"], "PC")
        self.assertEqual(self.tool.for_platform(captions, "android-phone")[0]["shot"], "home")
        self.assertEqual(self.tool.for_platform(captions, "mac"), captions)


class DevIconTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"), "AppKit: macOS only")
    def test_stamps_every_icon(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "Assets.xcassets"
            for size in (32, 128):
                png(catalog / "AppIcon.appiconset" / f"icon_{size}.png", size)
            (catalog / "AppIcon.appiconset" / "Contents.json").write_text('{"images": []}')
            result = subprocess.run(
                ["swift", str(TOOLS / "dev-icon.swift"), str(catalog), "#123456", "#FFFFFF"],
                capture_output=True, encoding="utf8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Wrote 2 icons", result.stdout)
            for size in (32, 128):
                stamped = (catalog / "AppIcon-Dev.appiconset" / f"icon_{size}.png").read_bytes()
                self.assertNotEqual(stamped, (catalog / "AppIcon.appiconset" / f"icon_{size}.png").read_bytes())
            # A fresh catalog gets the Dev set made, starting from AppIcon's Contents.json.
            self.assertEqual((catalog / "AppIcon-Dev.appiconset" / "Contents.json").read_text(), '{"images": []}')


class SharedFilesTests(unittest.TestCase):
    """The tools and skills are shared by every app: none names one, every skill is well formed, every shell script
    parses and every Python tool prints UTF-8. These read every file under tools/, so covering.EVERY runs them for any
    tools/ change."""

    def test_every_shell_script_parses(self):
        # In every folder (tools/windows/vm.sh), but the landing package's installed dependencies, which aren't ours.
        scripts = [script for script in TOOLS.rglob("*.sh") if "node_modules" not in script.relative_to(TOOLS).parts]
        self.assertIn(TOOLS / "windows" / "vm.sh", scripts)
        for script in scripts:
            name = script.relative_to(TOOLS).as_posix()
            result = subprocess.run(["bash", "-n", str(script)], capture_output=True, encoding="utf8")
            self.assertEqual(result.returncode, 0, f"{name}: {result.stderr}")
            self.assertTrue(os.access(script, os.X_OK), f"{name} isn't executable")

    def test_every_python_tool_prints_utf8(self):
        # A cp1252 Windows console can't encode the tools' arrows and ellipses: each sets UTF-8 before it prints.
        for script in TOOLS.rglob("*.py"):
            text = script.read_text("utf8")
            if "tests" in script.parts or '__name__ == "__main__"' not in text:
                continue
            main = text.split('__name__ == "__main__":', 1)[1]
            self.assertRegex("\n".join(main.split("\n")[1:3]), r"utf8_console\(\)|stream\.reconfigure\(",
                             f"{script.relative_to(TOOLS)}: call companion.utf8_console() first under __main__")

    def test_no_app_is_named(self):
        names = re.compile(r"Sunny|sunnysays|Pagliacci|pagliacci|sunflower")
        for path in TOOLS.rglob("*"):
            parts = path.relative_to(TOOLS).parts
            # The landing package's installed dependencies and build output aren't ours.
            if "node_modules" in parts or parts[:2] == ("landing", "dist"):
                continue
            if path.is_file() and "tests" not in parts and "test" not in parts and path.suffix != ".pyc":
                self.assertIsNone(names.search(path.read_text("utf8", errors="replace")), path)

    def test_every_skill_has_frontmatter(self):
        skills = sorted(p.parent.name for p in (TOOLS / "skills").glob("*/SKILL.md"))
        self.assertEqual(skills, ["add-phrase", "add-setting", "conformance", "landing-copy", "localization",
                                  "promote-from-app", "release-android", "release-ios", "release-mac", "release-windows",
                                  "review-invariants", "voice", "windows-port"])
        for name in skills:
            text = (TOOLS / "skills" / name / "SKILL.md").read_text("utf8")
            header = text.split("---", 2)[1]
            self.assertIn(f"name: {name}\n", header)
            self.assertRegex(header, r"description: .{80,}")
        self.assertTrue((TOOLS / "skills" / "review-invariants" / "checklist.md").exists())


if __name__ == "__main__":
    unittest.main()
