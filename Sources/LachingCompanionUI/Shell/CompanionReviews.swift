#if os(macOS)
    import Foundation
    import LachingCompanion
    import LachingCore
    import LachingStore

    /// A companion's optional review invitation. It counts distinct local days on Home after onboarding.
    /// The app supplies the menu title and the action. Only a person's explicit choice ever opens the store.
    @MainActor
    public final class CompanionReviews {
        public let lifecycle: ReviewLifecycle
        private let settings: CompanionSettings
        private let clock: any Clock
        private let calendar: () -> Calendar
        private var countsVisits = false
        private var open: (() -> Void)?
        private(set) var title: String?

        init(settings: CompanionSettings, clock: any Clock, calendar: @escaping () -> Calendar) {
            self.settings = settings
            self.clock = clock
            self.calendar = calendar
            lifecycle = ReviewLifecycle(store: settings.store)
        }

        /// Install the app's review command before launch. The default counts only persistent app sessions,
        /// excluding previews and tests. An app with a different settings backend can supply its own policy.
        public func configure(title: String, countsVisits: Bool? = nil, open: @escaping @MainActor () -> Void) {
            self.title = title
            self.open = open
            let environment = ProcessInfo.processInfo.environment
            self.countsVisits =
                countsVisits
                ?? (settings.store is UserDefaultsSettingsStore && environment["XCODE_RUNNING_FOR_PREVIEWS"] != "1"
                    && environment["XCTestConfigurationFilePath"] == nil)
        }

        /// Call on each appearance of Home. A time-zone change takes effect on the next visit.
        public func homeOpened() {
            guard countsVisits, settings.hasCompletedOnboarding else { return }
            lifecycle.countDay(clock.now, calendar: calendar())
        }

        /// Dismiss the invitation permanently, even if the app's command cannot open the store.
        public func leaveReview() {
            guard let open else { return }
            lifecycle.stop()
            open()
        }
    }
#endif
