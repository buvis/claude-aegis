"""Block shell redirects into development-artifact directories.

Files in docs/dev/project-management/ and docs/dev/tmp/ must use Write.
Policy: aegis/rules/working-documents.md.
"""

import re
import sys
from os.path import basename

from _common import allow, capture_main, read_input
from lib.hook_flags import emit, is_disabled
from shell_parse import first_binary, quoted_spans, split_segments, tokenize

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

# Besides the POSIX shells, `fish`, `csh` and `tcsh` take `-c` too. Not a
# complete list: another launcher that runs an argument as a shell command line
# (`script -c`, `flock -c`, `$SHELL -c`) keeps the carve-out.
_SHELLS = frozenset(
    {"bash", "sh", "zsh", "dash", "ksh", "ash", "mksh", "fish", "csh", "tcsh"}
)
# `su -c` runs its argument through a shell, `watch` hands its arguments to
# `sh -c`, and `trap` runs its argument later. They count only as the command
# of a segment: as a plain word (`gh run watch`) they run nothing.
_SHELL_RUNNERS = frozenset({"su", "watch", "trap"})

# The quote regex behind `quoted_spans` does not model the two below, so its
# spans cannot be trusted when one is present.
# A backslash-escaped quote is a literal character, not a delimiter.
_ESCAPED_QUOTE_RE = re.compile(r"\\['\"]")
# A here-document operator, or a `#` that starts a word (a comment): in the
# text that follows either, a quote character delimits nothing.
_COMMENT_OR_HEREDOC_RE = re.compile(r"<<|(?<![^\s;&|(])#")


def _in_spans(offset: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= offset < end for start, end in spans)


def _spans_untrusted(cmd: str, spans: list[tuple[int, int]]) -> bool:
    """True when `cmd` has quoting that the quote regex does not model.

    The first comment or here-document starts outside the spans, because the
    text before it is modeled, so only a match outside the spans counts. A `#`
    or `<<` inside a quoted message is plain text. Coarse on purpose: a real
    message with an escaped quote, or a command with a comment, only loses the
    carve-out.
    """
    return bool(_ESCAPED_QUOTE_RE.search(cmd)) or any(
        not _in_spans(m.start(), spans) for m in _COMMENT_OR_HEREDOC_RE.finditer(cmd)
    )


def _is_nested_shell_payload(cmd: str, spans: list[tuple[int, int]]) -> bool:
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

    A double-quoted span holding `$(` or a backtick is itself a nested payload
    (the substitution runs), so it forces strict mode even when no shell/eval
    token appears. Inside single quotes both are plain text and the span stays
    carved out. `spans` are the `quoted_spans` of `cmd`. Segments are checked
    at the operator boundary (`split_segments`), not the whole command, because
    `shlex.split` leaves an unspaced separator glued to its neighbour token
    (`echo x|bash` -> one token `x|bash`), hiding a shell name adjacent to a
    pipe from a whole-command tokenize. It leaves a subshell paren glued too
    (`(bash -c ...)` -> `(bash`), so that paren is stripped.
    """
    for start, end in spans:
        span = cmd[start:end]
        if span[0] == '"' and ("$(" in span or "`" in span):
            return True
    for _, segment in split_segments(cmd):
        tokens = tokenize(segment)
        if tokens is None:
            return True  # unparseable quoting: keep the stricter pre-migration view
        if first_binary(segment) in _SHELL_RUNNERS:
            return True
        words = [token.lstrip("(") for token in tokens]
        if any(word == "eval" or basename(word) in _SHELLS for word in words):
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
    # No carve-out inside a nested-shell payload or where the spans cannot be
    # trusted (no spans, so every match counts); elsewhere a match whose
    # OPERATOR starts inside a quoted span is plain text, not a redirect. Only
    # the operator's offset is tested, so a quoted TARGET still blocks.
    spans = quoted_spans(cmd)
    if _spans_untrusted(cmd, spans) or _is_nested_shell_payload(cmd, spans):
        spans = []
    for pattern, message in ((REDIRECT_RE, REDIRECT_MSG), (TEE_RE, TEE_MSG)):
        for m in pattern.finditer(cmd):
            if not _in_spans(m.start(), spans):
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
