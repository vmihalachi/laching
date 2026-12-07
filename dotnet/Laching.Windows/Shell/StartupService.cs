using Microsoft.Windows.AppLifecycle;
using Windows.ApplicationModel;

namespace Laching.Windows.Shell;

/// <summary>
/// "Open at login", through the package manifest's <c>StartupTask</c> extension. Needs package identity. The user
/// (Task Manager, Settings › Apps › Startup) or a policy can block the task, and then only they can turn it back on.
/// A policy can also hold it on, and then the app can't turn it off.
/// </summary>
public sealed class StartupService
{
    private readonly string taskId;

    /// <param name="taskId">The <c>TaskId</c> of the <c>uap5:StartupTask</c> in <c>Package.appxmanifest</c>.</param>
    public StartupService(string taskId)
    {
        this.taskId = taskId;
    }

    public async Task<bool> IsEnabledAsync()
    {
        var task = await StartupTask.GetAsync(taskId);
        return task.State is StartupTaskState.Enabled or StartupTaskState.EnabledByPolicy;
    }

    /// <summary>Returns whether it ended up enabled, which Windows may refuse without any prompt of its own.</summary>
    public async Task<bool> SetEnabledAsync(bool enabled)
    {
        var task = await StartupTask.GetAsync(taskId);
        if (!enabled)
        {
            // Read once, before acting: the task is disabled only when the app's own switch turned it on.
            var before = task.State;
            if (before == StartupTaskState.Enabled)
                task.Disable();
            return StaysOnAfterTurnOff(before);
        }
        var state = await task.RequestEnableAsync();
        return state is StartupTaskState.Enabled or StartupTaskState.EnabledByPolicy;
    }

    /// <summary>
    /// Whether the task is still on after a turn-off that found it in <paramref name="before"/>: only when a policy
    /// holds it on, which <c>Disable</c> can't undo, so the switch goes back to on instead of showing off.
    /// </summary>
    internal static bool StaysOnAfterTurnOff(StartupTaskState before) => before == StartupTaskState.EnabledByPolicy;

    /// <summary>Whether this launch came from the startup task ("was I opened at login?"), so the app can stay quiet.</summary>
    public static bool IsStartupActivation(AppActivationArguments activation) =>
        activation.Kind == ExtendedActivationKind.StartupTask;
}
