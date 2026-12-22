#!/usr/bin/env python3
"""Tests for tools/windows/: check-winui.py's rules (the collection expressions of CsWinRT1032 on a sample that
builds), assets.py's images from the fixture app's icon, smoke-package.ps1's package check and the PowerShell scripts
parsing (where PowerShell is installed), companion.targets as MSBuild XML, dotnet-sdk.ps1's answer and the workflows
that run it, check-sdk.py's answer on a self-hosted runner and the workflows asking it first, the app workflows
running dotnet in windows.dir, a Windows step with several dotnet commands running under bash (#332),
screenshots.ps1's second attempt of a pass that stopped early, read as text, and smoke-package.ps1's of a screenshot run
that stopped early, run with what it asks of Windows faked (#255)."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree
import zipfile
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows"))
import assets  # noqa: E402
from support import DOTNET_HOST, NO_SHEBANG, REPO, TOOLS, FixtureAppTestCase, fixture_app, git, search_path  # noqa: E402

WINDOWS = TOOLS / "windows"
CHECK_WINUI = WINDOWS / "check-winui.py"
CHECK_SDK = WINDOWS / "check-sdk.py"
POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")
PWSH = shutil.which("pwsh")
"""The shell of the workflows' `shell: pwsh` steps (ConvertFrom-Json -AsHashtable), which Windows PowerShell isn't."""
PIN = '{"sdk": {"version": "11.0.999", "rollForward": "disable"}}'
"""A windows/global.json pinning an SDK no machine has."""


def workflow_steps(name: str, job: str) -> list[dict[str, str]]:
    """The steps of `job` in Laching's workflow `name`, each its keys and values as written: a nested key as
    `with.<key>` or `env.<key>`, a block scalar (`run: |`) as its lines. Enough YAML for the workflows' block style, as
    Python comes with no parser."""
    lines = (REPO / ".github/workflows" / name).read_text("utf8").splitlines()
    steps: list[dict[str, str]] = []
    key, block = "", False
    for line in lines[lines.index("    steps:", lines.index(f"  {job}:")) + 1:]:
        indent = len(line) - len(line.lstrip())
        if line.strip() and indent <= 4:
            break
        if line.startswith("      - "):
            steps.append({})
            line, indent = " " * 8 + line[8:], 8
        if block and (indent > 8 or not line.strip()):
            steps[-1][key] += line[10:] + "\n"
        elif line.strip() and not line.lstrip().startswith("#"):
            name, _, value = line.strip().partition(":")
            if indent == 8:
                key, block = name, value.strip() == "|"
                steps[-1][key] = "" if block else value.strip()
            else:
                steps[-1][f"{key}.{name}"] = value.strip()
    return steps


def step(steps: list[dict[str, str]], **match: str) -> dict[str, str]:
    """The one step with each of `match`'s keys at that value."""
    found = [s for s in steps if all(s.get(key) == value for key, value in match.items())]
    assert len(found) == 1, (match, found)
    return found[0]


def expand(text: str, values: dict[str, str]) -> str:
    """`text` with each ${{ expression }} replaced by its value in `values`, as the runner does before a step runs."""
    return re.sub(r"\$\{\{\s*(.*?)\s*\}\}", lambda match: values[match.group(1)], text)


def outputs(path: Path) -> dict[str, str]:
    """A step's outputs, from the $GITHUB_OUTPUT file it wrote."""
    return dict(line.split("=", 1) for line in path.read_text("utf-8-sig").splitlines() if line)


