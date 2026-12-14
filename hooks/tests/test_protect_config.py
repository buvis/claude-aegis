"""Tests for hooks/protect_config.py."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "protect_config.py"
sys.path.insert(0, str(HOOK.parent))

import protect_config


def run_hook(
    payload: dict | None, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    stdin_text = json.dumps(payload) if payload is not None else ""
    run_env = None
    if env is not None:
        run_env = {**os.environ, **env}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=5,
        env=run_env,
    )


class TestProtectConfig(unittest.TestCase):
    def test_blocks_eslintrc_js(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/.eslintrc.js"}})
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED", r.stderr)
        self.assertIn(".eslintrc.js", r.stderr)

    def test_blocks_prettierrc(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/.prettierrc"}})
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED", r.stderr)

    def test_blocks_biome_json(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/biome.json"}})
        self.assertEqual(r.returncode, 2)

    def test_blocks_clippy_toml(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/clippy.toml"}})
        self.assertEqual(r.returncode, 2)

    def test_blocks_dot_clippy_toml(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/sub/.clippy.toml"}})
        self.assertEqual(r.returncode, 2)

    def test_blocks_swiftlint_yaml(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/.swiftlint.yaml"}})
        self.assertEqual(r.returncode, 2)

    def test_blocks_eslint_config_ts(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/eslint.config.ts"}})
        self.assertEqual(r.returncode, 2)

    def test_allows_new_ruff_config_that_only_pins_the_python_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            content = '# CI runs 3.10\ntarget-version = "py310"\n'
            path = str(Path(tmp) / "ruff.toml")
            r = run_hook({"tool_input": {"file_path": path, "content": content}})
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_blocks_ruff_config_that_ignores_a_rule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            content = 'target-version = "py310"\n[lint]\nignore = ["UP017"]\n'
            path = str(Path(tmp) / "ruff.toml")
            r = run_hook({"tool_input": {"file_path": path, "content": content}})
        self.assertEqual(r.returncode, 2)

    def test_blocks_pin_that_overwrites_existing_ruff_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ruff.toml"
            path.write_text('[lint]\nselect = ["ALL"]\n')
            content = 'target-version = "py310"\n'
            r = run_hook({"tool_input": {"file_path": str(path), "content": content}})
        self.assertEqual(r.returncode, 2)

    def test_blocks_ruff_config_without_content(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/ruff.toml"}})
        self.assertEqual(r.returncode, 2)

    def test_allows_unrelated_python_file(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/src/foo.py"}})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")

    def test_allows_eslintrc_substring_but_not_exact(self) -> None:
        r = run_hook({"tool_input": {"file_path": "/repo/eslintrc-helper.js"}})
        self.assertEqual(r.returncode, 0)

    def test_allows_when_file_path_missing(self) -> None:
        r = run_hook({"tool_input": {}})
        self.assertEqual(r.returncode, 0)

    def test_allows_when_tool_input_missing(self) -> None:
        r = run_hook({})
        self.assertEqual(r.returncode, 0)

    def test_allows_on_empty_stdin(self) -> None:
        r = run_hook(None)
        self.assertEqual(r.returncode, 0)

    def test_allows_on_invalid_json(self) -> None:
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input="not json",
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(r.returncode, 0)

    def test_dry_run_previews_block_without_blocking(self) -> None:
        r = run_hook(
            {"tool_input": {"file_path": "/repo/.eslintrc.js"}},
            env={"BUVIS_HOOK_DRY_RUN": "1"},
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn("[DryRun] protect_config would block:", r.stderr)
        self.assertIn("tool=", r.stderr)
        self.assertIn("target=/repo/.eslintrc.js", r.stderr)

    def test_allows_eslintrc_js_when_disabled_via_env_var(self) -> None:
        env = dict(os.environ, BUVIS_DISABLED_HOOKS="protect_config")
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps({"tool_input": {"file_path": "/repo/.eslintrc.js"}}),
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[HookDisabled] protect_config is disabled via BUVIS_DISABLED_HOOKS",
            r.stderr,
        )


def subprocess_result(payload: dict) -> tuple[int, str, str]:
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=5,
    )
    return r.returncode, r.stdout, r.stderr


def edit_payload(file_path: str) -> dict:
    return {"tool_name": "Edit", "tool_input": {"file_path": file_path}}


ALLOW_PAYLOADS = [
    edit_payload("/repo/src/foo.py"),
    edit_payload("/repo/eslintrc-helper.js"),
]
BLOCK_PAYLOADS = [
    edit_payload("/repo/.eslintrc.js"),
    {
        "tool_name": "MultiEdit",
        "tool_input": {
            "file_path": "/repo/sub/biome.json",
            "edits": [
                {"old_string": "a", "new_string": "b"},
                {"old_string": "c", "new_string": "d"},
            ],
        },
    },
]
EDGE_PAYLOADS = [
    {},
    {"tool_input": {}},
    {"tool_name": "Edit", "tool_input": {"file_path": ""}},
]


class TestRunParity(unittest.TestCase):
    """run(payload) must match the subprocess path byte for byte."""

    def assert_parity(self, payloads: list[dict]) -> set[int]:
        codes = set()
        for payload in payloads:
            with self.subTest(payload=payload):
                expected = subprocess_result(payload)
                actual = protect_config.run(payload)
                self.assertEqual(actual, expected)
                codes.add(expected[0])
        return codes

    def test_run_matches_subprocess_for_allowed_payloads(self) -> None:
        codes = self.assert_parity(ALLOW_PAYLOADS)
        self.assertEqual(codes, {0})

    def test_run_matches_subprocess_for_blocked_payloads(self) -> None:
        codes = self.assert_parity(BLOCK_PAYLOADS)
        self.assertEqual(codes, {2})

    def test_run_matches_subprocess_for_empty_and_missing_file_path(self) -> None:
        codes = self.assert_parity(EDGE_PAYLOADS)
        self.assertEqual(codes, {0})

    def test_run_matches_subprocess_for_version_pin_on_new_ruff_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            content = 'target-version = "py311"\n'
            path = str(Path(tmp) / "ruff.toml")
            payload = {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}}
            self.assertEqual(self.assert_parity([payload]), {0})

    def test_run_matches_subprocess_for_rule_ignore_on_existing_ruff_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ruff.toml"
            path.write_text('[lint]\nselect = ["ALL"]\n')
            content = 'target-version = "py311"\n'
            payload = {"tool_name": "Write", "tool_input": {"file_path": str(path), "content": content}}
            self.assertEqual(self.assert_parity([payload]), {2})

    def test_run_denies_protected_file_with_exit_2_and_reason_on_stderr(self) -> None:
        code, out, err = protect_config.run(edit_payload("/repo/.eslintrc.js"))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("BLOCKED", err)
        self.assertIn(".eslintrc.js", err)

    def test_run_allows_near_miss_name_with_empty_stdout_and_stderr(self) -> None:
        code, out, err = protect_config.run(edit_payload("/repo/eslintrc-helper.js"))
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertEqual(err, "")

    def test_run_denies_protected_name_and_allows_unprotected_name_in_same_test(self) -> None:
        self.assertEqual(protect_config.run(edit_payload("/repo/biome.json"))[0], 2)
        self.assertEqual(protect_config.run(edit_payload("/repo/biome.jsonc.bak"))[0], 0)


if __name__ == "__main__":
    unittest.main()
