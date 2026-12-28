"""Tests for hooks/block_suppression_markers.py.

Marker strings are assembled at runtime via ``marker()`` so this source file
never contains a literal suppression marker - that keeps the file writable even
while an older build of the very hook under test is installed and watching
edits. The hook is still exercised with the real, assembled marker through the
subprocess call.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import _common
import block_suppression_markers
import gateguard_fact_force

HOOK = Path(__file__).resolve().parents[1] / "block_suppression_markers.py"


def marker(rest: str, lead: str = "#") -> str:
    """Build a suppression marker (e.g. marker(" noqa") -> the noqa comment)."""
    return lead + rest


def run_hook(
    payload: dict | str | None, env: dict[str, str] | None = None, timeout: float = 5
) -> subprocess.CompletedProcess[str]:
    if payload is None:
        stdin = ""
    elif isinstance(payload, str):
        stdin = payload
    else:
        stdin = json.dumps(payload)
    run_env = None
    if env is not None:
        run_env = {**os.environ, **env}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=run_env,
    )


def edit(old: str, new: str) -> dict:
    return {"tool_name": "Edit", "tool_input": {"old_string": old, "new_string": new}}


class TestBlocks(unittest.TestCase):
    def test_blocks_added_type_ignore(self) -> None:
        r = run_hook(edit("x = 1", "x = 1  " + marker(" type: ignore")))
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED", r.stderr)
        self.assertIn("type: ignore", r.stderr)

    def test_blocks_added_noqa(self) -> None:
        r = run_hook(edit("x = 1", "x = 1  " + marker(" noqa")))
        self.assertEqual(r.returncode, 2)

    def test_blocks_rust_allow(self) -> None:
        r = run_hook(edit("fn f() {}", marker("[allow(dead_code)]") + "\nfn f() {}"))
        self.assertEqual(r.returncode, 2)

    def test_blocks_file_level_ruff_noqa(self) -> None:
        # Whole-file ruff suppression: stronger than a per-line one.
        r = run_hook(edit("import os", "import os  " + marker(" ruff: noqa")))
        self.assertEqual(r.returncode, 2)

    def test_blocks_flake8_file_noqa(self) -> None:
        r = run_hook(edit("import os", marker(" flake8: noqa") + "\nimport os"))
        self.assertEqual(r.returncode, 2)

    def test_blocks_pyright_ignore(self) -> None:
        r = run_hook(edit("x = y", "x = y  " + marker(" pyright: ignore")))
        self.assertEqual(r.returncode, 2)

    def test_blocks_mypy_disable(self) -> None:
        r = run_hook(edit("x = y", "x = y  " + marker(" mypy: disable-error-code")))
        self.assertEqual(r.returncode, 2)

    def test_blocks_bandit_nosec(self) -> None:
        r = run_hook(edit("run(s)", "run(s)  " + marker(" nosec B602")))
        self.assertEqual(r.returncode, 2)

    def test_blocks_biome_ignore(self) -> None:
        r = run_hook(edit("const a = 1", marker(" biome-ignore lint", "//") + "\nconst a = 1"))
        self.assertEqual(r.returncode, 2)

    def test_blocks_write_new_file_with_marker(self) -> None:
        # A brand-new file (no old baseline) whose content carries a marker.
        path = os.path.join(tempfile.gettempdir(), "aegis_nonexistent_xyz.ts")
        if os.path.exists(path):
            os.remove(path)
        content = "x;  " + marker(" @ts-ignore", "//")
        r = run_hook({"tool_name": "Write", "tool_input": {"file_path": path, "content": content}})
        self.assertEqual(r.returncode, 2)

    def test_dry_run_previews_block_without_blocking(self) -> None:
        r = run_hook(
            edit("x = 1", "x = 1  " + marker(" noqa")),
            env={"BUVIS_HOOK_DRY_RUN": "1"},
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[DryRun] block_suppression_markers would block:", r.stderr
        )
        self.assertIn("tool=Edit", r.stderr)
        self.assertIn("target=)", r.stderr)

    def test_allows_when_disabled_via_env_on_payload_that_would_block(self) -> None:
        r = run_hook(
            edit("x = 1", "x = 1  " + marker(" noqa")),
            env={"BUVIS_DISABLED_HOOKS": "block_suppression_markers"},
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[HookDisabled] block_suppression_markers is disabled via BUVIS_DISABLED_HOOKS",
            r.stderr,
        )


class TestWorkingDocExtensions(unittest.TestCase):
    def test_common_exports_working_doc_extension_tuple(self) -> None:
        self.assertEqual(
            _common.WORKING_DOC_EXTENSIONS, (".md", ".markdown", ".txt", ".rst")
        )

    def test_gateguard_alias_is_same_object_as_common_constant(self) -> None:
        # Identity, not equality: a parallel literal copy must fail this.
        self.assertIs(
            gateguard_fact_force._WORKING_DOC_EXTENSIONS,
            _common.WORKING_DOC_EXTENSIONS,
        )


class TestAllows(unittest.TestCase):
    def test_allows_marker_carried_through_edit(self) -> None:
        # Same marker in old and new (count delta 0) is not a new addition.
        m = marker(" type: ignore")
        r = run_hook(edit("a  " + m, "b  " + m))
        self.assertEqual(r.returncode, 0)

    def test_allows_edit_without_markers(self) -> None:
        r = run_hook(edit("x = 1", "x = 2"))
        self.assertEqual(r.returncode, 0)

    def test_allows_unrelated_tool(self) -> None:
        r = run_hook({"tool_name": "Read", "tool_input": {"file_path": "/x"}})
        self.assertEqual(r.returncode, 0)

    def test_blocks_marker_with_nearby_apostrophe(self) -> None:
        # Apostrophes in comments/contractions must not hide a real marker.
        new = "x = foo()  " + marker(" type: ignore") + "\n# this won't matter"
        r = run_hook(edit("x = foo()", new))
        self.assertEqual(r.returncode, 2)

    def test_allows_write_preserving_existing_marker(self) -> None:
        m = marker(" type: ignore")
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write("old_line  " + m + "\n")
            path = f.name
        try:
            r = run_hook(
                {"tool_name": "Write", "tool_input": {"file_path": path, "content": "new_line  " + m + "\n"}}
            )
            self.assertEqual(r.returncode, 0)
        finally:
            os.remove(path)

    def test_write_over_a_file_that_is_not_utf8_gets_a_verdict_and_no_error(
        self,
    ) -> None:
        m = marker(" type: ignore")
        old_files = {
            "latin-1 with the marker": b"caf\xe9 = 1  " + m.encode() + b"\n",
            "utf-16": "x = 1\n".encode("utf-16"),
            "binary": b"\xff\xfe\x00\x01",
        }
        for label, old in old_files.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "legacy.py")
                with open(path, "wb") as f:
                    f.write(old)
                plain = run_hook(write_payload(path, "x = 2\n"))
                self.assertEqual((plain.returncode, plain.stderr), (0, ""))
                marked = run_hook(write_payload(path, "x = 2  " + m + "\n"))
                # Only the first file had the marker before: there it is not new.
                expected = 0 if old.startswith(b"caf") else 2
                self.assertEqual(marked.returncode, expected, marked.stderr)
                self.assertNotIn("Traceback", marked.stderr)

    def test_write_to_a_path_that_cannot_be_opened_gets_a_verdict_and_no_error(
        self,
    ) -> None:
        m = marker(" type: ignore")
        with tempfile.TemporaryDirectory() as tmp:
            plain_file = os.path.join(tmp, "plain")
            with open(plain_file, "w") as f:
                f.write("x")
            paths = {
                "a NUL in the path": os.path.join(tmp, "a\x00b.py"),
                "below a regular file": os.path.join(plain_file, "mod.py"),
            }
            for label, path in paths.items():
                with self.subTest(label):
                    marked = run_hook(write_payload(path, "x = 2  " + m + "\n"))
                    self.assertEqual(marked.returncode, 2, marked.stderr)
                    self.assertNotIn("Traceback", marked.stderr)

    def test_allows_empty_stdin(self) -> None:
        # Regression: bare json.loads used to crash (exit 1) on empty input.
        r = run_hook(None)
        self.assertEqual(r.returncode, 0)

    def test_allows_invalid_json(self) -> None:
        # Regression: must fail open, not raise a traceback.
        r = run_hook("not json")
        self.assertEqual(r.returncode, 0)

    def test_allows_missing_tool_name(self) -> None:
        r = run_hook({"tool_input": {"old_string": "a", "new_string": "b"}})
        self.assertEqual(r.returncode, 0)


class TestWorkingDocExemption(unittest.TestCase):
    def _edit_to(self, path: str) -> subprocess.CompletedProcess[str]:
        payload = edit("x = 1", "x = 1  " + marker(" noqa"))
        payload["tool_input"]["file_path"] = path
        return run_hook(payload)

    def test_allows_marker_added_to_markdown_notes(self) -> None:
        for path in ("notes.md", "docs/notes.md"):
            with self.subTest(path=path):
                self.assertEqual(self._edit_to(path).returncode, 0)

    def test_still_blocks_marker_added_to_python_file(self) -> None:
        r = self._edit_to("app.py")
        self.assertEqual(r.returncode, 2)
        self.assertIn("noqa", r.stderr)

    def test_allows_marker_written_to_uppercase_txt_extension(self) -> None:
        path = os.path.join(tempfile.gettempdir(), "aegis_nonexistent_NOTES.TXT")
        if os.path.exists(path):
            os.remove(path)
        content = "x  " + marker(" noqa")
        r = run_hook({"tool_name": "Write", "tool_input": {"file_path": path, "content": content}})
        self.assertEqual(r.returncode, 0)

    def test_allows_marker_multiedit_on_markdown_extension(self) -> None:
        edits = [{"old_string": "x = 1", "new_string": "x = 1  " + marker(" noqa")}]
        r = run_hook(
            {"tool_name": "MultiEdit", "tool_input": {"file_path": "README.markdown", "edits": edits}}
        )
        self.assertEqual(r.returncode, 0)

    def test_blocks_write_without_file_path(self) -> None:
        content = "x  " + marker(" noqa")
        r = run_hook({"tool_name": "Write", "tool_input": {"content": content}})
        self.assertEqual(r.returncode, 2)


class TestThrowawayFiles(unittest.TestCase):
    """No linter reads a session scratchpad or docs/dev/tmp/, so a marker is harmless."""

    def exit_codes(self, path: str) -> set[int]:
        old, new = "x = 1", "x = 1  " + marker(" noqa")
        change = {"old_string": old, "new_string": new}
        inputs = {
            "Edit": change,
            "MultiEdit": {"edits": [change]},
            "Write": {"content": new},
        }
        return {
            block_suppression_markers.run(
                {"tool_name": tool, "tool_input": {"file_path": path, **fields}}
            )[0]
            for tool, fields in inputs.items()
        }

    def test_allows_a_marker_in_a_throwaway_folder(self) -> None:
        for path in (
            "/private/tmp/claude-501/s/1/scratchpad/probe.py",
            "/repo/docs/dev/tmp/probe.py",
            "/repo/docs/dev/tmp/deep/er/probe.ts",
            "docs/dev/tmp/probe.py",
            "/repo/src/../docs/dev/tmp/probe.py",
            "C:\\repo\\docs\\dev\\tmp\\probe.py",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.exit_codes(path), {0})

    def test_blocks_a_marker_in_a_file_that_is_only_near_or_named_like_one(self) -> None:
        for path in (
            "/repo/docs/dev/tmp/../../../src/a.py",
            "/s/scratchpad/../repo/a.py",
            "/repo/docs/dev/tmpfile.py",
            "/repo/my-scratchpad/a.py",
            "/repo/scratchpad.py",
            "/repo/docs/dev/project-management/spikes/a.py",
            "/repo/tmp/a.py",
            "/tmp/clone/src/a.py",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.exit_codes(path), {2})

    def test_gateguard_skips_the_same_folders(self) -> None:
        self.assertLessEqual(
            set(_common.THROWAWAY_DIR_SEGMENTS),
            set(gateguard_fact_force._WORKING_DOC_DIR_SEGMENTS),
        )


def subprocess_result(payload: dict | str | None) -> tuple[int, str, str]:
    if payload is None:
        stdin = ""
    elif isinstance(payload, str):
        stdin = payload
    else:
        stdin = json.dumps(payload)
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=5,
    )
    return r.returncode, r.stdout, r.stderr


def write_payload(file_path: str, content: str) -> dict:
    return {"tool_name": "Write", "tool_input": {"file_path": file_path, "content": content}}


def java(arguments: str) -> str:
    return marker("SuppressWarnings" + arguments, "@")


def in_code(form: str) -> str:
    return f"a = 1  {form}\nb = 2\n"


def verdict(payload: dict) -> tuple[int, list[tuple[str, int]]]:
    """The exit code, and each (label, count) that the block message lists."""
    code, _, err = block_suppression_markers.run(payload)
    if code == 2 and "BLOCKED" not in err:
        raise AssertionError(f"denied without a block message: {err!r}")
    found = re.findall(r"^  \+ (.+) \(x(\d+), in [^)]+\)$", err, re.MULTILINE)
    return code, [(label, int(count)) for label, count in found]


ALLOWED = (0, [])


class VerdictCase(unittest.TestCase):
    """Checks for an edit that changes the marker behind one line of code."""

    def assert_denied(self, label: str, old: str, new: str) -> None:
        with self.subTest(old=old, new=new):
            got = verdict(edit(in_code(old), in_code(new)))
            self.assertEqual(got, (2, [(label, 1)]))

    def assert_passes(self, old: str, new: str) -> None:
        with self.subTest(old=old, new=new):
            self.assertEqual(verdict(edit(in_code(old), in_code(new))), ALLOWED)

    def assert_reads(self, form: str, label: str, codes: set[str]) -> None:
        with self.subTest(form=form):
            got = block_suppression_markers.find_markers(in_code(form))
            self.assertEqual(got, [(label, frozenset(codes))])


class TestRunParity(unittest.TestCase):
    """run(payload) must match the subprocess path byte for byte."""

    def assert_parity(self, payloads: list[dict | str | None]) -> set[int]:
        codes = set()
        for payload in payloads:
            with self.subTest(payload=payload):
                expected = subprocess_result(payload)
                actual = block_suppression_markers.run(payload)
                self.assertEqual(actual, expected)
                codes.add(expected[0])
        return codes

    def test_run_matches_subprocess_for_allowed_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "new_module.py")
            payload = write_payload(path, "x = 1\n")
            self.assertEqual(self.assert_parity([payload]), {0})

    def test_run_matches_subprocess_for_blocked_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "new_module.py")
            payload = write_payload(path, "x = 1  " + marker(" noqa") + "\n")
            self.assertEqual(self.assert_parity([payload]), {2})

    def test_run_blocked_write_reports_reason_on_stderr_and_empty_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "new_module.py")
            code, out, err = block_suppression_markers.run(
                write_payload(path, "x = 1  " + marker(" noqa") + "\n")
            )
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("BLOCKED", err)
        self.assertIn("noqa", err)

    def test_run_allowed_write_returns_empty_stdout_and_stderr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "new_module.py")
            code, out, err = block_suppression_markers.run(write_payload(path, "x = 1\n"))
        self.assertEqual((code, out, err), (0, "", ""))

    def test_run_matches_subprocess_for_empty_and_malformed_payloads(self) -> None:
        payloads = [
            None,
            "",
            "not json",
            {},
            {"tool_input": {}},
            {"tool_name": "Write", "tool_input": {"file_path": ""}},
        ]
        self.assertEqual(self.assert_parity(payloads), {0})


RUST_ALLOW = "Rust " + marker("[allow(...)] / ") + marker("![allow(...)]")
RUST_EXPECT = "Rust " + marker("[expect(...)] / ") + marker("![expect(...)]")
TYPE_IGNORE = "Python " + marker(" type: ignore")
PYRIGHT = "Python " + marker(" pyright: ignore")
MYPY = "Python " + marker(" mypy: ignore / disable")
NOQA = "Python " + marker(" noqa")
FILE_NOQA = "Python " + marker(" ruff/flake8: noqa (file-level)")
RUFF = "Python " + marker(" ruff: ignore / disable")
PYLINT = "Python " + marker(" pylint: disable")
NOSEC = "Python " + marker(" nosec (bandit)")
ESLINT_LINE = "JS/TS " + marker(" eslint-disable", "//")
ESLINT_BLOCK = "JS/TS " + marker(" eslint-disable */", "/*")
BIOME_LINE = "JS/TS " + marker(" biome-ignore", "//")
BIOME_BLOCK = "JS/TS " + marker(" biome-ignore */", "/*")
TS_IGNORE = "TS " + marker(" @ts-ignore", "//")
TS_NOCHECK = "TS " + marker(" @ts-nocheck", "//")
TS_EXPECT_ERROR = "TS " + marker(" @ts-expect-error", "//")
JAVA = "Java " + marker("SuppressWarnings", "@")
KOTLIN = "Kotlin " + marker("Suppress", "@")
GO = "Go " + marker("nolint", "//")
CLANG_TIDY = "C/C++ " + marker(" NOLINT", "//")


class TestFormsOfEachLinter(unittest.TestCase):
    """Each form that a linter accepts is a marker; its near misses are not."""

    def assert_blocked(self, label: str, forms: list[str]) -> None:
        """Each form blocks; a one-line form also blocks indented and after code."""
        for form in forms:
            leads = [""] if "\n" in form else ["", "    ", "\t", "x = 1  ", "foo(); "]
            for lead in leads:
                with self.subTest(form=lead + form):
                    got = verdict(edit("a\nb\n", f"a\n{lead}{form}\nb\n"))
                    self.assertEqual(got, (2, [(label, 1)]))

    def assert_allowed(self, texts: list[str]) -> None:
        for text in texts:
            with self.subTest(text=text):
                got = verdict(edit("a\nb\n", f"a\n{text}\nb\n"))
                self.assertEqual(got, (0, []))

    def test_noqa_blocks_in_each_letter_case(self) -> None:
        self.assert_blocked(
            NOQA,
            [marker(" noqa"), marker("noqa"), marker(" NOQA"), marker(" NoQA: E501")],
        )
        self.assert_blocked(
            FILE_NOQA,
            [
                marker(" ruff: noqa"),
                marker(" ruff: NOQA: E501"),
                marker(" RUFF: NoQA"),
                marker(" flake8: noqa"),
                marker(" flake8: NOQA"),
                marker(" Flake8:noqa"),
            ],
        )
        self.assert_allowed([marker(" no qa"), marker(" ruff: qa"), "NOQA = 1"])

    def test_ruff_ignore_forms_block_only_with_a_code_list(self) -> None:
        self.assert_blocked(
            RUFF,
            [
                marker(" ruff: ignore[E501]"),
                marker(" ruff: file-ignore[F401, E501]"),
                marker(" ruff: disable[E501]"),
                marker("ruff:disable[F401]"),
                marker(" ruff: ignore[B008]"),
                marker(" ruff: file-ignore[PLR2004]"),
                marker(" ruff: disable[D, ANN001]"),
            ],
        )
        self.assert_allowed(
            [
                marker(" ruff: enable[E501]"),
                marker(" ruff: ignore"),
                marker(" ruff: disable the rule"),
                marker(" Ruff: ignore[E501]"),
            ]
        )

    def test_type_checker_markers_block_only_in_lower_case(self) -> None:
        self.assert_blocked(
            TYPE_IGNORE, [marker(" type: ignore"), marker("type:ignore[arg-type]")]
        )
        self.assert_blocked(
            PYRIGHT,
            [marker(" pyright: ignore"), marker(" pyright: ignore[reportAny]")],
        )
        self.assert_allowed(
            [
                marker(" Type: ignore"),
                marker(" TYPE: IGNORE"),
                marker(" type: int"),
                marker(" Pyright: ignore"),
                marker(" pyright: strict"),
            ]
        )

    def test_first_option_of_a_mypy_comment_decides(self) -> None:
        self.assert_blocked(
            MYPY,
            [
                marker(" mypy: ignore"),
                marker(" mypy: ignore-errors"),
                marker(" mypy: ignore-errors = True"),
                marker(' mypy: disable-error-code="misc"'),
                marker(" mypy: disable-error-code=misc, ignore-errors=False"),
            ],
        )
        self.assert_allowed(
            [
                marker(" mypy: ignore-errors=False"),
                marker(" mypy: ignore-errors = false"),
                marker(" mypy: ignore-errors=False, warn-unused-ignores"),
                marker(' mypy: ignore-errors=False, enable-error-code="a, disable, b"'),
                marker(' mypy: ignore-errors=False, always-true="X, ignore"'),
                marker(" mypy: disallow-untyped-defs"),
                marker(" Mypy: ignore-errors"),
                # Accepted loss: only the first option is read.
                marker(" mypy: ignore-errors=False, disable-error-code=misc"),
                marker(" mypy: strict-equality, ignore-errors"),
            ]
        )

    def test_pylint_blocks_disable_and_disable_next(self) -> None:
        self.assert_blocked(
            PYLINT,
            [
                marker(" pylint: disable=unused-import"),
                marker(" pylint: disable-next=invalid-name"),
            ],
        )
        self.assert_allowed(
            [marker(" pylint: enable=unused-import"), marker(" Pylint: disable=all")]
        )

    def test_nosec_blocks_only_in_lower_case(self) -> None:
        self.assert_blocked(NOSEC, [marker(" nosec"), marker("nosec B602")])
        self.assert_allowed([marker(" NoSec"), marker(" NOSEC"), marker(" no sec")])

    def test_eslint_blocks_each_disable_form_behind_both_comment_leads(self) -> None:
        names = ["eslint-disable", "eslint-disable-line", "eslint-disable-next-line"]
        self.assert_blocked(
            ESLINT_LINE, [marker(f" {name} no-console", "//") for name in names]
        )
        self.assert_blocked(
            ESLINT_BLOCK, [marker(f" {name} no-console */", "/*") for name in names]
        )
        self.assert_allowed(
            [
                marker(" eslint-enable no-console", "//"),
                marker(" eslint-enable */", "/*"),
                marker(" eslint-env node */", "/*"),
            ]
        )

    def test_biome_blocks_each_ignore_form_but_not_the_end_of_a_range(self) -> None:
        names = ["biome-ignore", "biome-ignore-all", "biome-ignore-start"]
        self.assert_blocked(
            BIOME_LINE, [marker(f" {name} lint: why", "//") for name in names]
        )
        self.assert_blocked(
            BIOME_BLOCK, [marker(f" {name} lint: why */", "/*") for name in names]
        )
        self.assert_allowed(
            [
                marker(" biome-ignore-end lint: why", "//"),
                marker(" biome-ignore-end lint: why */", "/*"),
            ]
        )

    def test_typescript_line_markers_block_in_each_comment_form(self) -> None:
        for label, name in (
            (TS_IGNORE, "@ts-ignore"),
            (TS_EXPECT_ERROR, "@ts-expect-error"),
        ):
            self.assert_blocked(
                label,
                [
                    marker(f" {name}", "//"),
                    marker(name, "//"),
                    marker(f" {name}", "///"),
                    marker(f" {name} */", "/*"),
                    marker(f" {name} */", "/**"),
                    "{" + marker(f" {name} */", "/*") + "}",
                    f"/*\n\t * {name}\n\t */",
                    f"/*\n * The reason.\n * {name}\n */",
                    f"/*\n   The reason.\n   {name}\n*/",
                    f"/*\nThe reason.\n{name} */",
                ],
            )
            self.assert_allowed(
                [f"see the {name} docs", f'const s = "{name}"', f" * Use {name} here"]
            )

    def test_ts_nocheck_blocks_only_behind_a_line_comment(self) -> None:
        self.assert_blocked(
            TS_NOCHECK,
            [marker(" @ts-nocheck", "//"), marker(" @ts-nocheck", "///")],
        )
        self.assert_allowed(
            [marker(" @ts-nocheck */", "/*"), marker(" @ts-check", "//")]
        )

    def test_rust_blocks_allow_and_expect_attributes(self) -> None:
        self.assert_blocked(
            RUST_ALLOW, [marker("[allow(dead_code)]"), marker("![allow (unused)]")]
        )
        self.assert_blocked(
            RUST_EXPECT, [marker("[expect(dead_code)]"), marker("![expect(unused)]")]
        )
        self.assert_allowed(
            [
                marker("[deny(dead_code)]"),
                marker("[expected(dead_code)]"),
                marker("[allow_internal(x)]"),
                marker('[should_panic(expected = "x")]'),
                "result.expect(message)",
            ]
        )

    def test_java_and_kotlin_annotations_keep_their_own_labels(self) -> None:
        self.assert_blocked(JAVA, [marker('SuppressWarnings("unchecked")', "@")])
        self.assert_blocked(
            KOTLIN,
            [marker('Suppress("UNUSED")', "@"), marker('file:Suppress("UNUSED")', "@")],
        )
        self.assert_allowed([marker('Suppressed("UNUSED")', "@"), 'Suppress("UNUSED")'])

    def test_go_and_clang_tidy_markers_differ_by_letter_case(self) -> None:
        self.assert_blocked(
            GO, [marker("nolint", "//"), marker(" nolint:errcheck", "//")]
        )
        names = ["NOLINT", "NOLINTNEXTLINE(cert-err58-cpp)", "NOLINTBEGIN(cert-*)"]
        self.assert_blocked(CLANG_TIDY, [marker(f" {name}", "//") for name in names])
        self.assert_blocked(CLANG_TIDY, [marker(f" {name} */", "/*") for name in names])
        self.assert_allowed(
            [
                marker(" NOLINTEND(cert-*)", "//"),
                marker(" NOLINTEND */", "/*"),
                marker(" Nolint", "//"),
            ]
        )

    def test_reports_each_added_marker_with_its_count_in_pattern_order(self) -> None:
        text = "\n".join(
            [
                marker('Suppress("UNUSED")', "@"),
                marker(" @ts-ignore", "//"),
                marker(" NOQA"),
                marker(" noqa: E501"),
                marker("[expect(dead_code)]"),
                " * @ts-ignore",
            ]
        )
        self.assertEqual(
            verdict(edit("", text)),
            (2, [(RUST_EXPECT, 1), (NOQA, 2), (TS_IGNORE, 2), (KOTLIN, 1)]),
        )
        self.assertEqual(verdict(edit(text, "")), (0, []))

    def test_multiedit_blocks_a_marker_in_any_of_its_edits(self) -> None:
        clean = {"old_string": "x = 1", "new_string": "x = 2"}
        marked = {"old_string": "y = 1", "new_string": "y = 1  " + marker(" noqa")}
        for edits in ([clean, marked], [marked, clean]):
            with self.subTest(edits=edits):
                tool_input = {"file_path": "app.py", "edits": edits}
                got = verdict({"tool_name": "MultiEdit", "tool_input": tool_input})
                self.assertEqual(got, (2, [(NOQA, 1)]))

    def test_write_counts_only_the_markers_that_the_file_did_not_have(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "module.py"
            old = "x = 1  " + marker(" NOQA") + "\n"
            path.write_text(old, encoding="utf-8")
            kept = verdict(write_payload(str(path), "import os\n" + old))
            added = verdict(write_payload(str(path), old + old))
        self.assertEqual(kept, (0, []))
        self.assertEqual(added, (2, [(NOQA, 1)]))


if __name__ == "__main__":
    unittest.main()
