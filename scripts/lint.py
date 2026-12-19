"""Pinned checks for this repository. Only --install uses the network."""
import argparse
import hashlib
from html.parser import HTMLParser
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import urlopen


# Each entry names a release, its version, the two archive names and the SHA-256 of each archive.
PINS = {
    "actionlint": ("rhysd/actionlint", "1.7.12", {
        "Linux-x86_64": ("actionlint_1.7.12_linux_amd64", "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8"),
        "Darwin-arm64": ("actionlint_1.7.12_darwin_arm64", "aba9ced2dee8d27fecca3dc7feb1a7f9a52caefa1eb46f3271ea66b6e0e6953f"),
    }),
    "shellcheck": ("koalaman/shellcheck", "0.12.0", {
        "Linux-x86_64": ("shellcheck-v0.12.0.linux.x86_64", "11b3672390576d2dc9d7172d52d51a90f917100b07e0f840a1a96bcc6bc9294e"),
        "Darwin-arm64": ("shellcheck-v0.12.0.darwin.aarch64", "c014f7e5f766d68c9ce6f2cd322f8c2b7e531dc7ad7f008b30ec76b6d606a307"),
    }),
    "ruff": ("astral-sh/ruff", "0.17.8", {
        "Linux-x86_64": ("ruff-x86_64-unknown-linux-musl", "fdd7fac9ac7658db5c045c6683438e08e3f524f9bad68ed7e898b96e3915b96e"),
        "Darwin-arm64": ("ruff-aarch64-apple-darwin", "4a03725c823daa642e533db3a50b8d76b11149626ec39b0bcc1ad4b356704f5b"),
    }),
}


def install(directory):
    host = f"{platform.system()}-{platform.machine()}"
    if host not in PINS["actionlint"][2]:
        sys.exit(f"no pinned downloads for {host}")
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as work:
        for name, (repo, version, builds) in PINS.items():
            archive, digest = builds[host]
            tag = version if name == "ruff" else f"v{version}"
            url = f"https://github.com/{repo}/releases/download/{tag}/{archive}.tar.gz"
            print(f"Installing {name} {version}", flush=True)
            with urlopen(url, timeout=60) as response, tempfile.TemporaryFile() as download:
                shutil.copyfileobj(response, download)
                download.seek(0)
                if hashlib.sha256(download.read()).hexdigest() != digest:
                    sys.exit(f"{archive}: SHA-256 mismatch")
                download.seek(0)
                binary = Path(work) / name
                with tarfile.open(fileobj=download, mode="r:gz") as tar:
                    member, = [m for m in tar if m.isfile() and Path(m.name).name == name]
                    with tar.extractfile(member) as source, binary.open("wb") as target:
                        shutil.copyfileobj(source, target)
                binary.chmod(0o755)
                binary.replace(directory / name)


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.anchors = set()
        self.links = []
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id" or (tag == "a" and key == "name"):
                self.anchors.add(value)
            if value and key in ("href", "src"):
                self.links.append((self.getpos()[0], value))


def links(site):
    """Check links in the published project path. Never fetch an external URL."""
    pages = {file.resolve(): Page(file) for file in site.rglob("*.html")}
    if (site / "index.html").resolve() not in pages:
        print("site/index.html is missing")
        return 1
    failed = False
    root = site.resolve()
    for path, page in pages.items():
        base = "https://vmihalachi.github.io/laching/" + path.relative_to(root).as_posix()
        for line, value in page.links:
            target = urlsplit(urljoin(base, value))
            if target.hostname != "vmihalachi.github.io" or target.scheme not in ("http", "https"):
                continue
            url_path = unquote(target.path)
            dest = (root / url_path.removeprefix("/laching/")).resolve()
            if dest.is_dir():
                dest = (dest / "index.html").resolve()
            if not url_path.startswith("/laching/") or root not in dest.parents or not dest.is_file():
                problem = "missing local file"
            elif target.fragment and dest in pages and unquote(target.fragment) not in pages[dest].anchors:
                problem = "missing anchor"
            else:
                continue
            print(f"{path.relative_to(root.parent)}:{line}: {problem}: {value}")
            failed = True
    return int(failed)


def missing(name):
    exe = shutil.which(name)
    version = PINS[name][1]
    if exe:
        result = subprocess.run([exe, "--version"], capture_output=True, text=True)
        found = re.search(r"^(?:version: |ruff )?(\d+\.\d+\.\d+)(?:\s|$)", result.stdout, re.M)
        if result.returncode == 0 and found and found[1] == version:
            return ""
    return f"needs {name} {version} on PATH (python3 scripts/lint.py --install DIR)"


def run(name, local=False):
    if name == "links":
        return links(Path("site"))
    for binary in ([name, "shellcheck"] if name == "actionlint" else [name]):
        reason = missing(binary)
        if reason:
            print(reason)
            return 77 if local else 1

    # Include new files during local verification, but never descend into build products, submodules or symlinks.
    names = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    files = [Path(os.fsdecode(f)) for f in names.split(b"\0") if f]
    patterns = {
        "actionlint": r"\.github/workflows/[^/]+\.ya?ml",
        "shellcheck": r"(?:.*\.sh|\.githooks/.*)",
        "ruff": r".*\.py",
    }
    inputs = [str(f) for f in files if re.fullmatch(patterns[name], f.as_posix()) and not f.is_symlink() and f.is_file()]
    # Only the pinned ShellCheck examines inline scripts. System pyflakes versions vary between runners.
    args = {"actionlint": ["-pyflakes="], "shellcheck": ["--rcfile=.shellcheckrc"], "ruff": ["check", "--config", "ruff.toml"]}
    return subprocess.call([name, *args[name], "--", *inputs]) if inputs else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", type=Path, metavar="DIR")
    parser.add_argument("--local", action="store_true", help="exit 77 for a missing or mismatched tool")
    parser.add_argument("check", nargs="?", choices=[*PINS, "links"])
    options = parser.parse_args()
    if options.install:
        install(options.install)
        return 0
    if options.check:
        return run(options.check, options.local)
    results = [run(name, options.local) for name in [*PINS, "links"]]
    return 1 if any(code not in (0, 77) for code in results) else max(results)


if __name__ == "__main__":
    sys.exit(main())
