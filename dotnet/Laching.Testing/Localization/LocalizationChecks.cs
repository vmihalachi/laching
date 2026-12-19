using System.Text.RegularExpressions;
using Laching.Companion.Phrases;
using Laching.Companion.Settings;
using Laching.Companion.Shell.App;
using Laching.Companion.Shell.Speech;
using Laching.Core.Localization;

namespace Laching.Testing;

/// <summary>
/// Checks an app's translated words against its phrases, sample choices and recordings. Supply the real tables and
/// picker labels. Returns diagnostics for the test runner and never plays a clip or changes the locale.
/// </summary>
public static partial class LocalizationChecks
{
    /// <summary>
    /// Every picker shows all recorded voices, even one recorded only in another language. Only phrases that fit
    /// the language need text. An onboarding sample must be unscoped and belong to the named flavor.
    /// </summary>
    public static string[] Catalog(
        IReadOnlyList<string> languages,
        IReadOnlyList<Phrase> phrases,
        IReadOnlyList<string> required,
        IEnumerable<(FlavorId Flavor, Phrase? Sample)> samples,
        Func<string, IEnumerable<VoiceId>> voices,
        Func<string, ReswStrings> table,
        Func<ReswStrings, VoiceId, string> voiceLabel
    )
    {
        if (languages.Count == 0)
            return ["* / languages: empty"];
        var ids = phrases.Select(p => p.Id).ToHashSet(StringComparer.Ordinal);
        var recorded = languages.SelectMany(voices).Distinct().ToArray();
        var onboarding = samples.ToArray();
        var problems = new SortedSet<string>(StringComparer.Ordinal);
        foreach (var language in languages)
        {
            var strings = table(language);
            if (recorded.Length == 0)
                problems.Add($"{language} / voice.*: no recordings");
            foreach (var voice in recorded)
            {
                var key = $"voice.{voice.RawValue}";
                var label = voiceLabel(strings, voice);
                if (string.IsNullOrWhiteSpace(label) || label == key || !strings.Has(key))
                    problems.Add($"{language} / {key}: missing text");
            }
            var lines = phrases.Where(p => p.FitsLanguage(language)).SelectMany(p => p.CatalogKeys).ToArray();
            if (lines.Length == 0)
                problems.Add($"{language} / phrase.*: no spoken lines");
            foreach (var key in lines)
            {
                var text = strings.Get(key);
                if (string.IsNullOrWhiteSpace(text) || text == key)
                    problems.Add($"{language} / {key}: missing text");
            }
            foreach (var (flavor, sample) in onboarding)
            {
                if (sample is null || !ids.Contains(sample.Id) || sample.Languages.Count > 0 || sample.Flavor != flavor || sample.IsTune)
                    problems.Add($"{language} / sample.{flavor}: expected a spoken sample for every language");
            }
            foreach (var key in required)
            {
                var text = strings.Get(key);
                if (strings.Missing.Contains(key) || string.IsNullOrWhiteSpace(text))
                    problems.Add($"{language} / {key}: missing text");
                else if (!MatchesFormat(ReswName.FallbackText(key), text))
                    problems.Add($"{language} / {key}: placeholders differ");
            }
        }
        return [.. problems];
    }

    /// <summary>
    /// Exercise the lazy status, desktop and size labels, including minutes, hours and mixed durations.
    /// Assert the table's <see cref="ReswStrings.Missing"/> after the app's own copy has been exercised too.
    /// </summary>
    public static void ExerciseShell(CompanionAppConfiguration configuration, MenuCopy menu)
    {
        var moment = new DateTimeOffset(2026, 9, 28, 15, 0, 0, TimeSpan.Zero);
        var status = configuration.Status;
        _ = (status.ShhUntilYouSay(), status.ShhRestOfToday(), status.ShhUntil(moment), status.ShhUntilDay(moment));
        _ = (status.QuietCall(), status.QuietFullScreen(), status.OffHours(), status.Asleep());
        _ = (status.NextInMinutes(20), status.NextInMinutes(60), status.NextInMinutes(65));
        var desktop = configuration.Desktop;
        _ = (desktop.SayActionName(), desktop.BackTomorrow(), desktop.BackAt(moment), configuration.TuneBubbleText());
        foreach (var size in Enum.GetValues<DesktopSize>())
            _ = menu.SizeLabel(size);
    }

    // The .resw exporter uses plain indexed arguments. Allow reordering and escaped braces, but no lost repeats.
    private static bool MatchesFormat(string expected, string actual) => Arguments(expected).SequenceEqual(Arguments(actual));

    // Count stray braces too. They would either break string.Format or introduce a specifier the exporter never writes.
    private static string[] Arguments(string text) =>
        [.. Token().Matches(text).Select(m => m.Value).Where(value => value is not "{{" and not "}}").Order(StringComparer.Ordinal)];

    [GeneratedRegex(@"\{\{|\}\}|\{[0-9]+\}|[{}]")]
    private static partial Regex Token();
}
