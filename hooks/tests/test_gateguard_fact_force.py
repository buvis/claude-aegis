"""Tests for hooks/gateguard_fact_force.py.

Subprocess-based, mirroring test_prefer_tools.py / test_protect_config.py.

Unlike the other aegis hooks, gateguard signals via a JSON envelope on stdout
(``hookSpecificOutput.permissionDecision == "deny"``) and its exit code is
always 0. These tests therefore assert on stdout, never on the exit code, and
isolate per-session state by pointing GATEGUARD_STATE_DIR at a fresh temp dir.
"""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HOOK = Path(__file__).resolve().parents[1] / "gateguard_fact_force.py"

# Env vars the hook consults for session-key resolution. Scrubbed from the
# subprocess env so resolution is driven only by the test payload, never by
# whatever launched the test runner.
_SESSION_ENV = ("CLAUDE_SESSION_ID", "CLAUDE_TRANSCRIPT_PATH", "CLAUDE_PROJECT_DIR")


class GateGuardTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # --- subprocess helpers ---

    def _env(self) -> dict:
        # Exemptions and operator patterns must come only from the test, never
        # the outer shell.
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in _SESSION_ENV and not k.startswith("GATEGUARD_")
        }
        env["GATEGUARD_STATE_DIR"] = str(self.state_dir)
        return env

    def run_hook(self, payload: dict, transcript_path: str | None = None):
        data = dict(payload)
        if transcript_path is not None:
            data["transcript_path"] = transcript_path
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(data),
            capture_output=True,
            text=True,
            timeout=5,
            env=self._env(),
        )

    def run_hook_raw(self, raw: str):
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=raw,
            capture_output=True,
            text=True,
            timeout=5,
            env=self._env(),
        )

    # --- assertion helpers ---

    def assertDenied(self, r, *, contains=()):
        self.assertEqual(r.returncode, 0, "hook must always exit 0")
        self.assertTrue(r.stdout.strip(), f"expected a deny envelope, got: {r.stdout!r}")
        env = json.loads(r.stdout)
        hso = env["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "PreToolUse")
        self.assertEqual(hso["permissionDecision"], "deny")
        reason = hso["permissionDecisionReason"]
        self.assertTrue(reason.startswith("[Fact-Forcing Gate]"))
        for needle in contains:
            self.assertIn(needle, reason)
        return reason

    def assertAllowed(self, r):
        self.assertEqual(r.returncode, 0, "hook must always exit 0")
        self.assertEqual(r.stdout.strip(), "", f"expected allow (empty stdout), got: {r.stdout!r}")

    @staticmethod
    def edit(file_path, session="s", tool="Edit"):
        return {"tool_name": tool, "tool_input": {"file_path": file_path}, "session_id": session}


class TestEditGate(GateGuardTestCase):
    def test_unread_code_file_denies_with_code_prompt(self):
        r = self.run_hook(self.edit("/proj/mod.py", session="e1"))
        self.assertDenied(
            r,
            contains=["import/require this file", "public functions/classes"],
        )

    def test_second_attempt_same_target_allows(self):
        first = self.run_hook(self.edit("/proj/mod.py", session="e2"))
        self.assertDenied(first)
        retry = self.run_hook(self.edit("/proj/mod.py", session="e2"))
        self.assertAllowed(retry)

    def test_config_file_gets_consumer_prompt(self):
        r = self.run_hook(self.edit("/proj/config.yaml", session="e3"))
        self.assertDenied(
            r,
            contains=["code or tooling that consumes this file", "fields/structure"],
        )

    def test_distinct_targets_each_deny(self):
        self.assertDenied(self.run_hook(self.edit("/a.py", session="e4")))
        # A different file in the same session is still its own first hit.
        self.assertDenied(self.run_hook(self.edit("/b.py", session="e4")))

    def test_sessions_are_isolated(self):
        self.assertDenied(self.run_hook(self.edit("/a.py", session="sessA")))
        # Same target, different session: independent state, denies again.
        self.assertDenied(self.run_hook(self.edit("/a.py", session="sessB")))

    def test_no_extension_defaults_to_code_prompt(self):
        r = self.run_hook(self.edit("/proj/Makefile_noext", session="e5"))
        self.assertDenied(r, contains=["public functions/classes"])

    def test_missing_file_path_allows(self):
        r = self.run_hook({"tool_name": "Edit", "tool_input": {}, "session_id": "e6"})
        self.assertAllowed(r)


class TestWriteGate(GateGuardTestCase):
    def test_new_code_file_denies_with_creation_prompt(self):
        r = self.run_hook(self.edit("/proj/new_mod.py", session="w1", tool="Write"))
        self.assertDenied(
            r,
            contains=["call this new file", "no existing file serves the same purpose"],
        )

    def test_new_config_file_consumer_prompt(self):
        r = self.run_hook(self.edit("/proj/new.json", session="w2", tool="Write"))
        self.assertDenied(r, contains=["code or tooling that will consume this file"])


class TestMultiEditGate(GateGuardTestCase):
    @staticmethod
    def multiedit(file_path, session="m"):
        return {
            "tool_name": "MultiEdit",
            "tool_input": {
                "file_path": file_path,
                "edits": [
                    {"old_string": "a", "new_string": "b"},
                    {"old_string": "c", "new_string": "d"},
                ],
            },
            "session_id": session,
        }

    def test_first_multiedit_on_unread_file_denies_and_names_it(self):
        r = self.run_hook(self.multiedit("/proj/mod.py", session="m1"))
        reason = self.assertDenied(r)
        self.assertIn("/proj/mod.py", reason)
        self.assertEqual(reason.count("/proj/mod.py"), 1)

    def test_second_multiedit_on_same_target_allows(self):
        payload = self.multiedit("/proj/mod.py", session="m2")
        self.assertDenied(self.run_hook(payload))
        self.assertAllowed(self.run_hook(payload))

    def test_working_doc_target_allows(self):
        r = self.run_hook(self.multiedit("/proj/docs/dev/project-management/notes.md", session="m3"))
        self.assertAllowed(r)

    def test_prior_read_target_allows(self):
        tpath = self.state_dir / "transcript.jsonl"
        line = {
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Read", "input": {"file_path": "/proj/mod.py"}}
                ]
            }
        }
        tpath.write_text(json.dumps(line) + "\n", encoding="utf-8")
        r = self.run_hook(self.multiedit("/proj/mod.py", session="m4"), transcript_path=str(tpath))
        self.assertAllowed(r)


