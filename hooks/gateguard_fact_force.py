#!/usr/bin/env python3
"""PreToolUse hook — GateGuard fact-forcing gate.

Forces the agent to investigate before editing files or running destructive
bash commands. On the first attempt it returns a structured deny with a fact
list to gather; on the second attempt for the same target it allows through.
Non-destructive bash commands are not gated.

State persists per session under $GATEGUARD_STATE_DIR (default
~/.claude/cache/gateguard). Sessions expire after 30 minutes of inactivity.

A verdict is exit code 0; deny is communicated via the JSON envelope on stdout
(hookSpecificOutput.permissionDecision = "deny"). An internal error is not a
verdict: it propagates, and the dispatcher blocks the call and names this check.

Concurrency: parallel tool calls of one session run this hook in parallel. Each
read-modify-write of a state file, and each delete of one, holds an exclusive
flock on STATE_DIR/gateguard.lock, so no run overwrites the marks of another.
All sessions share that one lock file, and nothing deletes it: a run that waits
on a deleted file would not exclude a run that made a new one. Plain lookups
take no lock, because os.replace makes each write all-or-nothing. Without fcntl
(Windows), or where flock fails, the hook runs unlocked: a parallel run can
then lose a mark, and the gate asks for the facts of that target once more.
"""

from __future__ import annotations

import contextlib
import fnmatch
import hashlib
import json
import math
import os
import re
import shlex
import stat
import sys
import tempfile
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows: no lock
    fcntl = None

from _common import WORKING_DOC_EXTENSIONS as _WORKING_DOC_EXTENSIONS
from _common import capture_main, read_input
from block_force_push import is_forced_push
from shell_parse import (
    Command,
    GitCall,
    here_texts,
    invocations,
    peel_words,
    strip_quoted,
    tokenize,
)


def resolve_state_dir() -> Path:
    """Return the GATEGUARD_STATE_DIR path, or the default if unset or blank."""
    raw = os.environ.get("GATEGUARD_STATE_DIR", "").strip()
    if not raw:
        return Path.home() / ".claude" / "cache" / "gateguard"
    # Not Path.expanduser: it raises on an unknown `~user`; this keeps the text.
    return Path(os.path.expanduser(raw))


STATE_DIR = resolve_state_dir()
SESSION_TIMEOUT_SEC = 30 * 60
READ_HEARTBEAT_SEC = 60

MAX_CHECKED_ENTRIES = 500
MAX_SESSION_KEYS = 50

MAX_STATE_BYTES = 1024 * 1024
LOCK_FILE_NAME = "gateguard.lock"
# The name that `save_state` gets from mkstemp for its temporary file.
TMP_STATE_NAME = re.compile(r"state-[A-Za-z0-9_-]{1,64}\.json\.tmp\.[a-z0-9_]{8}")

# `git checkout` long options that discard nothing. Every other long option
# gates: `--ours`, `--theirs` and `--pathspec-from-file` overwrite files, and
# git takes `--f` or `--forc` as `--force`.
_CHECKOUT_SAFE_LONG = frozenset({
    "--track", "--no-track", "--quiet", "--detach", "--orphan",
    "--guess", "--no-guess", "--progress", "--no-progress",
})

DESTRUCTIVE_BASH = re.compile(
    r"\b(rm\s+-rf|git\s+reset\s+--hard|git\s+clean\s+-f|"
    r"git\s+checkout\s+--(?!(?:"
    + "|".join(sorted(opt[2:] for opt in _CHECKOUT_SAFE_LONG))
    + r")\b)|"
    r"drop\s+table|delete\s+from|truncate|git\s+push\s+--force|"
    r"find\s[^|;&]*\s-delete)\b"
    r"|dd\s+if=\S",
    re.IGNORECASE,
)

SQL_CLIENTS = ("psql", "mysql", "mariadb", "sqlite3", "duckdb", "sqlcmd", "clickhouse-client")
_FILE_PROGRAMS = ("rm", "find", "truncate", "dd", "gdd")  # `gdd` takes the `dd` rule
_SQL_RE = re.compile(r"\b(drop\s+table|delete\s+from|truncate)\b", re.IGNORECASE)

_EXTRA_PATTERN_CACHE: dict[str, re.Pattern[str]] = {}


