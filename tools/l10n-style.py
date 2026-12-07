#!/usr/bin/env python3
"""The mistakes a translator makes without knowing a language's conventions, caught by pattern: the wrong form of
address (Sie in German, usted in Spanish, a casual よ ending in Japanese), another language's letters or words (a Danish
ø in Swedish, a traditional character in Simplified Chinese, a European Portuguese word in the Brazilian text), a
cedilla ş in Romanian, half-width punctuation in Japanese and Chinese, a term the app decided against, and a string
left in the source language.

It is no native speaker: it finds a known kind of mistake by pattern and never judges meaning. A wrong word sense, a
calque or a sentence that reads badly passes it; those are for the second reader the `localization` skill asks for.

Every path comes from the app's `companion.json`. `l10n.styleDir` names the folder with a style guide per language
(`<lang>.md`, which `l10n.py export` puts in that language's work files) and, optionally, the app's `rules.json`. A
rule is a regular expression that must not match, with the reason a translator is shown, examples that prove it (`bad`
must match, `good` must not: `--self-test`) and the text it knowingly lets by (`allow`).

**Whose rules.** The rules about a language itself ship with this tool (`l10n-style-rules.json`, written for the
informal register of a friendly consumer app). The app's `rules.json` has the same shape and is merged over them, per
language (a code without rules here gets its base language's, `es-MX` those of `es`):

- a rule whose `id` the shipped rules lack is added after them (the app's terms: `wrong-term`);
- a rule with a shipped rule's `id` changes that rule: its `allow` entries are added to the shipped ones, every other
  field it gives replaces the shipped one (a new `pattern` brings its own `bad` and `good`), and `"off": true` drops
  the rule, for an app that addresses its users another way;
- `untranslated.minWords` replaces the shipped number and `untranslated.allow` (patterns over `surface:key`) is added.

A language needs a guide, and rules from one side or the other: for one this tool has none for, an entry in the app's
`rules.json`, where an empty list says there is nothing to check by pattern.

**What it reads**, each a surface a rule can name in `surfaces` or `skipSurfaces`: `app` and `plist` (the String
Catalogs, `l10n.catalog` and `l10n.plist`), `landing` (`<l10n.landing>/<lang>.json`), `store` (`<store.dir>/<lang>.md`,
without the keyword and search-term fields), `legal` (`l10n.legalPages`: HTML pages, one per language), and one surface
per JSON text file with an object per language, named as the file without `.json` (`screenshots.store.captions`, whose
`shot` names are no text, and `l10n.textFiles`). Of a listing file only the fields are read (the block under each
`### … `field.id`` heading, as `store/check.py` reads them): its title and its notes for the maintainer reach no store.
A phrase the bank lists for some languages only (`languages` in `<conformance.dir>/phrases.json`) is read in those
languages alone and is never "left in the source language": its source text is written in its own. Standard library
only.

  python3 laching/tools/l10n-style.py [--lang ja ...]    # 0 when clean, 1 with one line per finding
  python3 laching/tools/l10n-style.py --self-test        # every rule catches its `bad` and passes its `good`
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parent / "store"))
import companion  # noqa: E402
import l10n  # noqa: E402
import listing  # noqa: E402
from companion import base_language  # noqa: E402

NAME = "l10n-style"
SHIPPED = Path(__file__).resolve().parent / "l10n-style-rules.json"
TAG = re.compile(r"<[^>]+>")
# Where a sentence ends, in any language the rules know; the split keeps nothing of the punctuation.
SENTENCE_END = re.compile(r"[。！？!?…]+|\.(?=\s|$)|\n+")
# A format specifier or placeholder, which says nothing about the language around it.
SPECIFIER = re.compile(r"%(?:\d+\$)?(?:#@\w+@|l{0,2}[du@f]|\.\d+f|arg)|\{\w+\}")
WORD = re.compile(r"[^\W\d_]{2,}")
# A store listing's fields that are lists of search words, not sentences.
WORD_LISTS = ("keywords", "search")


class RulesError(Exception):
    """A rules file that can't be read as rules; the message says which entry and why."""


# ------------------------------------------------------------------------------------ the text


def flatten(node, prefix: str = "") -> dict[str, str]:
    """Every string in a JSON tree, by its dotted path."""
    out: dict[str, str] = {}
    items = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    for key, value in items:
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, str):
            out[path] = value
        else:
            out.update(flatten(value, path))
    return out


