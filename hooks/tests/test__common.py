"""Tests for hooks/_common.py read_input()."""

import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import _common
from lib import hook_flags


class _FakeStdin:
    def __init__(self, *, tty: bool, content: str = "") -> None:
        self._tty = tty
        self._content = content

    def isatty(self) -> bool:
        return self._tty

    def read(self) -> str:
        if self._tty:
            raise AssertionError("read() must not be called on a TTY")
        return self._content


class TestReadInput(unittest.TestCase):
    def setUp(self) -> None:
        self._real_stdin = sys.stdin

    def tearDown(self) -> None:
        sys.stdin = self._real_stdin

    def test_returns_empty_dict_on_tty_without_reading(self) -> None:
        sys.stdin = _FakeStdin(tty=True)
        self.assertEqual(_common.read_input(), {})

    def test_parses_piped_json_object(self) -> None:
        sys.stdin = _FakeStdin(tty=False, content='{"tool_name": "Edit"}')
        self.assertEqual(_common.read_input(), {"tool_name": "Edit"})

    def test_returns_empty_dict_for_empty_piped_input(self) -> None:
        sys.stdin = _FakeStdin(tty=False, content="")
        self.assertEqual(_common.read_input(), {})

    def test_returns_empty_dict_for_invalid_piped_json(self) -> None:
        sys.stdin = _FakeStdin(tty=False, content="not json")
        self.assertEqual(_common.read_input(), {})


def _exit_two_directly() -> None:
    sys.exit(2)


def _exit_zero_with_output() -> None:
    print("first line")
    print("second line")
    sys.exit(0)


def _allow_via_helper() -> None:
    print("allowed-out")
    _common.allow()


def _block_via_helper() -> None:
    print("visible-out")
    _common.block("blocked for reason A")


def _emit_block() -> None:
    hook_flags.emit(
        "block", "emit reason B", hook_id="hook-x", ctx={"tool": "Edit", "target": "a.md"}
    )


def _emit_allow() -> None:
    hook_flags.emit(
        "allow", "emit reason C", hook_id="hook-x", ctx={"tool": "Edit", "target": "a.md"}
    )


def _return_two() -> int:
    print("returned-out")
    return 2


def _return_none() -> None:
    print("none-out")


def _return_string() -> object:
    return "2"


def _exit_with_message() -> None:
    sys.exit("some message")


def _echo_payload() -> None:
    print(json.dumps(_common.read_input(), sort_keys=True))


def _echo_stdin_type() -> None:
    print(json.dumps({"stdin_type": type(sys.stdin).__name__}))


def _raise_value_error() -> None:
    raise ValueError("boom")


class TestCaptureMain(unittest.TestCase):
    def setUp(self) -> None:
        self._real_stdin = sys.stdin
        self._real_dry_run = os.environ.pop(hook_flags.BUVIS_HOOK_DRY_RUN, None)

    def tearDown(self) -> None:
        sys.stdin = self._real_stdin
        os.environ.pop(hook_flags.BUVIS_HOOK_DRY_RUN, None)
        if self._real_dry_run is not None:
            os.environ[hook_flags.BUVIS_HOOK_DRY_RUN] = self._real_dry_run

    def test_direct_sys_exit_two_returns_code_two(self) -> None:
        self.assertEqual(_common.capture_main(_exit_two_directly, {}), (2, "", ""))

    def test_direct_sys_exit_zero_captures_multiline_stdout(self) -> None:
        self.assertEqual(
            _common.capture_main(_exit_zero_with_output, {}),
            (0, "first line\nsecond line\n", ""),
        )

    def test_allow_helper_returns_zero_with_stdout(self) -> None:
        self.assertEqual(
            _common.capture_main(_allow_via_helper, {}), (0, "allowed-out\n", "")
        )

    def test_block_helper_returns_two_with_reason_on_stderr(self) -> None:
        self.assertEqual(
            _common.capture_main(_block_via_helper, {}),
            (2, "visible-out\n", "blocked for reason A\n"),
        )

    def test_emit_block_returns_two_with_reason_on_stderr(self) -> None:
        self.assertEqual(
            _common.capture_main(_emit_block, {}), (2, "", "emit reason B\n")
        )

    def test_emit_allow_returns_zero_with_no_stderr(self) -> None:
        self.assertEqual(_common.capture_main(_emit_allow, {}), (0, "", ""))

    def test_emit_under_dry_run_exits_zero_with_preview_line(self) -> None:
        os.environ[hook_flags.BUVIS_HOOK_DRY_RUN] = "1"
        self.assertEqual(
            _common.capture_main(_emit_block, {}),
            (
                0,
                "",
                "[DryRun] hook-x would block: emit reason B "
                "(tool=Edit, target=a.md)\n",
            ),
        )

    def test_int_return_value_becomes_exit_code(self) -> None:
        self.assertEqual(
            _common.capture_main(_return_two, {}), (2, "returned-out\n", "")
        )

    def test_none_return_without_exit_is_code_zero(self) -> None:
        self.assertEqual(_common.capture_main(_return_none, {}), (0, "none-out\n", ""))

    def test_non_int_return_value_is_code_zero(self) -> None:
        self.assertEqual(_common.capture_main(_return_string, {})[0], 0)

    def test_system_exit_with_a_message_is_code_one_with_the_message_on_stderr(
        self,
    ) -> None:
        # As in a script. Code 0 here would turn a fatal error into an allow.
        self.assertEqual(
            _common.capture_main(_exit_with_message, {}),
            (1, "", "some message\n"),
        )

    def test_system_exit_with_no_code_is_code_zero(self) -> None:
        self.assertEqual(_common.capture_main(sys.exit, {})[0], 0)

    def test_payload_reaches_main_through_read_input(self) -> None:
        for payload in ({"tool_name": "Edit", "n": 1}, {"tool_name": "Write"}):
            with self.subTest(payload=payload):
                code, out, _ = _common.capture_main(_echo_payload, payload)
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out), payload)

    def test_capture_main_swaps_stdin_for_a_payload_stand_in(self) -> None:
        # Proves the transfer path itself (not just read_input's fail-open
        # output), so breaking the swap in capture_main fails this test.
        _, out, _ = _common.capture_main(_echo_stdin_type, {})
        self.assertEqual(json.loads(out), {"stdin_type": "_PayloadStdin"})

    def test_stdin_restored_after_direct_exit(self) -> None:
        sentinel = _FakeStdin(tty=False, content="")
        sys.stdin = sentinel
        _common.capture_main(_exit_two_directly, {})
        self.assertIs(sys.stdin, sentinel)

    def test_stdin_restored_after_plain_return(self) -> None:
        sentinel = _FakeStdin(tty=False, content="")
        sys.stdin = sentinel
        _common.capture_main(_return_none, {})
        self.assertIs(sys.stdin, sentinel)

    def test_stdin_restored_after_ordinary_exception(self) -> None:
        sentinel = _FakeStdin(tty=False, content="")
        sys.stdin = sentinel
        with self.assertRaises(ValueError):
            _common.capture_main(_raise_value_error, {})
        self.assertIs(sys.stdin, sentinel)

    def test_ordinary_exception_propagates_to_caller(self) -> None:
        with self.assertRaises(ValueError) as cm:
            _common.capture_main(_raise_value_error, {})
        self.assertEqual(str(cm.exception), "boom")


if __name__ == "__main__":
    unittest.main()
