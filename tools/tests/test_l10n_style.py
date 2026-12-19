#!/usr/bin/env python3
"""Tests for tools/l10n-style.py and the rules it ships (tools/l10n-style-rules.json) over the fixture app: the shipped
rules against their own examples, every surface it reads (of a store listing its fields alone), a string left in the
source language and a phrase that has none, a language without a guide or without rules, how an app's `rules.json`
merges over the shipped rules, and the exit codes."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import companion  # noqa: E402
from support import TOOLS, FixtureAppTestCase, quiet  # noqa: E402

spec = importlib.util.spec_from_file_location("l10n_style", TOOLS / "l10n-style.py")
style = importlib.util.module_from_spec(spec)
spec.loader.exec_module(style)

STYLE = "macos/scripts/l10n-style"
FORMAL = "Bitte schließen Sie andere Apps."
"""What the shipped German rule catches: the fixture app says du."""


class StyleTestCase(FixtureAppTestCase):
    """The fixture app with `l10n.styleDir` set and a guide for each of its languages."""

    def setUp(self):
        super().setUp()
        self.manifest = self.root / "companion.json"
        self.data = json.loads(self.manifest.read_text("utf8"))
        self.data["l10n"]["styleDir"] = STYLE
        self.write_config()
        self.style = self.root / STYLE
        self.style.mkdir()
        for lang in ("it", "de"):
            (self.style / f"{lang}.md").write_text(f"# {lang}\n\nSay it informally.\n", "utf8")
        self.catalog = self.root / self.data["l10n"]["catalog"]

    def write_config(self):
        self.manifest.write_text(json.dumps(self.data), "utf8")

    def rules(self, languages: dict, **top):
        """The app's own rules.json."""
        (self.style / "rules.json").write_text(json.dumps({**top, "languages": languages}, ensure_ascii=False), "utf8")

    def say(self, key: str, lang: str, value: str):
        """Sets a catalog string's translation."""
        data = json.loads(self.catalog.read_text("utf8"))
        data["strings"][key].setdefault("localizations", {})[lang] = {"stringUnit": {"state": "translated", "value": value}}
        self.catalog.write_text(json.dumps(data, ensure_ascii=False), "utf8")

    def write(self, path: str, text: str) -> Path:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, "utf8")
        return file

    def run_check(self, *argv: str) -> tuple[int, list[str]]:
        code, text = quiet(style.main, list(argv))
        return code, text.splitlines()

    def refused(self, *argv: str) -> str:
        """What a run that can't start says: exit 2, the reason on stderr."""
        error = io.StringIO()
        with self.assertRaises(SystemExit) as stopped, redirect_stderr(error):
            quiet(style.main, list(argv))
        self.assertEqual(stopped.exception.code, 2)
        return error.getvalue()


