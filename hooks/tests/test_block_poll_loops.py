"""Tests for hooks/block_poll_loops.py."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "block_poll_loops.py"
sys.path.insert(0, str(HOOK.parent))

import block_poll_loops

# The observed real-world antipattern: poll a task .output file for byte stability.
OBSERVED = (
    'f=/private/tmp/claude-501/x/tasks/bq1qn3o2e.output; prev=-1; stable=0; '
    'while true; do cur=$(wc -c < "$f" 2>/dev/null || echo 0); '
    'if [ "$cur" = "$prev" ]; then stable=$((stable+1)); else stable=0; fi; '
    'if [ "$stable" -ge 4 ]; then echo "output stable at $cur bytes"; break; fi; '
    'prev=$cur; sleep 5; done'
)

STEP = "Wait for the completion notification of the background task, then Read its output file."
NO_LOOP = "A background task sends a notification when it completes; no loop is needed."
# Built at run time so a search for the retired tool name finds nothing here.
RETIRED_TOOL = "Task" + "Output"


def run_hook(cmd: str | None) -> subprocess.CompletedProcess[str]:
    if cmd is None:
        payload = ""
    else:
        payload = json.dumps({"tool_input": {"command": cmd}})
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=5,
    )


class TestBlocks(unittest.TestCase):
    def test_blocks_observed_byte_stability_loop(self) -> None:
        r = run_hook(OBSERVED)
        self.assertEqual(r.returncode, 2)
        self.assertIn(STEP, r.stderr)

    def test_block_message_says_no_loop_is_needed_and_names_no_retired_tool(self) -> None:
        r = run_hook(OBSERVED)
        self.assertEqual(r.returncode, 2)
        self.assertIn(NO_LOOP, r.stderr)
        self.assertNotIn(RETIRED_TOOL, r.stderr)
        self.assertNotIn(RETIRED_TOOL, block_poll_loops.__doc__)

    def test_blocks_size_poll_with_break(self) -> None:
        # A size poll that breaks on stability is the real antipattern.
        cmd = 'while true; do c=$(wc -c < f); [ "$c" = "$p" ] && break; p=$c; sleep 5; done'
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)

    def test_blocks_until_sleep_stat(self) -> None:
        # `until <file-state>` makes the loop a completion poll.
        r = run_hook('until [ -s f ]; do stat f; sleep 1; done')
        self.assertEqual(r.returncode, 2)

    def test_blocks_output_file_break(self) -> None:
        r = run_hook('while :; do test -s run.output && break; sleep 1; done')
        self.assertEqual(r.returncode, 2)

    def test_blocks_kill0_pgrep_liveness_loop(self) -> None:
        # Process-liveness wait: no size check, no .output path - the loop runs
        # while a process is alive, which is itself a completion wait.
        cmd = (
            'while kill -0 $(pgrep -f sonnet-run.sh | head -1) 2>/dev/null; '
            'do sleep 5; done; echo done'
        )
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn(STEP, r.stderr)

    def test_blocks_until_pgrep_loop(self) -> None:
        r = run_hook('until [ -z "$(pgrep -f codex-run.sh)" ]; do sleep 3; done')
        self.assertEqual(r.returncode, 2)

    def test_blocks_while_condition_output_poll(self) -> None:
        # Completion test in the `while` header (no `break`) is still a task wait.
        r = run_hook('while [ ! -s job.output ]; do sleep 1; done')
        self.assertEqual(r.returncode, 2)

    def test_blocks_while_condition_existence_poll(self) -> None:
        r = run_hook('while ! test -f /tmp/x/tasks/job; do sleep 3; done')
        self.assertEqual(r.returncode, 2)

    def test_blocks_while_condition_size_threshold_poll(self) -> None:
        cmd = 'while [ $(wc -c < /tmp/x/tasks/job.output) -lt 1000 ]; do sleep 5; done'
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)


class TestAllows(unittest.TestCase):
    def test_allows_metric_loop_without_completion_exit(self) -> None:
        # A bare size loop that never breaks on the polled value is a live
        # monitor, not a task-completion wait.
        r = run_hook('while true; do wc -c < out; sleep 2; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_disk_usage_monitor(self) -> None:
        # The Monitor tool's own documented pattern.
        r = run_hook('while true; do du -sh /var/log; sleep 60; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_log_growth_monitor(self) -> None:
        r = run_hook('while true; do wc -l access.log; sleep 10; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_mtime_watch_monitor(self) -> None:
        r = run_hook('while true; do stat -c%Y src.c; sleep 1; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_bracket_one_monitor(self) -> None:
        # `while [ 1 ]` is an infinite monitor, same as `while true`.
        r = run_hook('while [ 1 ]; do du -sh /var/log; sleep 60; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_arith_true_monitor(self) -> None:
        r = run_hook('while (( 1 )); do stat -c%Y src.c; sleep 1; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_while_sleep_paced_monitor(self) -> None:
        r = run_hook('while sleep 5; do wc -l access.log; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_tasks_path_loop_without_exit(self) -> None:
        r = run_hook('while true; do cat /tmp/x/tasks/abc; sleep 3; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_legit_monitor_api_poll(self) -> None:
        r = run_hook('while true; do gh api repos/o/r/issues/1; sleep 30; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_until_grep_ready(self) -> None:
        r = run_hook('until grep -q "Ready" dev.log; do sleep 0.5; done')
        self.assertEqual(r.returncode, 0)

    def test_allows_wc_without_loop(self) -> None:
        r = run_hook('wc -c < some.output')
        self.assertEqual(r.returncode, 0)

    def test_allows_tail_f_of_task_output(self) -> None:
        r = run_hook('tail -f /tmp/x/tasks/abc.output')
        self.assertEqual(r.returncode, 0)

    def test_allows_loop_without_sleep(self) -> None:
        r = run_hook('while read l; do wc -c <<< "$l"; done < f')
        self.assertEqual(r.returncode, 0)

    def test_allows_oneshot_kill0_liveness_check(self) -> None:
        r = run_hook('kill -0 999 && echo alive')
        self.assertEqual(r.returncode, 0)

    def test_allows_pgrep_without_loop(self) -> None:
        r = run_hook('pgrep -fl sonnet-run.sh')
        self.assertEqual(r.returncode, 0)

    def test_allows_empty_command(self) -> None:
        r = run_hook("")
        self.assertEqual(r.returncode, 0)

    def test_allows_missing_command_field(self) -> None:
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps({"tool_input": {}}),
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(r.returncode, 0)

    def test_allows_empty_stdin(self) -> None:
        r = run_hook(None)
        self.assertEqual(r.returncode, 0)


def subprocess_result(payload: dict) -> tuple[int, str, str]:
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=5,
    )
    return r.returncode, r.stdout, r.stderr


def tool_payload(tool_name: str, cmd: str) -> dict:
    return {"tool_name": tool_name, "tool_input": {"command": cmd}}


ALLOW_COMMANDS = [
    "while true; do du -sh /var/log; sleep 60; done",
    "wc -c < some.output",
]
BLOCK_COMMANDS = [
    OBSERVED,
    'until [ -s f ]; do stat f; sleep 1; done',
]
EDGE_PAYLOADS = [
    {},
    {"tool_input": {}},
    {"tool_input": {"command": ""}},
]
KINDS = ["Bash", "Monitor"]


class TestRunParity(unittest.TestCase):
    """run(payload) must match the subprocess path byte for byte."""

    def assert_parity(self, payloads: list[dict]) -> set[int]:
        codes = set()
        by_command: dict[str, dict[str, tuple]] = {}
        for payload in payloads:
            with self.subTest(payload=payload):
                expected = subprocess_result(payload)
                actual = block_poll_loops.run(payload)
                self.assertEqual(actual, expected)
                codes.add(expected[0])
                tool_name = payload.get("tool_name")
                if tool_name is None:
                    continue
                command = payload.get("tool_input", {}).get("command")
                by_command.setdefault(command, {})[tool_name] = actual
        for command, by_kind in by_command.items():
            if set(by_kind) == set(KINDS):
                with self.subTest(monitor_parity=command):
                    self.assertEqual(by_kind["Monitor"], by_kind["Bash"])
        return codes

    def test_run_matches_subprocess_for_allowed_payloads(self) -> None:
        payloads = [tool_payload(k, c) for k in KINDS for c in ALLOW_COMMANDS]
        codes = self.assert_parity(payloads)
        self.assertEqual(codes, {0})

    def test_run_matches_subprocess_for_blocked_payloads(self) -> None:
        payloads = [tool_payload(k, c) for k in KINDS for c in BLOCK_COMMANDS]
        codes = self.assert_parity(payloads)
        self.assertEqual(codes, {2})

    def test_run_matches_subprocess_for_empty_and_missing_command(self) -> None:
        codes = self.assert_parity(EDGE_PAYLOADS)
        self.assertEqual(codes, {0})

    def test_run_reports_task_wait_reason_on_stderr(self) -> None:
        code, out, err = block_poll_loops.run(tool_payload("Bash", OBSERVED))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(err.splitlines()[0], STEP)


if __name__ == "__main__":
    unittest.main()
