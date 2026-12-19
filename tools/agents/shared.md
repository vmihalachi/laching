<!-- The sections of a companion app's AGENTS.md that don't depend on the app. `companion.py agents` writes each one into
the app's AGENTS.md between a `laching: <heading>` comment line and a `/laching` one, `{laching}` read as laching.path,
and `companion.py conform` fails when one there differs. What an app adds goes after the closing line. tools/README.md,
*Staying on Laching's tools*. -->
## Shared checkout

Assume concurrent sessions on `main`. Pass these rules to subagents.

- No `git checkout`, `restore`, `clean`, `stash` or `reset`. Preserve others' files and folders, including untracked work.
- Reread immediately before targeted edits. Stage only owned paths (`git add <paths>`, never `git add -A`).
- Undo only your edits, file by file, after `git diff --stat` shows only yours. Never reverse-apply folder diffs.
- Never move submodules by hand. `{laching}/` moves only on pin bumps. Commit app submodule changes inside first, then the pointer here.

## Dependency: Laching

`companion.json` pins `{laching}/`. After cloning, run `git submodule update --init`.
Change shared tools, hooks, skills and sections in `../laching`. `companion.py conform` rejects local edits and copies.
If the app needs new behavior, change Laching (label breaking PRs `breaking`), release it and update all pins
with `python3 {laching}/tools/companion.py bump X.Y.Z` in the same change.
For local trials use `companion.py link ../laching` then `unlink` before committing. Linked builds fail commit and CI.

## Planned work

Use GitHub Issues (`gh issue list`, `gh issue view <n> --comments`). Read the body, comments and listed material.
Keep settled decisions. Build `idea` items only on user request. `plans/` holds decisions and references only.
Tick checkboxes as work lands. Open issues for follow-ups, gaps and ideas. Keep them out of files and code comments.
Follow `docs/issues.md` for milestones, labels and completion. Use `owner` for work only the owner can do.
End commits with `Fixes #<n>` when done, otherwise `Refs #<n>`. Leave trailers to the tool.
Title a bump `Laching X.Y.Z: <what changes for this app>` or just `Laching X.Y.Z` when nothing shows.
Track shareable IDE settings. Ignore personal workspaces, caches, shelves and new `.impeccable/` output.
Include small, safe fixes adjacent to the code you change and mention them in the summary.
Ask about large, risky, outward-facing or unrelated changes.

## Sessions

One task per session. Start fresh for unrelated work and hand off follow-ups. Use `jbcontext search` for unknown code.
Read large files by outline and range only (`hooks.bigFileLines`). Use `/compact` at milestones in long sessions.
