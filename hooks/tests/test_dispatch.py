"""Tests for hooks/dispatch.py: the single PreToolUse dispatcher.

Routing, aggregation, failed checks and the deadline are exercised against
fixture stub modules written into a temporary directory; the real check
modules are never imported here.
"""

import contextlib
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import dispatch

_STUB_TEMPLATE = '''\
import json
import sys
from pathlib import Path

_LOG = Path({log!r})
_NAME = {name!r}


def run(payload):
    with _LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({{"module": _NAME, "payload": payload}}) + "\\n")
{body}
'''


def _envelope(**inner_keys) -> str:
    """One check's stdout: the hookSpecificOutput JSON envelope."""
    return json.dumps({"hookSpecificOutput": inner_keys})


def _runless_source(body: str) -> str:
    """A check module with no run(): only its __main__ block does work."""
    main_block = textwrap.indent(textwrap.dedent(body), "    ")
    return "import json\nimport sys\n\nif __name__ == '__main__':\n" + main_block + "\n"


def _split_stdout(text: str):
    """Split merged stdout into (plain text prefix, parsed JSON envelope)."""
    brace = text.find("{")
    if brace == -1:
        return text, None
    return text[:brace], json.loads(text[brace:])


class _TtyStdin(io.StringIO):
    """A stdin that reports itself as a terminal."""

    def isatty(self) -> bool:
        return True


class _StubBase(unittest.TestCase):
    """Writes fixture check modules and points dispatch.ROUTES at them."""

    def setUp(self) -> None:
        self._routes = dispatch.ROUTES
        self._stdin = sys.stdin
        self._tmp = tempfile.TemporaryDirectory()
        self.stub_dir = Path(self._tmp.name)
        self.log = self.stub_dir / "calls.jsonl"
        self.log.write_text("", encoding="utf-8")
        sys.path.insert(0, str(self.stub_dir))
        self._stub_names: list[str] = []

    def tearDown(self) -> None:
        dispatch.ROUTES = self._routes
        sys.stdin = self._stdin
        sys.path.remove(str(self.stub_dir))
        for name in self._stub_names:
            sys.modules.pop(name, None)
        self._tmp.cleanup()

    def write_module(self, name: str, source: str) -> str:
        (self.stub_dir / f"{name}.py").write_text(source, encoding="utf-8")
        self._stub_names.append(name)
        importlib.invalidate_caches()
        return name

    def write_stub(self, name: str, *, result=None, raises=None, exits=None) -> str:
        if raises is not None:
            body = f"    raise RuntimeError({raises!r})"
        elif exits is not None:
            body = f"    sys.exit({exits!r})"
        else:
            body = f"    return {result!r}"
        source = _STUB_TEMPLATE.format(log=str(self.log), name=name, body=body)
        return self.write_module(name, source)

    def route(self, matcher: str, names: list[str]) -> None:
        dispatch.ROUTES = {matcher: names}

    def calls(self) -> list[dict]:
        lines = self.log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]

    def run_main_on_stream(self, stream):
        sys.stdin = stream
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = dispatch.main()
        return code, out.getvalue(), err.getvalue()

    def run_main(self, payload: dict):
        return self.run_main_on_stream(io.StringIO(json.dumps(payload)))


class TestRoutesTable(unittest.TestCase):
    def test_routes_table_matches_the_three_matchers_and_their_ordered_checks(self):
        self.assertEqual(
            set(dispatch.ROUTES),
            {"Bash", "Edit|Write|MultiEdit", "Monitor"},
        )
        self.assertEqual(
            dispatch.ROUTES["Bash"],
            [
                "validate_commit_msg",
                "block_working_document_redirects",
                "prefer_tools",
                "block_poll_loops",
                "block_force_push",
                "gateguard_fact_force",
            ],
        )
        self.assertEqual(
            dispatch.ROUTES["Edit|Write|MultiEdit"],
            [
                "protect_config",
                "block_suppression_markers",
                "block_invisible_unicode",
                "gateguard_fact_force",
            ],
        )
        self.assertEqual(
            dispatch.ROUTES["Monitor"],
            [
                "block_working_document_redirects",
                "block_poll_loops",
                "block_force_push",
                "gateguard_fact_force",
            ],
        )

    def test_gateguard_fact_force_stays_routed_from_both_bash_and_edit_matchers(self):
        self.assertIn("gateguard_fact_force", dispatch.ROUTES["Bash"])
        self.assertIn("gateguard_fact_force", dispatch.ROUTES["Edit|Write|MultiEdit"])


