"""Block shell redirects into development-artifact directories.

Files in docs/dev/project-management/ and docs/dev/tmp/ must use Write.
Only a write that the shell would do counts, also in a nested shell command.
Text that names one (in quotes, in a comment, in a here-document that no shell
reads) does not. A command that cannot be read exactly is blocked when its text
holds both a path in these directories and a `>` that can write a file, or `tee`.
Policy: aegis/rules/working-documents.md.
"""

from __future__ import annotations

import posixpath
import re
import sys

from _common import allow, capture_main, read_input
from lib.hook_flags import emit, is_disabled
from shell_parse import Reading, invocations, read_commands

_HOOK_ID = "block_working_document_redirects"

WORKING_DIR_RE = r"docs/dev/(?:project-management|tmp)/"
_WORKING_DIR = re.compile(WORKING_DIR_RE, re.IGNORECASE)
WRITE_OPERATORS = frozenset({">", ">>", ">|", "&>", "&>>", "<>", ">&"})
# A `>` in unread text that writes no file: a descriptor copy, /dev/null, `) -> type:`.
_NO_FILE_WRITE = re.compile(
    r"""(?:>&[ \t]*(?:\d+|-)|>>?\|?[ \t]*["']?/dev/null)(?=["']?(?![^\s;&|()<>`]))"""
    r"|(?<=\)[ \t])->(?=[ \t]*[A-Za-z_]\w*:(?:\s|$))"
)

REDIRECT_MSG = """\
Use the Write tool for development artifacts instead.
BLOCKED: shell redirects into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.
Policy: aegis/rules/working-documents.md."""

TEE_MSG = """\
Use the Write tool for development artifacts instead.
BLOCKED: `tee` writes into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.
Policy: aegis/rules/working-documents.md."""


def _names_working_dir(path: str) -> bool:
    """True if a write to `path` lands in these directories, however it is spelled."""
    # normpath would resolve `..` through a substitution or a brace word, so the
    # path with only `//` and `/./` collapsed counts too.
    if ("$" in path or "`" in path or "{" in path) and _WORKING_DIR.search(
        re.sub(r"/(?:\.?/)+", "/", path)
    ):
        return True
    return bool(_WORKING_DIR.search(posixpath.normpath(path.lower())))


def _verdict(reading: Reading) -> str | None:
    """The block message for the command read, or None."""
    # Texts whose commands may be wrong or missing: only their text is checked.
    texts = [*reading.coarse_texts]
    if reading.truncated:
        texts.append(reading.texts[0])
    texts = [text for text in texts if _WORKING_DIR.search(text)]
    if any(
        redirect.operator in WRITE_OPERATORS and _names_working_dir(redirect.target)
        for command in reading.commands
        for redirect in command.redirects
    ):
        return REDIRECT_MSG
    if any(">" in _NO_FILE_WRITE.sub(" ", text) for text in texts):
        return REDIRECT_MSG
    if any(
        _names_working_dir(arg)
        for call in invocations(reading.commands, "tee")
        for arg in call.args
    ):
        return TEE_MSG
    if any(re.search(r"\btee\b", text) for text in texts):
        return TEE_MSG
    return None


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    data = read_input()
    cmd = (data.get("tool_input") or {}).get("command") or ""
    ctx = {"tool": "Bash", "target": cmd}
    if not cmd:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)
    message = _verdict(read_commands(cmd))
    if message:
        emit("block", message, hook_id=_HOOK_ID, ctx=ctx)
    else:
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