class TestExemptions(GateGuardTestCase):
    def test_working_doc_dir_segment_exempt(self):
        # Non-markdown file under docs/dev/project-management/ is exempt via the dir segment.
        r = self.run_hook(self.edit("/proj/docs/dev/project-management/data.bin", session="x1"))
        self.assertAllowed(r)

    def test_prds_wip_dir_exempt(self):
        # Path outside docs/dev/project-management and with a non-doc extension, so only the
        # /prds/wip/ segment can grant the exemption (isolates that rule).
        r = self.run_hook(self.edit("/proj/prds/wip/spec.py", session="x2"))
        self.assertAllowed(r)

    def test_markdown_extension_exempt(self):
        r = self.run_hook(self.edit("/proj/README.md", session="x3"))
        self.assertAllowed(r)

    def test_working_doc_substring_does_not_match(self):
        # "/docs/dev/project-management.backup/" must NOT match the "/docs/dev/project-management/" segment.
        r = self.run_hook(self.edit("/srv/docs/dev/project-management.backup/code.py", session="x4"))
        self.assertDenied(r)

    def test_settings_json_exempt(self):
        self.assertAllowed(self.run_hook(self.edit("/home/u/.claude/settings.json", session="x5")))
        self.assertAllowed(
            self.run_hook(self.edit("/home/u/.claude/settings.local.json", session="x6"))
        )

    def test_gitignore_filename_exempt(self):
        r = self.run_hook(self.edit("/proj/.gitignore", session="x7"))
        self.assertAllowed(r)

    def test_session_scratchpad_write_exempt(self):
        # Temp/scratch paths are throwaway; gating them only causes retry
        # storms (regression: 14 consecutive Write denials on scratchpad files).
        r = self.run_hook(
            self.edit(
                "/private/tmp/claude-501/-Users-bob--claude/abc123/scratchpad/driver.py",
                session="x8",
                tool="Write",
            )
        )
        self.assertAllowed(r)

    def test_tmp_dir_code_exempt(self):
        r = self.run_hook(self.edit("/tmp/probe/main.py", session="x9"))
        self.assertAllowed(r)

    def test_var_folders_exempt(self):
        r = self.run_hook(
            self.edit("/private/var/folders/m6/x/T/tmp.abc/script.sh", session="x10", tool="Write")
        )
        self.assertAllowed(r)

    def test_tmp_dir_of_a_repository_is_gated(self):
        r = self.run_hook(self.edit("/repo/tmp/fixture_gen.py", session="x11", tool="Write"))
        self.assertDenied(r)

    def test_tmp_substring_does_not_match(self):
        # "tmpfile.py" and "mytmp/" must NOT match the "/tmp/" segment.
        r = self.run_hook(self.edit("/repo/src/tmpfile.py", session="x12"))
        self.assertDenied(r)
        r = self.run_hook(self.edit("/repo/mytmp/helper.py", session="x13"))
        self.assertDenied(r)


