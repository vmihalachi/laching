---
name: add-setting
description: Add or change a companion preference, toggle, setting or default, including cadence and Windows parity.
---

# Add a setting

Shared preferences and defaults belong in Laching's `CompanionSettings` and `CompanionDefaults`.
See `.agents/notes/add-setting.md` for app specifics.

- Never rename persisted keys. Use the same key and default in Swift and C#.
  In `AppSettings`, load from `store` at initialization, persist via `didSet` or `SetProperty`/`SetOrRemove`,
  and reset in `resetToDefaults()` including `super`.
- Use native controls, app components, `Space` and localized strings on both platforms.
- Debounce changes to `coordinator.settingsChanged()`. Test cadence or quiet behavior in the owning layer
  (`ChatterCadence.config(for:)`, `QuietRules` or app logic). Shared changes need Laching vectors.
- Extend `SettingsVector.base(defaults:)` with the key and default. Windows reads `settings.json`.
  Run `laching/tools/conformance.sh` and `scripts/verify.sh`. Update the README settings list.
