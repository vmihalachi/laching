#if os(macOS)
    import CoreGraphics
    import Foundation

    /// Whether the screen is locked, from the distributed notifications `com.apple.screenIsLocked` and
    /// `com.apple.screenIsUnlocked` and from the window server's session dictionary
    /// (`CGSessionCopyCurrentDictionary`). The notifications alone are not enough: their names are undocumented,
    /// an app suspended across a sleep can miss the lock that happened while it slept, and they start as `false`
    /// (there is no way to ask them). The session dictionary knows the state right now, so `isLocked` reads it
    /// whenever it can and falls back to the notified state only where the dictionary can't be read (outside a
    /// Quartz GUI session: no window server, no screen to lock). The callback runs on the main actor. Reads
    /// notifications and session state only: never locks, unlocks or prompts.
    @MainActor
    public final class ScreenLockWatcher {
        /// The state the distributed notifications last reported. A sleep can cost a notification, so
        /// `isLocked` prefers the session dictionary when it can be read.
        public private(set) var notifiedLocked = false

        /// Whether the screen is locked right now: the session dictionary's answer when it can be read, the
        /// notified state otherwise.
        public var isLocked: Bool { Self.locked(notified: notifiedLocked, session: Self.sessionSaysLocked()) }

        /// Called on the main actor after a lock or unlock notification changed the notified state.
        public var onChange: ((Bool) -> Void)?
        /// Set once in `init`, read once in `deinit` (which has exclusive access).
        nonisolated(unsafe) private var observers: [NSObjectProtocol] = []

        public init() {
            let center = DistributedNotificationCenter.default()
            observers = [
                center.addObserver(forName: Self.lockedName, object: nil, queue: .main) { [weak self] _ in
                    MainActor.assumeIsolated { self?.update(locked: true) }
                },
                center.addObserver(forName: Self.unlockedName, object: nil, queue: .main) { [weak self] _ in
                    MainActor.assumeIsolated { self?.update(locked: false) }
                },
            ]
        }

        deinit {
            let center = DistributedNotificationCenter.default()
            for observer in observers { center.removeObserver(observer) }
        }

        public nonisolated static let lockedName = Notification.Name("com.apple.screenIsLocked")
        public nonisolated static let unlockedName = Notification.Name("com.apple.screenIsUnlocked")

        /// What the window server's session dictionary says about the lock right now, or nil when it can't be
        /// read (outside a Quartz GUI session).
        public nonisolated static func sessionSaysLocked() -> Bool? {
            (CGSessionCopyCurrentDictionary() as? [String: Any]).map { sessionSaysLocked($0) }
        }

        /// The session dictionary's answer, pure so a test can pin it. Locked when the dictionary says the
        /// screen is locked (`CGSSessionScreenIsLocked`, present and true while the screen is locked, absent
        /// when it isn't), when the session is off the console (`kCGSSessionOnConsoleKey` false: another
        /// session or the login window owns the screen) or when the login isn't done (`kCGSessionLoginDoneKey`
        /// false: the password hasn't been entered). A key that is absent says nothing; anything else reads as
        /// unlocked.
        public nonisolated static func sessionSaysLocked(_ dictionary: [String: Any]) -> Bool {
            func flag(_ key: String) -> Bool? { dictionary[key] as? Bool }
            if flag("CGSSessionScreenIsLocked") == true { return true }
            if flag("kCGSSessionOnConsoleKey") == false { return true }
            if flag("kCGSessionLoginDoneKey") == false { return true }
            return false
        }

        /// The state to report: the session dictionary's answer when there is one, the notified state otherwise.
        public nonisolated static func locked(notified: Bool, session: Bool?) -> Bool {
            session ?? notified
        }

        private func update(locked: Bool) {
            guard locked != notifiedLocked else { return }
            notifiedLocked = locked
            onChange?(locked)
        }
    }
#endif