class TestOperatorExemptGlobs(GateGuardTestCase):
    """GATEGUARD_EXEMPT_GLOBS: operator-supplied fnmatch path exemptions."""

    def run_hook_with_globs(self, globs: str, payload: dict):
        env = self._env()
        env["GATEGUARD_EXEMPT_GLOBS"] = globs
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )

    def test_matching_glob_exempts_edit(self):
        r = self.run_hook_with_globs(
            "*/generated/*", self.edit("/proj/src/generated/api.py", session="g1")
        )
        self.assertAllowed(r)

    def test_non_matching_path_still_gated(self):
        r = self.run_hook_with_globs(
            "*/generated/*", self.edit("/proj/src/handwritten/api.py", session="g2")
        )
        self.assertDenied(r)

    def test_second_of_multiple_globs_matches(self):
        r = self.run_hook_with_globs(
            "*/vendor/*, */migrations/*",
            self.edit("/proj/db/migrations/0042_add_index.py", session="g3"),
        )
        self.assertAllowed(r)

    def test_blank_entries_ignored(self):
        # Stray commas and whitespace-only entries must not become
        # match-everything patterns.
        r = self.run_hook_with_globs(" , ,", self.edit("/proj/src/core.py", session="g4"))
        self.assertDenied(r)

    def test_unset_var_gates_normally(self):
        r = self.run_hook(self.edit("/proj/src/core.py", session="g5"))
        self.assertDenied(r)

    def test_exempts_write_and_multiedit(self):
        r = self.run_hook_with_globs(
            "*/generated/*",
            self.edit("/proj/gen/generated/x.py", session="g6", tool="Write"),
        )
        self.assertAllowed(r)
        r = self.run_hook_with_globs(
            "*/generated/*",
            self.edit("/proj/gen/generated/y.py", session="g7", tool="MultiEdit"),
        )
        self.assertAllowed(r)