def catalog_strings(path: Path, lang: str, source: str, scoped: dict[str, set[str]] | None = None) -> dict[str, tuple[str, str]]:
    """A String Catalog's strings in `lang`, by key (and plural or substitution form): (text, source text). A key in
    `scoped` (a phrase that exists in those languages only, `l10n.scoped_keys`) is left out of every other language,
    and where it exists it has no source text: what the catalog keeps as its source is the line in its own language."""
    out: dict[str, tuple[str, str]] = {}

    def forms(key: str, entry: dict, code: str) -> dict[str, str]:
        loc = entry.get("localizations", {}).get(code)
        if loc is None:
            return {"": key} if code == source else {}
        found = {}
        if "stringUnit" in loc:
            found[""] = loc["stringUnit"]["value"]
        for category, form in loc.get("variations", {}).get("plural", {}).items():
            found[category] = form["stringUnit"]["value"]
        for name, sub in loc.get("substitutions", {}).items():
            for category, form in sub["variations"]["plural"].items():
                found[f"{name}.{category}"] = form["stringUnit"]["value"]
        return found

    for key, entry in json.loads(path.read_text("utf8"))["strings"].items():
        if entry.get("shouldTranslate") is False:
            continue
        only = (scoped or {}).get(key)
        if only is not None and base_language(lang) not in only:
            continue
        english = {} if only is not None else forms(key, entry, source)
        for form, text in forms(key, entry, lang).items():
            fallback = english.get(form.rsplit(".", 1)[0] + ".other" if "." in form else "other", "")
            out[f"{key}[{form}]" if form else key] = (text, english.get(form, english.get("", fallback)))
    return out


def text_files(config: companion.Config) -> list[tuple[Path, bool]]:
    """The JSON text files with an object per language: each with whether its `shot` values are capture names (the
    store screenshots' captions) and not text."""
    files = []
    if captions := config.path("screenshots.store.captions"):
        files.append((captions, True))
    files += [(config.root / entry, False) for entry in config.get("l10n.textFiles", [])]
    return files


def legal_pages(config: companion.Config, lang: str) -> list[Path]:
    """`l10n.legalPages` for `lang`: `{lang}` is the code as `languages.all` writes it, `{lang:lower}` in lower case."""
    return [
        config.root / entry.replace("{lang:lower}", lang.lower()).replace("{lang}", lang)
        for entry in config.get("l10n.legalPages", [])
    ]


def collect(config: companion.Config, lang: str) -> dict[str, tuple[str, str]]:
    """Every string the app, its page and its listing say in `lang`, by where it is (`surface:key`), each with its
    source text when the two are paired key by key (empty otherwise)."""
    source = config.source_language
    out: dict[str, tuple[str, str]] = {}
    # The phrases live in the app's catalog, so only there can a key be scoped.
    for surface, key, scoped in (("app", "l10n.catalog", l10n.scoped_keys(config.phrases_file)), ("plist", "l10n.plist", None)):
        if (path := config.path(key)) and path.is_file():
            for name, pair in catalog_strings(path, lang, source, scoped).items():
                out[f"{surface}:{name}"] = pair
    if (landing := config.path("l10n.landing")) and (path := landing / f"{lang}.json").is_file():
        reference = landing / f"{source}.json"
        english = flatten(json.loads(reference.read_text("utf8"))) if reference.is_file() else {}
        for name, text in flatten(json.loads(path.read_text("utf8"))).items():
            out[f"landing:{name}"] = (text, english.get(name, ""))
    if (store := config.path("store.dir")) and (path := store / f"{lang}.md").is_file():
        # Only what ships: the fields, each line under the number the file has it on.
        for field, (first, lines) in listing.blocks(path).items():
            if not any(word in field for word in WORD_LISTS):
                out.update({f"store:{field}:{number}": (line, "") for number, line in enumerate(lines, first) if line.strip()})
    for path, shots in text_files(config):
        if not path.is_file():
            continue
        data = json.loads(path.read_text("utf8"))
        english = flatten(data.get(source, {}))
        for key, text in flatten(data.get(lang, {})).items():
            if not (shots and key.rsplit(".", 1)[-1] == "shot"):
                out[f"{path.stem}:{key}"] = (text, english.get(key, ""))
    for path in legal_pages(config, lang):
        if not path.is_file():
            continue
        # What a reader never sees goes, its line breaks stay: a finding names the line the file has it on.
        hidden = re.compile(r"(?s)<(script|style|head)\b.*?</\1>")
        body = hidden.sub(lambda block: "\n" * block.group(0).count("\n"), path.read_text("utf8"))
        for number, line in enumerate(body.splitlines(), 1):
            if text := html.unescape(TAG.sub("", line)).strip():
                out[f"legal:{companion.rel(path, config.root)}:{number}"] = (text, "")
    return out


