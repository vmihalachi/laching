#if os(macOS)
    import LachingSystem
    import XCTest

    /// The session dictionary's reading and its merge with the notified state, pinned over dictionaries a test
    /// writes; the live dictionary depends on the machine's session, so the smoke tests only call it.
    final class ScreenLockWatcherTests: XCTestCase {
        func testAnUnlockedSessionReadsUnlocked() {
            // The shape a logged-in session on the console reports with the screen unlocked.
            let dictionary: [String: Any] = [
                "kCGSSessionOnConsoleKey": true, "kCGSessionLoginDoneKey": true,
                "kCGSSessionUserIDKey": 501, "kCGSSessionUserNameKey": "user",
                "CGSSessionUniqueSessionUUID": "D57719F6-503A-4B40-8373-673CE4D30BFA",
            ]
            XCTAssertFalse(ScreenLockWatcher.sessionSaysLocked(dictionary))
        }

        func testTheScreenLockKeyReadsLocked() {
            XCTAssertTrue(ScreenLockWatcher.sessionSaysLocked(["CGSSessionScreenIsLocked": true]))
            XCTAssertFalse(ScreenLockWatcher.sessionSaysLocked(["CGSSessionScreenIsLocked": false]))
        }

        func testOffTheConsoleReadsLocked() {
            XCTAssertTrue(ScreenLockWatcher.sessionSaysLocked(["kCGSSessionOnConsoleKey": false]))
            XCTAssertFalse(ScreenLockWatcher.sessionSaysLocked(["kCGSSessionOnConsoleKey": true]))
        }

        func testALoginNotDoneReadsLocked() {
            XCTAssertTrue(ScreenLockWatcher.sessionSaysLocked(["kCGSessionLoginDoneKey": false]))
            XCTAssertFalse(ScreenLockWatcher.sessionSaysLocked(["kCGSessionLoginDoneKey": true]))
        }

        func testAbsentKeysSayNothing() {
            XCTAssertFalse(ScreenLockWatcher.sessionSaysLocked([:]))
            XCTAssertFalse(ScreenLockWatcher.sessionSaysLocked(["kCGSSessionUserIDKey": 501]))
        }

        func testTheSessionDictionaryWinsOverTheNotifiedState() {
            XCTAssertTrue(ScreenLockWatcher.locked(notified: false, session: true))
            XCTAssertFalse(ScreenLockWatcher.locked(notified: true, session: false))
        }

        func testTheNotifiedStateIsTheFallback() {
            XCTAssertTrue(ScreenLockWatcher.locked(notified: true, session: nil))
            XCTAssertFalse(ScreenLockWatcher.locked(notified: false, session: nil))
        }
    }
#endif