class TestPriorReadSkip(GateGuardTestCase):
    def _transcript(self, file_path):
        tpath = self.state_dir / "transcript.jsonl"
        line = {
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Read", "input": {"file_path": file_path}}
                ]
            }
        }
        tpath.write_text(json.dumps(line) + "\n", encoding="utf-8")
        return str(tpath)

    def test_edit_after_prior_read_allows(self):
        tpath = self._transcript("/foo.py")
        r = self.run_hook(self.edit("/foo.py", session="r1"), transcript_path=tpath)
        self.assertAllowed(r)

    def test_edit_of_other_file_still_denies(self):
        tpath = self._transcript("/foo.py")
        r = self.run_hook(self.edit("/bar.py", session="r2"), transcript_path=tpath)
        self.assertDenied(r)


class TestMalformedTranscriptLines(GateGuardTestCase):
    def test_non_object_transcript_line_still_denies(self):
        tpath = self.state_dir / "transcript.jsonl"
        tpath.write_text('["Read", "/x/y.py"]\n', encoding="utf-8")
        r = self.run_hook(self.edit("/x/y.py", session="m1"), transcript_path=str(tpath))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertDenied(r)

    def test_genuine_read_after_malformed_line_still_allows(self):
        tpath = self.state_dir / "transcript.jsonl"
        real = {
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Read", "input": {"file_path": "/x/y.py"}}
                ]
            }
        }
        tpath.write_text('["Read", "/x/y.py"]\n' + json.dumps(real) + "\n", encoding="utf-8")
        r = self.run_hook(self.edit("/x/y.py", session="mt2"), transcript_path=str(tpath))
        self.assertAllowed(r)
        self.assertEqual(r.stderr, "", f"traceback on stderr: {r.stderr!r}")

    def test_read_of_other_file_after_malformed_line_still_denies(self):
        tpath = self.state_dir / "transcript.jsonl"
        other = {
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Read", "input": {"file_path": "/x/other.py"}}
                ]
            }
        }
        tpath.write_text('["Read", "/x/y.py"]\n' + json.dumps(other) + "\n", encoding="utf-8")
        r = self.run_hook(self.edit("/x/y.py", session="mt3"), transcript_path=str(tpath))
        self.assertDenied(r)
        self.assertEqual(r.stderr, "", f"traceback on stderr: {r.stderr!r}")

    def test_non_object_json_string_line_still_denies(self):
        # json.dumps escapes inner quotes, so '"Read"' only survives in the raw
        # bytes when the closing quote of the string follows the word. Then the
        # line passes the byte pre-filter and reaches the JSON parse.
        line = json.dumps('/x/y.py "Read')
        self.assertIn('"Read"', line)
        tpath = self.state_dir / "transcript.jsonl"
        tpath.write_text(line + "\n", encoding="utf-8")
        r = self.run_hook(self.edit("/x/y.py", session="mt4"), transcript_path=str(tpath))
        self.assertDenied(r)
        self.assertEqual(r.stderr, "", f"traceback on stderr: {r.stderr!r}")