def icon_png(path: Path, size: int, margin: int, rgba=(200, 30, 40, 255)) -> None:
    """A square icon: an opaque block with a transparent `margin` around it, as a Mac app icon leaves."""
    inside = range(margin, size - margin)
    raw = b"".join(
        b"\x00" + b"".join(bytes(rgba) if x in inside and y in inside else b"\0\0\0\0" for x in range(size))
        for y in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


# Collection expressions as check-winui.py reads them: `// 1032` ends each line the Native AOT publish of a WinUI
# project reports (CsWinRT1032), and every other line is one the rule must leave alone. The two files build as they
# are (a net11.0 library with implicit usings, Proj referencing Lib).
LIBRARY = """\
namespace Lib;

public sealed record Pack(string Name, IReadOnlyList<string> Moves);

public static class Library
{
    public static void Show(int count, IReadOnlyList<string> names) { }
    public static void Either(IReadOnlyList<string> names) { }
    public static void Either(List<string> names) { }
    public static bool Among(this string word, IEnumerable<string> words) => words.Contains(word);
}

public static class Formats
{
    public static string List(IReadOnlyList<string> items) => string.Join(", ", items);
}
"""
SHAPES = """\
using Lib;

namespace Proj.Views;

public sealed class Shapes
{
    private static readonly IReadOnlyList<int> Sizes = [20, 30]; // 1032
    private static readonly IReadOnlyList<int> None = [];
    private static readonly IList<int> Listed = [1, 2];
    private static readonly ICollection<int> Gathered = [1, 2];
    private static readonly List<int> Made = [1, 2];
    private static readonly int[] Plain = [1, 2];
    private readonly Dictionary<string, int[]> _byName = new() { ["a"] = [1] };
    private IReadOnlyCollection<string> _names = new List<string>();
    private IEnumerable<string>? _later;

    public IReadOnlyList<string> Tags { get; } = ["a"]; // 1032
    public IEnumerable<char> Letters => ['a']; // 1032
    public IReadOnlyList<string> Same => [.. _names]; // 1032
    public IList<string> Fine => ["a"];
    public IReadOnlyCollection<string> Read
    {
        get { return ["a"]; } // 1032
    }

    public Shapes(bool dark, List<string> named, IReadOnlyList<string>? given)
    {
        _names = ["x", "y"]; // 1032
        _later ??= ["z"]; // 1032
        IReadOnlyList<string> themes = dark ? ["dark"] : ["light"]; // 1032
        IReadOnlyList<string> kept = named.Count > 0 ? named : ["light", "dark"];
        IReadOnlyList<string> other = given ?? ["a"];
        Take(["a"]); // 1032
        Take(names: ["a"], count: 2); // 1032
        Library.Show(1, ["a"]); // 1032
        Library.Either(["a"]);
        _ = "a".Among(["a", "b"]); // 1032
        Pack pack = new("Core", ["plank"]); // 1032
        var made = new Pack("Core", ["plank"]); // 1032
        Later(() => ["a"]); // 1032
        var holder = new Holder { Tags = ["a"] };
        int[] numbers = [1, 2];
        _ = numbers[0] + Sizes[1] + None.Count + Listed.Count + Gathered.Count + Made.Count + Plain.Length + _byName.Count;
        _names = ["quiet"]; // winui-check: ok, the debug window alone
        _ = (themes, kept, other, pack, made, holder);
    }

    private static void Take(IReadOnlyList<string> names, int count = 1) { }
    private static void Later(Func<IEnumerable<string>> make) { }

    public IReadOnlyList<string> Pick(int kind)
    {
        if (kind == 0)
        {
            return ["zero"]; // 1032
        }
        try
        {
            return Load();
        }
        catch (InvalidOperationException)
        {
            return ["failed"]; // 1032
        }
    }

    public IReadOnlyList<string> Kind(int kind) => kind switch
    {
        0 => ["zero"], // 1032
        1 => throw new ArgumentException("one"),
        _ => [],
    };

    public IReadOnlyList<string> Beside(int kind) => kind switch
    {
        0 => ["zero"],
        _ => Load(),
    };

    public async Task<IReadOnlyList<string>> LoadAsync()
    {
        await Task.Yield();
        return ["a"]; // 1032
    }

    public IEnumerable<int[]> Each()
    {
        yield return [1];
    }

    private List<string> Load() => ["a"];

    public Shapes? Next { get; set; }

    private void Add(IReadOnlyList<int> items) { }

    // A method reached through its receiver's type: List<T>.Add and List<T>'s constructor are not the ones declared
    // here, and what Make() gives isn't read.
    private void Receivers(Shapes peer, List<int[]> arrays, IReadOnlyList<string> names)
    {
        arrays.Add([1, 2]);
        _ = new List<string>([.. names]);
        peer.Add([1]); // 1032
        this.Add([2]); // 1032
        Add([3]); // 1032
        peer.Next!.Add([4]); // 1032
        var copy = new Shapes(false, [], null);
        copy.Next?.Add([5]); // 1032
        Make().Add([6]);
        _ = Formats.List(["a"]); // 1032
    }

    private static Shapes Make() => new(false, [], null);

    private sealed class Holder
    {
        public List<string> Tags { get; set; } = [];
    }
}
"""
REFERENCE = '<Project>\n  <ItemGroup>\n    <ProjectReference Include="..\\Lib\\Lib.csproj" />\n  </ItemGroup>\n</Project>\n'


class CheckWinUITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def lint(self, *paths: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(CHECK_WINUI), *map(str, paths)],
                              capture_output=True, encoding="utf8")

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf8")
        return path

    def test_untyped_xaml_casts(self):
        for line in (
            "var s = (Style)Application.Current.Resources[\"Card\"];",
            "var p = GetTemplateChild(\"Part\") as Border;",
            "if (VisualTreeHelper.GetParent(e) is Grid g) {}",
            "if (window.AppWindow.Presenter is OverlappedPresenter p) {}",
            "var b = (Brush)e.NewValue;",
            "var f = (FontFamily?)GetValue(FontProperty);",
        ):
            with self.subTest(line=line):
                done = self.lint(self.write("A.cs", line + "\n"))
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn("XamlCast", done.stdout)

    def test_fine_csharp(self):
        path = self.write("B.cs", "\n".join((
            "var s = XamlCast.As<Style>(Application.Current.Resources[\"Card\"]);",
            "if (GetTemplateChild(\"Part\") is null) return;",
            "var n = (double)e.NewValue;",
            "var b = (Brush)e.NewValue; // winui-check: ok, set in code to a SolidColorBrush",
        )))
        done = self.lint(path)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("ok: 1 WinUI files", done.stdout)

    def test_object_parameter_casts(self):
        """A parameter declared `object` tested or cast for a WinRT class: CompositionTarget.Rendering's argument froze
        an app's animations in its Store build."""
        path = self.write("Handlers.cs", "\n".join((
            "public sealed class Handlers",
            "{",
            "    void OnRendering(object? sender, object e)",
            "    {",
            "        if (e is not RenderingEventArgs args) return;",  # 5
            "    }",
            "    void OnOpening(object sender, object e) => (sender as MenuFlyout)?.Hide();",  # 7
            "    void OnSizeChanged(object sender, SizeChangedEventArgs e)",
            "    {",
            "        var border = (Border)sender;",  # 10
            "        var width = ((Microsoft.UI.Xaml.Controls.Grid?)sender).Width;",  # 11
            "        var size = e.NewSize;",
            "    }",
            "    void Hook() => Loaded += (object s, RoutedEventArgs e) => { if (s is FrameworkElement f) f.Width = 1; };",  # 14
            "    public Handlers(object value) : base() { _ = value as Brush; }",  # 15
            "}",
        )))
        done = self.lint(path)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertEqual([int(n) for n in re.findall(r"Handlers\.cs:(\d+):", done.stdout)], [5, 7, 10, 11, 14, 15])
        self.assertIn("type-tests e, a parameter declared object, as RenderingEventArgs", done.stdout)
        self.assertIn("casts sender, a parameter declared object, to Border", done.stdout)
        self.assertIn("use XamlCast.As<T> or leave it unread", done.stdout)

    def test_object_parameters_left_alone(self):
        """A handler that doesn't read its `object` argument or goes through XamlCast.As, a converter testing for
        managed types, WinRT values and the app's own types, and a lambda that declares the name again all pass."""
        path = self.write("Fine.cs", "\n".join((
            "public enum Mode { One, Two }",
            "public sealed class Model { }",
            "public sealed class Fine",
            "{",
            "    void OnRendering(object? sender, object e)",
            "    {",
            "        if (Stopwatch.GetElapsedTime(started) < FrameInterval) return;",
            "        // if (e is RenderingEventArgs args) return;",
            "        var said = \"e is RenderingEventArgs\";",
            "    }",
            "    void OnFrame(object? sender, object e)",
            "    {",
            "        if (XamlCast.As<RenderingEventArgs>(e) is not { } args) return;",
            "    }",
            "    object Convert(object value, Type targetType, object parameter, string language)",
            "    {",
            "        if (value is string text) return text.ToUpperInvariant();",
            "        if (value is null || value is int or long) return value;",
            "        if (value is Visibility.Visible || value is Thickness) return true;",
            "        if (value is Mode mode || value is Model model) return mode;",
            "        if (parameter is System.Uri uri || value is IEnumerable<string> list) return uri;",
            "        var count = (int)value + (int?)parameter ?? 0;",
            "        if (ready) value = null;",
            "        return (Brush)value; // winui-check: ok, a SolidColorBrush the app made in code",
            "    }",
            "    static T? As<T>(object? value) where T : class => value is T typed ? typed : null;",
            "    void Run(object e)",
            "    {",
            "        Each(e => e is RenderingEventArgs);",
            "        Each((s, e) => e as Border);",
            "        if (e is InvalidOperationException failed) throw failed;",
            "    }",
            "    void OnSizeChanged(object sender, SizeChangedEventArgs e) => Resize(e.NewSize);",
            "}",
        )))
        done = self.lint(path)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("ok: 1 WinUI files", done.stdout)

    def collection_expressions(self, project: str, *paths: str) -> tuple[list[int], str]:
        """The lines of Shapes.cs that the rule reports, checking `paths` of a Proj with this project file."""
        self.write("Lib/Lib.csproj", "<Project />\n")
        self.write("Lib/Library.cs", LIBRARY)
        self.write("Proj/Proj.csproj", project)
        self.write("Proj/Views/Shapes.cs", SHAPES)
        done = self.lint(*(self.root / path for path in paths))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        lines = [int(number) for number in re.findall(r"Shapes\.cs:(\d+): a collection expression for ", done.stdout)]
        self.assertIn(f"\n{len(lines)} WinUI problem(s)", done.stdout)
        return lines, done.stdout

    def test_a_collection_expression_for_a_read_only_list_interface(self):
        marked = [number for number, line in enumerate(SHAPES.splitlines(), 1) if line.endswith("// 1032")]
        self.assertEqual(len(marked), 25)
        for paths in (("Proj",), ("Proj/Views/Shapes.cs",)):  # the app's folder, and one changed file as verify.sh passes it
            with self.subTest(paths=paths):
                lines, said = self.collection_expressions(REFERENCE, *paths)
                self.assertEqual(lines, marked)
        for words in (
            "Shapes.cs:7: a collection expression for IReadOnlyList<int> has no class of its own under Native AOT "
            "(CsWinRT1032); build an array or a List\n    private static readonly IReadOnlyList<int> Sizes = [20, 30]; // 1032\n",
            "Shapes.cs:18: a collection expression for IEnumerable<char> has",
            "Shapes.cs:23: a collection expression for IReadOnlyCollection<string> has",
            "Shapes.cs:83: a collection expression for Task<IReadOnlyList<string>> has",
        ):
            self.assertIn(words, said)

    def test_an_argument_is_read_from_what_the_project_and_its_references_declare(self):
        # Without the reference nothing says what Library.Show, Among, Pack and Formats.List take, so those calls
        # aren't reported.
        elsewhere = [number for number, line in enumerate(SHAPES.splitlines(), 1)
                     if line.endswith("// 1032") and re.search(r"Library\.|\.Among\(|\bPack\b|Formats\.", line)]
        self.assertEqual(len(elsewhere), 5)
        with_it, _ = self.collection_expressions(REFERENCE, "Proj")
        without, _ = self.collection_expressions("<Project />\n", "Proj")
        self.assertEqual(sorted(set(with_it) - set(without)), elsewhere)
        self.assertFalse(set(without) - set(with_it))

    def test_a_line_is_what_ends_at_a_newline(self):
        # A form feed in a comment ends no line for the compiler, nor for the numbers and the quoted lines
        # (str.splitlines() breaks there).
        done = self.lint(self.write("Odd.cs", "// a\fb c\nvar s = (Style)Application.Current.Resources[\"Card\"];\n"
                                              "IReadOnlyList<int> sizes = [1, 2];\n"))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("Odd.cs:2: casts an untyped XAML object; use XamlCast.As<T>\n"
                      "    var s = (Style)Application.Current.Resources[\"Card\"];\n", done.stdout)
        self.assertIn("Odd.cs:3: a collection expression for IReadOnlyList<int> has no class of its own under Native AOT "
                      "(CsWinRT1032); build an array or a List\n    IReadOnlyList<int> sizes = [1, 2];\n", done.stdout)

    def test_xaml_rules(self):
        for line, words in (
            ('<Setter Property="Data" Value="M0,0 L1,1" />', "set it on each element"),
            ('<Setter Property="Shapes.StrokeDashArray" Value="2 2" />', "set it on each element"),
            ('<Grid x:Name="Language" />', "hides FrameworkElement.Language"),
            ('<Border Margin="{x:Bind local:Inset.Of(Model, 12)}" />', "WMC9999"),
            ('<Border Margin="{x:Bind Inset(-0.5)}" />', "WMC9999"),
        ):
            with self.subTest(line=line):
                done = self.lint(self.write("Proj/Views/A.xaml", line + "\n"))
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn(words, done.stdout)
        fine = self.write("Proj/Views/B.xaml", '<Border Margin="{x:Bind local:Inset.Card}" Tag="{x:Bind Name(Model)}" />\n')
        self.assertEqual(self.lint(fine).returncode, 0)

    def test_xbind_distinguishes_numbers_from_quoted_text(self):
        labels = self.write("Proj/Views/Labels.xaml", """<TextBlock Text="{x:Bind local:Labels.Get('Last 7 days')}" />
<TextBlock Text="{x:Bind Label(Model, '1, 2 (3)')}" />
<TextBlock Text="{x:Bind Label('12')}" />
<TextBlock Text="{x:Bind Label('Count (by day)', -0.5)}" />
<TextBlock Text="{x:Bind Label('12')}" Tag="{x:Bind Inset(8)}" />
<TextBlock Text="{x:Bind Label('Don^'t count 8')}" />
<TextBlock Text="{x:Bind Label('Don^'t', 8)}" />
<TextBlock Text="{x:Bind Label('It^'s 12 (today)', 'Next 2', -3)}" />
""")
        done = self.lint(labels)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(done.stdout.count("WMC9999"), 4, done.stdout)
        for line in (4, 5, 7, 8):
            self.assertIn(f"Labels.xaml:{line}:", done.stdout)

    def test_the_app_xaml_sits_next_to_the_project(self):
        app = '<shell:CompanionApp x:Class="Fixture.App" xmlns:shell="using:Laching.Windows.Companion">\n</shell:CompanionApp>\n'
        self.write("Proj/Proj.csproj", "<Project />\n")
        nested = self.write("Proj/App/App.xaml", app)
        done = self.lint(nested)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("must sit next to the project file", done.stdout)
        self.assertEqual(self.lint(self.write("Proj/App.xaml", app)).returncode, 0)

    def test_a_folder_skips_build_output_and_no_arguments_read_companion_json(self):
        self.write("Proj/Views/A.cs", "var x = 1;\n")
        self.write("Proj/obj/Generated.cs", "var s = (Style)Resources[\"x\"];\n")
        done = self.lint(self.root / "Proj")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("ok: 1 WinUI files", done.stdout)
        with fixture_app() as app:
            bad = app / "windows/Fixture.App/Views/Home.cs"
            bad.parent.mkdir(parents=True)
            bad.write_text("var s = (Style)Resources[\"x\"];\n", "utf8")
            done = subprocess.run([sys.executable, str(CHECK_WINUI)], capture_output=True, encoding="utf8", cwd=app)
            self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
            self.assertIn("Home.cs:1", done.stdout)


