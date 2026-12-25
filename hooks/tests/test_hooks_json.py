import ast
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import dispatch

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
HOOKS_JSON = REPO_ROOT / "hooks" / "hooks.json"
HOOKS_DIR = REPO_ROOT / "hooks"
# Shared libraries, not hooks: nothing registers them, they are imported.
# dispatch.py is the dispatcher itself, not one of its routed checks.
# tests/ is excluded by directory, not by name.
EXCLUDED_SCRIPTS = {
    "_common.py",
    "shell_parse.py",
    "shell_records.py",
    "shell_scan.py",
    "dispatch.py",
}


def _load_hooks_json() -> dict:
    return json.loads(HOOKS_JSON.read_text())


def _registered_commands(data: dict) -> list[dict]:
    """Flatten every {type, command, timeout} dict across every matcher
    block of every event in data["hooks"]."""
    commands = []
    for event_blocks in data["hooks"].values():
        for matcher_block in event_blocks:
            commands.extend(matcher_block["hooks"])
    return commands


def _annotations(tree: ast.AST):
    """Yield every parameter, return and variable annotation in the tree."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.arg, ast.AnnAssign)) and node.annotation is not None:
            yield node.annotation
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            yield node.returns


# A TestCase, not module-level functions: the release gate runs
# `unittest discover`, which collects only TestCase methods.
class TestHooksJson(unittest.TestCase):
    def test_top_level_hooks_key_present(self):
        data = _load_hooks_json()
        assert "hooks" in data
        assert "PreToolUse" in data["hooks"]

    def test_every_registered_script_exists(self):
        data = _load_hooks_json()
        for entry in _registered_commands(data):
            command = entry["command"]
            assert "${CLAUDE_PLUGIN_ROOT}/" in command, (
                f"command missing ${{CLAUDE_PLUGIN_ROOT}}/ placeholder: {command!r}"
            )
            relative_path = command.partition("${CLAUDE_PLUGIN_ROOT}/")[2]
            resolved = (REPO_ROOT / relative_path).resolve()
            assert resolved.is_relative_to(HOOKS_DIR), (
                f"command script resolves outside hooks/: {command!r}"
            )
            assert resolved.is_file(), f"dangling command script: {command!r}"

    def test_pretooluse_registers_the_dispatcher_exactly_three_times(self):
        # A PreToolUse script bypassing the dispatcher, or the dispatcher
        # moved off PreToolUse, must fail here rather than slip through the
        # looser "registered under some event" check below.
        data = _load_hooks_json()
        pretooluse_commands = [
            entry["command"]
            for block in data["hooks"]["PreToolUse"]
            for entry in block["hooks"]
        ]
        self.assertEqual(
            pretooluse_commands,
            ["python3 ${CLAUDE_PLUGIN_ROOT}/hooks/dispatch.py"] * 3,
        )

    def test_every_pretooluse_entry_blocks_the_call_when_the_hook_fails(self):
        # Without `onFailure` the host runs the call when the dispatcher times
        # out, exits with an error or cannot start.
        data = _load_hooks_json()
        for block in data["hooks"]["PreToolUse"]:
            for entry in block["hooks"]:
                self.assertEqual(entry.get("onFailure"), "block", entry)

    def test_every_pretooluse_check_is_a_dispatcher_route(self):
        routed = {name for names in dispatch.ROUTES.values() for name in names}
        scripts = {
            p.stem
            for p in HOOKS_DIR.glob("*.py")
            if p.name not in EXCLUDED_SCRIPTS and p.name != "nag_sweep_fix.py"
        }
        for script in scripts:
            assert script in routed, f"PreToolUse script not in dispatch.ROUTES: {script}"

    def test_nag_sweep_fix_is_registered_under_posttooluse(self):
        data = _load_hooks_json()
        posttooluse_commands = [
            entry["command"]
            for block in data["hooks"]["PostToolUse"]
            for entry in block["hooks"]
        ]
        self.assertIn(
            "python3 ${CLAUDE_PLUGIN_ROOT}/hooks/nag_sweep_fix.py",
            posttooluse_commands,
        )

    def test_every_entry_has_type_and_numeric_timeout(self):
        data = _load_hooks_json()
        for entry in _registered_commands(data):
            assert entry.get("type") == "command", (
                f"entry missing type=command: {entry}"
            )
            timeout = entry.get("timeout")
            assert isinstance(timeout, int) and not isinstance(timeout, bool), (
                f"entry missing numeric timeout: {entry}"
            )

    def test_union_annotations_are_deferred_for_python_39(self):
        # hooks.json runs a bare `python3`, and the stock macOS one is 3.9.
        # There an `X | None` annotation raises TypeError when the module
        # loads, unless `from __future__ import annotations` defers it.
        for path in sorted([*HOOKS_DIR.glob("*.py"), *(HOOKS_DIR / "lib").glob("*.py")]):
            tree = ast.parse(path.read_text())
            deferred = any(
                isinstance(node, ast.ImportFrom)
                and node.module == "__future__"
                and any(alias.name == "annotations" for alias in node.names)
                for node in tree.body
            )
            has_union = any(
                isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr)
                for annotation in _annotations(tree)
                for sub in ast.walk(annotation)
            )
            with self.subTest(script=path.name):
                self.assertTrue(
                    deferred or not has_union,
                    f"{path.name} has `X | Y` annotations without the __future__ import",
                )
