#!/usr/bin/env python3
"""Tests for tools/stamps.py: what a shot's stamp holds and when a run of the screenshot tools skips."""

from __future__ import annotations

import io
import json
import plistlib
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stamps  # noqa: E402

TOOL = Path(__file__).resolve().parents[1] / "stamps.py"


def macho(code: bytes, signature: bytes) -> bytes:
    """A little-endian 64-bit Mach-O file: one LC_SEGMENT-ish command, one LC_CODE_SIGNATURE, `code`, `signature`."""
    header = 32
    commands = struct.pack("<II", 0x19, 16) + b"\0" * 8
    data_off = header + 16 + 16 + len(code)
    commands += struct.pack("<IIII", stamps.LC_CODE_SIGNATURE, 16, data_off, len(signature))
    head = struct.pack("<IiiIIIII", 0xFEEDFACF, 0x0100000C, 0, 2, 2, len(commands), 0, 0)
    return head + commands + code + signature


def fat(*slices: bytes) -> bytes:
    """A universal binary of `slices`, each aligned to 16."""
    out = bytearray(struct.pack(">II", 0xCAFEBABE, len(slices)))
    offset = 8 + 20 * len(slices)
    offset += -offset % 16
    body = bytearray()
    for part in slices:
        out += struct.pack(">IIIII", 0x0100000C, 0, offset + len(body), len(part), 4)
        body += part + b"\0" * (-len(part) % 16)
    out += b"\0" * (offset - len(out))
    return bytes(out + body)


class UnsignedTests(unittest.TestCase):
    def test_a_thin_macho_without_its_signature(self):
        self.assertEqual(stamps.unsigned(macho(b"CODE", b"SIG1")), stamps.unsigned(macho(b"CODE", b"SIGNATURE2")))
        self.assertNotEqual(stamps.unsigned(macho(b"CODE", b"SIG1")), stamps.unsigned(macho(b"CODX", b"SIG1")))
        self.assertTrue(stamps.unsigned(macho(b"CODE", b"SIG1")).endswith(b"CODE"))

    def test_each_slice_of_a_universal_one(self):
        one = fat(macho(b"ARM", b"A" * 5), macho(b"X86", b"B" * 5))
        two = fat(macho(b"ARM", b"C" * 5), macho(b"X86", b"D" * 5))
        self.assertNotEqual(one, two)
        self.assertEqual(stamps.unsigned(one), stamps.unsigned(two))
        self.assertNotEqual(stamps.unsigned(one), stamps.unsigned(fat(macho(b"ARM", b"A"), macho(b"X87", b"B"))))

    def test_the_sizes_that_follow_the_signature_s(self):
        def build(signature: bytes) -> bytes:
            size = len(signature)
            commands = struct.pack("<II16sQQQQiiII", 0x19, 72, b"__LINKEDIT", 0x4000, size, 0x4000, size, 1, 1, 0, 0)
            commands += struct.pack("<IIII", stamps.LC_CODE_SIGNATURE, 16, 32 + 72 + 16 + 4, size)
            head = struct.pack("<IiiIIIII", 0xFEEDFACF, 0x0100000C, 0, 2, 2, len(commands), 0, 0)
            return head + commands + b"CODE" + signature

        self.assertNotEqual(build(b"S" * 10)[:200], build(b"S" * 30)[:200])
        self.assertEqual(stamps.unsigned(build(b"S" * 10)), stamps.unsigned(build(b"S" * 30)))

    def test_a_signature_offset_inside_the_header(self):
        data = bytearray(macho(b"CODE", b"SIG"))
        struct.pack_into("<I", data, 32 + 16 + 8, 8)
        self.assertEqual(stamps.unsigned(bytes(data)), bytes(data))

    def test_anything_else_as_it_is(self):
        for data in (b"", b"plain text", b"\xca\xfe\xba\xbe\x00\x03\x00\x34" + b"java class" * 4, b"\xcf\xfa\xed\xfe"):
            self.assertEqual(stamps.unsigned(data), data)


class BundleTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.app = self.root / "Fixture.app"
        contents = self.app / "Contents"
        self.write("Contents/Info.plist", plistlib.dumps({"CFBundleDevelopmentRegion": "en"}))
        self.write("Contents/MacOS/Fixture", macho(b"CODE", b"SIG"))
        self.write("Contents/_CodeSignature/CodeResources", b"seal 1")
        for language in ("en", "de", "fr", "pt", "pt-BR", "Base"):
            self.write(f"Contents/Resources/{language}.lproj/Localizable.strings", f"{language} 1".encode())
        self.write("Contents/Resources/Assets.car", b"art")
        self.assertTrue(contents.is_dir())
        self.out = self.root / "out"
        self.out.mkdir()
        self.work = self.root / "work"
        stamps.bundle_files.cache_clear()

    def write(self, relative: str, data: bytes):
        path = self.app / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        stamps.bundle_files.cache_clear()

    def shoot(self, *names: str):
        for name in names:
            (self.out / name).write_bytes(b"png " + name.encode())


class StampTests(BundleTestCase):
    def test_a_re_signed_build_keeps_its_app_part(self):
        before = stamps.stamp(self.app, "de")
        self.write("Contents/MacOS/Fixture", macho(b"CODE", b"ANOTHER SIGNATURE"))
        self.write("Contents/_CodeSignature/CodeResources", b"seal 2")
        self.assertEqual(stamps.stamp(self.app, "de"), before)
        self.write("Contents/MacOS/Fixture", macho(b"CODX", b"SIG"))
        self.assertNotEqual(stamps.stamp(self.app, "de")["app"], before["app"])

    def test_a_language_s_strings_are_its_own_and_its_fallbacks(self):
        self.assertEqual(stamps.fallbacks(self.app, "pt_BR"), {"pt-br", "pt", "base", "en"})
        before = {language: stamps.stamp(self.app, language) for language in ("en", "de", "fr", "pt-BR")}
        self.write("Contents/Resources/de.lproj/Localizable.strings", b"de 2")
        after = {language: stamps.stamp(self.app, language) for language in before}
        self.assertNotEqual(after["de"]["strings"], before["de"]["strings"])
        self.assertEqual(after["de"]["app"], before["de"]["app"])
        for language in ("en", "fr", "pt-BR"):
            self.assertEqual(after[language], before[language], language)
        self.write("Contents/Resources/pt.lproj/Localizable.strings", b"pt 2")
        self.assertNotEqual(stamps.stamp(self.app, "pt-BR")["strings"], after["pt-BR"]["strings"])
        self.write("Contents/Resources/en.lproj/Localizable.strings", b"en 2")
        self.assertNotEqual(stamps.stamp(self.app, "fr")["strings"], after["fr"]["strings"])

    def test_another_language_into_the_same_folder(self):
        self.write("Contents/Resources/de.lproj/Localizable.strings", b"x")
        self.write("Contents/Resources/fr.lproj/Localizable.strings", b"x")
        bare = self.root / "Bare.app"
        bare.mkdir()
        apk = self.root / "app.apk"
        apk.write_bytes(b"apk")
        for app in (self.app, bare, apk):
            self.assertNotEqual(stamps.stamp(app, "de")["strings"], stamps.stamp(app, "fr")["strings"], app.name)

    def test_the_development_region_from_info_plist(self):
        self.write("Contents/Info.plist", plistlib.dumps({"CFBundleDevelopmentRegion": "de"}))
        self.assertEqual(stamps.fallbacks(self.app, "fr"), {"fr", "base", "de"})

    def test_settings(self):
        self.assertEqual(stamps.stamp(self.app, "en", {"skin": "a"}), stamps.stamp(self.app, "en", {"skin": "a"}))
        self.assertNotEqual(stamps.stamp(self.app, "en", {"skin": "a"})["settings"],
                            stamps.stamp(self.app, "en", {"skin": "b"})["settings"])

    def test_no_app(self):
        with self.assertRaises(FileNotFoundError):
            stamps.stamp(self.root / "Missing.app", "en")

    def test_android_strings_are_scoped_by_resource_and_language(self):
        apk = self.root / "app.apk"
        dump = ('Binary APK\nPackage name=test id=7f\n  type string id=01 entryCount=2\n'
                '    resource 0x7f010001 string/hello\n      () "Hello"\n      (de) "Hallo"\n      (pt-rBR) "Oi"\n'
                '    resource 0x7f010002 string/title\n      (de) "Titel"\n      (zh-rCN) "中文"\n      (iw) "תפריט"\n')

        def build(values, dex="code"):
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("classes.dex", dex)
                archive.writestr("resources.arsc", values)
            result = subprocess.CompletedProcess([], 0, stdout=values, stderr="")
            with mock.patch.object(stamps, "_aapt2", return_value="aapt2"), \
                    mock.patch.object(stamps.subprocess, "run", return_value=result) as tool:
                found = {lang: stamps.stamp(apk, lang) for lang in ("de", "en", "pt-BR", "zh-Hans", "he")}
                self.assertEqual(tool.call_count, 1, "dump once per build")
                return found

        first = build(dump)
        for old, language in (("Hallo", "de"), ("Oi", "pt-BR"), ("中文", "zh-Hans"), ("תפריט", "he")):
            changed = build(dump.replace(old, "edited"))
            self.assertEqual([lang for lang in first if changed[lang] != first[lang]], [language])
            self.assertEqual(changed[language]["app"], first[language]["app"])
        for changed in (build(dump.replace("Hello", "Hi")), build(dump.replace("0x7f010001", "0x7f010003")),
                        build(dump, "code 2"), build("unknown dump format")):
            self.assertTrue(all(changed[lang]["app"] != first[lang]["app"] for lang in first))

    def test_unavailable_android_tools_fall_back_to_the_whole_resource_table(self):
        with mock.patch.object(stamps, "_aapt2", return_value=None):
            self.assertIsNone(stamps._apk_resources(self.root / "test.apk", 1, 2, 3))
        with mock.patch.object(stamps, "_aapt2", return_value="missing"), \
                mock.patch.object(stamps.subprocess, "run", side_effect=OSError):
            self.assertIsNone(stamps._apk_resources(self.root / "test.apk", 1, 2, 4))
        self.assertIsNone(stamps._resources("Binary APK\nPackage name=test\n  unrecognized\n"))

    def test_an_apk_without_its_signature(self):
        apk = self.root / "app.apk"

        def build(arsc: bytes, signature: bytes):
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("classes.dex", b"dex")
                archive.writestr("resources.arsc", arsc)
                archive.writestr("META-INF/CERT.RSA", signature)
            return stamps.stamp(apk, "de")

        first = build(b"strings 1", b"sig 1")
        self.assertEqual(build(b"strings 1", b"sig 2"), first)
        self.assertNotEqual(build(b"strings 2", b"sig 2")["app"], first["app"])
        apk.write_bytes(b"not a zip")
        self.assertEqual(stamps.stamp(apk, "de")["app"], stamps.hashlib.sha256(b"not a zip").hexdigest())