class AssetsTests(unittest.TestCase):
    def run_assets(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = assets.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def test_the_set_from_the_icon_and_the_check(self):
        with fixture_app() as root:
            icon_png(root / "macos/Fixture/Resources/AppIcon.png", 96, margin=16)
            icon_png(root / "macos/Fixture/Resources/AppIcon-Dev.png", 96, margin=16, rgba=(30, 30, 200, 255))
            code, said = self.run_assets("--check")
            self.assertEqual(code, 1, "nothing written yet")
            self.assertIn("StoreLogo.scale-100.png", said)

            self.assertEqual(self.run_assets()[0], 0)
            out = root / "windows/Fixture.App/Assets"
            names = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
            self.assertIn("Square44x44Logo.targetsize-24_altform-unplated.png", names)
            self.assertIn("Wide310x150Logo.scale-200.png", names)
            self.assertIn("Dev/AppIcon.ico", names)
            self.assertEqual(len(names), 22)

            # The trimmed icon fills a plain logo edge to edge; the wide one is centred with clear sides.
            small = assets.read_png(out / "Square44x44Logo.targetsize-16.png")
            self.assertEqual((small.width, small.height), (16, 16))
            self.assertGreater(small.pixels[3], 250, "the corner is drawn: the margin was trimmed")
            wide = assets.read_png(out / "Wide310x150Logo.scale-100.png")
            self.assertEqual((wide.width, wide.height), (310, 150))
            self.assertEqual(wide.pixels[3], 0)
            middle = 4 * (75 * 310 + 155)
            self.assertGreater(wide.pixels[middle + 3], 250)

            ico = (out / "AppIcon.ico").read_bytes()
            _, kind, count = struct.unpack("<HHH", ico[:6])
            self.assertEqual((kind, count), (1, len(assets.ICO_SIZES)))
            sides = [ico[6 + 16 * i] or 256 for i in range(count)]
            self.assertEqual(sides, assets.ICO_SIZES)
            self.assertNotEqual(ico, (out / "Dev/AppIcon.ico").read_bytes())

            self.assertEqual(self.run_assets("--check")[0], 0)
            (out / "StoreLogo.scale-200.png").write_bytes(b"changed")
            code, said = self.run_assets("--check")
            self.assertEqual(code, 1)
            self.assertIn("StoreLogo.scale-200.png", said)
            self.assertNotIn("StoreLogo.scale-100.png", said)

    def test_needs_the_section(self):
        with fixture_app() as root:
            config = root / "companion.json"
            data = json.loads(config.read_text("utf8"))
            del data["windows"]["assets"]
            config.write_text(json.dumps(data), "utf8")
            code, said = self.run_assets()
            self.assertEqual(code, 1)
            self.assertIn("no windows.assets", said)


class TargetsTests(unittest.TestCase):
    def test_companion_targets_is_msbuild(self):
        project = ElementTree.parse(WINDOWS / "companion.targets").getroot()
        self.assertEqual(project.tag, "Project")
        targets = {t.get("Name") for t in project.iter("Target")}
        self.assertIn("CompanionRemoveRuntimeFilesFromNativePackage", targets)
        self.assertIn("CompanionKeepVoiceOutOfPri", targets)

    def test_a_native_package_leaves_out_what_the_executable_holds(self):
        # The .NET 11 SDK's two lists (the runtime pack's files, the assemblies compiled in), which MSIX tooling before
        # 1.7.261102100 doesn't read.
        project = ElementTree.parse(WINDOWS / "companion.targets").getroot()
        target = next(t for t in project.iter("Target") if t.get("Name") == "CompanionRemoveRuntimeFilesFromNativePackage")
        removed = {item.get("Remove") for item in target.iter("PackagingOutputs")}
        self.assertLessEqual({"@(_RuntimePackFilesToSkipPublish)", "@(_IlcManagedInputAssemblies)"}, removed)


class DotnetSdkTests(unittest.TestCase):
    # The check exists once: every workflow that sets up .NET on a GitHub-hosted Windows runner asks the script first,
    # but the Store release, whose Native AOT package ships the SDK's runtime.
    def test_the_workflows_run_the_one_check(self):
        workflows = REPO / ".github/workflows"
        for name, run in (("dotnet.yml", "pwsh tools/windows/dotnet-sdk.ps1\n"),
                          ("web.yml", "pwsh ../tools/windows/dotnet-sdk.ps1\n"),
                          ("release.yml", "pwsh tools/windows/dotnet-sdk.ps1\n"),
                          # By its full path, as it runs in windows.dir. A Laching without the script falls through to
                          # setup-dotnet; the input never reaches run.
                          ("windows-app.yml", "|\n          $script = Join-Path $env:GITHUB_WORKSPACE "
                           "\"$env:LACHING_PATH/tools/windows/dotnet-sdk.ps1\"\n"
                           "          if (Test-Path $script) { pwsh $script } else {")):
            with self.subTest(workflow=name):
                text = (workflows / name).read_text("utf8")
                self.assertIn("        id: sdk\n", text)
                self.assertIn(f"        run: {run}", text)
                self.assertIn("steps.sdk.outputs.use != 'true'", text)
        release = (workflows / "windows-release.yml").read_text("utf8")
        self.assertNotIn("id: sdk", release)
        self.assertIn("      - uses: actions/setup-dotnet@v6\n        if: inputs.hosted\n", release)
        for workflow in sorted(workflows.glob("*.yml")):
            with self.subTest(copy=workflow.name):
                self.assertNotIn("releases-index", workflow.read_text("utf8"))


class WindowsStepShellTests(unittest.TestCase):
    def test_a_step_running_several_dotnet_commands_on_windows_stops_at_the_first_failure(self):
        # PowerShell, a Windows job's default shell, ends a step with the last native command's exit code only: a
        # failing dotnet test followed by a passing one left the job green (#332). Bash runs with -e and stops there.
        found = 0
        for workflow in sorted((REPO / ".github/workflows").glob("*.yml")):
            lines = workflow.read_text("utf8").splitlines()
            if "jobs:" not in lines:
                continue
            jobs = [line[2:-1] for line in lines[lines.index("jobs:") + 1:] if re.fullmatch(r"  [\w-]+:", line)]
            for job in jobs:
                start = lines.index(f"  {job}:")
                head = lines[start:lines.index("    steps:", start)]
                if not any(line.startswith("    runs-on:") and "windows" in line for line in head):
                    continue
                default = "bash" if "    defaults:\n      run:\n        shell: bash" in "\n".join(head) else "pwsh"
                for each in workflow_steps(workflow.name, job):
                    commands = [line for line in each.get("run", "").splitlines() if line.startswith("dotnet ")]
                    if len(commands) > 1:
                        found += 1
                        with self.subTest(workflow=workflow.name, job=job, step=each.get("name")):
                            self.assertEqual(each.get("shell", default), "bash")
        self.assertGreater(found, 0, "dotnet.yml's windows job runs several dotnet commands in a step")


@unittest.skipIf(os.name == "nt", NO_SHEBANG)
class CheckSdkTests(FixtureAppTestCase):
    """check-sdk.py in the fixture app, whose one Windows project targets net11.0, on a machine whose dotnet is support's
    DOTNET_HOST with one SDK installed."""

    def setUp(self):
        super().setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.bin = Path(temp.name)

    def check(self, sdk: str | None, actions: str = "") -> subprocess.CompletedProcess:
        """The check with this SDK as the machine's only one; None: no dotnet on PATH at all."""
        if sdk:
            (self.bin / "dotnet").write_text("#!/bin/sh\n" + DOTNET_HOST, "utf8")
            (self.bin / "dotnet").chmod(0o755)
        env = {**os.environ, "PATH": search_path(self.bin) if sdk else str(self.bin), "FAKE_SDK": sdk or "",
               "GITHUB_ACTIONS": actions}
        return subprocess.run([sys.executable, str(CHECK_SDK)], cwd=self.root, env=env, capture_output=True, encoding="utf8")

    def test_an_sdk_as_new_as_the_target_framework_passes(self):
        for sdk in ("11.0.100", "11.0.402", "12.0.100-preview.1.26070.3"):
            with self.subTest(sdk=sdk):
                done = self.check(sdk)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, f"ok: the .NET SDK {sdk} builds net11.0\n", ""))
        (self.root / "windows/global.json").write_text(PIN.replace("11.0.999", "11.0.100"), "utf8")
        done = self.check("11.0.100")
        self.assertEqual((done.returncode, done.stdout),
                         (0, "ok: the .NET SDK 11.0.100 builds net11.0 (windows/global.json picks it)\n"), done.stderr)

    def test_an_older_sdk_fails_with_the_fix_in_the_message(self):
        said = ("The .NET SDK here is 10.0.203 and windows/Fixture.Core/Fixture.Core.csproj targets net11.0 "
                "(the build stops at NETSDK1045): update the runner's SDK to 11.0.")
        done = self.check("10.0.203")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (1, "", f"error: {said}\n"))
        done = self.check("10.0.203", actions="true")  # an annotation on the run's page
        self.assertEqual((done.returncode, done.stdout, done.stderr), (1, f"::error::{said}\n", ""))

    def test_a_pin_that_no_installed_sdk_meets_fails_with_the_pinned_version(self):
        (self.root / "windows/global.json").write_text(PIN, "utf8")
        done = self.check("11.0.100")
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertEqual(done.stderr, "error: No installed .NET SDK meets windows/global.json (11.0.999, rollForward disable); "
                                      "this machine has 11.0.100: update the runner's SDK to 11.0.999. "
                                      "dotnet says: A compatible .NET SDK was not found.\n")

    def test_no_dotnet_at_all(self):
        done = self.check(None)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertRegex(done.stderr, r"^error: dotnet doesn't start here \(.+\): update the runner's SDK to 11\.0\.\n$")

    def test_the_newest_target_framework_of_the_projects_counts(self):
        windows = self.root / "windows"
        (windows / "Directory.Build.props").write_text(
            "<Project>\n  <PropertyGroup>\n    <!-- <TargetFramework>net14.0</TargetFramework> -->\n"
            "    <TargetFramework Condition=\"'$(TargetFramework)' == ''\">net11.0</TargetFramework>\n"
            "  </PropertyGroup>\n</Project>\n", "utf8")
        app = windows / "Fixture.App"
        (app / "obj").mkdir(parents=True)
        (app / "obj/Generated.props").write_text("<Project><PropertyGroup><TargetFramework>net13.0</TargetFramework></PropertyGroup></Project>\n", "utf8")
        (app / "Fixture.App.csproj").write_text(
            "<Project>\n  <PropertyGroup>\n"
            "    <TargetFrameworks>netstandard2.0; net12.0-windows10.0.26100.0;net48</TargetFrameworks>\n"
            "  </PropertyGroup>\n</Project>\n", "utf8")
        done = self.check("11.0.402")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("The .NET SDK here is 11.0.402 and windows/Fixture.App/Fixture.App.csproj targets net12.0 ", done.stderr)
        self.assertIn(": update the runner's SDK to 12.0.\n", done.stderr)
        self.assertEqual(self.check("12.0.100").returncode, 0)

    def test_the_first_job_asks_on_a_self_hosted_runner_before_anything_builds(self):
        # The first job of each workflow, and in it before the first step that runs dotnet or a tool that builds. A
        # release's package jobs ask again, right after the checkout: each may land on another runner with the labels.
        release = 'python "${{ inputs.laching-path }}/tools/windows/check-sdk.py"'
        for name, job, run, builds, mentions in (
            ("windows-app.yml", "app", 'python "${{ inputs.laching-path }}/tools/windows/check-sdk.py"', "WinUI traps", 2),
            ("windows-core.yml", "test", 'python3 "./$LACHING_PATH/tools/windows/check-sdk.py"', "Check strings and phrase keys", 2),
            ("windows-release.yml", "version", release, "Read the package version (and refuse one released before)", 3),
            ("windows-release.yml", "package", release, "The app's global.json", 3),
        ):
            with self.subTest(workflow=name, job=job):
                text = (REPO / ".github/workflows" / name).read_text("utf8")
                self.assertEqual(re.search(r"^jobs:\n  ([\w-]+):$", text, re.M).group(1), "version" if job == "package" else job)
                self.assertEqual(text.count("check-sdk.py"), mentions, "its comment and a step a job")
                if job == "package":
                    steps = workflow_steps(name, job)
                    self.assertEqual(steps.index(step(steps, run=run)) - 1,
                                     steps.index(step(steps, name="Check out ${{ inputs.laching-path }}/")))
                steps = workflow_steps(name, job)
                check = step(steps, run=run)
                self.assertEqual(check["if"], "${{ !inputs.hosted }}", "setup-dotnet installs the SDK on GitHub's runners")
                self.assertEqual(steps.index(check) + 1, steps.index(step(steps, name=builds)))
                later = [s.get("name", s.get("uses")) for s in steps[steps.index(check):]
                         if s is not check and re.search(r"\bdotnet (?!--version)|store-release|ci-package|ci-windows-core\.py\" (?!pins)", s.get("run", ""))]
                earlier = [s.get("name", s.get("uses")) for s in steps[:steps.index(check)]
                           if re.search(r"^dotnet |store-release|ci-package|ci-windows-core\.py\" (?!pins)", s.get("run", ""), re.M)]
                self.assertEqual(earlier, [], "nothing builds before the check")
                self.assertTrue(later or job == "version", "what builds comes after it")


