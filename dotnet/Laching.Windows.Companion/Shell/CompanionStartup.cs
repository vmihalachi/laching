using Laching.Companion.Shell.App;
using Laching.Companion.Shell.Signals;
using Laching.Companion.Shell.Speech;
using Laching.Core.Scheduling;
using Laching.Core.Settings;
using Laching.Core.Store;
using Laching.Windows.Companion.Screenshots;
using Laching.Windows.Companion.Signals;
using Laching.Windows.Companion.Speech;
using Laching.Windows.Companion.Views;
using Laching.Windows.Shell.Localization;
using Laching.Windows.System;
using Microsoft.UI.Dispatching;
using WinRT.Interop;

namespace Laching.Windows.Companion.Shell;

/// <summary>
/// Prepares a companion after WinUI starts. Supply the supported languages in fallback order and a factory
/// for the app's look. Every run chooses its language before making resources, a host or a model. Only the
/// normal launch calls <see cref="Live{TWindow}"/>. No instance registration, store calls or prompts here.
/// </summary>
public sealed class CompanionStartup
{
    private readonly Action useLanguage;
    private readonly Action applyLook;
    private readonly Func<bool> isCapture;

    public CompanionStartup(IReadOnlyList<string> languages, Func<CompanionLook> makeLook)
        : this(
            () => Loc.UseLanguage(ScreenshotCapture.Language ?? Loc.Choose(languages)),
            () => CompanionLook.Current = makeLook(),
            () => ScreenshotCapture.IsEnabled)
    {
    }

    internal CompanionStartup(Action useLanguage, Action applyLook, Func<bool> isCapture)
    {
        this.useLanguage = useLanguage;
        this.applyLook = applyLook;
        this.isCapture = isCapture;
    }

    /// <summary>Use inside MakeCompanion. The app creates its live host and model after the localized look.</summary>
    public T Make<T>(Func<T> make)
    {
        Prepare();
        return make();
    }

    /// <summary>Use inside RunScreenshots. Each requested language needs a new sample host and model.</summary>
    public bool RunScreenshots(Action run)
    {
        if (!isCapture())
            return false;
        Prepare();
        run();
        return true;
    }

    private void Prepare()
    {
        useLanguage();
        applyLook();
    }

    /// <summary>Permission-free system sources for the UI thread, with the app's own session watcher class name.</summary>
    public static SignalHub SystemSignals(ITimers timers, string sessionLockName) =>
        new(
            new SystemIdleTimeProvider(),
            new SystemBusyStateProvider(),
            new SystemAudioOutput(),
            new SystemScreenLock(sessionLockName),
            new SystemPowerSource(),
            new SystemAppearance(),
            timers);

    /// <summary>
    /// Create the real services on the UI thread. The app retains its settings store, notification actions,
    /// signal policy, product catalog, ownership key and choice of voices. Resolve the dialog owner only when
    /// the store needs it, since the Support window may be closed and reopened between purchases.
    /// </summary>
    public static CompanionModelSources Live<TWindow>(
        WindowsCompanionHost<TWindow> host,
        ISettingsStore store,
        Func<CompanionNotifier> makeNotifier,
        Func<ITimers, SignalHub> makeSignals,
        ProductCatalog catalog,
        Func<DispatcherQueue, Func<nint>, IStoreBackend> makeBackend,
        TWindow owner,
        string cacheKey,
        VoiceLibrary voices)
        where TWindow : notnull
    {
        var notifier = makeNotifier();
        host.OnQuit = notifier.Dispose;
        var signals = makeSignals(host.Timers);
        var backend = makeBackend(
            DispatcherQueue.GetForCurrentThread(),
            () => host.Windows.Find(owner) is { } window ? WindowNative.GetWindowHandle(window) : 0);
        return new CompanionModelSources(
            new SystemClock(), TimeZoneInfo.Local, new Speaker(Loc.Language), new ChimePlayer(), notifier, signals,
            new PurchaseStore(catalog, backend, store, cacheKey: cacheKey), voices);
    }
}
