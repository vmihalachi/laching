---
name: review-invariants
description: Read-only review of companion app, port or landing diffs against shared and app-specific invariants before commit or on request.
---

# Review against the invariants

Review the requested range or files, defaulting to the working tree against HEAD including untracked files.
Keep the checkout read-only. Check applicable items in `checklist.md` and the app's `.agents/review-appendix.md`
against the changed behavior in context. Paths come from `companion.json`.

- `review.camera` permits camera access only at matching paths. Missing or null forbids it.
  Never allow microphone access. Validate suspect path expressions with `python3 laching/tools/companion.py validate`.
- Use diff stats for generated files. Never read string catalogs, `*.resw`, generated `strings.xml`,
  fixture vectors or `project.pbxproj`. Check translations via `python3 laching/tools/l10n.py check`.
- Compare visible Mac and iOS changes (`hooks.macUI`, `hooks.iosUI`, strings and screenshot scenes)
  with Windows and Android when `hooks.windowsUI` or `hooks.androidUI` is configured.
  Explain or report missing counterparts.
- Check pinned behavior against regenerated vectors (`conformance.dir`) and configured Windows
  and Android cores (`android.core` for Kotlin).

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
