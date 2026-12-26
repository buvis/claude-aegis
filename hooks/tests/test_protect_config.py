"""Tests for hooks/protect_config.py."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


VERSION_PIN = 'target-version = "py310"\n'


def write_payload(file_path: str, content: str) -> dict:
    return {"tool_name": "Write", "tool_input": {"file_path": file_path, "content": content}}


class TestOtherSpellingsOfAName(unittest.TestCase):
    """Another letter case or a link must not get past the check."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def make_file(self, name: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n")
        return path

    def make_link(self, name: str, target: Path | str) -> str:
        link = self.root / name
        link.symlink_to(target)
        return str(link)

    def assert_denied_as(self, file_path: str) -> None:
        code, out, err = protect_config.run(edit_payload(file_path))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("BLOCKED", err)
        self.assertIn(os.path.basename(file_path), err)

    def test_denies_another_letter_case_and_names_the_file_as_given(self) -> None:
        for given, name in (
            ("/repo/.ESLintRC.js", ".eslintrc.js"),
            ("/repo/sub/Biome.JSON", "biome.json"),
            ("/repo/.PRETTIERRC", ".prettierrc"),
        ):
            with self.subTest(given=given):
                self.assertEqual(protect_config.protected_name(given), name)
                self.assert_denied_as(given)

    def test_folds_letters_that_lower_leaves_alone(self) -> None:
        # U+017F (long s) opens the same file as "s" on APFS.
        self.assertEqual(protect_config.protected_name("/repo/.eslintrc.j\u017f"), ".eslintrc.js")

    def test_allows_another_letter_case_of_a_near_miss(self) -> None:
        for given in ("/repo/ESLintRC-Helper.js", "/repo/Biome.JSON.bak", "/repo/.ESLintRC.js/Notes.md", ""):
            with self.subTest(given=given):
                self.assertIsNone(protect_config.protected_name(given))
                self.assertEqual(protect_config.run(edit_payload(given)), (0, "", ""))

    def test_denies_a_link_to_a_protected_file_and_names_the_link(self) -> None:
        for link_name, target_name in (("settings.js", ".eslintrc.js"), ("data.txt", "conf/Biome.json")):
            with self.subTest(target=target_name):
                link = self.make_link(link_name, self.make_file(target_name))
                self.assertEqual(protect_config.protected_name(link), os.path.basename(target_name).lower())
                self.assert_denied_as(link)

    def test_denies_a_chain_of_links_that_ends_at_a_protected_file(self) -> None:
        inner = self.make_link("inner.js", self.make_file(".eslintrc.js"))
        outer = self.make_link("outer.js", inner)
        self.assert_denied_as(outer)

    def test_denies_a_link_to_a_protected_file_that_does_not_exist_yet(self) -> None:
        self.assert_denied_as(self.make_link("settings.json", self.root / "biome.json"))

    def test_resolves_a_relative_path_from_the_working_directory(self) -> None:
        self.make_file(".eslintrc.js")
        self.make_link("settings.js", ".eslintrc.js")
        self.assertIsNone(protect_config.protected_name("settings.js"))
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        self.assertEqual(protect_config.protected_name("settings.js"), ".eslintrc.js")

    def test_denies_a_protected_name_that_is_a_link_to_another_file(self) -> None:
        target = self.make_file("shared.json")
        for name in (".prettierrc", "biome.json"):
            with self.subTest(name=name):
                link = self.make_link(name, target)
                self.assertEqual(protect_config.protected_name(link), name)
                self.assert_denied_as(link)

    def test_allows_a_link_between_unprotected_names(self) -> None:
        link = self.make_link("settings.js", self.make_file("eslintrc-helper.js"))
        self.assertIsNone(protect_config.protected_name(link))
        self.assertEqual(protect_config.run(edit_payload(link)), (0, "", ""))

    def test_hook_process_denies_a_link_to_a_protected_file(self) -> None:
        link = self.make_link("settings.js", self.make_file(".eslintrc.js"))
        r = run_hook(edit_payload(link))
        self.assertEqual(r.returncode, 2)
        self.assertIn("settings.js", r.stderr)

    def test_version_pin_passes_in_another_letter_case_but_a_rule_change_does_not(self) -> None:
        path = str(self.root / "Ruff.TOML")
        rules = VERSION_PIN + '[lint]\nignore = ["UP017"]\n'
        self.assertEqual(protect_config.run(write_payload(path, VERSION_PIN)), (0, "", ""))
        self.assertEqual(protect_config.run(write_payload(path, rules))[0], 2)

    def test_version_pin_does_not_pass_through_a_link_with_another_name(self) -> None:
        link = self.make_link("notes.toml", self.root / "ruff.toml")
        self.assertEqual(protect_config.run(write_payload(link, VERSION_PIN))[0], 2)

    def test_path_with_a_nul_is_judged_by_its_given_name(self) -> None:
        self.assertEqual(protect_config.protected_name("/repo\0/.eslintrc.js"), ".eslintrc.js")
        self.assertIsNone(protect_config.protected_name("/repo\0/foo.py"))
        self.assertEqual(protect_config.run(edit_payload("/repo\0/foo.py")), (0, "", ""))

    def test_version_pin_at_a_path_with_a_nul_is_denied(self) -> None:
        code, _, err = protect_config.run(write_payload("/repo\0/ruff.toml", VERSION_PIN))
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", err)

    def test_path_that_the_filesystem_cannot_resolve_is_judged_by_its_given_name(self) -> None:
        with mock.patch("os.path.realpath", side_effect=OSError("unreadable")):
            self.assertEqual(protect_config.protected_name("/repo/Biome.json"), "biome.json")
            self.assertIsNone(protect_config.protected_name("/repo/foo.py"))


