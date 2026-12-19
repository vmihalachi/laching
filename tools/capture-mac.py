#!/usr/bin/env python3
"""The capture half of screenshots.sh after its build, also used by the layout and store tools.

    python3 capture-mac.py OUT BUNDLE LANGUAGE --env NAME --work-dir DIR
        [--only WINDOWS] [--themes THEMES] [--hidden 0|1] [--skin ID] [--force]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import companion  # noqa: E402
import stamps  # noqa: E402


def capture(args: argparse.Namespace) -> None:
    bundle, out, language = args.bundle, args.out, args.language
    select = f"only={args.only} themes={args.themes}"
    current = stamps.stamp(bundle, language, {"hidden": args.hidden, "skin": args.skin})
    render = stamps.begin(out, args.work_dir, current, select, language, args.force)
    print(render.describe(language), flush=True)
    if render.fresh:
        return

    wanted = ",".join(render.windows) or args.only or "all"
    env = {**os.environ, args.env: wanted, "LACHING_SCREENSHOT_HIDDEN": args.hidden,
           "LACHING_SCREENSHOT_SKIN": args.skin, "LACHING_SCREENSHOT_THEMES": render.themes(args.themes)}
    # A sandboxed app renders into its container's temporary folder and prints that path last.
    executable = bundle / "Contents" / "MacOS" / bundle.stem
    with subprocess.Popen([executable, "-AppleLanguages", f"({language})", "-AppleLocale", language],
                          stdout=subprocess.PIPE, text=True, env=env) as process:
        lines = process.communicate()[0].splitlines()
    if process.returncode or not lines or not lines[-1] or not (source := Path(lines[-1])).is_dir():
        sys.exit(f"No screenshots were rendered (exit {process.returncode})")
    out.mkdir(parents=True, exist_ok=True)
    problems = out / "problems.txt"
    problems.unlink(missing_ok=True)
    names = []
    prefixes = tuple(args.only.split(","))
    for path in sorted(source.glob("*.png")):
        # Some demo modes draw every shot despite the filter. Keep only the requested files.
        if render.repair and path.name not in render.repair:
            continue
        if args.only and not path.name.startswith(prefixes):
            continue
        if not path.stat().st_size:
            sys.exit(f"{path.name}: not drawn")
        shutil.copyfile(path, out / path.name)
        print(out / path.name)
        names.append(path.name)
    if not names:
        sys.exit(f"No screenshots matched --only {args.only}")
    if missing := set(render.repair) - set(names):
        sys.exit(f"Not drawn: {', '.join(sorted(missing))}")
    print(f"{len(names)} screenshots in {out}")
    if (source / "problems.txt").is_file() and (source / "problems.txt").stat().st_size:
        shutil.copyfile(source / "problems.txt", problems)

    # Only the process's own disposable screenshot folder may be removed. Explicit directories stay.
    if not env.get("LACHING_SCREENSHOT_DIR") and not source.is_symlink() and source.resolve() != out.resolve():
        parent = source.parent.resolve()
        own_tmp = parent == Path(tempfile.gettempdir()).resolve() or parent.parts[-2:] == ("Data", "tmp")
        if own_tmp and source.name == f"screenshots-{process.pid}":
            shutil.rmtree(source)
    if problems.exists():
        lines = problems.read_text("utf8").splitlines()
        sys.exit(f"Problems ({language}):\n" + "\n".join(f"  {line}" for line in lines))
    stamps.record(out, args.work_dir, current, [*names, *render.keep], select)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("language")
    parser.add_argument("--env", required=True, help="mac.screenshotEnv")
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--only", default="")
    parser.add_argument("--themes", default="")
    parser.add_argument("--hidden", default="0")
    parser.add_argument("--skin", default="")
    parser.add_argument("--force", action="store_true")
    try:
        capture(parser.parse_args())
    except OSError as error:
        sys.exit(f"screenshots: {error}")


if __name__ == "__main__":
    companion.utf8_console()
    main()
