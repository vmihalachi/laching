import Foundation
import LachingCompanion

/// Checks an app's translations against its own phrases, sample choices and recordings. Supply a lookup for each
/// language without fallback. Returns diagnostics for the test runner and never plays a clip or changes the locale.
public enum LocalizationChecks {
    /// Every picker shows all recorded voices, even one recorded only in another language. Only the phrases
    /// that fit the language need text. An onboarding sample must be unscoped and belong to the named flavor.
    public static func catalog(
        languages: [String], phrases: [Phrase], required: [String], samples: [(FlavorID, Phrase?)],
        voices: (String) -> [String], table: (String) -> ((String) -> String?)?
    ) -> [String] {
        guard !languages.isEmpty else { return ["* / languages: empty"] }
        let ids = Set(phrases.map(\.id))
        let names = Set(languages.flatMap(voices).map { "voice.\($0)" })
        var problems: Set<String> = []
        for language in languages {
            guard let lookup = table(language) else {
                problems.insert("\(language) / Localizable: missing table")
                continue
            }
            if names.isEmpty { problems.insert("\(language) / voice.*: no recordings") }
            let lines = phrases.filter { $0.fits(language: language) }.flatMap(\.catalogKeys)
            if lines.isEmpty { problems.insert("\(language) / phrase.*: no spoken lines") }
            for (flavor, sample) in samples {
                guard let sample, ids.contains(sample.id), sample.languages.isEmpty, sample.flavor == flavor, !sample.isTune else {
                    problems.insert("\(language) / sample.\(flavor.rawValue): expected a spoken sample for every language")
                    continue
                }
            }
            let identifiers = names.union(lines)
            for key in identifiers.union(required) {
                guard let text = lookup(key), !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                    !identifiers.contains(key) || text != key
                else {
                    problems.insert("\(language) / \(key): missing text")
                    continue
                }
                if !identifiers.contains(key), arguments(key) != arguments(text) {
                    problems.insert("\(language) / \(key): placeholders differ")
                }
            }
        }
        return problems.sorted()
    }

    /// Look up a single compiled localization. Xcode can omit English entries whose keys are their text.
    /// Voice and phrase identifiers still need real text in English, checked by `catalog`.
    public static func strings(in bundle: Bundle, language: String) -> ((String) -> String?)? {
        guard let directory = bundle.resourceURL?.appendingPathComponent("\(language).lproj"),
            let localized = Bundle(url: directory)
        else { return nil }
        return { key in
            let missing = "__missing__\(key)"
            let text = localized.localizedString(forKey: key, value: missing, table: nil)
            if text == missing { return language == "en" ? key : nil }
            return text
        }
    }

    // The catalog's positional forms can reorder the arguments. Keep their positions, types and multiplicity.
    private static func arguments(_ text: String) -> [String] {
        var next = 1
        var result: [String] = []
        for match in text.matches(of: /%%|%(?:([0-9]+)\$)?(lld|ld|d|@)/) {
            guard let type = match.2 else { continue }
            let position = match.1.map(String.init) ?? String(next)
            if match.1 == nil { next += 1 }
            result.append("\(position):\(type)")
        }
        return result.sorted()
    }
}
