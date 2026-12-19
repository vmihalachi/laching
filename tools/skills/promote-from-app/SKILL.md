---
name: promote-from-app
description: Move code duplicated in companion apps into a shared Laching product, test it locally in each app and coordinate adoption.
---

# Promote shared app code

Read the issue, each affected app's `AGENTS.md` and any `.agents/notes/promote-from-app.md`. Work in a
Laching checkout and isolated app checkouts with initialized submodules. Keep the release and each app
change reviewable separately.

## Choose the boundary

1. Locate the copies in each app and port. Compare behavior, call sites, tests and recent fixes. In the issue
   list the shared responsibility, which apps use it and which details stay local. Keep views, words, brand
   assets, store IDs and product policy in apps. A single app's special case is a poor default.
2. Use Laching's `docs/layout.md` and `docs/conventions.md` to pick the product its imports allow. Define
   the values or callbacks apps inject. Preserve existing settings keys, raw values, defaults and externally
   visible behavior. Document intentional differences.

## Prove the change before publishing

3. Pin the shared behavior with tests. Add the Swift implementation and documentation, mirror C# by path
   with `port-to-csharp`, and use `port-to-kotlin` where that product has a Kotlin twin. Follow
   `add-scheduler-behavior` for scheduler changes. Regenerate affected vectors with `scripts/conformance.sh`.
   Update `docs/layout.md`. Consider a `conform` check if accidental copies are easy to detect reliably.
4. In each consumer run `python3 laching/tools/companion.py link /path/to/laching`. Replace the copy with
   the shared API, inject app details and test the affected builds and behavior. Run
   `python3 laching/tools/companion.py unlink` even after a failure. Check the diff for restored pins and
   local paths. Keep app edits separate from the bump. Record test evidence and the reason for every
   retained copy. Track each unported platform in a linked issue.
5. Run Laching's `scripts/verify.sh`. Reference the consumer trials in the Laching PR and label a breaking
   change `breaking`. A passing local trial does not authorize a release.

## Adopt the released version

6. Once authorized, follow Laching's `release` skill including its dry run and applicable Windows smoke.
   After the green release, follow *Move the apps* from clean, up-to-date default branches. Use a separate
   bump commit per app. Bring that change into the consumer branches.
7. With release pins restored, run `python3 laching/tools/companion.py pins`, `conform` and each app's
   `scripts/verify.sh --base origin/main`. Check each affected port. Name the Laching PR in each app's
   adoption commit. Link the app PRs and outstanding platform issues from the original issue.
