using System.Globalization;
using Laching.Core.Localization;

namespace Laching.Core.Tests.Localization;

public sealed class StringTableTests
{
    private sealed class Table(Dictionary<string, string> strings) : StringTable
    {
        public List<string> Missing { get; } = [];

        public override string Language => "en";

        public override CultureInfo Culture => CultureInfo.InvariantCulture;

        protected override string? Lookup(string name) => strings.GetValueOrDefault(name);

        protected override void OnMissing(string key) => Missing.Add(key);
    }

    [Fact]
    public void TestAMissingKeyWithoutArgumentsKeepsItsBraces()
    {
        var table = new Table([]);
        Assert.Equal("Tap {here} to start", table.Get("Tap {here} to start"));
        Assert.Equal("100%% {sure}", table.Get("100%% {sure}"));
        Assert.Equal(["Tap {here} to start", "100%% {sure}"], table.Missing);
    }

    [Fact]
    public void TestFormatAndPluralReturnAMissingKeyWithoutArgumentsAsGetDoes()
    {
        // string.Format would throw on the single braces; the key takes no arguments, so there is nothing to fill.
        var table = new Table([]);
        Assert.Equal("Tap {here} to start", table.Format("Tap {here} to start", 3));
        Assert.Equal("Tap {here} to start", table.Plural("Tap {here} to start", 3, 3));
        Assert.Equal("100%% {sure}", table.Format("100%% {sure}"));
    }

    [Fact]
    public void TestFormatAndPluralFillAMissingKeyThatTakesArguments()
    {
        var table = new Table([]);
        Assert.Equal("{braces} 3", table.Format("{braces} %lld", 3));
        Assert.Equal("{braces} 3, 100%", table.Plural("{braces} %lld, 100%%", 3, 3));
        Assert.Equal("Shh until 3", table.Get("Shh until %@").Replace("{0}", "3"));
    }

    [Fact]
    public void TestAKeyTheTableHasIsFormattedFromTheTable()
    {
        var table = new Table(
            new()
            {
                [ReswName.For("Shh until %@")] = "Zitto fino alle {0}",
                [ReswName.For("%lld jokes")] = "should not be read",
                [ReswName.For("%lld jokes") + "__one"] = "{0} battuta",
                [ReswName.For("%lld jokes") + "__other"] = "{0} battute",
            }
        );
        Assert.Equal("Zitto fino alle 3", table.Format("Shh until %@", 3));
        Assert.Equal("1 battuta", table.Plural("%lld jokes", 1, 1));
        Assert.Equal("5 battute", table.Plural("%lld jokes", 5, 5));
        Assert.Empty(table.Missing);
    }
}
