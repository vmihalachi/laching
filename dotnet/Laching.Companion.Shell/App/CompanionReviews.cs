using System.ComponentModel;
using Laching.Companion.Settings;
using Laching.Core.Scheduling;
using Laching.Core.Settings;
using Laching.Core.Store;

namespace Laching.Companion.Shell.App;

/// <summary>
/// A companion's optional review invitation. Counts local days on Home after onboarding using the model's clock and
/// current zone. The app supplies the command and its words. Only an explicit choice ever opens the store.
/// </summary>
public sealed class CompanionReviews : INotifyPropertyChanged
{
    private readonly CompanionSettings settings;
    private readonly IClock clock;
    private readonly Func<TimeZoneInfo> timeZone;
    private bool countsVisits;
    private Action? open;

    internal CompanionReviews(CompanionSettings settings, IClock clock, Func<TimeZoneInfo> timeZone)
    {
        this.settings = settings;
        this.clock = clock;
        this.timeZone = timeZone;
        Lifecycle = new ReviewLifecycle(settings.Store);
    }

    public event PropertyChangedEventHandler? PropertyChanged;
    public ReviewLifecycle Lifecycle { get; }
    public bool IsDue => Lifecycle.IsDue;
    internal string? Title { get; private set; }

    /// <summary>Install the command before launch. By default in-memory sample sessions never count.</summary>
    public void Configure(string title, Action open, bool? countsVisits = null)
    {
        Title = title;
        this.open = open;
        this.countsVisits = countsVisits ?? (settings.Store is not InMemorySettingsStore);
    }

    /// <summary>Call on each appearance of Home. The next visit uses the current time zone.</summary>
    public void HomeOpened()
    {
        if (!countsVisits || !settings.HasCompletedOnboarding) return;
        Lifecycle.CountDay(clock.Now, timeZone());
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(IsDue)));
    }

    public void Dismiss()
    {
        Lifecycle.Stop();
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(IsDue)));
    }

    /// <summary>Stop before opening the store, even when the command fails.</summary>
    public void LeaveReview()
    {
        if (open is null) return;
        Dismiss();
        open();
    }
}
