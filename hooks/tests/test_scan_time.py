"""Whole-call time test for hooks/dispatch.py on large Bash commands.

Runs the real dispatcher as a subprocess, so every Bash check counts toward
the measured wall time. A crashed or timed-out check also exits 2, so the
stderr text separates a real verdict from a failure to judge.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

DISPATCH = Path(__file__).resolve().parents[1] / "dispatch.py"

COMMAND_CHARS = 300_000
MAX_SECONDS = 2.0
STALL_SECONDS = 30

FAILURE_MARKERS = (
    "did not finish its checks",
    "dispatch: ",
    "the aegis check",
    "the aegis dispatcher failed",
)

REPEATED_UNITS = (
    "git ",
    "find ",
    ">",
    "tee ",
    "& ",
    ";",
    "'a' ",
    "$(a) ",
    "# x\n",
    "while ",
)


def fill(unit: str) -> str:
    """Repeat unit up to about COMMAND_CHARS characters."""
    return unit * (COMMAND_CHARS // len(unit))


def large_commands() -> "list[tuple[str, str]]":
    """Return (shape name, command) for every shape in the contract."""
    return [
        ("one double-quoted word", 'echo "' + fill("a") + '"'),
        ("one bare word", "echo " + fill("a")),
        ("heredoc body", "cat <<'EOF'\n" + fill("a line of text\n") + "EOF"),
        ("nested eval", "eval " * 60 + fill("a ")),
        *((f"repeated {unit!r}", fill(unit)) for unit in REPEATED_UNITS),
        ("git commit with repeated -m", "git commit " + fill("-m ")),
    ]


def run_dispatch(command: str, state_dir: str) -> "subprocess.CompletedProcess[str]":
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("GATEGUARD_", "BUVIS_"))
    }
    env["GATEGUARD_STATE_DIR"] = state_dir
    return subprocess.run(
        [sys.executable, str(DISPATCH)],
        input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}),
        capture_output=True,
        text=True,
        timeout=STALL_SECONDS,
        env=env,
    )


class TestLargeCommandsFinish(unittest.TestCase):
    def test_scan_time(self) -> None:
        for shape, command in large_commands():
            with self.subTest(shape=shape), tempfile.TemporaryDirectory() as state_dir:
                start = time.monotonic()
                try:
                    r = run_dispatch(command, state_dir)
                except subprocess.TimeoutExpired:
                    self.fail(f"stalled: no verdict after {STALL_SECONDS} s")
                elapsed = time.monotonic() - start

                detail = f"{elapsed:.2f} s, exit {r.returncode}, stderr {r.stderr[:300]!r}"
                found = [marker for marker in FAILURE_MARKERS if marker in r.stderr]
                self.assertEqual(found, [], detail)
                self.assertIn(r.returncode, (0, 2), detail)
                self.assertLess(elapsed, MAX_SECONDS, detail)


if __name__ == "__main__":
    unittest.main()