def plain(text: str) -> str:
    """The text a reader sees: no tags, no entities, no zero-width break hints, no format specifiers."""
    text = html.unescape(TAG.sub("", text)).replace("​", "").replace("­", "")
    return SPECIFIER.sub("", text)


def units(text: str, unit: str) -> list[str]:
    """What a rule is matched against: the whole string, or each of its sentences without its closing punctuation."""
    if unit != "sentence":
        return [text]
    return [part.strip(" 　\"'」』）)”’") for part in SENTENCE_END.split(text) if part and part.strip()]


def shorten(text: str, limit: int = 70) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


# ------------------------------------------------------------------------------------ the rules


class Rule:
    def __init__(self, lang: str, spec: dict):
        self.lang, self.id, self.why = lang, spec["id"], spec["why"]
        self.pattern = re.compile(spec["pattern"])
        self.unit = spec.get("unit", "string")
        self.surfaces = set(spec["surfaces"]) if spec.get("surfaces") else None
        self.skip = set(spec.get("skipSurfaces", ()))
        self.allow = [re.compile(item) for item in spec.get("allow", ())]
        self.bad, self.good = spec.get("bad", []), spec.get("good", [])

    def applies(self, where: str) -> bool:
        surface = where.split(":", 1)[0]
        return surface not in self.skip and (self.surfaces is None or surface in self.surfaces)

    def match(self, text: str) -> str | None:
        """The offending piece of `text`, or None: an `allow` pattern found in the same unit lets it by."""
        for unit in units(plain(text), self.unit):
            if (found := self.pattern.search(unit)) and not any(allowed.search(unit) for allowed in self.allow):
                return found.group(0)
        return None


def merge(shipped: list[dict] | None, own: list[dict] | None, lang: str, where: str) -> list[dict] | None:
    """A language's rules: the shipped ones, each changed by the app's entry with its `id` (`allow` added, other fields
    replaced, `off` dropping it), then the app's other rules. None when neither side has the language."""
    if shipped is None and own is None:
        return None
    changes: dict[str, dict] = {}
    added: list[dict] = []
    known = {spec["id"] for spec in shipped or ()}
    for spec in own or ():
        if not isinstance(spec, dict) or not isinstance(spec.get("id"), str):
            raise RulesError(f"{where}: {lang} has a rule without an `id`")
        if spec["id"] not in known:
            added.append(spec)
        elif spec["id"] in changes:
            raise RulesError(f"{where}: {lang} changes {spec['id']} twice")
        else:
            changes[spec["id"]] = spec
    out = []
    for spec in shipped or ():
        change = changes.get(spec["id"], {})
        if change.get("off"):
            continue
        fields = {key: value for key, value in change.items() if key not in ("allow", "off")}
        out.append({**spec, **fields, "allow": [*spec.get("allow", ()), *change.get("allow", ())]})
    for spec in added:
        missing = [key for key in ("pattern", "why") if not spec.get(key)]
        if missing:
            ids = ", ".join(sorted(known)) or "none"
            raise RulesError(
                f"{where}: {lang} {spec['id']} has no `{'` or `'.join(missing)}`: a rule of the app's own needs both, "
                f"and one that changes a shipped rule carries its id ({lang} has {ids})"
            )
        out.append(spec)
    return out


