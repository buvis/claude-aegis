"""Whole-call tests for hooks/dispatch.py on large Bash commands.

Runs the dispatcher as a subprocess, so every Bash check counts toward the
measured CPU time. Its deadline is longer here: a slow machine needs more than
4 s for some of these commands, and then there is no verdict to test. A crashed
or timed-out check also exits 2, so the stderr text separates a real verdict
from a failure to judge.

A refusal has two forms: exit 2 with the reason on stderr, or exit 0 with a
"deny" decision and its reason in the stdout JSON. Each row names a phrase of
the expected reason, or None when the command must be allowed.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Optional

from test_scan_growth import (
    SHRINK,
    STALL_SECONDS,
    assert_linear,
    children_cpu_seconds,
)

HOOKS = Path(__file__).resolve().parents[1]

COMMAND_CHARS = 300_000
DRIVER = (
    f"import sys; sys.path.insert(0, {str(HOOKS)!r}); import dispatch; "
    f"dispatch.DEADLINE_SECONDS = {STALL_SECONDS}; sys.exit(dispatch.run_hook())"
)
# `read_commands` in shell_parse.py stops at this many characters of payload.
PAYLOAD_CHARS = 1_000_000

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


def fill(unit: str, chars: int) -> str:
    """Repeat unit up to about chars characters."""
    return unit * (chars // len(unit))


def large_commands(chars: int) -> "list[tuple[str, str, Optional[str]]]":
    """Return (shape name, command, reason phrase) for every timed shape."""
    lines = fill("a line of text\n", chars)
    return [
        ("one double-quoted word", 'echo "' + fill("a", chars) + '"', None),
        ("one bare word", "echo " + fill("a", chars), None),
        ("heredoc body", "cat <<'EOF'\n" + lines + "EOF", "`cat`"),
        ("nested eval", "eval " * 60 + fill("a ", chars), DESTRUCTIVE),
        *((f"repeated {u!r}", fill(u, chars), why) for u, why in REPEATED_UNITS),
        (
            "git commit with repeated -m",
            "git commit " + fill("-m ", chars),
            "conventional commit format",
        ),
        ("many coarse commits", fill("git commit -m feat(x): y\n", chars), None),
    ]


def padded_commands(chars: int) -> "list[tuple[str, str, Optional[str]]]":
    """Return (name, command, reason phrase) for calls hidden in padding.

    Each refused row has an allowed row of the same shape, so neither
    "allow every large command" nor "refuse every large command" passes.
    """
    calls = fill("true; ", chars)
    half = fill("true; ", chars // 2)
    words = "echo " + fill("a ", chars)
    lines = fill("a line of text\n", chars)
    comments = fill("# x\n", chars)
    script = "<<'EOF'\nrm -rf build\nEOF"
    return [
        ("rm after many calls", calls + "rm -rf build", DESTRUCTIVE),
        ("rm between many calls", half + "rm -rf build; " + half, DESTRUCTIVE),
        ("force push after many calls", calls + "git push --force", FORCE_PUSH),
        ("plain call after many calls", calls + "echo build", None),
        ("rm after many words", words + "; rm -rf build", DESTRUCTIVE),
        ("force push after many words", words + "; git push --force", FORCE_PUSH),
        ("rm as words of echo", words + "rm -rf build", None),
        ("rm after many comments", comments + "rm -rf build", DESTRUCTIVE),
        ("rm in a comment", comments + "# rm -rf build", None),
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


def folder_commands(chars: int) -> "list[tuple[str, str, Optional[str]]]":
    """Return (name, command, None) for texts that the redirect check searches.

    It searches the text of a command only if the command cannot be read exactly
    (here for its array) and names a working-document folder. At half the size of
    the other texts, a quadratic search fails in all rows and takes minutes less.
    """
    return [
        (f"folder, then {u!r}", "a=(1); rg x docs/dev/tmp/; " + fill(u, chars // 2), None)
        for u in (">", "> $(a (b) ", "tee ", "tee $(a) ")
    ]


def characters_read(name: str, command: str) -> int:
    """Return the length of the command and of its many payloads, if it has them.

    Each `eval` of "nested eval" gives a payload nearly as long as the command,
    and the payload limit holds their sum about the same at both sizes.
    """
    payloads = PAYLOAD_CHARS // len(command) if name == "nested eval" else 0
    return len(command) * (1 + payloads)


def run_dispatch(command: str, state_dir: str) -> "subprocess.CompletedProcess[str]":
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("GATEGUARD_", "BUVIS_"))
    }
    env["GATEGUARD_STATE_DIR"] = state_dir
    return subprocess.run(
        [sys.executable, "-c", DRIVER],
        input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}),
        capture_output=True,
        text=True,
        timeout=STALL_SECONDS + 10,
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
        """Assert the verdict on command and return the CPU time of the call."""
        with tempfile.TemporaryDirectory() as state_dir:
            before = children_cpu_seconds()
            r = run_dispatch(command, state_dir)
            elapsed = children_cpu_seconds() - before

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

    def check_rows(
        self,
        rows: "Callable[[int], list[tuple[str, str, Optional[str]]]]",
    ) -> None:
        """Assert the verdict of each row at both sizes, and that its cost is linear."""
        small_rows = rows(COMMAND_CHARS // SHRINK)
        for (name, small, phrase), (_, full, _) in zip(small_rows, rows(COMMAND_CHARS)):

            def cost(command: str) -> float:
                seconds = self.check_verdict(command, phrase)
                return seconds / characters_read(name, command)

            with self.subTest(name=name):
                assert_linear(self, cost, small, full)

    def test_scan_time(self) -> None:
        self.check_rows(large_commands)

    def test_judges_a_call_hidden_in_large_padding(self) -> None:
        self.check_rows(padded_commands)

    def test_redirect_search_of_a_text_that_names_a_folder_is_linear(self) -> None:
        self.check_rows(folder_commands)


if __name__ == "__main__":
    unittest.main()
