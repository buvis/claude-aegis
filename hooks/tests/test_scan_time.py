"""Whole-call tests for hooks/dispatch.py on large Bash commands.

Runs the real dispatcher as a subprocess, so every Bash check counts toward
the measured wall time. A crashed or timed-out check also exits 2, so the
stderr text separates a real verdict from a failure to judge.

A refusal has two forms: exit 2 with the reason on stderr, or exit 0 with a
"deny" decision and its reason in the stdout JSON. Each row names a phrase of
the expected reason, or None when the command must be allowed.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Optional

DISPATCH = Path(__file__).resolve().parents[1] / "dispatch.py"

COMMAND_CHARS = 300_000
# Below the 4 s at which the dispatcher blocks the call. Python 3.10 takes 2.1 s.
MAX_SECONDS = 3.5
STALL_SECONDS = 30

FAILURE_MARKERS = (
    "did not finish its checks",
    "dispatch: ",
    "the aegis check",
    "the aegis dispatcher failed",
)

DESTRUCTIVE = "Destructive command detected"
FORCE_PUSH = "force push"

# The checks give up on a very deep chain of prefixes and refuse it, so
# repeated "git " and "eval " are refused although they name no real call.
REPEATED_UNITS = (
    ("git ", DESTRUCTIVE),
    ("find ", "rg --files"),
    (">", None),
    ("tee ", None),
    ("& ", None),
    (";", None),
    ("'a' ", None),
    ("$(a) ", None),
    ("# x\n", None),
    ("while ", None),
)


def fill(unit: str, chars: int = COMMAND_CHARS) -> str:
    """Repeat unit up to about chars characters."""
    return unit * (chars // len(unit))


def large_commands() -> "list[tuple[str, str, Optional[str]]]":
    """Return (shape name, command, reason phrase) for every timed shape."""
    return [
        ("one double-quoted word", 'echo "' + fill("a") + '"', None),
        ("one bare word", "echo " + fill("a"), None),
        ("heredoc body", "cat <<'EOF'\n" + fill("a line of text\n") + "EOF", "`cat`"),
        ("nested eval", "eval " * 60 + fill("a "), DESTRUCTIVE),
        *((f"repeated {unit!r}", fill(unit), why) for unit, why in REPEATED_UNITS),
        (
            "git commit with repeated -m",
            "git commit " + fill("-m "),
            "conventional commit format",
        ),
        ("many coarse commits", fill("git commit -m feat(x): y\n"), None),
    ]


def padded_commands() -> "list[tuple[str, str, Optional[str]]]":
    """Return (name, command, reason phrase) for calls hidden in padding.

    Each refused row has an allowed row of the same shape, so neither
    "allow every large command" nor "refuse every large command" passes.
    """
    calls = fill("true; ")
    half = fill("true; ", COMMAND_CHARS // 2)
    words = "echo " + fill("a ")
    lines = fill("a line of text\n")
    script = "<<'EOF'\nrm -rf build\nEOF"
    return [
        ("rm after many calls", calls + "rm -rf build", DESTRUCTIVE),
        ("rm between many calls", half + "rm -rf build; " + half, DESTRUCTIVE),
        ("force push after many calls", calls + "git push --force", FORCE_PUSH),
        ("plain call after many calls", calls + "echo build", None),
        ("rm after many words", words + "; rm -rf build", DESTRUCTIVE),
        ("force push after many words", words + "; git push --force", FORCE_PUSH),
        ("rm as words of echo", words + "rm -rf build", None),
        ("rm after many comments", fill("# x\n") + "rm -rf build", DESTRUCTIVE),
        ("rm in a comment", fill("# x\n") + "# rm -rf build", None),
        ("shell input after many calls", calls + "bash " + script, DESTRUCTIVE),
        ("data input after many calls", calls + "sort " + script, None),
        (
            "rm at the end of large shell input",
            "bash <<'EOF'\n" + lines + "rm -rf build\nEOF",
            DESTRUCTIVE,
        ),
        (
            "rm at the end of large data input",
            "sort <<'EOF'\n" + lines + "rm -rf build\nEOF",
            None,
        ),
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


def refusal_reason(r: "subprocess.CompletedProcess[str]") -> Optional[str]:
    """Return the reason of a refusal (may be empty), or None if allowed."""
    if r.returncode == 2:
        return r.stderr.strip()
    if not r.stdout.strip():
        return None
    output = json.loads(r.stdout).get("hookSpecificOutput", {})
    if output.get("permissionDecision", "allow") == "allow":
        return None
    return output.get("permissionDecisionReason", "").strip()


class TestLargeCommandsFinish(unittest.TestCase):
    def check_verdict(self, command: str, phrase: Optional[str]) -> float:
        """Assert the verdict on command and return the wall time of the call."""
        with tempfile.TemporaryDirectory() as state_dir:
            start = time.monotonic()
            try:
                r = run_dispatch(command, state_dir)
            except subprocess.TimeoutExpired:
                self.fail(f"stalled: no verdict after {STALL_SECONDS} s")
            elapsed = time.monotonic() - start

        detail = (
            f"{elapsed:.2f} s, exit {r.returncode}, "
            f"stdout {r.stdout[:300]!r}, stderr {r.stderr[:300]!r}"
        )
        found = [marker for marker in FAILURE_MARKERS if marker in r.stderr]
        self.assertEqual(found, [], detail)
        self.assertIn(r.returncode, (0, 2), detail)
        reason = refusal_reason(r)
        if phrase is None:
            self.assertIsNone(reason, detail)
        else:
            self.assertIsNotNone(reason, "allowed, must be refused: " + detail)
            self.assertIn(phrase, reason, detail)
        return elapsed

    def test_scan_time(self) -> None:
        for shape, command, phrase in large_commands():
            with self.subTest(shape=shape):
                elapsed = self.check_verdict(command, phrase)
                self.assertLess(elapsed, MAX_SECONDS)

    def test_judges_a_call_hidden_in_large_padding(self) -> None:
        for name, command, phrase in padded_commands():
            with self.subTest(name=name):
                self.check_verdict(command, phrase)


if __name__ == "__main__":
    unittest.main()
