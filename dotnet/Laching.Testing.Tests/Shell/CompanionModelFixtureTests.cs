using Laching.Core.Store;
using Laching.Testing.Conformance;

namespace Laching.Testing.Tests.Shell;

public sealed class CompanionModelFixtureTests
{
    [Fact]
    public async Task OverlappingAndRepeatedFixturesKeepTheirOwnState()
    {
        await Task.WhenAll(CheckAsync(9), CheckAsync(17));
        await CheckAsync(9);
    }

    private static async Task CheckAsync(int hour)
    {
        var catalog = new ProductCatalog(["example"], []);
        var fixture = new CompanionModelFixture<int>(catalog, ConformanceSupport.Monday(hour));
        var marker = hour == 9 ? "early" : "late";
        fixture.Store.SetString("test", marker);
        fixture.Clock.AdvanceMinutes(5);
        fixture.Backend.Owned = ["example"];
        fixture.Notifier.Post(marker);
        using var timer = fixture.Timers.After(1, () => fixture.Store.SetString("timer", marker));
        await Task.Yield();

        var next = new CompanionModelFixture<int>(catalog);
        next.Timers.Advance(1);
        Assert.Null(next.Store.GetString("test"));
        Assert.Equal(ConformanceSupport.Monday(10), next.Clock.Now);
        Assert.Empty(next.Backend.Owned);
        Assert.Empty(next.Notifier.Posted);
        Assert.Equal(0, next.Notifier.Requests);
        Assert.Equal(marker, fixture.Store.GetString("test"));
        Assert.Equal(ConformanceSupport.Monday(hour, 5), fixture.Clock.Now);
        Assert.Equal([marker], fixture.Notifier.Posted);
        Assert.Null(fixture.Store.GetString("timer"));
        fixture.Timers.Advance(1);
        Assert.Equal(marker, fixture.Store.GetString("timer"));
    }
}
