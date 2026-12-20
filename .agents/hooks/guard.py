#!/usr/bin/env python3
"""PreToolUse guard for Codex and Copilot: refuses to read a big or generated file whole, so the agent
reads the outline and then a range instead (agent-setup/README.md, *Token budget*). Fails open on any error.

A repository keeps a copy at .agents/hooks/guard.py (scaffold.sh adds it) and edits only GENERATED and BIG_LINES.
Wired twice with the same command, `python3 .agents/hooks/guard.py`:
  .codex/config.toml         [[hooks.PreToolUse]] matcher = "^Bash$"  (Codex reads files with its shell)
  .github/hooks/<repo>.json  preToolUse                               (the Copilot coding agent)
Copilot's camelCase preToolUse sends `toolName` with its own tool names (`view`, `str_replace_editor`, `bash`,
`powershell`) and `toolArgs`; the PascalCase event sends the standard names (`Read`, `Edit`, `Bash`). Both are judged here.
Exit code 2 blocks the call in Codex; the JSON line blocks it in Copilot.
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
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
WORD = r"(?:" + QUOTED.pattern + r"|[^\s'\"])"
PREFIX = re.compile(r"(?:\w+=" + WORD + r"*|\d*[<>]{1,2}\s*" + WORD + r"+|if|elif|while|until|then|do|else|!|\{|(?:[\w./-]*/)?"
                    r"(?P<wrapper>sudo|doas|xargs|time|timeout|command|builtin|exec|eval|env|nice|nohup|stdbuf|watch|caffeinate"
                    r"|arch|busybox|noglob|nocorrect|rtk|bash|sh|zsh|pwsh|powershell(?:\.exe)?))\s+")
OPTION = re.compile(r"(-\S+|\d[\w.]*)\s+")
VALUE = re.compile(WORD + r"+\s+")
TAKES_VALUE = {"sudo": {"-u", "-g", "--user", "--group"}, "doas": {"-u"}, "env": {"-u", "--unset", "-C", "--chdir"},
               "timeout": {"-s", "--signal", "-k", "--kill-after"}, "xargs": {"-I", "-J", "-E", "-d", "--delimiter"}}
WHOLE = re.compile(r"(?:[\w./-]*/|\\)?(cat|less|more|bat|nl|view|sed)(?![\w./-])")
FIND_EXEC = re.compile(r"(?:[\w./-]*/)?find\s+(?:" + WORD + r"+\s+)*?-exec(?:dir)?\s+")
SED_IN_PLACE = re.compile(r"--in-place(?:=|$)|-[Ealnrsuz]*[iI]")
READERS = {"read", "view"}  # Read, Copilot's view
EDITORS = {"str_replace_editor", "edit"}  # Copilot's str_replace_editor (`Edit` under PascalCase) reads with command "view"
SHELLS = {"bash", "shell", "powershell"}  # Copilot's bash and powershell (both `Bash` under PascalCase), Codex's shell
# PowerShell's readers (`cat` is one too), only as the command of a step: `type` is also a word to grep for.
PS_WHOLE = re.compile(r"^\s*(get-content|gc|type)(?![\w-])", re.I)
PS_RANGE = re.compile(r"\s-(totalcount|head|first|tail|last)[\s:]+[\d$(]", re.I)  # Get-Content's bounds, with a value
SED_RANGE = re.compile(r"(\d+|/[^/]*/)\s*,\s*(\d+|\$|\+\d+|/[^/]*/)\s*[pP](?!\w)|\b\d+\s*[pP]\b|/[^/]*/\s*[pP](?!\w)")


def deny(reason):
    reason = f"Blocked by .agents/hooks/guard.py: {reason}"
    print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}))  # Copilot
    print(reason, file=sys.stderr)  # Codex shows stderr with exit 2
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
    if args.get("limit") or args.get("offset"):  # Read
        return False
    view_range = args.get("view_range")
    if view_range is None and "view_range[0]" in args and "view_range[1]" in args:  # the flat keys, a range only as a pair
        view_range = [args["view_range[0]"], args["view_range[1]"]]
    if not view_range:
        return True
    if not isinstance(view_range, list) or not all(isinstance(number, int) for number in view_range):
        return False
    return len(view_range) < 2 or view_range[1] == -1 or (view_range[0] <= 1 and view_range[1] >= lines)


def steps(command, powershell):
    """Split at unquoted command boundaries. Keep pipes and semicolons in grep patterns and sed scripts."""
    escape, boundaries = ("`", "{}") if powershell else ("\\", "()`")
    outer_quotes = []
    start, quote, escaped = 0, "", False
    for i, char in enumerate(command):
        if escaped:
            escaped = False
            continue
        if char == escape and quote != "'":
            escaped = True
            continue
        if char == "(" and not powershell and (not quote or (quote == '"' and i and command[i - 1] == "$")):
            outer_quotes.append(quote)  # "$(...)" runs a command even inside double quotes
            quote = ""
        elif char == ")" and not quote and outer_quotes:
            quote = outer_quotes.pop()
        elif quote:
            quote = "" if char == quote else quote
            continue
        elif char in "'\"":
            quote = char
            continue
        if char == "&" and ((i and command[i - 1] in "<>|") or command.startswith("&>", i)):
            continue  # redirection, e.g. 2>&1
        if char in "|;&\n" + boundaries:
            yield command[start:i].strip()
            start = i + 1
    yield command[start:].strip()


def in_place(args):
    """Only sed's own options count. A script, a script filename or an operand after -- can start with -i."""
    words = iter(QUOTED.sub("''", args).split())
    for word in words:
        if word == "--":
            break
        if word in ("--expression", "--file") or re.fullmatch(r"-[Ealnrsuz]*[ef]", word):
            next(words, None)
        elif SED_IN_PLACE.match(word):
            return True
    return False


def command_start(segment):
    """Skip assignments, redirects, keywords and wrappers. A quoted shell script needs its own pass."""
    pos = 0
    while prefix := PREFIX.match(segment, pos):
        pos = prefix.end()
        wrapper = prefix["wrapper"]
        if not wrapper:
            continue
        while option := OPTION.match(segment, pos):
            pos = option.end()
            if option[1] == "--":
                break
            if option[1] in TAKES_VALUE.get(wrapper, ()):
                value = VALUE.match(segment, pos)
                if not value:
                    break
                pos = value.end()
            elif wrapper in ("bash", "sh", "zsh") and re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", option[1]):
                script = QUOTED.match(segment, pos)
                if script:
                    return pos, script[0][1:-1]
                break
    return pos, None


def whole_reads(command, powershell):
    """Yield the steps that print a file whole. Only inspect paths in the step doing the read."""
    for segment in steps(command, powershell):
        if powershell:
            segment = re.sub(r"^\$\w+\s*=\s*", "", segment)
        pos, script = command_start(segment)
        if script is not None:
            yield from whole_reads(script, False)
            continue
        find = FIND_EXEC.match(segment, pos)
        if find:
            pos = find.end()
        body = segment[pos:]
        reader = WHOLE.match(body)
        if reader and reader[1] == "sed":
            args = body[reader.end():]
            if SED_RANGE.search(args) or in_place(args):
                continue
        elif PS_WHOLE.match(body) or (reader and reader[1] == "cat"):
            if PS_RANGE.search(body):
                continue
        elif not reader:
            continue
        yield body if find and "{}" not in body else segment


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
        for segment in whole_reads(command, tool == "powershell"):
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
