#if os(macOS)
    import Foundation
    import LachingCompanionUI
    import LachingShell
    import LachingSystem

    /// A voice that records what it says and finishes when the test says so.
    @MainActor
    public final class FakeSpeaker: Speaking {
        public init() {}

        public private(set) var spoken: [String] = []
        public private(set) var clips: [URL?] = []
        public private(set) var stops = 0
        public var isSpeaking = false
        public var onFinished: (() -> Void)?
        /// What the playing clip reports as its time; the test sets it.
        public var clipTime: TimeInterval?

        public func speak(_ text: String, clip: URL?, voiceIdentifier: String?, rate: Double, volume: Double) {
            spoken.append(text)
            clips.append(clip)
            isSpeaking = true
        }

        public func stop() {
            stops += 1
            finish()
        }

        /// The part ended.
        public func finish() {
            guard isSpeaking else { return }
            isSpeaking = false
            onFinished?()
        }
    }

    /// Counts the sounds played; each finishes at once.
    @MainActor
    public final class FakeChime: ChimePlaying {
        public init() {}

        public private(set) var played: [String] = []

        public func play(_ sound: String, volume: Double, completion: (() -> Void)?) {
            played.append(sound)
            completion?()
        }

        public func stop() {}
    }

    /// Counts permission requests and posted lines; grants by default.
    @MainActor
    public final class FakeNotifier: CompanionNotifying {
        public init() {}

        public var onAction: ((String) -> Void)?
        public private(set) var requests = 0
        public private(set) var posted: [String] = []
        public var granted = true

        public func configure() {}

        public func requestAuthorization(completion: @escaping @MainActor (Bool) -> Void) {
            requests += 1
            completion(granted)
        }

        public func refreshAuthorization(completion: @escaping @MainActor (NotificationPermission) -> Void) {
            completion(granted ? .authorized : .notDetermined)
        }

        public func post(line: String) {
            posted.append(line)
        }
    }

    /// An adjustable built-in speaker output. Never reads the device's volume or route.
    public final class FakeAudio: AudioOutputStateProvider {
        public var muted = false

        public init() {}
        public func isOutputMuted() -> Bool? { muted }
        public func outputRoute() -> OutputRouteKind { .builtInSpeakers }
    }
#endif
