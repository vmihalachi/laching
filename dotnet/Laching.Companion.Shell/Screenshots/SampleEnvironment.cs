using Laching.Companion.Settings;
using Laching.Companion.Shell.App;
using Laching.Companion.Shell.Signals;
using Laching.Companion.Shell.Speech;
using Laching.Core.Scheduling;
using Laching.Core.Settings;
using Laching.Core.Store;

namespace Laching.Companion.Shell.Screenshots;

/// <summary>
/// What a screenshot run's model is built on, so the user's real settings and the store are never touched (Swift's
/// <c>ScreenshotCapture.SampleEnvironment</c>): an in-memory settings store, a clock stopped at <see cref="Now"/> (a
/// Tuesday at 10:30 by default, inside the default active hours), an idle time of zero, never busy, a signal hub with no
/// system watchers, silent channels, a store with fixed prices (a <see cref="MockStoreBackend"/>) and a fixed
/// <see cref="Seed"/>. The capture itself is the platform's.
/// </summary>
public sealed class SampleEnvironment
{
    /// <summary>
    /// The seed every screenshot run's model is made with (<see cref="CompanionAppModel{TWindow, TSettings}"/>'s
    /// <c>seed</c>), the same on every side (Swift's <c>sampleSeed</c>): the scheduler's jitter and the picker draw the
    /// same, so the next line's time reads the same every run.
    /// </summary>
    public const ulong SampleSeed = 20_261_013;
    /// <param name="catalog">The app's products.</param>
    /// <param name="prices">Display prices by product id, as the store would show them ("1,99 €"); a product without one isn't listed.</param>
    /// <param name="timers">The UI thread's timers (the hub's busy watch never runs: nothing is ever busy).</param>
    /// <param name="now">The moment the run shows; <see cref="SampleNow"/> by default.</param>
    public SampleEnvironment(ProductCatalog catalog, IReadOnlyDictionary<string, string> prices, ITimers timers, DateTimeOffset? now = null)
    {
        Now = now ?? SampleNow(TimeZoneInfo.Local, DateTimeOffset.Now);
        Clock = new FixedClock(Now);
        Signals = new SignalHub(Idle, Busy, null, null, null, null, timers);
        Backend = new MockStoreBackend(catalog)
        {
            PriceOf = id => prices[id],
            MissingProducts = [.. catalog.All.Where(id => !prices.ContainsKey(id))],
            NextOutcome = PurchaseOutcome.Cancelled,
        };
    }

    public DateTimeOffset Now { get; }

    /// <summary>The model's seed: <see cref="SampleSeed"/>.</summary>
    public ulong Seed => SampleSeed;

    public InMemorySettingsStore Store { get; } = new();

    public FixedClock Clock { get; }

    public ConstantIdle Idle { get; } = new();

    public NeverBusy Busy { get; } = new();

    public SignalHub Signals { get; }

    public SilentSpeaker Speaker { get; } = new();

    public SilentChime Chime { get; } = new();

    public SilentNotifier Notifier { get; } = new();

    /// <summary>
    /// The sample store: the prices given, every purchase cancelled; set <see cref="MockStoreBackend.Owned"/> to shoot
    /// what a buyer sees.
    /// </summary>
    public MockStoreBackend Backend { get; }

    /// <summary>
    /// Makes the app's settings on the sample store, past onboarding. Optionally count distinct local days of sample
    /// use for a review invitation, including across clock changes. No real Home visit is recorded.
    /// </summary>
    public TSettings MakeSettings<TSettings>(Func<InMemorySettingsStore, TSettings> make, bool showReview = false, TimeZoneInfo? timeZone = null)
        where TSettings : CompanionSettings
    {
        if (showReview)
        {
            var review = new ReviewLifecycle(Store);
            var zone = timeZone ?? TimeZoneInfo.Local;
            var noon = TimeZoneInfo.ConvertTime(Now, zone).Date.AddHours(12);
            for (var offset = 0; offset < review.Days; offset++)
            {
                var day = noon.AddDays(-offset);
                review.CountDay(new DateTimeOffset(day, zone.GetUtcOffset(day)), zone);
            }
        }
        var settings = make(Store);
        settings.HasCompletedOnboarding = true;
        return settings;
    }

    /// <summary>A model's silent sample services, with the app's voices and optional existing screenshot seed.</summary>
    public CompanionModelSources Sources(VoiceLibrary voices, ulong? seed = null) =>
        new(Clock, TimeZoneInfo.Local, Speaker, Chime, Notifier, Signals, Purchases(), voices, seed ?? Seed);

    /// <summary>A store over <see cref="Backend"/> that keeps what it learns in a throwaway settings store.</summary>
    public PurchaseStore Purchases() => new(Backend.Catalog, Backend, new InMemorySettingsStore());

    /// <summary>
    /// The next <paramref name="weekday"/> at <paramref name="hour"/>:<paramref name="minute"/> in
    /// <paramref name="timeZone"/> after <paramref name="after"/> (Swift's <c>sampleNow</c>): screenshots show the same
    /// time of day whenever they're taken.
    /// </summary>
    public static DateTimeOffset SampleNow(
        TimeZoneInfo timeZone, DateTimeOffset after, int hour = 10, int minute = 30, DayOfWeek weekday = DayOfWeek.Tuesday)
    {
        var local = TimeZoneInfo.ConvertTime(after, timeZone);
        for (var days = 0; days <= 7; days++)
        {
            var day = local.Date.AddDays(days);
            if (day.DayOfWeek != weekday)
                continue;
            var wall = day.AddHours(hour).AddMinutes(minute);
            var moment = new DateTimeOffset(wall, timeZone.GetUtcOffset(wall));
            if (moment > after)
                return moment;
        }
        return after;
    }
}

/// <summary>A clock stopped at one moment.</summary>
public sealed class FixedClock(DateTimeOffset now) : IClock
{
    public DateTimeOffset Now { get; } = now;
}

/// <summary>The user is always at the keyboard.</summary>
public sealed class ConstantIdle(double seconds = 0) : IIdleTimeProvider
{
    public double SecondsSinceLastInput() => seconds;
}

/// <summary>A notification that never shows and is always allowed, for screenshot runs and previews.</summary>
public sealed class SilentNotifier : ICompanionNotifying
{
    public Action<string>? OnAction { get; set; }

    public void Configure() { }

    public void RequestAuthorization(Action<bool> completion) => completion(true);

    public void RefreshAuthorization(Action<NotificationPermission> completion) => completion(NotificationPermission.Authorized);

    public void Post(string line) { }
}