class TestMatcherForTool(unittest.TestCase):
    def test_maps_each_routed_tool_name_to_its_matcher(self):
        cases = {
            "Edit": "Edit|Write|MultiEdit",
            "Write": "Edit|Write|MultiEdit",
            "MultiEdit": "Edit|Write|MultiEdit",
            "Bash": "Bash",
            "Monitor": "Monitor",
        }
        for tool, matcher in cases.items():
            with self.subTest(tool=tool):
                self.assertEqual(dispatch._matcher_for_tool(tool), matcher)

    def test_resolves_tool_names_against_the_routing_table_in_use(self):
        self.addCleanup(setattr, dispatch, "ROUTES", dispatch.ROUTES)
        dispatch.ROUTES = {"Task|Agent": ["stub_task_check"]}
        for tool in ("Task", "Agent"):
            with self.subTest(tool=tool):
                self.assertEqual(dispatch._matcher_for_tool(tool), "Task|Agent")
        for tool in ("Bash", "Edit", "Write", "MultiEdit", "Monitor"):
            with self.subTest(removed=tool):
                self.assertIsNone(dispatch._matcher_for_tool(tool))

    def test_returns_none_for_tool_names_outside_the_routing_table(self):
        for tool in (
            "Read",
            "BashOutput",
            "bash",
            "Writer",
            "MultiEditor",
            "Monitoring",
            "Edit|Write|MultiEdit",
            "",
        ):
            with self.subTest(tool=tool):
                self.assertIsNone(dispatch._matcher_for_tool(tool))


class TestAggregate(unittest.TestCase):
    def aggregate(self, results):
        names = [f"check_{i}" for i in range(len(results))]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = dispatch._aggregate(results, names)
        return code, out.getvalue(), err.getvalue()

    def test_returns_zero_for_no_results(self):
        code, out, err = self.aggregate([])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertEqual(err, "")

    def test_returns_zero_when_every_check_allows(self):
        code, _, _ = self.aggregate([(0, "", ""), (0, "", ""), (0, "", "")])
        self.assertEqual(code, 0)

    def test_returns_two_when_any_check_blocks_wherever_it_sits(self):
        first = [(2, "", "nope"), (0, "", ""), (0, "", "")]
        last = [(0, "", ""), (0, "", ""), (2, "", "nope")]
        for label, results in (("first", first), ("last", last)):
            with self.subTest(position=label):
                code, _, _ = self.aggregate(results)
                self.assertEqual(code, 2)

    def test_writes_the_blocking_message_verbatim_to_stderr(self):
        messages = [
            "BLOCKED: use Read, not cat\n  hint: Read(file_path=...)\n",
            "BLOCKED: force push needs approval",
        ]
        for message in messages:
            with self.subTest(message=message):
                code, _, err = self.aggregate([(0, "", ""), (2, "", message)])
                self.assertEqual(code, 2)
                self.assertIn(message, err)

    def test_writes_the_stderr_of_an_allowing_check_too(self):
        warning = "warning: deprecated flag\n"
        code, out, err = self.aggregate([(0, "", warning), (0, "", "")])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertIn(warning, err)

    def test_concatenates_plain_stdout_in_results_order(self):
        forward = [(0, "alpha-note\n", ""), (0, "beta-note\n", "")]
        reverse = [(0, "beta-note\n", ""), (0, "alpha-note\n", "")]
        for results, expected in (
            (forward, "alpha-note\nbeta-note\n"),
            (reverse, "beta-note\nalpha-note\n"),
        ):
            with self.subTest(expected=expected):
                code, out, _ = self.aggregate(results)
                self.assertEqual(code, 0)
                self.assertEqual(out, expected)

    def test_merges_the_inner_keys_of_every_envelope_instead_of_dropping_one(self):
        key_pairs = [
            ("advisoryAlpha", "advisoryBeta"),
            ("additionalContext", "updatedInput"),
            ("systemMessage", "advisoryGamma"),
        ]
        for first_key, second_key in key_pairs:
            with self.subTest(keys=(first_key, second_key)):
                results = [
                    (
                        0,
                        _envelope(
                            permissionDecision="allow", **{first_key: "from-alpha"}
                        ),
                        "",
                    ),
                    (
                        0,
                        _envelope(
                            permissionDecision="allow", **{second_key: "from-beta"}
                        ),
                        "",
                    ),
                ]
                code, out, _ = self.aggregate(results)
                plain, envelope = _split_stdout(out)
                self.assertEqual(code, 0)
                self.assertEqual(plain, "")
                self.assertEqual(
                    envelope["hookSpecificOutput"],
                    {
                        "permissionDecision": "allow",
                        first_key: "from-alpha",
                        second_key: "from-beta",
                    },
                )

    def test_deny_wins_over_allow_in_either_order(self):
        deny = (0, _envelope(permissionDecision="deny", denyKey="from-deny"), "")
        allow = (0, _envelope(permissionDecision="allow", allowKey="from-allow"), "")
        for label, results in (
            ("deny-first", [deny, allow]),
            ("deny-last", [allow, deny]),
        ):
            with self.subTest(order=label):
                _, out, _ = self.aggregate(results)
                _, envelope = _split_stdout(out)
                self.assertEqual(
                    envelope["hookSpecificOutput"]["permissionDecision"], "deny"
                )

    def test_equal_hook_event_names_from_real_envelopes_warn_on_nothing(self):
        allow = (0, _envelope(hookEventName="PreToolUse", permissionDecision="allow"), "")
        deny = (0, _envelope(hookEventName="PreToolUse", permissionDecision="deny"), "")
        code, out, err = self.aggregate([allow, deny])
        _, envelope = _split_stdout(out)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(
            envelope["hookSpecificOutput"],
            {"hookEventName": "PreToolUse", "permissionDecision": "deny"},
        )

    def test_exit_two_also_writes_a_json_denial_reason_to_stderr(self):
        # The host shows either the JSON denial or stderr, never both, and it
        # prefers the JSON. On exit 2 all reasons go to stderr and no JSON is
        # written, or the agent sees only "retry" for a call that stays blocked.
        block = (2, "", "BLOCKED: suppression marker\n")
        deny = (
            0,
            _envelope(
                permissionDecision="deny",
                permissionDecisionReason="[Fact-Forcing Gate] list the importers",
            ),
            "",
        )
        for label, results in (("block-first", [block, deny]), ("deny-first", [deny, block])):
            with self.subTest(order=label):
                code, out, err = self.aggregate(results)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("BLOCKED: suppression marker\n", err)
                self.assertIn("[Fact-Forcing Gate] list the importers\n", err)

    def test_exit_two_writes_the_reason_of_the_denying_check_on_its_own_line(self):
        # The merged envelope keeps the first reason, which can be an allow
        # advisory. stderr must carry the reason of the check that denied, and
        # a block message without a final newline must not run into it.
        advisory = (
            0,
            _envelope(permissionDecision="allow", permissionDecisionReason="advice"),
            "",
        )
        deny = (
            0,
            _envelope(permissionDecision="deny", permissionDecisionReason="facts"),
            "",
        )
        code, _, err = self.aggregate([advisory, deny, (2, "", "BLOCKED: no newline")])
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED: no newline\nfacts\n", err)
        self.assertNotIn("advice", err)

    def test_json_reason_stays_off_stderr_when_the_host_reads_the_envelope(self):
        # Exit 0: the host reads the envelope, so the reason is not repeated.
        # Exit 2 with an allow advisory: the call is blocked, the advisory is moot.
        deny = (
            0,
            _envelope(permissionDecision="deny", permissionDecisionReason="deny-reason"),
            "",
        )
        advisory = (
            0,
            _envelope(permissionDecision="allow", permissionDecisionReason="advice"),
            "",
        )
        code, _, err = self.aggregate([deny])
        self.assertEqual((code, err), (0, ""))
        code, _, err = self.aggregate([(2, "", "BLOCKED\n"), advisory])
        self.assertEqual((code, err), (2, "BLOCKED\n"))

    def test_writes_the_merged_envelope_after_the_plain_text_stdout(self):
        results = [
            (0, "plain-from-alpha\n", ""),
            (0, _envelope(permissionDecision="allow", advisoryBeta="from-beta"), ""),
            (0, "plain-from-gamma\n", ""),
        ]
        code, out, _ = self.aggregate(results)
        plain, envelope = _split_stdout(out)
        self.assertEqual(code, 0)
        self.assertEqual(plain, "plain-from-alpha\nplain-from-gamma\n")
        self.assertEqual(
            envelope["hookSpecificOutput"],
            {"permissionDecision": "allow", "advisoryBeta": "from-beta"},
        )


