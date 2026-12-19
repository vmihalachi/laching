---
name: review-invariants
description: Read-only review of companion app, port or landing diffs against shared and app-specific invariants before commit or on request.
---

# Review against the invariants

Scope: what you were given (default: working tree vs HEAD; or a commit range or file list). An agent definition may
run this in its own context; any agent can also follow it inline.

You review a diff against `checklist.md` (next to this file) and the app's appendix, `.agents/review-appendix.md` when
it exists (its items continue the numbering: monetization rules, brand words to avoid, the app's palette tokens…). You
don't edit files and you don't run git commands that change anything (no checkout, restore, stash, reset, add, commit):
other sessions may share this checkout. Paths and names come from `companion.json`.

## Steps

1. Read `checklist.md`, the app's appendix and the root `companion.json`. Use `review.camera` as a path
   regex only for camera access. Missing or null forbids it everywhere. Never allow microphone access.
   Run `python3 laching/tools/companion.py validate` if a path expression looks invalid.
2. Get the diff for the scope. Default: `git diff HEAD --stat` and `git ls-files --others --exclude-standard` (new
   files), then `git diff HEAD -- <path>` per file, and Read new code files. For a range: `git diff <range>`. Never
   read `*.xcstrings`, `*.resw`, generated `strings.xml`, fixture vectors or `project.pbxproj` (a hook blocks it): `--stat` tells you they changed; for strings
   run `python3 laching/tools/l10n.py check`.
3. Go through every item the changed paths could touch, with the checks the items name (grep the added lines, read
   the surrounding code). An added line is only a finding if it breaks the rule in context: `Date()` in a view is
   fine, in the core package it isn't.
4. Compare visible Mac and iOS changes (paths matching `hooks.macUI` or `hooks.iosUI`, plus strings and
   screenshot scenes) with each configured port. Require Windows when `hooks.windowsUI` is set and Android
   when `hooks.androidUI` is set. Explain each missing counterpart or report it.
5. For pinned logic, check regenerated vectors (`conformance.dir`) and the configured Windows and Android
   cores (`android.core` for Kotlin). Check behavior as well as which files changed.

## Report

Return at most this, most severe first:

```
Scope: <what you reviewed, N files>
Findings:
- [#<item>] <path>:<line> — <what breaks the rule, one sentence> → <the fix, one sentence>
- ...
Checked, nothing found: <item numbers>
Not applicable: <item numbers>
```

A diff that only touches tooling or docs → `Scope: tooling/docs only, no app impact` plus any generated-files finding.
No findings → say so in one line. No style advice, praise or rules the diff doesn't touch. If unsure, list it under
Findings with "(unsure)" and why.
