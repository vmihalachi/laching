"""Whether a companion app uses Laching's tools rather than copies of them (`companion.py conform`), and where the apps
next to this checkout stand against its releases (`companion.py apps`). Standard library only.

conform fails, one line per problem, when the app:
  - keeps a file named like one of Laching's tools (smoke-package.ps1, check-winui.py, push.py, import.py,
    store-screenshots.*, verify.sh, ...: every script under tools/, by name without its extension, and the names the
    tools replaced, such as store-packages.ps1) that isn't a thin wrapper: at most WRAPPER_LINES lines of code (comments
    and blank lines aside) that name `<laching.path>/tools/`;
  - has a wrapper that doesn't name its own tool, set COMPANION_ROOT, forward every argument and keep the exit status
    (WRAPPER_FORM), or a setup-linux.sh that runs Laching's before checking out the submodule a fresh clone lacks;
  - builds or bundles its Store packages in a workflow of its own (GenerateAppxPackageOnBuild, makeappx, smoke-package)
    instead of calling Laching's reusable windows-release.yml and windows-app.yml, or calls any shared workflow at another release than
    the one it pins (`laching.tag`); with `windows.app`, it must call both;
  - has `mac` but no workflow that calls Laching's macos-app.yml;
  - keeps a workflow Laching ships, by file name, instead of using Laching's: its .github/workflows/core.yml must call
    core-linux.yml, its regenerate-vectors.yml vectors-linux.yml, and its copilot-setup-steps.yml must run
    setup-linux.sh;
  - has a workflow that runs only on workflow_dispatch and sets `cancel-in-progress: true`: no push supersedes a run
    there, so a second dispatch on the same branch would only cancel a run that is nearly done;
  - calls `<laching.path>/tools/hooks/hook.py` directly from Codex or Copilot instead of through the app's
    .agents/hooks/hook.py wrapper, or runs the Copilot hook
    under the camelCase preToolUse or postToolUse, whose payload isn't the one it reads (COPILOT_TOOL_EVENTS);
  - has a skill in .agents/skills named like one of tools/skills that isn't a link into `<laching.path>/tools/skills/`
    (the app's own words for a skill go in .agents/notes/<skill>.md);
  - lacks a .github/skills or .junie/skills link to ../.agents/skills, a required skill or a shared reviewer;
  - still describes a retired agent, owner label or store policy, or sets up a stale SDK or npm cache;
  - has a `store.microsoft` the schema refuses;
  - has an AGENTS.md that lacks one of Laching's shared sections (tools/agents/shared.md, `{laching}` read as
    laching.path) between its `<!-- laching: <heading> -->` and `<!-- /laching -->` lines, words one differently,
    leaves a marker unclosed or keeps a section Laching no longer ships (`companion.py agents` writes them; what is the
    app's own goes after a closing line);
  - has an XcodeGen spec (mac.projectSpec) that links LachingCompanion without including
    `<laching.path>/tools/xcodegen/companion-mac.yml` with relativePaths: false, or includes it and builds no target
    on its LachingCompanionApp template.
`conform.allow` in companion.json lists the files that are the app's own on purpose, each with why.
"""

from __future__ import annotations

import json
import posixpath
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import companion  # noqa: E402

WRAPPER_LINES = 12
SCRIPT_SUFFIXES = {".py", ".sh", ".ps1"}
# Names apps gave what a tool now does, by the tool that does it.
RETIRED = {"store-packages": "windows/store-release.ps1"}
# Where an app's workflow builds its own Store packages.
FORKED_BUILD = re.compile(r"GenerateAppxPackageOnBuild|makeappx|smoke-package")
REUSABLE = re.compile(r"(?m)^[ \t]*uses:[ \t]*['\"]?[\w.-]+/laching/\.github/workflows/([\w.-]+)\.ya?ml@([\w./-]+)")
SKIPPED_DIRS = {"node_modules", "build", ".git"}
# An app's workflows named like the ones Laching ships (by name without the extension) → the reusable workflow it calls.
CALLERS = {"core": "core-linux", "regenerate-vectors": "vectors-linux"}
# Copilot runs the shared Linux setup as a step.
COPILOT_SETUP = "copilot-setup-steps"
SETUP_LINUX = re.compile(r"setup-linux\.sh\b")
# What a wrapper does besides calling its tool, by kind: (what's missing, the code that does it). It hands the tool the
# app's root, so the tool works from any folder, forwards every argument and keeps the exit status. A shell variable
# reaches the tool only exported, or as an assignment in front of the exec itself (not one ended by ;, && or ||).
RUNPY = r"""runpy\.run_path\((.|\n)*?run_name\s*=\s*["']__main__["']"""
WRAPPER_FORM = {
    ".sh": (("export COMPANION_ROOT", r"^\s*export\s+([^#\n]*\s)?COMPANION_ROOT\b"
             r"|^[ \t]*COMPANION_ROOT=(?!.*(;|&&|\|\|)[ \t]*exec\b).*[ \t]exec[ \t]"),
            ('forward its arguments ("$@")', r'"\$@"'),
            ("keep the exit status (exec)", r"(^|[\s;&|])exec\s")),
    # runpy.run_path(..., run_name="__main__") runs the tool in this process: sys.argv[1:] and its SystemExit carry over.
    # Without run_name the tool's main block never runs, and the wrapper quietly does nothing.
    ".py": (("set os.environ[\"COMPANION_ROOT\"]", r"""os\.environ\[\s*["']COMPANION_ROOT["']\s*\]\s*=(?!=)"""
             r"""|os\.environ\.(setdefault|update)\(.*COMPANION_ROOT|["']COMPANION_ROOT["']\s*:"""),
            ('forward its arguments (sys.argv[1:], or runpy.run_path(..., run_name="__main__"))',
             rf"sys\.argv\[1:\]|{RUNPY}"),
            ('keep the exit status (os.execv, sys.exit(subprocess.call(...)) or runpy.run_path(..., run_name="__main__"))',
             rf"os\.exec\w*\(|(sys\.exit|SystemExit)\((subprocess\.call\(|.*\.returncode)|{RUNPY}")),
    # PowerShell's names ignore case.
    ".ps1": (("set $env:COMPANION_ROOT", r"(?i)\$env:COMPANION_ROOT\s*="), ("forward its arguments (@args)", r"(?i)@args\b"),
             ("keep the exit status (exit $LASTEXITCODE)", r"(?i)exit\s+\$LASTEXITCODE")),
}
# setup-linux.sh's first step in a clone made without its submodules.
BOOTSTRAP = re.compile(r"\bgit\b.*\bsubmodule\s+update\b.*--init")
# A literal true, block or flow style: an expression (${{ !inputs.commit }}) decides per run and passes. In a flow
# mapping the key follows its `{` or a comma, and an expression's braces before it (group: ci-${{ github.ref }}) don't
# end the mapping; a comment after it isn't the setting.
CANCELS = re.compile(r"""^\s*(concurrency\s*:\s*\{([^#\n]*?[{,])?\s*)?['"]?cancel-in-progress['"]?\s*:\s*['"]?true\b""",
                     re.I | re.M)
