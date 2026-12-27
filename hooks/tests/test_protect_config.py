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


class TestVersionPinException(unittest.TestCase):
    """A ruff config passes only while it and the call hold nothing but the version pin."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ruff.toml"

    def run_tool(self, tool: str, **tool_input: object) -> tuple[int, str, str]:
        return protect_config.run(
            {"tool_name": tool, "tool_input": {"file_path": str(self.path), **tool_input}}
        )

    def test_allows_a_new_dot_ruff_toml_that_only_pins_the_version(self) -> None:
        path = str(self.path.with_name(".ruff.toml"))
        self.assertEqual(protect_config.run(write_payload(path, VERSION_PIN)), (0, "", ""))

    def test_denies_a_pin_that_comes_with_any_other_setting(self) -> None:
        for setting in (
            "line-length = 500",
            'exclude = ["src"]',
            '    ignore = ["UP017"]',
            'extend = "../base.toml"',
            "preview = true",
        ):
            with self.subTest(setting=setting):
                code, _, err = self.run_tool("Write", content=f"{VERSION_PIN}{setting}\n")
                self.assertEqual(code, 2)
                self.assertIn("BLOCKED", err)

    def test_denies_an_edit_that_adds_a_rule_to_a_pin_only_file(self) -> None:
        self.path.write_text(VERSION_PIN)
        pin = VERSION_PIN.strip()
        new_pin = {"old_string": pin, "new_string": 'target-version = "py311"'}
        new_rule = {"old_string": pin, "new_string": '[lint]\nignore = ["UP017"]\n'}
        for tool, tool_input, code in (
            ("Edit", new_pin, 0),
            ("Edit", new_rule, 2),
            ("MultiEdit", {"edits": [new_pin, new_pin]}, 0),
            ("MultiEdit", {"edits": [new_rule]}, 2),
            ("MultiEdit", {"edits": [new_pin, new_rule]}, 2),
        ):
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(self.run_tool(tool, **tool_input)[0], code)

    def test_denies_a_pin_over_a_file_that_may_not_be_read(self) -> None:
        self.path.write_text('[lint]\nselect = ["ALL"]\n')
        with mock.patch("builtins.open", side_effect=PermissionError("denied")):
            code, _, err = self.run_tool("Write", content=VERSION_PIN)
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", err)

    def test_denies_a_pin_over_a_file_that_is_not_utf_8(self) -> None:
        self.path.write_bytes(b"\xff")
        code, _, err = self.run_tool("Write", content=VERSION_PIN)
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", err)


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
        # APFS opens the same file for U+017F (long s) as for "s", and for a ligature as for its letters.
        for given, name in (
            ("/repo/.eslintrc.j\u017f", ".eslintrc.js"),
            ("/repo/.\ufb02ake8", ".flake8"),
            ("/repo/eslint.con\ufb01g.js", "eslint.config.js"),
        ):
            with self.subTest(name=name):
                self.assertEqual(protect_config.protected_name(given), name)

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

    def test_version_pin_does_not_pass_through_a_ruff_name_that_is_a_link(self) -> None:
        target = self.root / "biome.json"
        link = self.make_link("ruff.toml", target)
        with self.subTest(target="missing"):
            self.assertEqual(protect_config.run(write_payload(link, VERSION_PIN))[0], 2)
        target.write_text("")
        with self.subTest(target="empty"):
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
    "eslint": """
        .eslintrc .eslintrc.js .eslintrc.cjs .eslintrc.json .eslintrc.yml .eslintrc.yaml
        eslint.config.js eslint.config.mjs eslint.config.cjs
        eslint.config.ts eslint.config.mts eslint.config.cts
    """,
    "ruff": ".ruff.toml ruff.toml",
    "clippy": "clippy.toml .clippy.toml",
    "swiftlint": ".swiftlint.yml .swiftlint.yaml",
    "stylelint": """
        .stylelintrc .stylelintrc.json .stylelintrc.yml
        .stylelintrc.js .stylelintrc.mjs .stylelintrc.cjs .stylelintrc.yaml
        stylelint.config.js stylelint.config.mjs stylelint.config.cjs stylelint.config.ts
    """,
    "prettier": """
        .prettierrc .prettierrc.js .prettierrc.cjs .prettierrc.json .prettierrc.yml .prettierrc.yaml
        prettier.config.js prettier.config.cjs prettier.config.mjs
        .prettierrc.json5 .prettierrc.ts .prettierrc.mjs .prettierrc.mts .prettierrc.cts .prettierrc.toml
        prettier.config.ts prettier.config.mts prettier.config.cts
    """,
    "markdownlint": """
        .markdownlint.json .markdownlint.yaml .markdownlintrc
        .markdownlint.jsonc .markdownlint.yml .markdownlint.cjs .markdownlint.mjs
        .markdownlint-cli2.jsonc .markdownlint-cli2.yaml .markdownlint-cli2.cjs .markdownlint-cli2.mjs
    """,
    "biome": "biome.json biome.jsonc .biome.json .biome.jsonc",
    "shellcheck": ".shellcheckrc shellcheckrc",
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


RUFF_SECTION_TEXT = '[tool.ruff]\nselect = ["ALL"]\n'
POLICY = "Policy: aegis/rules/coding-style.md (Linter Configs section)."


class TestRecoveryStep(unittest.TestCase):
    """The first line of a denial names a step that the agent can take."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def deny_lines(self, payload: dict) -> list[str]:
        code, out, err = protect_config.run(payload)
        self.assertEqual((code, out), (2, ""))
        return err.splitlines()

    def test_an_existing_config_stays_and_the_source_code_is_fixed(self) -> None:
        for name in ("mypy.ini", "ruff.toml"):
            path = self.root / name
            path.write_text("x = 1\n")
            for payload in (edit_payload(str(path)), write_payload(str(path), VERSION_PIN)):
                with self.subTest(name=name, tool=payload["tool_name"]):
                    self.assertEqual(
                        self.deny_lines(payload),
                        [
                            f"Fix the source code and leave {name} as it is.",
                            f"BLOCKED: editing {name} is not allowed. "
                            "Fix the source code instead of weakening linter/formatter config.",
                            POLICY,
                        ],
                    )

    def test_a_new_config_is_left_to_the_user(self) -> None:
        (self.root / "link.ini").symlink_to("mypy.ini")
        for name in ("mypy.ini", ".golangci.yml", "new/ruff.toml", "link.ini"):
            path, given = str(self.root / name), os.path.basename(name)
            for payload in (edit_payload(path), write_payload(path, "strict = true\n")):
                with self.subTest(name=name, tool=payload["tool_name"]):
                    self.assertEqual(
                        self.deny_lines(payload),
                        [
                            f"Continue without {given}. If the project needs it, ask the user to add it.",
                            f"BLOCKED: creating {given} is not allowed. "
                            "Only the user adds a linter/formatter config.",
                            POLICY,
                        ],
                    )

    def test_a_version_pin_goes_into_the_ruff_section_that_is_there(self) -> None:
        (self.root / "pyproject.toml").write_text(RUFF_SECTION_TEXT)
        path = str(self.root / "ruff.toml")
        lines = self.deny_lines(write_payload(path, VERSION_PIN))
        self.assertEqual(
            lines[0], "Set target-version in the [tool.ruff] section of pyproject.toml instead."
        )
        self.assertTrue(lines[1].startswith("BLOCKED: creating ruff.toml is not allowed."))
        self.assertEqual(lines[-1], POLICY)
        # Any other setting is no version pin.
        lines = self.deny_lines(write_payload(path, "line-length = 500\n"))
        self.assertTrue(lines[0].startswith("Continue without ruff.toml."))