def _extra_destructive_pattern() -> re.Pattern[str] | None:
    """Compile GATEGUARD_BASH_EXTRA_DESTRUCTIVE, or None if unset or empty.

    Memoized in `_EXTRA_PATTERN_CACHE`, keyed on the raw env string, for the
    lifetime of the process: `_is_destructive` scans once per `<shell> -c` or
    `eval` payload. An invalid pattern is an error, not a verdict: it
    propagates, and the dispatcher blocks the call and names this check. The
    operator asked for a guard that cannot run, so a call that passes would
    turn that guard off with no visible sign.
    """
    raw = os.environ.get("GATEGUARD_BASH_EXTRA_DESTRUCTIVE", "")
    if not raw:
        return None
    if raw not in _EXTRA_PATTERN_CACHE:
        try:
            _EXTRA_PATTERN_CACHE[raw] = re.compile(raw, re.IGNORECASE)
        # OverflowError: a repeat count too large. RecursionError: nesting too deep.
        except (re.error, OverflowError, RecursionError) as exc:
            # `from None`: the traceback of the `re` module would bury this line.
            raise ValueError(
                f"GATEGUARD_BASH_EXTRA_DESTRUCTIVE is not a valid pattern ({exc}). "
                "Correct it or unset it, then start the session again."
            ) from None
    return _EXTRA_PATTERN_CACHE[raw]


_SHELL_C_NAMES = {"bash", "sh", "zsh", "dash", "ksh"}


# Invocation flags that take a separate-token operand. Their operand must not
# be mistaken for the script positional that ends the option scan, or a later
# `-c` payload slips through (e.g. `bash -O extglob -c "rm -rf /"`).
_OPERAND_FLAGS = frozenset({"-O", "+O", "--rcfile", "--init-file"})


def _find_shell_c_payload(tokens: list[str], start: int) -> str | None:
    """Return the argument to a `-c` flag after a shell token at tokens[start], or None.

    Handles a combined short-flag group ending in `c` (e.g. `-xc`), an explicit
    `--` end-of-options token before the payload, and option flags that take a
    separate operand (`-O extglob`, `--rcfile FILE`) whose operand would
    otherwise look like the script positional that ends the scan.
    """
    j = start + 1
    n = len(tokens)
    while j < n:
        tok = tokens[j]
        is_c = tok == "-c" or (tok.startswith("-") and not tok.startswith("--") and tok.endswith("c"))
        if is_c:
            k = j + 1
            if k < n and tokens[k] == "--":
                k += 1
            return tokens[k] if k < n else None
        if tok in _OPERAND_FLAGS and j + 1 < n and not tokens[j + 1].startswith("-"):
            j += 2  # skip the flag and its operand
            continue
        if not tok.startswith("-"):
            return None
        j += 1
    return None


# Most distinct `<shell> -c` / `eval` payloads one command may unpack, at all
# depths together. Each `eval` word of an `eval eval eval ...` chain yields one
# more payload, so the scan needs a bound: a command past it is gated without
# more parsing. The command itself and a repeated payload do not count.
_MAX_NESTED_PAYLOADS = 64


def _nested_payloads(command: str) -> list[str] | None:
    """Return the distinct `<shell> -c <payload>` and `eval <args>` bodies in the command.

    None means that the command holds more than `_MAX_NESTED_PAYLOADS` of them.
    """
    tokens = tokenize(command) or []
    payloads: dict[str, None] = {}
    for i, tok in enumerate(tokens):
        if len(payloads) > _MAX_NESTED_PAYLOADS:
            return None
        base = os.path.basename(tok)
        if base in _SHELL_C_NAMES:
            payload = _find_shell_c_payload(tokens, i)
            if payload is not None:
                payloads[payload] = None
        if base == "eval":
            eval_args = tokens[i + 1:]
            # A single argument is the whole code string `eval` runs - pass it
            # through unquoted (it is not "data" quoted inside a larger
            # command). Multiple arguments form their own command line; real
            # `eval` concatenates them with a plain space and re-parses the
            # result as a brand-new command line - the original quoting is
            # already gone by the time eval sees its arguments (the shell's
            # first pass removed it), so eval's own re-parse sees none of it
            # either. Mirror that loss by joining with a plain space rather
            # than re-quoting with shlex.join, which would invent quoting
            # `eval` itself never has and hide a destructive payload inside
            # one individually-quoted operand.
            payload = eval_args[0] if len(eval_args) == 1 else " ".join(eval_args)
            if payload:
                payloads[payload] = None
    return None if len(payloads) > _MAX_NESTED_PAYLOADS else list(payloads)