class TestMainRouting(_StubBase):
    def test_runs_every_routed_check_in_order_with_the_whole_payload(self):
        names = [
            self.write_stub("stub_first", result=(0, "", "")),
            self.write_stub("stub_second", result=(0, "", "")),
            self.write_stub("stub_third", result=(0, "", "")),
        ]
        self.route("Bash", names)
        payloads = [
            {"tool_name": "Bash", "tool_input": {"command": "git status"}},
            {"tool_name": "Bash", "tool_input": {"command": "ls -la"}},
        ]
        for payload in payloads:
            with self.subTest(command=payload["tool_input"]["command"]):
                self.log.write_text("", encoding="utf-8")
                code, _, _ = self.run_main(payload)
                self.assertEqual(code, 0)
                self.assertEqual([call["module"] for call in self.calls()], names)
                self.assertEqual(
                    [call["payload"] for call in self.calls()], [payload] * 3
                )

    def test_runs_only_the_single_check_routed_for_monitor(self):
        dispatch.ROUTES = {
            "Bash": [self.write_stub("stub_bash_only", result=(0, "", ""))],
            "Monitor": [self.write_stub("stub_monitor_only", result=(0, "", ""))],
        }
        code, _, _ = self.run_main({"tool_name": "Monitor", "tool_input": {}})
        self.assertEqual(code, 0)
        self.assertEqual(
            [call["module"] for call in self.calls()], ["stub_monitor_only"]
        )

    def test_runs_no_check_and_allows_when_the_tool_name_is_not_routed(self):
        self.route("Bash", [self.write_stub("stub_unused", result=(2, "", "nope"))])
        for payload in ({"tool_name": "Read", "tool_input": {}}, {}):
            with self.subTest(payload=payload):
                code, out, err = self.run_main(payload)
                self.assertEqual(code, 0)
                self.assertEqual(self.calls(), [])
                self.assertEqual(out, "")
                self.assertEqual(err, "")

    def test_runs_no_check_and_allows_when_stdin_holds_no_json_object(self):
        self.route("Bash", [self.write_stub("stub_unread", result=(2, "", "nope"))])
        for raw in ("[]", '"Bash"', "not json at all", "", "   "):
            with self.subTest(raw=raw):
                code, out, err = self.run_main_on_stream(io.StringIO(raw))
                self.assertEqual(code, 0)
                self.assertEqual(self.calls(), [])
                self.assertEqual(out, "")
                self.assertEqual(err, "")

    def test_runs_no_check_and_allows_when_stdin_is_a_terminal(self):
        self.route("Bash", [self.write_stub("stub_untouched", result=(2, "", "nope"))])
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})
        code, out, err = self.run_main_on_stream(_TtyStdin(payload))
        self.assertEqual(code, 0)
        self.assertEqual(self.calls(), [])
        self.assertEqual(out, "")
        self.assertEqual(err, "")

    def test_propagates_a_blocking_check_as_exit_two_with_its_message_verbatim(self):
        message = "BLOCKED: commit message must be conventional\n  got: 'wip'\n"
        self.route(
            "Edit|Write|MultiEdit",
            [
                self.write_stub("stub_allows", result=(0, "", "")),
                self.write_stub("stub_blocks", result=(2, "", message)),
                self.write_stub("stub_after_block", result=(0, "", "")),
            ],
        )
        code, _, err = self.run_main({"tool_name": "Write", "tool_input": {}})
        self.assertEqual(code, 2)
        self.assertIn(message, err)
        self.assertEqual(
            [call["module"] for call in self.calls()],
            ["stub_allows", "stub_blocks", "stub_after_block"],
        )


