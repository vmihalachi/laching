"""Read a selected Apple archive and prepare platform-specific, non-secret reviewer instructions."""

from __future__ import annotations

import plistlib
import re
from pathlib import Path
from typing import NamedTuple


class Artifact(NamedTuple):
    platform: str
    version: str
    build: str
    bundle: str

    @property
    def label(self):
        return f"{self.platform} {self.version} ({self.build})"


def archive(path: Path, bundle: str) -> Artifact:
    """Trust the app inside the archive, and require the archive's own metadata to agree with it."""
    try:
        properties = plistlib.loads((path / "Info.plist").read_bytes())["ApplicationProperties"]
        products = (path / "Products").resolve()
        app = (products / properties["ApplicationPath"]).resolve()
        if not app.is_relative_to(products) or app.suffix != ".app":
            raise ValueError
        info, = [file for file in (app / "Contents/Info.plist", app / "Info.plist") if file.is_file()]
        data = plistlib.loads(info.read_bytes())
        platform = {"macosx": "MAC_OS", "iphoneos": "IOS"}[data["DTPlatformName"]]
        if (platform == "IOS") != (info.parent == app):
            raise ValueError
        keys = ("CFBundleShortVersionString", "CFBundleVersion", "CFBundleIdentifier")
        if any(data[key] != properties[key] for key in keys):
            raise ValueError
        result = Artifact(platform, *(data[key] for key in keys))
        if not bundle or result.bundle != bundle or not all(
                re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,2}", s) for s in (result.version, result.build)):
            raise ValueError
        return result
    except (OSError, KeyError, TypeError, ValueError, plistlib.InvalidFileException):
        raise ValueError("Check the archive, its embedded app, platform, bundle ID, version and build.") from None


def instructions(listing, artifact: Artifact) -> str:
    """Only the platform's template body is uploaded. Neither templates nor API responses belong in logs."""
    platform = artifact.platform
    try:
        path = listing.review_templates[platform]
        header, _, body = path.read_text(encoding="utf-8").partition("\n")
    except (KeyError, OSError, UnicodeError):
        raise ValueError(f"{platform}: missing or unreadable App Review template.") from None
    if header != f"# App Review {platform}":
        raise ValueError(f"{platform}: wrong platform in App Review template.")
    if "{version}" not in body or "{build}" not in body:
        raise ValueError(f"{platform}: the template needs both {{version}} and {{build}}.")
    notes = body.strip().replace("{version}", artifact.version).replace("{build}", artifact.build)
    if "{" in notes or "}" in notes or len(notes) > 4000:
        raise ValueError(f"{platform}: check placeholders and the 4,000 character App Review limit.")
    return notes