def _is_flat_destructive(command: str) -> bool:
    """True if the command text itself is destructive (payloads not unpacked)."""
    if _is_git_discard(command):
        return True
    stripped = strip_quoted(command)
    extra = _extra_destructive_pattern()
    if extra is not None and extra.search(stripped):
        return True
    return bool(DESTRUCTIVE_BASH.search(stripped))


def _is_destructive(command: str) -> bool:
    """True if the command, or a `<shell> -c` / `eval` payload within it, is destructive.

    A worklist, not recursion: each distinct payload is scanned once, so a
    chain of `eval` words costs one scan per word (not one per path through
    the chain) and no Python stack. A command that holds more than
    `_MAX_NESTED_PAYLOADS` distinct payloads counts as destructive: the gate
    asks for facts instead of parsing without bound.
    """
    found = {command}  # the command itself and each distinct payload
    pending = [command]
    while pending:
        current = pending.pop()
        if _is_flat_destructive(current):
            return True
        nested = _nested_payloads(current)
        if nested is None:
            return True
        fresh = [p for p in nested if p not in found]
        found.update(fresh)
        if len(found) - 1 > _MAX_NESTED_PAYLOADS:
            return True
        pending.extend(fresh)
    return False


_DISCARD_ARGS = {"checkout": {"--force", "--", "."}, "switch": {"--force", "--discard-changes"}}
_SHELL_PUNCTUATION_CHARS = ";&|\n"


def _split_newlines_quote_aware(command: str) -> list[str]:
    """Split on real newlines, but not on one inside a quoted string.

    A quoted operand may contain a literal newline as data (`"a\\nb"`); that
    newline is not a shell command separator, so it must stay attached to its
    segment for `shlex` to re-parse as part of the quoted token.
    """
    lines: list[str] = []
    current: list[str] = []
    quote: str | None = None
    for ch in command:
        if quote:
            current.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            current.append(ch)
            continue
        if ch == "\n":
            lines.append("".join(current))
            current = []
            continue
        current.append(ch)
    lines.append("".join(current))
    return lines


def _punctuation_aware_tokens(command: str) -> list[list[str]]:
    """Tokenize command into shell-separator-delimited segments, quote-aware.

    Uses `shlex` (not `str.split`) so a quoted operand (`git checkout "-f"`)
    is kept as one token rather than silently dropped, and splits on
    `;`/`&`/`|`/newline so a flag of a later, unrelated command
    (`git checkout x;ls -f`) is not attributed to the checkout.

    A backslash-newline sequence is a shell line continuation, not a
    separator: it is removed so the next line joins the current logical
    command. The remaining newlines are split quote-aware, so one embedded
    inside a quoted operand (data, not a separator) does not split its
    segment apart.
    """
    # shlex.shlex still treats "\n" as a plain whitespace character even when
    # it's listed in punctuation_chars, so it is consumed before it can ever
    # become a punctuation token below. Split on real newlines ourselves
    # first, then let shlex handle ;/&/| within each line.
    command = command.replace("\\\n", "")
    segments: list[list[str]] = []
    for line in _split_newlines_quote_aware(command):
        try:
            lexer = shlex.shlex(line, posix=True, punctuation_chars=_SHELL_PUNCTUATION_CHARS)
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            segments.append(line.split())
            continue
        current: list[str] = []
        for tok in tokens:
            if tok and all(ch in _SHELL_PUNCTUATION_CHARS for ch in tok):
                segments.append(current)
                current = []
            else:
                current.append(tok)
        segments.append(current)
    return [s for s in segments if s]


def _has_discard_checkout_or_switch(tokens: list[str]) -> bool:
    for i in range(len(tokens) - 1):
        sub = tokens[i + 1]
        if os.path.basename(tokens[i]) != "git" or sub not in _DISCARD_ARGS:
            continue
        for arg in tokens[i + 2:]:
            if arg in _DISCARD_ARGS[sub]:
                return True
            if arg.startswith("-") and not arg.startswith("--") and "f" in arg:
                return True
            if (
                sub == "checkout"
                and arg.startswith("--")
                and arg.split("=", 1)[0] not in _CHECKOUT_SAFE_LONG
            ):
                return True
    return False


def _is_git_discard(command: str) -> bool:
    """True if a `git checkout`/`git switch` segment discards working-tree changes.

    Matches git by basename (`/usr/bin/git` counts) and tokenizes with
    `_punctuation_aware_tokens`, so a quoted operand is not stripped out
    before the scan runs.
    """
    for tokens in _punctuation_aware_tokens(command):
        if _has_discard_checkout_or_switch(tokens):
            return True
    return False