# The app wrapper and the hook configurations that call it.
HOOK_WRAPPER = ".agents/hooks/hook.py"
HOOK_CALLERS = re.compile(r"\.codex/config\.toml|\.github/hooks/[^/]+\.json")
# Copilot's tool events by the name an app's .github/hooks/*.json gives them: under the camelCase names Copilot sends
# toolName and toolArgs with its own tool names (bash, view, edit, create), under the PascalCase ones the tool_name and
# tool_input the hook expects. agentStop has only its camelCase name.
COPILOT_TOOL_EVENTS = {"preToolUse": "PreToolUse", "postToolUse": "PostToolUse"}
# A command that runs hook.py, by any path: the app's wrapper or Laching's own.
RUNS_HOOK = re.compile(r"(?<![\w.-])hook\.py(?![\w.-])")


def tool_paths(tools: Path = TOOLS) -> list[str]:
    """Every tool script's path under tools/ (tests, skills and the landing package aside)."""
    return [path.relative_to(tools).as_posix() for path in sorted(tools.rglob("*"))
            if path.suffix in SCRIPT_SUFFIXES and path.relative_to(tools).parts[0] not in ("tests", "skills", "landing")
            and path.is_file()]


def tool_names(tools: Path = TOOLS) -> dict[str, str]:
    """Every tool script's name without its extension → its path under tools/, plus the retired names."""
    names = dict(RETIRED)
    for path in tool_paths(tools):
        names.setdefault(Path(path).stem, path)
    return names


def tracked(root: Path) -> list[str]:
    """The app's files, root-relative with forward slashes: what git tracks or would (submodules are one entry each), else every
    file outside the usual build folders."""
    done = companion.git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if done.returncode == 0:
        return [name for name in done.stdout.split("\0") if name]
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*")
                  if path.is_file() and not SKIPPED_DIRS & set(path.relative_to(root).parts))


def code_lines(text: str, suffix: str) -> list[str]:
    """The lines that do something: no blank lines, comments, PowerShell comment blocks or a Python docstring."""
    lines, block = [], None
    for line in text.splitlines():
        stripped = line.strip()
        if block:
            if block in stripped:
                block = None
            continue
        if not stripped or stripped.startswith("#") and not stripped.startswith("#>"):
            continue
        if suffix == ".ps1" and stripped.startswith("<#"):
            block = None if "#>" in stripped[2:] else "#>"
            continue
        if suffix == ".py" and stripped[:3] in ('"""', "'''") and not lines:
            quote = stripped[:3]
            block = None if stripped.count(quote) >= 2 and len(stripped) > 3 else quote
            continue
        lines.append(stripped)
    return lines


def flat(text: str) -> str:
    """The script with forward slashes and os.path.join's "laching", "tools" as laching/tools."""
    return re.sub(r"""["']\s*,\s*["']""", "/", text.replace("\\", "/"))


def delegates(text: str, laching: str) -> bool:
    """Whether a script names Laching's tools folder: laching/tools/... with either slash, or os.path.join's
    "laching", "tools"."""
    return f"{laching.strip('/')}/tools/" in flat(text)


def form_problems(code: list[str], suffix: str, own: str, laching: str) -> list[str]:
    """What a wrapper's code (code_lines) leaves out of WRAPPER_FORM, the call of its own tool (`own`, its path under
    tools/: windows/screenshots.ps1, not screenshots.sh) first."""
    text = "\n".join(code)
    tool = f"{laching.strip('/')}/tools/{own}"
    missing = [] if re.search(rf"{re.escape(tool)}(?![\w.-])", flat(text)) else [f"call {laching}/tools/{own}"]
    return missing + [what for what, pattern in WRAPPER_FORM[suffix] if not re.search(pattern, text, re.MULTILINE)]


