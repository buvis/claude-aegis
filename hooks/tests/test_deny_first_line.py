"""Pins line 1 of every hook deny message to its recovery step and its policy.

Subprocess-based, one subtest per fixture row (PRD 00001, 00030). Each row runs
its hook as a subprocess and asserts the verdict, that line 1 of the deny text
is the recovery step, and that the last line names the policy.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = HOOKS_DIR.parent

# Mirrors test_gateguard_fact_force.py's GateGuardTestCase._env() scrub list,
# plus the two debug flags that would silence or rewrite a denial.
_SCRUBBED_ENV = (
    "CLAUDE_SESSION_ID",
    "CLAUDE_TRANSCRIPT_PATH",
    "CLAUDE_PROJECT_DIR",
    "BUVIS_DISABLED_HOOKS",
    "BUVIS_HOOK_DRY_RUN",
    "_AUTOPILOT_LOOP",
)

_GATEGUARD = "gateguard_fact_force.py"
_GATEGUARD_LINE1 = "[Fact-Forcing Gate] Present the facts below, then retry the same operation."
_SKILL_LINE = "How to answer: the `aegis:gateguard` skill."

_GREP = "Use `rg` for a targeted search, or the `Explore` agent for a broad fan-out across many files. The native Grep tool is unavailable in this build."
_FIND = "Use `rg --files` (add `-g <glob>` to filter) to locate files, or the `Explore` agent for a broad search. The native Glob tool is unavailable in this build."
_CAT = "Use the Read tool, or pass the filename straight to the next tool (e.g. `jq '...' file`)."
_HEAD = "On a file, use the Read tool with offset/limit. On command output (`cmd | head`), run the command bare (the Bash tool already truncates long output), or redirect to a file and Read that."
_TAIL = "On a file, use the Read tool with offset/limit. On command output (`cmd | tail`), run the command bare (the Bash tool already truncates long output), or redirect to a file and Read that."
_POLL = "Wait for the completion notification of the background task, then Read its output file."
_REDIRECT = "Use the Write tool for development artifacts instead."
_FORCE = "If this force push is genuinely needed, ask the user to run it themselves with the `!` prefix (e.g. `! git push --force-with-lease origin master`), which bypasses this hook."
_SUBJECT = "Rewrite the subject as `<type>(<scope>): <lowercase description>` and commit again."
_PERIOD = "Remove the period at the end of the subject and commit again."
_TRAILER = "Remove the trailer or the generated-by text and commit again."
_HEREDOC = 'Commit again with a single-line `git commit -m "<message>"`.'
_MARKER = "Fix the cause of the warning and remove the marker, then retry."
_INVISIBLE = "Remove the invisible characters and retry."
_NEW_CONFIG = "Continue without {}. If the project needs it, ask the user to add it."

_TOOLS = "aegis/rules/tools.md"
_DOCS = "aegis/rules/working-documents.md"
_PUSH = "aegis/rules/development-workflow.md (Force Push section)"
_COMMIT = "aegis/rules/development-workflow.md (Commit Messages section)"
_LINTER = "aegis/rules/coding-style.md (Linter Configs section)"
_WARNINGS = "aegis/rules/coding-style.md (Warnings section)"
_UNICODE = "aegis/rules/coding-style.md (Invisible Unicode section)"

# Built at run time: no literal suppression marker or invisible character here.
_SUPPRESSION = "x = 1  # no" + "qa"
_ZERO_WIDTH = "a" + chr(0x200B)

_HEREDOC_COMMIT = "git commit -m \"$(cat <<'EOF'\nfeat: add a thing\nEOF\n)\""


def _bash(row_id: int, hook: str, command: str, line1: str, policy: str) -> tuple:
    return (row_id, hook, "Bash", {"command": command}, 2, line1, policy)


def _edit(path: str, new_string: str = "b") -> dict:
    return {"file_path": path, "old_string": "a", "new_string": new_string}


# (id, hook_script_relpath, tool_name, tool_input, expect_exit, expect_line1, expect_policy)
FIXTURES = [
    _bash(1, "prefer_tools.py", "grep -r foo src", _GREP, _TOOLS),
    _bash(2, "prefer_tools.py", "find . -name '*.py'", _FIND, _TOOLS),
    _bash(3, "prefer_tools.py", "cat README.md", _CAT, _TOOLS),
    _bash(4, "prefer_tools.py", "head -n 5 notes.log", _HEAD, _TOOLS),
    _bash(5, "prefer_tools.py", "tail -n 5 notes.log", _TAIL, _TOOLS),
    _bash(6, "block_poll_loops.py", "while kill -0 1234; do sleep 5; done", _POLL, _TOOLS),
    (7, "block_poll_loops.py", "Monitor", {"command": "until [ -s /tmp/x/tasks/job.output ]; do sleep 3; done"}, 2, _POLL, _TOOLS),
    _bash(8, "block_working_document_redirects.py", "echo x > docs/dev/tmp/notes.md", _REDIRECT, _DOCS),
    _bash(9, "block_working_document_redirects.py", "echo x | tee docs/dev/tmp/log.md", _REDIRECT, _DOCS),
    _bash(10, "block_force_push.py", "git push --force origin master", _FORCE, _PUSH),
    _bash(11, "block_force_push.py", "git push origin +master", _FORCE, _PUSH),
    (12, _GATEGUARD, "Bash", {"command": "rm -rf build"}, 0, _GATEGUARD_LINE1, _SKILL_LINE),
    (13, _GATEGUARD, "Edit", {"file_path": "/proj/mod.py"}, 0, _GATEGUARD_LINE1, _SKILL_LINE),
    (14, _GATEGUARD, "Write", {"file_path": "/proj/new_mod.py"}, 0, _GATEGUARD_LINE1, _SKILL_LINE),
    _bash(15, "validate_commit_msg.py", 'git commit -m "added a thing"', _SUBJECT, _COMMIT),
    _bash(16, "validate_commit_msg.py", 'git commit -m "feat(x): add a thing."', _PERIOD, _COMMIT),
    _bash(17, "validate_commit_msg.py", 'git commit -m "feat(x): add a thing" -m "Co-Authored-By: A <a@b.c>"', _TRAILER, _COMMIT),
    _bash(18, "validate_commit_msg.py", _HEREDOC_COMMIT, _HEREDOC, _COMMIT),
    (19, "protect_config.py", "Edit", _edit("/proj/biome.json"), 2, _NEW_CONFIG.format("biome.json"), _LINTER),
    (20, "protect_config.py", "Write", {"file_path": "/proj/web/ruff.toml", "content": "x"}, 2, _NEW_CONFIG.format("ruff.toml"), _LINTER),
    (21, "block_suppression_markers.py", "Edit", _edit("/proj/mod.py", _SUPPRESSION), 2, _MARKER, _WARNINGS),
    (22, "block_invisible_unicode.py", "Write", {"file_path": "/proj/a.txt", "content": _ZERO_WIDTH}, 2, _INVISIBLE, _UNICODE),
    _bash(23, "prefer_tools.py", "cat > a", "Use the Write tool to create the file.", _TOOLS),
]

_COMMIT_LAST = f"Policy: {_COMMIT}."
_LINTER_LAST = f"Policy: {_LINTER}."
_NO_LOOP = "A background task sends a notification when it completes; no loop is needed."
_POLL_LAYOUT = ("BLOCKED: hand-rolled task-completion poll loop", _NO_LOOP, f"Policy: {_TOOLS}.")

# Rows with new text: id -> (start of line 2, detail that stays, exact last line or None).
# None: the policy sits at the end of a longer present line (heredoc).
NEW_LAYOUT = {
    6: _POLL_LAYOUT,
    7: _POLL_LAYOUT,
    15: ("BLOCKED: commit message does not follow", 'Got: "added a thing"', _COMMIT_LAST),
    16: ("BLOCKED: commit message must not end with a period.", 'Got: "feat(x): add a thing."', _COMMIT_LAST),
    17: ("BLOCKED: commit message contains forbidden boilerplate", "Policy: do not include generated-by or co-authored-by trailers.", _COMMIT_LAST),
    18: ("BLOCKED: heredoc commit construction is not allowed.", f"Policy: {_COMMIT}.", None),
    19: ("BLOCKED: creating biome.json is not allowed.", "Only the user adds a linter/formatter config.", _LINTER_LAST),
    20: ("BLOCKED: creating ruff.toml is not allowed.", "Only the user adds a linter/formatter config.", _LINTER_LAST),
    21: ("BLOCKED: change adds lint/type-checker suppression markers.", "(x1, in Edit)", f"See {_WARNINGS}."),
    22: ("BLOCKED: content contains invisible/format Unicode code points.", "  U+200B ZERO WIDTH SPACE at line 1", f"Policy: {_UNICODE}."),
}

_POLICY_RE = re.compile(r"aegis/rules/([\w-]+)\.md(?: \(([^)]+) section\))?")


class _DenialTestCase(unittest.TestCase):
    def _env(self, state_dir: str) -> dict:
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in _SCRUBBED_ENV and not k.startswith("GATEGUARD_")
        }
        env["GATEGUARD_STATE_DIR"] = state_dir
        return env

    def _deny_text(self, row: tuple) -> str:
        """Run the row's hook, assert it denies, and return the deny text."""
        _, hook_relpath, tool_name, tool_input, expect_exit, _, _ = row
        payload = {"tool_name": tool_name, "tool_input": tool_input}
        if hook_relpath == _GATEGUARD:
            payload["session_id"] = uuid.uuid4().hex
        with tempfile.TemporaryDirectory() as state_dir:
            result = subprocess.run(
                [sys.executable, str(HOOKS_DIR / hook_relpath)],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=5,
                env=self._env(state_dir),
            )
        self.assertEqual(result.returncode, expect_exit, msg=result.stderr or result.stdout)
        if hook_relpath != _GATEGUARD:
            return result.stderr.rstrip("\n")
        self.assertTrue(result.stdout.strip(), "expected a deny envelope")
        hso = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "deny")
        return hso["permissionDecisionReason"].rstrip("\n")


