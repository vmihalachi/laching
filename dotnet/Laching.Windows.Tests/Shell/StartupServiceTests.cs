using Laching.Windows.Shell;
using Windows.ApplicationModel;

namespace Laching.Windows.Tests.Shell;

/// <summary>
/// What turning the startup task off reports. The task itself needs package identity (and a policy, for the case
/// that matters), so only the decision is tested.
/// </summary>
public sealed class StartupServiceTests
{
    [Theory]
    [InlineData(StartupTaskState.Disabled, false)]
    [InlineData(StartupTaskState.DisabledByUser, false)]
    [InlineData(StartupTaskState.DisabledByPolicy, false)]
    [InlineData(StartupTaskState.Enabled, false)] // the service disables it
    [InlineData(StartupTaskState.EnabledByPolicy, true)] // only the policy's owner can
    public void OnlyAPolicyKeepsTheTaskOnAfterTurningItOff(StartupTaskState before, bool staysOn) =>
        Assert.Equal(staysOn, StartupService.StaysOnAfterTurnOff(before));
}
