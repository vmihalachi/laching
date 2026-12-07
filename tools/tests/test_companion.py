#!/usr/bin/env python3
"""Tests for tools/companion.py: finding the root, the schema, the lookups and the CLI."""

from __future__ import annotations

import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import companion  # noqa: E402
from support import FIXTURE_APP, HERE, REPO, fixture_app  # noqa: E402

PAGLIACCI = REPO.parent / "pagliacci" / "companion.json"
MYBACKHURTS = REPO.parent / "mybackhurts" / "companion.json"
SUNNYSAYS = REPO.parent / "sunnysays" / "companion.json"


class SchemaTests(unittest.TestCase):
    def check(self, path: Path) -> list[str]:
        data = json.loads(path.read_text("utf8"))
        return companion.validate(data) + companion.consistency(data)

    def test_the_fixture_app_and_the_example_validate(self):
        self.assertEqual(self.check(FIXTURE_APP / "companion.json"), [])
        self.assertEqual(self.check(HERE / "example.companion.json"), [])

    @unittest.skipUnless(PAGLIACCI.exists(), "../pagliacci isn't checked out next to laching")
    def test_pagliacci_validates(self):
        self.assertEqual(self.check(PAGLIACCI), [])

    @unittest.skipUnless(SUNNYSAYS.exists(), "../sunnysays isn't checked out next to laching")
    def test_sunnysays_validates(self):
        self.assertEqual(self.check(SUNNYSAYS), [])

    @unittest.skipUnless(MYBACKHURTS.exists(), "../mybackhurts isn't checked out next to laching")
    def test_mybackhurts_validates(self):
        # Its store.microsoft takes the one shape (shots, publisher) when it moves to 0.18, which `companion.py conform`
        # reports until then, and its own hooks.slow check gets a `ran` (or goes) with the release that asks for one;
        # the rest validates as it is.
        problems = [p for p in self.check(MYBACKHURTS) if not p.startswith(("store.microsoft", "hooks.slow["))]
        self.assertEqual(problems, [])

    def test_an_app_without_a_core_package(self):
        data = json.loads((FIXTURE_APP / "companion.json").read_text("utf8"))
        del data["mac"]["core"], data["mac"]["coreModule"], data["conformance"]
        self.assertEqual(companion.validate(data), [])
        names = companion.derived(companion.Config(data, FIXTURE_APP))
        self.assertEqual((names["MAC_CORE"], names["RE_PURE"], names["RE_COREPKG"]), ("", "^$a", "^$a"))

    def test_a_packages_ceiling_is_a_number_of_mb(self):
        # windows.release.maxMB, which store-release.ps1, the Windows workflows and vm.sh smoke pass to
        # smoke-package.ps1 -CheckOnly -MaxMB; 0 is none, below 0 is refused here and by those tools.
        data = json.loads((FIXTURE_APP / "companion.json").read_text("utf8"))
        for good in (40, 40.5, 0):
            data["windows"]["release"] = {"maxMB": good}
            self.assertEqual(companion.validate(data), [], good)
        for bad in ("40", True, [40]):
            data["windows"]["release"] = {"maxMB": bad}
            self.assertEqual(companion.validate(data),
                             [f"windows.release.maxMB: expected number, got {type(bad).__name__}"])
        for below in (-1, -0.5):
            data["windows"]["release"] = {"maxMB": below}
            self.assertEqual(companion.validate(data), [f"windows.release.maxMB: {below} is below the minimum 0"])

    def test_a_minimum_and_an_items_ceiling_hold(self):
        schema = {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 1, "maxItems": 2}
        self.assertEqual(companion.validate([1, 2], schema), [])
        self.assertEqual(companion.validate([0], schema), ["[0]: 0 is below the minimum 1"])
        self.assertEqual(companion.validate([1, 2, 3], schema), ["(root): takes at most 2 items"])
        self.assertEqual(companion.validate([], schema), ["(root): needs at least 1 items"])

    def test_problems_are_named(self):
        data = json.loads((FIXTURE_APP / "companion.json").read_text("utf8"))
        data["mac"]["scheme"] = 5
        data["characters"] = {"design": "d", "mode": "pixels"}
        data["nonsense"] = 1
        del data["l10n"]
        data["voice"]["defaultVoice"] = "mime"
        problems = companion.validate(data) + companion.consistency(data)
        joined = "\n".join(problems)
        for needle in ("scheme", "'pixels' is not one of", "unknown key nonsense", "missing l10n", "defaultVoice"):
            self.assertIn(needle, joined)

    def test_a_slow_check_of_the_apps_own_says_which_commands_run_it(self):
        """The Stop hook counts a slow check as run from verify.sh's note of the checks that passed and from the
        commands the agent ran: one that isn't built in has only its `ran` to be recognized by."""
        data = json.loads((FIXTURE_APP / "companion.json").read_text("utf8"))
        data["hooks"]["slow"] = [
            {"name": "winui-build", "paths": "^windows/"},  # a built-in check with other paths
            {"name": "app-build", "paths": "^windows/Fixture\\.App/", "label": "the app builds",
             "ran": "\\bdotnet\\s+build\\b"},
        ]
        self.assertEqual(companion.validate(data) + companion.consistency(data), [])
        data["hooks"]["slow"].append({"name": "android-test", "paths": "^android/core/", "label": "the core's tests"})
        problems = companion.validate(data) + companion.consistency(data)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("hooks.slow[2] (android-test) needs `ran`", problems[0])

    def test_nullable_sections(self):
        data = json.loads((FIXTURE_APP / "companion.json").read_text("utf8"))
        self.assertIsNone(data["fonts"])
        data["fonts"] = {"out": "x"}
        self.assertIn("fonts: missing family", "\n".join(companion.validate(data)))


