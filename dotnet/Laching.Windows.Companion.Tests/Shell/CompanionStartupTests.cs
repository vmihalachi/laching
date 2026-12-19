using Laching.Windows.Companion.Shell;

namespace Laching.Windows.Companion.Tests.Shell;

public sealed class CompanionStartupTests
{
    [Fact]
    public void NormalLaunchPreparesTheLookBeforeTheLiveHost()
    {
        var events = new List<string>();
        var startup = new CompanionStartup(() => events.Add("language"), () => events.Add("look"), () => false);
        Assert.False(startup.RunScreenshots(() => Assert.Fail("Unexpected screenshot")));
        Assert.Empty(events);
        var model = startup.Make(() =>
        {
            events.Add("live");
            return 7;
        });
        Assert.Equal(7, model);
        Assert.Equal(["language", "look", "live"], events);
    }

    [Fact]
    public void EachScreenshotLanguageStartsFreshAndSkipsLiveServices()
    {
        var language = "it";
        var events = new List<string>();
        var startup = new CompanionStartup(() => events.Add(language), () => events.Add("look"), () => true);
        void Launch()
        {
            if (!startup.RunScreenshots(() => events.Add("sample")))
                startup.Make<int>(() => throw new InvalidOperationException("Unexpected live model"));
        }

        Launch();
        language = "de";
        Launch();
        Assert.Equal(["it", "look", "sample", "de", "look", "sample"], events);
    }

    [Fact]
    public void PreparationFailureNeverStartsTheModel()
    {
        var startup = new CompanionStartup(() => throw new InvalidOperationException(), () => Assert.Fail("Look"), () => true);
        Assert.Throws<InvalidOperationException>(() => startup.RunScreenshots(() => Assert.Fail("Capture")));
        Assert.Throws<InvalidOperationException>(() => startup.Make(() => 1));
    }
}
