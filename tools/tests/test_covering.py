"""covering.py's map from changed files to the tests that cover them, run.py's choice of Python, and verify.sh --fast
running only the covering tests."""

from __future__ import annotations

import ast
import functools
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from fnmatch import fnmatchcase
from pathlib import Path
from unittest import mock

from support import BASH, NO_SHEBANG, NO_SHELL, REPO, WINDOWS, git

import covering  # noqa: E402
import run  # noqa: E402

HERE = Path(__file__).resolve().parent


@functools.cache
def classes(text: str) -> tuple[tuple[int, int, str], ...]:
    """Each module-level class's first and last line (from 1) and its name, as the parser sees them: a column-0 line
    inside a triple-quoted string doesn't end a class, and `class X(` inside one starts none."""
    return tuple((node.lineno, node.end_lineno, node.name) for node in ast.parse(text).body
                 if isinstance(node, ast.ClassDef))


def owner(text: str, at: int) -> str | None:
    """The module-level class whose body holds `text[at]`, or None at the module's level."""
    line = text.count("\n", 0, at) + 1
    return next((name for first, last, name in classes(text) if first <= line <= last), None)


class CoveringTests(unittest.TestCase):
    def test_a_tool_runs_its_own_tests_and_the_shared_files_check(self):
        self.assertEqual(covering.covering(["tools/l10n.py"]), ["test_l10n", "test_l10n_style", "test_scripts.SharedFilesTests"],
                         "its own and those of the tool that imports it")
        self.assertEqual(covering.covering(["tools/windows/vm.py"]), ["test_scripts.SharedFilesTests", "test_vm"])
        self.assertEqual(covering.covering(["tools/store/push.py", "tools/store/listing.py"]),
                         ["test_l10n_style", "test_push_google", "test_push_microsoft", "test_review",
                          "test_scripts.SharedFilesTests", "test_store"])
        self.assertEqual(covering.covering(["tools/store/push.py"]),
                         ["test_push_google", "test_push_microsoft", "test_review", "test_scripts.SharedFilesTests", "test_store"])
        self.assertEqual(covering.covering(["tools/windows/ci-package.ps1"]), ["test_scripts.SharedFilesTests", "test_windows"])
        self.assertEqual(covering.covering(["tools/landing/src/index.ts"]), ["test_scripts.SharedFilesTests"])
        self.assertEqual(covering.covering(["Tests/Fixtures/characters/fixture/body.svg"]), ["test_character"])

    def test_the_release_and_check_scripts_run_the_tests_that_run_them(self):
        self.assertEqual(covering.covering(["scripts/release.sh"]), ["test_release"])
        self.assertEqual(covering.covering([".github/workflows/release.yml"]), ["test_release", "test_windows"])
        self.assertEqual(covering.covering(["scripts/verify.sh"]),
                         ["test_covering", "test_release", "test_scripts.LachingVerifyTests"])
        self.assertEqual(covering.covering(["scripts/fixture-art.sh"]), ["test_character"])

    def test_a_test_file_covers_itself_and_the_whole_module_wins(self):
        self.assertEqual(covering.covering(["tools/tests/test_vm.py"]), ["test_scripts.SharedFilesTests", "test_vm"])
        self.assertEqual(covering.covering(["tools/tests/test_scripts.py", "tools/voice.py"]), ["test_scripts", "test_voice"])

    def test_a_shared_or_unknown_file_runs_them_all(self):
        for path in ("tools/companion.py", "tools/companion.schema.json", "tools/verify-lib.sh", "tools/tests/run.py",
                     "tools/tests/support.py", "tools/tests/fixture-app/companion.json", "tools/new-tool.py",
                     "tools/tests/helpers.py"):
            self.assertIs(covering.covering(["tools/l10n.py", path]), covering.ALL, path)

    def test_every_tracked_tools_file_is_mapped_or_shared(self):
        listed = subprocess.run(["git", "ls-files", "--", "tools", "Tests/Fixtures"], cwd=REPO, capture_output=True,
                                encoding="utf8")
        if listed.returncode:
            self.skipTest("not a git checkout")
        for path in listed.stdout.splitlines():
            shared = any(fnmatchcase(path, pattern) for pattern in covering.SHARED)
            self.assertEqual(covering.covering([path]) is covering.ALL, shared,
                             f"{path}: map it in covering.COVERS, or list it in covering.SHARED")

    def test_every_named_test_exists(self):
        names = {name for tests in covering.COVERS.values() for name in tests} | set(covering.EVERY)
        for name in sorted(names):
            module, _, case = name.partition(".")
            path = HERE / f"{module}.py"
            self.assertTrue(path.is_file(), name)
            if case:
                self.assertIn(f"class {case}(", path.read_text("utf8"), name)

    def test_every_file_mapped_outside_tools_reaches_the_tools_tests(self):
        # Whether the tools tests run at all is up to verify.sh's tools= pattern and tools.yml's paths: a COVERS entry
        # outside tools/ that either one leaves out is never reached.
        script = (REPO / "scripts/verify.sh").read_text("utf8")
        pattern = re.compile("".join(re.findall(r"^tools\+?='([^']*)'$", script, re.M)))
        self.assertTrue(pattern.pattern.startswith("^tools/"), "verify.sh's tools= lines, as this test reads them")
        workflow = (REPO / ".github/workflows/tools.yml").read_text("utf8").split("\n  workflow_dispatch:")[0]
        push, pull_request = workflow.split("\n  pull_request:\n", 1)
        for mapped in covering.COVERS:
            if mapped.startswith("tools/"):
                continue
            path = mapped.replace("*", "x")
            with self.subTest(path=path):
                self.assertRegex(path, pattern, "verify.sh's tools= pattern")
                for name, paths in (("push", push), ("pull_request", pull_request)):
                    globs = re.findall(r'^      - "([^"]+)"$', paths, re.M)
                    self.assertTrue(any(fnmatchcase(path, glob) for glob in globs), f"tools.yml's {name} paths")

    def test_every_repository_file_a_test_reads_is_mapped_to_it(self):
        # A file that a test reads but COVERS leaves out runs no tools test when it alone changes: the previous test
        # only sees the files already mapped, and a tools/ file mapped to other tests (tools/landing/package.json,
        # which test_release copies) leaves that one out. A shared file runs them all. Seen: `REPO / "a" / "b"`,
        # `TOOLS.parent / "a"` and `TOOLS / "a"` (tools/a); a glob in such a folder (`(REPO / "a").glob("*/*.b")`, or
        # through a name bound to it, `TOOLS` and `REPO` themselves among them); `REPO / name for name in` a tuple of
        # the module's names; and the workflows a test names when it reads the repository's .github/workflows. A read
        # inside a class must run that class (COVERS names the module, or module.Class): test_scripts' globs straight
        # off TOOLS are in SharedFilesTests, which EVERY runs for every tools/ file. Not seen: a path built any other
        # way. Only tracked files count: an untracked one (node_modules, __pycache__) never changes.
        listed = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, encoding="utf8")
        if listed.returncode:
            self.skipTest("not a git checkout")
        tracked = set(listed.stdout.splitlines())
        root = r'(\bREPO|\bTOOLS(?:\.parent)?)((?:\s*/\s*"[^"]+")+)'

        def relative(base: str, chain: str) -> str:
            return "/".join((*(("tools",) if base == "TOOLS" else ()), *re.findall(r'"([^"]+)"', chain)))

        named_only = {
            ("test_hook", "scripts/verify.sh"),  # a path handed to validate.py's command(), never read
            # The commands ci-macos.py and ci-windows-core.py would run, compared, never run.
            ("test_ci_macos", "tools/conformance.sh"),
            ("test_ci_macos", "tools/l10n.py"),
            ("test_ci_windows_core", "tools/windows/check-winui.py"),
        }
        for test in sorted(HERE.glob("test_*.py")):
            text, module = test.read_text("utf8"), test.stem
            read: set[tuple[str, str | None]] = set()  # (path, the class that reads it)
            folders = {"REPO": "", "TOOLS": "tools"}
            folders |= {name: relative(base, chain)
                        for name, base, chain in re.findall(rf"^\s*(\w+) = {root}\s*$", text, re.M)}
            for found in re.finditer(root, text):
                read.add((relative(found[1], found[2]), owner(text, found.start())))
            # (folder, pattern, "r" for an rglob, where it is read)
            globs = [(relative(found[1], found[2]), found[4], found[3], found.start())
                     for found in re.finditer(rf'\({root}\)\.(r?)glob\("([^"]+)"\)', text)]
            globs += [(folders[found[1]], found[3], found[2], found.start())
                      for found in re.finditer(r'\b(\w+)\.(r?)glob\("([^"]+)"\)', text) if found[1] in folders]
            for folder, pattern, recursive, at in globs:
                files = (REPO / folder).rglob(pattern) if recursive else (REPO / folder).glob(pattern)
                read |= {(path.relative_to(REPO).as_posix(), owner(text, at)) for path in files}
            for found in re.finditer(r"\bREPO\s*/\s*(\w+) for \1 in ([A-Z_]+)\b", text):
                names = re.search(rf"^{found[2]} = \((.*?)\)$", text, re.M | re.S)
                self.assertIsNotNone(names, f"{module}'s {found[2]}, as this test reads it")
                read |= {(path, owner(text, found.start())) for path in re.findall(r'"([^"]+)"', names[1])}
            if re.search(r'(?:\bREPO|\bTOOLS\.parent)\s*/\s*"\.github/workflows"', text):
                read |= {(f".github/workflows/{name}", None) for name in re.findall(r'"([\w-]+\.yml)"', text)}
            for path, case in sorted(read, key=lambda pair: (pair[0], pair[1] or "")):
                if path not in tracked or (module, path) in named_only:
                    continue
                if any(fnmatchcase(path, pattern) for pattern in covering.SHARED):
                    continue
                with self.subTest(test=module, path=path, case=case):
                    covers = covering.covering([path])
                    self.assertIsNot(covers, covering.ALL, f"{path}: map it in covering.COVERS")
                    if case is None:
                        self.assertIn(module, {name.split(".")[0] for name in covers}, f"{path}: COVERS names {covers}")
                    else:
                        self.assertTrue({module, f"{module}.{case}"} & set(covers),
                                        f"{path}, read in {module}.{case}: COVERS names {covers}")

    def test_a_read_belongs_to_the_class_that_holds_it(self):
        # A class's body runs to its last line, not its first column-0 one: ScriptTests embeds fake tools whose lines
        # start at column 0 in triple-quoted strings, and reads past them are still the class's.
        text = (
            'FAKE = """\nclass Fake(\n"""\n'
            "\n"
            "class Tests(unittest.TestCase):\n"
            "    def test_it(self):\n"
            '        script = """\n'
            "def save():\n"
            "    pass\n"
            "state = 1\n"
            '"""\n'
            '        (REPO / "first")\n'
            "\n"
            "    def test_more(self):\n"
            '        (REPO / "second")\n'
            "\n"
            "\n"
            "@unittest.skipIf(True, 'never')\n"
            "class Other(unittest.TestCase):\n"
            "    class Inner:\n"
            "        pass\n"
            "\n"
            '    PATH = REPO / "third"\n'
            "\n"
            "\n"
            'LATE = REPO / "fourth"\n'
        )
        expected = {"FAKE": None, "class Fake": None, "first": "Tests", "second": "Tests", "third": "Other",
                    "fourth": None, "@unittest": None}
        for needle, case in expected.items():
            with self.subTest(needle=needle):
                self.assertEqual(owner(text, text.index(needle)), case)

    def test_the_reads_check_sees_globs_and_listed_names(self):
        # What the check above must find, so that a change to how the tests read files doesn't leave it seeing nothing.
        self.assertIn('workflows = REPO / ".github/workflows"', (HERE / "test_windows.py").read_text("utf8"))
        self.assertIn('workflows.glob("*.yml")', (HERE / "test_windows.py").read_text("utf8"))
        self.assertIn("REPO / name for name in " + "COPIED", (HERE / "test_release.py").read_text("utf8"))
        self.assertIn("(TOOLS / " + '"README.md")', (HERE / "test_conform.py").read_text("utf8"), "rooted at TOOLS")
        scripts = (HERE / "test_scripts.py").read_text("utf8")
        loop = "for script in TOOLS.rglob(" + '"*.py"):'
        self.assertIn(loop, scripts)
        self.assertEqual(owner(scripts, scripts.index(loop)), "SharedFilesTests",
                         "a glob straight off TOOLS, inside the class EVERY runs")
        self.assertEqual(covering.covering(["tools/README.md"]), ["test_conform", "test_scripts.SharedFilesTests"])
        self.assertEqual(covering.covering([".github/workflows/winui-canary.yml"]), ["test_windows"])
        self.assertEqual(covering.covering(["dotnet/Laching.Core/Laching.Core.csproj", "README.md"]), ["test_release"])
        self.assertEqual(covering.covering(["tools/landing/package.json"]), ["test_release", "test_scripts.SharedFilesTests"])

    def test_every_file_the_landing_tests_read_outside_the_kit_runs_them(self):
        # voice.test.ts reads the apps' beat from PhraseTiming.swift: a change to that file that neither verify.sh's
        # landing= pattern nor tools.yml's paths name leaves the test unrun, and the kit's beat behind.
        script = (REPO / "scripts/verify.sh").read_text("utf8")
        found = re.search(r"^landing='([^']*)'$", script, re.M)
        self.assertIsNotNone(found, "verify.sh's landing= line, as this test reads it")
        pattern = re.compile(found[1])
        workflow = (REPO / ".github/workflows/tools.yml").read_text("utf8").split("\n  workflow_dispatch:")[0]
        push, pull_request = workflow.split("\n  pull_request:\n", 1)
        kit = REPO / "tools/landing"
        read = set()
        for test in sorted((kit / "test").glob("*.ts")):
            for relative in re.findall(r'"((?:\.\./)+[^"]+)"', test.read_text("utf8")):
                path = Path(os.path.normpath(test.parent / relative))
                if path.is_file() and kit not in path.parents:
                    read.add(path.relative_to(REPO).as_posix())
        self.assertIn("Sources/LachingCompanion/Phrases/PhraseTiming.swift", read, "the paths, as this test reads them")
        for path in sorted(read):
            with self.subTest(path=path):
                self.assertRegex(path, pattern, "verify.sh's landing= pattern")
                for name, paths in (("push", push), ("pull_request", pull_request)):
                    globs = re.findall(r'^      - "([^"]+)"$', paths, re.M)
                    self.assertTrue(any(fnmatchcase(path, glob) for glob in globs), f"tools.yml's {name} paths")


