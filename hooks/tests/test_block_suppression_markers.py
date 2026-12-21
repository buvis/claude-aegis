"""Tests for hooks/block_suppression_markers.py.

Marker strings are assembled at runtime via ``marker()`` so this source file
never contains a literal suppression marker - that keeps the file writable even
while an older build of the very hook under test is installed and watching
edits. The hook is still exercised with the real, assembled marker through the
subprocess call.
"""

import json
import os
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
    payload: dict | str | None, env: dict[str, str] | None = None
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
        timeout=5,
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


if __name__ == "__main__":
    unittest.main()