def _has_flag(
    args: Sequence[str], letters: str, long: str, shortest: int, value_letter: str = ""
) -> bool:
    """True if an argument before `--` is the flag, in its short or its long form.

    Short: a group such as `-rf` that holds one of `letters`. The text behind
    `value_letter` is the value of that flag, not more letters. Long: a prefix
    of `long` with at least `shortest` characters.
    """
    for arg in args:
        if arg == "--":
            return False
        if arg.startswith("--"):
            if len(arg) >= shortest and long.startswith(arg):
                return True
        elif arg.startswith("-"):
            group = arg.split(value_letter, 1)[0] if value_letter else arg
            if any(letter in group for letter in letters):
                return True
    return False


def is_destructive_call(name: str, args: Sequence[str]) -> bool:
    """True if a call of the program `name` (lower-case basename) destroys files."""
    if name == "rm":
        return _has_flag(args, "rR", "--recursive", 3) and _has_flag(args, "f", "--force", 3)
    if name == "find":
        return "-delete" in args
    if name in ("dd", "gdd"):
        return any(arg.startswith("if=") for arg in args)
    return name == "truncate"


def is_destructive_sql(commands: Sequence[Command], texts: Sequence[str] = ()) -> bool:
    """True if a command is destructive SQL, or an SQL client can read such SQL.

    `texts` are the command texts of the reading: only they show a pipe into a
    subshell, because no record links the two sides of that pipe.
    """
    for command in commands:
        index, _ = peel_words(command.words)
        if " ".join(command.words[index:index + 2]).lower() in ("drop table", "delete from"):
            return True
        if command.coarse and _SQL_RE.search(" ".join(command.words)):
            return True

    calls = [call for name in SQL_CLIENTS for call in invocations(commands, name)]
    if not calls:
        return False
    # `-c'DROP TABLE u'` is one word: cut the flag, or `\b` misses the SQL.
    sql = [
        " ".join(arg[2:] if arg.startswith(("-c", "-e")) else arg for arg in call.args)
        for call in calls
    ]
    has_pipe = any(command.previous for command in commands) or any("|" in t for t in texts)
    for command in commands:
        sql.extend(here_texts(command))
        index, _ = peel_words(command.words)
        words = command.words[index:]
        if has_pipe and words and os.path.basename(words[0]).lower() in ("echo", "printf"):
            sql.append(" ".join(words[1:]))
    return any(_SQL_RE.search(text) for text in sql)


def is_destructive_git(call: GitCall) -> bool:
    """True if a git call destroys uncommitted work, stash entries or remote history."""
    args = call.args
    if call.subcommand == "clean":
        flags: list[str] = []
        words = iter(args)
        for word in words:
            flags.append(word)
            # The next word is an exclude pattern, not a flag. In `-ecache` the
            # pattern is attached, so only a group that ends at its first `e` counts.
            if word == "--exclude" or re.fullmatch(r"-(?!-)[^e]*e", word):
                next(words, None)
        return _has_flag(flags, "f", "--force", 3, "e") and not _has_flag(
            flags, "n", "--dry-run", 4, "e"
        )
    if call.subcommand == "reset":
        return _has_flag(args, "", "--hard", 3)  # `--hard` has no short form
    if call.subcommand in _DISCARD_ARGS:
        return _has_discard_checkout_or_switch(["git", call.subcommand, *args])
    if call.subcommand == "restore":
        staged = _has_flag(args, "S", "--staged", 4, "s")
        worktree = _has_flag(args, "W", "--worktree", 3, "s")
        return worktree or not staged
    if call.subcommand == "stash":
        return args[:1] in (("drop",), ("clear",))
    return call.subcommand == "push" and is_forced_push(call)


CLAUDE_SETTINGS_PATH = re.compile(r"(^|/)\.claude/settings(?:\.[^/]+)?\.json$")

# Working-doc exemptions: paths where the gate's questions ("list importers",
# "public functions affected") are inapplicable, so gating just trains the
# model to fabricate empty answers.
# Temp/scratch segments (tmp, var/folders, session scratchpads) are throwaway
# by definition; gating them produced consecutive-deny retry storms (14x Write
# in one observed session) with zero investigative signal.
_WORKING_DOC_DIR_SEGMENTS = (
    "/docs/dev/project-management/",
    "/docs/dev/tmp/",
    "/.claude/plans/",
    "/.claude/projects/",
    "/.claude/scratch/",
    "/.claude/sessions/",
    "/.claude/cache/",
    "/prds/backlog/",
    "/prds/wip/",
    "/prds/done/",
    "/tmp/",
    "/var/folders/",
    "/scratchpad/",
)

