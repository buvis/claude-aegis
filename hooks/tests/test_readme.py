"""The README hook table lists each check of hooks/dispatch.py with its tools."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import dispatch

_README = Path(__file__).resolve().parents[2] / "README.md"
_HEADING = "## What's inside"
_CELL_BORDER = re.compile(r"(?<!\\)\|")  # "\|" is a pipe inside a cell


def _cells(row: str) -> list[str]:
    inner = _CELL_BORDER.split(row.strip())[1:-1]
    return [cell.strip().replace("\\|", "|") for cell in inner]


def _table_tools(readme_text: str) -> dict[str, set[str]]:
    """Map the first cell of each "What's inside" row to the tools of its second."""
    rows: dict[str, set[str]] = {}
    in_section = False
    for line in readme_text.splitlines():
        if line.startswith("#"):
            in_section = line.strip() == _HEADING
        elif in_section and line.lstrip().startswith("|"):
            cells = _cells(line)
            if len(cells) >= 2:
                tools = {tool.strip() for tool in re.split(r"[,/|]", cells[1])}
                rows[cells[0]] = tools
    return rows


def _routed_tools() -> dict[str, set[str]]:
    """Map each check to the tools of all the matchers that list it."""
    routed: dict[str, set[str]] = {}
    for matcher, checks in dispatch.ROUTES.items():
        for check in checks:
            routed.setdefault(check, set()).update(matcher.split("|"))
    return routed


def missing_from_table(readme_text: str) -> list[str]:
    """One entry for each check without a row, and for each tool a row lacks."""
    rows = _table_tools(readme_text)
    missing = []
    for check, tools in _routed_tools().items():
        named = rows.get(f"`{check}.py`")
        if named is None:
            missing.append(f"{check}: no table row")
            continue
        missing.extend(f"{check}: {tool}" for tool in sorted(tools - named))
    return missing


class TestReadmeListsEachCheck(unittest.TestCase):
    def setUp(self) -> None:
        self.readme = _README.read_text(encoding="utf-8")

    def row_of(self, check: str) -> str:
        prefix = f"| `{check}.py` |"
        rows = [
            line
            for line in self.readme.splitlines(keepends=True)
            if line.startswith(prefix)
        ]
        self.assertEqual(len(rows), 1, f"rows for {check}")
        return rows[0]

    def with_row(self, check: str, new_row: str) -> str:
        return self.readme.replace(self.row_of(check), new_row)

    def test_real_readme_lists_each_routed_check_with_all_its_tools(self):
        self.assertEqual(missing_from_table(self.readme), [])

    def test_names_the_tools_that_an_invalid_operator_pattern_blocks(self):
        blocked = []
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if not k.startswith("BUVIS_")}
            env |= {"GATEGUARD_BASH_EXTRA_DESTRUCTIVE": "(", "GATEGUARD_STATE_DIR": folder}
            for tool in sorted(_routed_tools()["gateguard_fact_force"]):
                tool_input = {"command": "ls", "file_path": f"{folder}/a.txt"}
                result = subprocess.run(
                    [sys.executable, dispatch.__file__],
                    input=json.dumps({"tool_name": tool, "tool_input": tool_input}),
                    capture_output=True,
                    text=True,
                    env=env,
                )
                if result.returncode == 2:
                    self.assertIn("GATEGUARD_BASH_EXTRA_DESTRUCTIVE", result.stderr)
                    blocked.append(tool)
        self.assertEqual(len(blocked), 2, blocked)
        sentence = f"(each {' and '.join(blocked)} call is then blocked until"
        self.assertTrue(sentence in self.readme, sentence)

    def test_reports_the_one_check_whose_row_was_removed(self):
        for check in _routed_tools():
            with self.subTest(check=check):
                self.assertEqual(
                    missing_from_table(self.with_row(check, "")),
                    [f"{check}: no table row"],
                )

    def test_reports_the_one_tool_name_removed_from_a_row(self):
        # Covers "Edit" removed while "MultiEdit" stays in the same cell.
        for check, tools in _routed_tools().items():
            cells = _CELL_BORDER.split(self.row_of(check))
            named = [name.strip() for name in cells[2].split(",")]
            for tool in sorted(tools):
                with self.subTest(check=check, tool=tool):
                    kept = ", ".join(name for name in named if name != tool)
                    new_row = "|".join([*cells[:2], f" {kept} ", *cells[3:]])
                    self.assertEqual(
                        missing_from_table(self.with_row(check, new_row)),
                        [f"{check}: {tool}"],
                    )

    def test_a_row_for_a_similar_file_name_does_not_list_the_check(self):
        for check in ("prefer_tools", "block_force_push"):
            row = self.row_of(check)
            for other in (f"`{check}_old.py`", f"`old_{check}.py`", f"{check}.py"):
                with self.subTest(other=other):
                    renamed = row.replace(f"`{check}.py`", other)
                    self.assertEqual(
                        missing_from_table(self.with_row(check, renamed)),
                        [f"{check}: no table row"],
                    )

    def test_reports_each_check_when_the_table_is_absent_or_elsewhere(self):
        expected = sorted(f"{check}: no table row" for check in _routed_tools())
        cases = {
            "empty": "",
            "other heading": self.readme.replace(_HEADING, "## Something else"),
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.assertEqual(sorted(missing_from_table(text)), expected)

    def test_does_not_split_a_row_at_an_escaped_pipe(self):
        text = (
            f"{_HEADING}\n\n"
            "| Hook | Tool matcher | What it blocks |\n"
            "|------|--------------|----------------|\n"
            "| `stub_check.py` | Task\\|Agent | `a \\| b` pipes |\n"
        )
        with mock.patch.object(dispatch, "ROUTES", {"Task|Agent": ["stub_check"]}):
            self.assertEqual(missing_from_table(text), [])
        with mock.patch.object(dispatch, "ROUTES", {"Task|Read": ["stub_check"]}):
            self.assertEqual(missing_from_table(text), ["stub_check: Read"])

    def test_reports_a_newly_routed_check_that_the_table_does_not_list(self):
        routes = {**dispatch.ROUTES, "Read": ["block_new_thing"]}
        with mock.patch.object(dispatch, "ROUTES", routes):
            self.assertEqual(
                missing_from_table(self.readme), ["block_new_thing: no table row"]
            )


if __name__ == "__main__":
    unittest.main()
