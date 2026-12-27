"""Hook flag helpers: dry-run preview and per-hook disable switches.

Stdlib only. Python 3.10+. Safe to import from any PreToolUse hook script
shipped by this plugin.
"""

import os
import sys
from typing import Any, NoReturn

BUVIS_HOOK_DRY_RUN = "BUVIS_HOOK_DRY_RUN"
BUVIS_DISABLED_HOOKS = "BUVIS_DISABLED_HOOKS"
PREVIEW_LIMIT = 200


def is_dry_run() -> bool:
    """True if BUVIS_HOOK_DRY_RUN is set to any non-empty (after strip) value."""
    return os.environ.get(BUVIS_HOOK_DRY_RUN, "").strip() != ""


def disabled_hooks() -> set[str]:
    """Parse BUVIS_DISABLED_HOOKS into a set of hook ids."""
    raw = os.environ.get(BUVIS_DISABLED_HOOKS, "")
    return {item.strip() for item in raw.split(",") if item.strip()}


def is_disabled(hook_id: str) -> bool:
    """True if hook_id is listed in BUVIS_DISABLED_HOOKS; warns on stderr."""
    if hook_id in disabled_hooks():
        print(
            f"[HookDisabled] {hook_id} is disabled via {BUVIS_DISABLED_HOOKS}",
            file=sys.stderr,
        )
        return True
    return False


def shorten(text: str) -> str:
    """Cut text to PREVIEW_LIMIT characters, noting the full length."""
    if len(text) <= PREVIEW_LIMIT:
        return text
    return f"{text[:PREVIEW_LIMIT]}... ({len(text)} characters)"


def emit(
    decision: str, reason: str, *, hook_id: str, ctx: dict[str, Any]
) -> NoReturn:
    """Apply a hook decision, honoring dry-run preview mode.

    decision: "block" blocks (exit 2); anything else allows (exit 0).
    In dry-run mode, never blocks: prints a preview line and exits 0.
    The preview shows the first line of the reason and at most 200 characters
    of the target, then "... (<n> characters)".
    """
    if is_dry_run():
        action = "block" if decision == "block" else "allow"
        first_line = reason.split("\n", 1)[0]
        target = shorten(str(ctx.get("target", "")))
        print(
            f"[DryRun] {hook_id} would {action}: {first_line} "
            f"(tool={ctx.get('tool', '')}, target={target})",
            file=sys.stderr,
        )
        sys.exit(0)
    if decision == "block":
        print(reason, file=sys.stderr)
        sys.exit(2)
    sys.exit(0)