class PythonTests(unittest.TestCase):
    def test_a_new_enough_python_runs_on(self):
        with mock.patch.object(run.os, "execv") as execv:
            run.need_python((3, 10, 0), find=lambda: self.fail("no search on 3.10"))
            run.need_python((3, 14, 8))
        execv.assert_not_called()

    def test_an_old_python_reruns_under_a_newer_one(self):
        replaced = RuntimeError("execv replaces the process")
        with mock.patch.object(run.os, "execv", side_effect=replaced) as execv, \
                mock.patch.object(run.sys, "argv", ["run.py", "l10n"]), self.assertRaises(RuntimeError):
            run.need_python((3, 9, 6), find=lambda: "/opt/homebrew/bin/python3")
        execv.assert_called_once_with("/opt/homebrew/bin/python3",
                                      ["/opt/homebrew/bin/python3", str(HERE / "run.py"), "l10n"])

    def test_an_old_python_without_a_newer_one_stops_with_one_line(self):
        with self.assertRaises(SystemExit) as stop:
            run.need_python((3, 9, 6), find=lambda: None)
        message = str(stop.exception.code)
        self.assertNotIn("\n", message)
        self.assertIn("need Python 3.10 or later", message)
        self.assertIn("is 3.9.6", message)

    @unittest.skipIf(WINDOWS, NO_SHEBANG)
    def test_the_search_takes_the_first_new_enough_python3(self):
        with tempfile.TemporaryDirectory() as temp:
            old, new, also = (Path(temp) / name for name in ("old", "new", "also"))
            for folder, status in ((old, 1), (new, 0), (also, 0)):
                folder.mkdir()
                (folder / "python3").write_text(f"#!/bin/sh\nexit {status}\n", "utf8")
                (folder / "python3").chmod(0o755)
            empty = str(Path(temp) / "missing")
            self.assertEqual(run.newer_python(os.pathsep.join([empty, str(old), str(new)]), (str(also),)),
                             str(new / "python3"))
            self.assertEqual(run.newer_python(str(old), (str(also),)), str(also / "python3"), "then the folders")
            self.assertIsNone(run.newer_python(str(old), ()))

    @unittest.skipIf(WINDOWS, NO_SHEBANG)
    def test_the_search_takes_a_versioned_name_where_python3_is_old_or_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            old, brew, tools = (Path(temp) / name for name in ("old", "brew", "tools"))
            for folder, files in ((old, {"python3": 1}), (brew, {"python3.9": 1, "python3.13": 0, "python3.14": 0}),
                                  (tools, {"python3.14-config": 0, "python3.x": 0, "python3.²": 0, "python3.٣": 0})):
                folder.mkdir()
                for name, status in files.items():
                    (folder / name).write_text(f"#!/bin/sh\nexit {status}\n", "utf8")
                    (folder / name).chmod(0o755)
            self.assertEqual(run.newer_python(str(old), (str(brew),)), str(brew / "python3.14"), "the newest first")
            (brew / "python3").write_text("#!/bin/sh\nexit 0\n", "utf8")
            (brew / "python3").chmod(0o755)
            self.assertEqual(run.newer_python(str(old), (str(brew),)), str(brew / "python3"), "python3 before them")
            self.assertIsNone(run.newer_python(str(old), (str(tools),)), "only python3.N, N in ASCII digits")
            self.assertEqual(run.pythons(str(tools)), [str(tools / "python3")])