class AppWorkflowTests(unittest.TestCase):
    """The app workflows ask for the SDK, and run dotnet, in the app's windows.dir: the .NET host takes the SDK from the
    global.json nearest its working folder, never the project's, so there the app's windows/global.json picks it (and
    refuses to run without it), and setup-dotnet installs the SDK it pins. Their pwsh steps run in PowerShellTests."""

    def test_setup_dotnet_installs_the_sdk_windows_dir_pins(self):
        for name, job in (("windows-app.yml", "app"), ("windows-core.yml", "test"), ("windows-release.yml", "package")):
            with self.subTest(workflow=name):
                steps = workflow_steps(name, job)
                setup = step(steps, uses="actions/setup-dotnet@v6")
                self.assertLess(steps.index(step(steps, id="app")), steps.index(setup), "its global.json found first")
                self.assertEqual(setup["with.global-json-file"], "${{ steps.app.outputs.global-json }}")
                self.assertEqual(setup["with.dotnet-version"], '"11.0.x"', "beside the newest .NET 11")

    def test_covering_maps_each_workflow_to_these_tests(self):
        # covering.py's map: a workflow these tests read or run names them, not every test or none. Whether a changed
        # workflow reaches the tools tests at all (verify.sh's tools= pattern and tools.yml's paths) is
        # test_covering.test_every_file_mapped_outside_tools_reaches_the_tools_tests.
        import covering

        for name in ("windows-app.yml", "windows-release.yml", "windows-core.yml"):
            with self.subTest(workflow=name):
                self.assertIn("test_windows", covering.covering([f".github/workflows/{name}"]) or [])

    def test_windows_app_asks_and_tests_in_windows_dir(self):
        steps = workflow_steps("windows-app.yml", "app")
        settings, sdk = step(steps, id="app"), step(steps, id="sdk")
        self.assertLess(steps.index(settings), steps.index(sdk), "the settings name the folder the SDK is asked in")
        self.assertEqual(sdk["working-directory"], "${{ steps.app.outputs.windows-dir }}")
        tests = [s for s in steps if s.get("run", "").startswith("dotnet ")]
        self.assertEqual([s["name"] for s in tests], ["Core tests on Windows", "Model tests on Windows"])
        for test in tests:
            with self.subTest(step=test["name"]):
                self.assertEqual(test["working-directory"], "${{ steps.app.outputs.windows-dir }}")

    @unittest.skipIf(os.name == "nt", "the step runs on GitHub's Linux runner")
    def test_windows_core_finds_the_global_json_in_windows_dir(self):
        run = step(workflow_steps("windows-core.yml", "test"), id="app")["run"]
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            # python3 is the tests' own Python, not an older one on PATH.
            (folder / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', "utf8")
            (folder / "python3").chmod(0o755)
            (folder / "step.sh").write_text(run, "utf8")
            output = folder / "output"
            env = {**os.environ, "PATH": search_path(folder), "COMPANION_ROOT": str(root),
                   "LACHING_PATH": os.path.relpath(REPO, root), "GITHUB_OUTPUT": str(output)}

            def look() -> subprocess.CompletedProcess:
                output.write_text("")
                return subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", str(folder / "step.sh")],
                                      cwd=root, env=env, capture_output=True, text=True)

            done = look()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(outputs(output), {}, "no global.json: the newest .NET 11 alone")
            (root / "windows" / "global.json").write_text(PIN, "utf8")
            done = look()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(outputs(output), {"global-json": "windows/global.json"})

            config = root / "companion.json"
            text = config.read_text("utf8")
            for edit, said in (('"dir": "win", ', "companion.json's windows.dir is win, which isn't a folder."),
                               ("", "companion.json has no windows.dir, or couldn't be read (see above)."),
                               ('"dir": "windows", "unknown": 1, ',
                                "companion.json has no windows.dir, or couldn't be read (see above).")):
                with self.subTest(edit=edit):
                    config.write_text(text.replace('"dir": "windows", ', edit), "utf8")
                    done = look()
                    self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                    self.assertIn(f"::error::{said}", done.stdout)


class ScreenshotRetryTests(unittest.TestCase):
    """screenshots.ps1 launches a pass that stopped early once more. Read as text: the run itself needs Windows and
    the app, so these hold the shape of it (one more launch, never a loop; what counts as stopping early; what is kept
    and said), and test_the_scripts_parse reads the script where PowerShell is installed."""

    @classmethod
    def setUpClass(cls):
        cls.text = (WINDOWS / "screenshots.ps1").read_text("utf8")
        # The code alone: no comment line, and nothing of the help above param(.
        cls.code = "\n".join(line for line in cls.text[cls.text.index("\nparam("):].splitlines()
                             if not line.lstrip().startswith("#"))

    def function(self, name: str) -> str:
        """A function of the script, from its name to the closing brace in the first column."""
        start = self.code.index(f"\nfunction {name}(")
        return self.code[start:self.code.index("\n}", start)]

    def test_a_pass_that_stopped_early_is_launched_once_more(self):
        once = self.function("Invoke-Pass")
        self.assertEqual(once.count("Invoke-Run "), 2, "a launch and one more")
        first, second = (match.start() for match in re.finditer("Invoke-Run ", once))
        fine = once.index("if (-not $why) { return $launch }")
        self.assertTrue(first < once.index("$why = Get-EarlyStop $launch") < fine < second, "only after an early stop")
        self.assertIn('$again = Invoke-Run "$into-retry" $languages', once,
                      "into a folder of its own, the same languages")
        self.assertNotRegex(once, r"\b(?:for|foreach|while|do|until|try|catch)\b", "never a loop; a hang isn't caught")
        # Every launch of a run is a pass: nothing else starts the app.
        self.assertEqual(len(re.findall(r"Invoke-Run\b", self.code)), 3, "its definition and Invoke-Pass's two")
        self.assertEqual(len(re.findall(r"Invoke-Pass\b(?!es)", self.code)), 2, "its definition and Invoke-Passes's")
        self.assertIn("Invoke-Pass (Join-Path $work", self.function("Invoke-Passes"))
        self.assertEqual(re.findall(r'Invoke-Passes "(\w+)"', self.code), ["run", "contrast"])

    def test_what_stopping_early_is(self):
        early = self.function("Get-EarlyStop")
        self.assertIn("$code = $launch.Run.ExitCode", early)
        left, nothing = early.index("if ($code -ne 0) {"), early.index("elseif ($drawn.Count -eq 0) {")
        self.assertLess(left, nothing)
        self.assertIn('"The app stopped before the end of the run (exit code $code) after $($drawn.Count) shots$last"',
                      early[left:nothing])
        self.assertIn('"No screenshots were rendered (exit code 0)"', early[nothing:])
        # A launch that hangs is killed and stops the run in Invoke-Run, which Invoke-Pass doesn't catch; so does an
        # app that doesn't start in its package, and the help says why neither is tried again.
        run = self.function("Invoke-Run")
        self.assertEqual(run.count('$run.Kill(); throw "The screenshot run didn\'t finish in $minutes minutes."'), 2)
        self.assertIn('if (-not $run) { throw "The app didn\'t start in its package." }', run)
        help_ = " ".join(self.text[:self.text.index("\nparam(")].split())
        self.assertIn("An app that doesn't start in its package at all (no process 30 seconds after "
                      "Invoke-CommandInDesktopPackage) stops the run at once, as a launch that hangs until its time is "
                      "up does: neither was among the runs that failed by chance", help_)

    def test_the_second_attempt_alone_counts_and_the_first_is_kept(self):
        once = self.function("Invoke-Pass")
        # The pass is its second launch (its folder, its exit code), carrying why the first stopped and where it drew.
        self.assertTrue(once.endswith("\n    $again.First = @{ Why = $why; Work = $into }\n    $again"), once)
        # What it prints begins with why the first stopped and with the note, never with "Problems" or an indent: a
        # capture's log is read for its last line starting with "Problems" and the indented lines after it.
        self.assertIn('\n    Write-Host "$why$(', once, "said when it happens, and not as the function's output")
        rest = self.code[self.code.index('\n$runs = @(Invoke-Passes "run")'):]
        self.assertIn('Remove-Item (Join-Path $to "first-attempt.txt") -ErrorAction SilentlyContinue', rest,
                      "a run that needed none leaves no old one")
        kept = rest.index('$kept = Join-Path $to "first-attempt.txt"')
        self.assertLess(rest.index("if ($target.First.Count -gt 0) {"), kept)
        self.assertIn("}) | Set-Content $kept -Encoding UTF8", rest[kept:])
        note = next(line.strip() for line in rest.splitlines() if line.strip().startswith("$note = "))
        self.assertTrue(note.startswith('$note = "The screenshot run needed a second attempt'), note)
        self.assertIn('\n        "$note What the first attempt left: $kept"\n', rest)
        summary = ('\n        if ($env:GITHUB_STEP_SUMMARY) {\n'
                   '            try { [IO.File]::AppendAllText($env:GITHUB_STEP_SUMMARY, "$note`n`n") } '
                   'catch { Write-Warning "The run\'s summary page didn\'t take the note: $_" }\n        }\n')
        self.assertIn(summary, rest, "on the run's summary page; a page that can't be written loses the note, not the shots")
        # The run fails as before, on what the launches in $runs left: the second ones.
        self.assertIn("if ($stopped = @($runs | Where-Object { $_.Run.ExitCode -ne 0 })) {", rest)
        self.assertIn('", in the second attempt too"', rest)

    def test_the_workflow_runs_each_language_once(self):
        """The retry is the script's: the step still calls it once per language and fails on the languages that
        failed."""
        run = step(workflow_steps("windows-app.yml", "app"), name="Open every window")["run"]
        self.assertEqual(run.count("screenshots.ps1"), 1)
        self.assertIn("if ($LASTEXITCODE -ne 0) { $failed += $language }", run)
        self.assertIn('if ($failed) { throw "The screenshot run failed in: $($failed -join \', \')" }', run)


