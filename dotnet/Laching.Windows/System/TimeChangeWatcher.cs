using System.Diagnostics;
using Laching.Windows.Shell;

namespace Laching.Windows.System;

/// <summary>
/// The system's clock or time zone changed, from the <c>WM_TIMECHANGE</c> Windows broadcasts to every top-level window
/// (the message <c>Microsoft.Win32.SystemEvents.TimeChanged</c> reads, without that class's thread of its own or its
/// <c>SynchronizationContext.Send</c>, which a WinUI thread's context refuses). It listens on a hidden top-level window:
/// a message-only one gets no broadcasts. Create it on the UI thread, which pumps its messages: <see cref="Changed"/>
/// is raised there, from inside the window's procedure, so a handler with real work should queue it. The handler
/// reads the new zone with <c>TimeZoneInfo.ClearCachedData()</c> first: <c>TimeZoneInfo.Local</c> is cached for the
/// life of the process. Never throws: when Windows refuses the window, <see cref="IsWatching"/> is false and nothing
/// is raised.
/// </summary>
public sealed class TimeChangeWatcher : IDisposable
{
    private readonly MessageWindow window;

    /// <param name="windowClassName">The hidden window's class name, unique to this kind of window within the process.</param>
    public TimeChangeWatcher(string windowClassName = "Laching.TimeChange")
    {
        window = new MessageWindow(windowClassName, messageOnly: false, OnMessage);
        if (window.Handle == 0)
            Debug.WriteLine("Laching: no window for WM_TIMECHANGE, so time zone changes go unnoticed");
    }

    /// <summary>The system's clock or time zone changed.</summary>
    public event Action? Changed;

    /// <summary>The window exists, so changes are reported.</summary>
    public bool IsWatching => window.Handle != 0;

    /// <summary>The hidden window's handle, for the tests to send it a message; 0 once disposed.</summary>
    internal nint Handle => window.Handle;

    public void Dispose() => window.Dispose();

    private nint? OnMessage(uint message, nint wParam, nint lParam)
    {
        if (message != NativeMethods.WM_TIMECHANGE)
            return null;
        Changed?.Invoke();
        return 0;
    }
}