class TestDenyLineOneIsRecoveryStep(_DenialTestCase):
    def test_deny_line_one_is_recovery_step(self) -> None:
        for row in FIXTURES:
            with self.subTest(id=row[0]):
                lines = self._deny_text(row).splitlines()
                self.assertEqual(lines[0], row[5])
                self.assertEqual(lines.count(row[5]), 1, "recovery step is repeated")

    def test_present_block_line_and_details_follow_from_line_two(self) -> None:
        for row in FIXTURES:
            if row[0] not in NEW_LAYOUT:
                continue
            with self.subTest(id=row[0]):
                line2_start, detail, last_line = NEW_LAYOUT[row[0]]
                lines = self._deny_text(row).splitlines()
                self.assertGreater(len(lines), 1, lines)
                self.assertTrue(lines[1].startswith(line2_start), lines[1])
                self.assertIn(detail, "\n".join(lines[1:]))
                if last_line is not None:
                    self.assertEqual(lines[-1], last_line)


class TestEachDenialNamesItsPolicy(_DenialTestCase):
    def test_last_line_holds_the_policy_of_the_check(self) -> None:
        for row in FIXTURES:
            with self.subTest(id=row[0]):
                last_line = self._deny_text(row).splitlines()[-1]
                if row[1] == _GATEGUARD:
                    self.assertEqual(last_line, row[6])
                else:
                    self.assertIn(row[6], last_line)

    def test_named_rule_file_and_section_exist(self) -> None:
        for row in FIXTURES:
            with self.subTest(id=row[0]):
                text = self._deny_text(row)
                if row[1] == _GATEGUARD:
                    self.assertIn(_SKILL_LINE, text)
                    self.assertTrue((REPO_DIR / "skills/gateguard/SKILL.md").is_file())
                    continue
                named = _POLICY_RE.findall(text)
                self.assertTrue(named, f"no rules/ path in: {text}")
                for stem, section in named:
                    rule = REPO_DIR / "rules" / f"{stem}.md"
                    self.assertTrue(rule.is_file(), str(rule))
                    if section:
                        headings = rule.read_text(encoding="utf-8").splitlines()
                        self.assertIn(f"## {section} section", headings)


if __name__ == "__main__":
    unittest.main()
