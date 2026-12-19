using Laching.Companion.Shell.App;
using Laching.Companion.Shell.Signals;
using Laching.Companion.Shell.Speech;
using Laching.Core.Settings;
using Laching.Core.Store;
using Laching.Testing.Conformance;

namespace Laching.Testing;

/// <summary>
/// Deterministic dependencies for one companion model. Supply the catalog and build the app's settings on
/// <see cref="Store"/>. Each fixture has a private clock, purchase cache, host and delivery fakes. Nothing
/// reaches disk, the device or a real store. Pass a fake output to distinguish mute from unknown audio.
/// </summary>
public sealed class CompanionModelFixture<TWindow>
    where TWindow : notnull
{
    public InMemorySettingsStore Store { get; } = new();
    public MockClock Clock { get; }
    public TimeZoneInfo TimeZone => TimeZoneInfo.Utc;
    public ulong Seed => 42;
    public MockIdle Idle { get; } = new();
    public MockBusy Busy { get; } = new();
    public FakeSpeaker Speaker { get; } = new();
    public FakeChime Chime { get; } = new();
    public FakeNotifier Notifier { get; } = new();
    public ManualTimers Timers { get; } = new();
    public FakeHost<TWindow> Host { get; }
    public SignalHub Signals { get; }
    public MockStoreBackend Backend { get; }
    public PurchaseStore Purchases { get; }

    /// <summary>The fake services with the app's own voice library and an optional device time zone.</summary>
    public CompanionModelSources Sources(VoiceLibrary voices, TimeZoneInfo? timeZone = null) =>
        new(Clock, timeZone ?? TimeZone, Speaker, Chime, Notifier, Signals, Purchases, voices, Seed);

    public CompanionModelFixture(ProductCatalog catalog, DateTimeOffset? start = null, FakeAudio? audio = null)
    {
        Clock = new MockClock(start ?? ConformanceSupport.Monday(10));
        Host = new FakeHost<TWindow>(Timers);
        Signals = new SignalHub(Idle, Busy, audio, null, null, null, Timers);
        Backend = new MockStoreBackend(catalog);
        Purchases = new PurchaseStore(catalog, Backend, new InMemorySettingsStore());
    }
}
