using Laching.Companion.Shell.Signals;
using Laching.Companion.Shell.Speech;
using Laching.Core.Scheduling;
using Laching.Core.Store;

namespace Laching.Companion.Shell.App;

/// <summary>
/// The services for one companion model, supplied by a Windows launch, a screenshot or a test.
/// The model reads idle and busy from the same hub that observes the system. Constructing this
/// value starts no watchers and asks for no permissions. A null seed gives a real run fresh draws.
/// </summary>
public sealed record CompanionModelSources(
    IClock Clock,
    TimeZoneInfo TimeZone,
    ISpeaking Speaker,
    IChimePlaying Chime,
    ICompanionNotifying Notifier,
    SignalHub Signals,
    PurchaseStore Purchases,
    VoiceLibrary Voices,
    ulong? Seed = null);
