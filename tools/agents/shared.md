<!-- The sections of a companion app's AGENTS.md that don't depend on the app. `companion.py agents` writes each one into
the app's AGENTS.md between a `laching: <heading>` comment line and a `/laching` one, `{laching}` read as laching.path,
and `companion.py conform` fails when one there differs. What an app adds goes after the closing line. tools/README.md,
*Staying on Laching's tools*. -->
## Shared checkout

Several sessions and their sub-agents may work on `main` in this checkout at once. Don't run
`git checkout`/`restore`/`clean`/`stash`/`reset`, and don't delete files or folders you didn't create: another
session's untracked work looks like stray files but isn't. Re-read a file right before editing it and make targeted
edits, not whole-file rewrites. Stage only your own paths (`git add <paths>`, never `git add -A`). Undo your own edits
file by file, after `git diff --stat` shows only your files; never reverse-apply a diff over folders
(`git diff -- Tests/ | git apply -R` wipes other sessions' work). Never move a submodule to another commit by hand:
`{laching}/` moves only with a pin bump, and a change inside a submodule of the app's own is committed there first, then
its pointer here. Pass these rules to any sub-agent you launch.

## Dependency: Laching

**Laching is ours to change** (the maintainer's, checked out at `../laching`; `{laching}/` here is the submodule pinned
to its release, configured by `companion.json`). When the app needs something Laching lacks, change Laching (breaking
its API is fine: label that pull request `breaking`), release it, and bump the pins here in the same change:
`python3 {laching}/tools/companion.py bump X.Y.Z`. To try a change before its release, `companion.py link ../laching`,
then `unlink` (a commit and CI fail while linked). After a fresh clone: `git submodule update --init`. The tools, the
hook, the shared skills and these shared sections are Laching's: change them there, not here (`companion.py conform`
fails on a copy or an edit).

## Planned work

Planned work lives in the app's GitHub Issues, not in files (`gh issue list`, `gh issue view <n> --comments`); `plans/`
keeps decisions and reference, never a to-do list. The milestones, the labels and the definition of done are in
`docs/issues.md`; an `idea` issue is parked, built only if users ask.

- **Starting:** the issue's body and comments are the brief; read what it lists and don't re-explore or re-discuss the
  design.
- **Along the way:** tick its checkboxes as parts land; follow-ups, gaps and ideas become new issues, never a file or a
  code comment.
- **Finishing:** the checklist in `docs/issues.md`; the commit message ends with `Fixes #<n>` when it finishes the
  issue, `Refs #<n>` otherwise.

## Sessions

One task per session: start a new one for unrelated work and hand off follow-ups instead of continuing here. To find
code you can't place, use `jbcontext search`, which keeps the reads out of this context. Read big files by outline
(`grep -n '^\(func\|class\|struct\|extension\|public\|##\)'`) and then a range, never whole; the hook refuses a whole
read of a big file (`hooks.bigFileLines`). `/compact` at a milestone in a long session.
