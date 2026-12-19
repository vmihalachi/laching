import LachingCompanion
import LachingTesting
import XCTest

final class LocalizationChecksTests: XCTestCase {
    private let line = Phrase("greeting", .line(source: "Hello"), tags: [], flavor: "friendly")
    private let key = "%@ in %lld minutes (%%)"

    private func check(
        missing: String? = nil, format: String = "%2$lld minuti, %1$@ (%%)", emptyVoices: Bool = false
    ) -> [String] {
        let local = Phrase("local", .sequence(source: ["A", "B"]), tags: [], languages: ["it"])
        let tune = Phrase("music", .tune(sound: "note"), tags: [])
        let key = self.key
        return LocalizationChecks.catalog(
            languages: ["en", "it"], phrases: [line, local, tune], required: [key, "Button"], samples: [("friendly", line)],
            voices: { emptyVoices ? [] : ($0 == "en" ? ["a", "a"] : ["b"]) }
        ) { language in
            { name in
                if "\(language) / \(name)" == missing { return nil }
                switch name {
                case key: return format
                case "Button": return "Button"
                case "phrase.greeting", "voice.a", "voice.b": return "Text"
                case "phrase.local.1", "phrase.local.2": return language == "it" ? "Parte" : nil
                default: return nil
                }
            }
        }
    }

    func testReorderedArgumentsEscapesLocalSequencesAndTunes() {
        XCTAssertEqual(check(), [])
    }

    func testNamesTheLanguageAndMissingKeyEvenForAnotherLanguagesVoice() {
        for name in ["en / voice.b", "it / voice.a", "it / phrase.local.2", "en / Button"] {
            XCTAssertEqual(check(missing: name), ["\(name): missing text"])
        }
        XCTAssertEqual(check(emptyVoices: true), ["en / voice.*: no recordings", "it / voice.*: no recordings"])
    }

    func testMissingRepeatedAndMistypedArguments() {
        for format in ["%@", "%@ %@ %lld", "%1$@ %1$lld", "%2$@ %1$lld", "%@ %d"] {
            XCTAssertEqual(check(format: format), ["en / \(key): placeholders differ", "it / \(key): placeholders differ"])
        }
    }

    func testMissingTableAndInvalidSamplesAndTranslations() {
        let scoped = Phrase("one", .line(source: "Hi"), tags: [], flavor: "local", languages: ["en"])
        let problems = LocalizationChecks.catalog(
            languages: ["en", "it"], phrases: [line, scoped], required: ["Button"],
            samples: [("missing", nil), ("other", line), ("local", scoped)], voices: { _ in ["a"] }
        ) { language in
            guard language == "en" else { return nil }
            return { $0 == "Button" ? "  " : $0 }
        }
        XCTAssertEqual(
            problems,
            [
                "en / Button: missing text", "en / phrase.greeting: missing text", "en / phrase.one: missing text",
                "en / sample.local: expected a spoken sample for every language",
                "en / sample.missing: expected a spoken sample for every language",
                "en / sample.other: expected a spoken sample for every language",
                "en / voice.a: missing text", "it / Localizable: missing table",
            ])
    }
}