_WORKING_DOC_FILENAMES = frozenset({".gitignore", ".env.example"})

# Extensions for which "public functions/classes affected" is a sensible
# prompt. Anything else gets the consumer/schema variant.
_CODE_EXTENSIONS = (
    ".py", ".pyx",
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".rs", ".go",
    ".java", ".kt", ".scala", ".swift", ".m", ".mm",
    ".rb", ".php",
    ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp",
    ".cs", ".fs", ".vb",
    ".lua", ".ex", ".exs",
    ".dart", ".clj", ".cljs", ".hs", ".erl",
    ".sh", ".bash", ".zsh",
    ".vue", ".svelte",
)


def is_code_file(file_path: str) -> bool:
    """Return True for source-code extensions where 'public functions/classes
    affected' is a sensible question. Default for unknown/no extension is True
    so we keep the stricter prompt by default."""
    if not file_path:
        return True
    name = file_path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if "." not in name:
        return True
    return name.endswith(_CODE_EXTENSIONS)


# --- session-key resolution ---

def _hash_key(prefix: str, value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()
    return f"{prefix}-{digest[:24]}"


def _sanitize_session_key(value: str | None) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    sanitized = re.sub(r"[^a-zA-Z0-9_-]", "_", raw)
    if sanitized and len(sanitized) <= 64:
        return sanitized
    return _hash_key("sid", raw)


def resolve_session_key(data: dict) -> str:
    candidates = [
        data.get("session_id"),
        data.get("sessionId"),
        (data.get("session") or {}).get("id") if isinstance(data.get("session"), dict) else None,
        os.environ.get("CLAUDE_SESSION_ID"),
    ]
    for c in candidates:
        sanitized = _sanitize_session_key(c if isinstance(c, str) else None)
        if sanitized:
            return sanitized

    transcript = data.get("transcript_path") or data.get("transcriptPath") or os.environ.get("CLAUDE_TRANSCRIPT_PATH")
    if isinstance(transcript, str) and transcript.strip():
        return _hash_key("tx", str(Path(transcript.strip()).resolve()))

    project = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    return _hash_key("proj", str(Path(project).resolve()))


# --- state I/O ---

def _state_file(session_key: str) -> Path:
    return STATE_DIR / f"state-{session_key}.json"


@contextlib.contextmanager
def state_lock() -> Iterator[None]:
    """Hold the exclusive lock on the state files. Not reentrant: never nest.

    An OSError of mkdir or open propagates, as in `save_state`. A file system
    that refuses flock leaves the block unlocked.
    """
    if fcntl is None:
        yield
        return
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(STATE_DIR / LOCK_FILE_NAME, "a") as handle:
        with contextlib.suppress(OSError):
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def load_state(state_file: Path) -> dict:
    if not state_file.exists():
        return {"checked": [], "last_active": time.time()}
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    # ValueError: not JSON, or not UTF-8. RecursionError: nesting too deep.
    except (OSError, ValueError, RecursionError):
        return {"checked": [], "last_active": time.time()}
    if not isinstance(state, dict):
        return {"checked": [], "last_active": time.time()}
    last_active = state.get("last_active", 0)
    # The range check is False for NaN, infinity and an integer too big for a float.
    if not (isinstance(last_active, (int, float)) and abs(last_active) <= sys.float_info.max):
        last_active = 0  # A damaged state file counts as expired.
    if time.time() - last_active > SESSION_TIMEOUT_SEC:
        return {"checked": [], "last_active": time.time()}
    if not isinstance(state.get("checked"), list):
        state["checked"] = []
    return state


def _prune_checked(checked: list[str]) -> list[str]:
    if len(checked) <= MAX_CHECKED_ENTRIES:
        return checked
    session_keys = [k for k in checked if k.startswith("__")]
    file_keys = [k for k in checked if not k.startswith("__")]
    capped_session = session_keys[-MAX_SESSION_KEYS:]
    file_slots = max(MAX_CHECKED_ENTRIES - len(capped_session), 0)
    capped_files = file_keys[-file_slots:]
    return capped_session + capped_files


def save_state(state_file: Path, state: dict) -> None:
    """Write the state; an OSError propagates.

    With no saved state the gate would deny each retry with no end, so the
    dispatcher must block the call and name this check.
    """
    state["last_active"] = time.time()
    state["checked"] = _prune_checked(state.get("checked", []))
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=str(STATE_DIR), prefix=state_file.name + ".tmp.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp_path, state_file)
    except OSError:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def mark_checked(state_file: Path, key: str) -> None:
    with state_lock():
        state = load_state(state_file)
        if key not in state["checked"]:
            state["checked"].append(key)
            save_state(state_file, state)


def is_checked(state_file: Path, key: str) -> bool:
    state = load_state(state_file)
    found = key in state["checked"]
    if found and time.time() - state.get("last_active", 0) > READ_HEARTBEAT_SEC:
        with state_lock():
            # Load again: a parallel run can have saved marks since the lookup.
            state = load_state(state_file)
            if key in state["checked"]:
                save_state(state_file, state)
    return found


def _reject_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def is_gateguard_state(path: Path) -> bool:
    """True if path is a regular file that holds gateguard state."""
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_STATE_BYTES:
            return False
        with path.open("rb") as f:
            raw = f.read(MAX_STATE_BYTES + 1)
        if len(raw) > MAX_STATE_BYTES:  # The file grew after lstat.
            return False
        state = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
    except (OSError, ValueError, RecursionError):
        return False
    if not isinstance(state, dict) or not isinstance(state.get("checked"), list):
        return False
    last_active = state.get("last_active")
    if isinstance(last_active, float):
        return math.isfinite(last_active)  # `1e999` parses as infinity.
    return isinstance(last_active, int) and not isinstance(last_active, bool)


def prune_stale_state_files() -> None:
    """Best-effort cleanup of state and leftover temporary files older than 1 hour.

    STATE_DIR can hold files of others, so a `state-*.json` file goes only if it
    holds gateguard state. An interrupted write can leave a temporary file with
    any content, so there the full name decides.
    """
    if not STATE_DIR.exists():
        return
    cutoff = time.time() - SESSION_TIMEOUT_SEC * 2
    try:
        for f in STATE_DIR.iterdir():
            is_tmp = TMP_STATE_NAME.fullmatch(f.name) is not None
            if not is_tmp and not (f.name.startswith("state-") and f.name.endswith(".json")):
                continue
            try:
                info = f.lstat()
                if info.st_mtime >= cutoff:
                    continue
                if is_tmp:
                    if stat.S_ISREG(info.st_mode):
                        f.unlink()
                    continue
                with state_lock():
                    # Check the age again: a parallel run can have saved the file.
                    if f.lstat().st_mtime < cutoff and is_gateguard_state(f):
                        f.unlink()
            except OSError:
                continue
    except OSError:
        return


# --- path / command classification ---

_BIDI_RANGES = ((0x200E, 0x200F), (0x202A, 0x202E), (0x2066, 0x2069))


def sanitize_path(file_path: str | None) -> str:
    """Strip control chars, bidi overrides, and newlines from a path."""
    if not file_path:
        return ""
    out_chars: list[str] = []
    for ch in str(file_path):
        code = ord(ch)
        is_ascii_control = code <= 0x1F or code == 0x7F
        is_bidi = any(lo <= code <= hi for lo, hi in _BIDI_RANGES)
        out_chars.append(" " if (is_ascii_control or is_bidi) else ch)
    return "".join(out_chars).strip()[:500]


def is_claude_settings_path(file_path: str) -> bool:
    normalized = file_path.replace("\\", "/").lower()
    return bool(CLAUDE_SETTINGS_PATH.search(normalized))


def is_working_doc_path(file_path: str) -> bool:
    """Return True for working-doc paths where the gate adds no signal.

    Matches:
    - directory segments listed in _WORKING_DOC_DIR_SEGMENTS (e.g. docs/dev/project-management,
      ~/.claude/plans, prds/{backlog,wip,done})
    - filename extensions listed in _WORKING_DOC_EXTENSIONS (.md, .txt, .rst, ...)
    - exact filenames listed in _WORKING_DOC_FILENAMES (.gitignore, .env.example)

    Substring-only matches do not count: "/docs/dev/project-management.backup/" must not match
    "/docs/dev/project-management/", and "cmd.py" must not match the ".md" extension.
    """
    if not file_path:
        return False
    normalized = file_path.replace("\\", "/")
    name = normalized.rsplit("/", 1)[-1]
    if name in _WORKING_DOC_FILENAMES:
        return True
    if normalized.lower().endswith(_WORKING_DOC_EXTENSIONS):
        return True
    padded = "/" + normalized.lstrip("/")
    return any(seg in padded for seg in _WORKING_DOC_DIR_SEGMENTS)


def _exempt_globs() -> tuple[str, ...]:
    raw = os.environ.get("GATEGUARD_EXEMPT_GLOBS", "")
    return tuple(p.strip() for p in raw.split(",") if p.strip())


def is_exempt_path(file_path: str) -> bool:
    """Return True when GATEGUARD_EXEMPT_GLOBS exempts this path.

    Comma-separated fnmatch patterns matched against the forward-slash form of
    the path, for trees where the gate's questions carry no signal (generated
    code, vendored deps). fnmatch's `*` also crosses directory separators, so
    `*/generated/*` matches at any depth, and fnmatch never raises on a
    malformed pattern, so operator input cannot crash the gate. Unset or empty
    means no exemptions.
    """
    if not file_path:
        return False
    normalized = file_path.replace("\\", "/")
    return any(fnmatch.fnmatch(normalized, pattern) for pattern in _exempt_globs())


def transcript_has_read_of(transcript_path: str, file_path: str, max_bytes: int = 200_000) -> bool:
    """Return True if a prior assistant turn issued a Read tool_use against
    file_path. Scans only the trailing max_bytes of the JSONL to bound latency.

    Treat parse failures as "no match" so a malformed transcript never causes
    a crash in PreToolUse. Cheap pre-filter (bytes-in-line) skips the JSON
    parse for the vast majority of lines."""
    if not transcript_path or not file_path:
        return False
    try:
        size = os.path.getsize(transcript_path)
    except OSError:
        return False
    needle = file_path.encode("utf-8", errors="ignore")
    try:
        with open(transcript_path, "rb") as f:
            if size > max_bytes:
                f.seek(size - max_bytes)
                f.readline()  # discard partial line
            for raw_line in f:
                if not raw_line.strip():
                    continue
                if b'"Read"' not in raw_line or needle not in raw_line:
                    continue
                try:
                    entry = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(entry, dict):
                    continue
                msg = entry.get("message")
                if not isinstance(msg, dict):
                    continue
                content = msg.get("content")
                if not isinstance(content, list):
                    continue
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") != "tool_use" or block.get("name") != "Read":
                        continue
                    inp = block.get("input")
                    if not isinstance(inp, dict):
                        continue
                    if inp.get("file_path") == file_path:
                        return True
    except OSError:
        return False
    return False


# --- gate messages ---

def _msg(*lines: str) -> str:
    return "\n".join(lines)


def edit_gate_msg(file_path: str) -> str:
    safe = sanitize_path(file_path)
    if is_code_file(file_path):
        return _msg(
            "[Fact-Forcing Gate] Present the facts below, then retry the same operation.",
            "",
            f"Before editing {safe}, present these facts:",
            "",
            "1. List ALL files that import/require this file (use `rg -n`)",
            "2. List the public functions/classes affected by this change",
            "3. If this file reads/writes data files, show field names, structure, and date format (use redacted or synthetic values, not raw production data)",
            "",
            "Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial",
        )
    return _msg(
        "[Fact-Forcing Gate] Present the facts below, then retry the same operation.",
        "",
        f"Before editing {safe}, present these facts:",
        "",
        "1. List ALL code or tooling that consumes this file (use `rg -n`)",
        "2. Show the expected fields/structure (or schema reference)",
        "",
        "Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial",
    )


def multiedit_gate_msg(file_paths: list[str]) -> str:
    safe_paths = [sanitize_path(p) for p in file_paths]
    bullets = [f"  - {p}" for p in safe_paths]
    return _msg(
        "[Fact-Forcing Gate] Present the facts below, then retry the same operation.",
        "",
        "Before this MultiEdit batch, present these facts (covering ALL listed files):",
        "",
        *bullets,
        "",
        "1. List ALL files that import/require any of these files (use `rg -n`)",
        "2. List the public functions/classes affected across the batch",
        "3. If any file reads/writes data files, show field names, structure, and date format (use redacted or synthetic values, not raw production data)",
        "",
        "Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial",
    )


def write_gate_msg(file_path: str) -> str:
    safe = sanitize_path(file_path)
    if is_code_file(file_path):
        return _msg(
            "[Fact-Forcing Gate] Present the facts below, then retry the same operation.",
            "",
            f"Before creating {safe}, present these facts:",
            "",
            "1. Name the file(s) and line(s) that will call this new file",
            "2. Confirm no existing file serves the same purpose (use `rg --files`)",
            "3. If this file reads/writes data files, show field names, structure, and date format (use redacted or synthetic values, not raw production data)",
            "",
            "Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial",
        )
    return _msg(
        "[Fact-Forcing Gate] Present the facts below, then retry the same operation.",
        "",
        f"Before creating {safe}, present these facts:",
        "",
        "1. Name the code or tooling that will consume this file",
        "2. Confirm no existing file serves the same purpose (use `rg --files`)",
        "3. Show the expected fields/structure (or schema reference)",
        "",
        "Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial",
    )


def destructive_bash_msg() -> str:
    return _msg(
        "[Fact-Forcing Gate] Present the facts below, then retry the same operation.",
        "",
        "Destructive command detected. Before running, present:",
        "",
        "1. List all files/data this command will modify or delete",
        "2. Write a one-line rollback procedure",
        "",
        "Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial",
    )


def deny(reason: str) -> str:
    return json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    })


