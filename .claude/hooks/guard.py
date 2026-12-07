#!/usr/bin/env python3
"""PreToolUse guard for Claude Code, Codex and Copilot: refuses to read a big or generated file whole, so the agent
reads the outline and then a range instead (agent-setup/README.md, *Token budget*). Fails open on any error.

A repository keeps a copy at .claude/hooks/guard.py (scaffold.sh adds it) and edits only GENERATED and BIG_LINES.
Wired three times with the same command, `python3 .claude/hooks/guard.py`:
  .claude/settings.json      PreToolUse, matcher "Read|Bash"          (Claude Code and the Copilot CLI)
  .codex/config.toml         [[hooks.PreToolUse]] matcher = "^Bash$"  (Codex reads files with its shell)
  .github/hooks/<repo>.json  preToolUse                               (the Copilot coding agent)
Copilot's camelCase preToolUse sends `toolName` with its own tool names (`view`, `str_replace_editor`, `bash`,
`powershell`) and `toolArgs`; the PascalCase event sends Claude Code's (`Read`, `Edit`, `Bash`). Both are judged here.
Exit code 2 blocks the call in Claude Code and Codex; the JSON line blocks it in Copilot.
"""
import json
import re
import sys
from pathlib import Path

BIG_LINES = 600  # a text file over this many lines is read by outline and range; 0 disables
GENERATED = [  # regexes on the path: generated files read by grep or a range whatever their size, e.g. r"\.Designer\.cs$"
    r"(^|/)conformance/[^/]+/",  # the vectors (scripts/conformance.sh), not conformance/README.md
    r"(^|/)Sources/LachingTesting/Fixtures/Fixture[^/]+Art\.swift$",  # scripts/fixture-art.sh, not FixtureArt.swift
    r"(^|/)tools/landing/package-lock\.json$",
]
OUTLINE = r"grep -n '^\(func\|class\|struct\|extension\|public\|##\)'"
WHOLE = re.compile(r"(^|[|;&(]\s*|\s)(cat|less|more|bat|nl|view)\b")  # readers that print a file whole
READERS = {"read", "view"}  # Claude Code's Read, Copilot's view
EDITORS = {"str_replace_editor", "edit"}  # Copilot's str_replace_editor (`Edit` under PascalCase) reads with command "view"
SHELLS = {"bash", "shell", "powershell"}  # Copilot's bash and powershell (both `Bash` under PascalCase), Codex's shell
# PowerShell's readers (`cat` is one too), only as the command of a step: `type` is also a word to grep for.
PS_WHOLE = re.compile(r"^\s*(get-content|gc|type)(?![\w-])", re.I)
PS_RANGE = re.compile(r"\s-(totalcount|head|first|tail|last)[\s:]+[\d$(]", re.I)  # Get-Content's bounds, with a value
SED_RANGE = re.compile(r"(\d+|/[^/]*/)\s*,\s*(\d+|\$|\+\d+|/[^/]*/)\s*[pP](?!\w)|\b\d+\s*[pP]\b|/[^/]*/\s*[pP](?!\w)")


def deny(reason):
    reason = f"Blocked by .claude/hooks/guard.py: {reason}"
    print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}))  # Copilot
    print(reason, file=sys.stderr)  # Claude Code and Codex show stderr with exit 2
    sys.exit(2)


def big(path, cwd):
    """The line count when `path` is a text file over BIG_LINES lines or a GENERATED one, else 0."""
    candidate = Path(path) if Path(path).is_absolute() else Path(cwd) / path
    generated = any(re.search(pattern, path.replace("\\", "/")) for pattern in GENERATED)
    try:
        if not candidate.is_file() or (not generated and candidate.stat().st_size < BIG_LINES):
            return 0
        data = candidate.read_bytes()
    except OSError:
        return 0
    if b"\0" in data[:4096]:
        return 0
    lines = data.count(b"\n")
    return lines if (BIG_LINES and lines > BIG_LINES) or generated else 0


def reason(path, lines):
    what = f"is generated ({lines:,} lines)" if any(re.search(g, path.replace("\\", "/")) for g in GENERATED) else f"is {lines:,} lines"
    return (f"{path} {what}: outline it first ({OUTLINE} {path}), then read a range "
            f"(Read with offset and limit, view with view_range [A, B] where B is not -1, `sed -n 'A,Bp'`, or "
            f"PowerShell's `Get-Content -TotalCount B | Select-Object -Last N`), never the whole file.")


def whole(args, lines):
    """True when a read of a file of `lines` lines names no range, or one that is the whole file. Copilot's view_range
    is [first, last] counted from 1: without `last`, or with -1, it runs to the end of the file. A shape this guard
    does not know is a range (fail open)."""
    if args.get("limit") or args.get("offset"):  # Claude Code's Read
        return False
    view_range = args.get("view_range")
    if view_range is None and "view_range[0]" in args and "view_range[1]" in args:  # the flat keys, a range only as a pair
        view_range = [args["view_range[0]"], args["view_range[1]"]]
    if not view_range:
        return True
    if not isinstance(view_range, list) or not all(isinstance(number, int) for number in view_range):
        return False
    return len(view_range) < 2 or view_range[1] == -1 or (view_range[0] <= 1 and view_range[1] >= lines)


def quoted(text, escape):
    """The quote that is still open at the end of `text` (the start of a shell command), else "". `escape` is the
    shell's escape character, which a single-quoted string does not have."""
    quote, escaped = "", False
    for char in text:
        if escaped:
            escaped = False
        elif char == escape and quote != "'":
            escaped = True
        elif quote:
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
    return quote


def main():
    event = json.load(sys.stdin)
    tool = str(event.get("tool_name") or event.get("toolName") or "").lower()
    args = event.get("tool_input") or event.get("toolArgs") or {}
    if isinstance(args, str):  # Copilot sends the arguments as a JSON string
        try:
            args = json.loads(args)
        except ValueError:
            args = {"command": args}
    cwd = event.get("cwd") or "."
    if tool in READERS or (tool in EDITORS and args.get("command") == "view"):
        path = args.get("file_path") or args.get("path") or ""
        if path and (lines := big(path, cwd)) and whole(args, lines):
            deny(reason(path, lines))
    elif tool in SHELLS:
        command = args.get("command", "")
        if isinstance(command, list):  # Codex sends argv
            command = " ".join(map(str, command))
        command = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?^\s*\1\s*$", "", command, flags=re.S | re.M)
        escape = "`" if tool == "powershell" else "\\"  # PascalCase names powershell `Bash`: it is then read as bash
        steps = re.split(r"(\|\||&&|[|;\n])", command)  # judge each simple command on its own; odd items are separators
        for index in range(0, len(steps), 2):
            segment = steps[index]
            unix = WHOLE.search(segment)
            powershell = PS_WHOLE.search(segment)
            if powershell and quoted("".join(steps[:index]), escape):  # it starts inside a quote: `grep 'func\|type' x`
                powershell = None
            bounded = powershell or (unix and unix.group(2) == "cat")  # bash's other readers have no such parameters
            reader = (unix or powershell) and not (bounded and PS_RANGE.search(segment))
            sed = re.search(r"\bsed\b", segment) and not SED_RANGE.search(segment)
            if not (reader or sed):
                continue
            previous = ""
            for word in segment.split():
                word = word.strip("'\"")
                if not word.startswith("-") and not previous.startswith(">") and (lines := big(word, cwd)):
                    deny(reason(word, lines))
                previous = word


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - a broken guard must not block work
        print(f"guard.py failed open: {error!r}", file=sys.stderr)