class TestMainErrorsPropagate(GateGuardTestCase):
    """main() runs in-process: patching evaluate needs the module object."""

    def setUp(self) -> None:
        super().setUp()
        # Set the environment first: the hook binds STATE_DIR at import time
        # and prunes it. The patch puts the outer environment back.
        env_patch = mock.patch.dict(os.environ)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        for k in [k for k in os.environ if k.startswith("GATEGUARD_")]:
            del os.environ[k]
        os.environ["GATEGUARD_STATE_DIR"] = str(self.state_dir)
        sys.path.insert(0, str(HOOK.parent))
        try:
            spec = importlib.util.spec_from_file_location("gateguard_fact_force", HOOK)
            self.module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.module)
        finally:
            sys.path.remove(str(HOOK.parent))
        self.module.read_input = lambda: {}

    def _run_main(self, evaluate=None, **patches):
        self.module.evaluate = evaluate if evaluate is not None else (lambda data: None)
        for name, fn in patches.items():
            setattr(self.module, name, fn)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.module.main()
        return code, out.getvalue(), err.getvalue()

    @staticmethod
    def _raising(exc):
        def fn(*args, **kwargs):
            raise exc

        return fn

    # An internal error must reach the dispatcher, which blocks the call. A
    # catch-all that returns 0 here would turn the gate off with no visible sign.
    def test_an_error_in_evaluate_propagates_to_the_dispatcher(self):
        for exc in (RuntimeError("boom"), ValueError("bad")):
            with self.subTest(exc=type(exc).__name__):
                with self.assertRaises(type(exc)):
                    self._run_main(self._raising(exc))

    def test_system_exit_still_propagates(self):
        with self.assertRaises(SystemExit):
            self._run_main(self._raising(SystemExit(3)))

    def test_keyboard_interrupt_still_propagates(self):
        with self.assertRaises(KeyboardInterrupt):
            self._run_main(self._raising(KeyboardInterrupt()))

    def test_deny_envelope_still_reaches_stdout_and_returns_zero(self):
        for deny in ('{"decision": "deny-one"}', '{"decision": "deny-two"}'):
            with self.subTest(deny=deny):
                code, out, err = self._run_main(lambda data, deny=deny: deny)
                self.assertEqual(code, 0)
                self.assertEqual(out.strip(), deny)
                self.assertEqual(err, "")

    def test_none_from_evaluate_writes_nothing_and_returns_zero(self):
        code, out, err = self._run_main(lambda data: None)
        self.assertEqual((code, out, err), (0, "", ""))

    def test_an_oserror_in_prune_propagates_to_the_dispatcher(self):
        with self.assertRaises(OSError):
            self._run_main(prune_stale_state_files=self._raising(OSError("disk")))

    def test_an_error_in_read_input_propagates_to_the_dispatcher(self):
        with self.assertRaises(RuntimeError):
            self._run_main(read_input=self._raising(RuntimeError("stdin")))

    def test_system_exit_in_prune_still_propagates(self):
        with self.assertRaises(SystemExit):
            self._run_main(prune_stale_state_files=self._raising(SystemExit(3)))

    def test_an_error_propagates_through_run_too(self):
        # The dispatcher calls run(), not main().
        self.module.evaluate = self._raising(RuntimeError("boom"))
        with self.assertRaises(RuntimeError):
            self.module.run({"tool_name": "Edit", "tool_input": {}})