class TestMainIsolation(_StubBase):
    """A check that fails blocks the call: a guard that cannot run must not
    pass a call. Its siblings still run, and the person can switch the failed
    check off."""

    def test_blocks_the_call_for_a_crashing_check_and_still_runs_its_siblings(self):
        self.route(
            "Bash",
            [
                self.write_stub("stub_crashes", raises="stub exploded"),
                self.write_stub("stub_survivor", result=(0, "survivor-note\n", "")),
            ],
        )
        code, out, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 2)
        self.assertEqual(out, "survivor-note\n")
        self.assertIn(
            "the aegis check `stub_crashes` failed, so this call is blocked",
            err,
        )
        self.assertIn("BUVIS_DISABLED_HOOKS=stub_crashes", err)
        self.assertIn("Traceback", err)
        self.assertIn("stub exploded", err)
        self.assertEqual(
            [call["module"] for call in self.calls()],
            ["stub_crashes", "stub_survivor"],
        )

    def test_blocks_the_call_and_names_a_routed_check_that_cannot_be_imported(self):
        survivor = self.write_stub(
            "stub_import_survivor", result=(0, "survivor-note\n", "")
        )
        self.route("Bash", ["stub_absent_module", survivor])
        code, out, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 2)
        self.assertEqual(out, "survivor-note\n")
        self.assertIn(
            "the aegis check `stub_absent_module` failed, so this call is blocked",
            err,
        )
        self.assertEqual([call["module"] for call in self.calls()], [survivor])

    def test_blocks_the_call_when_a_check_exits_with_a_code_other_than_0_or_2(self):
        runless = self.write_module(
            "stub_exits_one",
            _runless_source("sys.stderr.write('died early')\nsys.exit(1)"),
        )
        self.route("Bash", [runless])
        code, _, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 2)
        self.assertIn(
            "the aegis check `stub_exits_one` failed, so this call is blocked",
            err,
        )
        self.assertIn("exit code 1", err)
        self.assertIn("died early", err)

    def test_a_failed_check_that_the_person_switched_off_lets_the_call_pass(self):
        self.route(
            "Bash",
            [
                self.write_stub("stub_crashes_off", raises="stub exploded"),
                self.write_stub("stub_off_survivor", result=(0, "survivor-note\n", "")),
            ],
        )
        switch = {"BUVIS_DISABLED_HOOKS": "another_check, stub_crashes_off"}
        with mock.patch.dict(os.environ, switch):
            code, out, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 0)
        self.assertEqual(out, "survivor-note\n")
        self.assertIn("[HookDisabled] stub_crashes_off is disabled", err)
        self.assertIn("stub exploded", err)

    def test_the_switch_of_another_check_does_not_unblock_a_failed_check(self):
        self.route("Bash", [self.write_stub("stub_crashes_on", raises="stub exploded")])
        with mock.patch.dict(os.environ, {"BUVIS_DISABLED_HOOKS": "stub_crashes"}):
            code, _, _ = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 2)

    def test_allows_and_keeps_siblings_when_a_routed_check_has_no_run(self):
        runless = self.write_module(
            "stub_without_run", _runless_source("print('runless-note')")
        )
        survivor = self.write_stub(
            "stub_runless_survivor", result=(0, "survivor-note\n", "")
        )
        self.route("Bash", [runless, survivor])
        code, out, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 0)
        self.assertEqual(out, "runless-note\nsurvivor-note\n")
        self.assertNotIn("Traceback", err)
        self.assertNotIn("NotImplementedError", err)
        self.assertEqual([call["module"] for call in self.calls()], [survivor])

    def test_a_crashing_check_never_masks_a_blocking_sibling(self):
        self.route(
            "Bash",
            [
                self.write_stub("stub_crashes_again", raises="stub exploded"),
                self.write_stub(
                    "stub_blocks_after_crash", result=(2, "", "BLOCKED: denied")
                ),
            ],
        )
        code, _, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED: denied", err)

    def test_a_check_that_exits_gives_its_verdict_and_its_siblings_still_run(self):
        self.route(
            "Bash",
            [
                self.write_stub("stub_exits", exits=2),
                self.write_stub("stub_after_exit", result=(0, "", "")),
            ],
        )
        code, _, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)
        self.assertEqual(
            [call["module"] for call in self.calls()],
            ["stub_exits", "stub_after_exit"],
        )

    def test_a_check_that_exits_with_0_does_not_drop_the_block_of_a_sibling(self):
        for label, call in (("zero", "sys.exit(0)"), ("no_code", "sys.exit()")):
            with self.subTest(call=call):
                exits_ok = self.write_module(
                    f"stub_exits_ok_{label}",
                    f"import sys\n\n\ndef run(payload):\n    {call}\n",
                )
                self.route(
                    "Bash",
                    [
                        self.write_stub(
                            f"stub_blocks_first_{label}",
                            result=(2, "", "BLOCKED: denied"),
                        ),
                        exits_ok,
                    ],
                )
                code, _, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
                self.assertEqual(code, 2)
                self.assertIn("BLOCKED: denied", err)
                self.assertNotIn("failed", err)

    def test_blocks_the_call_when_a_check_exits_with_a_message(self):
        self.route(
            "Bash", [self.write_stub("stub_exits_fatal", exits="fatal: no config")]
        )
        code, _, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 2)
        self.assertIn("the aegis check `stub_exits_fatal` failed", err)
        self.assertIn("fatal: no config", err)