class CheckTests(BundleTestCase):
    def check(self, language="de", select="", force=False, settings=None):
        return stamps.check(self.out, self.work, stamps.stamp(self.app, language, settings), select, language, force)

    def record(self, *names, language="de", select="", settings=None):
        stamps.record(self.out, self.work, stamps.stamp(self.app, language, settings), list(names), select)

    def test_first_render_then_skipped(self):
        self.assertEqual(self.check(), (False, "no earlier render"))
        self.shoot("home.png", "settings.png")
        self.record("home.png", str(self.out / "settings.png"))
        fresh, why = self.check()
        self.assertTrue(fresh)
        self.assertRegex(why, r"^2 shot\(s\) unchanged since \d{4}-\d\d-\d\d \d\d:\d\d$")
        self.assertEqual(self.check(force=True), (False, "--force"))

    def test_why_it_renders(self):
        self.shoot("home.png")
        self.record("home.png", settings={"skin": "a"})
        self.assertTrue(self.check(settings={"skin": "a"})[0])
        self.assertEqual(self.check(settings={"skin": "b"}), (False, "the settings changed"))
        self.assertEqual(self.check(select="only=home", settings={"skin": "a"}),
                         (False, "no earlier render with these settings"))
        self.write("Contents/Resources/de.lproj/Localizable.strings", b"de 2")
        self.assertEqual(self.check(settings={"skin": "a"}), (False, "the de strings changed"))
        self.record("home.png", settings={"skin": "a"})
        self.write("Contents/Resources/Assets.car", b"new art")
        self.assertEqual(self.check(settings={"skin": "a"}), (False, "the app changed"))
        self.record("home.png", settings={"skin": "a"})
        (self.out / "home.png").write_bytes(b"edited")
        self.assertEqual(self.check(settings={"skin": "a"}), (False, "home.png changed since its render"))
        (self.out / "home.png").unlink()
        self.assertEqual(self.check(settings={"skin": "a"}), (False, "home.png is missing"))

    def test_a_failed_retry_invalidates_only_overlapping_selections(self):
        self.shoot("home.png", "next.png")
        self.record("home.png", "next.png")
        self.record("home.png", select="home")
        self.record("next.png", select="next")
        stamps.begin(self.out, self.work, stamps.stamp(self.app, "de"), "home", "de", True)
        self.assertFalse(self.check()[0])
        self.assertFalse(self.check(select="home")[0])
        self.assertTrue(self.check(select="next")[0])

    def test_each_selection_and_language_on_its_own(self):
        self.shoot("home.png", "settings.png")
        self.record("home.png", select="only=home")
        self.record("home.png", "settings.png", select="only=")
        self.assertTrue(self.check(select="only=home")[0])
        self.assertTrue(self.check(select="only=")[0])
        self.assertEqual(self.check(language="fr", select="only=home"), (False, "the fr strings changed"))

    def test_the_stamps_live_in_the_work_dir_not_beside_the_shots(self):
        self.shoot("home.png")
        self.record("home.png")
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), ["home.png"])
        stored = json.loads(stamps.store(self.out, self.work).read_text("utf8"))
        self.assertEqual(stored["runs"], {"": ["home.png"]})
        self.assertEqual(stored["out"], str(self.out.resolve()))
        stamps.store(self.out, self.work).write_text("not json", "utf8")
        self.assertEqual(self.check(), (False, "no earlier render"))

    def test_only_shots_on_disk_are_recorded(self):
        self.shoot("home.png")
        self.record("home.png", "gone.png")
        self.assertTrue(self.check()[0])