class TestStatePersistence(GateGuardTestCase):
    def _write_state(self, session, checked, last_active):
        sf = self.state_dir / f"state-{session}.json"
        sf.write_text(json.dumps({"checked": checked, "last_active": last_active}), encoding="utf-8")
        return sf

    def test_recent_checked_target_allows(self):
        self._write_state("st1", ["/foo.py"], time.time())
        r = self.run_hook(self.edit("/foo.py", session="st1"))
        self.assertAllowed(r)

    def test_expired_state_refires(self):
        # last_active older than the 30-minute timeout: state is pruned, so the
        # previously-checked target gates again.
        self._write_state("st2", ["/foo.py"], time.time() - 31 * 60)
        r = self.run_hook(self.edit("/foo.py", session="st2"))
        self.assertDenied(r)

    def test_state_file_written_under_state_dir(self):
        self.assertDenied(self.run_hook(self.edit("/foo.py", session="st3")))
        self.assertTrue((self.state_dir / "state-st3.json").exists())

    def test_corrupt_state_file_fails_open_and_denies(self):
        sf = self.state_dir / "state-st4.json"
        sf.write_text("{not valid json", encoding="utf-8")
        # Corrupt state is treated as empty, so the first hit still gates.
        self.assertDenied(self.run_hook(self.edit("/foo.py", session="st4")))

    def test_non_dict_state_json_treated_as_fresh_and_denies(self):
        # Valid JSON that is not a dict ([], "x", 42) must be treated as an
        # empty default, so the first edit of an unread file still denies.
        # A loader that calls .get() on the parsed value will crash here.
        for i, value in enumerate([[], "x", 42]):
            with self.subTest(value=value):
                session = f"st5_{i}"
                sf = self.state_dir / f"state-{session}.json"
                sf.write_text(json.dumps(value), encoding="utf-8")
                r = self.run_hook(self.edit("/foo.py", session=session))
                self.assertDenied(r)

    def test_state_file_that_is_not_utf8_counts_as_fresh_and_denies(self):
        (self.state_dir / "state-st8.json").write_bytes(b"\xff\xfe\x00")
        r = self.run_hook(self.edit("/foo.py", session="st8"))
        self.assertDenied(r)
        self.assertEqual(r.stderr, "")

    def test_state_with_a_damaged_last_active_counts_as_expired_and_denies(self):
        for i, value in enumerate([None, "yesterday", [1]]):
            with self.subTest(value=value):
                session = f"st6_{i}"
                self._write_state(session, ["/foo.py"], value)
                self.assertDenied(self.run_hook(self.edit("/foo.py", session=session)))

    def test_destructive_command_with_a_lone_surrogate_denies_with_no_error(self):
        # JSON can carry a lone surrogate; strict UTF-8 refuses to encode it.
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf build\ud800"},
            "session_id": "st7",
        }
        r = self.run_hook(payload)
        self.assertDenied(r)
        self.assertEqual(r.stderr, "")

    def test_state_that_cannot_be_saved_is_an_error_and_not_an_endless_deny(self):
        # Point GATEGUARD_STATE_DIR at a path whose parent is a regular file,
        # so mkdir(parents=True) raises NotADirectoryError (an OSError subclass).
        # With no saved state the gate would deny each retry of the same edit
        # with no end. The error must reach the dispatcher, which blocks the
        # call, names this check and tells how to switch it off.
        blocker = self.state_dir / "blocker"
        blocker.write_bytes(b"x")
        bad_state_dir = str(blocker / "sub")
        env = self._env()
        env["GATEGUARD_STATE_DIR"] = bad_state_dir
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(self.edit("/foo.py", session="io1")),
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertIn("NotADirectoryError", r.stderr)


class TestSessionKeyResolution(GateGuardTestCase):
    def test_long_session_id_with_a_lone_surrogate_gates_with_no_error(self):
        # JSON can carry a lone surrogate; strict UTF-8 refuses to encode it.
        # An id over 64 characters is hashed, and the hash encodes it.
        payload = self.edit("/a.py", session="s" * 70 + "\ud800")
        r = self.run_hook(payload)
        self.assertDenied(r)
        self.assertEqual(r.stderr, "")
        self.assertAllowed(self.run_hook(payload))

    def test_camelcase_session_id_isolates_state(self):
        payload = {"tool_name": "Edit", "tool_input": {"file_path": "/a.py"}, "sessionId": "camel1"}
        self.assertDenied(self.run_hook(payload))
        self.assertAllowed(self.run_hook(payload))

    def test_transcript_fallback_when_no_session_id(self):
        # No session_id/sessionId: the transcript path becomes the state key, so
        # two calls sharing it share state (deny then allow).
        tpath = str(self.state_dir / "tx.jsonl")
        Path(tpath).write_text("\n", encoding="utf-8")
        payload = {"tool_name": "Edit", "tool_input": {"file_path": "/a.py"}}
        self.assertDenied(self.run_hook(payload, transcript_path=tpath))
        self.assertAllowed(self.run_hook(payload, transcript_path=tpath))


class TestPathSanitization(GateGuardTestCase):
    def test_control_chars_stripped_from_reported_path(self):
        r = self.run_hook(self.edit("/proj/ev\nil.py", session="p1"))
        reason = self.assertDenied(r)
        # The raw newline inside the path must not survive into the message body
        # of the path line (sanitize_path replaces control chars with spaces).
        self.assertNotIn("/proj/ev\nil.py", reason)


