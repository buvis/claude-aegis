"""Shared helpers for aegis hooks.

Stdlib only. Python 3.11+. Safe to import from any PreToolUse hook script
shipped by this plugin.

Conventions
-----------
- Hooks read a single JSON object from stdin and signal allow/block via exit
  code: 0 = allow, 2 = block (with a human-readable reason on stderr).
"""

import contextlib
import io
import json
import sys
from collections.abc import Callable
from typing import Any, NoReturn

WORKING_DOC_EXTENSIONS = (".md", ".markdown", ".txt", ".rst")
# Folders of files that are thrown away: no linter reads them, no code uses them.
THROWAWAY_DIR_SEGMENTS = ("/docs/dev/tmp/", "/scratchpad/")


def read_input() -> dict[str, Any]:
    """Parse stdin as JSON. Return {} on TTY, empty input, or parse failure.

    Hooks must remain non-fatal on bad input so a malformed payload never
    blocks an otherwise-valid tool call.
    """
    if sys.stdin.isatty():
        return {}
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def block(reason: str) -> NoReturn:
    """Print reason to stderr and exit 2 (block the tool call)."""
    print(reason, file=sys.stderr)
    sys.exit(2)


def allow() -> NoReturn:
    """Exit 0 (allow the tool call)."""
    sys.exit(0)


class _PayloadStdin:
    """Minimal stdin stand-in that serves a JSON payload to read_input()."""

    def __init__(self, data: str) -> None:
        self._data = data

    def isatty(self) -> bool:
        return False

    def read(self) -> str:
        return self._data


def capture_main(
    main_func: Callable[[], object],
    payload: dict[str, Any],
) -> tuple[int, str, str]:
    """Run main_func() with payload served on stdin; return (code, stdout, stderr).

    An int SystemExit code or int return value becomes the exit code. A
    SystemExit with a message is code 1 with the message on stderr, as in a
    script. A SystemExit with no code and a non-int return value map to 0.
    Ordinary exceptions propagate after stdin is restored.
    """
    real_stdin = sys.stdin
    sys.stdin = _PayloadStdin(json.dumps(payload))
    out, err = io.StringIO(), io.StringIO()
    code = 0
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                result = main_func()
            except SystemExit as exc:
                result = exc.code
                if result is not None and not isinstance(result, int):
                    print(result, file=sys.stderr)
                    result = 1
            code = result if isinstance(result, int) else 0
    finally:
        sys.stdin = real_stdin
    return code, out.getvalue(), err.getvalue()
