using Laching.Windows.System;

namespace Laching.Windows.Tests.System;

/// <summary>The merge of the notified state and the input-desktop probe, pinned without a real lock screen.</summary>
public sealed class SessionLockWatcherTests
{
    [Fact]
    public void TheProbeWinsOverTheNotifiedState()
    {
        Assert.True(SessionLockWatcher.Locked(notified: false, session: true));
        Assert.False(SessionLockWatcher.Locked(notified: true, session: false));
    }

    [Fact]
    public void TheNotifiedStateIsTheFallback()
    {
        Assert.True(SessionLockWatcher.Locked(notified: true, session: null));
        Assert.False(SessionLockWatcher.Locked(notified: false, session: null));
    }

    [Fact]
    public void TheWatcherConstructsAndAnswersWithoutALockScreen()
    {
        using var watcher = new SessionLockWatcher("Laching.Tests.SessionLock");
        Assert.False(watcher.NotifiedLocked);
        _ = watcher.IsLocked; // Whatever the session says: it answers without crashing.
    }
}
