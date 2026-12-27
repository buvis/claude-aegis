"""Tests for hooks/lib/hook_flags.py."""

import contextlib
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))  # hooks/lib/
import hook_flags


class TestConstants(unittest.TestCase):
    def test_dry_run_env_var_name_constant(self) -> None:
        self.assertEqual(hook_flags.BUVIS_HOOK_DRY_RUN, "BUVIS_HOOK_DRY_RUN")

    def test_disabled_hooks_env_var_name_constant(self) -> None:
        self.assertEqual(hook_flags.BUVIS_DISABLED_HOOKS, "BUVIS_DISABLED_HOOKS")


class TestIsDryRun(unittest.TestCase):
    def test_false_when_env_var_absent(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(hook_flags.is_dry_run())

    def test_false_when_env_var_empty_or_whitespace_only(self) -> None:
        with patch.dict(os.environ, {"BUVIS_HOOK_DRY_RUN": ""}, clear=True):
            self.assertFalse(hook_flags.is_dry_run())
        with patch.dict(os.environ, {"BUVIS_HOOK_DRY_RUN": "   "}, clear=True):
            self.assertFalse(hook_flags.is_dry_run())

    def test_true_for_values_that_look_falsy(self) -> None:
        # Spec: non-empty after strip() means dry-run, even "0" or "false".
        with patch.dict(os.environ, {"BUVIS_HOOK_DRY_RUN": "0"}, clear=True):
            self.assertTrue(hook_flags.is_dry_run())
        with patch.dict(os.environ, {"BUVIS_HOOK_DRY_RUN": "false"}, clear=True):
            self.assertTrue(hook_flags.is_dry_run())

    def test_rereads_env_var_on_every_call_no_caching(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(hook_flags.is_dry_run())
            os.environ["BUVIS_HOOK_DRY_RUN"] = "1"
            self.assertTrue(hook_flags.is_dry_run())
            del os.environ["BUVIS_HOOK_DRY_RUN"]
            self.assertFalse(hook_flags.is_dry_run())


class TestDisabledHooks(unittest.TestCase):
    def test_empty_set_when_env_var_absent(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(hook_flags.disabled_hooks(), set())

    def test_empty_set_when_env_var_empty_string(self) -> None:
        with patch.dict(os.environ, {"BUVIS_DISABLED_HOOKS": ""}, clear=True):
            self.assertEqual(hook_flags.disabled_hooks(), set())

    def test_parses_single_hook_id(self) -> None:
        with patch.dict(
            os.environ, {"BUVIS_DISABLED_HOOKS": "prefer_tools"}, clear=True
        ):
            self.assertEqual(hook_flags.disabled_hooks(), {"prefer_tools"})

    def test_parses_multiple_ids_and_strips_whitespace(self) -> None:
        with patch.dict(
            os.environ,
            {"BUVIS_DISABLED_HOOKS": " prefer_tools , block_force_push "},
            clear=True,
        ):
            self.assertEqual(
                hook_flags.disabled_hooks(), {"prefer_tools", "block_force_push"}
            )

    def test_drops_empty_entries_from_stray_commas(self) -> None:
        with patch.dict(
            os.environ,
            {"BUVIS_DISABLED_HOOKS": "prefer_tools,,block_force_push,"},
            clear=True,
        ):
            self.assertEqual(
                hook_flags.disabled_hooks(), {"prefer_tools", "block_force_push"}
            )

    def test_rereads_env_var_on_every_call_no_caching(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(hook_flags.disabled_hooks(), set())
            os.environ["BUVIS_DISABLED_HOOKS"] = "prefer_tools"
            self.assertEqual(hook_flags.disabled_hooks(), {"prefer_tools"})


class TestIsDisabled(unittest.TestCase):
    def test_true_and_warns_for_listed_hook(self) -> None:
        with patch.dict(
            os.environ, {"BUVIS_DISABLED_HOOKS": "prefer_tools"}, clear=True
        ):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = hook_flags.is_disabled("prefer_tools")
            self.assertTrue(result)
            self.assertEqual(
                stderr.getvalue(),
                "[HookDisabled] prefer_tools is disabled via BUVIS_DISABLED_HOOKS\n",
            )

    def test_true_and_warns_for_second_listed_hook(self) -> None:
        with patch.dict(
            os.environ,
            {"BUVIS_DISABLED_HOOKS": "prefer_tools,block_force_push"},
            clear=True,
        ):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = hook_flags.is_disabled("block_force_push")
            self.assertTrue(result)
            self.assertEqual(
                stderr.getvalue(),
                "[HookDisabled] block_force_push is disabled via BUVIS_DISABLED_HOOKS\n",
            )

    def test_false_and_silent_for_unlisted_hook(self) -> None:
        with patch.dict(
            os.environ, {"BUVIS_DISABLED_HOOKS": "prefer_tools"}, clear=True
        ):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = hook_flags.is_disabled("block_force_push")
            self.assertFalse(result)
            self.assertEqual(stderr.getvalue(), "")

    def test_false_and_silent_when_env_var_absent(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = hook_flags.is_disabled("prefer_tools")
            self.assertFalse(result)
            self.assertEqual(stderr.getvalue(), "")

    def test_does_not_match_on_substring_near_miss(self) -> None:
        with patch.dict(
            os.environ, {"BUVIS_DISABLED_HOOKS": "prefer_tools_extra"}, clear=True
        ):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = hook_flags.is_disabled("prefer_tools")
            self.assertFalse(result)
            self.assertEqual(stderr.getvalue(), "")

    def test_warns_every_call_not_just_first(self) -> None:
        with patch.dict(
            os.environ, {"BUVIS_DISABLED_HOOKS": "prefer_tools"}, clear=True
        ):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                hook_flags.is_disabled("prefer_tools")
                hook_flags.is_disabled("prefer_tools")
            self.assertEqual(
                stderr.getvalue().count(
                    "[HookDisabled] prefer_tools is disabled via BUVIS_DISABLED_HOOKS"
                ),
                2,
            )


class TestEmit(unittest.TestCase):
    def test_block_exits_2_and_prints_reason(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as cm:
                    hook_flags.emit(
                        "block",
                        "destructive command",
                        hook_id="block_force_push",
                        ctx={"tool": "Bash", "target": "git push --force"},
                    )
            self.assertEqual(cm.exception.code, 2)
            self.assertEqual(stderr.getvalue(), "destructive command\n")

    def test_allow_exits_0_without_output(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as cm:
                    hook_flags.emit(
                        "allow",
                        "safe command",
                        hook_id="block_force_push",
                        ctx={"tool": "Bash", "target": "git status"},
                    )
            self.assertEqual(cm.exception.code, 0)
            self.assertEqual(stderr.getvalue(), "")

    def test_unknown_decision_treated_as_allow_with_no_output(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as cm:
                    hook_flags.emit(
                        "Block",
                        "near-miss decision string",
                        hook_id="block_force_push",
                        ctx={"tool": "Bash", "target": "git status"},
                    )
            self.assertEqual(cm.exception.code, 0)
            self.assertEqual(stderr.getvalue(), "")

    def test_dry_run_block_prints_preview_and_exits_0_without_blocking(self) -> None:
        with patch.dict(os.environ, {"BUVIS_HOOK_DRY_RUN": "1"}, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as cm:
                    hook_flags.emit(
                        "block",
                        "destructive command",
                        hook_id="block_force_push",
                        ctx={"tool": "Bash", "target": "git push --force"},
                    )
            self.assertEqual(cm.exception.code, 0)
            self.assertEqual(
                stderr.getvalue(),
                "[DryRun] block_force_push would block: destructive command "
                "(tool=Bash, target=git push --force)\n",
            )

    def test_dry_run_allow_prints_preview_and_exits_0(self) -> None:
        with patch.dict(os.environ, {"BUVIS_HOOK_DRY_RUN": "1"}, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as cm:
                    hook_flags.emit(
                        "allow",
                        "safe command",
                        hook_id="prefer_tools",
                        ctx={"tool": "Read", "target": "foo.py"},
                    )
            self.assertEqual(cm.exception.code, 0)
            self.assertEqual(
                stderr.getvalue(),
                "[DryRun] prefer_tools would allow: safe command "
                "(tool=Read, target=foo.py)\n",
            )

    def test_dry_run_checked_before_decision_even_for_falsy_looking_value(
        self,
    ) -> None:
        # Spec: dry-run is checked first regardless of decision, and a
        # non-empty value like "0" still counts as dry-run-enabled.
        with patch.dict(os.environ, {"BUVIS_HOOK_DRY_RUN": "0"}, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as cm:
                    hook_flags.emit(
                        "block",
                        "destructive command",
                        hook_id="block_force_push",
                        ctx={"tool": "Bash", "target": "git push --force"},
                    )
            self.assertEqual(cm.exception.code, 0)
            self.assertEqual(
                stderr.getvalue(),
                "[DryRun] block_force_push would block: destructive command "
                "(tool=Bash, target=git push --force)\n",
            )


class TestPreviewIsShort(unittest.TestCase):
    AT_LIMIT = "a" * 100 + "b" * 100
    OVER_LIMIT = AT_LIMIT + "Z"

    def emit_stderr(
        self, decision: str, reason: str, ctx: dict, *, dry_run: bool = True
    ) -> tuple[int, str]:
        env = {"BUVIS_HOOK_DRY_RUN": "1"} if dry_run else {}
        with patch.dict(os.environ, env, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as cm:
                    hook_flags.emit(decision, reason, hook_id="some_hook", ctx=ctx)
        return cm.exception.code, stderr.getvalue()

    def test_preview_limit_is_200_characters(self) -> None:
        self.assertEqual(hook_flags.PREVIEW_LIMIT, 200)

    def test_shorten_keeps_text_up_to_the_limit(self) -> None:
        for text in ("", "git status", "x" * 199, self.AT_LIMIT, "q\n" * 100):
            with self.subTest(length=len(text)):
                self.assertEqual(hook_flags.shorten(text), text)

    def test_shorten_cuts_longer_text_and_reports_full_length(self) -> None:
        self.assertEqual(
            hook_flags.shorten(self.OVER_LIMIT),
            f"{self.AT_LIMIT}... (201 characters)",
        )
        self.assertEqual(
            hook_flags.shorten("c" * 200 + "d" * 150),
            "c" * 200 + "... (350 characters)",
        )

    def test_dry_run_shows_target_of_200_characters_unchanged(self) -> None:
        code, err = self.emit_stderr(
            "block", "nope", {"tool": "Bash", "target": self.AT_LIMIT}
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            err,
            "[DryRun] some_hook would block: nope "
            f"(tool=Bash, target={self.AT_LIMIT})\n",
        )

    def test_dry_run_cuts_target_of_201_characters(self) -> None:
        for decision in ("block", "allow"):
            with self.subTest(decision=decision):
                code, err = self.emit_stderr(
                    decision, "why", {"tool": "Write", "target": self.OVER_LIMIT}
                )
                self.assertEqual(code, 0)
                self.assertEqual(
                    err,
                    f"[DryRun] some_hook would {decision}: why (tool=Write, "
                    f"target={self.AT_LIMIT}... (201 characters))\n",
                )

    def test_dry_run_limits_the_string_form_of_a_non_string_target(self) -> None:
        target = ["e" * 300]
        _, err = self.emit_stderr("block", "why", {"tool": "Edit", "target": target})
        self.assertEqual(
            err,
            "[DryRun] some_hook would block: why (tool=Edit, "
            f"target={str(target)[:200]}... ({len(str(target))} characters))\n",
        )

    def test_dry_run_prints_only_first_line_of_reason(self) -> None:
        for decision, first in (("block", "BLOCKED: one"), ("allow", "fine: two")):
            with self.subTest(decision=decision):
                _, err = self.emit_stderr(
                    decision,
                    f'{first}\nGot: "secret"\n\nlast line',
                    {"tool": "Bash", "target": "ls"},
                )
                self.assertEqual(
                    err,
                    f"[DryRun] some_hook would {decision}: {first} "
                    "(tool=Bash, target=ls)\n",
                )

    def test_dry_run_does_not_cut_a_long_first_reason_line(self) -> None:
        first = "r" * 250
        _, err = self.emit_stderr("block", f"{first}\nmore", {})
        self.assertEqual(
            err, f"[DryRun] some_hook would block: {first} (tool=, target=)\n"
        )

    def test_real_block_prints_whole_reason_however_long(self) -> None:
        reason = "r" * 250 + '\nGot: "subject"\nlast line'
        code, err = self.emit_stderr(
            "block",
            reason,
            {"tool": "Bash", "target": self.OVER_LIMIT},
            dry_run=False,
        )
        self.assertEqual(code, 2)
        self.assertEqual(err, f"{reason}\n")


if __name__ == "__main__":
    unittest.main()
