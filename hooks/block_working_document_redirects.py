"""Block shell redirects into development-artifact directories.

Files in docs/dev/project-management/ and docs/dev/tmp/ must use Write.
Policy: aegis/rules/working-documents.md.
"""

import re

from _common import allow, read_input
from lib.hook_flags import emit, is_disabled

_HOOK_ID = "block_working_document_redirects"

# `>|` is the noclobber-override redirect; allow the optional `|` after the
# operator. The target may itself be quoted (`> "docs/dev/project-management/x"`), so quotes are
# NOT stripped first - the path is matched in place, quotes and all.
WORKING_DIR_RE = r"docs/dev/(?:project-management|tmp)/"
REDIRECT_RE = re.compile(rf"(>>?|&>)\|?\s*[^\s&|;]*{WORKING_DIR_RE}")
# Exclude `<` so reading from either tree and teeing elsewhere is not blocked.
TEE_RE = re.compile(rf"\btee\b[^|;&<]*{WORKING_DIR_RE}")

REDIRECT_MSG = """\
Use the Write tool for development artifacts instead.
BLOCKED: shell redirects into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.
Policy: aegis/rules/working-documents.md."""

TEE_MSG = """\
Use the Write tool for development artifacts instead.
BLOCKED: `tee` writes into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.
Policy: aegis/rules/working-documents.md."""


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    data = read_input()
    cmd = (data.get("tool_input") or {}).get("command") or ""
    ctx = {"tool": "Bash", "target": cmd}
    if not cmd:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)
    if REDIRECT_RE.search(cmd):
        emit("block", REDIRECT_MSG, hook_id=_HOOK_ID, ctx=ctx)
    if TEE_RE.search(cmd):
        emit("block", TEE_MSG, hook_id=_HOOK_ID, ctx=ctx)
    emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)


if __name__ == "__main__":
    main()
