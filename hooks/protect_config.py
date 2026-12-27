"""PreToolUse hook: block Edit/Write to linter and formatter config files.

The policy is to fix the source code rather than weaken the linter.
Policy: aegis/rules/coding-style.md (Linter Configs section).
"""

from __future__ import annotations

import os
import re
import sys

from _common import allow, capture_main, read_input
from lib.hook_flags import emit, is_disabled

_HOOK_ID = "protect_config"

# A ruff config that only pins the Python version weakens nothing: it stops
# fixes the supported version cannot run (such as datetime.UTC before 3.11).
RUFF_CONFIGS: frozenset[str] = frozenset({".ruff.toml", "ruff.toml"})
PIN_LINE = re.compile(r'^\s*(?:target-version\s*=\s*"py3\d+"\s*)?(?:#.*)?$')
RUFF_SECTION = re.compile(r"\s*\[tool\.ruff[\].]")

PROTECTED_BASENAMES: frozenset[str] = frozenset({
    # eslint
    ".eslintrc",
    ".eslintrc.js",
    ".eslintrc.cjs",
    ".eslintrc.json",
    ".eslintrc.yml",
    ".eslintrc.yaml",
    "eslint.config.js",
    "eslint.config.mjs",
    "eslint.config.cjs",
    "eslint.config.ts",
    "eslint.config.mts",
    "eslint.config.cts",
    # prettier
    ".prettierrc",
    ".prettierrc.js",
    ".prettierrc.cjs",
    ".prettierrc.json",
    ".prettierrc.yml",
    ".prettierrc.yaml",
    "prettier.config.js",
    "prettier.config.cjs",
    "prettier.config.mjs",
    ".prettierrc.json5",
    ".prettierrc.ts",
    ".prettierrc.mjs",
    ".prettierrc.mts",
    ".prettierrc.cts",
    ".prettierrc.toml",
    "prettier.config.ts",
    "prettier.config.mts",
    "prettier.config.cts",
    # biome
    "biome.json",
    "biome.jsonc",
    ".biome.json",
    ".biome.jsonc",
    # ruff
    ".ruff.toml",
    "ruff.toml",
    # shellcheck
    ".shellcheckrc",
    "shellcheckrc",
    # stylelint
    ".stylelintrc",
    ".stylelintrc.json",
    ".stylelintrc.yml",
    ".stylelintrc.js",
    ".stylelintrc.mjs",
    ".stylelintrc.cjs",
    ".stylelintrc.yaml",
    "stylelint.config.js",
    "stylelint.config.mjs",
    "stylelint.config.cjs",
    "stylelint.config.ts",
    # markdownlint
    ".markdownlint.json",
    ".markdownlint.yaml",
    ".markdownlintrc",
    ".markdownlint.jsonc",
    ".markdownlint.yml",
    ".markdownlint.cjs",
    ".markdownlint.mjs",
    ".markdownlint-cli2.jsonc",
    ".markdownlint-cli2.yaml",
    ".markdownlint-cli2.cjs",
    ".markdownlint-cli2.mjs",
    # clippy
    "clippy.toml",
    ".clippy.toml",
    # swiftlint
    ".swiftlint.yml",
    ".swiftlint.yaml",
    # flake8
    ".flake8",
    # mypy
    "mypy.ini",
    ".mypy.ini",
    # golangci-lint
    ".golangci.yml",
    ".golangci.yaml",
    ".golangci.toml",
    ".golangci.json",
    # pylint
    "pylintrc",
    ".pylintrc",
    "pylintrc.toml",
    ".pylintrc.toml",
    # pyright
    "pyrightconfig.json",
    # oxlint
    ".oxlintrc.json",
    ".oxlintrc.jsonc",
    "oxlint.config.ts",
    "oxlint.config.mts",
})


def protected_name(file_path: str) -> str | None:
    """The lower-case protected name of the given path or of its real path, else None."""
    # casefold, not lower: it matches how APFS folds names.
    name = os.path.basename(file_path).casefold()
    if name in PROTECTED_BASENAMES:
        return name
    try:
        name = os.path.basename(os.path.realpath(file_path)).casefold()
    except (OSError, ValueError):
        return None
    return name if name in PROTECTED_BASENAMES else None


def only_version_pin(file_path: str, tool_input: dict) -> bool:
    """Whether the file as it is and every text the call writes hold only a target-version pin."""
    texts = [tool_input.get(k) for k in ("content", "old_string", "new_string")]
    for edit in tool_input.get("edits") or []:
        texts += [edit.get("old_string"), edit.get("new_string")]
    texts = [t for t in texts if isinstance(t, str)]
    if not texts:
        return False
    try:
        with open(file_path, encoding="utf-8") as existing:
            texts.append(existing.read())
    except FileNotFoundError:
        pass
    except (OSError, ValueError):  # not UTF-8, or a NUL in the path
        return False
    return all(PIN_LINE.match(line) for text in texts for line in text.splitlines())


def has_ruff_section(file_path: str) -> bool:
    """Whether a pyproject.toml in the file's directory or a parent has a [tool.ruff] section."""
    try:
        directory = os.path.dirname(os.path.realpath(file_path))
    except (OSError, ValueError):
        return False
    while True:
        project = os.path.join(directory, "pyproject.toml")
        if os.path.isfile(project):
            found, starts_line = False, True
            try:
                with open(project, encoding="utf-8-sig") as lines:
                    # Read to the end: a file with a bad byte anywhere is skipped.
                    while chunk := lines.readline(4096):
                        found = found or (starts_line and bool(RUFF_SECTION.match(chunk)))
                        starts_line = chunk.endswith("\n")
            except (OSError, UnicodeDecodeError):
                found = False
            if found:
                return True
        parent = os.path.dirname(directory)
        if parent == directory:
            return False
        directory = parent


def _denial(basename: str, *, is_new: bool, hides_section: bool) -> str:
    if is_new:
        step = f"Continue without {basename}. If the project needs it, ask the user to add it."
        if hides_section:
            step = "Set target-version in the [tool.ruff] section of pyproject.toml instead."
        reason = f"creating {basename} is not allowed. Only the user adds a linter/formatter config."
    else:
        step = f"Fix the source code and leave {basename} as it is."
        reason = (
            f"editing {basename} is not allowed. "
            "Fix the source code instead of weakening linter/formatter config."
        )
    return (
        f"{step}\nBLOCKED: {reason}\n"
        "Policy: aegis/rules/coding-style.md (Linter Configs section)."
    )


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    data = read_input()
    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input") or {}
    file_path = tool_input.get("file_path") or ""
    ctx = {"tool": tool, "target": file_path}
    if not file_path:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)
    basename = os.path.basename(file_path)
    is_new = not os.path.exists(file_path)
    is_pin = (
        basename.casefold() in RUFF_CONFIGS
        and not os.path.islink(file_path)
        and only_version_pin(file_path, tool_input)
    )
    # A new ruff file, even an empty one, replaces the project's ruff section.
    hides_section = is_pin and is_new and has_ruff_section(file_path)
    if is_pin and not hides_section:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)
    if protected_name(file_path):
        reason = _denial(basename, is_new=is_new, hides_section=hides_section)
        emit("block", reason, hook_id=_HOOK_ID, ctx=ctx)
    emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)


def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
