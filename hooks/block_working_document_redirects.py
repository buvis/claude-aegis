"""Block shell redirects into development-artifact directories.

Files in docs/dev/project-management/ and docs/dev/tmp/ must use Write.
Policy: aegis/rules/working-documents.md.
"""

import re
from os.path import basename

from _common import allow, read_input
from lib.hook_flags import emit, is_disabled
from shell_parse import quoted_spans, tokenize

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

_SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})


def _is_shell_c_or_eval(cmd: str) -> bool:
    """True when `cmd` hands a payload to a nested shell (`-c` or `eval`).

    Inside such a payload the quotes are the outer shell's argument delimiters
    and the text they wrap is a real command line, so the quoted-span carve-out
    must not apply. Deliberately coarser than gateguard_fact_force's
    `_find_shell_c_payload`: a false True only costs the carve-out for a rare
    shape, never a missed detection.
    """
    tokens = tokenize(cmd)
    if tokens is None:
        return True  # unparseable quoting: keep the stricter pre-migration view
    if "eval" in tokens:
        return True
    for i, token in enumerate(tokens):
        if basename(token) not in _SHELLS:
            continue
        for flag in tokens[i + 1 :]:
            if not flag.startswith("-"):
                break  # the leading dash-flag run ended with no `-c`
            if flag == "-c" or (not flag.startswith("--") and flag.endswith("c")):
                return True
    return False


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    data = read_input()
    cmd = (data.get("tool_input") or {}).get("command") or ""
    ctx = {"tool": "Bash", "target": cmd}
    if not cmd:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)
    # No carve-out inside a nested-shell payload; elsewhere a match whose
    # OPERATOR starts inside a quoted span is plain text, not a redirect. Only
    # the operator's offset is tested, so a quoted TARGET still blocks.
    spans: list[tuple[int, int]] = []
    if not _is_shell_c_or_eval(cmd):
        spans = quoted_spans(cmd)
    for pattern, message in ((REDIRECT_RE, REDIRECT_MSG), (TEE_RE, TEE_MSG)):
        for m in pattern.finditer(cmd):
            if not any(start <= m.start() < end for start, end in spans):
                emit("block", message, hook_id=_HOOK_ID, ctx=ctx)
    emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)


if __name__ == "__main__":
    main()