@unittest.skipUnless(hasattr(os, "fork"), "no fork on this platform")
class TestDeadline(_StubBase):
    """The dispatcher blocks the call when its checks do not finish in time,
    and when the process that runs them fails. After its own limit the host
    would run the call with no verdict."""

    # On Python 3.9 and 3.10 some regular expressions hold a signal back until
    # they return. This stub has the same effect in bounded time: it blocks the
    # signals and sleeps.
    _DEAF = (
        "import signal\nimport time\n\n\n"
        "def run(payload):\n"
        "    signal.pthread_sigmask(\n"
        "        signal.SIG_BLOCK, {signal.SIGALRM, signal.SIGTERM, signal.SIGINT}\n"
        "    )\n"
        "    time.sleep(8)\n"
        "    return 0, '', ''\n"
    )

    def write_driver(self, names: list[str], deadline: float, setup: str = "") -> str:
        """Write a script that runs the hook entry point with stub routes."""
        driver = self.stub_dir / "driver.py"
        driver.write_text(
            "import sys\n"
            f"sys.path[:0] = [{str(Path(__file__).resolve().parents[1])!r}, {str(self.stub_dir)!r}]\n"
            "import dispatch\n"
            f"dispatch.ROUTES = {{'Bash': {names!r}}}\n"
            f"dispatch.DEADLINE_SECONDS = {deadline!r}\n"
            f"{setup}\n"
            "sys.exit(dispatch.run_hook())\n",
            encoding="utf-8",
        )
        return str(driver)

    def run_driver(self, names: list[str], deadline: float, setup: str = "", **popen):
        """Run the dispatcher as its own process with stub routes."""
        popen = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, **popen}
        return subprocess.run(
            [sys.executable, self.write_driver(names, deadline, setup)],
            input=json.dumps({"tool_name": "Bash", "tool_input": {}}),
            text=True,
            timeout=20,
            **popen,
        )

    def test_blocks_the_call_at_the_deadline_and_names_the_check_that_did_not_finish(
        self,
    ):
        fast = self.write_stub("stub_fast", result=(0, "", ""))
        deaf = self.write_module("stub_deaf", self._DEAF)
        start = time.monotonic()
        proc = self.run_driver([fast, deaf], 1.0)
        elapsed = time.monotonic() - start
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn(
            "aegis did not finish its checks in 1 s (it stopped in `stub_deaf`), "
            "so this call is blocked.",
            proc.stderr,
        )
        # The stub sleeps 8 s: a deadline that waits for the check ends later.
        self.assertLess(elapsed, 5)

    def test_blocks_the_call_at_the_deadline_when_nobody_reads_stderr(self):
        deaf = self.write_module("stub_deaf_closed", self._DEAF)
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            proc = self.run_driver([deaf], 1.0, stderr=write_end)
        finally:
            os.close(write_end)
        self.assertEqual(proc.returncode, 2)

    def test_the_deadline_covers_all_the_checks_together(self):
        # Each check alone ends before the deadline; the two together do not.
        nap = "import time\n\n\ndef run(payload):\n    time.sleep(0.7)\n    return 0, '', ''\n"
        names = [self.write_module(f"stub_nap_{i}", nap) for i in (1, 2)]
        proc = self.run_driver(names, 1.0)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("aegis did not finish its checks in 1 s", proc.stderr)

    def test_the_checks_end_soon_after_the_deadline_when_the_dispatcher_is_gone(self):
        # The host can stop the dispatcher (an interrupt). Nobody watches the
        # checks then, and they hold the pipes of the host until they end.
        body = "    import time\n    time.sleep(8)\n    return 0, '', ''"
        source = _STUB_TEMPLATE.format(log=str(self.log), name="stub_orphan", body=body)
        name = self.write_module("stub_orphan", source)
        with subprocess.Popen(
            [sys.executable, self.write_driver([name], 0.5)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as proc:
            proc.stdin.write(json.dumps({"tool_name": "Bash", "tool_input": {}}))
            proc.stdin.close()
            waited = time.monotonic()
            while not self.calls() and time.monotonic() - waited < 10:
                time.sleep(0.01)
            self.assertTrue(self.calls(), "the check did not start")
            proc.kill()
            start = time.monotonic()
            proc.stdout.read()  # Returns when the last holder of the pipe ends.
            elapsed = time.monotonic() - start
        # The stub sleeps 8 s: a check with no limit of its own ends that late.
        self.assertLess(elapsed, 5)

    def test_keeps_the_verdict_of_the_checks_when_the_host_ignores_sigchld(self):
        # With SIGCHLD ignored the system takes the exit code of the child
        # away, and that code is the verdict.
        name = self.write_stub("stub_blocks", result=(2, "", "BLOCKED: denied\n"))
        setup = "import signal\nsignal.signal(signal.SIGCHLD, signal.SIG_IGN)"
        proc = self.run_driver([name], 5.0, setup=setup)
        self.assertEqual((proc.returncode, proc.stderr), (2, "BLOCKED: denied\n"))

    def test_blocks_the_call_when_the_watchdog_itself_fails(self):
        name = self.write_stub("stub_fine_too", result=(0, "", ""))
        setup = (
            "import os\n\n\n"
            "def _no_pipe():\n"
            "    raise OSError(24, 'Too many open files')\n\n\n"
            "os.pipe = _no_pipe"
        )
        proc = self.run_driver([name], 5.0, setup=setup)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("the aegis dispatcher failed, so this call is blocked", proc.stderr)
        self.assertIn("Too many open files", proc.stderr)

    def test_the_hook_command_blocks_the_call_when_the_payload_read_fails(self):
        # hooks.json runs dispatch.py as a script, so the script itself must
        # block. With stdin closed the payload read fails: in the child of the
        # watchdog, and in the script when no child can start.
        def close_stdin():
            os.close(0)

        def close_stdin_and_allow_no_new_process():
            import resource

            os.close(0)
            hard = resource.getrlimit(resource.RLIMIT_NPROC)[1]
            resource.setrlimit(resource.RLIMIT_NPROC, (0, hard))

        cases = (
            ("child", close_stdin),
            ("no child", close_stdin_and_allow_no_new_process),
        )
        env = {k: v for k, v in os.environ.items() if not k.startswith("GATEGUARD_")}
        for label, preexec_fn in cases:
            with self.subTest(label):
                proc = subprocess.run(
                    [sys.executable, str(dispatch.__file__)],
                    capture_output=True,
                    timeout=10,
                    env=env,
                    preexec_fn=preexec_fn,
                )
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertIn(b"the aegis dispatcher failed", proc.stderr)

    def test_checks_that_finish_in_time_get_their_own_verdict(self):
        for result in ((0, "note\n", ""), (2, "note\n", "BLOCKED: denied\n")):
            with self.subTest(result=result):
                name = self.write_stub(f"stub_in_time_{result[0]}", result=result)
                proc = self.run_driver([name], 5.0)
                self.assertEqual((proc.returncode, proc.stdout, proc.stderr), result)

    def test_blocks_the_call_when_the_process_that_runs_the_checks_fails(self):
        name = self.write_stub("stub_fine", result=(0, "", ""))
        setups = {
            "an error": "dispatch._aggregate = lambda results, names: 1 // 0",
            "an unknown code": "dispatch._aggregate = lambda results, names: 7",
            "a signal": "import os, signal\n"
            "dispatch._aggregate = lambda results, names: os.kill(os.getpid(), signal.SIGKILL)",
        }
        for label, setup in setups.items():
            with self.subTest(label):
                proc = self.run_driver([name], 5.0, setup=setup)
                self.assertEqual(proc.returncode, 2)
                self.assertIn("the aegis dispatcher failed", proc.stderr)
                self.assertIn("so this call is blocked", proc.stderr)

    def test_runs_the_checks_in_this_process_when_no_child_can_start(self):
        self.route(
            "Bash", [self.write_stub("stub_no_fork", result=(2, "", "BLOCKED: denied"))]
        )
        for label in ("fork fails", "the platform has no fork"):
            with self.subTest(label):
                payload = {"tool_name": "Bash", "tool_input": {}}
                sys.stdin = io.StringIO(json.dumps(payload))
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.object(os, "fork", side_effect=OSError("no more")):
                    if label != "fork fails":
                        del os.fork  # The patch puts it back.
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        code = dispatch.run_with_deadline()
                self.assertEqual(code, 2)
                self.assertIn("BLOCKED: denied", err.getvalue())

    def test_the_deadline_is_below_the_limit_of_the_host_for_each_entry(self):
        # At its limit the host stops the hook; the dispatcher must answer first.
        hooks = json.loads(
            (Path(__file__).resolve().parents[1] / "hooks.json").read_text(
                encoding="utf-8"
            ),
        )
        limits = [
            hook["timeout"]
            for entry in hooks["hooks"]["PreToolUse"]
            for hook in entry["hooks"]
        ]
        self.assertTrue(limits)
        self.assertLessEqual(dispatch.DEADLINE_SECONDS, min(limits) - 1)


class TestMainEnvelopeMerge(_StubBase):
    def collide_on(self, key: str, tag: str):
        """Route two allowing checks whose envelopes both carry `key`."""
        winner = self.write_stub(
            f"alpha_{tag}_check",
            result=(
                0,
                _envelope(permissionDecision="allow", **{key: "kept-from-alpha"}),
                "",
            ),
        )
        loser = self.write_stub(
            f"zeta_{tag}_check",
            result=(
                0,
                _envelope(permissionDecision="allow", **{key: "dropped-from-zeta"}),
                "",
            ),
        )
        self.route("Bash", [winner, loser])
        return loser, self.run_main({"tool_name": "Bash", "tool_input": {}})

    def test_names_the_losing_check_and_the_dropped_key_and_keeps_the_earlier_value(self):
        keys = ("permissionDecisionReason", "additionalContext", "advisoryDelta")
        for index, key in enumerate(keys):
            with self.subTest(key=key):
                loser, (code, out, err) = self.collide_on(key, f"collision{index}")
                _, envelope = _split_stdout(out)
                self.assertEqual(code, 0)
                self.assertEqual(envelope["hookSpecificOutput"][key], "kept-from-alpha")
                self.assertNotIn("dropped-from-zeta", out)
                self.assertIn(loser, err)
                self.assertIn(key, err)

    def test_keeps_both_envelopes_when_their_inner_keys_do_not_collide(self):
        self.route(
            "Bash",
            [
                self.write_stub(
                    "alpha_quiet_check",
                    result=(
                        0,
                        _envelope(permissionDecision="allow", alphaKey="from-alpha"),
                        "",
                    ),
                ),
                self.write_stub(
                    "zeta_quiet_check",
                    result=(
                        0,
                        _envelope(permissionDecision="allow", zetaKey="from-zeta"),
                        "",
                    ),
                ),
            ],
        )
        code, out, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        _, envelope = _split_stdout(out)
        self.assertEqual(code, 0)
        self.assertEqual(
            envelope["hookSpecificOutput"],
            {
                "permissionDecision": "allow",
                "alphaKey": "from-alpha",
                "zetaKey": "from-zeta",
            },
        )
        self.assertNotIn("zeta_quiet_check", err)

    def test_a_later_deny_is_not_shadowed_by_an_earlier_allow_envelope(self):
        self.route(
            "Bash",
            [
                self.write_stub(
                    "alpha_allow_check",
                    result=(
                        0,
                        _envelope(permissionDecision="allow", allowKey="from-allow"),
                        "",
                    ),
                ),
                self.write_stub(
                    "zeta_deny_check",
                    result=(
                        0,
                        _envelope(permissionDecision="deny", denyKey="from-deny"),
                        "",
                    ),
                ),
            ],
        )
        code, out, _ = self.run_main({"tool_name": "Bash", "tool_input": {}})
        _, envelope = _split_stdout(out)
        self.assertEqual(code, 0)
        self.assertEqual(envelope["hookSpecificOutput"]["permissionDecision"], "deny")


class TestSubprocessFallback(_StubBase):
    def run_fallback(self, name: str, payload: dict):
        module = importlib.import_module(name)
        return dispatch._run_subprocess_fallback(module, payload)

    def test_returns_the_stdout_and_stderr_of_the_script_with_exit_zero(self):
        name = self.write_module(
            "stub_echo_fallback",
            _runless_source(
                """
                payload = json.load(sys.stdin)
                print(json.dumps(payload, sort_keys=True))
                sys.stderr.write("note-for-" + payload["tool_name"])
                """
            ),
        )
        payloads = [
            {"tool_name": "Bash", "tool_input": {"command": "git status"}},
            {"tool_name": "Monitor", "tool_input": {"command": "tail -f app.log"}},
        ]
        for payload in payloads:
            with self.subTest(tool=payload["tool_name"]):
                code, out, err = self.run_fallback(name, payload)
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out), payload)
                self.assertEqual(err, "note-for-" + payload["tool_name"])

    def test_passes_a_blocking_exit_code_and_its_stderr_through_unchanged(self):
        name = self.write_module(
            "stub_blocking_fallback",
            _runless_source(
                """
                payload = json.load(sys.stdin)
                sys.stderr.write("BLOCKED: " + payload["tool_name"])
                sys.exit(2)
                """
            ),
        )
        for tool in ("Bash", "Edit"):
            with self.subTest(tool=tool):
                code, out, err = self.run_fallback(
                    name, {"tool_name": tool, "tool_input": {}}
                )
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertEqual(err, "BLOCKED: " + tool)

    def test_keeps_a_nonzero_exit_code_other_than_two_and_its_stdout(self):
        name = self.write_module(
            "stub_partial_fallback",
            _runless_source(
                """
                print("partial-output")
                sys.exit(1)
                """
            ),
        )
        code, out, err = self.run_fallback(name, {"tool_name": "Bash"})
        self.assertEqual(code, 1)
        self.assertEqual(out, "partial-output\n")
        self.assertEqual(err, "")