def bootstrapped(code: list[str], laching: str) -> bool:
    """Whether setup-linux.sh checks out the submodule no later than the first line that names Laching's tools."""
    first = next((i for i, line in enumerate(code) if delegates(line, laching)), len(code))
    return any(BOOTSTRAP.search(line) for line in code[:first + 1])


def wrapper_problems(config: companion.Config, files: list[str], allowed: set[str]) -> list[str]:
    names = tool_names()
    # screenshots.ps1 wraps windows/screenshots.ps1, not screenshots.sh.
    alike = {Path(path).name: path for path in reversed(tool_paths())}
    laching = config.get("laching.path", "laching")
    problems = []
    for name in files:
        path = Path(name)
        if path.suffix not in SCRIPT_SUFFIXES and path.stem not in RETIRED:
            continue
        if path.stem not in names or name in allowed or name.startswith(laching.rstrip("/") + "/"):
            continue
        file = config.root / name
        if not file.is_file():
            continue
        try:
            text = file.read_text("utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        # store-listing/microsoft/push.py is push-microsoft.py's copy, not push.py's (google/push.py push-google.py's).
        own = names.get(f"{path.stem}-{path.parent.name}") or alike.get(path.name) or names[path.stem]
        tool = f"{laching}/tools/{own}"
        if not delegates(text, laching):
            problems.append(f"{name}: a copy of {tool}: delete it and run the tool, make it a wrapper that calls it, "
                            "or, when it is the app's own and not a copy, list it in conform.allow with why")
        elif len(code := code_lines(text, path.suffix)) > WRAPPER_LINES:
            problems.append(f"{name}: {len(code)} lines of code around {tool}: a wrapper only "
                            f"calls the tool (at most {WRAPPER_LINES}); move the rest into the tool, or into "
                            "conform.allow with why")
        elif path.suffix in WRAPPER_FORM and (missing := form_problems(code, path.suffix, own, laching)):
            said = missing[0] if len(missing) == 1 else f"{', '.join(missing[:-1])} or {missing[-1]}"
            problems.append(f"{name}: a wrapper of {tool} that doesn't {said}: see the templates in "
                            f"{laching}/tools/README.md, *Staying on Laching's tools*")
        if path.stem == "setup-linux" and delegates(text, laching) and not bootstrapped(code_lines(text, path.suffix), laching):
            problems.append(f"{name}: runs {tool} before checking out {laching}/, which a clone made without its "
                            f"submodules lacks: check it out first ([ -f ... ] || git -C \"$COMPANION_ROOT\" submodule "
                            f"update --init {laching})")
    return problems


def workflow_code(root: Path, name: str) -> str | None:
    """A workflow without its comment lines; None for a file that can't be read."""
    try:
        text = (root / name).read_text("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def landing_workflow_problems(config: companion.Config, allowed: set[str]) -> list[str]:
    """The landing may be a gitlink. Its own workflows are absent from the app's git ls-files."""
    root = config.path("landing.dir")
    if not root or root == config.root or not root.is_dir():
        return []
    tag = config.get("laching.tag")
    problems = []
    deploy = False
    for path in companion.workflow_files(root):
        name = companion.rel(path, config.root)
        if path.stem == "deploy":
            deploy = True
        if name in allowed:
            continue
        code = workflow_code(config.root, name) or ""
        calls = REUSABLE.findall(code)
        for workflow, ref in calls:
            if tag and ref != tag:
                problems.append(f"{name}: calls {workflow}.yml@{ref}, but the app pins Laching {tag}: call it @{tag}")
        if path.stem == "deploy" and (not any(w == "landing-deploy" for w, _ in calls)
                                      or re.search(r"(?m)^\s*(?:runs-on|steps):", code)):
            problems.append(f"{name}: call Laching's landing-deploy.yml@{tag or 'vX.Y.Z'} instead of copying its steps")
    if not deploy and companion.landing_pin(config):
        problems.append(f"{companion.rel(root, config.root)}/.github/workflows: no deploy.yml calls landing-deploy.yml")
    return problems


def workflow_problems(config: companion.Config, files: list[str]) -> list[str]:
    tag = config.get("laching.tag")
    problems, called = [], set()
    for name in files:
        if not re.match(r"\.github/workflows/[^/]+\.ya?ml$", name) or (code := workflow_code(config.root, name)) is None:
            continue
        if match := FORKED_BUILD.search(code):
            problems.append(f"{name}: builds the Store packages itself ({match.group(0)}): call Laching's "
                            "windows-release.yml or windows-app.yml (uses: vmihalachi/laching/.github/workflows/...)")
        for workflow, ref in REUSABLE.findall(code):
            called.add(workflow)
            if tag and ref != tag:
                problems.append(f"{name}: calls {workflow}.yml@{ref}, but the app pins Laching {tag}: call it @{tag}")
    if config.get("windows.app"):
        for workflow in ("windows-release", "windows-app"):
            if workflow not in called:
                problems.append(f".github/workflows: no workflow calls Laching's {workflow}.yml (the app has windows.app)")
    if config.get("mac") and "macos-app" not in called:
        problems.append(".github/workflows: no workflow calls Laching's macos-app.yml (the app has mac)")
    return problems


def run_lines(code: str) -> list[str]:
    """The shell of a workflow's `run:` steps, line by line (a block's too), without comments: not a step's name."""
    lines, indent = [], None
    for line in code.splitlines():
        if indent is not None and (not line.strip() or len(line) - len(line.lstrip()) > indent):
            lines.append(line.strip())
            continue
        indent = None
        if match := re.match(r"(\s*)(-\s+)?run:\s*(.*)", line):
            if re.fullmatch(r"[|>][-+]?\s*(#.*)?", match.group(3)):
                indent = len(match.group(1)) + len(match.group(2) or "")
            else:
                lines.append(match.group(3))
    return [re.sub(r"(^|\s)#.*", "", line) for line in lines]


def shared_workflow_problems(config: companion.Config, files: list[str], allowed: set[str]) -> list[str]:
    """The app's core.yml, regenerate-vectors.yml and copilot-setup-steps.yml, by file name, each a copy unless it uses
    Laching's (a renamed copy passes)."""
    tag = config.get("laching.tag") or "vX.Y.Z"
    problems = []
    for name in files:
        match = re.fullmatch(r"\.github/workflows/([^/]+)\.ya?ml", name)
        if not match or name in allowed or match.group(1) not in (*CALLERS, COPILOT_SETUP):
            continue
        if (code := workflow_code(config.root, name)) is None:
            continue
        if match.group(1) == COPILOT_SETUP:
            if not any(SETUP_LINUX.search(line) for line in run_lines(code)):
                problems.append(f"{name}: sets up its own tools: its steps are actions/checkout with submodules, "
                                "actions/setup-node for Node 24 and `run: scripts/setup-linux.sh`")
        elif (reusable := CALLERS[match.group(1)]) not in {workflow for workflow, _ in REUSABLE.findall(code)}:
            problems.append(f"{name}: a copy of Laching's {reusable}.yml: call it instead "
                            f"(uses: vmihalachi/laching/.github/workflows/{reusable}.yml@{tag})")
    return problems


def triggers(code: str) -> set[str] | None:
    """The events that start a workflow, from its top-level `on:` as a word, a one-line list, a one-line mapping (its
    top-level keys: `{workflow_dispatch: {inputs: …}}` is one event), or a block of events (a mapping or a list); None
    for a workflow without one, or with one written another way."""
    lines = code.splitlines()
    for at, line in enumerate(lines):
        if not (match := re.match(r"""(?:on|"on"|'on')\s*:(.*)""", line)):
            continue
        value = re.sub(r"(^|\s)#.*", "", match.group(1)).strip()
        if value.startswith("["):
            return set(re.findall(r"[\w-]+", value)) if value.endswith("]") else None
        if value.startswith("{"):
            if not value.endswith("}"):
                return None
            # The nested mappings and lists go, innermost first, leaving the keys at the top: `a: , b`.
            inner, nested = value[1:-1], re.compile(r"\{[^{}\[\]]*\}|\[[^{}\[\]]*\]")
            while nested.search(inner):
                inner = nested.sub("", inner)
            keys = [re.fullmatch(r"""\s*['"]?([\w-]+)['"]?\s*(:.*)?""", item) for item in inner.split(",")
                    if item.strip()]
            return {key.group(1) for key in keys} if keys and all(keys) else None
        if value:
            return {value.strip("'\"")} if re.fullmatch(r"""['"]?[\w-]+['"]?""", value) else None
        events, indent = set(), None
        for child in lines[at + 1:]:
            depth = len(child) - len(child.lstrip())
            if not child.strip():
                continue
            if depth == 0 and not child.startswith("-"):
                break
            indent = depth if indent is None else indent
            if depth == indent and (event := re.match(r"""\s*(?:-\s+)?['"]?([\w-]+)""", child)):
                events.add(event.group(1))
        return events or None
    return None


def dispatch_problems(config: companion.Config, files: list[str], allowed: set[str]) -> list[str]:
    """The workflows only a dispatch starts that cancel the run in progress."""
    problems = []
    for name in files:
        if name in allowed or not re.fullmatch(r"\.github/workflows/[^/]+\.ya?ml", name):
            continue
        code = workflow_code(config.root, name)
        if code is not None and triggers(code) == {"workflow_dispatch"} and CANCELS.search(code):
            problems.append(f"{name}: runs only on workflow_dispatch and sets cancel-in-progress: true: no push supersedes "
                            "a run there, so a second dispatch on the same branch would only cancel a run that is nearly "
                            "done: set it to false")
    return problems


def hook_problems(config: companion.Config, files: list[str], allowed: set[str]) -> list[str]:
    """Check that Codex and Copilot route hook calls through the app wrapper."""
    laching = config.get("laching.path", "laching").strip("/")
    tool = f"{laching}/tools/hooks/hook.py"
    # Either slash, and JSON's doubled backslash.
    direct = re.compile("/+".join(map(re.escape, tool.split("/"))) + r"(?![\w.-])")
    problems, needs_wrapper = [], False
    for name in files:
        if name in allowed or not HOOK_CALLERS.fullmatch(name):
            continue
        try:
            text = (config.root / name).read_text("utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        commands = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
        if any(HOOK_WRAPPER in flat(cmd) or direct.search(flat(cmd)) for cmd in commands):
            needs_wrapper = True
        if count := sum(len(direct.findall(flat(command))) for command in commands):
            problems.append(f"{name}: calls {tool} itself ({count} hook(s)): call the app's wrapper, {HOOK_WRAPPER}, which "
                            "hands the hook the app's root (COMPANION_ROOT), as every agent's hooks do")
        if name.startswith(".github/hooks/"):
            problems += copilot_problems(name, text)
    if needs_wrapper and HOOK_WRAPPER not in allowed and HOOK_WRAPPER not in files:
        problems.append(f"{HOOK_WRAPPER}: missing: the wrapper of {tool} the agents' hooks call (the Python template in "
                        f"{laching}/tools/README.md, *Staying on Laching's tools*, with ../.. for the app's root)")
    return problems


def copilot_problems(name: str, text: str) -> list[str]:
    """A Copilot hooks file's tool events that run hook.py (the app's wrapper, or Laching's own) under their camelCase
    names (COPILOT_TOOL_EVENTS), each with the name that hands the hook what it reads. What isn't JSON, or the shape
    Copilot reads, has none."""
    try:
        hooks = json.loads(text).get("hooks")
    except (ValueError, AttributeError):
        return []
    problems = []
    for camel, pascal in COPILOT_TOOL_EVENTS.items():
        entries = hooks.get(camel) if isinstance(hooks, dict) else None
        if any(isinstance(entry, dict) and any(RUNS_HOOK.search(flat(str(entry.get(key, ""))))
                                               for key in ("bash", "powershell", "command"))
               for entry in (entries if isinstance(entries, list) else ())):
            problems.append(f"{name}: hooks.{camel} runs hook.py under Copilot's camelCase name, for which Copilot "
                            "sends toolName and toolArgs with its own tool names (bash, view, edit, create): name it "
                            f"{pascal}, for which it sends the tool_name and tool_input the hook reads (agentStop keeps its name)")
    return problems


def link_target(root: Path, name: str) -> str | None:
    """Where the skill at `name` links: git's record of the link (mode 120000), else the file system's (a symlink, or,
    outside a git checkout, the one-line text file a copy without symlinks leaves); None for a folder or a file of its
    own. In a checkout git records every link, so an untracked file (a README) is never one."""
    path = root / name
    if path.is_symlink():
        return path.readlink().as_posix()
    done = companion.git(root, "ls-files", "-s", "--", name)
    entries = [line.split() for line in done.stdout.splitlines()] if done.returncode == 0 else []
    if entries:
        if len(entries) == 1 and entries[0][0] == "120000" and entries[0][3] == name:
            blob = companion.git(root, "cat-file", "-p", entries[0][1])
            return blob.stdout.strip()
        return None
    if done.returncode != 0 and path.is_file() and path.stat().st_size < 256:
        text = path.read_text("utf-8", errors="replace").strip()
        return text if re.fullmatch(r"[\w./-]+", text) else None
    return None


REQUIRED_SKILLS = ("promote-from-app", "release-android", "review-invariants")
REVIEWERS = (".codex/agents/invariants-reviewer.toml", ".github/agents/invariants-reviewer.agent.md")


def review_problems(config: companion.Config, allowed: set[str]) -> list[str]:
    """Apps with agent skills share the review steps and the entry points that invoke them."""
    if not any(present(config.root, folder) for folder in (".agents/skills", ".github/skills", ".junie/skills")):
        return []
    problems = []
    laching = config.get("laching.path", "laching").strip("/")
    for skill in REQUIRED_SKILLS:
        name = f".agents/skills/{skill}"
        path = config.root / name
        if name not in allowed and not (path.exists() or path.is_symlink()):
            problems.append(f"{name}: missing: ln -s ../../{laching}/tools/skills/{skill} {name}")
    for name in REVIEWERS:
        if name in allowed:
            continue
        path = config.root / name
        source = f"tools/skills/review-invariants/agents/{path.name}"
        target = link_target(config.root, name)
        if target is not None:
            if target == f"../../{laching}/{source}":
                continue
        elif path.is_file() and path.read_text("utf8") == (TOOLS.parent / source).read_text("utf8"):
            continue
        problems.append(f"{name}: missing or changed reviewer: copy {laching}/{source} to {name}")
    return problems


def skill_problems(config: companion.Config) -> list[str]:
    folder = config.root / ".agents" / "skills"
    laching = config.get("laching.path", "laching").strip("/")
    ours = {path.name for path in (TOOLS / "skills").iterdir() if (path / "SKILL.md").is_file()}
    problems = []
    if not folder.is_dir():
        return problems
    for entry in sorted(folder.iterdir()):
        if entry.name not in ours:
            continue
        name = f".agents/skills/{entry.name}"
        target = link_target(config.root, name)
        want = f"../../{laching}/tools/skills/{entry.name}"
        if target is None:
            problems.append(f"{name}: a copy of {laching}/tools/skills/{entry.name}: link it (ln -s {want} {name}) and "
                            f"move what is the app's own to .agents/notes/{entry.name}.md")
        elif target.rstrip("/") != want:
            problems.append(f"{name}: links to {target}, not {want}")
    return problems


def present(root: Path, name: str) -> bool:
    """Whether the app has `name`, as a file, folder or link, on disk or in git."""
    path = root / name
    if path.exists() or path.is_symlink():
        return True
    done = companion.git(root, "ls-files", "--", name)
    return done.returncode == 0 and bool(done.stdout.strip())


def skill_link_problems(config: companion.Config, allowed: set[str]) -> list[str]:
    """Check that Copilot and Junie can find the shared skills folder."""
    folder = config.root / ".agents" / "skills"
    if not folder.is_dir():
        return []
    want = {name: "../.agents/skills" for name in (".github/skills", ".junie/skills")}
    problems = []
    for name, target in want.items():
        if name in allowed:
            continue
        if not present(config.root, name):
            problems.append(f"{name}: missing: ln -s {target} {name}")
        elif (found := link_target(config.root, name)) is None:
            problems.append(f"{name}: a folder of its own: make it a link (ln -s {target} {name})")
        elif found.rstrip("/") != target:
            problems.append(f"{name}: links to {found}, not {target}")
    return problems


def store_problems(config: companion.Config) -> list[str]:
    microsoft = config.get("store.microsoft")
    if microsoft is None:
        return []
    schema = json.loads(companion.SCHEMA.read_text("utf8"))
    part = schema["properties"]["store"]["properties"]["microsoft"]
    return [f"companion.json: {problem}" for problem in companion.validate(microsoft, part, "store.microsoft")]


# MARK: AGENTS.md

AGENTS = "AGENTS.md"
SHARED = TOOLS / "agents" / "shared.md"
OPENS = re.compile(r"<!-- laching: (.+?) -->")
CLOSES = "<!-- /laching -->"


def shared_sections(laching: str = "laching") -> dict[str, str]:
    """tools/agents/shared.md's sections, by heading → the section, its `## ` line first and `{laching}` read as
    `laching`."""
    text = re.sub(r"\A<!--.*?-->\n", "", SHARED.read_text("utf8"), flags=re.S).replace("{laching}", laching)
    return {part.split("\n", 1)[0]: f"## {part.strip()}" for part in re.split(r"(?m)^## ", text)[1:]}


def agents_parts(text: str) -> tuple[list[str | tuple[str, str]], list[str]]:
    """AGENTS.md as its lines, each of Laching's sections one (heading, the section between its markers) instead; and
    each marker never closed, as a problem."""
    lines = text.split("\n")
    parts: list[str | tuple[str, str]] = []
    unclosed = []
    at = 0
    while at < len(lines):
        opened = OPENS.fullmatch(lines[at].strip())
        if not opened:
            parts.append(lines[at])
            at += 1
            continue
        end = at + 1
        while end < len(lines) and lines[end].strip() != CLOSES and not OPENS.fullmatch(lines[end].strip()):
            end += 1
        if end == len(lines) or lines[end].strip() != CLOSES:
            unclosed.append(f"{AGENTS}: {lines[at].strip()} has no {CLOSES} before the next section of Laching's or "
                            "the end")
            parts.append(lines[at])
            at += 1
            continue
        parts.append((opened.group(1), "\n".join(lines[at + 1:end]).strip("\n")))
        at = end + 1
    return parts, unclosed


def agents_problems(config: companion.Config, files: list[str], allowed: set[str]) -> list[str]:
    """An app's AGENTS.md holds each of Laching's shared sections, as Laching words them, between its markers."""
    if AGENTS not in files or AGENTS in allowed or not (config.root / AGENTS).is_file():
        return []
    laching = config.get("laching.path", "laching").strip("/")
    shared = shared_sections(laching)
    source = f"{laching}/tools/agents/shared.md"
    command = f"python3 {laching}/tools/companion.py agents"
    parts, unclosed = agents_parts((config.root / AGENTS).read_text("utf8"))
    if unclosed:
        return unclosed
    held = [part for part in parts if isinstance(part, tuple)]
    problems = []
    for name, section in shared.items():
        found = [body for heading, body in held if heading == name]
        if not found:
            problems.append(f'{AGENTS}: lacks Laching\'s section "{name}" ({source}): {command} writes it')
        elif found[0] != section:
            problems.append(f'{AGENTS}: Laching\'s section "{name}" differs from {source}: {command} writes it back '
                            f"(what is the app's own goes after {CLOSES})")
        if len(found) > 1:
            problems.append(f'{AGENTS}: holds Laching\'s section "{name}" {len(found)} times: {command} keeps the first')
    for name in dict.fromkeys(heading for heading, _ in held if heading not in shared):
        problems.append(f'{AGENTS}: "{name}" is no section of Laching\'s ({source}): {command} removes it')
    return problems


def write_agents(config: companion.Config) -> int:
    """`companion.py agents`: Laching's shared sections into the app's AGENTS.md. A section between its markers is
    written over; an unmarked `## <heading>` of the same name becomes the section, the app's old text kept after it to
    prune; a missing one is appended; one Laching no longer ships is removed. 1, writing nothing, on a marker never
    closed."""
    path = config.root / AGENTS
    if not path.is_file():
        print(f"agents: no {AGENTS} at the app's root: write one with the app's own sections first", file=sys.stderr)
        return 1
    laching = config.get("laching.path", "laching").strip("/")
    shared = shared_sections(laching)
    text = path.read_text("utf8")
    parts, unclosed = agents_parts(text)
    if unclosed:
        for problem in unclosed:
            print(f"agents: {problem}", file=sys.stderr)
        return 1

    def block(name: str) -> list[str]:
        return [f"<!-- laching: {name} -->", *shared[name].split("\n"), CLOSES]

    marked = {part[0] for part in parts if isinstance(part, tuple)}
    done: set[str] = set()
    adopted, removed = [], []
    out: list[str] = []
    for at, part in enumerate(parts):
        if isinstance(part, tuple):
            name = part[0]
            if name in shared and name not in done:
                out += block(name)
                done.add(name)
                continue
            removed.append(name)
            following = parts[at + 1] if at + 1 < len(parts) else None
            if out and out[-1].strip() == "" and (following is None or following == ""):
                out.pop()
            continue
        heading = re.fullmatch(r"##\s+(.+?)\s*", part)
        if heading and heading.group(1) in shared and heading.group(1) not in marked | done:
            out += block(heading.group(1))
            done.add(heading.group(1))
            adopted.append(heading.group(1))
            continue
        out.append(part)
    added = [name for name in shared if name not in done]
    for name in added:
        while out and out[-1].strip() == "":
            out.pop()
        out += ["", *block(name)]
    result = "\n".join(out).rstrip("\n") + "\n"
    if result == text:
        print(f"agents: {AGENTS} already holds Laching's sections")
        return 0
    path.write_text(result, "utf8")
    said = [f"{label}: {', '.join(names)}" for label, names in
            (("added", added), ("in place of the app's own heading, its old text left below to prune", adopted),
             ("removed", removed)) if names]
    print(f"agents: wrote Laching's sections into {AGENTS}" + (f" ({'; '.join(said)})" if said else ""))
    return 0


# MARK: the Mac project

TEMPLATE = "tools/xcodegen/companion-mac.yml"


def yaml_scalar(value: str) -> str:
    """A YAML scalar as written on one line: its comment and quotes away."""
    value = re.sub(r"\s+#.*$", "", value).strip()
    return value[1:-1] if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"" else value


def includes(text: str) -> list[tuple[str, bool]]:
    """The XcodeGen spec's top-level `include:` entries: (path, relativePaths), the latter true unless set false."""
    found = re.search(r"(?m)^include:[ \t]*(.*)\n((?:(?:[ \t]+.*|[ \t]*(#.*)?)\n)*)", text + "\n")
    if not found:
        return []
    inline = yaml_scalar(found.group(1))
    if inline.startswith("["):
        return [(yaml_scalar(item), True) for item in inline.strip("[]").split(",") if item.strip()]
    if inline:
        return [(inline, True)]
    entries = []
    items = re.split(r"(?m)^[ \t]*-[ \t]+", found.group(2))[1:]
    for item in items:
        item = item.strip()
        if item.startswith("{"):
            pairs = [pair.split(":", 1) for pair in item.strip("{}").split(",") if ":" in pair]
        elif re.match(r"[\w-]+:\s", item + " ") and not re.match(r"['\"]", item):
            pairs = [line.split(":", 1) for line in item.split("\n") if ":" in line and not line.strip().startswith("#")]
        else:
            entries.append((yaml_scalar(item.split("\n", 1)[0]), True))
            continue
        keys = {key.strip(): yaml_scalar(value) for key, value in pairs}
        entries.append((keys.get("path", ""), keys.get("relativePaths", "true").lower() not in ("false", "no")))
    return entries


def project_problems(config: companion.Config, files: list[str], allowed: set[str]) -> list[str]:
    """An XcodeGen spec that links the companion layer (LachingCompanion) includes Laching's template for the
    companion Mac app (tools/xcodegen/companion-mac.yml), with the app's paths, and builds a target on it. LachingCompanionUI
    alone (an iOS target's screenshot run) asks for nothing."""
    spec_name, mac_dir = config.get("mac.projectSpec"), config.get("mac.dir")
    if not spec_name or not mac_dir:
        return []
    name = posixpath.normpath(f"{mac_dir}/{spec_name}")
    if name not in files or name in allowed or not (config.root / name).is_file():
        return []
    text = (config.root / name).read_text("utf8")
    laching = config.get("laching.path", "laching").strip("/")
    want = posixpath.relpath(posixpath.normpath(f"{laching}/{TEMPLATE}"), posixpath.dirname(name) or ".")
    companion_layer = any(re.search(r"\bLachingCompanion\b", line) and not line.lstrip().startswith("#")
                          for line in text.splitlines())
    template = [(path, relative) for path, relative in includes(text)
                if posixpath.normpath(path).endswith(TEMPLATE)]
    if not template:
        if not companion_layer:
            return []
        return [f"{name}: links LachingCompanion without Laching's template: include {want} with relativePaths: false "
                "and build the app on templates: [LachingCompanionApp] (tools/README.md, *The Mac project*)"]
    problems = []
    path, relative = template[0]
    if posixpath.normpath(path) != posixpath.normpath(want):
        problems.append(f"{name}: includes {path}, not {want} (from mac.dir to laching.path)")
    if relative:
        problems.append(f"{name}: includes {path} with paths relative to it: add relativePaths: false, as the "
                        "template's paths are the app's")
    builds = re.search(r"(?m)^[ \t]*templates:[ \t]*\[[^\]#\n]*\bLachingCompanionApp\b"
                       r"|^[ \t]*templates:[ \t]*(#.*)?\n(?:[ \t]*(#.*)?\n)*?[ \t]*-[ \t]*LachingCompanionApp\b", text)
    if not builds:
        problems.append(f"{name}: includes Laching's template but builds no target on it: templates: [LachingCompanionApp]")
    return problems


def guidance_problems(config: companion.Config, files: list[str], allowed: set[str]) -> list[str]:
    """Catch obsolete guidance outside the shared sections, including comments in Copilot's setup workflow."""
    problems = []
    for name in (AGENTS, ".github/copilot-instructions.md", "docs/issues.md"):
        path = config.root / name
        if name in allowed or name not in files or not path.is_file():
            continue
        text = path.read_text("utf8")
        if "context-explorer" in text:
            problems.append(f"{name}: retired context-explorer agent: use context_explorer")
        if re.search(r"`manual`\s+(?:is|for|means|\()", text, re.I):
            problems.append(f"{name}: the label for work only the owner can do is `owner`")
        if config.get("windows.app") and re.search(r"\b(?:StoreKit only|only StoreKit|StoreKit alone)\b", text, re.I):
            problems.append(f"{name}: include the Microsoft Store in the platform store exception")
    for name in files:
        if name in allowed or not re.fullmatch(r"\.github/workflows/copilot-setup-steps\.ya?ml", name):
            continue
        path = config.root / name
        if not path.is_file():
            continue
        setup = path.read_text("utf8")
        channel = re.search(r"--channel (\d+)\.", (TOOLS / "setup-linux.sh").read_text("utf8"))
        if channel and any(v != channel[1] for v in re.findall(r"\.NET (\d+)\b", setup)):
            problems.append(f"{name}: stale .NET SDK in setup instructions: setup-linux.sh installs .NET {channel[1]}")
        landing = config.get("landing.dir")
        if landing and (config.root / landing / "package-lock.json").is_file():
            lock = f"{landing.rstrip('/')}/package-lock.json"
            code = workflow_code(config.root, name) or ""
            if not all(re.search(rf"""(?m)^\s*{key}:\s*['"]?{re.escape(value)}['"]?\s*(?:#.*)?$""", code)
                       for key, value in (("cache", "npm"), ("cache-dependency-path", lock))):
                problems.append(f"{name}: cache npm using cache-dependency-path: {lock}")
    return problems


def problems(config: companion.Config) -> list[str]:
    """Every way the app forks or drifts from Laching's tools, one message each."""
    allowed = {entry["path"] for entry in config.get("conform.allow", [])}
    files = tracked(config.root)
    return (wrapper_problems(config, files, allowed) + workflow_problems(config, files)
            + landing_workflow_problems(config, allowed) + shared_workflow_problems(config, files, allowed)
            + dispatch_problems(config, files, allowed)
            + hook_problems(config, files, allowed) + skill_problems(config)
            + review_problems(config, allowed) + skill_link_problems(config, allowed)
            + store_problems(config) + agents_problems(config, files, allowed)
            + guidance_problems(config, files, allowed) + project_problems(config, files, allowed))


def check(config: companion.Config) -> int:
    found = problems(config)
    for problem in found:
        print(f"conform: {problem}")
    if found:
        print(f"{len(found)} problem(s): the app should use Laching's tools, not copies (laching/tools/conform.py says "
              "what each rule wants)", file=sys.stderr)
        return 1
    print("conform: ok")
    return 0


# MARK: apps


def _tags(checkout: Path) -> list[str]:
    done = companion.git(checkout, "tag", "--list", "v*", "--sort=-v:refname")
    return [tag for tag in done.stdout.split() if re.fullmatch(r"v\d+\.\d+\.\d+", tag)]


def app_folders(laching: Path) -> list[Path]:
    """The companion apps next to this Laching checkout (a folder with a companion.json; not a git worktree)."""
    return [manifest.parent for manifest in sorted(laching.parent.glob(f"*/{companion.FILE}"))
            if (manifest.parent / ".git").is_dir()]


def apps(folders: list[Path], laching: Path = TOOLS.parent) -> int:
    """One line per app: the release it pins, how far behind the newest that is, the Laching checkout it is linked to
    (`companion.py link`), whether the pins that are left agree and whether it conforms; 1 when the apps pin different
    releases, or one is behind, linked or pinned to more than one release."""
    tags = _tags(laching)
    latest = tags[0] if tags else None
    if latest:
        ahead = companion.git(laching, "rev-list", "--count", f"{latest}..HEAD").stdout.strip()
        print(f"Laching: newest release {latest}, this checkout {ahead or '?'} commit(s) past it")
    pins, drift = {}, False
    for folder in folders:
        try:
            config = companion.load(folder, check=False)
        except SystemExit as error:
            print(f"  {folder.name}: {error}")
            drift = True
            continue
        tag = config.get("laching.tag") or "?"
        pins[folder.name] = tag
        # A linked app isn't on a release, which is drift of its own: the link is named, and only the pins `link` left
        # alone are compared, as `companion.py pins` compares them there.
        linked = companion.linked_to(config)
        disagree = not companion.pins_agree(companion.pins(config, linked=False))
        behind = tags.index(tag) if tag in tags else None
        conform = problems(config)
        notes = [f"{behind} release(s) behind" if behind else "newest" if behind == 0 else "not a release tag"]
        if linked:
            notes.append(f"linked to {linked} (companion.py unlink)")
        if disagree:
            notes.append("its pins disagree (companion.py pins)")
        notes.append(f"{len(conform)} conform problem(s)" if conform else "conforms")
        print(f"  {folder.name}: {tag} ({', '.join(notes)})")
        drift |= bool(behind) or behind is None or disagree or bool(linked)
    if len(set(pins.values())) > 1:
        print("The apps pin different releases: tools/bump-apps.sh X.Y.Z moves them together.")
        drift = True
    return 1 if drift else 0