class ShippedRulesTests(unittest.TestCase):
    def test_every_rule_proves_itself(self):
        code, text = quiet(style.self_test, style.Rules(None))
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r"^l10n-style --self-test: \d+ examples caught or let by as they should be\n$")

    def test_the_rules_are_about_languages(self):
        shipped = json.loads(style.SHIPPED.read_text("utf8"))
        self.assertEqual(shipped["untranslated"], {"minWords": 3, "allow": []})
        for lang, rules in shipped["languages"].items():
            self.assertEqual(len({rule["id"] for rule in rules}), len(rules), f"{lang}: an id names one rule")
            for rule in rules:
                where = f"{lang} {rule['id']}"
                self.assertNotEqual(rule["id"], "wrong-term", f"{where}: a product's terms are the app's rules")
                self.assertTrue(rule["why"] and rule["bad"], f"{where}: a reason and an example that proves it")
                self.assertLessEqual(set(rule) - {"id", "pattern", "why", "bad"}, {"good", "allow", "unit", "skipSurfaces"})
                self.assertLessEqual(set(rule.get("skipSurfaces", [])), {"legal"}, f"{where}: only what every app has")
        for lang in ("de", "es", "fr", "it", "ja", "ko", "pt-BR", "ro", "zh-Hans"):
            self.assertIn(lang, shipped["languages"])

    def test_what_the_rules_catch(self):
        rules = style.Rules(None)
        def caught(lang, text):
            return [rule.id for rule in rules.of(lang) if rule.match(text)]
        self.assertEqual(caught("es", "Cierre usted las otras apps."), ["formal-or-plural-address"])
        self.assertEqual(caught("ro", "Ştiai că"), ["cedilla-letters"])
        self.assertEqual(caught("zh-Hans", "開啟攝影機"), ["traditional-character"])
        self.assertEqual(caught("zh-Hans", "摄像头: 开"), ["half-width-punctuation"])
        self.assertEqual(caught("ja", "すごい!"), ["half-width-punctuation"])
        self.assertEqual(caught("ja", "少し休みましょう。頭を下に向けないでね。"), ["casual-ending"], "sentence by sentence")
        self.assertEqual(caught("de", "<b>Sie</b> kommen wieder, sobald du die App öffnest."), [], "they, at a sentence's start")
        self.assertEqual(caught("de", "Schließ %1$@, wenn <b>Sie</b> fertig&nbsp;sind."), ["formal-address"], "as a reader sees it")

    def test_the_form_of_address_a_language_has_more_than_one_way_to_miss(self):
        rules = style.Rules(None)
        def found(lang, text):
            return [rule.match(text) for rule in rules.of(lang) if rule.match(text)]
        # French: a word that only looks like a vous verb lets nothing else in its string by.
        self.assertEqual(found("fr", "Cliquez dessus, puis sur Dis quelque chose. Dis-lui Chut : il pique du nez."), ["Cliquez"])
        self.assertEqual(found("fr", "C'est assez : fermez tout et restez chez toi."), ["fermez"])
        self.assertEqual(found("fr", "Dites-lui Chut : il pique du nez et se tait."), ["Dites-"], "no -ez and no vous")
        self.assertEqual(found("fr", "Il parle ; dites-lui chut et il pique du nez."), ["dites-"], "mid-sentence too")
        self.assertEqual(found("fr", "Faites une pause."), ["Faites"])
        self.assertEqual(found("fr", "Les pauses faites aujourd'hui, les choses dites hier."), [], "participles")
        self.assertEqual(found("fr", "Prends rendez-vous, c'est assez simple chez toi : il pique du nez."), [])
        self.assertEqual(found("fr", "VOS HEURES, VOTRE RYTHME"), ["VOS"], "a heading in capitals")
        self.assertEqual(found("fr", "Ce tournesol est le vôtre."), ["vôtre"])
        self.assertNotIn("allow", next(rule for rule in json.loads(style.SHIPPED.read_text("utf8"))["languages"]["fr"]
                                       if rule["id"] == "formal-address"), "the pattern leaves the look-alikes out itself")
        # Spanish: vos is neither usted nor vosotros.
        self.assertEqual(found("es", "Hacé clic cuando vos quieras."), ["Hacé"])
        self.assertEqual(found("es", "Cuando quieras, yo te aviso con mi voz."), [])
        # Brazilian Portuguese: the tu form of a verb only the user does, and the European word for an app.
        self.assertEqual(found("pt-BR", "Pronto. Clica em mim!"), ["Clica"])
        self.assertEqual(found("pt-BR", "Quando você clica, ele responde. Clique de novo."), [], "with você it is the indicative")
        self.assertEqual(found("pt-BR", "Abra a aplicação."), ["aplicação"])
        self.assertEqual(found("pt-BR", "Definições"), ["Definições"], "a label is where the word is capitalised")
        self.assertEqual(found("pt-BR", "ECRÃ INTEIRO"), ["ECRÃ"], "a heading in capitals")
        self.assertEqual(found("pt-BR", "Ajustes da tela e da câmera"), [])

    def test_a_regional_code_gets_its_languages_rules(self):
        rules = style.Rules(None)
        self.assertEqual([rule.id for rule in rules.of("es-MX")], [rule.id for rule in rules.of("es")])
        self.assertEqual([rule.id for rule in rules.of("pt-BR")], ["tu-address", "tu-imperative", "european-portuguese"], "its own")
        self.assertIsNone(rules.of("fi"), "none shipped and none of the app's: the check says so")


