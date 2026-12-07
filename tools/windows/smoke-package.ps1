<#
Installs a companion app's built .msix the way a customer gets it (fresh, no app data) and checks it starts, so a
package that crashes at launch never reaches the Store (mybackhurts' 1.0.1-1.0.3 did: every Native AOT build crashed on
first launch while Debug runs were fine). Run it on every package before uploading; the app's windows.yml runs it too.
Everything app-specific comes from the package's own manifest (its identity, its executable), so it works for any app.

Usage: laching/tools/windows/smoke-package.ps1 -Package <path to .msix> [-Seconds 20] [-Hold 5] [-SideBySide] [-Keep]
       laching/tools/windows/smoke-package.ps1 -Package <path to .msix> -CheckOnly [-MaxMB 40]
       laching/tools/windows/smoke-package.ps1 -Package <.msix published with -p:ScreenshotMode=true> -Screenshots <folder>
                                               [-Language fr] [-ScreenshotNames all] [-SideBySide]

-CheckOnly installs nothing: it fails unless the package holds its executable, no runtimeconfig.json and no .NET
runtime (a Native AOT package needs none; a runtimeconfig.json means the packaging took the JIT build's files, and
coreclr.dll or System.Private.CoreLib.dll beside the executable that it packed the runtime and the assemblies the
executable already holds, which starts fine at two and a half times the size), and with -MaxMB unless the package is at
most that many MB (1 MB = 1048576 bytes, as the size it prints; store-release.ps1 and vm.sh smoke pass companion.json's
windows.release.maxMB), so whatever else grows a package (a folder of assets, a dependency's files) fails before an
app moves to it, not after an upload. No ceiling without it (or with 0).
Plain mode launches the app from Start, waits up to -Seconds for its window (onboarding, on a fresh install), then
-Hold seconds more, and fails unless it is still running with that window open and Windows logged no crash. Needs Developer Mode (the package is unsigned). Installs the Windows App
Runtime packages found next to the .msix (Dependencies\<arch>) when they're missing. Removes the test install afterwards
unless -Keep (for the hand checks a package needs: the startup task, a notification click after the app quit). Refuses
to touch a copy installed from the Store, so it never deletes real data; -SideBySide tests next to that copy instead, the
test install getting its own identity (the package name plus .SmokeTest) and its own toast activator class.
-Screenshots runs the app's screenshot run (ScreenshotCapture) in the installed package instead of starting it plainly:
every window in both themes, from the Native AOT build that ships with only screenshot mode compiled in (a Release
publish with -p:ScreenshotMode=true, the SCREENSHOTS constant every Debug build has). The run's settings arrive as
arguments (LACHING_SCREENSHOT_DIR=<folder> and so on), in -Language (en unless given), of -ScreenshotNames (the shots
whose names start with one of them, comma-separated; all unless given). A run that stopped early (it rendered nothing,
or the app left with an exit code) is launched once more in the same install, as screenshots.ps1 does a pass, and only
the second launch counts: what the first left (why it stopped, the shots it got to, its problems, the crash Windows
logged) is kept as first-attempt.txt next to the shots, and the output and the run's summary page on GitHub Actions say
a second attempt was needed. A launch that hangs for 10 minutes, or an app that never starts, isn't tried again. It
fails on a crash, when the run (the second one, after an early stop) renders nothing or stops before its end, or on a
problem it reports (problems.txt next to the shots: a window that didn't open, text that doesn't fit). The folder must
be outside AppData, where a packaged app's new files go to its own private copy.
store-release.ps1 runs every mode of it on the packages it builds.
#>
param(
    [Parameter(Mandatory)][string]$Package,
    [int]$Seconds = 20,
    [int]$Hold = 5,
    [switch]$SideBySide,
    [switch]$Keep,
    [switch]$CheckOnly,
    [double]$MaxMB = 0,
    [string]$Screenshots,
    [string]$Language = 'en',
    [string]$ScreenshotNames = 'all'
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
if ($MaxMB -lt 0) { throw "-MaxMB $MaxMB`: a package's ceiling in MB, or 0 for none." }
$Package = (Resolve-Path $Package).Path
if ($Screenshots) {
    $Screenshots = [IO.Path]::GetFullPath($Screenshots)
    foreach ($appData in $env:LOCALAPPDATA, $env:APPDATA) {
        if ($appData -and $Screenshots.StartsWith($appData.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw "-Screenshots $Screenshots is under $appData, where a packaged app writes to its own private copy: pick a folder outside AppData."
        }
    }
    # One argument on the app's command line: no spaces or quotes.
    if ($ScreenshotNames -notmatch '^[A-Za-z0-9._,-]+$') { throw "-ScreenshotNames $ScreenshotNames`: shot names and prefixes, comma-separated." }
}

function Read-Manifest([string]$path) {
    $zip = [IO.Compression.ZipFile]::OpenRead($path)
    try {
        $reader = New-Object IO.StreamReader($zip.GetEntry('AppxManifest.xml').Open())
        try { return [xml]$reader.ReadToEnd() } finally { $reader.Dispose() }
    } finally { $zip.Dispose() }
}

if ($CheckOnly) {
    $manifest = Read-Manifest $Package
    $exeName = ($manifest.Package.Applications.Application | Select-Object -First 1).Executable
    $zip = [IO.Compression.ZipFile]::OpenRead($Package)
    try { $names = @($zip.Entries | ForEach-Object { [Uri]::UnescapeDataString($_.FullName) }) } finally { $zip.Dispose() }
    if ($names -like '*.runtimeconfig.json') { throw "$(Split-Path $Package -Leaf) expects an installed .NET runtime (it holds a runtimeconfig.json)." }
    if ($names -notcontains $exeName) { throw "$(Split-Path $Package -Leaf) has no $exeName." }
    $runtime = @($names | Where-Object { (Split-Path $_ -Leaf) -in 'coreclr.dll', 'clrjit.dll', 'hostfxr.dll', 'hostpolicy.dll', 'System.Private.CoreLib.dll' })
    if ($runtime) { throw "$(Split-Path $Package -Leaf) carries the .NET runtime beside its native executable ($($runtime -join ', ')): the packaging didn't leave out what the executable already holds." }
    $bytes = (Get-Item $Package).Length
    if ($MaxMB -gt 0 -and $bytes -gt $MaxMB * 1MB) {
        # The bytes too: a package a few bytes over rounds to the ceiling's MB.
        $limit = [long][math]::Floor($MaxMB * 1MB)
        throw "$(Split-Path $Package -Leaf) is $([math]::Round($bytes / 1MB, 2)) MB ($bytes bytes), over its ceiling of $MaxMB MB ($limit bytes; -MaxMB, which a release takes from windows.release.maxMB): find what it gained before raising the ceiling."
    }
    "$(Split-Path $Package -Leaf): native, $($names.Count) files, $([math]::Round($bytes / 1MB, 1)) MB$(if ($MaxMB -gt 0) { " (ceiling $MaxMB MB)" })"
    return
}

# A loose layout of the package: everything but the signature files, which a registered folder can't have.
$layout = Join-Path ([IO.Path]::GetTempPath()) "companion-smoke-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
$zip = [IO.Compression.ZipFile]::OpenRead($Package)
try {
    foreach ($entry in $zip.Entries) {
        $name = [Uri]::UnescapeDataString($entry.FullName)
        if ($name -in 'AppxBlockMap.xml', 'AppxSignature.p7x', '[Content_Types].xml' -or $name.StartsWith('AppxMetadata/')) { continue }
        $target = Join-Path $layout $name
        New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $true)
    }
} finally { $zip.Dispose() }
$manifestPath = Join-Path $layout 'AppxManifest.xml'
if ($SideBySide) {
    # Two packages can't share a name or the toast activator's COM class, so the copy gets its own of both.
    $text = [IO.File]::ReadAllText($manifestPath)
    $original = ([xml]$text).Package.Identity.Name
    $text = $text.Replace("Name=`"$original`"", "Name=`"$original.SmokeTest`"")
    $clsid = [regex]::Match($text, 'ToastActivatorCLSID="([0-9A-Fa-f-]{36})"').Groups[1].Value
    if ($clsid) { $text = $text.Replace($clsid, [guid]::NewGuid().ToString().ToUpperInvariant()) }
    [IO.File]::WriteAllText($manifestPath, $text, (New-Object Text.UTF8Encoding($false)))
}
$manifest = [xml](Get-Content $manifestPath)
$identity = $manifest.Package.Identity.Name
$arch = $manifest.Package.Identity.ProcessorArchitecture
$application = $manifest.Package.Applications.Application | Select-Object -First 1
$exeName = $application.Executable
$processName = [IO.Path]::GetFileNameWithoutExtension($exeName)
if ($SideBySide -and $identity -ne "$original.SmokeTest") { throw "The package identity wasn't renamed ($identity)." }

$existing = Get-AppxPackage -Name $identity
if ($existing | Where-Object { -not $_.IsDevelopmentMode }) {
    throw "$identity is installed from the Store here; uninstall it first (this would delete its data), or pass -SideBySide."
}
if ($existing) { $existing | Remove-AppxPackage }

# The Windows App Runtime the package depends on, from the publish output next to it.
$dependencies = Get-ChildItem (Split-Path $Package) -Recurse -Filter *.msix -ErrorAction SilentlyContinue |
    Where-Object { $_.Directory.Name -eq $arch -and $_.Directory.Parent.Name -eq 'Dependencies' }
foreach ($dependency in $dependencies) {
    $needed = (Read-Manifest $dependency.FullName).Package.Identity
    $have = Get-AppxPackage -Name $needed.Name | Where-Object {
        "$($_.Architecture)" -eq $needed.ProcessorArchitecture -and [version]$_.Version -ge [version]$needed.Version }
    if (-not $have) { Add-AppxPackage $dependency.FullName }
}

# The app's process once it has started (15 seconds at most), from the installed package's executable.
function Wait-App {
    $deadline = (Get-Date).AddSeconds(15)
    while (-not ($found = Get-Process $processName -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) -and
        (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 250 }
    if (-not $found) { throw 'The app never started.' }
    $found | Select-Object -First 1
}

# The crashes of the app Windows logged in the Application log since $since, even when the process is already gone.
function Get-Crashes([datetime] $since) {
    @(Get-WinEvent -FilterHashtable @{ LogName = 'Application'; ProviderName = 'Application Error'; StartTime = $since } -ErrorAction SilentlyContinue |
            Where-Object { $_.Message -match [regex]::Escape($exeName) })
}

# One launch of the screenshot run in the installed package, into $Screenshots emptied of an earlier run's shots and
# problems: its process, once it has exited. The run quits by itself after the last shot; a crash ends it sooner. One
# that hangs is killed and stops everything.
function Invoke-ScreenshotRun {
    Get-ChildItem $Screenshots -Filter *.png | Remove-Item
    Remove-Item (Join-Path $Screenshots 'problems.txt') -ErrorAction SilentlyContinue
    # NAME="value" stays one argument, quotes removed, as Windows splits a command line.
    $null = Invoke-CommandInDesktopPackage -PackageFamilyName $installed.PackageFamilyName -AppId $application.Id -Command $exe `
        -Args "LACHING_SCREENSHOT_MODE=$ScreenshotNames LACHING_SCREENSHOT_DIR=`"$Screenshots`" LACHING_SCREENSHOT_LANGUAGE=$Language"
    $run = Wait-App
    $null = $run.Handle # held, so its exit code can be read once it has exited
    if (-not $run.WaitForExit(10 * 60 * 1000)) { $run.Kill(); throw 'The screenshot run hung for 10 minutes.' }
    $run
}

# Why a screenshot run stopped early, or nothing when it reached its end: it left no shot, or the app left with an exit
# code (it crashed or was closed partway; a run that finishes exits 0, whatever problems it reports).
function Get-EarlyStop($run) {
    $count = @(Get-ChildItem $Screenshots -Filter *.png).Count
    if ($count -eq 0) { "The screenshot run rendered nothing (exit code $($run.ExitCode))" }
    elseif ($run.ExitCode -ne 0) { "The app stopped before the end of the screenshot run (exit code $($run.ExitCode)) after $count shots" }
}

$failure = $null
$started = Get-Date
$exe = $null
try {
    Add-AppxPackage -Register $manifestPath
    $installed = Get-AppxPackage -Name $identity
    $exe = Join-Path $installed.InstallLocation $exeName
    if ($Screenshots) {
        New-Item -ItemType Directory -Force $Screenshots | Out-Null
        $kept = Join-Path $Screenshots 'first-attempt.txt'
        Remove-Item $kept -ErrorAction SilentlyContinue
        $process = Invoke-ScreenshotRun
        $why = Get-EarlyStop $process
        $again = $false
        if ($why) {
            # A run that stopped partway has come through the next launch with nothing changed, as screenshots.ps1's
            # passes have, so it gets one more launch in the same install, and only that one counts. What the first
            # left (why it stopped, the shots it got to, its problems, the crash Windows logged) is kept as
            # first-attempt.txt next to the shots, and said here and on the run's summary page on GitHub Actions. A
            # launch that hangs, or an app that never starts, has thrown above: neither is tried again.
            "$why ($Language): launching the app once more."
            $drawn = @(Get-ChildItem $Screenshots -Filter *.png | Sort-Object LastWriteTime | ForEach-Object { $_.Name })
            $theirs = Join-Path $Screenshots 'problems.txt'
            $crashes = Get-Crashes $started
            @(
                "$why."
                "Its shots, in the order drawn: $(if ($drawn.Count) { $drawn -join ', ' } else { 'none' })"
                if (Test-Path $theirs) { "Its problems:"; Get-Content $theirs -Encoding UTF8 | ForEach-Object { "  $_" } }
                if ($crashes) { "Windows logged a crash:"; $crashes[0].Message -split "`r?`n" | ForEach-Object { "  $_" } }
            ) | Set-Content $kept -Encoding UTF8
            $note = "The screenshot run needed a second attempt ($Language). $why."
            "$note What the first attempt left: $kept"
            if ($env:GITHUB_STEP_SUMMARY) {
                try { [IO.File]::AppendAllText($env:GITHUB_STEP_SUMMARY, "$note`n`n") } catch { Write-Warning "The run's summary page didn't take the note: $_" }
            }
            # The crash check below reads the second launch's crashes alone.
            $started = Get-Date
            $process = Invoke-ScreenshotRun
            $why = Get-EarlyStop $process
            $again = $true
        }
        if ($why) { $failure = "$why$(if ($again) { ', in the second attempt too' })." }
        else { "The screenshot run rendered $(@(Get-ChildItem $Screenshots -Filter *.png).Count) shots ($Language)." }
        $problems = Join-Path $Screenshots 'problems.txt'
        if (Test-Path $problems) {
            $failure = (@($failure) + "Problems ($Language):`n$((Get-Content -Encoding UTF8 $problems) -join "`n")" | Where-Object { $_ }) -join "`n"
        }
    }
    else {
        Start-Process "shell:AppsFolder\$($installed.PackageFamilyName)!$($application.Id)"
        $process = Wait-App
        # Polled rather than slept: an emulated x64 package gets a minute, but its window is up much sooner.
        $watch = [Diagnostics.Stopwatch]::StartNew()
        while (-not $process.HasExited -and $process.MainWindowHandle -eq 0 -and $watch.Elapsed.TotalSeconds -lt $Seconds) {
            Start-Sleep -Milliseconds 250
            $process.Refresh()
        }
        $opened = [math]::Round($watch.Elapsed.TotalSeconds, 1)
        if ($process.HasExited) { $failure = "The app quit after $opened seconds, before showing a window." }
        elseif ($process.MainWindowHandle -eq 0) { $failure = "The app is running but shows no window after $Seconds seconds." }
        else {
            # A short hold, so a crash right after the window opens still fails the check.
            Start-Sleep -Seconds $Hold
            $process.Refresh()
            if ($process.HasExited) { $failure = "The app quit $Hold seconds after opening its window." }
            elseif ($process.MainWindowHandle -eq 0) { $failure = "The app closed its window within $Hold seconds of opening it." }
            else { "Window after $opened seconds, still running $Hold seconds later: $($process.MainWindowTitle)" }
        }
    }

    $crashes = Get-Crashes $started
    if ($crashes) {
        $failure = (@($failure) + "Windows logged a crash:`n$($crashes[0].Message)" | Where-Object { $_ }) -join "`n"
    }
} finally {
    if (-not $Keep -or $failure) {
        Get-Process $processName -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$layout*" -or ($exe -and $_.Path -eq $exe) } | Stop-Process -Force
        Start-Sleep -Seconds 1
        Get-AppxPackage -Name $identity | Where-Object { $_.IsDevelopmentMode } | Remove-AppxPackage
        Remove-Item -Recurse -Force $layout -ErrorAction SilentlyContinue
    }
    else {
        "Kept installed from $layout (Settings > Apps to remove it, or run again without -Keep)."
    }
}
if ($failure) { throw $failure }
"$(Split-Path $Package -Leaf): passed."
