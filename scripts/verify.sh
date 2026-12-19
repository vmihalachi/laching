#!/usr/bin/env bash
# Runs the checks that apply to a set of changed paths.
#
#   scripts/verify.sh                    # working-tree changes vs HEAD, plus untracked files
#   scripts/verify.sh --staged           # staged files
#   scripts/verify.sh --all              # every check, regardless of what changed
#   scripts/verify.sh --fast ...         # only the checks that take seconds (no swift test, dotnet test, gradlew)
#   scripts/verify.sh --version X.Y.Z    # only release.yml's gate: the version strings are X.Y.Z
#   scripts/verify.sh --serial ...       # the checks one after another, each printed as it ends (or
#                                        # LACHING_VERIFY_SERIAL=1): to debug a check that fails beside another
#
# Path → checks:
#   .github/workflows/*.{yml,yaml}      actionlint (including ShellCheck on inline scripts)
#   *.sh, .githooks/, .shellcheckrc      ShellCheck
#   *.py, ruff.toml                     Ruff (E4, E7, E9, F)
#   site/**                             offline links and anchors
#   scripts/lint.py                     all four, at the versions pinned there
#   Package.swift, Sources/, Tests/,    swift-format lint
#   .swift-format
#   Package.swift, Sources/, Tests/,    swift build + test (macOS), vectors current
#   conformance/**
#   dotnet/**, conformance/**           dotnet format whitespace
#   dotnet/** but Fixture.App/ and the  dotnet build + test
#   Windows projects (Laching.Windows/
#   counts), conformance/**
#   kotlin/**                           ktlint (the version kotlin.yml pins)
#   kotlin/** but android/src/,         ./gradlew :core:test :testing:test on a JDK 17 (JAVA_HOME, else Homebrew's
#   conformance/**                      openjdk@17, else the java on PATH)
#   kotlin/**                           ./gradlew :android:testDebugUnitTest on that JDK, with the Android SDK
#                                       (ANDROID_HOME or ANDROID_SDK_ROOT, or sdk.dir in kotlin/local.properties)
#   tools/**, Tests/Fixtures/**,        the tools' Python tests (with --fast, the ones that cover the changed paths:
#   scripts/{release,verify,            tools/tests/covering.py), fixture art current
#   fixture-art}.sh, every workflow,
#   .github/hooks/laching.json,
#   .githooks/**, validate.py,
#   {dotnet,web}/README.md, their
#   Directory.*, every csproj in
#   dotnet/*/ and web/src/*/, and the
#   version files test_release copies
#   (README.md...)
#   tools/landing/**, the Swift         @laching/landing: types, lint, format, tests (Node 24)
#   PhraseTiming.swift its test reads
#   web/**                              dotnet format (web's solution), its tests (the Jobs tests only with PostgreSQL:
#                                       LACHING_WEB_TEST_POSTGRES, or localhost:5432), the Tailwind sample
#   version sources, site/**, README.md  every version string agrees, LachingVersion at or below it (always)
#
# The checks that share no build folder run side by side (verify-lib.sh's queue), those of one group in sequence: the
# linters; the tools tests and the fixture art; @laching/landing; web/; swift; dotnet/; Gradle. Each one's lines are
# held back and printed in the order queued, so a failure fails the run with the tail of its log, as a serial run's.
# A run that checks the vectors are current does that first, beside the short checks that don't read conformance/ (the
# regeneration empties its folders and writes them again); swift test, dotnet test, Gradle, the fixture art and the
# long ones that don't read them (the tools tests, @laching/landing, web/) after.
# Functions passed by name to the verification queue run in verify-lib.sh.
# shellcheck disable=SC2329
set -uo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root" || exit 1

fast=0 all=0 mode=worktree version=
while [ $# -gt 0 ]; do
  case "$1" in
    --fast) fast=1 ;;
    --all) all=1 ;;
    --staged) mode=staged ;;
    --version) [ $# -ge 2 ] || { echo "--version needs X.Y.Z (see --help)" >&2; exit 2; }; version="$2"; shift ;;
    --serial) LACHING_VERIFY_SERIAL=1 ;;
    -h|--help) sed -n '2,/^set -/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done
