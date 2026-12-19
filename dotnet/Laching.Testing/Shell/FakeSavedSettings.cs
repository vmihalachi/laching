using Laching.Core.Settings;

namespace Laching.Testing;

/// <summary>
/// A fresh stand-in for a regular app's settings. Unlike a preview's in-memory store, this wrapper counts
/// as a saved session for the review policy. It keeps all writes in memory and never opens a settings file.
/// </summary>
public sealed class FakeSavedSettings : ISettingsStore
{
    private readonly InMemorySettingsStore inner = new();
    public bool? GetBool(string key) => inner.GetBool(key);
    public int? GetInteger(string key) => inner.GetInteger(key);
    public double? GetDouble(string key) => inner.GetDouble(key);
    public string? GetString(string key) => inner.GetString(key);
    public IReadOnlyList<string>? GetStrings(string key) => inner.GetStrings(key);
    public IReadOnlyList<int>? GetIntegers(string key) => inner.GetIntegers(key);
    public void SetBool(string key, bool value) => inner.SetBool(key, value);
    public void SetInteger(string key, int value) => inner.SetInteger(key, value);
    public void SetDouble(string key, double value) => inner.SetDouble(key, value);
    public void SetString(string key, string value) => inner.SetString(key, value);
    public void SetStrings(string key, IReadOnlyList<string> value) => inner.SetStrings(key, value);
    public void SetIntegers(string key, IReadOnlyList<int> value) => inner.SetIntegers(key, value);
    public void Remove(string key) => inner.Remove(key);
}