class TestMalformedInput(GateGuardTestCase):
    def test_empty_stdin_allows(self):
        r = self.run_hook_raw("")
        self.assertAllowed(r)

    def test_invalid_json_allows(self):
        r = self.run_hook_raw("not json at all")
        self.assertAllowed(r)

    def test_non_dict_json_allows(self):
        r = self.run_hook_raw("[1, 2, 3]")
        self.assertAllowed(r)

    def test_unknown_tool_allows(self):
        r = self.run_hook({"tool_name": "Read", "tool_input": {"file_path": "/a.py"}, "session_id": "u1"})
        self.assertAllowed(r)


class TestMalformedFieldTypes(GateGuardTestCase):
    def test_wrong_typed_fields_allow_without_crash(self):
        cases = [
            ("tool_name is non-string", {"tool_name": 5, "tool_input": {"file_path": "/a.py"}}),
            ("tool_input is non-dict", {"tool_name": "Edit", "tool_input": "notadict"}),
            ("file_path is non-string", {"tool_name": "Edit", "tool_input": {"file_path": 42}}),
            ("command is non-string", {"tool_name": "Bash", "tool_input": {"command": ["x"]}}),
        ]
        for label, payload in cases:
            with self.subTest(case=label):
                r = self.run_hook(payload)
                self.assertAllowed(r)
                self.assertEqual(r.stderr, "", f"traceback on stderr for case {label!r}: {r.stderr}")


class TestLineOneAndClosingLine(GateGuardTestCase):
    _LINE1 = "[Fact-Forcing Gate] Present the facts below, then retry the same operation."
    _CLOSING = (
        "Unattended: gather the facts from the file itself, present them, "
        "retry once; if still denied, skip and record the denial"
    )
    _CLOSING_SHORT = (
        "Unattended: gather the facts, present them, "
        "retry once; if still denied, skip and record the denial"
    )
    _SKILL_LINE = "How to answer: the `aegis:gateguard` skill."

    def _assert_pinned(self, r, closing=_CLOSING_SHORT):
        reason = self.assertDenied(r)
        self.assertEqual(reason.splitlines()[0], self._LINE1)
        self.assertEqual(reason.splitlines()[-2:], [closing, self._SKILL_LINE])
        self.assertEqual(reason.count("Unattended:"), 1)
        self.assertEqual(reason.count("aegis:gateguard"), 1)

    def test_edit_code_branch(self):
        self._assert_pinned(self.run_hook(self.edit("/proj/mod.py", session="pin1")), self._CLOSING)

    def test_edit_non_code_branch(self):
        r = self.run_hook(self.edit("/proj/config.yaml", session="pin2"))
        self._assert_pinned(r, self._CLOSING)

    def test_multiedit(self):
        payload = {
            "tool_name": "MultiEdit",
            "tool_input": {
                "file_path": "/proj/mod.py",
                "edits": [{"old_string": "a", "new_string": "b"}],
            },
            "session_id": "pin3",
        }
        self._assert_pinned(self.run_hook(payload), self._CLOSING)

    def test_multiedit_message_for_several_files(self):
        env = mock.patch.dict(os.environ, {"GATEGUARD_STATE_DIR": str(self.state_dir)})
        path = mock.patch.object(sys, "path", [str(HOOK.parent), *sys.path])
        with env, path:
            msg = _load_gateguard_module().multiedit_gate_msg(["/proj/a.py", "/proj/b.yaml"])
        self.assertEqual(msg.splitlines()[-2:], [self._CLOSING, self._SKILL_LINE])

    def test_write_code_branch(self):
        self._assert_pinned(self.run_hook(self.edit("/proj/new_mod.py", session="pin4", tool="Write")))

    def test_write_non_code_branch(self):
        self._assert_pinned(self.run_hook(self.edit("/proj/new.json", session="pin5", tool="Write")))

    def test_destructive_bash(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}, "session_id": "pin6"}
        self._assert_pinned(self.run_hook(payload))