. tools/verify-lib.sh
base="" paths=()
discover_changes "$root"
# The last grep reads its whole input (no -q): one that quits at the first match makes the writer before it die of
# SIGPIPE, and pipefail turns that into "not touched" once the list outgrows the pipe.
touched() { [ "$all" = 1 ] || printf '%s\n' "$changed" | grep -E "$1" >/dev/null; }
# touched_but <pattern> <excluded>: a changed path matches the pattern and not the excluded one.
touched_but() { [ "$all" = 1 ] || printf '%s\n' "$changed" | grep -Ev "$2" | grep -E "$1" >/dev/null; }
darwin=0; [ "$(uname)" = Darwin ] && darwin=1
swift='^Package\.swift$|^Sources/|^Tests/|^\.swift-format$'
swift_build='^Package\.swift$|^Sources/|^Tests/'  # what swift build + test and the vectors read: not .swift-format
dotnet='^dotnet/|^conformance/|^Tests/LachingCompanionTests/Resources/|^Tests/LachingShellTests/Resources/'
# What Laching.Tests.slnf's four test projects never build: the fixture app and the Windows-only projects. Not
# Laching.Windows/ itself: Laching.Core.Tests compiles two of its files.
dotnet_windows='^dotnet/(Fixture\.App|Laching\.Windows\.(Companion(\.Tests)?|Tests))/'
kotlin='^kotlin/'
kotlin_android='^kotlin/android/src/'  # :core and :testing don't depend on :android (its build script still configures)
# release.sh, verify.sh and release.yml are what test_release runs (verify.sh test_scripts too), and the packages'
# READMEs, the version files, the build files and every project under dotnet/ and web/src/ (the tests' too) what it
# reads (or copies); fixture-art.sh is what the fixture art check runs. Every workflow is what test_windows reads (no
# copy of the SDK check; the Windows workflows it runs or reads further, release.yml among them), macos-app.yml what
# test_ci_macos reads too, laching.json what test_conform reads, .agents/hooks/validate.py what test_hook loads, and
# .githooks/ what test_githooks commits through. tools.yml's paths list the same files, and test_covering reads both.
tools='^tools/|^Tests/Fixtures/|^scripts/(release|verify|fixture-art)\.sh$|^\.github/workflows/[^/]+\.yml$'
tools+='|^\.github/hooks/laching\.json$|^\.githooks/|^\.agents/hooks/validate\.py$'
tools+='|^(dotnet|web)/(README\.md|Directory\.Build\.(targets|props))$|^web/Directory\.Packages\.props$'
tools+='|^(dotnet|web/src)/[^/]+/[^/]+\.csproj$'
tools+='|^Sources/LachingCore/Laching\.swift$|^kotlin/gradle\.properties$|^README\.md$|^site/index\.html$'
# PhraseTiming.swift is what the kit's voice test reads the apps' beat from (test_covering checks the files its tests
# read are all here, and in tools.yml's paths).
landing='^tools/landing/|^Sources/LachingCompanion/Phrases/PhraseTiming\.swift$'
web='^web/'
tailwind='^web/(src/Laching\.Web\.Tailwind/|tests/Laching\.Web\.Tailwind\.Sample/|scripts/tailwind-sample\.sh$)'

# True when the Jobs tests' PostgreSQL answers (LACHING_WEB_TEST_POSTGRES's host and port, else localhost:5432).
web_postgres() {
  local server="${LACHING_WEB_TEST_POSTGRES:-}" host port
  host="$(printf '%s' "$server" | sed -n 's/.*Host=\([^;]*\).*/\1/p')"
  port="$(printf '%s' "$server" | sed -n 's/.*Port=\([0-9]*\).*/\1/p')"
  (exec 3<>"/dev/tcp/${host:-localhost}/${port:-5432}") 2>/dev/null
}

