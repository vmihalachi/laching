# AGENTS.md — Laching

MIT companion packages for mybackhurts, sunnysays and Mister Pagliacci. Swift is the reference
for scheduling, system signals, shells, purchases and companion UI. C# replays Swift vectors,
Kotlin the scheduler subset. Separate `web/` packages serve Adjudeca behind Cloudflare.

## Read this first

The hook blocks whole reads of generated files and text over 600 lines. Read outlines then ranges
(`grep -nE '^[[:space:]]*(def|class|struct|extension|func|public|open|private|internal|override) '`).
Search generated `conformance/*/` vectors and `Sources/LachingTesting/Fixtures/Fixture{Vector,Raster}Art.swift`
selectively. Never hand-edit vectors. Regenerate with `scripts/conformance.sh` and `scripts/fixture-art.sh` respectively.
Skip `tools/landing/package-lock.json`.

## Doc map

| Question | Read |
|---|---|
| Where is X, what does each product import, what runs on which OS | `docs/layout.md` |
| The full conventions, with their examples | `docs/conventions.md` |
| How an issue is written and worked, the labels, merging a pull request | `docs/issues.md` |
| Vector formats | `conformance/README.md` |
| The companion apps' tools | `tools/README.md` |
| A new consumer app from zero: the packages, the submodule, `companion.json`, the hook, the skills | `docs/getting-started.md` |
| The Kotlin side: its modules, how an Android app includes it, its commands | `kotlin/README.md` |
| The web packages (`Laching.Web.*`) | `web/README.md` |
| The companion landing page kit (`@laching/landing`) | `tools/landing/README.md` |
| Who Laching is for, the project site's brief | `PRODUCT.md` |
| Why the companion layer, shell and Windows shell are as they are | `plans/0.5/`, `plans/0.7/`, `plans/0.8/` |

## Where things live

Swift products live in `Sources/` with `Tests/<Product>Tests/`. See `docs/layout.md` for mirrors in
`dotnet/` and `kotlin/`, platform support, imports and the independent `web/` build.
`scripts/` serves this repo, `tools/` the apps. `pages.yml` publishes `site/`.

## Commands

- Run `scripts/verify.sh` for changed paths (`--all` for everything). Fix Stop hook failures
  (`--fast` on edited files). Set `git config core.hooksPath .githooks` once for `--fast --staged` pre-commit.
- `python3 scripts/lint.py --install "$HOME/.local/bin"` installs the checksum-pinned actionlint, ShellCheck and Ruff
  on Linux x86-64 or Apple silicon. Put that directory on PATH. `python3 scripts/lint.py` requires the pins and
  checks workflows, shell, Python and local site links. `scripts/verify.sh` selects by path and reports missing pins.
- For specific builds, tests, lint, fixtures and vector regeneration, read
  [platform commands](docs/commands.md). Swift app builds need macOS, Windows UI needs Windows.
  Without a Mac use `swift.yml` for tests and `regenerate-vectors.yml` on a non-default branch,
  then pull its commit. Vector updates reach `main` only by PR.

## Planned work

Planned work lives in [GitHub Issues](https://github.com/vmihalachi/laching/issues), not in files (`gh issue list`,
`gh issue view N`). Read the issue before starting and work only on what it says; a `decision` issue waits for the
owner's choice. Comment what you found as you go, tick the checkboxes, use `Fixes #N` when done or `Refs #N` for partial work.
Something found along the way is a new issue, not a note in a file. The labels and the shape of an issue:
`docs/issues.md`.

## Finding code

The map in `docs/layout.md`: every Swift file has a C# twin, at the same relative path unless the map says otherwise
(`LachingCore`'s `Drawing/` has none: it is Swift and Kotlin only), so `grep -rn` on a type name finds both sides. The
Kotlin twins are under `kotlin/*/src/main/kotlin/laching/` (the `port-to-kotlin` skill).

## Skills

Read the matching `.agents/skills/<name>/SKILL.md` first. See `docs/layout.md` for agent links.

- `add-scheduler-behavior`: new or changed `ReminderScheduler` behavior, from config field to the C# and Kotlin ports.
- `port-to-csharp`: mirroring any Swift change in `dotnet/`.
- `port-to-kotlin`: mirroring a Swift change in `kotlin/`, or changing an Android service there.
- `promote-from-app` moves shared app code into Laching and tests adoption in each consumer.
- `change-tool`: adding or changing a tool in `tools/` or a `companion.json` key it reads.
- `release`: cutting a release (`release.yml`, a dry run first), what ships, moving the apps.
- `hand-check-windows`: a `hand-check` issue's Windows checks from a Mac, in the Parallels VM (UI Automation, touch).

## Conventions

The short form; the full rules with their examples are in `docs/conventions.md`.

- **Public API is deliberate:** every public type gets a doc comment (what it does, needs and never does); keep the
  type names mybackhurts already uses.
- **Swift 6, strict concurrency, macOS 14+ and iOS 17+, no dependencies.** `LachingCore` is Foundation-only (plus
  CoreGraphics in `Drawing/`, on Apple platforms only) and `LachingCompanion` Foundation and Observation only (both
  build on Linux); AppKit, SwiftUI, CoreAudio, AVFoundation, IOKit and Carbon stay in `LachingSystem`, `LachingShell` or
  `LachingCompanionUI`.
- **Package code never names an app** and ships no strings: apps inject their bank, defaults, skins, palette,
  voices and every label (`Text`, string or copy struct); `tools/` reads everything app-specific from `companion.json`.
- **No permission prompts, no network.**
- **No migrations for renamed persisted keys:** when a rename changes a settings, cache or preference key
  (`deskling.*` → `laching.*`), the old value is dropped; mention it in one line at most, with no shim, pull request or
  release note unless the owner asks.
- **Behavior changes are additive and vector-tested:** a config field whose default keeps every vector byte-identical, a
  unit test, a vector case and the C# port (and the Kotlin one, for the scheduler) in the same change.
  `conformance/companion` pins mechanism over fixtures; each app pins its own content.
- **Rasters never shear:** rotation, translation and uniform scale only; pose vectors pin affines, never pixels.
- **C# mirrors Swift** folder for folder and file for file, except `Drawing/` (Swift and Kotlin only); the deviations
  (the store under `Laching.Core/Store/`, `Laching.Testing`'s own layout, the companion shell mirrored by role) are
  marked in `docs/layout.md`. Source-generated JSON only: the apps publish with Native AOT.
- **Versioning:** SemVer, one tag per release, no changelog file: the release notes are the merged pull requests'
  titles, so label a breaking one `breaking`. A change never bumps or tags. The full rule is in `docs/conventions.md`,
  releasing in the `release` skill.
- **Nothing waits in the foreground:** a long command (a build, a test run, a VM job) runs in the background and
  reports when it exits; a CI run is watched by one background `gh run watch <id> --exit-status`; no foreground `sleep`
  and no loop around one to poll (`while`/`until`, or a `for` that `break`s). In the apps `tools/hooks/hook.py` refuses
  both.
- Formatting is enforced in CI: `.swift-format` (4 spaces, 140 columns), `dotnet/.editorconfig`, `web/.editorconfig`
  and `kotlin/.editorconfig` (ktlint).

## Sessions

One task per session. Start fresh for unrelated work and hand off follow-ups. Use `jbcontext search` for unknown code. Use `/compact` at milestones in long sessions.