class TestRunlessFallbackInMain(_StubBase):
    def test_blocking_runless_check_makes_the_final_exit_two_with_its_message(self):
        blocker = self.write_module(
            "stub_runless_blocks",
            _runless_source(
                """
                sys.stderr.write("BLOCKED: runless check says no")
                sys.exit(2)
                """
            ),
        )
        survivor = self.write_stub("stub_after_runless_block", result=(0, "", ""))
        self.route("Bash", [blocker, survivor])
        code, _, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED: runless check says no", err)
        self.assertEqual([call["module"] for call in self.calls()], [survivor])

    def test_runless_envelope_merges_with_an_in_process_envelope_either_order(self):
        allow_env = _envelope(permissionDecision="allow", advisoryAlpha="from-runless")
        deny_env = _envelope(permissionDecision="deny", denyKey="from-runless")
        runless_allow = self.write_module(
            "stub_runless_allow", _runless_source(f"print({allow_env!r})")
        )
        runless_deny = self.write_module(
            "stub_runless_deny", _runless_source(f"print({deny_env!r})")
        )
        inproc_allow = self.write_stub(
            "stub_inproc_allow",
            result=(0, _envelope(permissionDecision="allow", advisoryBeta="from-inproc"), ""),
        )
        cases = (
            (
                "runless-first",
                [runless_allow, inproc_allow],
                {
                    "permissionDecision": "allow",
                    "advisoryAlpha": "from-runless",
                    "advisoryBeta": "from-inproc",
                },
            ),
            (
                "runless-deny-last",
                [inproc_allow, runless_deny],
                {
                    "permissionDecision": "deny",
                    "denyKey": "from-runless",
                    "advisoryBeta": "from-inproc",
                },
            ),
        )
        for label, names, expected in cases:
            with self.subTest(order=label):
                self.route("Bash", names)
                code, out, _ = self.run_main({"tool_name": "Bash", "tool_input": {}})
                _, envelope = _split_stdout(out)
                self.assertEqual(code, 0)
                self.assertEqual(envelope["hookSpecificOutput"], expected)

    def test_module_exposing_run_is_never_run_as_a_subprocess(self):
        sentinel = self.stub_dir / "subprocess-ran.txt"
        source = (
            "import sys\n"
            "from pathlib import Path\n\n\n"
            "def run(payload):\n"
            "    return (0, 'in-process-note\\n', '')\n\n\n"
            "if __name__ == '__main__':\n"
            f"    Path({str(sentinel)!r}).write_text('ran', encoding='utf-8')\n"
            "    print('subprocess-note')\n"
            "    sys.exit(2)\n"
        )
        name = self.write_module("stub_has_run", source)
        self.route("Bash", [name])
        code, out, err = self.run_main({"tool_name": "Bash", "tool_input": {}})
        self.assertEqual(code, 0)
        self.assertEqual(out, "in-process-note\n")
        self.assertNotIn("subprocess-note", out)
        self.assertFalse(sentinel.exists())


