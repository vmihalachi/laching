---
name: localization
description: Add, change or translate user-facing text in a Laching companion app (the String Catalogs in companion.json `l10n.catalog`/`l10n.plist`, the landing page's i18n files) without loading the catalog into context. Use whenever a change adds or edits UI strings, the character's phrases or jokes, notifications or landing copy, or when asked to translate, fix translations, add a language or write a language's style guide.
---

# Localization workflow

The app's `Localizable.xcstrings` grows with every phrase and language; reading or editing it directly makes every
later turn expensive. Use `laching/tools/l10n.py` (every path and language comes from `companion.json`): it prints
short summaries and writes small work files. App specifics (the character's voice, the glossary, who reviews which
language) are in the app's `DESIGN.md` and `.agents/notes/localization.md` when it exists: read them first. What each
language's text looks like (its form of address, its labels, its punctuation, the product's terms) is in that
language's style guide, `<l10n.styleDir>/<lang>.md`, and `laching/tools/l10n-style.py` checks the result by pattern.

## Rules

- Never `view`, `cat` or `grep -A/-C` the `.xcstrings` files, and never dump whole landing i18n files into context
  (the hook refuses). To look up one key, `grep -n '"<key>"' <file>` without context lines, or
  `python3 laching/tools/l10n.py status -v`.
- Never hand-edit translations into the catalogs. Go through `export` → fill → `apply`, which validates format
  specifiers, `{placeholders}`, HTML tags and plural categories (`l10n.pluralCategories`).
- **Transcreate, never translate literally**, everywhere: app, phrases, landing, every language. A calque is a bug
  even when it's accurate. The work files carry the generic rules plus the app's (`l10n.rulesFile`) and the names to
  keep (`l10n.keepNames`); keep the rules file current when the voice changes.
- **A style guide per language, written before the language is translated.** One rule for every language ("talk to
  the user informally") leaves each translator to guess what informal means there, and the guesses differ from string
  to string: polite and casual endings mixed in Japanese and Korean, a formal pronoun in informal French, one thing
  called two names. So each language has `<l10n.styleDir>/<lang>.md`, at most 150 words of plain prose: the form of
  address and register with example endings (decided by what a friendly consumer app in that language uses), how
  buttons and labels are worded, quotes and punctuation, the product's terms (source term → the one translation), and
  the mistakes a review found. `export` appends it to that language's work-file `rules` and names a language that has
  none; for text that goes through no work file (a store listing, a legal page, a caption), paste the guide into the
  translator's prompt. An app without `l10n.styleDir` has no guides yet: set the key (a folder beside
  `l10n.rulesFile`) and write them before its next language or full export.
- **The style check finds known mistakes, never a wrong meaning.** `python3 laching/tools/l10n-style.py` reads every
  surface (the catalogs, the landing page, the store listing, the caption files, the legal pages) and fails on the
  wrong form of address, another language's letters or words, a traditional character in Simplified Chinese,
  half-width punctuation in Japanese and Chinese, a cedilla ş/ţ in Romanian, a term the app ruled out and a string
  left in the source language. Those are patterns: a word taken in its other sense, a calque or a sentence that reads
  badly passes it, and is the second reader's to find (step 7). The rules about a language ship with Laching; the
  app's `<l10n.styleDir>/rules.json` adds its term rules and its `allow` entries (how the two merge:
  `laching/tools/README.md`, *`l10n-style.py`*). A finding that is right as it stands goes in the rule's `allow`,
  never around the check; an `allow` lets its whole string by, so a word that only looks like the mistake is left
  out in the pattern instead. Of a store listing it reads the fields alone (the block under each heading), never the
  file's notes. When a review settles a term or finds a new kind of mistake, add it to the guide, and to the rules
  when a pattern can catch it (with a `bad` and a `good` example; `--self-test` proves them). A mistake about the
  language itself (a form of address, a regional word) is worth an issue on Laching, whose rules every app gets.
- **Language-scoped phrases.** A phrase listed for some languages (`languages` in the bank) exists only there: its
  keys are required in those languages and skipped everywhere else (`status`, `check`, `export`, `export-windows`).
  Its source text is in its own language (an Italian-only joke is written in Italian), so `l10n-style.py` reads it
  in its languages alone and never reports it as left in the source language: it needs no `untranslated.allow`.
- Recorded voices say exactly the catalog text: a changed line is *pending* in every voiced language until it's
  re-recorded (`voice` skill); users never hear it meanwhile.
- **A phrase with two numbers counts one through a substitution.** A plural over both (`%lld of %lld earned`) makes
  Xcode warn that it can't tell which number counts, positions or not, even with one number in each form (spelled two
  ways, as `%lld:%02lld` or a whole number and a fraction, it fails the build), and `check` reports it. Its English
  value is `%#@earned@`, a substitution (argNum and formatSpecifier of the counted number) whose forms hold `%arg` for
  that number and the other with its position (`%arg of %2$lld earned`); translations keep both. Beside a
  substitution, give every number its position: Apple counts a positionless one without the substitution, so
  `%#@hours@, %lld min` prints the hours twice. `check` reports that too, and a substitution with no argNum or placed
  at another argument than its argNum.
