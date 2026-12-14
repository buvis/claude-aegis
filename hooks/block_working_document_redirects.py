"""Block shell redirects into development-artifact directories.

Files in docs/dev/project-management/ and docs/dev/tmp/ must use Write.
Policy: aegis/rules/working-documents.md.
"""

import re
import sys
from os.path import basename

from _common import allow, capture_main, read_input
from lib.hook_flags import emit, is_disabled
from shell_parse import quoted_spans, split_segments, tokenize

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


def _is_nested_shell_payload(cmd: str) -> bool:
    """True when `cmd` may hand a payload to a nested shell or to `eval`.

    Inside such a payload the quotes are the OUTER shell's argument delimiters
    and the text they wrap is a real command line, so the quoted-span carve-out
    must not apply. Any shell token counts, not only `bash -c`: a payload also
    reaches a shell by here-string (`bash <<< "..."`), by pipe
    (`echo "..." | bash`) and by `sh -s`, and a flag scan sees none of those.
    Deliberately coarse - a false True only costs the carve-out for that one
    command, while a false False reopens the hole this guard exists to close.
    A non-shell interpreter payload (`python3 -c "...os.system(...)..."`) stays
    carved out by design; that is the gateguard hook's territory, not this one's.

    A quoted span holding `$(` or a backtick is itself a nested payload (the
    quotes are shell argument delimiters either way), so it forces strict mode
    even when no shell/eval token appears. Segments are checked at the
    operator boundary (`split_segments`), not the whole command, because
    `shlex.split` leaves an unspaced separator glued to its neighbour token
    (`echo x|bash` -> one token `x|bash`), hiding a shell name adjacent to a
    pipe from a whole-command tokenize.
    """
    for start, end in quoted_spans(cmd):
        if "$(" in cmd[start:end] or "`" in cmd[start:end]:
            return True
    for _, segment in split_segments(cmd):
        tokens = tokenize(segment)
        if tokens is None:
            return True  # unparseable quoting: keep the stricter pre-migration view
        if any(token == "eval" or basename(token) in _SHELLS for token in tokens):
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
    # No carve-out inside a nested-shell payload (no spans, so every match
    # counts); elsewhere a match whose OPERATOR starts inside a quoted span is
    # plain text, not a redirect. Only the operator's offset is tested, so a
    # quoted TARGET still blocks.
    spans = [] if _is_nested_shell_payload(cmd) else quoted_spans(cmd)
    for pattern, message in ((REDIRECT_RE, REDIRECT_MSG), (TEE_RE, TEE_MSG)):
        for m in pattern.finditer(cmd):
            if not any(start <= m.start() < end for start, end in spans):
                # In dry-run mode `emit` returns, so stop here rather than
                # printing one preview per match.
                emit("block", message, hook_id=_HOOK_ID, ctx=ctx)
                return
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
