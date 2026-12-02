"""
Shell tool: run a command inside the workspace.

This is the most powerful (and dangerous) tool: it can do anything the user can.
`cwd=workspace` only sets where it starts; it does NOT confine the command. Real
confinement (allow-lists, approval prompts) is Phase 5. The timeout and output cap
here protect the loop (a hung command or a flood of output), not the machine.
"""

import subprocess
from typing import Annotated

from harness.tools.fs import workspace_root
from harness.tools.registry import Registry

registry = Registry()

MAX_OUTPUT_CHARS = 10_000
MAX_TIMEOUT_S = 120


@registry.tool
def bash(
    command: Annotated[str, "Shell command to run, from the workspace root"],
    timeout: Annotated[int, "Seconds before the command is killed (max 120)"] = 30,
) -> str:
    """Run a shell command in the workspace and return its exit code and output (stdout and stderr)."""
    timeout = min(max(timeout, 1), MAX_TIMEOUT_S)
    try:
        done = subprocess.run(
            command,
            shell=True,
            cwd=workspace_root(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        partial = out.decode(errors="replace") if isinstance(out, bytes) else out
        raise TimeoutError(f"command killed after {timeout}s. Output so far:\n{_cap(partial)}") from exc
    output = _cap(done.stdout + done.stderr)
    # A non-zero exit is reported as data in the text, not as is_error: the tool itself worked
    # (e.g. a failing test run is information the model needs, not a broken tool call).
    return f"exit code: {done.returncode}\n{output}"


def _cap(text: str) -> str:
    """Keep the first MAX_OUTPUT_CHARS characters and say plainly that the rest was dropped."""
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + f"\n... (truncated: {len(text) - MAX_OUTPUT_CHARS} more characters)"
