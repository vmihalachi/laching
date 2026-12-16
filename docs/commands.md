# Laching platform commands

Run from the repository root. Start with `scripts/verify.sh` for changed paths.
Select the relevant section for focused work.

## Swift and vectors

AppKit, CoreAudio and StoreKit require macOS for the full build.

```sh
swift build && swift test
xcrun swift-format lint -r --strict --configuration .swift-format Sources Tests
scripts/conformance.sh
# Equivalent vector writer
LACHING_WRITE_CONFORMANCE=1 swift test --filter 'ConformanceTests/testWriteVectors'
```

Without macOS, push a branch, dispatch `swift.yml` and inspect failed job logs.
To regenerate vectors, dispatch `regenerate-vectors.yml` on that branch, then pull
its commit. The workflow rejects the default branch. Use a PR to update `main`.

## .NET 11

`scripts/verify.sh` uses the portable suite. For one project use
`(cd dotnet && dotnet test <project>)` with `Laching.Core.Tests`,
`Laching.Companion.Tests` (companion vectors), `Laching.Companion.Shell.Tests`
(shell logic) or `Laching.Testing.Tests` (mocks, helpers and fixtures).

```sh
(cd dotnet && dotnet test Laching.Tests.slnf)
dotnet format whitespace dotnet --folder
python3 tools/windows/check-winui.py dotnet/Fixture.App dotnet/Laching.Windows.Companion
```

### Windows

Build `Laching.Windows` on Windows. The companion tests cover speaker, chime
and shell services. Use the fixture app for manual checks. Screenshots cover
light and dark and fail on layout problems. `-Only home` runs hidden for one
window. Add `-NoBuild` to repeat.

```powershell
Push-Location dotnet
dotnet test Laching.Windows.Companion.Tests
Pop-Location
dotnet run --project dotnet/Fixture.App
scripts/fixture-screenshots.ps1
```

## Kotlin

Use JDK 17 for scheduler vector replays and the ktlint version in `kotlin.yml`.
Android tests and builds also require the Android SDK. In a Linux container
use the portable .NET and Kotlin core/testing suites and rely on `kotlin.yml`
for Android.

```sh
(cd kotlin && ./gradlew :core:test :testing:test)
(cd kotlin && ./gradlew :android:testDebugUnitTest :android:assembleDebug)
(cd kotlin && ktlint "**/*.kt" "**/*.kts" "!**/build/**")
```

## Tools and web

The Python runner defaults to one process per CPU. Add a filename filter such as
`l10n` or `--jobs N`. Web Jobs tests need PostgreSQL (`LACHING_WEB_TEST_POSTGRES`
or `localhost:5432`). The Tailwind script packs the library and builds the sample.

```sh
python3 tools/tests/run.py
(cd web && dotnet test Laching.Web.sln)
web/scripts/tailwind-sample.sh
```