class LookupTests(unittest.TestCase):
    def test_root_from_the_environment_and_from_below(self):
        with fixture_app() as root:
            self.assertEqual(companion.find_root(), root)
            os.environ.pop("COMPANION_ROOT")
            self.assertEqual(companion.find_root(root / "macos" / "Fixture"), root)
            os.environ["COMPANION_ROOT"] = str(root)

    def test_no_root(self):
        with tempfile.TemporaryDirectory() as temp:
            previous = os.environ.pop("COMPANION_ROOT", None)
            try:
                with self.assertRaises(companion.ConfigError):
                    companion.find_root(Path(temp))
            finally:
                if previous:
                    os.environ["COMPANION_ROOT"] = previous

    def test_get_and_path(self):
        with fixture_app() as root:
            config = companion.load()
            self.assertEqual(config.get("mac.scheme"), "Fixture")
            self.assertEqual(config.get("voice.voices"), ["clown"])
            self.assertIsNone(config.get("fonts"))
            self.assertIsNone(config.get("l10n.plist"))
            self.assertEqual(config.get("mac.nothing", "x"), "x")
            self.assertEqual(config.path("l10n.catalog"), root / "macos/Fixture/Resources/Localizable.xcstrings")
            self.assertEqual(config.path("app", base="mac.dir"), None)
            self.assertEqual(config.path("mac.app", base="mac.dir"), root / "macos" / "Fixture")
            self.assertEqual(config.phrases_file, root / "conformance" / "phrases.json")
            self.assertEqual(config.languages, ["en", "it", "de"])
            with self.assertRaises(companion.ConfigError):
                config.require("fonts.out")

    def test_cli(self):
        with fixture_app() as root:
            for argv, expected in (
                (["get", "mac.scheme"], "Fixture"),
                (["get", "languages.all"], '["en", "it", "de"]'),
                (["path", "voice.dir"], str(root / "voices")),
                (["root"], str(root)),
            ):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(companion.main(argv), 0)
                self.assertEqual(out.getvalue().strip(), expected)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(companion.main(["get", "fonts"]), 1)
                self.assertEqual(companion.main(["validate"]), 0)

    def test_env_paths_and_patterns(self):
        with fixture_app():
            names = companion.derived(companion.load())
            self.assertEqual(names["MAC_CORE"], "macos/FixtureCore")
            self.assertEqual(names["WINDOWS_STRINGS"], "windows/Fixture.App/Strings")
            self.assertEqual(names["RE_LANDING"], "^$a", "no landing page: a pattern nothing matches")
            self.assertEqual(names["RE_STYLE"], "^$a", "no l10n.styleDir: l10n-style.py never runs")
            self.assertRegex("macos/FixtureTests/AppTests.swift", names["RE_SWIFT"])
            self.assertRegex("macos/project.yml", names["RE_SWIFT"])
            self.assertNotRegex("macos/FixtureCore/Sources/A.swift", names["RE_SWIFT"])
            self.assertRegex("windows/Fixture.Core.Tests/A.cs", names["RE_WINDOWS_CORE"])
            self.assertNotRegex("windows/FixtureXCore/A.cs", names["RE_WINDOWS_CORE"], "the dot is literal")
            for path in ("windows/Directory.Packages.props", "windows/global.json"):
                self.assertRegex(path, names["RE_WINDOWS_CORE"], "a bump moves the Laching.* versions")
            self.assertNotRegex("windows/Fixture.App/App.xaml.cs", names["RE_WINDOWS_CORE"])
            self.assertEqual(names["WINDOWS_APP_TESTS"], "Fixture.App.Tests")
            self.assertEqual(names["WINDOWS_ASSETS"], "windows/Fixture.App/Assets")
            for path in ("windows/Fixture.App/App/AppModel.cs", "windows/Fixture.App.Tests/AppModelTests.cs"):
                self.assertRegex(path, names["RE_WINDOWS_APP_TESTS"])
            self.assertNotRegex("windows/Fixture.Core/A.cs", names["RE_WINDOWS_APP_TESTS"])
            self.assertRegex("windows/Directory.Packages.props", names["RE_WINDOWS_APP_TESTS"], "a bump moves the versions")
            # The WinUI build: the app, the core it references, the shared build settings and the SDK pin.
            for path in ("windows/Fixture.App/App.xaml", "windows/Fixture.Core/A.cs", "windows/Directory.Build.props",
                         "windows/Directory.Packages.props", "windows/global.json"):
                self.assertRegex(path, names["RE_WINDOWS_BUILD"])
            self.assertNotRegex("windows/Fixture.Core.Tests/A.cs", names["RE_WINDOWS_BUILD"])
            for path in ("macos/Fixture/Resources/AppIcon.png", "macos/Fixture/Resources/AppIcon-Dev.png",
                         "windows/Fixture.App/Assets/StoreLogo.scale-100.png"):
                self.assertRegex(path, names["RE_WINDOWS_ASSETS"])
            self.assertNotRegex("macos/Fixture/Resources/AppIcon.png.bak", names["RE_WINDOWS_ASSETS"])
            for path in ("macos/scripts/sounds.py", "macos/Fixture/Resources/Sounds/blip.wav", "laching"):
                self.assertRegex(path, names["RE_SOUNDS"])
            self.assertNotRegex("macos/Fixture/Resources/Sounds/README.md", names["RE_SOUNDS"])
            self.assertEqual(names["RE_CHARACTERS"], "^$a", "no characters section")
            for path in ("macos/Fixture/A.swift", "macos/FixtureCore/Sources/FixtureCore/A.swift", "companion.json",
                         "laching", "macos/Fixture/Resources/Localizable.xcstrings"):
                self.assertRegex(path, names["RE_STRINGS"])
            for path in ("macos/FixtureTests/AppTests.swift", "macos/FixtureCore/Tests/A.swift"):
                self.assertNotRegex(path, names["RE_STRINGS"], "tests show no text")
            self.assertRegex("conformance/phrases.json", names["RE_PHRASES"])

    def test_env_stops_on_a_folder_that_links_out_of_the_root(self):
        """A folder companion.json names that is a symlink out of the root (a voices repository cloned beside the app)
        stops `env` with a message naming the key and where it leads, as load does on a bad file, not a traceback."""
        with fixture_app() as root:
            outside = root.parent / "voices-repo"
            (outside / "Voice").mkdir(parents=True)
            try:
                (root / "voices").symlink_to(outside, target_is_directory=True)
            except OSError as error:  # Windows without the symlink privilege
                self.skipTest(f"no symlink: {error}")
            with redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as stop:
                companion.main(["env"])
            self.assertEqual(out.getvalue(), "", "no half-printed names for the shell to read")
            message = str(stop.exception.code)
            self.assertTrue(message.startswith("companion: "), message)
            self.assertIn("voice.dir (voices) is a symlink out of the root", message)
            self.assertIn(str(outside), message)

    def test_an_app_split_across_folders(self):
        # mac.format names the app's sources when they live beside mac.app (shared and platform folders).
        with fixture_app() as root:
            manifest = root / "companion.json"
            data = json.loads(manifest.read_text("utf8"))
            data["mac"]["format"] = ["Shared", "macOS/", "iOS", "FixtureCore", "FixtureCore/Tests", "Package.swift"]
            manifest.write_text(json.dumps(data), "utf8")
            (root / "conformance" / "phrases.json").unlink()
            names = companion.derived(companion.load())
            for path in ("macos/Shared/A.swift", "macos/macOS/B.swift", "macos/iOS/C.swift", "macos/FixtureTests/T.swift"):
                self.assertRegex(path, names["RE_SWIFT"])
                self.assertEqual(bool(re.search(names["RE_STRINGS"], path)), "Tests" not in path, path)
            for path in ("macos/FixtureCore/Sources/A.swift", "macos/FixtureCore/Tests/T.swift", "macos/Package.swift"):
                self.assertNotRegex(path, names["RE_SWIFT"], "the core package is swift test's")
            self.assertEqual(names["RE_PHRASES"], "^$a", "no phrase bank")

    def test_style_patterns(self):
        # Every file l10n-style.py reads, the guides and rules, the pin: what sends a change to it.
        with fixture_app() as root:
            manifest = root / "companion.json"
            data = json.loads(manifest.read_text("utf8"))
            data["l10n"].update({
                "styleDir": "macos/scripts/l10n-style", "textFiles": ["macos/scripts/film-captions.json"],
                "legalPages": ["site/{lang:lower}/privacy/index.html", "site/terms.{lang}.html"],
            })
            data["screenshots"]["store"] = {"captions": "macos/scripts/store-captions.json", "out": "store-listing/shots"}
            manifest.write_text(json.dumps(data), "utf8")
            pattern = companion.derived(companion.load())["RE_STYLE"]
            for path in ("macos/scripts/l10n-style/de.md", "macos/scripts/l10n-style/rules.json",
                         "macos/Fixture/Resources/Localizable.xcstrings", "store-listing/de.md",
                         "macos/scripts/film-captions.json", "macos/scripts/store-captions.json",
                         "site/pt-br/privacy/index.html", "site/terms.pt-BR.html", "companion.json", "laching"):
                self.assertRegex(path, pattern)
            for path in ("macos/scripts/l10n-rules.md", "store-listing/shots/de.png", "site/pt-br/index.html",
                         "site/a/b/privacy/index.html", "macos/scripts/film-captionsXjson", "macos/Fixture/A.swift"):
                self.assertNotRegex(path, pattern)

    def test_character_paths_and_patterns(self):
        with fixture_app() as root:
            manifest = root / "companion.json"
            data = json.loads(manifest.read_text("utf8"))
            data["characters"] = {"design": "design/characters", "swiftOut": "macos/FixtureCore/Sources/FixtureCore/Art",
                                  "assets": "macos/Fixture/Characters", "paletteFile": "design/palette.json"}
            manifest.write_text(json.dumps(data), "utf8")
            names = companion.derived(companion.load())
            self.assertEqual(names["CHARACTERS_ASSETS"], "", "a vector app's assets aren't character.py's")
            for path in ("design/characters/tiny/body.svg", "design/palette.json", "conformance/characters/tiny.json",
                         "macos/FixtureCore/Sources/FixtureCore/Art/TinyArt.swift", "laching"):
                self.assertRegex(path, names["RE_CHARACTERS"])
            for path in ("macos/FixtureCore/Sources/FixtureCore/Art/Pose.swift", "conformance/phrases.json",
                         "macos/Fixture/Characters/tiny.face.imageset/Contents.json"):
                self.assertNotRegex(path, names["RE_CHARACTERS"])
            data["characters"]["mode"] = "raster"
            manifest.write_text(json.dumps(data), "utf8")
            names = companion.derived(companion.load())
            self.assertEqual(names["CHARACTERS_ASSETS"], "macos/Fixture/Characters")
            self.assertRegex("macos/Fixture/Characters/tiny.face.imageset/Contents.json", names["RE_CHARACTERS"])

    def test_android_names_and_patterns(self):
        with fixture_app() as root:
            names = companion.derived(companion.load())
            self.assertEqual(names["ANDROID_DIR"], "", "no Android app")
            self.assertEqual(names["RE_ANDROID_CORE"], "^$a")
            manifest = root / "companion.json"
            data = json.loads(manifest.read_text("utf8"))
            data["android"] = {"dir": "android", "strings": "android/app/src/main/res"}
            data["hooks"]["androidUI"] = "^android/app/src/main/kotlin/app/fixture/ui/"
            self.assertEqual(companion.validate(data), [])
            manifest.write_text(json.dumps(data), "utf8")
            names = companion.derived(companion.load())
            self.assertEqual(names["ANDROID_DIR"], "android")
            self.assertEqual((names["ANDROID_CORE"], names["ANDROID_APP"]), ("core", "app"), "the defaults")
            self.assertEqual(names["ANDROID_APP_ID"], "app.fixture", "bundleId by default")
            self.assertEqual(names["ANDROID_DEV_APP_ID"], "app.fixture.dev")
            self.assertEqual(names["ANDROID_STRINGS"], "android/app/src/main/res")
            for file in ("android/core/src/main/kotlin/A.kt", "conformance/scheduler/a.json", "laching"):
                self.assertRegex(file, names["RE_ANDROID_CORE"], "the core builds against the submodule's kotlin/")
            self.assertNotRegex("android/app/src/main/kotlin/A.kt", names["RE_ANDROID_CORE"])
            self.assertRegex("android/app/src/main/kotlin/A.kt", names["RE_ANDROID_APP"])
            for file in ("android/build.gradle.kts", "android/core/src/main/kotlin/A.kt"):
                self.assertRegex(file, names["RE_KOTLIN"])
            self.assertNotRegex("android/gradle.properties", names["RE_KOTLIN"])

    def test_the_paths_an_app_gives_a_built_in_slow_check_reach_verify(self):
        """verify.sh runs a built-in slow check for its own paths and for those `hooks.slow` gives it, so what the Stop
        hook reminds of is what the script it names runs. `companion.py slow` matches them as the hook does, as Python
        regular expressions: an app's pattern may hold a lookahead, which `grep -E` can't read. Nothing for a side the
        app doesn't have, nor for the app's own checks."""
        data = json.loads((FIXTURE_APP / "companion.json").read_text("utf8"))
        sources, guide = "macos/FixtureCore/Sources/FixtureCore/A.swift", "macos/FixtureCore/Sources/README.md"
        self.assertEqual(companion.slow_asked(companion.Config(data, FIXTURE_APP), [sources]), [], "no hooks.slow")
        for default in companion.SLOW_CHECKS.values():
            self.assertIn(default, companion.derived(companion.Config(data, FIXTURE_APP)))
        data["hooks"]["slow"] = [
            {"name": "xcodebuild-test", "paths": r"^(?!.*\.(?i:md|markdown)$)(?:^macos/FixtureCore/Sources/)"},
            {"name": "swift-test", "paths": "^scripts/"},
            {"name": "landing-build", "paths": "^landing/|^macos/"},  # the fixture app has no landing page
            {"name": "app-build", "paths": "^macos/", "ran": "\\bdotnet\\s+build\\b"},  # the app's own check
        ]
        config = companion.Config(data, FIXTURE_APP)
        self.assertEqual(companion.slow_asked(config, [sources]), ["xcodebuild-test"])
        self.assertEqual(companion.slow_asked(config, [guide, "README.md"]), [], "the lookahead leaves the guide out")
        self.assertEqual(companion.slow_asked(config, ["scripts/build.sh", guide, sources]),
                         ["xcodebuild-test", "swift-test"])
        self.assertEqual(companion.slow_asked(config, []), [])
        with fixture_app() as root:
            (root / "companion.json").write_text(json.dumps(data), "utf8")
            for argv, stdin, expected in (
                (["slow", sources], "", "xcodebuild-test"),
                (["slow"], f"{guide}\nscripts/build.sh\n", "swift-test"),
                (["slow"], "\n", ""),
            ):
                out = io.StringIO()
                with redirect_stdout(out), mock.patch("sys.stdin", io.StringIO(stdin)):
                    self.assertEqual(companion.main(argv), 0)
                self.assertEqual(out.getvalue().strip(), expected)
            data["hooks"]["slow"][0]["paths"] = "^macos/(unclosed"
            (root / "companion.json").write_text(json.dumps(data), "utf8")
            with redirect_stderr(io.StringIO()) as problem, self.assertRaises(SystemExit) as stopped:
                companion.main(["slow", sources])
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn("hooks.slow (xcodebuild-test)", problem.getvalue())

    def test_pins_agree_and_disagree(self):
        with fixture_app() as root:
            config = companion.load()
            found = dict(companion.pins(config))
            self.assertEqual(found["macos/FixtureCore/Package.swift"], "0.5.0")
            self.assertEqual(found["macos/project.yml"], "0.5.0")
            self.assertEqual(found["windows/Fixture.Core/Fixture.Core.csproj Laching.Companion"], "0.5.0")
            self.assertTrue(companion.pins_agree(list(found.items())))
            csproj = root / "windows/Fixture.Core/Fixture.Core.csproj"
            csproj.write_text(csproj.read_text("utf8").replace('Laching.Core" Version="0.5.0"', 'Laching.Core" Version="0.4.0"'), "utf8")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(companion.main(["pins"]), 1)
            self.assertIn("must be the same everywhere", out.getvalue())
            self.assertIn("0.4.0", out.getvalue())
            spec = root / "macos/project.yml"
            spec.write_text(spec.read_text("utf8").replace("exactVersion: 0.5.0", "path: ../laching"), "utf8")
            self.assertIn(("macos/project.yml", "(not pinned to a version)"), companion.pins(config))

    def test_an_invalid_file_stops_the_tools(self):
        with fixture_app() as root:
            data = json.loads((root / "companion.json").read_text("utf8"))
            del data["mac"]
            (root / "companion.json").write_text(json.dumps(data), "utf8")
            with self.assertRaises(SystemExit) as stop:
                companion.load()
            self.assertIn("missing mac", str(stop.exception.code))


if __name__ == "__main__":
    unittest.main()
