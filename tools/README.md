# Laching tools

Python tools (standard library only, unless noted), shell scripts and agent skills for companion apps built on
Laching: localization, phrase sync, recorded voices, character art, sounds, fonts, screenshots, verification and the
agent hook. Every tool reads the app's `companion.json` at its root (found by walking up from the current directory,
or `$COMPANION_ROOT`); the schema is [`companion.schema.json`](companion.schema.json). No tool names an app.

| Tool | What |
|---|---|
| [`companion.py`](#companionpy) | Loads and validates `companion.json`; the Laching pins, moved, linked and checked. |
| [`conform.py`](#staying-on-lachings-tools) | `companion.py conform` and `apps`: the app stays on these tools, not copies. |
| [`bump-apps.sh`](#bump-appssh) | `companion.py bump` in every app checked out next to this Laching checkout. |
| [`release-gate.py`](#release-gatepy) | The Mac and iOS release gate: a green run on the exact commit, no open skip. |
| [`l10n.py`](#l10npy) | String Catalog gaps, work files for translators, `.resw`/`.po` exports. |
| [`l10n-style.py`](#l10n-stylepy) | Each language's form of address, script, punctuation and terms, checked by pattern. |
| [`phrases.py`](#phrasespy) | Keeps the catalog's `phrase.<id>` keys in step with `phrases.json`. |
| [`voice.py`, `voice-review.html`](#voicepy-and-voice-reviewhtml) | Records, reviews and publishes the character's voices with ElevenLabs. |
| [`character.py`](#characterpy) | Compiles the app's skins to the JSON and Swift both cores draw from. |
| [`synth.py`](#synthpy) | The sound engine. |
| [`fonts.py`](#fontspy) | Builds the display faces from pinned variable fonts. |
| [`screenshots.sh` and `capture-mac.py`](#screenshotssh) | Window captures in light and dark with per-shot repairs. |
| [`store-screenshots.py`](#store-screenshotspy) | The App Store's, Google Play's and the Microsoft Store's images. |
| [`check-layout.sh`](#check-layoutsh) | `screenshots.sh` in every language, naming the languages whose windows don't fit. |
| [`check-layout-android.py`](#check-layout-androidpy-and-avdpy) | The Android app's screens in every language, on emulators. |
| [`avd.py`](#check-layout-androidpy-and-avdpy) | Boots each AVD once, headless, from a snapshot. |
| [`check-layout-ios.py`](#check-layout-iospy-simpy-and-layoutcheckpy) | The iPhone and iPad app's screens in every language, on cloned Simulators. |
| [`sim.py`](#check-layout-iospy-simpy-and-layoutcheckpy) | Builds the app for the Simulator, boots, clones and launches it. |
| [`layoutcheck.py`](#check-layout-iospy-simpy-and-layoutcheckpy) | The report both device checkers end with. |
| [`stamps.py`](#stampspy) | What each shot was rendered from, so the screenshot tools skip the unchanged ones. |
| [`screens.py`](#screenspy) | The same screens on the Mac, Windows, iOS and Android, from one manifest. |
| [`pillowcheck.py`](#screenspy) | The Python and Pillow the image tools need, or the one line that installs them. |
| [`install-dev.sh`, `dev-icon.swift`](#install-devsh-and-dev-iconswift) | Installs the Dev build by bundle ID and supplies its DEV-banded icon. |
| [`conformance.sh`](#conformancesh) | Regenerates the app's vectors from its Swift core. |
| [`verify.sh`](#verifysh) | Runs the checks that apply to changed paths, plus the pin check. |
| [`verify-lib.sh`](#verify-libsh-and-verify-lockpy) | The shared harness the app's own checks register with. |
| [`verify-lock.py`](#verify-libsh-and-verify-lockpy) | The named build locks across verifier sessions. |
| [`ios-destination.py`](#ios-destinationpy) | The `-destination` for the iOS tests. |
| [`setup-linux.sh`](#setup-linuxsh) | Prepares a Linux container (cloud agents). |
| [`store/check.py`](#storecheckpy) | Each field of the store listing against the stores' limits. |
| [`store/push.py`](#storepushpy) | Pushes the listing and attaches the selected version's build in App Store Connect. |
| [`store/import.py`](#storeimportpy) | A Partner Center import folder, in parts. |
| [`store/push-microsoft.py`](#storepush-microsoftpy) | The Microsoft Store through the Partner Center submission API. |
| [`store/push-google.py`](#storepush-googlepy) | Pushes the Google Play listing and checks the bundle and track before committing a release. |
| [`landing/`](#landing) | `@laching/landing`, a landing page's plumbing as Vite plugins, on npm. |
| [`hooks/hook.py`](#hookshookpy) | Guards reads and edits, checks changes and flags unverified shell activity. |
| [`skills/`](#skills) | The generic agent skills an app links next to its own. |
| [`agents/shared.md`](#staying-on-lachings-tools) | The sections of an app's `AGENTS.md` that don't depend on the app. |
| [`xcodegen/companion-mac.yml`](#the-mac-project) | The XcodeGen options, settings and templates of a companion's Mac project. |
| [`ci-macos.py`, `macos-app.yml`, `smoke-release.sh`](#mac-apps) | Reusable Mac CI, and the Release app's launch check. |
| [`ci-windows-core.py`, `windows-core.yml`](#portable-windows-checks) | Portable Windows CI. |
| [`core-linux.yml`, `vectors-linux.yml`](#linux-checks) | Reusable Linux CI: the Swift core's checks and its vectors. |
| [`companion_ci.py`](#portable-windows-checks) | What both CI drivers share. |
| [`windows/companion.targets`](#windows-apps) | What every companion's WinUI project imports, last. |
| [`windows/screenshots.ps1`](#windowsscreenshotsps1) | The WinUI app's windows in light and dark. |
| [`windows/check-layout.ps1`](#windowscheck-layoutps1) | `screenshots.ps1` in every language, naming the languages whose text doesn't fit. |
| [`windows/store-release.ps1`](#windowsstore-releaseps1) | The Microsoft Store release in one command. |
| [`windows/smoke-package.ps1`](#windowssmoke-packageps1) | Installs a built `.msix` the way a customer gets it and checks it opens. |
| [`windows/check-winui.py`](#windowscheck-winuipy) | WinUI code that runs in Debug but breaks the Native AOT build or the XAML compiler. |
| [`windows/assets.py`](#windowsassetspy) | The MSIX logos and `AppIcon.ico` from the app icon. |
| [`windows/dotnet-sdk.ps1`](#windowsdotnet-sdkps1) | In CI, whether the runner image's .NET SDK will do, so a job skips `setup-dotnet`. |
| [`windows/check-sdk.py`](#windowscheck-sdkpy) | On a self-hosted runner, whether its .NET SDK builds the app's Windows projects, asked before anything builds. |
| [`windows/vm.sh`](#windowsvmsh) | Build and test WinUI from a Mac in a Parallels VM, with fresh NuGet metadata on a bump. |
| [`windows/ci-package.ps1`](#windows-releaseyml-and-windows-appyml) | In CI, one platform's package built and given the launch check its runner can run, the step both Windows workflows share. |
| [`windows-release.yml`, `windows-app.yml`](#windows-releaseyml-and-windows-appyml) | Reusable workflows: the Store release and the WinUI build check. |

Tests: `python3 tools/tests/run.py` (over `tools/tests/fixture-app`, a minimal app, the files side by side, `--jobs N`
at once; `tools.yml` runs them; Python 3.10 or later, which an older `python3` finds and re-runs under), and for the
landing package `npx vp test run` in `tools/landing`. `scripts/verify.sh --fast` runs only the tests that cover the
changed files, from the map in `tools/tests/covering.py`: a new tool or test file goes in it (`test_covering` says so).
In a Laching clone, `git config core.hooksPath .githooks` once makes `.githooks/pre-commit` run
`scripts/verify.sh --fast --staged` before each commit (`git commit --no-verify` skips it once).

An app without a phrase bank or a character (a reminder app, say) leaves `character` and `conformance` out of
`companion.json`: `l10n.py`, the store tools, `verify.sh` and the hook work as usual; `phrases.py`, `voice.py`,
`character.py` and `conformance.sh` say the app has no conformance section.

## Xcode builds share one compilation cache

Each xcodebuild the tools run passes `companion.xcode_cache_settings()`.
`screenshots.sh`, `sim.py`, `l10n.py` and `verify.sh`'s test get them from `companion.py env` as `$XCODE_CACHE`. The
settings turn on Xcode's compilation caching (`COMPILATION_CACHE_ENABLE_CACHING`, Xcode 26 and later). They also point
it at the cache Xcode keeps when a build names no derived-data folder: `~/Library/Developer/Xcode/DerivedData/CompilationCache.noindex`.
Without that, a build given `-derivedDataPath` keeps its cache inside that folder. A new worktree's first build of
`build/screenshots.noindex` then compiles everything again.

The builds that are only run, `screenshots.sh` and `sim.py` (`$XCODE_CACHE_MAPPED`), also map their paths
(`SWIFT_`/`CLANG_ENABLE_[PROJECT_]PREFIX_MAPPING`). The SDK, project and derived-data folders then leave the cache keys,
so a checkout at another path reuses the compiles too. On mybackhurts, a cold build into a second folder took:

| Build | No cache | Shared cache | Shared cache, mapped |
|---|---|---|---|
| Mac Debug | 40 s | 19 s | 8 s |
| iOS Simulator Debug | 33 s | 24 s | 9 s |

Mapping also writes those paths as `/^src`, `/^sdk`… into the debug info, `#filePath` and `.stringsdata`. `l10n.py`
reads strings from a build, and tests use `#filePath`, so both get the cache without the mapping.
`LACHING_COMPILATION_CACHE=0` turns the cache off for every tool. The cache holds about 0.4 GB per app for the Mac and
0.6 GB for the Simulator, and it's safe to delete.

## Adopting the tools in an app

The steps, from the submodule to an Android app's Gradle build: [`docs/getting-started.md`](../docs/getting-started.md).

## `companion.py`

Loads and validates `companion.json`; `get`, `path`, `root`, `validate`, `env` (paths and path patterns for shell;
it stops, naming the key, on a folder `companion.json` names that is a symlink out of the root),
`pins` (the Laching version everywhere it's pinned), `bump` (every pin to a release), `nuget-listed` (the wait for
NuGet.org that `bump` and the release run share), `link`/`unlink` (build against a Laching checkout): below,
[*Moving to a release, or trying one first*](#moving-to-a-release-or-trying-one-first);
`conform`, `agents` and `apps` (`conform.py`): below, [*Staying on Laching's tools*](#staying-on-lachings-tools);
`checks` (the app's own `verify.checks`, for `verify.sh`).

### Moving to a release, or trying one first

**`bump`** moves an app to a release in one go: every pin `pins` lists (`laching.tag`, the core package's `exact:`, the
XcodeGen spec's `exactVersion`, each `Laching.*` NuGet version, to the release's `LachingVersion`; the Kotlin build's `lachingVersion` is the submodule's own, so it follows the submodule), the
committed `Package.resolved` files, the submodule
(checked out at the tag) and the landing page's `@laching/landing`; it regenerates the Xcode project and prints `pins`.
It refuses a tag origin doesn't have, and changes nothing when the app is already there and passes the checks below
(a bump run again before its commit is refused for its own changes: commit them first).

**A bump is a commit of its own, on the default branch's tip, never part of a feature commit.** It rewrites the same pin
files every time (the workflows' `@vX.Y.Z`, `companion.json`, the gitlink, the XcodeGen spec, the Xcode project, the
`Package.resolved` files, `Package.swift`, the NuGet references), so two branches that each bump conflict on every one of
them. Before it writes anything, `bump` refuses (exit 1, the app untouched) an app with tracked changes not committed,
staged or not, and, once it has fetched the app's `origin`, a checkout that isn't level with origin's default branch
(`origin/HEAD`, else `origin/main` or `origin/master` when only one of them is there): a feature branch, commits not
pushed, or a branch behind. Untracked files stay out of it, and out of the commit: stage the paths it printed as
changed (the submodule's line, `laching → vX.Y.Z`, comes whenever the app's HEAD or index records another commit
for it, even when its checkout was at the tag already). The Laching submodule stays out of the refusal too, since the
bump checks it out at the tag: a `git pull` that moved its gitlink and left its checkout behind is no reason to refuse.
Bump on the default branch's tip or on a branch cut
from it (`laching-X.Y.Z`, for a pull request), commit `Laching X.Y.Z`, then merge the default branch into a feature
branch that needs the release. An app outside Git moves as before, and one without an `origin` is checked for changes
alone.

```sh
python3 laching/tools/companion.py bump 0.9.1   # in an app
tools/bump-apps.sh 0.9.1                         # in the Laching checkout: every app next to it, then each verify.sh --fast
python3 laching/tools/companion.py bump --no-wait 0.9.1   # without asking NuGet.org (bump-apps.sh --no-wait 0.9.1 too)
```

- **Before it writes anything, `bump` asks NuGet.org** whether it lists the `Laching.*` packages it is about to pin, at
  the version it pins them to: NuGet.org lists a version some minutes after its push, and a restore before that fails,
  then stays failed from that machine's http-cache (`dotnet nuget locals http-cache --clear`). While a package is
  missing, `bump` says what it is waiting for and asks again every 15 seconds; after 15 minutes it stops. Until NuGet.org
  lists them all, the app is untouched: the submodule isn't moved and no pin is written, so a wait that gave up, or
  was stopped with Ctrl-C, leaves nothing to undo.
  - Nothing is asked when no NuGet pin moves: an app without `Laching.*` packages, or one whose pins already name the
    release's `LachingVersion`.
  - Offline, or when NuGet.org can't be asked, `bump` stops at once with nothing written and names the way on:
    **`--no-wait`** pins unasked and says so. An error status (a 503, a 429) is NuGet.org's answer, not offline, so
    it's asked again, as is a failed request once NuGet.org has answered; a wait that never got a list of versions
    says it couldn't reach NuGet.org, not that the packages are missing.
  - `bump --wait-only X.Y.Z APP…` is that wait alone, once, for every package the named apps' bumps would pin; it
    moves nothing (it fetches the tag into each submodule, as `bump` does). `bump-apps.sh` runs it first.
  - The release run makes the same check as its last step (`companion.py nuget-listed X.Y.Z ID…`, which needs no
    `companion.json`), so a `bump` after a green run usually asks once and goes on.
- `@laching/landing` ships only when `tools/landing` changed, so the landing page gets npm's newest version at or below
  the release. Its lockfile follows through the landing
  tool's `install` (`landing.tool`), unless the tool is missing or the landing page has uncommitted dependency changes,
  which `bump` then says.
- The core package's `Package.resolved` is rewritten in place (its `originHash` is the SHA-256 of its manifest). The Xcode
  project's goes through `xcodebuild -resolvePackageDependencies`, because its `originHash` covers the checkout's path;
  without Xcode, `bump` says what's left.
- Nothing is staged or committed: commit the app's paths, and the landing page's change inside its own repository.

**`link`** builds an app against a Laching checkout instead of the release, so a change that spans Laching and the
apps can be tried in each of them before one tag covers the batch:

```sh
python3 laching/tools/companion.py link     # ../laching, next to the app (or: link PATH)
# build and test as usual: xcodebuild, swift test, dotnet build and test
python3 laching/tools/companion.py unlink   # before committing
```

- **Swift:** the XcodeGen spec's and the core package's Laching become `path:` packages, and the project is
  regenerated. SwiftPM names a local package after its folder, so keep the checkout's folder named `laching`.
- **.NET:** a `Directory.Build.targets` in the Windows folder (created, or added to before its `</Project>`) swaps each
  `Laching.*` PackageReference for a ProjectReference to the checkout's `dotnet/<Package>/<Package>.csproj`: no feed,
  no version, nothing to pack, and every build compiles the checkout as it is. The WinUI packages build on Windows
  only, as before.
- **Kotlin:** `link` writes `laching.kotlin.dir=<checkout>/kotlin` into the Android folder's git-ignored
  `local.properties` (the line the `settings.gradle.kts` in [`docs/getting-started.md`](../docs/getting-started.md)
  reads), so the included build is the checkout; `unlink` takes the line out again.
- **While linked, the link is a warning** from `pins` and `verify.sh` (the pins `link` switched to the checkout aren't
  compared, the others still are), so the trial's builds and the agents' Stop hook go on; the hook says once per
  session that the app is linked. **For a commit and in CI it's a failure**: `pins --staged`, which `verify.sh --staged`
  (the pre-commit hook) runs, and `pins` where `CI` or `GITHUB_ACTIONS` is set, so a linked app can't be committed
  or pass the workflows; `bump` refuses too.
- **`unlink`** puts back every file `link` changed, byte for byte, and the `Package.resolved` files and the project the
  linked builds rewrote, then regenerates the project. A file edited meanwhile keeps that edit: only the link's own
  change comes out. The record of the link is in the repository's git folder (`.git/laching-link`, one per worktree).
- The tools stay the submodule's: `link` switches the packages, not `laching/tools`.

### Staying on Laching's tools

`verify.sh` runs `companion.py conform` on every run, so an app's `verify.sh`, pre-commit hook and the agents' Stop hook
fail when the app drifts from the tools (each rule: `conform.py`'s docstring):

- **No copies.** A file named like one of the tools (by name without its extension: `smoke-package.ps1`,
  `check-winui.py`, `push.py` and `import.py` under the store listing, `store-screenshots.*`, `verify.sh`,
  `setup-linux.sh`, ..., and `store-packages.ps1`, which `store-release.ps1` replaced) is a thin wrapper: at most 12 lines
  of code that name `laching/tools/`. One that is the app's own on purpose (a conformance script writing the app's own
  vectors) goes in `conform.allow`, with why.
- **Wrappers of one form.** A wrapper calls the tool it's named after, sets `COMPANION_ROOT` to the app's root (the
  tools find the app from it, not from the working directory, so a wrapper run from anywhere checks the right app),
  forwards every argument and keeps the tool's exit status, so a failing check fails the caller. The templates, for a
  wrapper in `scripts/` (one more `..` per folder deeper):

  ```sh
  #!/bin/sh
  export COMPANION_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
  exec "$COMPANION_ROOT/laching/tools/verify.sh" "$@"
  ```

  ```python
  import os, subprocess, sys
  root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
  os.environ["COMPANION_ROOT"] = root
  sys.exit(subprocess.call([sys.executable, os.path.join(root, "laching", "tools", "l10n.py"), *sys.argv[1:]]))
  ```

  ```powershell
  $previous = $env:COMPANION_ROOT
  $env:COMPANION_ROOT = (Resolve-Path "$PSScriptRoot/..").Path
  try { & "$PSScriptRoot/../laching/tools/windows/screenshots.ps1" @args } finally { $env:COMPANION_ROOT = $previous }
  exit $LASTEXITCODE
  ```

  (`os.execv` and `runpy.run_path(..., run_name="__main__")` also pass for Python, but on Windows `os.execv` returns
  before the tool ends and loses its status; the PowerShell `finally` puts back what the session had before,
  so the variable doesn't outlive the call and a value the caller set (`vm.py` runs the wrapper in its own session)
  survives it.) `scripts/setup-linux.sh` runs first in a fresh clone, often one made without its submodules, so
  it checks Laching out before calling it:

  ```sh
  #!/bin/sh
  export COMPANION_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
  [ -f "$COMPANION_ROOT/laching/tools/setup-linux.sh" ] || git -C "$COMPANION_ROOT" submodule update --init laching
  exec "$COMPANION_ROOT/laching/tools/setup-linux.sh" "$@"
  ```
- **The reusable workflows**, at the release the app pins: an app with `windows.app` calls both
  `windows-release.yml` and `windows-app.yml`, and no workflow of its own publishes, smoke-tests or bundles Store
  packages, and an app with `mac` calls `macos-app.yml`. Every call of a Laching reusable workflow must name the pinned
  release, including calls inside `landing.dir/.github/workflows/`. The landing's `deploy.yml` calls
  [`landing-deploy.yml`](landing/README.md#checking-and-deploying-a-landing). `pins` checks those workflow tags and
  `bump` moves them even when the kit keeps its previous npm version. Commit the landing changes there first, then
  its gitlink in the app. An app's `core.yml` calls `core-linux.yml`, its `regenerate-vectors.yml` calls `vectors-linux.yml`, and its
  `copilot-setup-steps.yml` runs `scripts/setup-linux.sh` ([Linux checks](#linux-checks)).
- **A workflow only a dispatch starts doesn't cancel its runs.** With `workflow_dispatch` as its only trigger, no push
  supersedes a run, so `cancel-in-progress: true` would only let a second dispatch on the same branch cancel a run
  that is nearly done: it is `false` there. A workflow a push or a pull request also starts keeps its own choice, as
  does one that decides per run with an expression.
- **Agent hooks.** Each agent calls the app's wrapper,
  `.agents/hooks/hook.py`: the Python template above with `"..", ".."` for the app's root and
  `"laching", "tools", "hooks", "hook.py"` for the tool. A hook that calls `laching/tools/hooks/hook.py` itself fails,
  in Codex's `.codex/config.toml` or Copilot's `.github/hooks/*.json`. A
  missing wrapper also fails. Use PascalCase for Copilot tool events. For camelCase events
  Copilot sends `toolName` and `toolArgs`, for `PreToolUse` and `PostToolUse` the `tool_name` and `tool_input`
  the hook reads (`agentStop` keeps its name). For compatibility,
  the hook maps Copilot's own in either shape ([the hook](#hookshookpy)).
- **Linked skills.** A skill in `.agents/skills` named like one of `tools/skills` is a link to
  `../../laching/tools/skills/<name>`; the app's own words for it go in `.agents/notes/<name>.md`.
- **App instructions.** Use `owner` for work only the owner can do. `conform` flags the old agent and
  label names, a StoreKit-only rule in a Windows app, a Copilot SDK comment at odds with `setup-linux.sh`,
  and a missing npm cache for a landing with an npm lockfile.
- **Reviewers.** Apps using skills link `review-invariants`, `promote-from-app` and `release-android`
  (run the latter only for an Android app). Copy or link the two files from
  `tools/skills/review-invariants/agents/` into `.codex/agents/` (TOML) and `.github/agents/` (Markdown).
  `conform` checks both against their templates. Refresh copies when bumping. App rules belong in
  `.agents/review-appendix.md`. See [step 5](../docs/getting-started.md) for the commands.
- **Skill links.** Link both `.github/skills` and `.junie/skills` to `../.agents/skills`.
- **`store.microsoft`** is the schema's shape: `shots` and `publisher`, and `storeId` for the submission API.
- **The shared sections of `AGENTS.md`.** What every app tells its agents the same way (the shared checkout, Laching as
  a dependency, planned work in issues, sessions) is Laching's, in [`agents/shared.md`](agents/shared.md), `{laching}`
  read as `laching.path`. An app's `AGENTS.md` holds each section between its markers, and its own text goes after the
  closing line:

  ```markdown
  <!-- laching: Sessions -->
  ## Sessions

  Use ranges for large files (`hooks.bigFileLines`). Preserve concurrent work across handoffs.
  <!-- /laching -->

  The app's own line about sessions.
  ```

  `companion.py agents` writes them: a section between its markers is written over, a `## <heading>` of the same name
  without markers becomes the section (the app's old text stays below it, to prune), a missing one goes at the end and
  one Laching no longer ships goes; it writes nothing while a marker is never closed. `conform` fails on a section
  missing, worded otherwise, left unclosed or retired, so a change to `agents/shared.md` reaches an app with its bump,
  where `conform` asks for `agents`. An app without an `AGENTS.md` has none to check.
- **The Mac project.** An XcodeGen spec (`mac.projectSpec`) that links `LachingCompanion` includes Laching's template,
  `xcodegen/companion-mac.yml`, with `relativePaths: false`, and builds its app on `templates: [LachingCompanionApp]`
  ([*The Mac project*](#the-mac-project)).

`companion.py apps` (or `bump-apps.sh --report`), in the Laching checkout, lists the apps next to it:
the release each pins, how far behind the newest, the checkout it is linked to (`linked to <checkout> (companion.py
unlink)`), whether the pins `link` left alone disagree, and its conform problems; it exits 1 while they pin different
releases, or one is behind, linked or pinned to more than one release.

## `bump-apps.sh`

`companion.py bump` in every app checked out next to this Laching checkout (or the ones named), then each one's
`verify.sh --fast`; commits nothing. Each app's `bump` refuses its checkout when it has uncommitted changes or isn't
level with its origin's default branch ([a bump is a commit of its own](#moving-to-a-release-or-trying-one-first)): the
run reports `bump failed` for it and moves the others. Each moved app's pure suites (`swift test` on `mac.core`,
`dotnet test` on `windows.coreTests`, Gradle's `:<android.core>:test`: those this machine has the tools for; unlocked, as
`scripts/verify.sh` runs them) start in the background, each in its own process group so a run stopped (an interrupt, a
TERM, its terminal hanging up) stops them too, as it moves; the run waits for them, names each that failed and keeps its
log. Then `companion.py apps` reports, and its drift (an app behind this checkout's newest tag, linked, pins
disagreeing, apps on different releases) fails the run; last, each moved app's slow-checks command
(`cd <app> && scripts/verify.sh`), to start in the background. One run moves an app at a time: each takes a lock in the
app's Git folder (`laching-bump-apps.lock`, the run's pid inside), a second run on that app exits 2 naming the first,
and a lock whose run has ended (its pid gone, or no longer a `bump-apps.sh`) is taken over, under a second lock
(`<lock>.takeover`) so that of two runs finding it so, one does. The report places a release by this checkout's tags, so
before any lock a vX.Y.Z it lacks is fetched from its origin (the Release run tags on GitHub), and one the origin lacks
too refuses the run, exit 2, as a version that isn't X.Y.Z does at once. Before any app moves it waits once for
NuGet.org to list every package their bumps pin (`companion.py bump --wait-only`), so 15 minutes is the longest a
release NuGet.org never lists holds it up, not 15 per app, and when that wait gives up no app has moved. `--no-wait`,
anywhere among the arguments, skips that wait and is passed on to each `bump`. `--report` prints `companion.py apps`:
each app's pin against the releases, and whether it conforms. `bump-apps.sh` runs the Laching checkout's `companion.py`,
so it moves an app whose submodule predates `bump` (the example:
[*Moving to a release, or trying one first*](#moving-to-a-release-or-trying-one-first)).

## `release-gate.py`

The `release-mac` and `release-ios` skills' gate before submitting and tagging: the app's workflow that calls
[`macos-app.yml`](#mac-apps) must have passed on the exact commit the tag names (`gh run list --commit <sha>`), and no
check the agent hook recorded as skipped (`hooks/hook.py skips --json`) may cover a path that ships (anything outside
`windows.dir`, `android.dir` and `landing.dir`). For the Mac, a calling job that forwards `hosted` and doesn't set
`release: false` also needs the run's `Launch the Release app` step green (a job forwarding its own `release` input gets
`-f release=true` on dispatch too); each calling job is read on its own, so a helper job with `release: false` doesn't
turn the check off for the release job. The newest run on the commit that ended decides (`--dispatch` starts one when
there is none or after a cancelled run, on the origin branch whose tip is the commit), read with the workflows as the
commit has them at the repository's top (where GitHub reads them, whatever folder holds the app); a skip's paths count
from the app however written (relative or absolute), a skip over a shipped path holds the release whatever platform its
check tests (an Android replay skipped over `conformance/` holds the Mac), and the skips outside what ships are listed,
not blocking. When the Mac and the iPhone ship from one commit, gate the Mac first: its hosted run clears the `ios` gate
too.

```sh
python3 laching/tools/release-gate.py mac --dispatch   # no run on the commit yet: start one (pushed first)
python3 laching/tools/release-gate.py ios               # again once the run ends
```

Exit 0 the release may go ahead, 1 refused (why, and what clears it), 2 a usage or setup error, 3 a run on the commit
is still going or was just started: start the `gh run watch <id> --exit-status` it prints in the background and run
the gate again when that ends. It never pushes, tags or reruns anything; a hook without `skips --json` refuses.

## `l10n.py`

String Catalog gaps, work files for translators, apply with validation, `.resw`/`.po` exports and language-scoped phrases.

`sync` and `add` keep existing keys in their original order. Catalogs already sorted by Python stay sorted. In other
catalogs, `sync` keeps Xcode's placement of new keys when the others stayed in order. Otherwise new keys go at the end.
Changes to comments, extraction state and which keys are present still come from Xcode.

`apply` ends by regenerating the exports made from the catalog, in each port `companion.json` names (`windows.strings`,
`l10n.linuxPo`, `android.strings`) and whose folder exists: the files `check` compares, so `check` passes straight after
it with no export step, and an app without ports gets none. When an export fails, `apply` says why and that the catalog
was written, and exits 2. `export` ends with the batch's size (`3 distinct strings in 16 files`), which the
`localization` skill's threshold reads: under ten strings one sub-agent translates every language, from ten one per
language.

With `l10n.styleDir` set, `export` appends the language's style guide (`<l10n.styleDir>/<lang>.md`) to that language's
work-file `rules`, after the shared rules and the app's (`l10n.rulesFile`), so a translator has it without being told
to open a file; a language without a guide gets the shared rules alone and `export`'s line for it says which file to
write first. An app without the key gets the work files and the listing it always got, byte for byte.

## `l10n-style.py`

The mistakes a translator makes without knowing a language's conventions, caught by pattern across everything the app
says: the wrong form of address (Sie in German, usted or vos in Spanish, a casual ending in Japanese), another language's
letters or words (a Danish ø in Swedish, a traditional character in Simplified Chinese, a European Portuguese word in
Brazilian text), a cedilla ş/ţ in Romanian, half-width punctuation in Japanese and Chinese, a term the app decided
against, and a string left in the source language.

```sh
python3 laching/tools/l10n-style.py [--lang ja ko]   # 0 and `l10n-style: ok`, or 1 with one line per finding
python3 laching/tools/l10n-style.py --self-test      # every rule catches its `bad` examples and passes its `good`
```

`--lang` takes the codes as `languages.all` writes them (`pt-BR`, not `pt-br`): one the app lacks is refused with exit
2, so a mistyped code never reads as `ok`.

**What it never does: judge meaning.** It finds a known kind of mistake by pattern. A word taken in its other sense, a
calque, one thing called two names the rules don't list or a sentence that reads badly passes it; those are for the
second reader the `localization` skill asks for (a stronger model as a native copy editor, for a new language, a full
export, a store listing or a legal page). A passing check says the known mistakes are absent, not that the translation
is good. It writes nothing and reads no network.

**The keys**, all under `l10n` and all optional. Without `l10n.styleDir` the check fails with exit 2 (`--self-test`
then tests the shipped rules alone) and `verify.sh` doesn't run it.

| Key | What |
|---|---|
| `styleDir` | The folder with one style guide per language, `<lang>.md` (named as `languages.all` names the language), and optionally the app's `rules.json`. |
| `textFiles` | More JSON text files with one object per language (film or preview captions), each a surface named as the file without `.json`. `screenshots.store.captions` is read without being listed; its `shot` values name captures and are skipped. |
| `legalPages` | The legal pages, one HTML file per language: path templates where `{lang}` is the language code and `{lang:lower}` the code in lower case (`site/{lang:lower}/privacy/index.html`). Surface `legal`; the `head`, scripts and styles are no text. |

**What it reads**, each a surface a rule can name in `surfaces` (only there) or `skipSurfaces` (everywhere else): `app`
and `plist` (the String Catalogs, with every plural and substitution form), `landing` (`<l10n.landing>/<lang>.json`),
`store` (`<store.dir>/<lang>.md`: the fields alone, each the block under its `` ### … `field.id` `` heading as
[`store/check.py`](#storecheckpy) reads it, so the file's title and its notes for the maintainer are no text; without
the keyword and search-term fields, which are word lists), `legal`, and one per text file. A phrase the bank lists for
some languages only (`languages` in `<conformance.dir>/phrases.json`) is read in those languages and in no other. A
finding names the language, the surface and the key or line, the rule, the offending piece and why:

```text
de app:Say something: formal-address: “Sie” in “Bitte schließen Sie andere Apps.”: the formal Sie/Ihr; the app says du
de landing:hero.title: untranslated: “A friend at your desk” is the en text
```

**A rule** is a regular expression that must not match (`pattern`), the reason a translator is shown (`why`), examples
that prove it (`bad` must match, `good` must not), and optionally `unit` (`string`, the default, or `sentence`: each
sentence without its closing punctuation, for a rule about endings), `surfaces` or `skipSurfaces`, and `allow`:
patterns that let a unit by when a finding is right as it stands. An `allow` lets the whole unit by, with every other
mistake in it: a word that only looks like the mistake (« assez » beside a French -ez verb) is left out in the
`pattern` itself, with a lookahead, and `allow` is for a string that is right as a whole. Text is matched as a reader
sees it: without tags, entities and format specifiers. `untranslated` flags a string of at least `minWords` words (3)
that reads exactly as its source text; its `allow` patterns are matched against `surface:key`. A language-scoped phrase
has no source text to compare with (what the catalog keeps as its source is the line in its own language), so it is
never untranslated and needs no `allow`.

**Whose rules, and how they merge.** The rules about a language itself ship with Laching
([`l10n-style-rules.json`](l10n-style-rules.json)), written for the informal register of a friendly consumer app; no
rule there is about a product. The app's `<l10n.styleDir>/rules.json` has the same shape
(`{"untranslated": {...}, "languages": {"<lang>": [rule, ...]}}`) and is merged over them, language by language:

- A rule whose `id` the shipped rules for that language lack is **added** after them. That is where the app's terms go
  (`wrong-term`: "the app says Mac, never Rechner"); it needs a `pattern` and a `why`.
- A rule with a shipped rule's `id` **changes** that rule: its `allow` entries are added to the shipped ones, every
  other field it gives replaces the shipped one (a new `pattern` brings its own `bad` and `good`), and `"off": true`
  drops the rule, for an app that addresses its users another way. `{"id": "formal-address", "allow": ["^Sie kommen"]}`
  is a whole entry.
- `untranslated.minWords` replaces the shipped number; `untranslated.allow` is added.
- A language code the shipped rules lack gets its base language's (`es-MX` those of `es`); the app's entries are by
  the exact code.

A misspelled id is therefore read as a rule of the app's own and refused for having no `pattern`, with the language's
shipped ids in the message. A language needs a guide, and rules from one side or the other: for a language Laching
ships none for, the app's `rules.json` gives it an entry, where an empty list says there is nothing to check by
pattern. Either one missing is a finding. `--self-test` runs every merged rule against its examples, so an app's `allow`
or a changed pattern can't quietly stop a rule from catching what it is for.

`verify.sh` runs `l10n-style.py --self-test` and then `l10n-style.py` when a file it reads changes (the catalogs, the
landing i18n files, the store listing, the caption files, the legal pages, the guides and rules, `companion.json`, the
`laching/` pin), documentation included: the guides and the listing are Markdown.

## `phrases.py`

Keeps the catalog's `phrase.<id>` (and `.n` for jokes) keys in step with `phrases.json`; `check` also reports a phrase
whose weight is under 1.

## `voice.py` and `voice-review.html`

Records, reviews and publishes the character's voices with ElevenLabs; a clip per joke part.

## `character.py`

Compiles the app's skins (vector or raster; `characters` in `companion.json`) to the JSON and Swift both cores draw
from; `--check`.

## `synth.py`

The sound engine; the app's recipes module defines `sounds(engine)`; `--check`.

## `fonts.py`

Builds the display faces from pinned variable fonts (`fonts`, plus `fonts.faces` for an upright beside an italic; needs
fontTools).

## `screenshots.sh`

Window captures in light and dark (failing on the problems `ScreenshotCapture` reports: content taller than its window,
a shot not drawn or written; `--only` runs hidden, so the Mac stays usable, with `--front` for key windows; `--skin id`
wears that skin, owning in the sample store what unlocks it; `--themes dark` shoots one appearance; each window opens
once and is shot as soon as it has drawn, in light and then in dark). A language whose last run into the same folder
had no problems and whose inputs haven't changed since (the built app, its strings, `--only`, `--themes`, `--skin`,
hidden or front) is skipped after the build, with a line saying so (`stamps.py`). `--force` renders it anyway.
The script calls `capture-mac.py` with the build and those settings. For missing or edited files it asks the app
for just the affected windows and, when possible, one appearance. It keeps matching PNGs even if the app draws more.

## `store-screenshots.py`

- App Store images (`--lang LANG|all`: another language's windows are captured in it first, every language from one
  build of the app; `--only shot,…` re-renders those images alone and keeps the folder's others, refusing a folder
  that lacks them).
- The App Store's iPhone, iPad and iPhone Duo images (`--canvas iphone|ipad|duo`: the caption above the simulator's
  screen, from build/store-captures/ios/<device>/<lang>, into push.py's folders).
- Google Play's from the Android captures (`--canvas android-phone` 1080 × 1920 with the caption above the screen,
  `android-tablet` 2560 × 1600; Play's size limits checked).
- The Microsoft Store's (`--canvas microsoft`: `store.microsoft.shots`, the Windows captures in upload order, every other
  language's captured in one screenshot run, each centered unscaled on a 3840 × 2160 backdrop, or with
  `store.microsoft.captioned` laid out as the Mac's with its caption beside the window; refuses a capture larger than
  the canvas or one flat color, as before the window drew).

Each image depends on its capture, displayed caption, appearance, size, colors, fonts, compositor and Pillow version.
Portrait images share a text height so a taller caption can also move the other screens in that language. Unchanged
images stay on disk. Reasons go to stderr and paths stay on stdout in upload order. `--force` recomposes all selected
images and captures every requested localized Mac window again. A whole iOS or Microsoft render removes obsolete PNGs.

`screenshots.store.style` `zine` offsets the headline in the accent and frames the window in ink, `cjkFonts` sets a
language in its own face, with Japanese and Chinese broken between characters, and a caption's `ios`, `windows` or
`android` object replaces its fields on that platform's canvases.

Needs Python 3.11 or later with Pillow 13 or later, as [`screens.py`](#screenspy) does and through the same check
(`pillowcheck.py`), before it imports Pillow: run it with that venv's python
(`~/.venvs/screens/bin/python laching/tools/store-screenshots.py`), or it stops with the one line naming the command.

## `check-layout.sh`

`screenshots.sh` in every language (or the ones named), side by side and hidden, naming the languages whose windows
don't fit. One build serves every language; a language whose last check passed with the same inputs is skipped, and the
report says which (`--force` checks every one).

## `check-layout-android.py` and `avd.py`

The Android app's screens in light and dark (`ScreenshotRun` in `laching.android`), in every language (or the ones
named) on the AVDs of the `screens.platforms` entries captured on android (or `--devices`): each AVD boots once,
headless (`avd.py`: `emulator -no-window`, the status bar in demo mode at 09:41), from a snapshot: the first run on an
AVD cold-boots it, sets demo mode and saves the snapshot `laching-screens` (`laching-screens-camera` for a run with the
webcam, since a snapshot holds the camera setup), and later runs load it with `-no-snapshot-save`, so each starts from
the same memory and disk in seconds instead of a cold boot (`<avd>.avd/laching-screens.json` beside it records the
emulator's and the system image's revisions; a new emulator or image, a snapshot that doesn't load or `--cold`
cold-boots and saves a new one; an emulator that exits during the boot, as for an AVD this machine lacks, fails it
within seconds with its exit code), installs the Debug APK (built once, or `--apk`) and runs every language on it, one
launch per distinct shot env in screenshot mode with Laching's intent extras (`LACHING_SCREENSHOT_MODE`,
`LACHING_SCREENS`, `LACHING_LANG`, `LACHING_REGION`), naming the AVD and language of each screen that doesn't fit;
`--jobs` emulators at a time (`LAYOUT_JOBS`), `--font-scale 2.0` for the largest text, `--posture closed|half-open|open`
to fold a foldable AVD and `--orientation portrait|landscape` to turn the screen (else the platform's `posture` and
`orientation`). An AVD and language whose last check passed with the same APK and settings is skipped, and an AVD with
nothing left to check doesn't boot. Every boot starts at font scale 1.0, including a loaded snapshot. The default
and an explicit `--font-scale 1.0` share a cache entry. The SDK's `aapt2` separates translated strings by language
(`stamps.py`).
`--force` or `--cold` checks every requested language.

## `check-layout-ios.py`, `sim.py` and `layoutcheck.py`

The iPhone and iPad app's screens in light and dark (`ScreenshotCapture` on iOS), in every language (or the ones named)
on iPhone SE, the largest iPhone, iPad Pro 13" upright, turned and in a Split View third, and the iPhone Duo closed: one
launch per language on cloned Simulators side by side (`--jobs`, `LAYOUT_JOBS`; each clone boots once, its template
made with accessibility on), naming the device and language of each screen that doesn't fit (content taller than the
screen, text cut short or pushed off it). `--text-size` for Dynamic Type. A device and language whose last check passed
with the same build, strings in that language and settings is skipped, and no simulator starts when every one is
(`--force` checks every one).

`sim.py` (shared with `screens.py`) builds the app for the Simulator into one `build/ios-simulator.noindex` both tools
use, boots it (a second time only when its defaults weren't already written), clones it (`on_clones`; a killed run's
clones go at the next run) and launches it with `-AppleLanguages (<lang>)` and `-AppleLocale <region>` (en_US,
pt_BR…), logging each command with the seconds it took, as `avd.py` does; `layoutcheck.py` is the report both device
checkers end with.

## `stamps.py`

What each shot was rendered from, so `screenshots.sh` (and through it `check-layout.sh` and `store-screenshots.py`'s
Mac captures), `check-layout-ios.py` and `check-layout-android.py` skip the shots whose inputs haven't changed. A
stamp has three parts: the built app without its strings (every file of the `.app` but its `.lproj` folders and code
signatures, an executable up to its signature, since ad-hoc signing rewrites it when a string changes), the language's
strings (its `.lproj` folders and the ones it falls back to: its base language's, `Base`'s and the development
region's) and the run's settings. On Android the SDK's `aapt2 dump resources` separates localized string values
in `resources.arsc` by language, including sibling regions and resource IDs. Default strings and other resources affect
every language. Without a readable dump the whole unsigned APK counts. A changed build, settings or language
rerenders the selection. With the same inputs only missing or edited shots need repair. The layout tools preserve
matching files even when a device draws extra appearances. A failed retry leaves no successful run to skip.
Stamps live in `<mac.dir>/build/stamps/`, one file per output folder, never beside the shots.

An app's own capture script can use it too. `check` exits 0 to skip, 1 to render, 2 on error. Use `--begin` before
a render to invalidate a previous success. With `--begin --pending` the explanation goes to stderr and stdout lists
just the PNGs to repair, one per line. An empty list on exit 1 requests the entire selection. Record all its files
after a successful repair.

```sh
python3 laching/tools/stamps.py check OUT APP LANGUAGE [--select KEY] [--setting NAME=VALUE]... [--force] [--begin] [--pending]
python3 laching/tools/stamps.py record OUT APP LANGUAGE [--select KEY] [--setting NAME=VALUE]... SHOT...   # after a clean run
```

## `screens.py`

The same screens on the Mac, Windows, iOS and Android in any languages, from one manifest (`screens` in
`companion.json`: each canonical screen's shot on each platform): `capture` builds each platform once and runs them
side by side (the Mac hidden, its languages side by side; Windows in the Parallels VM through `vm.sh check-layout`;
iOS on simulators of its own on the newest runtime that runs each device, each booted once, each language one launch of
the app in screenshot mode, as `check-layout-ios.py` runs it, side by side on clones when a device gets more than one
simulator; Android on a headless emulator per platform (its `avd`), as `check-layout-android.py` runs it, from the
AVD's snapshot (`--cold` boots cold and saves a new one), a shot's `camera` giving the emulator the host's webcam, the
platform's `posture` folding a foldable and its `orientation` turning the screen; `--jobs` is the app processes,
simulators and emulators at once in all, shared among the platforms in proportion to their runs, at least one each;
`--themes` reaches every launch, so a capture of one theme never draws the other) into
`build/screens/<platform>/<lang>/<screen>-<theme>.png`, with every platform's problems in one `problems.txt` (a device
that never came up, or a platform whose capture stopped, is a problem for each of its languages); `compare`
makes one sheet per screen, language and theme (desktops on top, devices below, one height per row) and an
`index.html` to flip through them; `diff --against NAME` and `accept NAME` keep a perceptual hash per image, so a
review looks only at what changed. Needs Python 3.11 or later with Pillow 13 or later (older Pillows have heap
overflows, and macOS's `/usr/bin/python3` is 3.9, which no fixed Pillow supports), so run it with a venv's python,
which works under `-I` too:

```sh
/opt/homebrew/bin/python3.14 -m venv ~/.venvs/screens && ~/.venvs/screens/bin/python -m pip install 'Pillow>=13'
~/.venvs/screens/bin/python laching/tools/screens.py capture
```

Without them it stops with one line naming the command to run (that venv for an older Python, or for one run with
`-I` or `-s`, where pip `--user`'s Pillow never loads; this Python's own pip otherwise). It never runs another Python
instead. `pillowcheck.py` is that check, which `store-screenshots.py` makes too.

## `install-dev.sh` and `dev-icon.swift`

Run `"$PROJECT_DIR/../laching/tools/install-dev.sh"` as the Mac scheme's build post-action after signing.
It copies a local Debug build to `~/Applications/<mac.devAppName>.app` and registers that copy with Launch Services.
When `devBundleId` is set, the built product's `CFBundleIdentifier` must match it. A QA or preview build with a
different ID leaves the installed app alone. CI, Release and products without a readable bundle ID are skipped.
`dev-icon.swift` adds the DEV band to the icon.

## `conformance.sh`

Regenerates the app's vectors from its Swift core.

## `verify.sh`

Runs the checks that apply to changed paths, plus the pin check.

What `verify.sh` runs for a path (`--help` lists them): documentation (`.md`, `.markdown`, `.rst`, `.adoc`) leaves the
app checks alone, so only the store listing's check, [`l10n-style.py`](#l10n-stylepy) (with `l10n.styleDir`) and the
app's own checks marked `docs` see it, unless `--all`. The app's Swift is
`mac.app`, `mac.tests` and `mac.format`'s folders outside the core package; with `mac.iosScheme`, `xcodebuild test`
runs the iOS tests too, on `ios-destination.py --own "<name> verify"`. Which of the two a path asks for goes by its
folder: one under `<mac.dir>/macOS` asks for the macOS tests alone, one under `<mac.dir>/iOS` for the iOS tests alone,
and every other path (shared sources, the tests, the core, the project's spec, the vectors) and `--all` for both, so
a Mac-only edit boots no simulator. The simulator stays booted for the next run; `--shutdown-simulator` shuts it down
after the tests, and before them in case a run was stopped and left its test host there. `--staged`, the pre-commit
hook's mode, generates the Xcode project from the index in a scratch copy, so another session's untracked sources
don't count.
The WinUI app builds when the app, the Windows core it references, `Directory.Build.props`,
`Directory.Packages.props` or `global.json` changes: on a Mac in the Parallels VM, for the VM's own platform (a
compile error shows on either, and the app's Windows workflow builds both); `--both-platforms` builds x64 and ARM64
there. `--no-vm` (or `LACHING_NO_VM=1`) leaves the VM to a session that holds it, and while another run holds it the
build is skipped, not waited for: the `skip` line says the VM is busy and names that run. Its `dotnet` checks (the C#
format, the Windows tests, the WinUI build) run in `windows.dir`, as
CI's do, so a `global.json` pin there that no installed SDK meets fails them ([*Windows apps*](#windows-apps)). On a
Mac, Gradle gets Homebrew's openjdk@17 and Android Studio's SDK unless `JAVA_HOME` and `ANDROID_HOME` are set.
`verify.sh` runs `character.py --check` and `synth.py --check` when their inputs, their outputs or the `laching/` pin
change.

The slow checks that share no build folder and no device run side by side, so a run takes about as long as its
slowest group: the macOS tests, the iOS tests (each `xcodebuild` has its own DerivedData), `dotnet` on this machine,
the build in the VM, the Windows images, Gradle with the app's own slow checks, and the landing build. The checks of
one group run in sequence. A run that regenerates the vectors does that, and the core package's tests, before the
others start, because every other check reads the vectors; the vectors it rewrote are changed paths from then on, so
the checks that read them run in the same run, over the new ones. Each check's lines are held back and printed in the
order a serial run prints them, a failure with its own log, and the exit status is the same. `--serial` (or
`LACHING_VERIFY_SERIAL=1`) runs them one after another, each printed as it ends, to debug a check that fails only
beside another; that is also what Git Bash on Windows does unless `LACHING_VERIFY_SERIAL=0`.

Each slow check that ran and passed leaves a line in the repository's git folder (`laching-slow-checks.log`, one per
worktree: when it started, the Stop hook's names for it, its command), which is how [the hook](#hookshookpy) knows
what ran since an edit. The lines are written in the checks' order, whichever ended first. The Xcode tests leave one
line, naming the schemes that ran, when every run the paths asked for passed; when only one of two schemes ran, its
kind is scoped to that scheme's folder (`xcodebuild-test@<mac.dir>/macOS/`), so the hook still asks for the other
scheme's and the shared files' tests. `--help`, `--fast` and a check that failed leave none.

A run with no failures or skips also leaves a separate `verified` line for the shell advisory. It records
the start time in nanoseconds, whether the run was fast, and the paths checked. Ambiguous lists (over 200
paths or a comma in a path) and staged runs with unstaged tracked changes leave no receipt. The hook ignores
a receipt if the file changed during or after the run. A fast run cannot cover a path that needs a slow check,
including an app's own slow `verify.checks` entries.
These lines never waive a required check or clear an open skip.

A check that was skipped or stopped past its time (`--no-vm`, a busy VM, a missing toolchain, an app check's exit 77,
`LACHING_CHECK_SECONDS`) leaves a line there too: `skip`, when, the hook's kind for it (else its name), why, and the
changed paths it covers, comma-separated (none for all of it). It stays open until the check passes over those paths:
a slow check's line as above, or an `ok` line for a fast or an app check that had one open (and for `verify.sh` itself
after a whole run that fails nothing). `hook.py skips` lists the open ones ([the hook](#hookshookpy)). Past 400 lines
the log keeps its last 200, behind a line for each skip still open (when `hook.py skips` can't say, the skip and `ok`
lines it drops).

The app's own checks, which a copied `verify.sh` used to hold, are `verify.checks` in `companion.json`: each a `name`, the
`paths` that trigger it (an extended regular expression), the command to `run` (bash, from the root), `slow` for one
`--fast` skips, `docs` for one that documentation changes trigger too (a skill folder's links, say) and `lock` for a
build lock it holds while it runs (`check … locked <lock>`, below), so that two checks building in one folder, or two
runs of one, wait for each other. A check that can't run on this machine (a missing toolchain) prints why and exits
77: `verify.sh` lists it under `skip` with that line, doesn't fail and notes it as an open skip, so the Stop hook keeps
reminding of it. Status 0 is for a check that ran and passed.

## `verify-lib.sh` and `verify-lock.py`

The shared harness owns execution, progress, timeouts, process cleanup, named build locks and changed-path discovery;
apps register their own checks.

The shared `verify-lib.sh` also supports app-owned check selection: source it from the repository root, call
`discover_changes "$root" "$landing"` after parsing `mode`, `base` and `paths`, then register `check`, `skip`,
`summary` and `finish` calls. `find_tool <name> <package-dir>` resolves a global CLI or the package's
`node_modules/.bin` installation. Submodule discovery removes the parent Git hook's repository variables.

Each check runs in its own process group. Progress appears after ten seconds and every five minutes; after
`LACHING_CHECK_SECONDS` (default 1800), the check fails and its process group is stopped. Interrupting the verifier
also stops its active group. `LACHING_PROGRESS_SECONDS` and `LACHING_PROGRESS_INTERVAL` change progress intervals;
`LACHING_VERIFY_TIMING=1` adds elapsed times. A check stopped at its limit says so,
`FAIL  <name>: stopped after <N> s (LACHING_CHECK_SECONDS=<N>)`, before the end of its log. Each check leaves
`verify_outcome` (`ok`, `fail`, `skip`, or `timeout`, a failure too) and `verify_why` (a skip's last line, a timeout's
limit); with `verify_checked` set to a function's name, a check `check` runs calls it as it ends,
`<function> <name> <outcome> <why>`, and a queued one is the caller's through `queue_after`.
`check "name" locked <build-name> <command...>` serializes a build across verifier sessions in this checkout. Locks live
in `build/verify-locks` (or `LACHING_VERIFY_LOCK_DIR`); `verify-lock.py` holds an OS advisory lock in a process group
separate from the build. The verifier stops the build and its descendants before releasing the lock, including on
timeout or interruption. OS locks also release if their holder crashes. The persistent
lock files are diagnostic and can contain an old PID; stale contents never prevent acquisition. Keep these files in
place while builds are running, so every process locks the same file.

`queue <group> "name" [locked <build-name>] <command...>` holds a check for `run_queued`, which runs the groups side
by side and the checks of one group in sequence, then prints every check as `check` would, in the order queued: a
check's lines never mix with another's, a failure keeps its own log, and `finish` exits as after a serial run. Put
checks that share a build folder, a device or a Gradle project in one group. A queued check reads `/dev/null`, not the
terminal, and has the same progress lines, timeout and lock as `check`. Set `queue_after` to a function's name to hear
of each check as it is printed: it gets the check's index (0 for the first one queued), with `${queue_result[index]}`
`ok`, `fail`, `skip` or `timeout` (stopped after `LACHING_CHECK_SECONDS`, a failure too), `${queue_why[index]}` why it
skipped or stopped, and `${queue_started[index]}` the epoch second it began. Interrupting the verifier stops every
running group, and a check whose verifier was killed outright stops by itself within seconds.
`LACHING_VERIFY_SERIAL=1` makes `run_queued` run the checks one at a time in the order queued, the default on Git Bash
for Windows; `0` forces side by side.

## `ios-destination.py`

The `-destination` for the iOS tests: an iPhone on the newest iOS this Xcode has, or with `--own NAME` a simulator of
that name (the same model, made on first use) that the Simulator panel and the screenshot runs never boot.

## `setup-linux.sh`

Prepares a Linux container (cloud agents): submodules, .NET (the newest 11.0 SDK, and the one the app's
`windows/global.json` pins when the newest doesn't meet it), landing dependencies, and for an app with an `android`
section a JDK 17 and ktlint. The app runs this script in `copilot-setup-steps.yml` ([Linux checks](#linux-checks)).
Later steps inherit `PATH` and `DOTNET_ROOT` through `GITHUB_PATH` and `GITHUB_ENV`.

## The store listing: `store/`

The store listing (`store` in `companion.json`): one check against every store's limits, then a tool per way it reaches
a store (two for the Microsoft Store: the Partner Center import and the submission API).

### `store/check.py`

Each field against the stores' limits (with `store.apple.ios`, the iPhone and iPad version page's too; with
`store.google`, Google Play's `google.*` fields: title 30, short description 80, full description 4000, each product's
name 55 and description 200; Google Play's push is `push-google.py`).

### `store/push.py`

App Store Connect (text, in-app purchases, screenshots, previews, review notes, and a universal app's iOS page and
iPhone and iPad screenshots; `--status` reads only). `--build N` selects a processed build by platform, marketing
version and build number. A build with the same number on an older iOS version cannot end the wait.
`--wait-build [minutes]` (30) waits for App Store Connect to process it, asking every 30 seconds, and stops at once on
a build that ends `FAILED` or `INVALID`. A version's copyright and release type follow `store.apple.copyright` and
`store.apple.releaseType` when they are set; without one, the version keeps its own.

For versioned App Review instructions, set `store.apple.review.templates` to the paths under `store.dir` keyed by
`MAC_OS` and/or `IOS`. Start each template with `# App Review MAC_OS` or `# App Review IOS`. The remaining text must
contain both `{version}` and `{build}`. Keep it free of contacts, credentials and private details. The tool reads the
selected archive and checks its embedded app, platform and bundle ID. It refuses to mix platforms in one push.

```sh
python3 laching/tools/store/push.py --archive <Mac.xcarchive> --only text,review --wait-build
python3 laching/tools/store/push.py --archive <iOS.xcarchive> --only ios-text,review --wait-build
```

Add `--create` for a new version. Review the preview before `--apply`. The tool checks the attachment, writes only
the notes field of the review details and reads it back. A replacement archive supplies a new build number.
Without templates the existing `store.apple.review.notes` file still works.

### `store/review.py`

Preview one or both platform releases from an archive or its release tag. The preview uses GET only.

```sh
python3 laching/tools/store/review.py --mac mac-2.0-15 --ios ios-2.0-9
```

Check the tag's commit and CI gate, TestFlight, attached build, pending items, release mode, listing and
platform instructions. The owner tests these exact builds and explicitly approves submission. Only then add
`--submit` and the printed `--tested TAG@COMMIT` for every selected platform. A replacement needs new approval.
Submit a version alone. Handle purchases or other extra review items with the owner in App Store Connect.

After an interruption, repeat the preview from the same clone. The tool records the pending operation and IDs
in the shared Git directory (`apple-review-mac.json` or `apple-review-ios.json`). It skips sent versions and
can resume a matching single-item draft or its own empty draft. An uncertain write is never repeated automatically.
If the next preview still reports an unresolved request, inspect the submission with the owner before reconciling
the local record. This command never cancels reviews, changes the release mode or edits an attachment.

### `store/import.py`

A Partner Center import folder, always in parts of at most 20 MB and 6 languages (`partN/`, imported one after another:
one big import fails). The optional `ms.whatsnew` field holds the public release notes (up to 1,500 characters,
including line breaks). Languages without that field go in separate parts that omit the `ReleaseNotes` row.
An empty cell would erase the saved translation.

### `store/push-microsoft.py`

The Microsoft Store through the Partner Center submission API (`push-microsoft.py status|prepare|commit`: the bundle,
the listing text, screenshots and art into a new submission from the last published one, dry run without `--apply`;
`store.microsoft.storeId`; the credentials of one Entra application for every app of the account, set up as
`store/microsoft-api-setup.md` says). The `text` step includes `ms.whatsnew`. To change just the public notes on
existing languages in a new draft, preview `prepare --only release-notes` and check which languages change.
Add `--apply` to save and read them back. Repeat the comparison with `verify-notes ID [lang ...]` before certification.
The separate `--notes FILE` option supplies private certification instructions.

### `store/push-google.py`

Google Play through the Play Developer API (`push-google.py status|prepare|release`; dry run without `--apply`;
`store.google.packageName`; a service account's JSON key, set up as `store/google-api-setup.md` says).

- `prepare [--only text,graphics,products] [lang ...]`: the listing text in every language, the icon, feature graphic
  and phone and tablet screenshots in one edit, and `store.apple.iaps` as one-time products priced in USD and converted
  per region. Text updates keep each language’s existing preview video. If Play returns a different or missing
  preview, the tool discards the edit before committing it.
- `release <bundle.aab> --track <track> [--rollout <percent> | --draft]`: in one edit, uploads the signed app bundle
  (`edits.bundles.upload`) and sets the track's release to its version code (`edits.tracks.update`): to every user of
  the track (`--rollout 100`, the default: status `completed`), to a percentage of them (a staged rollout: `inProgress`
  with `userFraction`; run it again with a higher number to raise it) or as a draft. `--track` has no default and has
  to be a track `status` lists. A bundle Google Play already has, by its SHA-256, isn't uploaded again, so the same
  file goes on to a second track; a track that already has the release is left alone and nothing is committed. A
  release the track already has for that version code (a draft, a staged rollout being raised or completed) is sent
  back as Google Play gave it, with its name, release notes and country targeting, and only its status and share of
  users changed: the update replaces the release whole, so what is left out would be cleared. The dry run asks Google
  Play for the tracks and the bundles, names what such a release keeps and writes nothing; without credentials it reads
  the file alone. Before committing, the tool checks the returned SHA-256 and version code of a new upload,
  then checks that the requested track lists that code once with the requested status and rollout. A mismatch
  discards the edit. The response describes the open edit. Check the saved track and tester access separately
  after a successful commit.
- `status`: the languages, graphics, tracks with their releases, and products Google Play has. A refused track list is
  reported in its place and the rest is printed.

It never uploads an app's first bundle (the API refuses an app until Play Console has had one by hand), writes no
release notes of its own, names no new release, and never halts or removes one. The skill is `release-android`.

## `landing/`

`@laching/landing`, an npm package (Node 24): a landing page's localized pages, legal pages, sitemap, `_headers` and
social cards as Vite plugins, the character's recorded voices for the page (`createVoices`: the clips `voice.py`
rendered, a joke's parts and the beat between them; `snapshotVoices` keeps the page's cut in the landing's repository),
and `laching-landing check`, an offline check of the built site (links, hreflang, the legal pages; `checkLanding` as a
function). Published to npm by `release.yml`; the app's landing repository depends on it by version.

## `hooks/hook.py`

Agent guardrails: generated files, the stop-time checks (ktlint over the Kotlin files an agent edits), the Windows and
Android parity reminders. Wiring it into Codex and Copilot: [`docs/getting-started.md`](../docs/getting-started.md),
step 4. Copilot's camelCase `preToolUse` and `postToolUse` (`toolName`, `toolArgs`) are read as the PascalCase events
are, though `conform` asks for the PascalCase names. In either shape the hook maps Copilot's own tool names (`bash`,
`powershell`, `view`, `edit`, `str_replace_editor`, `create`, `apply_patch`) to normalized names, and reads an edit whose
input is patch text as `apply_patch`. A hook that crashes, or exits on a bad `companion.json`, fails open (exit 0) and
tells the user: `hook.py <mode> failed open: <error>`, in a `systemMessage`.

The hook reads the guards, the slow-check table and the parity patterns (`hooks.*`) from `companion.json`, and
fails open when the file is missing or invalid. It guards what Laching's generators write without being told, each
refusal naming the command that rewrites the file: `character.py`'s character vectors, `<Skin>Art.swift` files and,
for raster skins, its asset folders (from `characters`); `synth.py`'s `.wav` files (from `sounds`); and
`dev-icon.swift`'s `AppIcon-Dev.appiconset` PNGs under `mac.dir`. Every app also has, from the folders its
`companion.json` names, four guards it can turn off by name in `hooks.unguarded`: `screenshots` (what the screenshot
runs write to `screenshots.out` and `windows.screenshots`, never read or edited, a `README.md` there aside), `appIcon`
(the `AppIcon.appiconset` PNGs under `mac.dir`, which the app's icon renderer writes), `windowsAssets` (the images
`windows/assets.py` writes to `windows.assets.out`) and `gradleWrapper` (`gradlew` and `gradlew.bat` in `android.dir`).
An app's own `hooks.guards` entry on the same file gives its own reason. Any other file only the app's own script makes
is a `hooks.guards` entry. On macOS and Windows the hook matches guard patterns regardless of letter case.
A symlink loop in a path named by `companion.json` blocks the call and identifies the path. Guards apply through
a link and by its target for named folders and their immediate links, except links to ancestors. The hook spends
up to 25 ms checking two more levels of directories for links, without following them into other trees. For links
beyond that depth or time budget, use the path through the link so the guard can match it. The hook also refuses to load any text file
over `hooks.bigFileLines` lines (600) whole: a `Read` without `offset`/`limit`, `cat`, or `sed` without a range; the
refusal names the outline command (`grep -n '^\(func\|class\|...\)'`) to run first. It refuses a foreground shell
command that only waits: nothing but a `sleep` of `hooks.foregroundSleepSeconds` (30; 0 disables) or longer (its
numbers read as `sleep` reads them, `1e3`, `0x258` and `+600` too), with or without an `echo` beside it or a reader
that only passes on what it reads piped to or from it (`sleep 600 | cat`, `sleep 600 | tee log`: the pipeline waits
for the `sleep`), or a loop around a `sleep` that waits for something: a `while`/`until`, or a `for` that leaves on a
`break` and would sleep that long in all its rounds (`$(seq 60)` rounds count as many). The refusal names what to do instead: run the long
command itself in the background, where the harness reports its exit, and watch a
CI run with one background `gh run watch <id> --exit-status`. The same commands in the background pass (the tool
call's `run_in_background`, or an `&` behind the `sleep` or the loop), and so do a shorter pause between two steps
(`sleep 5`), a `sleep` beside the command's own work (`cat log; sleep 600`, `sleep 600 | nc host 80`), a few short
retries, a `for` loop that waits for nothing, a `while read` over lines, and a `sleep` the command only names: in a
heredoc, a quoted string, a script it writes.

On `Stop` it tells the user, once per compaction cycle, when the session context is past `hooks.longSessionTokens`
(130000; 0 disables), so the next task goes to a fresh session. On `SessionStart` after a compaction or a resume
(`hook.py resume`) it prints where the session was, as the agent's context: the files it edited, the slow checks it
ran, the branch, git status and the recent commits (nothing when the tree is clean and the session has no log). At a
session's startup it only tells the user when the app has Git hooks (`.githooks`) this checkout doesn't run
(`core.hooksPath` unset), so its commits skip the pre-commit checks; under CI (`CI` set) it says nothing.

On `Stop` it also runs `verify.sh --fast` on the session's edits, unless that state already passed them: most stops
come with no edit after the last one. A pass is remembered in the session's own log (beside its edits and runs, under
`$TMPDIR`) with a hash of what the hook can see the checks depend on: the edited files (path, size, modification and
change time; a deleted one as gone), the app's `verify.sh` wrapper, `companion.json`, whether the app is linked, and
the working trees of the app and of Laching as Git sees them (the commit checked out, and every staged, changed,
untracked or conflicted path with its size and times, read into a submodule that has changes). The next stop with the
same hash runs nothing; after an edit, a commit, a checkout, a pin bump or a file a command rewrote the checks run
once more, also when another session changed the checkout. A failure or a timeout is never remembered, and neither is
anything in an app outside a Git repository, where every stop runs the checks. The hash is read before the run, so a
run that rewrote a file is followed by one more. What it can't hold: a file Git ignores that the session didn't edit,
a tool installed or removed on the machine, and what a check fetches (the voices' pushed pointer); `verify.sh --fast`
by hand checks those. A run that doesn't finish in 150 s (leaving the rest of the stop room under the agents' 180 s
timeout) is stopped with what it started and blocks the stop: it asks for the run in the background (or, when one the
agent sent there after the edits covers the files, to wait for it), or a line
`skipped verify.sh --fast: <reason>`, which the next stop reads as for a slow check (below), and is an open skip over
the files until a run passes. Without a bash to run `verify.sh` (Windows without Git for Windows) the skip is open too.

The same stop names the slow checks (`hooks.slow`, and the built-in ones for the sides the app has) whose paths
changed since they last ran. A slow check counts as run when
`verify.sh` ran it and it passed, which `verify.sh` notes itself ([*`verify.sh`*](#verifysh)), or when a command of
the agent's ran it (`swift test`, `./gradlew :core:test`, a `hooks.slow` entry's `ran`). A run over part of a check,
which `verify.sh` notes as `<kind>@<path prefix>` (the Mac scheme's tests alone), counts for the files under that
prefix only: a file both schemes build still asks for the whole check. The hook hears of a command
that succeeded, so the check has to be what the command runs and what decides its exit status. It reads the command as
the shell splits it (at `;`, `&&`, `||`, `|` and newlines, without heredoc bodies, quoted strings and comments) and
looks for the check at the start of a part, after a `cd … &&`, variable assignments and a wrapper such as `time` or
`env`; a subshell's parts and those of `bash -c '…'` count too. So a `grep`, an `echo`, a commit message or a heredoc
that names a check records nothing, and neither does a check behind `|`, `;` with more after it, `||`, `&`, `if`, in a
loop or `if` body or inside `$(…)`: `dotnet test | tail` succeeds whatever the tests did. `swift test && git status`
counts, and so do `{ swift test; } 2>&1`, a pipe after `set -o pipefail`, and a failure that ends the shell whatever
follows, in a loop too: `swift test || exit 1`, or any check after `set -e` (but in an `&&` list before its last
command). A check that ran in the background (or was sent there when it ran too long), or ran only some of its tests
(`--filter`, `--skip`, `--tests`, `-only-testing`, `-skip-testing`), doesn't count either; `dotnet test <project>` counts
for that project's check only. When a check ran in one of these ways after the last edit, the reminder says so next to
its name. A `ran` pattern goes by the same rule: it matches from a part's first word, or from the
script an interpreter runs (`python3 scripts/shots.py`). A command that only names `verify.sh` (`--help`, a `grep` of
it, a run that failed) counts for nothing. An entry of the app's own in
`hooks.slow` therefore needs `ran`: `companion.py validate` says so. A built-in check whose tool was asked only for its
help, its version, a listing or a dry run (`swift test --help`, `swift test --list-tests` or `-l`, `xcodebuild -list`,
`xcodebuild test -enumerate-tests`, `./gradlew test --dry-run`, `./gradlew test --status`, `vm.sh build --help`) ran
nothing and counts for nothing. The
hook reads the options before a `--` only: after it the words belong to the tests where the tool passes them on
(`dotnet test -- --help` runs the tests, so it counts) or are `vm.sh`'s ARGS. `conformance.sh` takes no options and
always regenerates the vectors. The reminder names each check with the edited
files that ask for it (those of its paths edited since it last ran; checks the same files ask for share a line), then
`verify.sh` on those files alone as what to run: after a C# file and a Markdown file, the Windows tests are named for
the C# file and the command has no other. So `verify.sh` runs a built-in check for the paths `hooks.slow` gives it as
well as for its own (`companion.py slow` matches them as the hook does, as Python regular expressions, so a lookahead
in one works in both); the APK build is the app's own `verify.checks` entry. A check `verify.sh` skips on this machine
(`--no-vm`, a missing toolchain, an app check that exits 77) is still named, with why it skipped before. While the
app is linked to a Laching checkout the hook says so once per session and blocks no stop for it.

The reminder asks for a line of its own for each check the agent skips, `skipped <check>: <reason>`, the check by its
kind (`swift-test`) or its label. A check that a command the agent sent to the background after the last edit of its
files runs (the check, or `verify.sh` over every change or over those files) is named as running there since then,
and not asked for again; when every one is, the stop asks the agent to wait for them or tell the user they're still
running. The hook never hears such a command end, so it counts until the first stop after it (the stop that retries a
block too) and 30 minutes at most. The hook logs each block (the kinds and their files) in the session's log, and at
the next stop what came of each: ran, when it ran over its files since; else skipped for the line's reason; else
running in the background, when a command there runs it as above, before the block or after it, which `verify.sh`'s
own lines then account for; else skipped with *stopped without running it or saying why*. On the
stop that blocks, the agent hears the stop's notes for the user too, and the user hears them at the next stop. A skip
is also an open one in `verify.sh`'s log, beside the ones `verify.sh`
notes itself, until the check passes over its files: `hook.py skips` lists them, a line each,
`<check><TAB><reason><TAB><paths>` with the paths comma-separated (none for the whole check), and `hook.py skips --json`
as a list of `{"check", "reason", "paths", "at"}` (`at` in epoch seconds); both exit 0.

The nonblocking shell advisory separates files named by the command that overlapped the write from other
changes in `git status`. Timing alone cannot identify the writer in a shared checkout. Git-ignored outputs,
edits recorded since the write by any session in this checkout and paths covered by a clean `verify.sh` run
are omitted. Session logs under `$TMPDIR` are grouped by a hash of the checkout root to separate worktrees.
Each file is reported once until it changes again. A background command counts until the first stop after
it, for at most 30 minutes.

Under Copilot's cloud coding agent (`agentStop`, `hook.py cloud-stop`) the stop runs `verify.sh` over the branch's
changes. A failure blocks the stop, and so does, once, a run that didn't start or finish in 25 minutes: it asks the
agent to say so in the pull request, and is an open skip of `verify.sh` until a whole run passes. Once holds whatever
the stop sends: the stop that retries a block (`stop_hook_active`, or Copilot's `stopHookActive`) runs nothing, and
neither does any stop for 50 minutes after that skip.

## `skills/`

`localization`, `add-phrase`, `add-setting`, `conformance`, `voice`, `windows-port`, `release-mac`, `release-ios` (a
universal app's iPhone and iPad version), `release-windows`, `release-android` (an app with an `android` section: the
bundle to a Google Play track), `promote-from-app` (moving shared code out of consumers), `review-invariants`, `landing-copy` (what the landing page says when a platform, store
or purchase changes, then `laching-landing check`).

They read the app's prose from its `DESIGN.md` (the character's voice, the glossary, the palette) and from
`.agents/notes/<skill>.md` when present (voices chosen, the team ID, who reviews which language), and each
language's conventions from its style guide (`<l10n.styleDir>/<lang>.md`, which `localization` has written before a
language is translated);
`review-invariants` adds the app's `.agents/review-appendix.md` to its checklist. An absent or null
`review.camera` forbids camera access. A regex allows camera code only in matching repo-relative paths,
subject to the app's consent rules. Microphone access stays forbidden. The reviewer and Stop hook check
`hooks.macUI` and optional `hooks.iosUI` against each configured target (`hooks.windowsUI`, `hooks.androidUI`).

Linking them into an app, and the
links Copilot and Junie find the skills through: [`docs/getting-started.md`](../docs/getting-started.md),
step 5.

## The Mac project

A companion app's Mac project is generated by XcodeGen from its spec (`mac.projectSpec`), and the part every companion
writes the same way is Laching's, [`xcodegen/companion-mac.yml`](xcodegen/companion-mac.yml): the project's options
and build settings (Swift 6, macOS 14, ad-hoc signing outside Release, String Catalogs), and three templates. The
app's target on `LachingCompanionApp` gets its folder (named like the target) with the fonts as a folder reference,
Laching's products, the Info.plist keys every companion sets, the sandbox and nothing else, the App Store icon and
signing in Release and a separate Dev app in Debug; its tests on `LachingCompanionTests` are hosted by the app
(`templateAttributes: app`); its scheme on `LachingCompanion` builds both, installs the Dev copy after a Debug build and
tests in English. The spec keeps what is the app's own: its name and bundle ID prefix, the packages (Laching at the
release `bump` moves, the core), more sources and dependencies, Info.plist keys, bundle IDs, display names and team, and
its StoreKit file:

```yaml
name: Example
include:
  - path: ../laching/tools/xcodegen/companion-mac.yml   # from mac.dir to laching.path
    relativePaths: false                                # the template's paths are the app's
options:
  bundleIdPrefix: com.example
packages:
  ExampleCore:
    path: ExampleCore
  Laching:
    url: https://github.com/vmihalachi/laching
    exactVersion: X.Y.Z
targets:
  Example:
    templates: [LachingCompanionApp]
    dependencies:
      - package: ExampleCore
    info:
      properties:
        CFBundleShortVersionString: "1.0"
        CFBundleVersion: "1"
        CFBundleLocalizations: [en, it]
        LSApplicationCategoryType: public.app-category.lifestyle
        NSHumanReadableCopyright: "© 2026 Example"
    settings:
      base:
        PRODUCT_BUNDLE_IDENTIFIER: com.example.app
        APP_DISPLAY_NAME: Example
      configs:
        Debug:
          PRODUCT_BUNDLE_IDENTIFIER: com.example.app.dev
          APP_DISPLAY_NAME: Example Dev
        Release:
          DEVELOPMENT_TEAM: ABCDE12345
  ExampleTests:
    templates: [LachingCompanionTests]
    templateAttributes:
      app: Example
schemes:
  Example:
    templates: [LachingCompanion]
    templateAttributes:
      app: Example
      tests: ExampleTests
    run:
      storeKitConfiguration: StoreKit/Products.storekit
```

A target's own keys merge over a template's: its lists after the template's (the core after Laching's products), its
mappings key by key. With `relativePaths: false` the template's paths (`Example/Info.plist`, the scheme's
`scripts/install-dev.sh`) are the app's, not the template's folder's; without it XcodeGen looks for them in the
submodule. `conform` fails on a spec that links `LachingCompanion` without the include, includes it with paths relative
to it or builds no target on `LachingCompanionApp`; a spec that links only `LachingCompanionUI` (an iOS target's
screenshot run) and a target of the app's own that is no companion (an iOS app, a widget) are written as before. A change to the template reaches an app with its bump; `xcodegen dump --type parsed-json`
shows what a spec resolves to.

## Mac apps

Reusable Mac CI (`ci-macos.py`, `../.github/workflows/macos-app.yml`): project generation, formatting, release pins,
enabled content checks, the conformance vectors, core tests, the Mac and iOS app tests and, unless turned off, the
Release builds and a launch of the Release Mac app, from `companion.json`.

An app can keep its `workflow_dispatch`, permissions and concurrency policy in a short workflow and call the shared
Mac checks at the release it pins:

```yaml
jobs:
  test:
    uses: vmihalachi/laching/.github/workflows/macos-app.yml@vX.Y.Z
    with:
      hosted: ${{ inputs.hosted }}
      submodules: "true"  # also checks out bundled recorded voices
      release: false      # optional: skips the Release builds (and with hosted the launch), on by default
```

The self-hosted runner defaults to `["self-hosted","macOS"]`; `runner` accepts another JSON label list. `hosted: true`
uses `macos-26` and selects the latest stable Xcode. `laching-path` defaults to `laching` and must match the profile's
`laching.path`. Both `companion.py bump` and `pins` include this workflow reference; `conform` reports a drifting ref.

`ci-macos.py` runs named stages (`project`, `format`, `pins`, `content`, `vectors`, `core`, `test`, `ios`, `release`,
`smoke`). Paths and the test scheme come from `mac`; content checks follow the configured sounds, characters and voice,
plus the phrase bank when present. A stage the app has nothing for runs no commands: `core` without `mac.core`,
`vectors` without a `conformance` section, `ios` without `mac.iosScheme`, `smoke` without `mac.app`.

- `vectors` runs `conformance.sh` and fails when `conformance.dir` differs from the commit, new files included. It
  needs `conformance.writeFlag` and `corePackagePath` too. Run locally, it leaves new vector files added with
  `--intent-to-add`.
- `ios` runs the `mac.iosScheme` tests on a simulator of its own, `<name> ci` (`ios-destination.py --own`, made on
  first use).
- `release` builds what App Store review gets, which the tests never build: the Mac app in Release, signed ad hoc, and
  the iOS app in Release, unsigned, when there's an `iosScheme`. The workflow runs it unless `release: false` (on by
  default: a resource that only the Release build drops shows nowhere else; it adds a build or two).
- `smoke` launches the Release Mac app with `smoke-release.sh` and fails when it quits or leaves a crash report within
  20 s (the executable and the report are named `mac.app`). Every 0.2 s it checks whether the app has quit and whether
  a report has appeared, and stops at the first of the two; after a report it gives the app 2 s to quit, so the log
  shows its exit status. The workflow runs it only with `release` and `hosted`, and the script refuses to run outside
  CI and on a self-hosted runner: a Release build has the App Store bundle ID, so on the owner's Mac it would open the
  App Store copy's data.

Mac CI requires `mac.format`: an explicit, nonempty array of every owned Swift source directory or `.swift` file, relative to `mac.dir`, including shared/platform sources and core
sources/tests. For example, `["Desktop", "Mobile", "Common", "Tests", "Core/Sources", "Core/Tests", "Core/Package.swift"]`.
Missing roots fail the formatting stage; the helper makes no assumptions about folder names.
Every command is an argument list, so app names and paths with spaces retain their meaning; the workflow accepts no
shell command input. Output streams to the job and `mac.dir/build/ci-<stage>.log`; failure uploads these logs. Apps with
other platform checks keep those in their own workflows. `companion.py conform` fails when an app with `mac` has no
workflow that calls `macos-app.yml`.

## Portable Windows checks

Portable Windows CI (`ci-windows-core.py`, `../.github/workflows/windows-core.yml`): pins, strings and phrase keys,
generated `.resw`, C# formatting, WinUI lint, core tests and optional app model tests.

An app's `windows-core.yml` keeps its dispatch, concurrency and runner policy and calls
`vmihalachi/laching/.github/workflows/windows-core.yml@vX.Y.Z`. Its inputs match the Mac workflow: `hosted: true`
selects `ubuntu-latest`; `runner` supplies the self-hosted JSON labels; `laching-path` must match the profile;
`submodules: "false"` checks out only Laching explicitly, while `"true"` also initializes recorded voices for app tests.
The self-hosted machine supplies .NET 11 and Python; hosted runs install them, and the SDK the app's
`windows/global.json` pins. On the self-hosted machine [`windows/check-sdk.py`](#windowscheck-sdkpy) runs right after
the pins, so an SDK that is too old stops the run with "update the runner's SDK to X" before `dotnet` first runs.

`ci-windows-core.py` runs `pins`, `content`, `strings`, `format`, `lint`, `core` and `app`. Paths come from `windows.dir`,
`windows.strings`, `windows.coreTests` and optional `windows.appTests`; test paths can name a project or its directory.
`format`, `core` and `app` run `dotnet` in `windows.dir` ([*Windows apps*](#windows-apps)). Content checks include
localization and an existing phrase bank. Generated `.resw` files are exported to a fresh scratch directory and compared
as a complete tree, allowing CRLF on Windows. An app with `windows.app` gets WinUI
lint; without `windows.appTests`, the model-test stage is empty. The app's catalog checks also work when its landing
submodule is uninitialized. Logs go to `mac.dir/build/ci-windows-core-<stage>.log` and are uploaded on failure.

Both CI drivers share command execution, release-pin commands and the pinned-tool-path guard in `companion_ci.py`.
All subprocesses use argument lists; neither workflow accepts shell command inputs. `companion.py bump`, `pins` and
`conform` cover both reusable workflow refs.

## Linux checks

The app's Swift core is platform-neutral, so two reusable workflows check it in the official Swift image (`swift:6.1`)
without macOS minutes; `macos-app.yml` stays the reference.

- `core-linux.yml`: `ci-macos.py content` (strings, the phrase bank, sounds, characters and voices, as `companion.json`
  enables them) and `ci-macos.py core` (the core package's tests). `submodules` (default `"true"`, which also checks out
  the recorded voices) and `laching-path` are its only inputs; the logs are uploaded on failure. `submodules` is a
  string input, so a caller quotes it: `submodules: "false"`, not `false`.
- `vectors-linux.yml`: `conformance.sh`, then commits the vectors to the branch it runs on when they changed, for a
  session with no Swift toolchain. It refuses the default branch (vectors reach it through a pull request), and its
  push, made with the workflow token, starts no other workflow: dispatch the checks afterwards. Its log is uploaded on
  failure too.

The app's callers keep their dispatch, permissions and concurrency:

```yaml
# .github/workflows/core.yml
on:
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: core-${{ github.ref }}
  cancel-in-progress: false
jobs:
  test:
    uses: vmihalachi/laching/.github/workflows/core-linux.yml@vX.Y.Z
```

```yaml
# .github/workflows/regenerate-vectors.yml: dispatch it on a branch
on:
  workflow_dispatch:
permissions:
  contents: write
concurrency:
  group: ${{ github.workflow }}
  cancel-in-progress: false
jobs:
  regenerate:
    uses: vmihalachi/laching/.github/workflows/vectors-linux.yml@vX.Y.Z
```

Copilot's coding agent runs only a job named `copilot-setup-steps`, which can't call a reusable workflow, so the app's
`copilot-setup-steps.yml` runs `scripts/setup-linux.sh`:

```yaml
# .github/workflows/copilot-setup-steps.yml
on:
  workflow_dispatch:
  push:
    branches: ["**"]  # path filters don't apply to tag pushes
    paths: [.github/workflows/copilot-setup-steps.yml]
  pull_request:
    paths: [.github/workflows/copilot-setup-steps.yml]
permissions:
  contents: read
jobs:
  copilot-setup-steps:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v7
        with:
          submodules: true
      - uses: actions/setup-node@v7  # with an app's landing, cache: npm and its package-lock.json
        with:
          node-version: 24
      - run: scripts/setup-linux.sh
```

`companion.py bump` and `pins` move both workflow refs; `conform` reports a drifting ref, and a `core.yml`,
`regenerate-vectors.yml` or `copilot-setup-steps.yml` of the app's own (unless `conform.allow` lists it, with why).

## Windows apps

A companion's WinUI 3 app (`windows.app`, on `Laching.Windows.Companion`) takes its build from the submodule, so every
app builds, packages and checks the same way. Its `.csproj` sets its own properties, then imports the targets
(`windows/companion.targets`) last:

```xml
<PropertyGroup>
  <TargetFramework>net11.0-windows10.0.22000.0</TargetFramework>  <!-- Windows 11, as the Laching.Windows packages -->
  <TargetPlatformMinVersion>10.0.22000.0</TargetPlatformMinVersion>  <!-- the MSIX's MinVersion -->
  <AssemblyName>MyApp</AssemblyName>
  <CompanionVoiceFolder>..\..\voices\Voice</CompanionVoiceFolder>           <!-- → Voice\<lang>\<voice>\<id>.m4a -->
  <CompanionSoundsFolder>..\..\macos\MyApp\Resources\Sounds</CompanionSoundsFolder>  <!-- → Sounds\*.wav -->
  <CompanionFontsFolder>..\..\macos\MyApp\Resources\Fonts</CompanionFontsFolder>      <!-- → Fonts\*.ttf -->
</PropertyGroup>
<Import Project="..\..\laching\tools\windows\companion.targets" />
```

- **`dotnet` runs in `windows.dir`** (every tool and workflow here does, and so should you), so the app's
  `windows/global.json` picks the SDK and a pin no installed SDK meets fails rather than falling back to the newest.
  `check-sdk.py` says so in one line, with the version to install.
- **Debug is unpackaged** (`cd windows && dotnet run --project MyApp.App -p:Platform=x64`): no Developer Mode, no
  registration, the screenshot runner as is. Without package identity `LocalSettingsStore.ForApp` keeps the settings
  in a JSON file and the app takes `MockStoreBackend` (`PackageIdentity.IsPackaged`). **Every other configuration is an
  MSIX with Native AOT**; `-p:WindowsPackageType=None` builds a Release exe that runs unpackaged, which is what
  `screenshots.ps1 -Configuration Release` shoots.
- **Notifications need the MSIX.** Unpackaged, Windows 11 may never show the app's notifications, although it logs them
  as delivered and Settings says they're on, and after Quit a button on one starts nothing (COM finds no server). So check
  notifications, their buttons and the startup task in the installed package (`smoke-package.ps1 -Keep`), never in a
  Debug run.
- **Native AOT breaks what a Debug run hides**: a cast of an untyped XAML object (an event's `object` argument too)
  throws or quietly fails, so the app goes through `XamlCast.As<T>`, and a collection expression for a read-only list
  interface (`IReadOnlyList<int> sizes = [20, 30];`) stops the publish (CsWinRT1032, one site a run); `check-winui.py`
  fails on the patterns, and `verify.sh` runs it on the changed files.
  The Release screenshots and `smoke-package.ps1` on the built package are the proof before an upload.
- **The model tests run on any OS.** The app's model, its words and the window list use no WinUI type; what has a
  WinUI half sits under `#if WINDOWS` (defined for `-windows` target frameworks only). A `net11.0` test project
  (`windows.appTests`) compiles those files by link and reads the app's English `.resw` through `ReswStrings`, so its
  assertions read the real words; `verify.sh` runs it when the app or it changes.
- **Wrappers**, as for the shell scripts ([*Adopt the tools*](../docs/getting-started.md#adopt-the-tools), step 3):
  `windows/scripts/screenshots.ps1` and `smoke-package.ps1`, e.g.

  ```powershell
  $previous = $env:COMPANION_ROOT
  $env:COMPANION_ROOT = (Resolve-Path "$PSScriptRoot/../..").Path
  try { & "$PSScriptRoot/../../laching/tools/windows/screenshots.ps1" @args } finally { $env:COMPANION_ROOT = $previous }
  exit $LASTEXITCODE
  ```

- **The traps** the kit and the lint know about: `App.xaml` sits next to the `.csproj` (elsewhere it isn't the
  application's XAML, and the app stops at the first custom type with a message-less `XamlParseException`); no element
  named `Language`; no `x:Bind` function call with a number argument (bind a static property); the voice folders are
  named after languages, so the targets keep them out of the resource index; a tray icon's GUID belongs to the first
  executable path that used it (`TrayIconHost` falls back to an id), so keep the Debug and Release GUIDs apart and never
  change one; Native AOT links through the Visual Studio tools that `vswhere.exe` finds, which a plain shell may not
  have on its `PATH` (`screenshots.ps1` adds the installer's); an unpackaged build in the `obj\` and `bin\` a packaged
  publish left dies at start (a XAML parse failure, 0xC000027B), since the incremental build keeps what it made for the
  package, so `screenshots.ps1 -Configuration Release` builds in `obj\screenshots\<platform>` (`--artifacts-path`),
  emptied first.

### `windows/screenshots.ps1`

The WinUI app's windows in light and dark (`ScreenshotCapture`), in one language (`-Language`) or several in one launch
of the app (`-Language it,de`, each into `<out>/<lang>`; an app on an older Laching launches once per language), from
the Debug build or the Native AOT one (`-Configuration Release`); fails on the problems the run reports, or when the app
stops before the end of it. A launch that stopped early (the app left with an exit code, or rendered no shot) is
followed by one more, without another build, and only the second counts: the run fails when that one stops early or
reports problems too. What the first left (why it stopped, the shots it got to in the order drawn, its problems) is
`first-attempt.txt` next to the shots, until a run that needs no second attempt removes it, and the closing lines say
that a second attempt was needed (on GitHub Actions the run's summary page too). A launch that hangs until its time is
up isn't tried again, nor an app that doesn't start in its package: neither was among the runs that failed by chance.
`-Only` runs hidden (cloaked windows, shot as soon as they have drawn), so the PC stays
usable, with `-Front` for active windows, and copies only the shots it names. `-Skin id` wears that skin, as
`screenshots.sh --skin` does, and `-Themes` names the themes to shoot, as `--themes` does; each window opens once for
light and dark. `-Contrast` runs again in the machine's contrast theme and turns it off afterwards (one such run at a
time on the PC, after any other screenshot run there ends; a PC already in one shoots only it). A Debug build that is
packaged (`WindowsPackageType` MSIX, for an app that needs package identity) is registered from its build output as a
development package (Developer Mode) and started in it, its settings passed as `LACHING_SCREENSHOT_…=value` arguments
(`ScreenshotCapture.Setting`).

### `windows/check-layout.ps1`

`screenshots.ps1` in every language (or the ones named), hidden after one build, the languages dealt among `-Jobs` runs
side by side (a packaged app's one run), each launching the app once for its share, naming the languages whose text
doesn't fit; each language's shots and `problems.txt` in `build/layout-check/<lang>` (or `-Out <folder>`).

### `windows/store-release.ps1`

The Microsoft Store release in one command (Windows PowerShell 5.1 or 7): per platform of `windows.release.platforms`
(x64 and ARM64) the unsigned Native AOT package, checked native and within `windows.release.maxMB` (each package's
ceiling in MB, none without it) and installed fresh and started (`smoke-package.ps1`; up
to 60 s for x64 emulated on ARM64; refuses without Developer Mode unless `-NoSmoke`), each next publish running in the
background during the previous package's check (`<out>/logs/publish-<name>.log`), `-Screenshots` every window from a
screenshot-mode package (`-ScreenshotNames store` or names for fewer), then one
`<windows.release.bundle>_<version>_x64_arm64.msixbundle` (makeappx); `-Store draft|submit` pushes it
(`store/push-microsoft.py`), `-Tag`/`-TagOnly` tags `win-<version>`. Each line is led by `[m:ss]` since the start; the
run ends with each step's time. The version is `Package.appxmanifest`'s, refused when its tag exists. The reusable
workflows run it in CI.

### `windows/smoke-package.ps1`

Installs a built `.msix` the way a customer gets it and checks it opens its window within `-Seconds` and is still up
`-Hold` seconds later (`-Keep` leaves it for the hand checks, `-SideBySide` next to a Store copy); `-Screenshots
<folder> [-Language] [-ScreenshotNames]` runs the screenshot run in the installed package instead (a Release publish
with `-p:ScreenshotMode=true`; a run that stopped early is launched once more and only that one counts, what the first
left kept as `first-attempt.txt` next to the shots); `-CheckOnly` only checks the package is native (its executable, no
`runtimeconfig.json`, no .NET runtime beside it) and, with `-MaxMB` (`windows.release.maxMB`, which `store-release.ps1`
and `vm.sh smoke` pass), no bigger than that, so a package that grew fails before an app moves to it.

### `windows/check-winui.py`

WinUI code that runs in Debug but breaks the Native AOT build or the XAML compiler (each rule in its docstring).

One rule is the pattern behind CsWinRT1032: a collection expression that isn't empty and whose type is
`IEnumerable<T>`, `IReadOnlyCollection<T>` or `IReadOnlyList<T>` (`IList<T>` and `ICollection<T>` get a `List<T>` and
are fine). The publish reports one site a run; the check lists every site it can tell at once, with "build an array or
a List". It reads the sources, not the compiler's types, so it reports a site only where the type is written down: a
field, property or local declared with it and set in the same file, what a method or property declared with it returns,
and an argument when every declaration the call reaches with as many parameters has the type there (the app's projects,
the projects they reference and Laching's packages): `new T(…)` reaches T's constructors, `x.M(…)` the methods of x's
type when the sources write it down and declare it (a type's name, a local, parameter, field or property, `this`), and
`M(…)` the local functions in scope or the methods of the type around it. It misses what takes the compiler to tell (a
member of another file, an object initializer, a receiver whose type isn't written down, a parameter of the platform's
own methods, differing overloads, `params`), so the Native AOT publish stays the proof.

Another rule reads a parameter declared `object`: an event's untyped argument (`CompositionTarget.Rendering` hands its
handler `object e`) or a sender. Native AOT can pass it as a bare WinRT object, so `e is RenderingEventArgs args` fails
and `(Border)sender` throws, while a Debug run passes. The check reports an `is`, `as` or cast of such a parameter to a
type that is neither managed (the language's own, the common .NET ones, an exception, a type parameter), a WinRT value
(`Visibility`, `Thickness`…) nor declared in the sources, and points at `XamlCast.As<T>` or at not reading the argument.
A lambda's untyped parameters, a `switch` on the argument and a copy in a local are past what it reads.

### `windows/assets.py`

The MSIX logos and `AppIcon.ico` (and the Debug build's) from the app icon; `--check`. **The images** come from the
Mac's app icon: `python3 laching/tools/windows/assets.py` after the icon changes (`windows.assets`), and `verify.sh`
checks them.

### `windows/dotnet-sdk.ps1`

Whether a GitHub-hosted runner image's .NET SDK will do: it does when it is in the newest .NET 11 feature band and
meets the `global.json` of the folder it is asked in, if any (`windows.dir` in `windows-app.yml`, `web/` in `web.yml`),
so the job skips `setup-dotnet`'s 300 MB download. It writes `use=true|false` to `$GITHUB_OUTPUT` and always exits 0.
Laching's own workflows and the reusable `windows-app.yml` (from the app's submodule, when it has the script) run it
before their `setup-dotnet`, which is gated on `steps.sdk.outputs.use != 'true'`. `windows-release.yml` never does: the
app publishes Native AOT, so the runtime it ships is the SDK's, and an image a patch behind would ship last month's. The
reusable Windows workflows hand `setup-dotnet` the app's `windows/global.json`, when it has one, so a hosted run also
installs the SDK it pins.

### `windows/check-sdk.py`

Whether this machine's .NET SDK builds the app's Windows projects, for the runner that keeps its own SDK: a self-hosted
one, where `setup-dotnet` never runs and too old an SDK was found minutes into a run, at the first build. It asks
`dotnet --version` in `windows.dir`, where the host takes the SDK from the nearest `global.json` (its `rollForward`
included), and compares the answer with the newest `netN.M` among the target frameworks of the `*.csproj` and `*.props`
files there. Exit 1 says the fix in one line, an error annotation on GitHub Actions: "No installed .NET SDK meets
windows/global.json (11.0.100, rollForward latestFeature); this machine has 10.0.203: update the runner's SDK to
11.0.100. dotnet says: A compatible .NET SDK was not found.", or "The .NET SDK here is 10.0.203 and
windows/MyApp.App/MyApp.App.csproj targets net11.0 (the build stops at NETSDK1045): update the runner's SDK to 11.0."
The first job of `windows-core.yml`, `windows-app.yml` and `windows-release.yml` runs it when the run isn't `hosted`,
before anything builds, and so does each package job of `windows-release.yml`, which may land on another runner with
the same labels; it runs on a Mac or a PC as well (`python3 laching/tools/windows/check-sdk.py`).

### `windows/vm.sh`

On a Mac, the WinUI app built and checked in a Parallels Windows VM from the working tree as it is (uncommitted changes
too): `build` (the VM's own platform, or those named), `test`, `screenshots <folder>` (the PNGs back on the Mac),
`check-layout [lang…]` (`check-layout.ps1`, the shots back in `<windows.dir>/build/layout-check`), `smoke`,
`run -- <command>`, `status`.
Without prlctl or the VM it says so in one line and exits 3. One run at a time on the VM, from any app or worktree:
another waits, naming the run it waits for (its command and checkout); `status` names it and exits 4, so a caller can
skip instead.

If `prlctl exec` returns 255 without output, `vm.sh` reports the failure and leaves the exit code at 255. Check Windows
for a running job and any changes it made before retrying. For example, after a smoke check, look for a build in progress
or a registered test package. The runner cannot tell whether the command started, so it leaves the retry to you.

`vm.sh build` and `vm.sh test` check the last successful NuGet restore of their own projects in the VM. For a new
Laching package version, a failed restore or a missing restore record, the command sets
[`RestoreNoHttpCache`](https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets#restore-properties) in its
own process. That keeps a stale feed index from hiding newly listed packages. It preserves installed packages and the
machine's cache and runs each step once. A warm restore, a local link, an explicit setting and `vm.sh run` are left alone.

`laching/tools/windows/vm.sh build` mirrors the working tree (what git sees, uncommitted changes and submodules
included) into a Windows VM in Parallels Desktop and builds the app there, Debug, for the VM's own platform
(`vm.sh build x64 ARM64` for both, which the app's Windows workflow builds anyway), so a Mac change is ported and built
in the same session. `screenshots <folder>` runs the screenshot script there and copies the PNGs into
the Mac folder, `check-layout [lang…]` runs `check-layout.ps1` there (one build, the languages side by side, all of them
unless named) and copies each language's shots and `problems.txt` back into `<windows.dir>/build/layout-check/<lang>`,
`smoke` publishes the Native AOT package for the VM's platform, checks it as a release does
(`smoke-package.ps1 -CheckOnly`, with `windows.release.maxMB`) and only then runs `smoke-package.ps1` on it
(`-- -SideBySide` where the Store copy is installed), `test` runs the test projects and `run -- <command>` anything else
in the copy; arguments after `--` go to the command. `build`, `test` and `smoke` run `dotnet` in the copy's
`<windows.dir>`, so a relative path in `build`'s or `test`'s arguments (`-bl`, `-o`) is from there; `run` starts in the
copy's root. The copy is incremental (only changed files travel, `bin` and `obj` stay), and `verify.sh` builds through
it when the VM is there. The VM needs the .NET SDK (the one the app's `windows/global.json` pins, if it has one), the
Visual Studio Build Tools with the x64 and ARM64 C++ tools (Native AOT), Developer Mode (screenshots and smoke install
packages), Parallels Tools, a user signed in, and the Mac's files shared (Parallels' "All Files", `\\Mac\AllFiles`).
`LACHING_VM`, `LACHING_VM_SHARE` and `LACHING_VM_DIR` change the VM's name, the share and the folder the copies go in
(`%USERPROFILE%\laching-vm`).

### `windows-release.yml` and `windows-app.yml`

`../.github/workflows/windows-release.yml` and `windows-app.yml` are reusable workflows (`workflow_call`) an app's own
short workflows call at the release it pins: the Store release (both packages, the bundle as the artifact, the optional
push, the tag) and the WinUI build check (the traps, the tests, both packages, every window). Both build each package
in one step, `windows/ci-package.ps1 -Platform x64|ARM64 [-Hosted]`, the launch check: `store-release.ps1` for that
platform, checked native and within `windows.release.maxMB`, then installed and started where the runner can run it
(GitHub's x64 runner turns on Developer Mode first and checks ARM64 only; the self-hosted one starts it next to the
Store copy), so what a runner checks is changed there once.

**The Store release** is `store-release.ps1` on a PC, or the app's two short workflows in CI, each calling Laching's
reusable one at the release the app pins (the `@vX.Y.Z` must be `laching.tag`; `companion.py bump` moves it with
the other pins, and `pins` and `conform` say when it lags):

```yaml
# .github/workflows/windows-release.yml: inputs hosted (boolean), tag (boolean), store (none, draft, submit)
permissions:
  contents: write
jobs:
  release:
    uses: vmihalachi/laching/.github/workflows/windows-release.yml@vX.Y.Z
    with:
      hosted: ${{ inputs.hosted }}
      tag: ${{ inputs.tag }}
      store: ${{ inputs.store }}
    secrets: inherit   # MS_STORE_TENANT_ID, MS_STORE_CLIENT_ID, MS_STORE_CLIENT_SECRET for a push
# .github/workflows/windows.yml, with boolean dispatch inputs hosted and all-languages (both default false)
jobs:
  app:
    uses: vmihalachi/laching/.github/workflows/windows-app.yml@vX.Y.Z
    with:
      hosted: ${{ inputs.hosted }}
      languages: ${{ inputs.all-languages && 'en,de' || 'en' }}
```

**What `languages` costs:** most of a `windows-app.yml` run is its screenshots. The default is `en` alone, one pass over
every window. Select `all-languages` at dispatch for the full list. Each additional language is one full pass (`contrast` adds a pass in the contrast theme): in
one app's run three languages were 132 shots and about 14 of the run's 24 minutes, so about 44 shots and 5 minutes a
language there. A language whose pass stopped early costs one more launch of the app, with either `screenshot-run`
([`screenshots.ps1`](#windowsscreenshotsps1) for `release`, [`smoke-package.ps1`](#windowssmoke-packageps1) for
`package`, try it a second time, and the language fails only when that one fails too).

`tests/fixture-app/.github/workflows` has both in full. An app whose package needs another submodule (recorded voices)
passes `submodules: true`; the self-hosted runner's labels are `runner`. That runner keeps its own .NET SDK and Python
(`python` on its `PATH`), and the first job of both asks [`check-sdk.py`](#windowscheck-sdkpy) before anything builds
(the release's package jobs ask again):
an SDK older than the app's target framework, or one its `windows/global.json` refuses, fails there with "update the
runner's SDK to X". The skill is `release-windows`, the app's own facts (the Store ID's history, past certification
reports) in `.agents/notes/release-windows.md`.
