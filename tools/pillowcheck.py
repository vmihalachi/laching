#!/usr/bin/env python3
"""The Python and Pillow the image tools run with (screens.py, store-screenshots.py): Python 3.11 or later with Pillow
13 or later (PILLOW_MINIMUM), for example a venv's (SUGGESTED_VENV). Anything older stops the tool with one line naming
the install command, before it imports PIL: no other Python runs instead, so macOS's /usr/bin/python3 (3.9, Pillow 11.3
at most) never does.

    import pillowcheck
    pillowcheck.need("store-screenshots")   # before `from PIL import …`
"""

from __future__ import annotations

import re
import sys

PYTHON_MINIMUM = (3, 11)
PILLOW_MINIMUM = (13, 0)
"""Pillow 13.0.0 is the first without the heap overflows of GHSA-5x8w-8jj5-q52h (FlashPix JPEG decoding) and
GHSA-xcvg-w56q-r89m (saving TIFF through libtiff), and it needs Python 3.11, so macOS's /usr/bin/python3 (3.9, whose
newest Pillow is 11.3) can never run the image tools."""
PILLOW_REQUIREMENT = "'Pillow>=13'"
SUGGESTED_PYTHON = "/opt/homebrew/bin/python3.14"
SUGGESTED_VENV = "~/.venvs/screens"
"""Where the install line puts a venv when pip --user can't help: a Python too old, or one run with -I or -s. A venv's
own site-packages are read under -I, so its python runs the tools however they are started."""


def installed_pillow() -> str | None:
    """This Python's Pillow version, or None without one."""
    try:
        import PIL
    except ImportError:
        return None
    return getattr(PIL, "__version__", "0")


def user_site() -> bool:
    """Whether this Python reads the user's site-packages, where pip --user installs: not under -I, -s or
    PYTHONNOUSERSITE."""
    return not sys.flags.no_user_site


def venv_install(python: str) -> str:
    """The command that makes SUGGESTED_VENV from `python` and installs Pillow into it."""
    return f"{python} -m venv {SUGGESTED_VENV} && {SUGGESTED_VENV}/bin/python -m pip install {PILLOW_REQUIREMENT}"


def problem(tool: str, python: tuple = sys.version_info, find=None) -> str | None:
    """Why `tool` (its file name in tools/, without .py) can't run here, in one line starting `<tool>: ` with the
    command that fixes it: a Python older than PYTHON_MINIMUM, no Pillow, or one older than PILLOW_MINIMUM. None when
    it can. `find` gives the Pillow version (installed_pillow). The command suits this Python: a venv's own pip; pip
    --user --break-system-packages for a PEP 668 one such as Homebrew's; a new venv when the user's site-packages aren't
    read (-I, -s), since --user's Pillow would never load."""
    wanted = ".".join(map(str, PYTHON_MINIMUM))
    pillow = ".".join(map(str, PILLOW_MINIMUM[:1]))
    run = f"run this file with {SUGGESTED_VENV}/bin/python"
    if tuple(python[:2]) < PYTHON_MINIMUM:
        return (f"{tool}: needs Python {wanted} or later with Pillow {pillow} or later, and {sys.executable} is "
                f"{'.'.join(map(str, python[:3]))}: install Pillow into a venv of a newer one "
                f"({venv_install(SUGGESTED_PYTHON)}) and run this file with it "
                f"({SUGGESTED_VENV}/bin/python laching/tools/{tool}.py ...)")
    version = (find or installed_pillow)()
    if version is None:
        lack = f"{tool}: needs Pillow {pillow} or later, which {sys.executable} lacks"
        pip = "-m pip install"
    elif tuple(int(part) for part in re.findall(r"\d+", version)[:2]) < PILLOW_MINIMUM:
        lack = (f"{tool}: needs Pillow {pillow} or later (older ones have heap overflows), and {sys.executable} "
                f"has Pillow {version}")
        pip = "-m pip install --upgrade"
    else:
        return None
    if sys.prefix != sys.base_prefix:  # a venv: its own site-packages, no --user
        return f"{lack}: {sys.executable} {pip} {PILLOW_REQUIREMENT}"
    if not user_site():
        return (f"{lack}, and it runs without the user's site-packages (-I or -s), so a user install would never load: "
                f"{venv_install(sys.executable)}, then {run}")
    return f"{lack}: {sys.executable} {pip} --user --break-system-packages {PILLOW_REQUIREMENT}"


def need(tool: str, python: tuple = sys.version_info, find=None) -> None:
    """Stops `tool` with problem's line when this Python can't run it; never runs another Python instead."""
    if line := problem(tool, python, find):
        sys.exit(line)