# dotnet in web/, paths relative to it: the host picks the SDK from the global.json nearest the working directory, so
# web/global.json counts only from there (a pin no installed SDK meets fails the check).
web_dotnet() { (cd web && dotnet "$@"); }

vectors_current() {
  scripts/conformance.sh || return 1
  if ! git diff --quiet -- conformance || [ -n "$(git ls-files --others --exclude-standard -- conformance)" ]; then
    git status --short -- conformance
    echo "The vectors were stale and have been regenerated. Commit them with your change."
    return 1
  fi
}

# Every tools test, or with --fast only the ones that cover the changed paths (tools/tests/covering.py), deleted ones too.
tools_tests() {
  local paths=() path tests
  if [ "$fast" = 1 ] && [ "$all" = 0 ]; then
    while read -r path; do [ -n "$path" ] && paths+=("$path"); done <<< "$(printf '%s\n' "$changed" | grep -E "$tools")"
    tests="$(python3 tools/tests/run.py --covering "${paths[@]+"${paths[@]}"}")" || tests=all
  fi
  if [ "${tests:-all}" = all ]; then queue tools "tools tests" python3 tools/tests/run.py
  else
    # shellcheck disable=SC2086 # the test names, one word each
    queue tools "tools tests ($tests)" python3 tools/tests/run.py $tests
  fi
}

# kotlin.yml's ktlint step: the same files (the version is checked before).
kotlin_lint() { (cd kotlin && ktlint "**/*.kt" "**/*.kts" "!**/build/**"); }

# Gradle on a JDK 17, the toolchain :core and :testing ask for (kotlin/build.gradle.kts). jdk17 prints the first home
# that is one: JAVA_HOME, Homebrew's openjdk@17 (keg-only, so nothing else finds it), then "" for the java on PATH.
jdk17() {
  local home
  for home in "${JAVA_HOME:-}" /opt/homebrew/opt/openjdk@17 ""; do
    if "${home:+$home/bin/}java" -version 2>&1 | grep 'version "17[."]' >/dev/null; then printf '%s' "$home"; return 0; fi
  done
  return 1
}
kotlin_tests() { (cd kotlin && JAVA_HOME="$1" ./gradlew :core:test :testing:test --console=plain); }
# :android's unit tests (the Play store backend among them), which need the Android SDK as well.
android_tests() { (cd kotlin && JAVA_HOME="$1" ./gradlew :android:testDebugUnitTest --console=plain); }
android_sdk() {
  [ -n "${ANDROID_HOME:-}${ANDROID_SDK_ROOT:-}" ] || grep -q '^sdk\.dir=' kotlin/local.properties 2>/dev/null
}

landing_check() {
  (
    cd tools/landing || exit 1
    [ -d node_modules ] || npm ci --silent || exit 1
    npx tsc --noEmit && npx vp check && npx vp test run
  )
}