class CommandTests(BundleTestCase):
    def run_tool(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-I", str(TOOL), *args, "--work-dir", str(self.work)],
                              capture_output=True, encoding="utf8")

    def test_check_and_record(self):
        common = [str(self.out), str(self.app), "de", "--select", "only=", "--setting", "skin=a"]
        first = self.run_tool("check", *common)
        self.assertEqual((first.returncode, first.stdout), (1, "de: rendering, no earlier render\n"))
        self.shoot("home.png")
        self.assertEqual(self.run_tool("record", *common, "home.png").returncode, 0)
        second = self.run_tool("check", *common)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertRegex(second.stdout, r"^de: skipped, 1 shot\(s\) unchanged since .+ \(--force renders it\)\n$")
        forced = self.run_tool("check", *common, "--force")
        self.assertEqual((forced.returncode, forced.stdout), (1, "de: rendering, --force\n"))
        other = self.run_tool("check", *common[:-1], "skin=b")
        self.assertEqual((other.returncode, other.stdout), (1, "de: rendering, the settings changed\n"))

    def test_no_app(self):
        result = self.run_tool("check", str(self.out), str(self.root / "Missing.app"), "de")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no built app at", result.stderr)

    def test_the_pending_list_contains_only_missing_or_edited_files(self):
        common = [str(self.out), str(self.app), "de"]
        self.shoot("first-light.png", "next-dark.png")
        self.run_tool("record", *common, "first-light.png", "next-dark.png").check_returncode()
        self.assertEqual(self.run_tool("check", *common, "--pending").returncode, 2)
        (self.out / "next-dark.png").unlink()
        pending = self.run_tool("check", *common, "--begin", "--pending")
        self.assertEqual((pending.returncode, pending.stdout), (1, "next-dark.png\n"))
        self.assertIn("skipped 1 unchanged shot(s)", pending.stderr)
        self.assertEqual(self.run_tool("check", *common, "--begin", "--pending").stdout, "", "failure retries all")

    def test_a_failed_forced_retry_cannot_skip_next_time(self):
        common = [str(self.out), str(self.app), "de"]
        self.shoot("home.png")
        self.assertEqual(self.run_tool("record", *common, "home.png").returncode, 0)
        self.assertEqual(self.run_tool("check", *common, "--begin").returncode, 0)
        self.assertEqual(self.run_tool("check", *common, "--begin", "--force").returncode, 1)
        self.assertIn("no earlier render", self.run_tool("check", *common).stdout)

    def test_main_in_process(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = stamps.main(["check", str(self.out), str(self.app), "en", "--work-dir", str(self.work)])
        self.assertEqual((code, out.getvalue()), (1, "en: rendering, no earlier render\n"))


if __name__ == "__main__":
    unittest.main()
