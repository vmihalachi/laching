using System.Xml.Linq;
using Laching.Companion.Phrases;
using Laching.Core.Localization;

namespace Laching.Testing.Tests.Localization;

public sealed class LocalizationChecksTests : IDisposable
{
    private const string FormatKey = "%@ in %lld minutes (%%)";
    private static readonly Phrase Line = new("greeting", new PhraseKind.Line("Hello"), [], flavor: "friendly");
    private readonly DirectoryInfo folder = Directory.CreateTempSubdirectory("laching-catalog-");

    public void Dispose() => folder.Delete(recursive: true);

    private string[] Check(string? missing = null, string format = "{1} minuti, {0} (%)", bool emptyVoices = false, bool badSamples = false)
    {
        var local = new Phrase("local", new PhraseKind.Sequence(["A", "B"]), [], flavor: "local", languages: ["it"]);
        var tune = new Phrase("music", new PhraseKind.Tune("note"), []);
        ReswStrings Table(string language)
        {
            var values = new Dictionary<string, string>(StringComparer.Ordinal)
            {
                [FormatKey] = format,
                ["Button"] = "Button",
                ["phrase.greeting"] = "Hello",
                ["voice.a"] = "Ada",
                ["voice.b"] = "Bea",
            };
            if (language == "it")
            {
                values.Add("phrase.local.1", "Prima");
                values.Add("phrase.local.2", "Seconda");
            }
            var path = Path.Combine(folder.FullName, $"{language}.resw");
            new XElement(
                "root",
                values
                    .Where(pair => $"{language} / {pair.Key}" != missing)
                    .Select(pair => new XElement("data", new XAttribute("name", ReswName.For(pair.Key)), new XElement("value", pair.Value)))
            ).Save(path);
            return ReswStrings.Load(path, language);
        }

        return LocalizationChecks.Catalog(
            ["en", "it"],
            [Line, local, tune],
            [FormatKey, "Button"],
            badSamples ? [("missing", null), ("local", local), ("other", Line)] : [("friendly", Line)],
            language => emptyVoices ? [] : language == "en" ? [new("a"), new("a")] : [new("b")],
            Table,
            (strings, voice) => strings.Get($"voice.{voice.RawValue}")
        );
    }

    [Fact]
    public void ReorderedArgumentsEscapesLocalSequencesAndTunes() => Assert.Empty(Check());

    [Theory]
    [InlineData("en / voice.b")]
    [InlineData("it / voice.a")]
    [InlineData("it / phrase.local.2")]
    [InlineData("en / Button")]
    public void NamesTheLanguageAndMissingKeyEvenForAnotherLanguagesVoice(string name) =>
        Assert.Equal([$"{name}: missing text"], Check(missing: name));

    [Theory]
    [InlineData("{0}")]
    [InlineData("{0} {0} {1}")]
    [InlineData("{1} {2}")]
    [InlineData("{1} {0} {")]
    [InlineData("{0} {1} {3:N2}")]
    [InlineData("{{0}} {1}")]
    public void MissingRepeatedAndMalformedArguments(string format) =>
        Assert.Equal([$"en / {FormatKey}: placeholders differ", $"it / {FormatKey}: placeholders differ"], Check(format: format));

    [Fact]
    public void EmptyRecordingsAndInvalidSamples()
    {
        Assert.Equal(["en / voice.*: no recordings", "it / voice.*: no recordings"], Check(emptyVoices: true));
        Assert.Equal(
            from language in new[] { "en", "it" }
            from flavor in new[] { "local", "missing", "other" }
            select $"{language} / sample.{flavor}: expected a spoken sample for every language",
            Check(badSamples: true)
        );
    }
}
