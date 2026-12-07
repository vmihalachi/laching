using Laching.Companion.Settings;
using Laching.Companion.Shell.App;
using Laching.Companion.Shell.Signals;
using Laching.Core.Settings;
using Laching.Core.Store;

namespace Laching.Companion.Shell.Tests.App;

/// <summary>
/// The tests that move the process's own time zone (the <c>TZ</c> variable) run alone: every other test reading
/// <see cref="TimeZoneInfo.Local"/> would see the zone they set.
/// </summary>
[CollectionDefinition(Name, DisableParallelization = true)]
public sealed class SystemTimeZoneCollection
{
    public const string Name = "System time zone";
}

/// <summary>
/// A fact that needs <c>TZ</c> to move <see cref="TimeZoneInfo.Local"/>: it does on macOS and Linux, while Windows reads
/// the zone from the registry and ignores the variable, so the fact is skipped there.
/// </summary>
public sealed class TzFactAttribute : FactAttribute
{
    public TzFactAttribute()
    {
        if (OperatingSystem.IsWindows())
            Skip = "TZ does not move TimeZoneInfo.Local on Windows";
    }
}

/// <summary>The model follows the system's zone as the process reads it, not only zones handed to it.</summary>
[Collection(SystemTimeZoneCollection.Name)]
public sealed class CompanionAppModelSystemZoneTests : IDisposable
{
    private const string Rome = "Europe/Rome";
    private const string Tokyo = "Asia/Tokyo";

    private static readonly ProductCatalog Catalog = new([FixtureModel.Supporter], ["fixture.tip"]);

    private readonly string? savedTz = Environment.GetEnvironmentVariable("TZ");
    private readonly MockClock clock = new(new DateTimeOffset(2026, 9, 28, 10, 0, 0, TimeSpan.Zero));
    private readonly ManualTimers timers;
    private readonly FakeHost<FixtureWindow> host;

    public CompanionAppModelSystemZoneTests()
    {
        timers = new ManualTimers(clock);
        host = new FakeHost<FixtureWindow>(timers);
        // Prime the process's cached zone with Rome, as a running app would have it.
        MoveSystemZone(Rome);
        TimeZoneInfo.ClearCachedData();
        Assert.Equal(Rome, TimeZoneInfo.Local.Id);
    }

    public void Dispose()
    {
        Environment.SetEnvironmentVariable("TZ", savedTz);
        TimeZoneInfo.ClearCachedData();
    }

    /// <summary>The system moves to <paramref name="zone"/>; the cached <see cref="TimeZoneInfo.Local"/> is left alone.</summary>
    private static void MoveSystemZone(string zone) => Environment.SetEnvironmentVariable("TZ", zone);

    private FixtureModel MakeModel(TimeZoneInfo? timeZone = null)
    {
        var idle = new MockIdle();
        var busy = new MockBusy();
        var settings = new CompanionSettings(new InMemorySettingsStore(), Fixture.Defaults) { HasCompletedOnboarding = true };
        var signals = new SignalHub(idle, busy, null, null, null, null, timers);
        var purchases = new PurchaseStore(Catalog, new MockStoreBackend(Catalog), new InMemorySettingsStore());
        var model = new FixtureModel(
            settings, Fixture.Bank, host, clock, idle, busy, new FakeSpeaker(), new FakeChime(), new FakeNotifier(), signals, purchases, timeZone);
        model.Launch(showHome: false);
        return model;
    }

    [TzFact]
    public void AHostsNoticeReadsTheSystemsZoneAfresh()
    {
        var model = MakeModel();
        MoveSystemZone(Tokyo);
        host.TimeChanged();
        // The cached Local still says Rome: only a fresh read finds Tokyo.
        Assert.Equal(Tokyo, model.TimeZone.Id);
        Assert.Equal(Tokyo, model.Coordinator.TimeZone.Id);
        Assert.Equal(Tokyo, model.Coordinator.Scheduler.TimeZone.Id);
    }

    [TzFact]
    public void TheTickFollowsAZoneChangeTheHostNeverReported()
    {
        var model = MakeModel(TimeZoneInfo.Local);
        Assert.Equal(Rome, model.TimeZone.Id);
        var changed = new List<string?>();
        model.PropertyChanged += (_, e) => changed.Add(e.PropertyName);
        MoveSystemZone(Tokyo);
        timers.Advance(40); // two ticks, under a minute since the model was made: the zone is not read yet
        Assert.Equal(Rome, model.TimeZone.Id);
        timers.Advance(20); // the tick a minute in reads it
        Assert.Equal(Tokyo, model.TimeZone.Id);
        Assert.Equal(Tokyo, model.Coordinator.TimeZone.Id);
        Assert.Equal(Tokyo, model.Coordinator.Scheduler.TimeZone.Id);
        Assert.Contains(nameof(model.TimeZone), changed);

        // It keeps following.
        changed.Clear();
        MoveSystemZone(Rome);
        timers.Advance(60);
        Assert.Equal(Rome, model.TimeZone.Id);
        Assert.Contains(nameof(model.TimeZone), changed);
    }

    [TzFact]
    public void TheTickLeavesAZoneThatIsNotTheSystemsAlone()
    {
        // Made in UTC while the system is in Rome: the app chose that zone, so the tick keeps it.
        var model = MakeModel();
        MoveSystemZone(Tokyo);
        timers.Advance(120);
        Assert.Same(TimeZoneInfo.Utc, model.TimeZone);
    }

    [TzFact]
    public void TheTickLeavesAZoneTheAppMovedTheModelToAlone()
    {
        var model = MakeModel(TimeZoneInfo.Local);
        var utc = TimeZoneInfo.Utc;
        model.TimeZoneChanged(utc);
        MoveSystemZone(Tokyo);
        timers.Advance(120);
        Assert.Same(utc, model.TimeZone);
    }
}