# --- main routing ---

TOOL_MAP = {"edit": "Edit", "write": "Write", "multiedit": "MultiEdit", "bash": "Bash"}


def _eval_edit_write(tool: str, tool_input: dict, state_file: Path, transcript_path: str) -> str | None:
    file_path = tool_input.get("file_path") or ""
    if not isinstance(file_path, str):
        return None
    if (
        not file_path
        or is_claude_settings_path(file_path)
        or is_working_doc_path(file_path)
        or is_exempt_path(file_path)
    ):
        return None
    if is_checked(state_file, file_path):
        return None
    # Edit on a file already Read this session: investigation already
    # happened, the gate would just force restating known facts. Mark it
    # checked so we don't re-scan the transcript on subsequent edits.
    if tool == "Edit" and transcript_has_read_of(transcript_path, file_path):
        mark_checked(state_file, file_path)
        return None
    mark_checked(state_file, file_path)
    return deny(edit_gate_msg(file_path) if tool == "Edit" else write_gate_msg(file_path))


def _eval_multiedit(tool_input: dict, state_file: Path, transcript_path: str) -> str | None:
    file_path = tool_input.get("file_path") or ""
    if not isinstance(file_path, str):
        return None
    if (
        not file_path
        or is_claude_settings_path(file_path)
        or is_working_doc_path(file_path)
        or is_exempt_path(file_path)
    ):
        return None
    if is_checked(state_file, file_path):
        return None
    if transcript_has_read_of(transcript_path, file_path):
        mark_checked(state_file, file_path)
        return None
    mark_checked(state_file, file_path)
    return deny(multiedit_gate_msg([file_path]))