class TestRuffSectionOfAProject(unittest.TestCase):
    """A new ruff file must not replace the ruff section of a project file above it."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def make_project(self, content: str | bytes, directory: str = ".") -> Path:
        path = self.root / directory / "pyproject.toml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def assert_denied(self, name: str, content: str = VERSION_PIN) -> None:
        path = str(self.root / name)
        self.assertIs(protect_config.has_ruff_section(path), True)
        code, out, err = protect_config.run(write_payload(path, content))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("BLOCKED", err)
        self.assertIn(os.path.basename(name), err)

    def assert_allowed(self, name: str) -> None:
        path = str(self.root / name)
        self.assertIs(protect_config.has_ruff_section(path), False)
        self.assertEqual(protect_config.run(write_payload(path, VERSION_PIN)), (0, "", ""))

    def test_denies_a_new_ruff_file_beside_a_project_with_a_ruff_section(self) -> None:
        for project in (
            RUFF_SECTION_TEXT,
            '[tool.ruff.lint]\nselect = ["ALL"]\n',
            '[project]\nname = "x"\n\n[tool.black]\n\n[tool.ruff.lint]\n\n[tool.mypy]\n',
            "  \t[tool.ruff]\n",
            "[project]\r\n[tool.ruff]\r\n",
            "[project]\n[tool.ruff]",
            "[tool.ruff] # strict\n",
            "[tool.ruff.format]\n",
            "[tool.ruff.lint.isort]\n",
        ):
            self.make_project(project)
            for name in ("ruff.toml", ".ruff.toml", "Ruff.TOML"):
                for content in (VERSION_PIN, ""):
                    with self.subTest(project=project, name=name, content=content):
                        self.assert_denied(name, content)

    def test_denies_a_new_ruff_file_below_a_project_with_a_ruff_section(self) -> None:
        (self.root / "src").mkdir()
        for project in (RUFF_SECTION_TEXT, "[tool.ruff.lint]\n"):
            self.make_project(project)
            for name in ("src/ruff.toml", "src/new/deep/.ruff.toml", "src/a/b/c/d/e/f/g/ruff.toml"):
                with self.subTest(project=project, name=name):
                    self.assert_denied(name)

    def test_denies_a_new_ruff_file_that_an_edit_tool_creates(self) -> None:
        path = str(self.root / "ruff.toml")
        creation = {"old_string": "", "new_string": VERSION_PIN}
        payloads = (
            {"tool_name": "Edit", "tool_input": {"file_path": path, **creation}},
            {"tool_name": "MultiEdit", "tool_input": {"file_path": path, "edits": [creation]}},
        )
        for project, code in (("[project]\n", 0), (RUFF_SECTION_TEXT, 2)):
            self.make_project(project)
            for payload in payloads:
                with self.subTest(tool=payload["tool_name"], project=project):
                    self.assertEqual(protect_config.run(payload)[0], code)

    def test_finds_a_ruff_section_far_down_the_project_file(self) -> None:
        self.make_project("# filler\n" * 20_000 + "[tool.ruff]\n")
        self.assert_denied("ruff.toml")

    def test_finds_a_ruff_section_after_a_byte_order_mark(self) -> None:
        self.make_project(b"\xef\xbb\xbf[tool.ruff]\n")
        self.assert_denied("ruff.toml")

    def test_looks_past_a_nearer_project_without_a_ruff_section(self) -> None:
        self.make_project(RUFF_SECTION_TEXT)
        self.make_project("[project]\n", "packages/one")
        self.assert_denied("packages/one/ruff.toml")

    def test_allows_a_new_ruff_file_when_the_project_has_no_ruff_section(self) -> None:
        for project in (
            "",
            "[tool.ruffian]\n",
            "[tool.ruff-extra]\n",
            "[tool.ruf]\n",
            "[tool.black]\n",
            "[toolXruff]\n",
            "# [tool.ruff]\n",
            'name = "[tool.ruff]"\n',
        ):
            self.make_project(project)
            for name in ("ruff.toml", "src/.ruff.toml"):
                with self.subTest(project=project, name=name):
                    self.assert_allowed(name)

    def test_allows_a_new_ruff_file_when_no_project_file_is_above_it(self) -> None:
        self.assert_allowed("ruff.toml")
        self.make_project(RUFF_SECTION_TEXT, "app")
        (self.root / "app" / "pyproject.toml.bak").write_text(RUFF_SECTION_TEXT)
        for name in ("ruff.toml", "application/ruff.toml", "lib/.ruff.toml"):
            with self.subTest(name=name):
                self.assert_allowed(name)

    def test_existing_ruff_file_keeps_the_version_pin_rule(self) -> None:
        self.make_project(RUFF_SECTION_TEXT)
        for name in ("ruff.toml", "src/.ruff.toml"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(VERSION_PIN)
            with self.subTest(name=name):
                pin = write_payload(str(path), 'target-version = "py311"\n')
                self.assertEqual(protect_config.run(pin), (0, "", ""))
                rules = write_payload(str(path), VERSION_PIN + "line-length = 500\n")
                self.assertEqual(protect_config.run(rules)[0], 2)

    def test_skips_a_project_file_that_is_not_utf_8(self) -> None:
        section = RUFF_SECTION_TEXT.encode()
        for label, project in (
            ("bad byte first", b"# \xff\n" + section),
            ("bad byte far after the section", section + b"# filler\n" * 20_000 + b"# \xff\n"),
        ):
            with self.subTest(project=label):
                self.make_project(project, "app")
                self.assert_allowed("app/ruff.toml")
        self.make_project(RUFF_SECTION_TEXT)
        self.assert_denied("app/ruff.toml")

    def test_skips_a_project_file_that_may_not_be_read(self) -> None:
        locked = self.make_project(RUFF_SECTION_TEXT, "app").resolve()
        real_open = open

        def deny_locked(file: object, *args: object, **kwargs: object) -> object:
            if isinstance(file, (str, os.PathLike)) and Path(file).resolve() == locked:
                raise PermissionError("denied")
            return real_open(file, *args, **kwargs)

        with mock.patch("builtins.open", side_effect=deny_locked):
            self.assert_allowed("app/ruff.toml")
            self.make_project(RUFF_SECTION_TEXT)
            self.assert_denied("app/ruff.toml")

    def test_skips_a_directory_with_the_name_of_a_project_file(self) -> None:
        (self.root / "app" / "pyproject.toml").mkdir(parents=True)
        self.assert_allowed("app/ruff.toml")
        self.make_project(RUFF_SECTION_TEXT)
        self.assert_denied("app/ruff.toml")

    def test_long_line_neither_hides_nor_fakes_a_section(self) -> None:
        for length in (4095, 4096, 4097, 8192):
            filler = "#" + "x" * (length - 1)
            with self.subTest(length=length, section="inside the line"):
                self.make_project(f"{filler}[tool.ruff]\n")
                self.assert_allowed("ruff.toml")
            with self.subTest(length=length, section="on the next line"):
                self.make_project(f"{filler}\n[tool.ruff]\n")
                self.assert_denied("ruff.toml")

    def test_denies_a_ruff_file_that_is_a_link(self) -> None:
        target = self.root / "shared.toml"
        target.write_text(VERSION_PIN)
        for name in ("ruff.toml", ".ruff.toml"):
            with self.subTest(name=name):
                link = self.root / name
                link.symlink_to(target)
                code, _, err = protect_config.run(write_payload(str(link), VERSION_PIN))
                self.assertEqual(code, 2)
                self.assertIn(name, err)

    def test_searches_above_the_real_directory_of_a_linked_directory(self) -> None:
        self.make_project(RUFF_SECTION_TEXT, "app")
        (self.root / "app" / "src").mkdir()
        (self.root / "shortcut").symlink_to(self.root / "app" / "src")
        self.assert_denied("shortcut/ruff.toml")

    def test_searches_from_the_working_directory_for_a_relative_path(self) -> None:
        self.make_project(RUFF_SECTION_TEXT, "app")
        (self.root / "other").mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        for directory, code in (("app", 2), ("other", 0)):
            with self.subTest(directory=directory):
                os.chdir(self.root / directory)
                self.assertIs(protect_config.has_ruff_section("ruff.toml"), code == 2)
                self.assertEqual(protect_config.run(write_payload("ruff.toml", VERSION_PIN))[0], code)

    def test_path_with_a_nul_has_no_ruff_section(self) -> None:
        self.assertIs(protect_config.has_ruff_section("/repo\0/ruff.toml"), False)

    def test_hook_process_denies_a_new_ruff_file_below_a_ruff_section(self) -> None:
        self.make_project(RUFF_SECTION_TEXT)
        r = run_hook(write_payload(str(self.root / "src" / "ruff.toml"), VERSION_PIN))
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED", r.stderr)
        self.assertIn("ruff.toml", r.stderr)


if __name__ == "__main__":
    unittest.main()