@unittest.skipUnless(POWERSHELL, "needs PowerShell")
class PowerShellTests(unittest.TestCase):
    def powershell(self, *args: str, env: dict[str, str] | None = None,
                   cwd: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", *args], capture_output=True, text=True,
                              env=env, cwd=cwd)

    @staticmethod
    def said(done: subprocess.CompletedProcess) -> str:
        """What a run printed, with PowerShell 7's error view undone (its colors, and a message it wrapped to the
        console's width rejoined), so a check on a long message doesn't depend on the width it ran at."""
        return re.sub(r"\s*\n\s*\|\s*", " ", re.sub(r"\x1b\[[0-9;]*m", "", done.stdout + done.stderr))

    def fake_dotnet(self, folder: Path, answer: Path | None = None) -> tuple[dict[str, str], Path]:
        """An environment with a dotnet first on PATH that logs each call's command and working folder to the log it
        returns, and answers a property query (msbuild) with `answer`'s text. In a folder with a global.json it fails
        as the host does when the SDK that pins isn't installed: the host looks for it from the working folder up."""
        log = folder / "dotnet.log"
        fake = folder / "fake"
        fake.mkdir()
        if os.name == "nt":
            (fake / "dotnet.cmd").write_text(
                f'@echo off\r\n>> "{log}" echo %1 %CD%\r\n'
                "if exist global.json (\r\n  echo A compatible .NET SDK was not found. 1>&2\r\n  exit /b 155\r\n)\r\n"
                + (f'if "%1"=="msbuild" type "{answer}"\r\n' if answer else ""), "utf8")
        else:
            (fake / "dotnet").write_text(
                f'#!/bin/sh\necho "$1 $(pwd -P)" >> "{log}"\n'
                'if [ -f global.json ]; then echo "A compatible .NET SDK was not found." >&2; exit 155; fi\n'
                + (f'[ "$1" != msbuild ] || cat "{answer}"\n' if answer else ""), "utf8")
            (fake / "dotnet").chmod(0o755)
        return {**os.environ, "PATH": str(fake) + os.pathsep + os.environ["PATH"]}, log

    @staticmethod
    def dotnet_calls(log: Path) -> list[tuple[str, Path]]:
        """The fake dotnet's calls since the last look, (command, working folder) each."""
        lines = log.read_text().splitlines() if log.exists() else []
        log.unlink(missing_ok=True)
        return [(command, Path(folder)) for command, folder in (line.split(" ", 1) for line in lines)]

    def layout_tools(self, folder: Path, failing: str = "") -> None:
        """check-layout.ps1 beside a screenshots.ps1 that records each call (a JSON file per call, since the languages
        run at once) and reports a problem in the `failing` language, as screenshots.ps1 does."""
        shutil.copy(WINDOWS / "check-layout.ps1", folder / "check-layout.ps1")
        (folder / "screenshots.ps1").write_text(
            "param([switch] $BuildOnly, [switch] $NoBuild, [switch] $Hidden, [string] $Project, [string] $Platform,\n"
            "      [string] $Language, [string] $Out, [string[]] $Only)\n"
            "@{ BuildOnly = [bool]$BuildOnly; NoBuild = [bool]$NoBuild; Hidden = [bool]$Hidden; Language = $Language;\n"
            "   Out = $Out; Only = ($Only -join ',') } | ConvertTo-Json -Compress |\n"
            "   Set-Content -LiteralPath (Join-Path $PSScriptRoot \"call-$([guid]::NewGuid()).json\")\n"
            f"if ($Language -eq '{failing}') {{\n"
            "    [Console]::Error.WriteLine(\"Problems ($Language):\")\n"
            "    [Console]::Error.WriteLine('  panel-light.png: \"Settings\" is cut off with an ellipsis')\n"
            "    exit 1\n"
            "}\n", "utf8")

    def test_check_layout_builds_once_then_runs_the_languages_hidden(self):
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            project = root / "windows" / "Fixture.App" / "Fixture.App.csproj"
            project.parent.mkdir(parents=True)
            project.write_text("<Project />", "utf8")
            tools = Path(temp)
            self.layout_tools(tools, failing="de")
            env, log = self.fake_dotnet(tools)

            def calls() -> list[dict]:
                found = [json.loads(path.read_text("utf-8-sig")) for path in tools.glob("call-*.json")]
                for path in tools.glob("call-*.json"):
                    path.unlink()
                return found

            def queried_in_windows_dir() -> None:
                # Its package type query runs in windows.dir, whose global.json picks the SDK, though run from the root.
                ran = self.dotnet_calls(log)
                self.assertEqual([command for command, _ in ran], ["msbuild"])
                self.assertTrue(ran[0][1].samefile(root / "windows"), ran)

            done = self.powershell("-File", str(tools / "check-layout.ps1"), env=env, cwd=root)
            self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
            queried_in_windows_dir()
            self.assertEqual([line for line in done.stdout.splitlines() if line.startswith("==")], ["== en", "== it", "== de"])
            self.assertIn("panel-light.png: \"Settings\" is cut off", done.stderr)
            self.assertIn("Layout problems in: de", done.stderr)
            made = calls()
            self.assertEqual(sum(call["BuildOnly"] for call in made), 1, "one build for every language")
            runs = sorted((call for call in made if not call["BuildOnly"]), key=lambda call: call["Language"])
            self.assertEqual([call["Language"] for call in runs], ["de", "en", "it"], "languages.all")
            for call in runs:
                self.assertTrue(call["NoBuild"] and call["Hidden"], call)
                self.assertEqual(Path(call["Out"]), root / "windows" / "build" / "layout-check" / call["Language"])

            done = self.powershell("-File", str(tools / "check-layout.ps1"), "-Only", "panel,home", "-Jobs", "1", "en", "it",
                                   env=env, cwd=root)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("Every window fits in: en it", done.stdout)
            queried_in_windows_dir()
            runs = [call for call in calls() if not call["BuildOnly"]]
            self.assertEqual([(call["Language"], call["Only"]) for call in runs], [("en,it", "panel,home")], "one run for both")
            self.assertEqual(Path(runs[0]["Out"]), root / "windows" / "build" / "layout-check")

            # Without windows.dir, it says so.
            config = root / "companion.json"
            config.write_text(config.read_text("utf8").replace('"dir": "windows", ', ""), "utf8")
            done = self.powershell("-File", str(tools / "check-layout.ps1"), env=env, cwd=root)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("companion.json has no windows.dir.", done.stdout + done.stderr)

    @staticmethod
    def built_app(folder: Path) -> tuple[Path, Path]:
        """Where a Debug build of Fixture.App puts its exe (not made) under `folder`, and the file with the property
        query's answer that names it, for the fake dotnet."""
        app = folder / "bin"
        app.mkdir()
        props = folder / "props.json"
        props.write_text(json.dumps({"Properties": {"TargetDir": str(app) + os.sep, "AssemblyName": "Fixture.App"}}), "utf8")
        return app / "Fixture.App.exe", props

    def test_screenshots_build_once_or_not_at_all(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            # Laching's fixture app's layout: dotnet runs in the folder above the project's (dotnet/), as in an app's
            # windows.dir.
            project = folder / "dotnet" / "Fixture.App" / "Fixture.App.csproj"
            project.parent.mkdir(parents=True)
            project.write_text("<Project />", "utf8")
            exe, props = self.built_app(folder)
            env, log = self.fake_dotnet(folder, answer=props)

            def shots(*args: str) -> tuple[subprocess.CompletedProcess, list[str]]:
                done = self.powershell("-File", str(WINDOWS / "screenshots.ps1"), "-Project", str(project), *args, env=env)
                ran = self.dotnet_calls(log)
                for command, cwd in ran:
                    self.assertTrue(cwd.samefile(folder / "dotnet"), f"dotnet {command} ran in {cwd}")
                return done, [command for command, _ in ran]

            done, _ = shots("-NoBuild")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("build it first", done.stdout + done.stderr)
            exe.write_bytes(b"")
            done, ran = shots("-BuildOnly")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(ran, ["build", "msbuild"], "one property query for the folder and the name")
            done, ran = shots("-BuildOnly", "-NoBuild")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(ran, ["msbuild"])

    def test_screenshots_build_in_windows_dir(self):
        # Run from the app's root, dotnet runs in windows.dir: the global.json there picks the SDK, and one it pins that
        # isn't installed fails the build.
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            project = root / "windows" / "Fixture.App" / "Fixture.App.csproj"
            project.parent.mkdir(parents=True)
            project.write_text("<Project />", "utf8")
            exe, props = self.built_app(folder)
            exe.write_bytes(b"")
            env, log = self.fake_dotnet(folder, answer=props)

            def build() -> subprocess.CompletedProcess:
                return self.powershell("-File", str(WINDOWS / "screenshots.ps1"), "-BuildOnly", env=env, cwd=root)

            done = build()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            ran = self.dotnet_calls(log)
            self.assertEqual([command for command, _ in ran], ["build", "msbuild"])
            for command, cwd in ran:
                self.assertTrue(cwd.samefile(root / "windows"), f"dotnet {command} ran in {cwd}")

            pin = root / "windows" / "global.json"
            pin.write_text('{"sdk": {"version": "11.0.999", "rollForward": "disable"}}', "utf8")
            done = build()
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("A compatible .NET SDK was not found", done.stdout + done.stderr)
            self.assertEqual([command for command, _ in self.dotnet_calls(log)], ["build"], "it stops at the build")
            # Without the build, the property query is what fails, and says so.
            done = self.powershell("-File", str(WINDOWS / "screenshots.ps1"), "-BuildOnly", "-NoBuild", env=env,
                                   cwd=root)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("Couldn't read the app's build properties (dotnet msbuild exit 155).",
                          done.stdout + done.stderr)
            self.assertEqual([command for command, _ in self.dotnet_calls(log)], ["msbuild"])

            # Without windows.dir, it says so.
            pin.unlink()
            config = root / "companion.json"
            config.write_text(config.read_text("utf8").replace('"dir": "windows", ', ""), "utf8")
            done = build()
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("companion.json has no windows.dir.", done.stdout + done.stderr)
            self.assertEqual(self.dotnet_calls(log), [])

    def test_the_scripts_parse(self):
        for script in sorted(WINDOWS.glob("*.ps1")):
            with self.subTest(script=script.name):
                done = self.powershell("-Command", (
                    "$errors = $null; [void][System.Management.Automation.Language.Parser]::ParseFile("
                    f"'{script}', [ref]$null, [ref]$errors); $errors | ForEach-Object {{ $_.ToString() }}"))
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(done.stdout.strip(), "")

    def test_dotnet_sdk_uses_the_image_in_the_newest_band(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            output = folder / "output"

            def ask(image: str | None, newest: str) -> str:
                # A fake dotnet first on PATH: it prints `image`, or fails as one that can't run here does.
                (folder / "dotnet").write_text(f"#!/bin/sh\necho {image}\n" if image else "#!/bin/sh\nexit 1\n")
                (folder / "dotnet").chmod(0o755)
                (folder / "dotnet.cmd").write_text(f"@echo {image}\n" if image else "@exit /b 1\n")
                output.write_text("")
                env = {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}", "GITHUB_OUTPUT": str(output)}
                done = self.powershell("-File", str(WINDOWS / "dotnet-sdk.ps1"), "-Newest", newest, env=env)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                return output.read_text().strip()

            self.assertEqual(ask("11.0.105", "11.0.111"), "use=true", "a patch behind in the newest band")
            self.assertEqual(ask("11.0.111", "11.0.111"), "use=true")
            self.assertEqual(ask("11.0.105", "11.0.201"), "use=false", "a band behind")
            self.assertEqual(ask("10.0.306", "11.0.111"), "use=false", "not .NET 11")
            self.assertEqual(ask(None, "11.0.111"), "use=false", "no SDK that runs here")

    def package(self, folder: Path, *names: str, size: int = 0, file: str = "Fixture.msix") -> Path:
        """A package holding `names` (a byte each) and, with `size`, Assets/Payload.bin of that many bytes, stored (a
        ZipFile entry isn't compressed unless asked), so the package is a little over `size` bytes."""
        manifest = ('<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10">'
                    '<Identity Name="Fixture" Publisher="CN=Fixture" Version="1.0.0.0" ProcessorArchitecture="x64" />'
                    '<Applications><Application Id="App" Executable="Fixture.exe" /></Applications></Package>')
        path = folder / file
        with zipfile.ZipFile(path, "w") as package:
            package.writestr("AppxManifest.xml", manifest)
            for name in names:
                package.writestr(name, b"x")
            if size:
                package.writestr("Assets/Payload.bin", bytes(size))
        return path

    def test_smoke_package_check_only(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)

            def check(*names: str) -> subprocess.CompletedProcess:
                package = self.package(folder, *names)
                return self.powershell("-File", str(WINDOWS / "smoke-package.ps1"), "-Package", str(package), "-CheckOnly")

            done = check("Fixture.exe", "Microsoft.WindowsAppRuntime.Bootstrap.dll")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("native, 3 files", done.stdout)
            done = check("Fixture.exe", "Fixture.runtimeconfig.json")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("runtimeconfig.json", done.stdout + done.stderr)
            done = check("Fixture.exe", "coreclr.dll", "System.Private.CoreLib.dll", "Fixture.Core.dll")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("carries the .NET runtime", done.stdout + done.stderr)
            self.assertIn("coreclr.dll, System.Private.CoreLib.dll", done.stdout + done.stderr)
            done = check("Other.exe")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("has no Fixture.exe", done.stdout + done.stderr)

    def test_smoke_package_check_only_holds_the_package_to_its_ceiling(self):
        # A native package of 1.5 MB (1 MB is 1048576 bytes, as the size it prints): over a ceiling of 1 MB, within one
        # of 2, and no ceiling unless one is given (or one of 0).
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            big = self.package(folder, "Fixture.exe", size=3 * 2**19)

            def check(*args: str, package: Path = big) -> subprocess.CompletedProcess:
                return self.powershell("-File", str(WINDOWS / "smoke-package.ps1"), "-Package", str(package), "-CheckOnly",
                                       *args)

            size = big.stat().st_size
            done = check("-MaxMB", "1")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn(f"Fixture.msix is 1.5 MB ({size} bytes), over its ceiling of 1 MB (1048576 bytes; -MaxMB, "
                          "which a release takes from windows.release.maxMB): find what it gained", self.said(done))
            # At most the ceiling: a package of exactly that many bytes passes, one byte over fails, and the bytes tell
            # the two apart where the MB round to the same. (size / 2**20 is exact in a double, and repr round-trips.)
            done = check("-MaxMB", repr(size / 2**20))
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("Fixture.msix: native, 3 files, 1.5 MB (ceiling 1.5", done.stdout)
            done = check("-MaxMB", repr((size - 1) / 2**20))
            self.assertNotEqual(done.returncode, 0)
            self.assertIn(f"Fixture.msix is 1.5 MB ({size} bytes), over its ceiling of 1.5", self.said(done))
            self.assertIn(f" MB ({size - 1} bytes; -MaxMB", self.said(done))
            done = check("-MaxMB", "2")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("Fixture.msix: native, 3 files, 1.5 MB (ceiling 2 MB)", done.stdout)
            done = check("-MaxMB", "1.6")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("(ceiling 1.6 MB)", done.stdout, "a ceiling in tenths")
            for args in ((), ("-MaxMB", "0")):
                with self.subTest(args=args):
                    done = check(*args)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertIn("Fixture.msix: native, 3 files, 1.5 MB", done.stdout)
                    self.assertNotIn("ceiling", done.stdout)
            done = check("-MaxMB", "-1")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("-MaxMB -1", done.stdout + done.stderr)
            # The runtime beside the executable is the usual reason a package doubles: that is named, not the size.
            done = check("-MaxMB", "1", package=self.package(folder, "Fixture.exe", "coreclr.dll", size=3 * 2**19,
                                                              file="Runtime.msix"))
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("carries the .NET runtime", done.stdout + done.stderr)
            self.assertNotIn("ceiling", done.stdout + done.stderr)

    def test_smoke_package_screenshots_stay_out_of_appdata(self):
        if not os.environ.get("LOCALAPPDATA"):
            self.skipTest("no LOCALAPPDATA here")
        with tempfile.TemporaryDirectory() as temp:
            package = self.package(Path(temp), "Fixture.exe")
            done = self.powershell("-File", str(WINDOWS / "smoke-package.ps1"), "-Package", str(package),
                                   "-Screenshots", str(Path(os.environ["LOCALAPPDATA"]) / "shots"))
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("outside AppData", done.stdout + done.stderr)

    # smoke-package.ps1 with what it asks of Windows faked, as functions of the script that calls it (a script sees its
    # caller's functions, and a function comes before a cmdlet): an install that only records itself, a launch of the
    # screenshot run that draws `shots` PNGs (a<launch>-<n>.png) into the folder it is given and leaves with `code`, as
    # the plan's next "code:shots[:problem]" says, and a crash in the Application log for each launch that left with a
    # code, which Get-WinEvent hands out from the StartTime it is asked for. Each launch is a line of launches.txt.
    SMOKE_SCREENSHOTS = r"""param([string] $Plan, [string] $Package, [string] $Shots, [string] $Log)
$global:fake = @{ Plan = @($Plan -split ','); Launch = 0; Registered = $false; Running = $null; Crashes = @() }
function Get-AppxPackage([string] $Name) {
    if ($global:fake.Registered) {
        [pscustomobject]@{ Name = $Name; InstallLocation = (Join-Path $Log 'install'); PackageFamilyName = "$($Name)_fake"; IsDevelopmentMode = $true }
    }
}
function Add-AppxPackage([switch] $Register, [string] $Path) { $global:fake.Registered = $true }
function Remove-AppxPackage { param([Parameter(ValueFromPipeline)] $Package) process { $global:fake.Registered = $false } }
function Invoke-CommandInDesktopPackage {
    param([string] $PackageFamilyName, [string] $AppId, [string] $Command, [Alias('Args')][string] $Arguments)
    $global:fake.Launch++
    $code, $count, $problem = $global:fake.Plan[$global:fake.Launch - 1] -split ':'
    $dir = [regex]::Match($Arguments, 'LACHING_SCREENSHOT_DIR="([^"]+)"').Groups[1].Value
    Add-Content (Join-Path $Log 'launches.txt') $Arguments
    foreach ($n in 1..[int]$count) { if ([int]$count) { Set-Content (Join-Path $dir "a$($global:fake.Launch)-$n.png") 'png' } }
    if ($problem) { Set-Content (Join-Path $dir 'problems.txt') "a$($global:fake.Launch)-1.png: $problem" }
    if ([int]$code) { $global:fake.Crashes += @{ Time = Get-Date; Launch = $global:fake.Launch } }
    $running = [pscustomobject]@{ Path = $Command; ExitCode = [int]$code; Handle = 1 }
    $running | Add-Member ScriptMethod WaitForExit { param($milliseconds) $true }
    $running | Add-Member ScriptMethod Kill { }
    $global:fake.Running = $running
}
function Get-Process { param([Parameter(Position = 0)] $Name) $global:fake.Running }
function Stop-Process { param([Parameter(ValueFromPipeline)] $InputObject, [switch] $Force) process { } }
function Get-WinEvent {
    param([hashtable] $FilterHashtable)
    $global:fake.Crashes | Where-Object { $_.Time -ge $FilterHashtable.StartTime } |
        ForEach-Object { [pscustomobject]@{ Message = "Faulting application name: Fixture.exe (launch $($_.Launch))" } }
}
& (Join-Path $PSScriptRoot 'smoke-package.ps1') -Package $Package -Screenshots $Shots -Language fr
"""

    @unittest.skipUnless(PWSH, "the fake launch is a PowerShell 7 script")
    def test_smoke_package_launches_a_screenshot_run_that_stopped_early_once_more(self):
        # #255: the package's screenshot run (windows-app.yml's screenshot-run: package) gets the second attempt
        # screenshots.ps1 gives a pass that stopped early, and only that one counts.
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            package = self.package(folder, "Fixture.exe")
            shutil.copy(WINDOWS / "smoke-package.ps1", folder / "smoke-package.ps1")
            (folder / "run.ps1").write_text(self.SMOKE_SCREENSHOTS, "utf8")
            shots, launches, summary = folder / "shots", folder / "launches.txt", folder / "summary.md"
            kept = shots / "first-attempt.txt"

            def run(plan: str) -> subprocess.CompletedProcess:
                launches.unlink(missing_ok=True)
                summary.write_text("")
                return self.powershell("-File", str(folder / "run.ps1"), "-Plan", plan, "-Package", str(package),
                                       "-Shots", str(shots), "-Log", str(folder),
                                       env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary)})

            def drawn() -> list[str]:
                return sorted(path.name for path in shots.glob("*.png"))

            def launched() -> int:
                return len(launches.read_text().splitlines()) if launches.exists() else 0

            # The app left partway (and Windows logged it): one more launch into the emptied folder, which passes; the
            # first one's crash doesn't fail the second, and what it left is kept and said.
            done = run("1:3,0:5")
            self.assertEqual(done.returncode, 0, self.said(done))
            self.assertEqual(launched(), 2)
            self.assertEqual(drawn(), [f"a2-{n}.png" for n in range(1, 6)], "the second attempt's shots alone")
            said = self.said(done)
            self.assertIn("The app stopped before the end of the screenshot run (exit code 1) after 3 shots (fr): "
                          "launching the app once more.", said)
            self.assertIn("The screenshot run rendered 5 shots (fr).", said)
            note = ("The screenshot run needed a second attempt (fr). The app stopped before the end of the screenshot "
                    "run (exit code 1) after 3 shots.")
            self.assertIn(f"{note} What the first attempt left: {kept}", said)
            self.assertEqual(summary.read_text(), f"{note}\n\n")
            first = kept.read_text("utf-8-sig")
            self.assertIn("The app stopped before the end of the screenshot run (exit code 1) after 3 shots.", first)
            self.assertIn("Its shots, in the order drawn: a1-1.png, a1-2.png, a1-3.png", first)
            self.assertIn("Windows logged a crash:\n  Faulting application name: Fixture.exe (launch 1)", first)
            self.assertNotIn("launch 2", first)

            # Nothing drawn is stopping early too, and the second attempt's problems fail the run as before.
            done = run("0:0,0:2:clipped")
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(launched(), 2)
            self.assertIn("The screenshot run rendered nothing (exit code 0) (fr): launching the app once more.",
                          self.said(done))
            self.assertIn("Problems (fr): a2-1.png: clipped", self.said(done))
            self.assertIn("Its shots, in the order drawn: none", kept.read_text("utf-8-sig"))

            # Stopping early twice fails, and says the second attempt stopped too; never a third launch.
            done = run("1:3,1:2,0:5")
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(launched(), 2)
            self.assertIn("The app stopped before the end of the screenshot run (exit code 1) after 2 shots, in the "
                          "second attempt too.", self.said(done))
            self.assertIn("Windows logged a crash: Faulting application name: Fixture.exe (launch 2)", self.said(done))

            # A run that reached its end isn't launched again, even with problems, and an earlier run's
            # first-attempt.txt goes.
            done = run("0:5")
            self.assertEqual(done.returncode, 0, self.said(done))
            self.assertEqual(launched(), 1)
            self.assertFalse(kept.exists())
            self.assertEqual(summary.read_text(), "")
            done = run("0:5:clipped,0:5")
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(launched(), 1)
            self.assertIn("Problems (fr): a1-1.png: clipped", self.said(done))
            self.assertNotIn("once more", self.said(done))

    def release_app(self, root: Path, version: str = "1.0.3.0") -> None:
        """The fixture app as a repository with an origin, its WinUI project's manifest at `version`."""
        app = root / "windows" / "Fixture.App"
        app.mkdir(parents=True, exist_ok=True)
        (app / "Package.appxmanifest").write_text(
            '<?xml version="1.0" encoding="utf-8"?><Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/'
            f'windows10"><Identity Name="Fixture" Publisher="CN=Fixture" Version="{version}" /></Package>', "utf8")
        origin = root.parent / "origin.git"
        git(root.parent, "init", "-q", "--bare", str(origin))
        git(root, "init", "-q")
        git(root, "remote", "add", "origin", str(origin))
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "app")

    def release(self, root: Path, *args: str, env: dict[str, str] | None = None,
                cwd: Path | None = None) -> subprocess.CompletedProcess:
        return self.powershell("-File", str(WINDOWS / "store-release.ps1"), *args,
                               env={**os.environ, "COMPANION_ROOT": str(root), **(env or {})}, cwd=cwd)

    def test_store_release_version_and_tag(self):
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            # Keys that differ only in case (a character's glyph table), which Windows PowerShell's ConvertFrom-Json refuses.
            config = root / "companion.json"
            config.write_text(config.read_text("utf8").replace('"name": "fixture",', '"name": "fixture", "glyphs": {"A": 1, "a": 2},'), "utf8")
            self.release_app(root)
            output = Path(temp) / "github-output"
            done = self.release(root, "-VersionOnly", env={"GITHUB_OUTPUT": str(output)})
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(done.stdout.strip(), "1.0.3.0")
            self.assertEqual(output.read_bytes(), b"version=1.0.3.0\n", "no BOM, which GitHub would read as part of the name")

            # -TagOnly tags HEAD and pushes the tag; from then on the version is refused, unless -AnyVersion.
            done = self.release(root, "-TagOnly")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("win-1.0.3.0", git(root, "ls-remote", "--tags", "origin"))
            done = self.release(root, "-VersionOnly")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("win-1.0.3.0 exists: bump the Identity Version", done.stdout + done.stderr)
            done = self.release(root, "-VersionOnly", "-AnyVersion")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            done = self.release(root, "-TagOnly")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("exists already", done.stdout + done.stderr)

    def test_store_release_refuses_what_it_cant_build(self):
        with fixture_app() as root:
            self.release_app(root, version="1.0")
            done = self.release(root, "-VersionOnly")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("No Identity Version", done.stdout + done.stderr)
            done = self.release(root, "-VersionOnly", "-Platforms", "x64,x86")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("Platform x86: the Store packages are x64 and ARM64", done.stdout + done.stderr)
            config = root / "companion.json"
            config.write_text(config.read_text("utf8").replace('"dir": "windows", ', ""), "utf8")
            done = self.release(root, "-VersionOnly")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("companion.json has no windows.dir.", done.stdout + done.stderr)

    def test_store_release_holds_each_package_to_windows_release_max_mb(self):
        # Each package found under -BundleFrom (the release's bundle job), as each one built, is checked with
        # smoke-package.ps1 -CheckOnly -MaxMB <windows.release.maxMB>: a 1.5 MB one fails a ceiling of 1 MB.
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            self.release_app(root)
            found = folder / "packages" / "msix-x64"
            found.mkdir(parents=True)
            self.package(found, "Fixture.exe", size=3 * 2**19, file="Fixture.App_1.0.3.0_x64.msix")
            config = root / "companion.json"
            text = config.read_text("utf8")

            def bundle_from(max_mb: str | None) -> subprocess.CompletedProcess:
                edited = text.replace('"bundle": "Fixture"', f'"bundle": "Fixture", "maxMB": {max_mb}')
                config.write_text(text if max_mb is None else edited, "utf8")
                return self.release(root, "-BundleFrom", str(folder / "packages"), "-NoBundle", "-AnyVersion",
                                    "-Out", str(folder / "out"))

            done = bundle_from("1")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("Fixture.App_1.0.3.0_x64.msix is 1.5 MB (", self.said(done))
            self.assertIn("over its ceiling of 1 MB (1048576 bytes;", self.said(done))
            done = bundle_from("2.5")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("Fixture.App_1.0.3.0_x64.msix: native, 3 files, 1.5 MB (ceiling 2.5 MB)", done.stdout)
            done = bundle_from(None)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("Fixture.App_1.0.3.0_x64.msix: native, 3 files, 1.5 MB", done.stdout)
            self.assertNotIn("ceiling", done.stdout, "none unless windows.release.maxMB sets one")

    def test_store_release_holds_each_built_package_to_windows_release_max_mb(self):
        # The build (what ci-package.ps1 runs in both workflows' package jobs): the package each publish leaves under
        # -Out is checked with -MaxMB <windows.release.maxMB> before anything installs it. A maxMB that isn't a ceiling
        # (below 0, a string, true) is refused before anything publishes.
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            project = root / "windows" / "Fixture.App" / "Fixture.App.csproj"
            project.parent.mkdir(parents=True)
            project.write_text("<Project />", "utf8")
            self.release_app(root)
            env, log = self.fake_dotnet(folder)
            if os.name != "nt":
                env["ProgramFiles(x86)"] = str(folder)  # where it looks for the Visual Studio installer's vswhere
            env["CI"] = "true"  # as in ci-package.ps1's job: no Explorer window on the packages once it passes
            out = folder / "out"
            # Where a publish puts it (the fake one makes none), in a folder of its own that isn't an earlier run's
            # <Name>_<version>_x64_Test, which the build clears first.
            built = out / "Fixture.App_1.0.3.0_x64"
            built.mkdir(parents=True)
            self.package(built, "Fixture.exe", size=3 * 2**19, file="Fixture.App_1.0.3.0_x64.msix")
            config = root / "companion.json"
            text = config.read_text("utf8")

            def build(max_mb) -> subprocess.CompletedProcess:
                config.write_text(text.replace('"bundle": "Fixture"', f'"bundle": "Fixture", "maxMB": {json.dumps(max_mb)}'),
                                  "utf8")
                return self.release(root, "-Platforms", "x64", "-NoSmoke", "-NoBundle", "-Out", str(out), env=env,
                                    cwd=root)

            done = build(1)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("Fixture.App_1.0.3.0_x64.msix is 1.5 MB (", self.said(done))
            self.assertIn("over its ceiling of 1 MB (1048576 bytes;", self.said(done))
            self.assertEqual([command for command, _ in self.dotnet_calls(log)], ["publish"])
            done = build(2.5)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("Fixture.App_1.0.3.0_x64.msix: native, 3 files, 1.5 MB (ceiling 2.5 MB)", done.stdout)
            self.assertEqual([command for command, _ in self.dotnet_calls(log)], ["publish"])
            for value in (-1, "40", True):
                with self.subTest(maxMB=value):
                    done = build(value)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertIn("a package's ceiling in MB, or 0 for none", self.said(done))
                    self.assertEqual(self.dotnet_calls(log), [], "refused before anything publishes")

    def test_store_release_publishes_in_windows_dir(self):
        # Run from the app's root, dotnet publish runs in windows.dir: the global.json there picks the SDK, and one it
        # pins that isn't installed fails the publish.
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            project = root / "windows" / "Fixture.App" / "Fixture.App.csproj"
            project.parent.mkdir(parents=True)
            project.write_text("<Project />", "utf8")
            self.release_app(root)
            env, log = self.fake_dotnet(folder)
            if os.name != "nt":
                env["ProgramFiles(x86)"] = str(folder)  # where it looks for the Visual Studio installer's vswhere

            def publish() -> subprocess.CompletedProcess:
                return self.release(root, "-Platforms", "x64", "-NoSmoke", "-NoBundle", "-Out", str(folder / "out"),
                                    env=env, cwd=root)

            done = publish()
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("No x64 .msix of version 1.0.3.0", done.stdout + done.stderr, "the fake publish makes none")
            ran = self.dotnet_calls(log)
            self.assertEqual([command for command, _ in ran], ["publish"])
            self.assertTrue(ran[0][1].samefile(root / "windows"), ran)

            (root / "windows" / "global.json").write_text('{"sdk": {"version": "11.0.999", "rollForward": "disable"}}',
                                                          "utf8")
            done = publish()
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("The x64 publish failed (exit 155)", done.stdout + done.stderr)
            self.assertIn("A compatible .NET SDK was not found", done.stdout + done.stderr)

    DEVELOPER_MODE = (r"add HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock /t REG_DWORD /f "
                      "/v AllowDevelopmentWithoutDevLicense /d 1")
    """reg's arguments when ci-package.ps1 turns on Developer Mode."""

    def ci_package_layout(self, folder: Path) -> tuple[dict[str, str], Path]:
        """A laching/tools/windows under `folder` with ci-package.ps1 beside a store-release.ps1 that records what it is
        given (store-release.json next to it), and an environment with RUNNER_TEMP and a reg first on PATH that logs its
        arguments (reg.log in `folder`) and exits $REG_EXIT (0 unset). Returns the environment and that folder."""
        tools = folder / "laching" / "tools" / "windows"
        tools.mkdir(parents=True)
        shutil.copy(WINDOWS / "ci-package.ps1", tools / "ci-package.ps1")
        (tools / "store-release.ps1").write_text(
            "param([string[]] $Platforms, [string] $Out, [switch] $NoSmoke, [switch] $SideBySide, [string] $Screenshots,\n"
            "      [string[]] $Languages, [switch] $NoBundle, [switch] $AnyVersion)\n"
            "$bound = @{}\n"
            "foreach ($key in $PSBoundParameters.Keys) {\n"
            "    $bound[$key] = $PSBoundParameters[$key]  # not through an if, which unrolls a one-item array\n"
            "    if ($bound[$key] -is [switch]) { $bound[$key] = [bool]$bound[$key] }\n"
            "}\n"
            "ConvertTo-Json -InputObject $bound -Compress |\n"
            "    Set-Content -LiteralPath (Join-Path $PSScriptRoot 'store-release.json') -Encoding UTF8\n", "utf8")
        fake, log = folder / "fake", folder / "reg.log"
        fake.mkdir()
        if os.name == "nt":
            (fake / "reg.cmd").write_text(f'@echo off\r\n>> "{log}" echo %*\r\n'
                                          "if defined REG_EXIT exit /b %REG_EXIT%\r\nexit /b 0\r\n", "utf8")
        else:
            (fake / "reg").write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexit "${{REG_EXIT:-0}}"\n', "utf8")
            (fake / "reg").chmod(0o755)
        (folder / "runner").mkdir()
        env = {**os.environ, "PATH": str(fake) + os.pathsep + os.environ["PATH"], "RUNNER_TEMP": str(folder / "runner")}
        env.pop("REG_EXIT", None)
        return env, tools

    @staticmethod
    def ci_package_calls(folder: Path, tools: Path) -> tuple[dict | None, list[str]]:
        """What store-release.ps1 was given (None when it didn't run) and reg's calls, since the last look."""
        recorded, log = tools / "store-release.json", folder / "reg.log"
        given = json.loads(recorded.read_text("utf-8-sig")) if recorded.exists() else None
        calls = [line.strip() for line in log.read_text().splitlines()] if log.exists() else []
        recorded.unlink(missing_ok=True)
        log.unlink(missing_ok=True)
        return given, calls

    def test_ci_package_is_the_launch_check_on_each_runner(self):
        # GitHub's runner (x64): Developer Mode turned on, then the x64 package started and the ARM64 one checked only;
        # the self-hosted runner, where Developer Mode is on by hand: each started beside the Store copy there.
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            env, tools = self.ci_package_layout(folder)
            out, shots = str(folder / "runner" / "AppPackages"), str(folder / "shots")

            def ci_package(*args: str, env: dict[str, str] = env) -> subprocess.CompletedProcess:
                return self.powershell("-File", str(tools / "ci-package.ps1"), *args, env=env)

            for args, given, reg in (
                (("-Platform", "x64", "-Hosted"), {"Platforms": ["x64"]}, [self.DEVELOPER_MODE]),
                (("-Platform", "ARM64", "-Hosted"), {"Platforms": ["ARM64"], "NoSmoke": True}, []),
                (("-Platform", "x64"), {"Platforms": ["x64"], "SideBySide": True}, []),
                (("-Platform", "ARM64"), {"Platforms": ["ARM64"], "SideBySide": True}, []),
                (("-Platform", "x64", "-Hosted", "-Screenshots", shots, "-Languages", "en,de"),
                 {"Platforms": ["x64"], "Screenshots": shots, "Languages": ["en,de"]}, [self.DEVELOPER_MODE]),
                (("-Platform", "ARM64", "-Hosted", "-Screenshots", shots),
                 {"Platforms": ["ARM64"], "NoSmoke": True, "Screenshots": shots}, [self.DEVELOPER_MODE]),
                (("-Platform", "x64", "-Out", str(folder / "out")), {"Platforms": ["x64"], "SideBySide": True,
                                                                     "Out": str(folder / "out")}, []),
            ):
                with self.subTest(args=args):
                    done = ci_package(*args)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertEqual(self.ci_package_calls(folder, tools),
                                     ({"Out": out, "NoBundle": True, "AnyVersion": True, **given}, reg))

            # Developer Mode that won't turn on stops it before anything builds.
            done = ci_package("-Platform", "x64", "-Hosted", env={**env, "REG_EXIT": "5"})
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("Turning on Developer Mode failed (reg exit 5)", self.said(done))
            self.assertEqual(self.ci_package_calls(folder, tools), (None, [self.DEVELOPER_MODE]))
            # Outside a runner it needs -Out; a platform the Store doesn't take is refused.
            done = ci_package("-Platform", "x64", env={key: value for key, value in env.items() if key != "RUNNER_TEMP"})
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("-Out, or RUNNER_TEMP", self.said(done))
            done = ci_package("-Platform", "x86")
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(self.ci_package_calls(folder, tools), (None, []))

    @unittest.skipUnless(PWSH, "the step runs as a script here, with PowerShell 7")
    def test_the_workflows_build_each_package_through_ci_package(self):
        # In each workflow's package job one step builds and checks the package: ci-package.ps1, given the platform and
        # the runner (and in windows-app.yml the package's screenshot run, on x64); no other step there turns on
        # Developer Mode or runs store-release.ps1. What reaches store-release.ps1 is what the steps passed before.
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            env, tools = self.ci_package_layout(folder)
            runner = Path(env["RUNNER_TEMP"])
            started = {"Out": str(runner / "AppPackages"), "NoBundle": True, "AnyVersion": True}
            for name, job, platform, hosted, run, given, reg in (
                ("windows-app.yml", "app", "x64", "true", "package",
                 {"Screenshots": f"{runner}\\shots", "Languages": ["en,de"]}, [self.DEVELOPER_MODE]),
                ("windows-app.yml", "app", "ARM64", "true", "package", {"NoSmoke": True}, []),
                ("windows-app.yml", "app", "x64", "false", "release", {"SideBySide": True}, []),
                ("windows-app.yml", "app", "ARM64", "false", "package", {"SideBySide": True}, []),
                ("windows-release.yml", "package", "x64", "true", "", {}, [self.DEVELOPER_MODE]),
                ("windows-release.yml", "package", "ARM64", "true", "", {"NoSmoke": True}, []),
                ("windows-release.yml", "package", "ARM64", "false", "", {"SideBySide": True}, []),
            ):
                with self.subTest(workflow=name, platform=platform, hosted=hosted, run=run):
                    steps = workflow_steps(name, job)
                    build = step(steps, name="Build and check the ${{ matrix.platform }} package")
                    self.assertEqual([s for s in steps if "ci-package.ps1" in s.get("run", "")], [build])
                    self.assertEqual([s.get("name") for s in steps if re.search(r"store-release|reg add", s.get("run", ""))],
                                     [])
                    values = {"matrix.platform": platform, "inputs.hosted": hosted, "inputs.screenshot-run": run,
                              "inputs.languages": "en,de", "inputs.laching-path": str(folder / "laching")}
                    done = self.run_step(expand(build["run"], values), folder, folder, env)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertEqual(self.ci_package_calls(folder, tools),
                                     ({"Platforms": [platform], **started, **given}, reg))

    @staticmethod
    def run_step(run: str, folder: Path, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
        """A workflow's pwsh step as the runner runs it: stopping at the first error, exiting with the last native
        command's code."""
        script = folder / "step.ps1"
        script.write_text("$ErrorActionPreference = 'stop'\n" + run
                          + "\nif ((Test-Path -LiteralPath variable:\\LASTEXITCODE)) { exit $LASTEXITCODE }\n", "utf8")
        return subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-File", str(script)], capture_output=True,
                              text=True, env=env, cwd=cwd)

    @unittest.skipUnless(PWSH, "the step is shell: pwsh")
    def test_windows_app_tests_in_windows_dir(self):
        steps = workflow_steps("windows-app.yml", "app")
        settings = expand(step(steps, id="app")["run"], {"inputs.screenshot-run": "release"})
        model = step(steps, name="Model tests on Windows")
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            project = root / "windows" / "Fixture.App.Tests" / "Fixture.App.Tests.csproj"
            project.parent.mkdir(parents=True)
            project.write_text("<Project />", "utf8")
            env, log = self.fake_dotnet(folder)
            output = folder / "output"
            env["GITHUB_OUTPUT"] = str(output)

            def settle() -> tuple[subprocess.CompletedProcess, dict[str, str]]:
                output.write_text("")
                return self.run_step(settings, folder, root, env), outputs(output)

            def test(found: dict[str, str]) -> subprocess.CompletedProcess:
                values = {f"steps.app.outputs.{key}": value for key, value in found.items()}
                cwd = root / expand(model["working-directory"], values)
                self.assertTrue((cwd / found["app-tests"]).is_file(), "the project is relative to windows.dir")
                return self.run_step(expand(model["run"], values), folder, cwd, env)

            done, found = settle()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(found, {"windows-dir": "windows", "global-json": "", "assets": "True", "core-tests": "",
                                     "app-tests": "Fixture.App.Tests/Fixture.App.Tests.csproj"})
            done = test(found)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            ran = self.dotnet_calls(log)
            self.assertEqual([command for command, _ in ran], ["test"])
            self.assertTrue(ran[0][1].samefile(root / "windows"), ran)

            # A pin the runner's SDK doesn't meet: setup-dotnet is handed it, and without it the tests fail.
            (root / "windows" / "global.json").write_text(PIN, "utf8")
            done, found = settle()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(found["global-json"], "windows/global.json")
            done = test(found)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("A compatible .NET SDK was not found", done.stdout + done.stderr)

            config = root / "companion.json"
            text = config.read_text("utf8")
            for edit, said in (('"dir": "win", ', "companion.json's windows.dir is win, which isn't a folder."),
                               ("", "companion.json has no windows.dir.")):
                with self.subTest(said=said):
                    config.write_text(text.replace('"dir": "windows", ', edit), "utf8")
                    done, _ = settle()
                    self.assertNotEqual(done.returncode, 0)
                    self.assertIn(said, done.stdout + done.stderr)

    @unittest.skipUnless(PWSH, "the step is shell: pwsh")
    def test_windows_release_finds_the_global_json_in_windows_dir(self):
        run = step(workflow_steps("windows-release.yml", "package"), id="app")["run"]
        with fixture_app() as root, tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            output = folder / "output"
            env = {**os.environ, "GITHUB_OUTPUT": str(output)}

            def look() -> subprocess.CompletedProcess:
                output.write_text("")
                return self.run_step(run, folder, root, env)

            done = look()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(outputs(output), {"global-json": ""}, "no global.json: the newest .NET 11 alone")
            (root / "windows" / "global.json").write_text(PIN, "utf8")
            done = look()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(outputs(output), {"global-json": "windows/global.json"})

            config = root / "companion.json"
            config.write_text(config.read_text("utf8").replace('"dir": "windows", ', ""), "utf8")
            done = look()
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("companion.json has no windows.dir.", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
