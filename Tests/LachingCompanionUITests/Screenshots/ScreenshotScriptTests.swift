#if os(macOS)
    import AppKit
    import LachingCompanion
    import LachingCompanionUI
    import LachingCore
    import LachingShell
    import LachingStore
    import LachingTesting
    import SwiftUI
    import XCTest

    @MainActor
    final class ScreenshotScriptTests: XCTestCase {
        func testAScriptWritesEveryShotInBothAppearances() async throws {
            let directory = FileManager.default.temporaryDirectory.appendingPathComponent("laching-shots-\(UUID().uuidString)")
            setenv(ScreenshotCapture.directoryVariable, directory.path, 1)
            defer { unsetenv(ScreenshotCapture.directoryVariable) }
            ScreenshotCapture.prepareOutputDirectory()

            let sample = ScreenshotCapture.SampleEnvironment(prices: ["fixture.supporter": "1,99 €"])
            let settings = CompanionSettings(store: sample.store, defaults: .fixture)
            let model = FixtureModel(
                settings: settings, bank: .fixture,
                roles: WindowRoles(home: .home, onboarding: .onboarding, settings: .settings, support: .support),
                configuration: FixtureModel.configuration, clock: sample.clock, idle: sample.idle, busy: sample.busy,
                calendar: .current, speaker: sample.speaker, chime: sample.chime, notifier: sample.notifier, signals: sample.signals,
                purchases: sample.purchases(catalog: ProductCatalog(unlockables: ["fixture.supporter"]), prefix: "laching.tests"),
                voices: VoiceLibrary(folder: nil, language: "en", allowTesting: true), seed: sample.seed)
            var custom: [String] = []
            let script = ScreenshotScript(
                model: model, backend: sample.backend,
                root: { AnyView($0.companionWindowRoot(palette: .system, displayFont: { .system(size: $0) })) },
                paper: .white)
            await script.take([
                .fitting(name: "panel", AnyView(Text(verbatim: "Panel").padding())),
                .custom(name: "sheet") { url in custom.append(url.lastPathComponent) },
            ])

            let files = try FileManager.default.contentsOfDirectory(atPath: directory.path).sorted()
            XCTAssertEqual(files, ["panel-dark.png", "panel-light.png"])
            XCTAssertEqual(custom, ["sheet-light.png", "sheet-dark.png"])
            XCTAssertTrue(ScreenshotCapture.problems.isEmpty, "\(ScreenshotCapture.problems)")
            try? FileManager.default.removeItem(at: directory)
        }

        func testTheThemesAskedForAreShotInOrderAndBothWhenUnset() {
            XCTAssertEqual(ScreenshotCapture.themes(nil), ["light", "dark"])
            XCTAssertEqual(ScreenshotCapture.themes(""), ["light", "dark"])
            XCTAssertEqual(ScreenshotCapture.themes("dark"), ["dark"])
            XCTAssertEqual(ScreenshotCapture.themes("dark, light"), ["dark", "light"])
            XCTAssertEqual(ScreenshotCapture.themes("contrast"), ["light", "dark"])
            XCTAssertEqual(ScreenshotCapture.appearances.map(\.appearance), [.aqua, .darkAqua])
        }

        func testSettingsCountLocalDaysAndKeepReviewAndPurchasesInThisRun() async throws {
            var calendar = Calendar(identifier: .gregorian)
            calendar.timeZone = try XCTUnwrap(TimeZone(identifier: "America/New_York"))
            // Late on the long Sunday. Subtracting 24 hours would count Sunday twice.
            let now = try XCTUnwrap(calendar.date(from: DateComponents(year: 2026, month: 11, day: 1, hour: 23, minute: 30)))
            let sample = ScreenshotCapture.SampleEnvironment(prices: [:], now: now, seed: 7)
            let settings = sample.makeSettings(showReview: true, calendar: calendar) { CompanionSettings(store: $0, defaults: .fixture) }
            XCTAssertEqual(sample.seed, 7)
            XCTAssertTrue(settings.hasCompletedOnboarding)
            XCTAssertTrue(ReviewLifecycle(store: sample.store).isDue)
            let catalog = ProductCatalog(unlockables: ["fixture.supporter"])
            sample.backend.owned = ["fixture.supporter"]
            let purchases = sample.purchases(catalog: catalog)
            await purchases.refreshEntitlements()
            XCTAssertTrue(purchases.isOwned("fixture.supporter"))
            XCTAssertFalse(sample.purchases(catalog: catalog).isOwned("fixture.supporter"))
            let other = ScreenshotCapture.SampleEnvironment(prices: [:], now: now)
            let fresh = other.makeSettings { CompanionSettings(store: $0, defaults: .fixture) }
            XCTAssertTrue(fresh.hasCompletedOnboarding)
            XCTAssertFalse(ReviewLifecycle(store: other.store).isDue)
            XCTAssertTrue(other.backend.owned.isEmpty)
        }

        func testOnboardingNamesKeepTheOriginalPageNumber() {
            typealias Shot = ScreenshotScript<FixtureWindow, CompanionSettings>.Shot
            let size = CGSize(width: 320, height: 480)
            var seen: [Int] = []
            let shots = Shot.onboarding(1..<4, size: size) { page in
                seen.append(page)
                return AnyView(EmptyView())
            }
            XCTAssertEqual(seen, [1, 2, 3])
            let names: [String] = shots.compactMap {
                guard case .view(let name, _, let actual) = $0 else { return nil }
                XCTAssertEqual(actual, size)
                return name
            }
            XCTAssertEqual(names, ["onboarding-2", "onboarding-3", "onboarding-4"])
        }

        func testTheSeedIsTheSameEveryRunAndOnEverySide() {
            let first = ScreenshotCapture.SampleEnvironment(prices: [:])
            let second = ScreenshotCapture.SampleEnvironment(prices: [:])
            XCTAssertEqual(first.seed, second.seed)
            XCTAssertEqual(first.seed, 20_261_013)  // C#'s SampleEnvironment.SampleSeed
        }
    }
#endif