class CheckTests(StyleTestCase):
    def test_a_clean_app_passes(self):
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]))
        self.assertEqual(self.run_check("--self-test")[0], 0)

    def test_without_the_key_it_refuses(self):
        del self.data["l10n"]["styleDir"]
        self.write_config()
        self.assertIn("l10n-style: companion.json has no l10n.styleDir", self.refused())
        code, text = quiet(style.main, ["--self-test"])
        self.assertEqual(code, 0, "the shipped rules alone")
        self.assertIn("caught or let by", text)

    def test_the_form_of_address_in_the_app(self):
        self.say("Say something", "de", FORMAL)
        self.assertEqual(self.run_check(), (1, [
            f"de app:Say something: formal-address: “Sie” in “{FORMAL}”: the formal Sie/Ihr; the app says du",
            f"l10n-style: 1 finding(s). Fix the text through the localization skill, following {STYLE}/<lang>.md; "
            f"a finding that is right as it stands goes in the rule's `allow` in {STYLE}/rules.json.",
        ]))

    def test_a_plural_form_is_read(self):
        data = json.loads(self.catalog.read_text("utf8"))
        forms = data["strings"]["%lld lines"]["localizations"]["de"]["variations"]["plural"]
        forms["other"]["stringUnit"]["value"] = "%lld Zeilen für Sie"
        self.catalog.write_text(json.dumps(data, ensure_ascii=False), "utf8")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("de app:%lld lines[other]: formal-address: “Sie” in “%lld Zeilen für Sie”"), lines)

    def test_only_the_languages_asked_for(self):
        self.say("Say something", "de", FORMAL)
        self.say("Say something", "it", "La preghiamo di parlare.")
        code, lines = self.run_check()
        self.assertEqual((code, [line.split(":")[0] for line in lines[:-1]]), (1, ["it app", "de app"]))
        code, lines = self.run_check("--lang", "it")
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("it app:Say something: formal-or-plural-address: “La preghiamo”", lines[0])
        self.assertEqual(self.run_check("--lang", "en"), (0, ["l10n-style: ok"]), "the source language has no translation")

    def test_a_language_the_app_lacks_is_refused(self):
        self.say("Say something", "de", FORMAL)
        for words in (["zz"], ["DE"], ["de", "zz"]):
            with self.subTest(words=words):
                said = self.refused("--lang", *words)
                self.assertIn("l10n-style: unknown language " + ", ".join(w for w in words if w != "de"), said)
                self.assertIn("(languages.all: en, it, de)", said)

    def test_a_string_left_in_the_source_language(self):
        self.say("Hello. This is how I sound.", "de", "Hello. This is how I sound.")
        self.say("Shh", "de", "Shh")
        self.say("Say something", "de", "Say something")
        self.assertEqual(self.run_check()[1][:-1], [
            "de app:Hello. This is how I sound.: untranslated: “Hello. This is how I sound.” is the en text",
        ], "a word or two (a name, OK) may well be the same")
        self.rules({}, untranslated={"minWords": 2})
        self.assertEqual([line.split(": ")[0] for line in self.run_check("--lang", "de")[1][:-1]],
                         ["de app:Hello. This is how I sound.", "de app:Say something"], "the app's number replaces the shipped")
        self.rules({}, untranslated={"minWords": 2, "allow": ["^app:Hello\\. This"]})
        self.assertEqual([line.split(": ")[0] for line in self.run_check("--lang", "de")[1][:-1]], ["de app:Say something"])
        self.rules({}, untranslated={"allow": ["^app:Hello\\. This"]})
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]), "what the app allows is added")

    def test_a_phrase_of_some_languages_only_has_no_source_text(self):
        self.rules({}, untranslated={"minWords": 2})
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]), "phrase.ciao is Italian in the bank and in the catalog")
        self.say("phrase.hello", "it", "Hello there.")
        self.assertEqual(self.run_check()[1][:-1], ["it app:phrase.hello: untranslated: “Hello there.” is the en text"],
                         "a phrase of every language still has one")
        self.say("phrase.hello", "it", "Ciao.")
        self.say("phrase.ciao", "it", "La preghiamo di salutare tutti!")
        self.say("phrase.ciao", "de", FORMAL)
        code, lines = self.run_check()
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("it app:phrase.ciao: formal-or-plural-address: “La preghiamo”", lines[0],
                      "the language's rules read it where it exists, and nothing does anywhere else")
        scoped = {"phrase.ciao": {"it"}}
        config = companion.load()
        self.assertEqual(style.catalog_strings(self.catalog, "it", "en", scoped)["phrase.ciao"],
                         ("La preghiamo di salutare tutti!", ""))
        self.assertNotIn("phrase.ciao", style.catalog_strings(self.catalog, "de", "en", scoped))
        self.assertEqual(style.collect(config, "it")["app:phrase.hello"], ("Ciao.", "Hello there."))
        self.assertNotIn("app:phrase.ciao", style.collect(config, "de"))

    def test_a_listing_is_read_field_by_field(self):
        listing = self.root / "store-listing" / "de.md"
        text = listing.read_text("utf8")
        heading = "### Subtitle `apple.subtitle`\n"
        notes = ("Copy each block into its field, wenn Sie fertig sind.\n\n```sh\nfür Sie\n```\n\n"
                 "## Notizen für Sie\n\n```text\nUnter keinem Feld: für Sie\n```\n\n")
        listing.write_text(text.replace(heading, notes + heading + "\nShown under the name, für Sie.\n"), "utf8")
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]), "the notes for whoever fills the forms reach no store")
        config = companion.load()
        keys = [key.rsplit(":", 1)[0] for key in style.collect(config, "de") if key.startswith("store:")]
        fields = [field for field in style.listing.parse(listing) if "keywords" not in field and "search" not in field]
        self.assertEqual(list(dict.fromkeys(keys)), [f"store:{field}" for field in fields], "what store/check.py reads")
        self.assertIn("apple.subtitle", fields)

    def test_the_store_listing_without_its_word_lists(self):
        listing = self.root / "store-listing" / "de.md"
        text = listing.read_text("utf8")
        text = text.replace("begleiter,haustier,menüleiste", "begleiter,wenn Sie,menüleiste").replace("freund\n", "für Sie\n")
        listing.write_text(text.replace("Nichts verlässt deinen Mac.", "Nichts verlässt Ihren Mac."), "utf8")
        code, lines = self.run_check()
        number = text.splitlines().index("Nichts verlässt deinen Mac.") + 1
        self.assertEqual(lines[:-1], [
            f"de store:apple.description:{number}: formal-address: “Ihren” in “Nichts verlässt Ihren Mac.”: "
            "the formal Sie/Ihr; the app says du",
        ], "keywords and search terms are words to find the app by, not sentences")

    def test_the_landing_page(self):
        self.data["l10n"]["landing"] = "site/i18n"
        self.write_config()
        self.write("site/i18n/en.json", json.dumps({"hero": {"title": "A friend at your desk", "cta": "Get it"}}))
        self.write("site/i18n/de.json", json.dumps({"hero": {"title": "A friend at your desk", "cta": "Holen Sie es"}}))
        self.assertEqual(self.run_check()[1][:-1], [
            "de landing:hero.title: untranslated: “A friend at your desk” is the en text",
            "de landing:hero.cta: formal-address: “Sie” in “Holen Sie es”: the formal Sie/Ihr; the app says du",
        ])

    def test_text_files_and_the_captions_capture_names(self):
        self.data["l10n"]["textFiles"] = ["macos/scripts/film-captions.json"]
        self.data["screenshots"]["store"] = {"captions": "macos/scripts/store-captions.json", "out": "store-listing/shots"}
        self.write_config()
        self.write("macos/scripts/film-captions.json", json.dumps({
            "en": {"intro": {"shot": "Look at your desk", "line": "Three good words"}},
            "de": {"intro": {"shot": "Schauen Sie hin", "line": "Three good words"}},
        }))
        self.write("macos/scripts/store-captions.json", json.dumps({
            "en": {"shots": [{"shot": "panel-light", "title": "It says things"}]},
            "de": {"shots": [{"shot": "wenn Sie", "title": "Es spricht mit Ihnen"}]},
        }))
        self.assertEqual([line.split("”: ")[0] for line in self.run_check()[1][:-1]], [
            "de store-captions:shots.0.title: formal-address: “Ihnen” in “Es spricht mit Ihnen",
            "de film-captions:intro.shot: formal-address: “Sie” in “Schauen Sie hin",
            "de film-captions:intro.line: untranslated: “Three good words” is the en text",
        ], "a `shot` names a capture only in screenshots.store.captions")

    def test_legal_pages(self):
        self.data["l10n"]["legalPages"] = ["site/{lang:lower}/privacy/index.html", "site/terms.{lang}.html"]
        self.write_config()
        self.write("site/de/privacy/index.html", "<html><head>\n<title>Für Sie</title>\n</head><body>\n"
                   "<style>\np { content: 'für Sie'; }\n</style>\n<h1>Datenschutz</h1>\n"
                   "<p>Wir geben <b>Ihre</b> Daten nicht weiter&nbsp;an den Rechner.</p>\n</body></html>\n")
        self.write("site/terms.de.html", "<p>Der Rechner bleibt bei dir.</p>\n")
        self.say("Say something", "de", "Frag den Rechner")
        term = {"id": "wrong-term", "pattern": "Rechner", "why": "the app says Mac", "bad": ["Rechner"]}
        self.rules({"de": [{**term, "skipSurfaces": ["legal"]}]})
        self.assertEqual([line.rsplit(": ", 1)[0] for line in self.run_check()[1][:-1]], [
            "de app:Say something: wrong-term: “Rechner” in “Frag den Rechner”",
            "de legal:site/de/privacy/index.html:8: formal-address: “Ihre” in “Wir geben Ihre Daten nicht weiter an den Rechner.”",
        ], "the head, scripts and styles are no text, and a rule may leave the legal pages out")
        self.rules({"de": [{**term, "surfaces": ["legal"]}]})
        self.assertEqual([line.split(": ")[0] + ": " + line.split(": ")[1] for line in self.run_check()[1][:-1]], [
            "de legal:site/de/privacy/index.html:8: formal-address",
            "de legal:site/de/privacy/index.html:8: wrong-term",
            "de legal:site/terms.de.html:1: wrong-term",
        ])
        config = companion.load()
        self.assertEqual([companion.rel(path, self.root) for path in style.legal_pages(config, "pt-BR")],
                         ["site/pt-br/privacy/index.html", "site/terms.pt-BR.html"])

    def test_a_language_needs_a_guide_and_rules(self):
        (self.style / "de.md").unlink()
        self.data["languages"]["all"] += ["fi", "es-MX"]
        self.write_config()
        self.write(f"{STYLE}/es-MX.md", "# es-MX\n")
        data = json.loads(self.catalog.read_text("utf8"))
        data["strings"]["Say something"]["localizations"]["es-MX"] = {"stringUnit": {"state": "translated", "value": "Diga usted algo"}}
        self.catalog.write_text(json.dumps(data, ensure_ascii=False), "utf8")
        self.assertEqual(self.run_check()[1][:-1], [
            f"de: no style guide ({STYLE}/de.md)",
            f"fi: no style guide ({STYLE}/fi.md)",
            f"fi: no rules: l10n-style ships none for it, so give it an entry in {STYLE}/rules.json "
            "(an empty list says there are none to check)",
            "es-MX app:Say something: formal-or-plural-address: “usted” in “Diga usted algo”: usted or vosotros; the app says tú",
        ])
        self.write(f"{STYLE}/de.md", "# de\n")
        self.write(f"{STYLE}/fi.md", "# fi\n")
        self.rules({"fi": [], "es-MX": [{"id": "formal-or-plural-address", "off": True}]})
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]))


