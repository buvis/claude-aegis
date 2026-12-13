import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
HOOKS_JSON = REPO_ROOT / "hooks" / "hooks.json"
HOOKS_DIR = REPO_ROOT / "hooks"
EXCLUDED_SCRIPTS = {"_common.py"}  # not a hook; tests/ is excluded by directory, not by name


def _load_hooks_json() -> dict:
    return json.loads(HOOKS_JSON.read_text())


def _registered_commands(data: dict) -> list[dict]:
    """Flatten every {type, command, timeout} dict across every matcher
    block of every event in data["hooks"]."""
    commands = []
    for event_blocks in data["hooks"].values():
        for matcher_block in event_blocks:
            commands.extend(matcher_block["hooks"])
    return commands


def test_top_level_hooks_key_present():
    data = _load_hooks_json()
    assert "hooks" in data
    assert "PreToolUse" in data["hooks"]


def test_every_registered_script_exists():
    data = _load_hooks_json()
    for entry in _registered_commands(data):
        command = entry["command"]
        assert "${CLAUDE_PLUGIN_ROOT}/" in command, (
            f"command missing ${{CLAUDE_PLUGIN_ROOT}}/ placeholder: {command!r}"
        )
        relative_path = command.partition("${CLAUDE_PLUGIN_ROOT}/")[2]
        resolved = (REPO_ROOT / relative_path).resolve()
        assert resolved.is_relative_to(HOOKS_DIR), (
            f"command script resolves outside hooks/: {command!r}"
        )
        assert resolved.is_file(), f"dangling command script: {command!r}"


def test_every_hook_script_is_registered():
    data = _load_hooks_json()
    registered_paths = {
        entry["command"].partition("${CLAUDE_PLUGIN_ROOT}/")[2]
        for entry in _registered_commands(data)
    }
    scripts = [
        p.name
        for p in HOOKS_DIR.glob("*.py")
        if p.name not in EXCLUDED_SCRIPTS
    ]
    for script in scripts:
        assert any(
            Path(path).name == script for path in registered_paths
        ), f"unregistered hook script: {script}"


def test_every_entry_has_type_and_numeric_timeout():
    data = _load_hooks_json()
    for entry in _registered_commands(data):
        assert entry.get("type") == "command", (
            f"entry missing type=command: {entry}"
        )
        timeout = entry.get("timeout")
        assert isinstance(timeout, int) and not isinstance(timeout, bool), (
            f"entry missing numeric timeout: {entry}"
        )