def _eval_bash(tool_input: dict, state_file: Path) -> str | None:
    command = tool_input.get("command") or ""
    if not isinstance(command, str):
        return None
    # Read the operator pattern before any verdict: a built-in rule that
    # matches first, or a retry that is already cleared, must not hide an
    # invalid pattern.
    _extra_destructive_pattern()
    if _is_destructive(command):
        # surrogatepass: JSON can carry a lone surrogate, which strict UTF-8 refuses.
        key = (
            "__destructive__"
            + hashlib.sha256(command.encode("utf-8", "surrogatepass")).hexdigest()[:16]
        )
        if is_checked(state_file, key):
            return None
        mark_checked(state_file, key)
        return deny(destructive_bash_msg())
    return None


def evaluate(data: dict) -> str | None:
    """Return a deny-JSON string if the call should be blocked, else None."""
    raw_tool = data.get("tool_name", "") or ""
    if not isinstance(raw_tool, str):
        return None
    tool_input = data.get("tool_input", {}) or {}
    if not isinstance(tool_input, dict):
        return None
    tool = TOOL_MAP.get(raw_tool.lower(), raw_tool)
    session_key = resolve_session_key(data)
    state_file = _state_file(session_key)
    transcript_path = data.get("transcript_path") or data.get("transcriptPath") or ""
    if tool in {"Edit", "Write"}:
        return _eval_edit_write(tool, tool_input, state_file, transcript_path)
    if tool == "MultiEdit":
        return _eval_multiedit(tool_input, state_file, transcript_path)
    if tool == "Bash":
        return _eval_bash(tool_input, state_file)
    return None


def main() -> int:
    # No catch-all: an internal error reaches the dispatcher, which blocks the
    # call. An allow here would turn the gate off with no visible sign.
    prune_stale_state_files()
    data = read_input()
    deny_json = evaluate(data)
    if deny_json is not None:
        sys.stdout.write(deny_json)
    return 0


def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