# With an argument, the agreed version must also be that one (release.yml checks the release's against it).
versions_agree() {
  local expected="${1:-}" found distinct nuget web
  found="$( {
    sed -n 's/.*public static let version = "\([^"]*\)".*/\1/p' Sources/LachingCore/Laching.swift
    sed -n 's/^lachingVersion=\(.*\)$/\1/p' kotlin/gradle.properties
    grep -oE 'class="version"><a [^>]*>v[0-9]+\.[0-9]+\.[0-9]+|exact: (<span class="s">)?"[0-9]+\.[0-9]+\.[0-9]+"' site/index.html |
      grep -oE '[0-9]+\.[0-9]+\.[0-9]+'
    grep -oE 'exact: "[0-9]+\.[0-9]+\.[0-9]+"|latest release is `v[0-9]+\.[0-9]+\.[0-9]+' README.md |
      grep -oE '[0-9]+\.[0-9]+\.[0-9]+'
  } )"
  # Seven: Laching.swift, kotlin/gradle.properties, the site's version label and two install snippets, and the README's
  # install pin and latest-release line (LachingInfo.Version and Laching.VERSION are generated at build time).
  if [ "$(printf '%s\n' "$found" | grep -c .)" -ne 7 ]; then
    echo "expected 7 version strings, found:"; printf '%s\n' "$found" | sed 's/^/  /'; return 1
  fi
  distinct="$(printf '%s\n' "$found" | sort -u)"
  if [ "$(printf '%s\n' "$distinct" | wc -l)" -ne 1 ]; then
    echo "version strings disagree (Laching.swift, kotlin/gradle.properties, site/index.html, README.md):"
    printf '%s\n' "$found" | sort | uniq -c | sed 's/^/  /'; return 1
  fi
  if [ -n "$expected" ] && [ "$distinct" != "$expected" ]; then
    echo "the version strings say $distinct, not $expected (Laching.swift, kotlin/gradle.properties, site/index.html," \
      "README.md)"
    return 1
  fi
  # LachingVersion: the NuGet packages' version, which trails the tag when they didn't change but is never ahead of it.
  nuget="$(sed -n 's/.*<LachingVersion[^>]*>\([^<]*\)<.*/\1/p' dotnet/Directory.Build.props)"
  if [ -z "$nuget" ] || [ "$(printf '%s\n' "$nuget" "$distinct" | sort -t. -k1,1n -k2,2n -k3,3n | tail -n 1)" != "$distinct" ]; then
    echo "dotnet/Directory.Build.props' LachingVersion (${nuget:-none}) must be at or below $distinct"; return 1
  fi
  # LachingWebVersion: the web packages' version, the same way.
  web="$(sed -n 's/.*<LachingWebVersion[^>]*>\([^<]*\)<.*/\1/p' web/Directory.Build.props)"
  if [ -z "$web" ] || [ "$(printf '%s\n' "$web" "$distinct" | sort -t. -k1,1n -k2,2n -k3,3n | tail -n 1)" != "$distinct" ]; then
    echo "web/Directory.Build.props' LachingWebVersion (${web:-none}) must be at or below $distinct"; return 1
  fi
}

if [ -n "$version" ]; then
  check "version strings are $version" versions_agree "$version"
  finish
fi
check "versions agree" versions_agree

# The checks below are queued (group, label, command) and run by run_queued: the groups side by side.
# In CI every pin is required. Locally lint.py exits 77 with a reason when a binary is missing or out of date.
queue_lint() {
  touched "$2|^scripts/lint\.py$" || return 0
  if has python3; then
    verify_skip_status=77
    queue lint "$1" python3 scripts/lint.py --local "$1"
    verify_skip_status=""
  else skip "$1: needs python3"; fi
}
queue_lint actionlint '^\.github/workflows/[^/]+\.ya?ml$|^\.shellcheckrc$'
queue_lint shellcheck '\.sh$|^\.githooks/|^\.shellcheckrc$'
queue_lint ruff '\.py$|^ruff\.toml$'
queue_lint links '^site/'
if touched "$swift"; then
  if [ "$darwin" = 1 ]; then
    queue lint "swift-format lint" xcrun swift-format lint -r --strict --configuration .swift-format Sources Tests
  else skip "swift-format: needs macOS"; fi
fi
if touched "$dotnet"; then
  if has dotnet; then queue lint "dotnet format whitespace" dotnet format whitespace dotnet --folder --verify-no-changes
  else skip "dotnet format: needs the .NET SDK"; fi
fi
if touched "$web"; then
  if has dotnet; then
    queue lint "dotnet format whitespace (web)" web_dotnet format whitespace . --folder --verify-no-changes
  else skip "dotnet format (web): needs the .NET SDK"; fi
fi
if touched "$kotlin"; then
  pinned="$(sed -n 's/^ *KTLINT_VERSION: "\(.*\)"$/\1/p' .github/workflows/kotlin.yml)"
  if ! has ktlint; then skip "ktlint: needs ktlint $pinned, the version kotlin.yml pins (brew install ktlint)"
  else
    found="$(ktlint --version 2>&1 | head -n 1)"
    if [ "$found" = "ktlint version $pinned" ]; then queue lint "ktlint" kotlin_lint
    else skip "ktlint: needs ktlint $pinned, the version kotlin.yml pins; this one says: $found"; fi
  fi
