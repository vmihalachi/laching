using System.Runtime.InteropServices;
using Laching.Windows.Shell;

namespace Laching.Windows.System;

/// <summary>
/// Whether the session is locked (Win+L, the lock screen after a timeout), from <c>WTSRegisterSessionNotification</c>
/// on a message-only window and from the input desktop: <c>OpenInputDesktop</c> fails while the session is locked
/// (the input desktop is Winlogon then), so <see cref="IsLocked"/> asks it whenever it can and falls back to the
/// notified state when it can't tell. The notifications alone start as unlocked and one can be missed, so the probe
/// keeps the state honest. Create it on the UI thread: <see cref="Changed"/> is raised there with the new state.
/// </summary>
public sealed class SessionLockWatcher : IDisposable
{
    private readonly MessageWindow window;
    private readonly bool registered;

    /// <param name="windowClassName">The hidden window's class name, unique within the process.</param>
    public SessionLockWatcher(string windowClassName = "Laching.SessionLock")
    {
        window = new MessageWindow(windowClassName, messageOnly: true, OnMessage);
        registered =
            window.Handle != 0
            && NativeMethods.WTSRegisterSessionNotification(window.Handle, NativeMethods.NOTIFY_FOR_THIS_SESSION);
    }

    /// <summary>The session was locked (true) or unlocked (false), as the notifications reported it.</summary>
    public event Action<bool>? Changed;

    /// <summary>The state the session notifications last reported; <see cref="IsLocked"/> prefers the probe when it can tell.</summary>
    public bool NotifiedLocked { get; private set; }

    /// <summary>Whether the session is locked right now: the input desktop's answer when it can tell, the notified state otherwise.</summary>
    public bool IsLocked => Locked(NotifiedLocked, ProbeSessionLocked());

    public void Dispose()
    {
        if (registered)
            NativeMethods.WTSUnRegisterSessionNotification(window.Handle);
        window.Dispose();
    }

    /// <summary>The state to report: the probe's answer when it has one, the notified state otherwise.</summary>
    internal static bool Locked(bool notified, bool? session) => session ?? notified;

    /// <summary>
    /// What the input desktop says right now, or null when it can't tell. Locked when <c>OpenInputDesktop</c>
    /// fails with access denied (the input desktop is Winlogon: the session is locked or at sign-in), unlocked
    /// when it opens the default desktop. Any other failure says nothing, so the notified state stays the answer.
    /// </summary>
    private static bool? ProbeSessionLocked()
    {
        nint desktop = NativeMethods.OpenInputDesktop(null, false, NativeMethods.DESKTOP_READ);
        if (desktop == 0)
            return Marshal.GetLastWin32Error() == NativeMethods.ERROR_ACCESS_DENIED ? true : null;
        NativeMethods.CloseDesktop(desktop);
        return false;
    }

    private nint? OnMessage(uint message, nint wParam, nint lParam)
    {
        if (message != NativeMethods.WM_WTSSESSION_CHANGE)
            return null;
        if (wParam == NativeMethods.WTS_SESSION_LOCK)
            Set(true);
        else if (wParam == NativeMethods.WTS_SESSION_UNLOCK)
            Set(false);
        return 0;
    }

    private void Set(bool locked)
    {
        if (NotifiedLocked == locked)
            return;
        NotifiedLocked = locked;
        Changed?.Invoke(locked);
    }
}