class MergeTests(StyleTestCase):
    def ids(self, lang: str = "de") -> list[str]:
        return [rule.id for rule in style.Rules(self.style, self.root).of(lang)]

    def test_the_apps_rules_come_after_the_shipped_ones(self):
        self.rules({"de": [{"id": "wrong-term", "pattern": "Rechner", "why": "the app says Mac", "bad": ["Rechner"]}]})
        self.assertEqual(self.ids(), ["formal-address", "wrong-term"])
        self.assertEqual(self.ids("it"), ["formal-or-plural-address"], "a language the app says nothing about")
        self.say("Say something", "de", "Frag den Rechner")
        self.assertIn("de app:Say something: wrong-term: “Rechner” in “Frag den Rechner”: the app says Mac", self.run_check()[1])

    def test_allow_is_added_to_a_shipped_rule(self):
        self.say("Say something", "de", FORMAL)
        self.rules({"de": [{"id": "formal-address", "allow": ["^Bitte schließen Sie"]}]})
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]))
        rule = style.Rules(self.style, self.root).of("de")[0]
        self.assertEqual(rule.why, "the formal Sie/Ihr; the app says du", "what the app doesn't give stays")
        self.assertTrue(rule.match("Das gehört Ihnen."), "and so does the pattern")
        ja = style.Rules(self.style, self.root)
        self.rules({"ja": [{"id": "casual-ending", "allow": ["^すごいよ$"]}]})
        merged = style.Rules(self.style, self.root).of("ja")[0]
        self.assertEqual(len(merged.allow), len(ja.of("ja")[0].allow) + 1, "added to the shipped ones, not instead of them")

    def test_a_field_given_replaces_the_shipped_one(self):
        self.say("Say something", "de", FORMAL)
        self.rules({"de": [{"id": "formal-address", "why": "we say du here", "surfaces": ["store"]}]})
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]), "only the store listing now")
        self.rules({"de": [{"id": "formal-address", "why": "we say du here"}]})
        self.assertIn(f"de app:Say something: formal-address: “Sie” in “{FORMAL}”: we say du here", self.run_check()[1])
        self.rules({"de": [{"id": "formal-address", "pattern": "\\bdu\\b", "why": "the app says Sie", "bad": ["Wenn du magst"],
                            "good": [FORMAL]}]})
        self.assertEqual(self.run_check("--self-test")[0], 0, "a new pattern brings its own examples")
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]))

    def test_off_drops_a_shipped_rule(self):
        self.say("Say something", "de", FORMAL)
        self.rules({"de": [{"id": "formal-address", "off": True}]})
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.run_check(), (0, ["l10n-style: ok"]))

    def test_a_rules_file_that_cant_be_read_stops_the_check(self):
        for rules, reason in [
            ({"de": [{"pattern": "x", "why": "y"}]}, f"{STYLE}/rules.json: de has a rule without an `id`"),
            ({"de": [{"id": "formal-address", "allow": ["a"]}, {"id": "formal-address", "off": True}]},
             f"{STYLE}/rules.json: de changes formal-address twice"),
            ({"de": [{"id": "formal-adress", "allow": ["a"]}]},
             f"{STYLE}/rules.json: de formal-adress has no `pattern` or `why`: a rule of the app's own needs both, and one "
             "that changes a shipped rule carries its id (de has formal-address)"),
            ({"de": [{"id": "wrong-term", "pattern": "Rechner"}]}, "de wrong-term has no `why`"),
            ({"de": [{"id": "wrong-term", "pattern": "(", "why": "y"}]}, "de has a pattern that is no regular expression"),
        ]:
            self.rules(rules)
            self.assertIn(f"error: l10n-style: {reason}" if reason.startswith(STYLE) else reason, self.refused())
        (self.style / "rules.json").write_text("{", "utf8")
        self.assertIn(f"error: l10n-style: {STYLE}/rules.json: ", self.refused("--self-test"))

    def test_the_apps_rules_prove_themselves_too(self):
        term = {"id": "wrong-term", "pattern": "Rechner", "why": "the app says Mac"}
        self.rules({"de": [{**term, "bad": ["Computer"], "good": ["Der Rechner"]}], "it": [term]})
        self.assertEqual(self.run_check("--self-test"), (1, [
            "l10n-style --self-test: de wrong-term missed: Computer",
            "l10n-style --self-test: de wrong-term flagged: Der Rechner",
            "l10n-style --self-test: it wrong-term has no `bad` example",
            "l10n-style --self-test: the rules miss or wrongly flag the lines above",
        ]))


if __name__ == "__main__":
    unittest.main()
