using Laching.Windows.Shell;
using Laching.Windows.System;

namespace Laching.Windows.Tests.System;

/// <summary>The watcher's window, sent the message Windows broadcasts when the clock or the time zone changes.</summary>
public sealed class TimeChangeWatcherTests
{
    [Fact]
    public void ATimeChangeIsReportedAndOtherMessagesAreNot()
    {
        using var watcher = new TimeChangeWatcher("Laching.Tests.TimeChange");
        Assert.True(watcher.IsWatching);
        var changes = 0;
        watcher.Changed += () => changes++;

        // Sent from the creating thread, so the window procedure runs inside the call: no message loop needed.
        Assert.Equal(0, NativeMethods.SendMessageW(watcher.Handle, NativeMethods.WM_TIMECHANGE, 0, 0));
        Assert.Equal(1, changes);
        NativeMethods.SendMessageW(watcher.Handle, NativeMethods.WM_APP, 0, 0);
        Assert.Equal(1, changes);
    }

    [Fact]
    public void ADisposedWatcherLetsGoOfItsWindow()
    {
        var watcher = new TimeChangeWatcher("Laching.Tests.TimeChange");
        var handle = watcher.Handle;
        Assert.NotEqual(0, handle);
        watcher.Dispose();
        Assert.False(watcher.IsWatching);
        Assert.Equal(0, watcher.Handle);
    }
}
