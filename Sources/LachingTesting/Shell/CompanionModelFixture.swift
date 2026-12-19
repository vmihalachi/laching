#if os(macOS)
    import Foundation
    import LachingCompanionUI
    import LachingCore
    import LachingStore

    /// Deterministic dependencies for one companion model. Supply the catalog and build the app's settings
    /// on `store`. Each fixture owns its clock, purchase cache and delivery fakes. Nothing reaches disk,
    /// the device or StoreKit. Pass a fake output for tests that distinguish mute from unknown audio.
    @MainActor
    public final class CompanionModelFixture {
        public let store = InMemorySettingsStore()
        public let clock: MockClock
        public let calendar = ConformanceSupport.utc
        public let seed: UInt64 = 42
        public let idle = MockIdle()
        public let busy = MockBusy()
        public let speaker = FakeSpeaker()
        public let chime = FakeChime()
        public let notifier = FakeNotifier()
        public let signals: SignalHub
        public let backend: MockStoreBackend
        public let purchases: PurchaseStore

        public init(catalog: ProductCatalog, start: Date = ConformanceSupport.monday(10), audio: FakeAudio? = nil) {
            clock = MockClock(start)
            signals = SignalHub(idle: idle, busy: busy, audio: audio, screenLock: nil, power: nil, appearance: nil)
            backend = MockStoreBackend(catalog: catalog)
            purchases = PurchaseStore(catalog: catalog, backend: backend, settings: InMemorySettingsStore())
        }
    }
#endif