# A test file for the copy's run.py: each test appends its name to $MARKS when it runs.
FAKE_TEST = '''import os, unittest


class {name}(unittest.TestCase):
    def test_it(self):
        with open(os.environ["MARKS"], "a") as f:
            f.write("{module}.{name}\\n")
'''


@unittest.skipIf(BASH is None, NO_SHELL)
class VerifyFastTests(unittest.TestCase):
    """scripts/verify.sh in a copy of the repository whose tools tests are fakes that say they ran."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "laching"
        # .gitignore too: the first run's __pycache__ would otherwise be an untracked change to the second.
        for name in (".gitignore", "scripts/verify.sh", "tools/verify-lib.sh", "tools/tests/run.py",
                     "tools/tests/covering.py", "tools/l10n.py", "tools/windows/vm.py", "Sources/LachingCore/Laching.swift",
                     "kotlin/gradle.properties", "README.md", "site/index.html", "dotnet/Directory.Build.props",
                     "web/Directory.Build.props"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / name, self.root / name)
        (self.root / "scripts/fixture-art.sh").write_text("#!/usr/bin/env bash\nexit 0\n", "utf8")
        (self.root / "scripts/fixture-art.sh").chmod(0o755)
        # The real binaries are exercised in scripts/test_lint.py. Here the queue must select by path
        # and surface skips from a machine without the pinned tools.
        (self.root / "scripts/lint.py").write_text(
            "import sys\nassert sys.argv[1] == '--local'\n"
            "if sys.argv[2] == 'ruff':\n    print('needs Ruff')\n    sys.exit(77)\n", "utf8")
        for module, name in (("test_l10n", "L10nTests"), ("test_l10n_style", "StyleTests"), ("test_vm", "VmTests"),
                             ("test_scripts", "ScriptTests"), ("test_scripts", "SharedFilesTests")):
            with (self.root / "tools/tests" / f"{module}.py").open("a", encoding="utf8") as f:
                f.write(FAKE_TEST.format(module=module, name=name))
        git(self.root, "init", "-q")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "copy")
        self.marks = Path(temporary.name) / "marks"

    def verify(self, *args: str) -> tuple[str, list[str]]:
        self.marks.unlink(missing_ok=True)
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        done = subprocess.run([BASH, "scripts/verify.sh", *args], cwd=self.root, capture_output=True, encoding="utf8",
                              env={**env, "MARKS": str(self.marks)})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        ran = self.marks.read_text("utf8").split() if self.marks.exists() else []
        return done.stdout, sorted(ran)

    def test_lint_selection_and_skips(self):
        for path, expected in ((".github/workflows/test.yaml", "ok    actionlint"), (".githooks/pre-commit", "ok    shellcheck"),
                               ("script.sh", "ok    shellcheck"), ("util.py", "skip  ruff: needs Ruff"), ("site/404.html", "ok    links")):
            with self.subTest(path=path):
                file = self.root / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
                out, _ = self.verify("--fast")
                file.unlink()
                self.assertIn(expected, out)
                self.assertEqual(len(re.findall(r"^(?:ok|skip) +(?:links|ruff|actionlint|shellcheck)\b", out, re.M)), 1, out)

    def test_fast_runs_the_tests_that_cover_the_change(self):
        with (self.root / "tools/l10n.py").open("a", encoding="utf8") as f:
            f.write("# changed\n")
        out, ran = self.verify("--fast")
        self.assertIn("ok    tools tests (test_l10n test_l10n_style test_scripts.SharedFilesTests)", out)
        self.assertEqual(ran, ["test_l10n.L10nTests", "test_l10n_style.StyleTests", "test_scripts.SharedFilesTests"])
        out, ran = self.verify()
        self.assertIn("ok    tools tests\n", out, "without --fast, every test")
        self.assertEqual(len(ran), 5)

    def test_fast_runs_them_all_for_a_shared_file_or_a_deleted_one(self):
        with (self.root / "tools/verify-lib.sh").open("a", encoding="utf8") as f:
            f.write("# changed\n")
        self.assertEqual(len(self.verify("--fast")[1]), 5)
        git(self.root, "checkout", "--", "tools/verify-lib.sh")
        (self.root / "tools/windows/vm.py").unlink()
        self.assertEqual(self.verify("--fast")[1], ["test_scripts.SharedFilesTests", "test_vm.VmTests"])


if __name__ == "__main__":
    unittest.main()
