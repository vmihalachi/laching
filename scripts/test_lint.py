"""Run the pinned checks on temporary regressions, without changing any tracked file."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import lint


class LintTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        for config in ("ruff.toml", ".shellcheckrc"):
            shutil.copyfile(Path(lint.__file__).resolve().parents[1] / config, self.root / config)
        self.env = os.environ.copy()
        for name in subprocess.check_output(["git", "rev-parse", "--local-env-vars"], text=True).splitlines():
            self.env.pop(name, None)
        subprocess.run(["git", "init", "-q"], cwd=self.root, env=self.env, check=True)

    def invoke(self, name, *flags):
        return subprocess.run([sys.executable, lint.__file__, *flags, name], cwd=self.root, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def regression(self, name, path, broken, fixed, diagnostic):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(broken, encoding="utf-8")
        result = self.invoke(name)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(diagnostic, result.stdout)
        file.write_text(fixed, encoding="utf-8")
        result = self.invoke(name)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_workflow(self):
        job = "on: push\njobs:\n  test:\n    runs-on: ubuntu-latest\n    if: ${{ unknown.ref }}\n    steps:\n      - run: echo ok\n"
        self.regression("actionlint", ".github/workflows/test.yaml", job, job.replace("unknown", "github"), "unknown")

    def test_shell(self):
        self.regression("shellcheck", "a script.sh", "#!/bin/sh\necho $1\n", '#!/bin/sh\necho "$1"\n', "SC2086")

    def test_python(self):
        self.regression("ruff", "example.py", "import os\n", "import os\n\nprint(os.name)\n", "F401")

    def test_links(self):
        self.regression("links", "site/index.html", '<a href="#here">', '<a href="#here" id="here">', "missing anchor")
        page = self.root / "site" / "about.html"
        page.write_text('<a id="one two">', encoding="utf-8")
        good = '<a href="/laching/about.html#one%20two"><a href="https://example.test/ignore">'
        self.regression("links", "site/index.html", good + '<img src="absent.svg">', good, "missing local file")
        self.regression("links", "site/index.html", '<a href="../outside">', good, "missing local file")

    def test_missing_and_mismatched_pin(self):
        self.env["PATH"] = str(self.root)
        for installed in (False, True):
            if installed:
                fake = self.root / "ruff"
                fake.write_text("#!/bin/sh\necho 'ruff 0.0.1'\n", encoding="utf-8")
                fake.chmod(0o755)
            for flags, code in ((["--local"], 77), ([], 1)):
                result = self.invoke("ruff", *flags)
                self.assertEqual(result.returncode, code, result.stdout)
                self.assertIn("needs ruff", result.stdout)


if __name__ == "__main__":
    unittest.main()