NAMES_OF_EACH_TOOL = {
    "stylelint": """
        .stylelintrc.js .stylelintrc.mjs .stylelintrc.cjs .stylelintrc.yaml
        stylelint.config.js stylelint.config.mjs stylelint.config.cjs stylelint.config.ts
    """,
    "prettier": """
        .prettierrc.json5 .prettierrc.ts .prettierrc.mjs .prettierrc.mts .prettierrc.cts .prettierrc.toml
        prettier.config.ts prettier.config.mts prettier.config.cts
    """,
    "markdownlint": """
        .markdownlint.jsonc .markdownlint.yml .markdownlint.cjs .markdownlint.mjs
        .markdownlint-cli2.jsonc .markdownlint-cli2.yaml .markdownlint-cli2.cjs .markdownlint-cli2.mjs
    """,
    "biome": ".biome.json .biome.jsonc",
    "shellcheck": "shellcheckrc",
    "flake8": ".flake8",
    "mypy": "mypy.ini .mypy.ini",
    "golangci-lint": ".golangci.yml .golangci.yaml .golangci.toml .golangci.json",
    "pylint": "pylintrc .pylintrc pylintrc.toml .pylintrc.toml",
    "pyright": "pyrightconfig.json",
    "oxlint": ".oxlintrc.json .oxlintrc.jsonc oxlint.config.ts oxlint.config.mts",
}


class TestNamesOfEachTool(unittest.TestCase):
    """Each config name that a tool reads is protected; its neighbours are not."""

    def test_denies_each_config_name_that_a_tool_reads(self) -> None:
        for tool, names in NAMES_OF_EACH_TOOL.items():
            for name in names.split():
                with self.subTest(tool=tool, name=name):
                    self.assertEqual(protect_config.protected_name(f"/repo/{name}"), name)
                    code, _, err = protect_config.run(edit_payload(f"/repo/sub/{name}"))
                    self.assertEqual(code, 2)
                    self.assertIn(name, err)

    def test_allows_names_that_no_tool_reads_as_its_linter_config(self) -> None:
        for name in (
            ".eslintrc.mjs",
            "pyproject.toml",
            "PyProject.toml",
            "shellcheckrc.md",
            "my-mypy.ini",
            ".flake8.bak",
            "golangci.go",
            "pylintrc.py",
            "oxlint.config.ts.snap",
        ):
            with self.subTest(name=name):
                self.assertIsNone(protect_config.protected_name(f"/repo/{name}"))
                self.assertEqual(protect_config.run(edit_payload(f"/repo/{name}")), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
