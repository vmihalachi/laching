---
name: release-android
description: Ship a new build of a Laching companion's Android app to Google Play (bump the versionCode, verify, build the signed release bundle, the listing text and graphics through push-google.py prepare, the bundle to a track with push-google.py release, a staged rollout, tag). Use when asked to publish, release, upload or roll out the Android app, a new build of it, or to raise a rollout.
---

# Release the Android app (Google Play)

For an app with an `android` section in `companion.json` and a `store.google.packageName`. Its Play record is its own:
nothing here is shared with the App Store's or the Microsoft Store's version numbers, so never take one platform's
version for another's.

Names come from `companion.json` (`android.dir`, `android.app`, `android.core`, `store.dir`, `store.google`); where the
upload key is kept, the track the app tests on, how far a production rollout starts, the app's own checks and where the
build log and review status are kept are in the app's `.agents/notes/release-android.md`. Read it first.

`push-google.py` never uploads an app's **first** bundle: the Play Developer API refuses an app until Play Console has
had one bundle by hand (an internal testing release is enough), and the forms Play Console asks for once (the app's
content, its audience, Play App Signing) are the owner's. Every later bundle goes through this skill.

## Go-ahead

Running this skill is the owner's go-ahead for the release to the app's **testing** track: build, upload the bundle
and release it there (`push-google.py release --apply`), push the release commits and the tag, without stopping to
ask. Read each dry run and stop only when it shows something unexpected (a track that isn't the one meant, a release
on the track nobody expected). Still the owner's: the **listing** (`push-google.py prepare --apply` is public: Google
Play has no submit step, so the store page changes by itself once Google's review passes, section 4, step 7; apply
it only when the owner asked for the listing in so many words, otherwise show the dry run and ask), **production**
(apply a release to the production track, or raise its rollout, only when the owner asked for production in so many
words; otherwise show the dry run and ask), new store screenshots (ask first), the upload key and the service
account's key (never handle them). When another session's unpushed commits sit on top, push only the release's own:
`git push origin <sha>:refs/heads/main`.

## 1. Decide the version

- `versionCode` and `versionName` are in the app module's Gradle build (`<android.dir>/<android.app>/build.gradle.kts`,
  `defaultConfig`), unless the app's notes say they are read from elsewhere.
- **Every bundle** raises `versionCode` by 1: Google Play takes a version code once, also for a bundle that was never
  released. It only goes up, never resets.
- **A new version** (what users see) bumps `versionName` too.

## 2. Preflight (don't upload a bundle that fails these)

Follow the app's shared-checkout rules (`AGENTS.md`): stage only your own paths.

```sh
scripts/verify.sh --all
python3 laching/tools/l10n.py check
python3 laching/tools/store/check.py          # the google.* fields against Google Play's limits
```

`verify.sh --all` runs ktlint, the Kotlin core's vector tests (`:<android.core>:test`), the Android strings against the
catalog and the checks the app lists in `verify.checks`. It doesn't build the app module, so run that module's own
tests too (the app's notes name the command, such as `./gradlew :<android.app>:testDebugUnitTest` in `android.dir`).
When a screen changed, `python3 laching/tools/check-layout-android.py` (every language, on the emulators; slow, so in
the background). Then run the **release** build once on a device or an emulator the way a user gets it: it is signed
and can be shrunk, so it can fail where the debug app runs. It launches, onboarding opens on a fresh install, the main
screens open, anything that needs a permission asks only when the feature is chosen, purchases show their prices.
Confirm README, landing and store-listing claims about Android match what ships (the `landing-copy` skill, when a
platform, store or purchase changed).

There is no release gate for Android: `release-gate.py` knows `mac` and `ios` only. The preflight on the release
commit is the check, so run it on that commit, not on a tree with other changes.

## 3. Bump, commit, build the bundle

1. Edit the version (section 1) and commit it with the work (`Release Android 1.0 (7)`).
2. Build the signed release bundle from a tree with no uncommitted changes, in the background, its output in a log:
   ```sh
   cd <android.dir> && ./gradlew :<android.app>:bundleRelease
   ```
   The bundle is `<android.dir>/<android.app>/build/outputs/bundle/release/<android.app>-release.aab`. It has to be
   signed with the app's upload key (Google Play re-signs with the app's key); the app's notes say where the build
   reads it from. Without the key the build is unsigned or fails: stop and ask, never handle the key.