class TestRealCheckOverlapSubprocess(unittest.TestCase):
    """Overlap test through the real dispatcher subprocess and the real
    checks: a Bash payload that prefer_tools denies and that is destructive
    for gateguard_fact_force must be blocked with the two reasons, also in an
    autopilot loop session - stub envelopes cannot catch a change to the
    actual denials or their routing."""

    _SESSION_ENV = ("CLAUDE_SESSION_ID", "CLAUDE_TRANSCRIPT_PATH", "CLAUDE_PROJECT_DIR")

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_real_prefer_tools_and_real_gateguard_block_with_two_reasons_in_a_loop(self):
        command = "cat notes.txt; rm -rf /tmp/scratch"
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in self._SESSION_ENV and not k.startswith("GATEGUARD_")
        }
        env["GATEGUARD_STATE_DIR"] = str(self.state_dir)
        env["_AUTOPILOT_LOOP"] = "12345"
        proc = subprocess.run(
            [sys.executable, str(dispatch.__file__)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Blocked bash `cat`", proc.stderr)
        self.assertIn("Destructive command detected", proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_fact_request_reaches_stderr_when_another_check_blocks_the_same_edit(self):
        # gateguard marks the file as checked on this call, so the retry
        # passes its gate. Its fact request must reach the agent now, on the
        # one channel the host reads when another check exits 2.
        zero_width_space = chr(0x200B)
        payload = {
            "tool_name": "Write",
            "tool_input": {
                "file_path": "/proj/mod.py",
                "content": "x = 1" + zero_width_space + "\n",
            },
            "session_id": "overlap",
        }
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in self._SESSION_ENV and not k.startswith("GATEGUARD_")
        }
        env.pop("_AUTOPILOT_LOOP", None)
        env["GATEGUARD_STATE_DIR"] = str(self.state_dir)
        proc = subprocess.run(
            [sys.executable, str(dispatch.__file__)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("invisible", proc.stderr)
        self.assertIn("[Fact-Forcing Gate]", proc.stderr)
        self.assertIn("/proj/mod.py", proc.stderr)
        self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main()