class Rules:
    """The shipped rules with an app's merged over them (`style_dir` None: the shipped ones alone)."""

    def __init__(self, style_dir: Path | None, root: Path | None = None):
        shipped = json.loads(SHIPPED.read_text("utf8"))
        own_file = style_dir / "rules.json" if style_dir else None
        self.where = companion.rel(own_file, root) if own_file and root else str(own_file)
        try:
            own = json.loads(own_file.read_text("utf8")) if own_file and own_file.is_file() else {}
        except json.JSONDecodeError as error:
            raise RulesError(f"{self.where}: {error}") from error
        self.shipped: dict[str, list[dict]] = shipped["languages"]
        self.own: dict[str, list[dict]] = own.get("languages", {})
        same, own_same = shipped.get("untranslated", {}), own.get("untranslated", {})
        self.min_words: int = own_same.get("minWords", same.get("minWords", 3))
        self.same_allow = [re.compile(item) for item in [*same.get("allow", ()), *own_same.get("allow", ())]]

    def languages(self) -> list[str]:
        """Every language either side has rules for."""
        return list(dict.fromkeys([*self.shipped, *self.own]))

    def of(self, lang: str) -> list[Rule] | None:
        """`lang`'s merged rules; None when neither side has any (an empty list is an answer: nothing to check)."""
        shipped = self.shipped.get(lang, self.shipped.get(base_language(lang)))
        specs = merge(shipped, self.own.get(lang), lang, self.where)
        if specs is None:
            return None
        try:
            return [Rule(lang, spec) for spec in specs]
        except re.error as error:
            raise RulesError(f"{self.where}: {lang} has a pattern that is no regular expression: {error}") from error

    def untranslated(self, where: str, text: str, english: str) -> bool:
        """A string of at least `minWords` words that still reads exactly as its source text."""
        return (
            bool(english) and text.strip() == english.strip() and len(WORD.findall(plain(english))) >= self.min_words
            and not any(allowed.search(where) for allowed in self.same_allow)
        )


# ------------------------------------------------------------------------------------ the commands


def check(config: companion.Config, langs: list[str] | None) -> int:
    style_dir = config.path("l10n.styleDir")
    if style_dir is None:
        companion.fail(f"{NAME}: companion.json has no l10n.styleDir (the folder of style guides, one <lang>.md each)")
    style = companion.rel(style_dir, config.root)
    rules = Rules(style_dir, config.root)
    source = config.source_language
    if unknown := [lang for lang in langs or () if lang not in config.languages]:
        companion.fail(f"{NAME}: unknown language {', '.join(unknown)} (languages.all: {', '.join(config.languages)})")
    findings = 0
    for lang in config.languages:
        if lang == source or (langs and lang not in langs):
            continue
        if not (style_dir / f"{lang}.md").is_file():
            print(f"{lang}: no style guide ({style}/{lang}.md)")
            findings += 1
        own = rules.of(lang)
        if own is None:
            print(f"{lang}: no rules: {NAME} ships none for it, so give it an entry in {style}/rules.json "
                  f"(an empty list says there are none to check)")
            findings += 1
        for where, (text, english) in collect(config, lang).items():
            for rule in own or ():
                if rule.applies(where) and (found := rule.match(text)):
                    print(f"{lang} {where}: {rule.id}: “{found}” in “{shorten(text)}”: {rule.why}")
                    findings += 1
            if rules.untranslated(where, text, english):
                print(f"{lang} {where}: untranslated: “{shorten(text)}” is the {source} text")
                findings += 1
    if findings:
        print(f"{NAME}: {findings} finding(s). Fix the text through the localization skill, following "
              f"{style}/<lang>.md; a finding that is right as it stands goes in the rule's `allow` in "
              f"{style}/rules.json.")
        return 1
    print(f"{NAME}: ok")
    return 0


def self_test(rules: Rules) -> int:
    wrong = count = 0
    for lang in rules.languages():
        for rule in rules.of(lang) or ():
            if not rule.bad:
                print(f"{NAME} --self-test: {lang} {rule.id} has no `bad` example")
                wrong += 1
            for sample, expected in [(s, True) for s in rule.bad] + [(s, False) for s in rule.good]:
                count += 1
                if bool(rule.match(sample)) != expected:
                    print(f"{NAME} --self-test: {lang} {rule.id} {'missed' if expected else 'flagged'}: {sample}")
                    wrong += 1
    if wrong:
        print(f"{NAME} --self-test: the rules miss or wrongly flag the lines above")
        return 1
    print(f"{NAME} --self-test: {count} examples caught or let by as they should be")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--self-test", action="store_true",
                        help="check every rule, the shipped ones and the app's, against its own examples")
    parser.add_argument("--lang", nargs="*", help="only these languages")
    args = parser.parse_args(argv)
    config = companion.load()
    try:
        if args.self_test:
            return self_test(Rules(config.path("l10n.styleDir"), config.root))
        return check(config, args.lang)
    except RulesError as error:
        companion.fail(f"{NAME}: {error}")
        return 2


if __name__ == "__main__":
    companion.utf8_console()
    sys.exit(main())