_RUN_ENV_KEYS = (
    "GATEGUARD_STATE_DIR",
    "GATEGUARD_EXEMPT_GLOBS",
    "GATEGUARD_BASH_EXTRA_DESTRUCTIVE",
    *_SESSION_ENV,
)


def _load_gateguard_module():
    spec = importlib.util.spec_from_file_location("gateguard_fact_force", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestRunParity(GateGuardTestCase):
    """run(payload) must match the subprocess path byte for byte."""

    def setUp(self) -> None:
        super().setUp()
        saved = {k: os.environ.get(k) for k in _RUN_ENV_KEYS}
        for k in _RUN_ENV_KEYS:
            os.environ.pop(k, None)
        os.environ["GATEGUARD_STATE_DIR"] = str(self.state_dir)
        self.addCleanup(self._restore_env, saved)
        # Load last: the hook binds STATE_DIR at import time.
        self.module = _load_gateguard_module()

    @staticmethod
    def _restore_env(saved):
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _clear_state(self):
        for f in self.state_dir.iterdir():
            if f.is_file():
                f.unlink()

    def assert_parity(self, payload):
        # Each path starts from an empty state dir so neither sees the other's marks.
        with self.subTest(payload=payload):
            self._clear_state()
            sub = self.run_hook(payload)
            expected = (sub.returncode, sub.stdout, sub.stderr)
            self._clear_state()
            actual = self.module.run(payload)
            self.assertEqual(actual, expected)
        return actual

    def assert_deny(self, actual):
        code, out, _ = actual
        self.assertEqual(code, 0, "hook must always exit 0")
        env = json.loads(out)
        hso = env["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "deny")
        self.assertTrue(hso["permissionDecisionReason"].startswith("[Fact-Forcing Gate]"))

    def assert_allow(self, actual):
        self.assertEqual(actual[0], 0, "hook must always exit 0")
        self.assertEqual(actual[1], "", "allow must leave stdout empty")
        self.assertEqual(actual[2], "", "allow on malformed input must leave stderr empty too")

    def test_run_denies_unread_edit_with_same_envelope_as_subprocess(self):
        self.assert_deny(self.assert_parity(self.edit("/proj/mod.py", session="rp1")))

    def test_run_denies_new_code_write_with_same_envelope_as_subprocess(self):
        payload = self.edit("/proj/new_mod.py", session="rp2", tool="Write")
        self.assert_deny(self.assert_parity(payload))

    def test_run_denies_multiedit_with_same_envelope_as_subprocess(self):
        payload = {
            "tool_name": "MultiEdit",
            "tool_input": {
                "file_path": "/proj/mod.py",
                "edits": [{"old_string": "a", "new_string": "b"}],
            },
            "session_id": "rp3",
        }
        self.assert_deny(self.assert_parity(payload))

    def test_run_denies_destructive_bash_with_same_envelope_as_subprocess(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}, "session_id": "rp4"}
        self.assert_deny(self.assert_parity(payload))

    def test_run_allows_markdown_edit_with_empty_stdout_as_subprocess(self):
        self.assert_allow(self.assert_parity(self.edit("/proj/README.md", session="rp5")))

    def test_run_allows_plain_bash_with_empty_stdout_as_subprocess(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "ls -la"}, "session_id": "rp6"}
        self.assert_allow(self.assert_parity(payload))

    def test_run_denies_near_miss_working_doc_path_as_subprocess(self):
        # Substring of the exempt segment must not exempt the path.
        path = "/srv/docs/dev/project-management.backup/code.py"
        self.assert_deny(self.assert_parity(self.edit(path, session="rp7")))

    def test_run_fails_open_on_malformed_payloads_as_subprocess(self):
        payloads = [
            {},
            {"tool_input": {}},
            {"tool_name": "Edit", "tool_input": "notadict"},
            {"tool_name": "Bash", "tool_input": {"command": ["x"]}},
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                self.assert_allow(self.assert_parity(payload))


if __name__ == "__main__":
    unittest.main()