- **A percent sign is written as the source writes it.** Apple formats a string only when the call passes arguments,
  which the source decides for every language: where it has a specifier, a plural or a substitution, a percent sign
  is `%%` (a `%` before a space or right after a number reads an argument, `50%OFF` prints "505FF", and a `%` that
  starts no specifier is dropped); where it has none, a plain `%` (a `%%` shows twice). `check` reports both; landing
  strings aren't printf, so their `%` is free.

## Steps

1. **Write the code** with source-language strings as usual. Phrases and jokes: `add-phrase` skill
   (`phrases.py sync` adds their keys). Landing copy: add the key to the source language's file only.
2. **Sync**: `python3 laching/tools/l10n.py sync` builds and adds new keys to the catalog. Skip it if the app
   didn't change.
3. **See the gaps**: `python3 laching/tools/l10n.py status`. If source text changed under an existing key, add
   `--since HEAD` (or the base ref). Stale keys the code no longer uses: `prune`.
4. **Export and fan out**: `python3 laching/tools/l10n.py export [--since HEAD]` writes
   `<mac.dir>/build/l10n/<lang>.json`, one per language with gaps, and ends with the batch's size, as in
   `3 distinct strings in 16 files`: a string counts once, however many languages lack it. The threshold is **ten
   strings**:

   - **Fewer than ten**: launch one background sub-agent that translates every file. One per language would each
     load the rules and the context to translate a line or two.
   - **Ten or more**: launch one background sub-agent per file, all in the same turn.

   A fast, cheaper model is fine for both: the second reader (step 7) is where the stronger one goes. The prompt for
   one file:

   > Translate the work file `<path>` for <displayName> (<one line about the character from DESIGN.md>). Read the file,
   > follow its `rules` and `glossary` (above all: transcreate, write it as a native copywriter would, never word for
   > word), fill every `value` (and `en_plural.one` where relevant), and save it in place as JSON. Don't touch any
   > other file and don't open `.xcstrings` files. Reply with one line: the number of strings you filled and anything
   > you were unsure about.

   For the one sub-agent that takes every file, list the paths instead, say that each file's `lang` names its
   language and its `glossary` is that language's, and ask for one line per language.

   Don't read the work files yourself; wait for the one-line replies.
5. **Apply**: `python3 laching/tools/l10n.py apply '<mac.dir>/build/l10n/*.json'`. If it rejects entries, send the
   error lines back to the sub-agent that filled that language and apply again. It then regenerates the exports the
   app has (the Windows `.resw`, the Linux `.po`, the Android `strings.xml` and locale config), so there is no export
   step: commit them with the catalog. If an export fails, it says why and exits 2; the catalog is already written, so
   fix the cause and run `l10n.py export-windows` (or `export-linux`, `export-android`).
6. **Verify**: `python3 laching/tools/l10n.py check` must print `ok` for every language. It also fails when the
   exports are stale. After `apply` they aren't; after a change with nothing to apply (a `prune`, a changed comment),
   run `l10n.py export-windows` (or `export-linux`, `export-android`) and commit the output. Then the style, in an
   app with `l10n.styleDir`: `python3 laching/tools/l10n-style.py` (`--lang <code> ...` for the languages you
   touched) must print `ok`, after `apply` and after any edit to a store listing, a caption file or a legal page.
   Send each finding back to the translator of that language with its style guide, apply, check again. Build the app
   (or run the tests); when landing copy changed, build the landing page.
7. **A second reader** for a new language, a full export, a store listing, a legal page and anything written from
   scratch: one sub-agent per language on a stronger model than the translator's (the strongest you can launch),
   acting as a native copy editor. Give it the source text beside the translation, the developer's comments (the work
   file has both) and the language's style guide, and ask for what no pattern finds: a wrong meaning (a word taken in
   its other sense), mixed register, one thing called two names, calques, gendered wording where the language can
   avoid it. It returns its corrections as a work file (the same shape, only the entries it changes), which goes
   through `apply` and step 6 again. The translator never reviews its own work, and passing `l10n-style.py` is no
   review. A few changed keys need no second reader.
8. **Report**: list the new or changed strings in the languages the owner reviews (`.agents/notes/localization.md`),
   source → translation, one line each, anything the sub-agents flagged as unsure, and which languages no native
   speaker has read when the text has legal or store weight.

## Adding a language

Add the code to `languages.all` in `companion.json` and to `CFBundleLocalizations` in the XcodeGen spec (then
`xcodegen generate`); add it to the landing page's language list and create its empty i18n file. If it needs plural
categories other than one/other, add them to `l10n.pluralCategories`.

**Write its style guide before anything is translated**: `<l10n.styleDir>/<code>.md`, as the rule above describes.
`l10n-style.py` ships rules for the languages it knows (a regional code gets its language's: `es-MX` those of `es`);
for one it has none for, give the language an entry in `<l10n.styleDir>/rules.json`, where an empty list says there is
nothing to check by pattern. The check fails for a language with no guide, and for one with no rules on either side.

Then steps 3–8: `export` lists every string, each work file carries the guide, and a new language always gets the
second reader.