## 4. Google Play

The credentials are the owner's to set up, never yours (`laching/tools/store/google-api-setup.md`: the service
account needs the release permissions of its Step 4). Every command is a dry run without `--apply`; without
credentials the dry run reads the local files alone and nothing can be applied.

1. **What Google Play has:**
   ```sh
   python3 laching/tools/store/push-google.py status
   ```
   It lists the languages, the graphics, the products and each **track** with its releases (`track <name>: 6
   completed; 7 inProgress 10%`). Take a track's name from this list, never from memory: `--track` has no default, and
   a name Google Play doesn't list is refused before anything is uploaded.
2. **The listing**, when its text or graphics changed (**skip the screenshots by default**, as for the other stores:
   render new ones only when a screen they show changed visibly; `~/.venvs/screens/bin/python
   laching/tools/store-screenshots.py --canvas android-phone|android-tablet`, any Python 3.11 or later with Pillow 13
   or later):
   ```sh
   python3 laching/tools/store/push-google.py prepare [--only text,graphics,products]
   python3 laching/tools/store/push-google.py prepare ... --apply   # the owner's word first (see *Go-ahead*)
   ```
3. **The bundle, to the testing track** the notes name:
   ```sh
   python3 laching/tools/store/push-google.py release <the .aab> --track <track>
   python3 laching/tools/store/push-google.py release <the .aab> --track <track> --apply
   ```
   The dry run says whether the bundle would be uploaded or Google Play already has that file (by its SHA-256, with
   its version code), what the track has now and what it would get. `--apply` uploads the bundle, sets the track's
   release to its version code and commits the edit: one step, so a failure leaves Google Play as it was. A refusal
   names Google Play's reason (a version code already used, an unsigned bundle, a permission the service account
   lacks): fix that, never retry as is.
4. **Check the testing build** (the owner, or whoever is a tester on that track): install it from Google Play and run
   the checks of section 2. A build that fails here never goes to production: fix it and release a new version code.
5. **Production** (see *Go-ahead*), with the same file, which is not uploaded again:
   ```sh
   python3 laching/tools/store/push-google.py release <the .aab> --track production --rollout 10          # then --apply
   python3 laching/tools/store/push-google.py release <the .aab> --track production --rollout 50 --apply  # raise it
   python3 laching/tools/store/push-google.py release <the .aab> --track production --apply               # everyone
   ```
   `--rollout <percent>` under 100 is a staged rollout (Google's documentation describes it for the production track);
   without it the release goes to every user of the track. `--draft` makes a draft instead, served to no one until it
   is rolled out in Play Console. A track that already has the release as asked is left alone.
6. **Release notes.** The tool writes none of its own and names no new release (Google Play names it after the
   bundle's version name). When the release should say what's new, release it with `--draft`: the owner writes the
   notes in Play Console and starts the rollout there. A release the track already has for the version code (that
   draft, a staged rollout being raised) keeps what Play Console holds for it: the tool sends its name, notes and
   country targeting back and changes only the status and the percentage, and the dry run names what it keeps (`its
   release of version code 7 keeps its name, releaseNotes`). When a release with notes shows no such line, stop: the
   update would clear them. After the first raise of a rollout that has notes, check in Play Console that they are
   still there. Halting a rollout is Play Console's.
7. **Review.** A committed edit is sent for publishing by itself: there is no submit step as on the App Store, so a
   production release goes live once Google's review passes (or waits for the owner's **Publish** when managed
   publishing is on in Play Console). A commit made while earlier changes are in review cancels that review and sends
   everything again (the API's default), so apply the listing and the bundle one after the other, then leave it. When
   Google Play answers that the changes can't be sent for review automatically, add `--not-sent-for-review`: they
   then wait in Play Console's **Publishing overview** for the owner's **Send for review**.

## 5. Wrap up

- Tag `android-<versionName>-<versionCode>` (for example `android-1.0-7`) on the release commit once the bundle is on
  its track, and push the release's commits and the tag (only the release's own, see *Go-ahead*).
- Record the version code, the track, the rollout and the review status where the app's notes say.