fi
# The vectors' check regenerates conformance/, which swift test, dotnet test, Gradle and the fixture art read: when it
# runs, they wait for it, and the short checks that don't read the vectors run beside it. The tools tests, the landing
# kit's (its npm ci first in a fresh worktree) and web/'s don't read them either, but can outlast it: they run after,
# beside swift test, instead of holding it back.
vectors=0
[ "$fast" = 1 ] || [ "$darwin" = 0 ] || ! touched "$swift_build|^conformance/" || vectors=1
queue_tools() {
  if touched "$tools"; then
    if has python3; then
      tools_tests
      queue tools "fixture art current" scripts/fixture-art.sh --check
    else skip "tools tests: needs python3"; fi
  fi
}
queue_web() {
  if touched "$web"; then
    if has dotnet; then
      queue web "dotnet format (web)" web_dotnet format Laching.Web.sln --verify-no-changes
      # The whole solution in one run, the Jobs tests filtered out (still built) when PostgreSQL isn't there.
      if web_postgres; then
        queue web "dotnet build + test (web)" web_dotnet test Laching.Web.sln -v q --nologo
      else
        skip "Laching.Web.Jobs.Tests: needs PostgreSQL (LACHING_WEB_TEST_POSTGRES, or podman run -d -p 5432:5432 -e POSTGRES_PASSWORD=postgres docker.io/library/postgres:16)"
        queue web "dotnet build + test (web, without Jobs)" \
          web_dotnet test Laching.Web.sln -v q --nologo --filter 'FullyQualifiedName!~Laching.Web.Jobs.Tests'
      fi
      if touched "$tailwind"; then queue web "Tailwind sample" web/scripts/tailwind-sample.sh; fi
    else skip "dotnet test (web): needs the .NET SDK"; fi
  fi
}
queue_landing() {
  if touched "$landing"; then
    if has npm; then queue landing "@laching/landing (types, lint, tests)" landing_check
    else skip "@laching/landing: needs Node 24 and npm"; fi
  fi
}
[ "$vectors" = 1 ] || { queue_tools; queue_landing; }
if [ "$fast" = 0 ]; then
  if [ "$vectors" = 1 ]; then
    # The vectors are current (or regenerated) before the checks that read them start.
    queue swift "conformance vectors current" vectors_current
    run_queued
    queue_tools
    queue_landing
  fi
  queue_web
  if touched "$swift_build|^conformance/"; then
    if [ "$darwin" = 1 ]; then queue swift "swift build + test" swift test
    else skip "swift test: needs macOS (push and run swift.yml)"; fi
  fi
  if touched_but "$dotnet" "$dotnet_windows"; then
    if has dotnet; then
      # One restore and build for the four, their test runs side by side: about 7 s instead of about 16 s.
      queue dotnet "dotnet build + test (Core, Companion, Companion.Shell, Testing)" \
        dotnet test dotnet/Laching.Tests.slnf -v q --nologo
    else skip "dotnet test: needs the .NET SDK"; fi
  fi
  if touched_but "$kotlin|^conformance/" "$kotlin_android"; then
    if jdk="$(jdk17)"; then queue gradle "gradlew :core:test :testing:test" kotlin_tests "$jdk"
    else skip "gradlew :core:test :testing:test: needs a JDK 17 (JAVA_HOME, or brew install openjdk@17)"; fi
  fi
  if touched "$kotlin"; then
    if ! jdk="$(jdk17)"; then
      skip "gradlew :android:testDebugUnitTest: needs a JDK 17 (JAVA_HOME, or brew install openjdk@17)"
    elif ! android_sdk; then
      skip "gradlew :android:testDebugUnitTest: needs the Android SDK (ANDROID_HOME or ANDROID_SDK_ROOT, or sdk.dir in kotlin/local.properties)"
    else queue gradle "gradlew :android:testDebugUnitTest" android_tests "$jdk"; fi
  fi
fi
run_queued
summary
finish
