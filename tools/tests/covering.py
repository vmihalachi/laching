"""Which tools tests cover which files, so `verify.sh --fast` runs only those (`run.py --covering PATH...`).

A test covers a file when it imports it, runs it, or runs a tool that does. The fast run leaves out what only an app's
verify.sh exercises end to end (test_scripts' `verify.sh --all --fast` runs l10n.py, phrases.py, voice.py and the rest
on the fixture app): `verify.sh` without `--fast`, and CI, run every test. Standard library only, and runs on any
python3, as verify.sh calls it before run.py picks one.
"""

from __future__ import annotations

from fnmatch import fnmatchcase

ALL = None
"""The files every test leans on: a change runs them all."""

EVERY = ("test_scripts.SharedFilesTests",)
"""What reads every file under tools/: no app is named, every skill is well formed, every shell script parses and every
Python tool prints UTF-8."""

SHARED = (
    "tools/companion.py",
    "tools/companion.schema.json",  # companion.py checks the fixture app against it
    "tools/verify-lib.sh",
    "tools/tests/run.py",
    "tools/tests/support.py",
    "tools/tests/fixture-app/*",
)

# fnmatch patterns (`*` crosses folders), relative to the repository's root → the tests that cover them.
COVERS: dict[str, tuple[str, ...]] = {
    "tools/tests/covering.py": ("test_covering",),
    "tools/tests/example.companion.json": ("test_companion", "test_scripts"),
    "tools/agents/shared.md": ("test_conform",),
    "tools/avd.py": ("test_screens", "test_scripts", "test_stamps"),  # Android SDK paths
    "tools/bump-apps.sh": ("test_pins",),
    "tools/capture-mac.py": ("test_scripts",),  # screenshots.sh after its build
    "tools/character.py": ("test_character", "test_scripts"),
    "tools/check-layout-android.py": ("test_scripts",),
    "tools/check-layout-ios.py": ("test_scripts",),
    "tools/check-layout.sh": ("test_scripts",),
    "tools/ci-macos.py": ("test_ci_macos",),
    "tools/ci-windows-core.py": ("test_ci_windows_core",),
    "tools/companion_ci.py": ("test_ci_macos", "test_ci_windows_core"),
    "tools/conform.py": ("test_conform", "test_pins"),
    "tools/conformance.sh": ("test_scripts",),
    "tools/dev-icon.swift": ("test_scripts",),  # install-dev.sh
    "tools/fonts.py": ("test_scripts",),
    "tools/hooks/hook.py": ("test_hook", "test_release_gate"),  # release-gate.py runs `hook.py skips --json`
    "tools/hooks/*": ("test_hook",),
    "tools/install-dev.sh": ("test_scripts",),
    "tools/ios-destination.py": ("test_ci_macos", "test_ios_destination"),
    "tools/l10n-style.py": ("test_l10n_style", "test_scripts"),  # verify.sh runs it
    "tools/l10n-style-rules.json": ("test_l10n_style",),
    "tools/l10n.py": ("test_l10n", "test_l10n_style"),  # l10n-style.py asks it which phrases are scoped
    "tools/layoutcheck.py": ("test_screens", "test_scripts"),  # check-layout-ios.py and -android.py
    "tools/phrases.py": ("test_l10n",),
    "tools/pillowcheck.py": ("test_screens", "test_scripts"),  # screens.py, store-screenshots.py
    "tools/release-gate.py": ("test_release_gate",),
    "tools/screens.py": ("test_screens", "test_scripts"),  # screenshots.sh, check-layout-android.py
    "tools/screenshots.sh": ("test_scripts",),
    "tools/setup-linux.sh": ("test_conform", "test_scripts", "test_setup_linux"),
    "tools/sim.py": ("test_ci_macos", "test_screens", "test_scripts"),  # ios-destination.py, check-layout-ios.py
    "tools/smoke-release.sh": ("test_ci_macos",),
    "tools/stamps.py": ("test_stamps", "test_scripts"),  # screenshots.sh, check-layout-ios.py and -android.py
    "tools/store-screenshots.py": ("test_scripts",),
    "tools/store/listing.py": ("test_store", "test_review", "test_push_microsoft", "test_push_google", "test_l10n_style"),
    "tools/store/*": ("test_store", "test_review", "test_push_microsoft", "test_push_google"),
    "tools/synth.py": ("test_synth", "test_scripts"),
    "tools/verify-lock.py": ("test_verify",),
    "tools/verify.sh": ("test_scripts", "test_hook", "test_pins"),
    "tools/voice.py": ("test_voice",),
    "tools/voice-review.html": ("test_voice",),
    "tools/voice-review-strings.json": ("test_voice",),
    "tools/windows/vm.py": ("test_vm",),
    "tools/windows/vm.sh": ("test_vm", "test_scripts"),
    "tools/windows/vm-guest.ps1": ("test_vm", "test_windows"),  # test_windows parses every .ps1
    "tools/windows/screenshots.ps1": ("test_windows", "test_scripts", "test_vm"),
    "tools/windows/check-layout.ps1": ("test_windows", "test_vm"),
    "tools/windows/assets.py": ("test_windows", "test_hook"),  # test_hook loads it
    "tools/windows/*": ("test_windows",),
    "tools/xcodegen/*": ("test_conform",),
    # The Mac project's example spec, which test_conform has XcodeGen resolve over the template, and the hooks block
    # it shows, the one conform asks for.
    "tools/README.md": ("test_conform",),
    # Read by no test but EVERY's (and, for the kit's package.json, test_release).
    "tools/skills/review-invariants/agents/*": ("test_conform",),
    "tools/skills/*": (),
    "tools/landing/package.json": ("test_release",),  # copied for release.sh's landing check (test_release.COPIED)
    "tools/landing/*": (),  # verify.sh's @laching/landing check tests it
    # The repository's fixture skins, which test_character compiles.
    "Tests/Fixtures/*": ("test_character",),
    # The repository's own files verify.sh sends here: test_release runs release.sh, verify.sh --version and
    # release.yml's plan step, test_covering verify.sh --fast, test_scripts its web checks; fixture-art.sh compiles the
    # fixture skins. test_windows reads every workflow (none holds a copy of the SDK check), so each one below names it.
    "scripts/release.sh": ("test_release",),
    "scripts/verify.sh": ("test_covering", "test_release", "test_scripts.LachingVerifyTests"),
    "scripts/fixture-art.sh": ("test_character",),
    ".github/workflows/release.yml": ("test_release", "test_windows"),
    ".github/workflows/tools.yml": ("test_covering", "test_windows"),  # whose paths test_covering checks against COVERS
    ".github/hooks/laching.json": ("test_conform",),  # under the tool events' names conform asks of an app
    # The reusable Windows workflows, whose steps test_windows runs (ci-package.ps1's) or reads (the SDK check).
    ".github/workflows/windows-app.yml": ("test_windows",),
    ".github/workflows/windows-release.yml": ("test_windows",),
    ".github/workflows/windows-core.yml": ("test_ci_windows_core", "test_windows"),
    # The reusable Mac workflow test_ci_macos reads, and every other workflow, which test_windows reads (dotnet.yml's
    # and web.yml's SDK check among them).
    ".github/workflows/macos-app.yml": ("test_ci_macos", "test_windows"),
    ".github/workflows/*.yml": ("test_windows",),
    # Laching's own Stop hook, which test_hook loads.
    ".agents/hooks/validate.py": ("test_hook",),
    # Laching's own pre-commit hook, which test_githooks commits through.
    ".githooks/*": ("test_githooks",),
    # The packages' READMEs and the build files: test_release checks that every link is absolute, and copies every
    # project under dotnet/ and web/src/ (the tests' and Fixture.App's too) for release.sh's nuget and web checks.
    "dotnet/README.md": ("test_release.PackedReadmeTests",),
    "web/README.md": ("test_release.PackedReadmeTests",),
    "dotnet/Directory.Build.targets": ("test_release",),
    "web/Directory.Build.targets": ("test_release",),
    "dotnet/*/*.csproj": ("test_release",),
    "web/src/*/*.csproj": ("test_release",),
    # The version files test_release copies for release.sh's plan and bump (test_release.COPIED).
    "Sources/LachingCore/Laching.swift": ("test_release",),
    "kotlin/gradle.properties": ("test_release",),
    "README.md": ("test_release",),
    "site/index.html": ("test_release",),
    "dotnet/Directory.Build.props": ("test_release",),
    "web/Directory.Build.props": ("test_release",),
    "web/Directory.Packages.props": ("test_release",),
}


def covering(paths: list[str]) -> list[str] | None:
    """The tests (module names, or module.Class) that cover `paths` (relative to the root, forward slashes), in a
    stable order; ALL when one is shared or has no mapping. A test file covers itself."""
    names: list[str] = []
    for path in paths:
        if any(fnmatchcase(path, pattern) for pattern in SHARED):
            return ALL
        tests = test_file(path)
        if tests is None:
            tests = next((covers for pattern, covers in COVERS.items() if fnmatchcase(path, pattern)), None)
        if tests is None:
            return ALL
        if path.startswith("tools/"):
            tests = (*tests, *EVERY)
        names += [name for name in tests if name not in names]
    whole = {name for name in names if "." not in name}
    return sorted(name for name in names if "." not in name or name.split(".")[0] not in whole)


def test_file(path: str) -> tuple[str, ...] | None:
    """A test file's own module, for tools/tests/test_*.py; None for any other path."""
    folder, _, name = path.rpartition("/")
    if folder == "tools/tests" and name.startswith("test_") and name.endswith(".py"):
        return (name[: -len(".py")],)
    return None
