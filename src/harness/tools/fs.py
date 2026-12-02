"""
File tools: explore (list_dir, read_file, grep) and change (write_file, edit_file).

Every path the model gives is resolved against the workspace root and refused if it
lands outside it. That is a minimal path check so the agent cannot wander into the repo;
real permissions and sandboxing are Phase 5.

Error messages are written for the model: they say what went wrong AND what to do next.
"""

import difflib
import os
import re
from pathlib import Path
from typing import Annotated

from harness.tools.registry import Registry

registry = Registry()

# Learning default: <repo>/workspace. HARNESS_WORKSPACE overrides it (tests use this).
_DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "workspace"
MAX_GREP_MATCHES = 100


def workspace_root() -> Path:
    """The directory the agent may touch. Read on every call so tests can redirect it."""
    return Path(os.environ.get("HARNESS_WORKSPACE", _DEFAULT_ROOT)).resolve()


def resolve_path(path: str) -> Path:
    """Resolve `path` inside the workspace; raise if it escapes (e.g. '../x' or '/etc')."""
    root = workspace_root()
    # resolve() follows symlinks too, so a link pointing outside is caught as well.
    full = (root / path).resolve()
    if not full.is_relative_to(root):
        raise PermissionError(f"path '{path}' is outside the workspace; use a relative path")
    return full


def _diff(path: str, before: str, after: str) -> str:
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
    )
    return "".join(lines) or "(no changes)"


@registry.tool
def list_dir(path: Annotated[str, "Directory relative to the workspace; '.' for its root"] = ".") -> str:
    """List the files and folders in a directory. Folders end with '/'. Start here to explore."""
    target = resolve_path(path)
    if not target.is_dir():
        raise NotADirectoryError(f"'{path}' is not a directory")
    entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name))
    return "\n".join(f"{e.name}/" if e.is_dir() else e.name for e in entries) or "(empty directory)"


@registry.tool
def read_file(
    path: Annotated[str, "File path relative to the workspace"],
    start_line: Annotated[int, "First line to return, 1-based"] = 1,
    end_line: Annotated[int, "Last line to return; 0 means to the end of the file"] = 0,
) -> str:
    """Read a text file with line numbers. Use start_line/end_line to read just a part of a big file."""
    target = resolve_path(path)
    if not target.is_file():
        raise FileNotFoundError(f"'{path}' is not a file; use list_dir to see what exists")
    lines = target.read_text().splitlines()
    if start_line < 1:
        raise ValueError("start_line must be >= 1")
    last = end_line or len(lines)
    if start_line > max(len(lines), 1):
        raise ValueError(f"start_line {start_line} is past the end: file has {len(lines)} lines")
    chosen = lines[start_line - 1 : last]
    return "\n".join(f"{n:>5}\t{text}" for n, text in enumerate(chosen, start=start_line)) or "(empty file)"


@registry.tool
def grep(
    pattern: Annotated[str, "Python regular expression to search for"],
    path: Annotated[str, "File or directory to search, relative to the workspace"] = ".",
) -> str:
    """Search files for a regex. Returns 'file:line: text' for each match (max 100)."""
    root = workspace_root()
    target = resolve_path(path)
    regex = re.compile(pattern)
    files = [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.is_file())
    matches: list[str] = []
    for file in files:
        if any(part.startswith(".") for part in file.relative_to(root).parts):
            continue  # skip hidden files and folders such as .git
        try:
            text = file.read_text()
        except UnicodeDecodeError:
            continue  # binary file
        for number, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                matches.append(f"{file.relative_to(root)}:{number}: {line}")
                if len(matches) >= MAX_GREP_MATCHES:
                    return "\n".join(matches) + f"\n(stopped at {MAX_GREP_MATCHES} matches; narrow the pattern or path)"
    return "\n".join(matches) or "No matches."


@registry.tool
def write_file(
    path: Annotated[str, "File path relative to the workspace"],
    content: Annotated[str, "Full new content of the file"],
) -> str:
    """Create a file, or overwrite it completely. To change part of an existing file, use edit_file."""
    target = resolve_path(path)
    before = target.read_text() if target.is_file() else ""
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    verb = "Overwrote" if before else "Created"
    return f"{verb} {path}\n{_diff(path, before, content)}"


@registry.tool
def edit_file(
    path: Annotated[str, "File path relative to the workspace"],
    old_string: Annotated[str, "Exact text to replace; must match exactly one place in the file"],
    new_string: Annotated[str, "Replacement text"],
) -> str:
    """Replace one exact piece of text in a file. Read the file first so old_string matches exactly."""
    target = resolve_path(path)
    if not target.is_file():
        raise FileNotFoundError(f"'{path}' is not a file; use write_file to create it")
    if not old_string:
        raise ValueError("old_string is empty; give the exact text to replace")
    before = target.read_text()
    count = before.count(old_string)
    if count == 0:
        raise ValueError("old_string not found; check whitespace and indentation, or re-read the file")
    if count > 1:
        # Refusing (instead of replacing the first one) is the point: the edit must be unambiguous.
        raise ValueError(f"old_string matches {count} places; add surrounding lines so it matches exactly one")
    after = before.replace(old_string, new_string)
    target.write_text(after)
    return f"Edited {path}\n{_diff(path, before, after)}"
