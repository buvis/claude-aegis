"""Tests for the state directory of hooks/gateguard_fact_force.py: how
GATEGUARD_STATE_DIR resolves, and which directory a hook run prunes.
"""

import contextlib
import json
import os
import pwd
import signal
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "gateguard_fact_force.py"

sys.path.insert(0, str(HOOKS_DIR))

import gateguard_fact_force


def scrubbed_env(home, state_dir=None) -> dict:
    """The current environment without any GATEGUARD_* name, plus the test's values."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GATEGUARD_")}
    env["HOME"] = str(home)
    if state_dir is not None:
        env["GATEGUARD_STATE_DIR"] = str(state_dir)
    return env


class TestResolveStateDir(unittest.TestCase):
    HOMES = ("/homes/alice", "/homes/bob")

    def resolve(self, state_dir=None, home="/homes/alice") -> Path:
        with mock.patch.dict(os.environ, scrubbed_env(home, state_dir), clear=True):
            return gateguard_fact_force.resolve_state_dir()

    def assertResolves(self, state_dir, expected, home="/homes/alice"):
        with self.subTest(state_dir=state_dir, home=home):
            result = self.resolve(state_dir, home)
            self.assertIsInstance(result, Path)
            self.assertEqual(result, Path(expected))

    # --- unset, empty, blank: the default below the home directory ---

    def test_unset_empty_or_blank_value_resolves_to_the_default_below_home(self):
        for home in self.HOMES:
            for value in (None, "", " ", " \t\n "):
                self.assertResolves(value, f"{home}/.claude/cache/gateguard", home)

    # --- a value: used as given, after strip and home expansion ---

    def test_leading_tilde_expands_to_home(self):
        for home in self.HOMES:
            self.assertResolves("~/x", f"{home}/x", home)
            self.assertResolves("  ~/y/z\n", f"{home}/y/z", home)

    def test_bare_tilde_expands_to_home(self):
        for home in self.HOMES:
            self.assertResolves("~", home, home)

    def test_tilde_with_a_real_user_name_expands_to_the_home_of_that_user(self):
        # HOME is /homes/alice here, so only the user database gives this result.
        me = pwd.getpwuid(os.getuid())
        self.assertResolves(f"~{me.pw_name}/x", f"{me.pw_dir}/x")

    def test_tilde_that_names_no_home_stays_as_text(self):
        for value in ("~no-such-user-gateguard/x", "sub/~/x", "/abs/~/x"):
            self.assertResolves(value, value)

    def test_unknown_user_value_is_kept_without_the_outer_whitespace(self):
        self.assertResolves(" ~no-such-user-gateguard/x\n", "~no-such-user-gateguard/x")

    def test_variable_reference_stays_as_text(self):
        # HOME is set, so an implementation that expands variables changes these.
        for value in ("/a/$HOME/x", "/a/${HOME}/x", "$HOME/x"):
            self.assertResolves(value, value)

    def test_parent_reference_is_not_collapsed(self):
        # If "link" is a symlink, "/a/link/../x" and "/a/x" are different places.
        self.assertResolves("/a/link/../x", "/a/link/../x")

    def test_relative_value_stays_relative(self):
        # "." is a real value: only an empty one counts as unset.
        for value in ("state", "a/b", "../up", "."):
            self.assertResolves(value, value)

    def test_absolute_value_is_kept_without_the_outer_whitespace(self):
        self.assertResolves("/var/gg-one", "/var/gg-one")
        self.assertResolves(" /var/gg two/x\t", "/var/gg two/x")

    # --- a hook run prunes the resolved directory and no other ---

    def run_hook_with_old_state_files(self, state_dir):
        """Run the hook script with an old state file in its working directory
        and one in the default directory. Return which of the two remain."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            work = Path(tmp) / "work"
            in_default = home / ".claude" / "cache" / "gateguard" / "state-foo.json"
            in_work = work / "state-foo.json"
            old = time.time() - 7200
            for path in (in_default, in_work):
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps({"checked": [], "last_active": 1}))
                os.utime(path, (old, old))
            r = subprocess.run(
                [sys.executable, str(HOOK)],
                input=json.dumps({"session_id": "s1", "tool_name": "Read", "tool_input": {}}),
                capture_output=True,
                text=True,
                timeout=10,
                cwd=work,
                env=scrubbed_env(home, state_dir),
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            return {"work": in_work.exists(), "default": in_default.exists()}

    def test_run_with_empty_value_leaves_old_state_file_in_working_directory(self):
        # The pruned file in the default directory proves that the prune ran.
        for value in ("", "  "):
            with self.subTest(value=value):
                remain = self.run_hook_with_old_state_files(value)
                self.assertEqual(remain, {"work": True, "default": False})

    def test_run_with_explicit_working_directory_prunes_it_and_not_the_default(self):
        remain = self.run_hook_with_old_state_files(".")
        self.assertEqual(remain, {"work": False, "default": True})

    def test_run_with_tilde_value_prunes_the_directory_below_home(self):
        remain = self.run_hook_with_old_state_files("~/.claude/cache/gateguard")
        self.assertEqual(remain, {"work": True, "default": False})


# The limits are literals, so a changed constant in the module fails the tests.
SIZE_LIMIT = 1024 * 1024
AGE_LIMIT = 1800 * 2
OLD = AGE_LIMIT + 60
NOT_OLD = AGE_LIMIT - 60

VALID = b'{"checked": [], "last_active": 1}'
TEMP_NAME = "state-foo.json.tmp.abcd_123"
LOCK_NAME = "gateguard.lock"


def padded(size) -> bytes:
    """Valid state of exactly `size` bytes."""
    return VALID.ljust(size)


def with_last_active(literal) -> bytes:
    return b'{"checked": [], "last_active": ' + literal.encode() + b"}"


STATE_CONTENTS = {
    "int last_active": VALID,
    "zero last_active": with_last_active("0"),
    "float last_active": with_last_active("1700000000.25"),
    "recent last_active": with_last_active("99999999999"),
    "entries and an extra key": json.dumps(
        {"checked": ["/a/é.py", "b"], "last_active": 5, "other": None}, ensure_ascii=False
    ).encode("utf-8"),
    "exactly the size limit": padded(SIZE_LIMIT),
}

OTHER_CONTENTS = {
    "unrelated object": b'{"a": 1}',
    "no last_active": b'{"checked": []}',
    "no checked": b'{"last_active": 1}',
    "checked is an object": b'{"checked": {}, "last_active": 1}',
    "checked is text": b'{"checked": "[]", "last_active": 1}',
    "checked is null": b'{"checked": null, "last_active": 1}',
    "last_active is true": with_last_active("true"),
    "last_active is false": with_last_active("false"),
    "last_active is null": with_last_active("null"),
    "last_active is text": with_last_active('"1"'),
    "last_active is NaN": with_last_active("NaN"),
    "last_active is Infinity": with_last_active("Infinity"),
    "last_active is -Infinity": with_last_active("-Infinity"),
    "last_active is 1e999": with_last_active("1e999"),
    "last_active is -1e999": with_last_active("-1e999"),
    "a byte that is not UTF-8": b'{"checked": ["\xff"], "last_active": 1}',
    # json.loads detects UTF-16 in bytes, so only a real UTF-8 decode rejects it.
    "UTF-16": VALID.decode().encode("utf-16"),
    "one byte over the size limit": padded(SIZE_LIMIT + 1),
    "empty file": b"",
    "text that is not JSON": b"my notes\n",
    "cut JSON": VALID[:-1],
    "text after the JSON": VALID + b" x",
    "array": b'["checked", "last_active"]',
    "string": b'"checked last_active"',
    "number": b"1",
    "null": b"null",
    "deeply nested array": b"[" * 200_000 + b"]" * 200_000,
}


class StateFilesCase(unittest.TestCase):
    """Base: a state directory, and a second directory outside of it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state_dir = Path(tmp.name) / "state"
        self.outside = Path(tmp.name) / "outside"
        self.state_dir.mkdir()
        self.outside.mkdir()

    def set_age(self, path, seconds):
        """Age the modification time only, and of a link itself, not its target."""
        now = time.time()
        os.utime(path, (now, now - seconds), follow_symlinks=False)

    def put(self, name, content=VALID, age=OLD) -> Path:
        path = self.state_dir / name
        path.write_bytes(content)
        self.set_age(path, age)
        return path

    def skip_if_root(self):
        if os.geteuid() == 0:
            self.skipTest("root can read a file of mode 000")

    @contextlib.contextmanager
    def assertDoesNotBlock(self, seconds=5):
        """Interrupt the block after `seconds`, and fail even if the code under
        test swallows the exception that interrupts it."""
        fired = []

        def interrupt(signum, _frame):
            fired.append(signum)
            raise AssertionError(f"blocked for {seconds} seconds")

        previous = signal.signal(signal.SIGALRM, interrupt)
        signal.alarm(seconds)
        try:
            yield
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        self.assertEqual(fired, [], f"blocked for {seconds} seconds")


class TestIsGateguardState(StateFilesCase):
    def check(self, path):
        return gateguard_fact_force.is_gateguard_state(path)

    def test_size_limit_is_one_mebibyte(self):
        self.assertEqual(gateguard_fact_force.MAX_STATE_BYTES, SIZE_LIMIT)

    def test_accepts_state_content(self):
        for label, content in STATE_CONTENTS.items():
            with self.subTest(label):
                self.assertIs(self.check(self.put("state-foo.json", content)), True)

    def test_rejects_other_content(self):
        for label, content in OTHER_CONTENTS.items():
            with self.subTest(label):
                self.assertIs(self.check(self.put("state-foo.json", content)), False)

    def test_never_raises_for_extreme_values(self):
        # The parser may accept or refuse these, so only the type is fixed.
        nested = b"[" * 200_000 + b"]" * 200_000
        contents = {
            "nested checked": b'{"checked": ' + nested + b', "last_active": 1}',
            "integer above the float range": with_last_active("1" + "0" * 400),
            "integer with too many digits": with_last_active("1" * 10_000),
        }
        for label, content in contents.items():
            with self.subTest(label):
                self.assertIsInstance(self.check(self.put("state-foo.json", content)), bool)

    def test_rejects_symbolic_link_to_state(self):
        target = self.outside / "state-real.json"
        target.write_bytes(VALID)
        link = self.state_dir / "state-link.json"
        link.symlink_to(target)
        self.assertIs(self.check(target), True)
        self.assertIs(self.check(link), False)

    def test_rejects_directory_and_missing_path(self):
        self.assertIs(self.check(self.state_dir), False)
        self.assertIs(self.check(self.state_dir / "state-none.json"), False)

    def test_rejects_unreadable_file(self):
        self.skip_if_root()
        path = self.put("state-foo.json")
        path.chmod(0)
        self.assertIs(self.check(path), False)

    def test_rejects_named_pipe_without_blocking(self):
        path = self.state_dir / "state-foo.json"
        os.mkfifo(path)
        with self.assertDoesNotBlock():
            self.assertIs(self.check(path), False)

    def test_rejects_huge_file_without_reading_all_of_it(self):
        path = self.put("state-foo.json", b"")
        os.truncate(path, 64 * SIZE_LIMIT)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertIs(self.check(path), False)
        _, peak = tracemalloc.get_traced_memory()
        self.assertLess(peak, 8 * SIZE_LIMIT)

    def test_rejects_file_that_grew_after_the_size_check(self):
        content = padded(64 * SIZE_LIMIT)
        path = self.put("state-foo.json", content)
        real = path.lstat()
        small = SimpleNamespace(st_mode=real.st_mode, st_mtime=real.st_mtime, st_size=0)
        with mock.patch.object(Path, "lstat", return_value=small):
            tracemalloc.start()
            self.addCleanup(tracemalloc.stop)
            self.assertIs(self.check(path), False)
            _, peak = tracemalloc.get_traced_memory()
            with mock.patch.object(gateguard_fact_force, "STATE_DIR", self.state_dir):
                gateguard_fact_force.prune_stale_state_files()
        self.assertLess(peak, 8 * SIZE_LIMIT)
        self.assertEqual(path.read_bytes(), content)


class TestLoadStateTimestamp(StateFilesCase):
    def test_timestamp_that_is_no_finite_number_counts_as_expired(self):
        for literal in ("NaN", "Infinity", "-Infinity", "1e999", "1" + "0" * 400):
            with self.subTest(literal[:12]):
                content = b'{"checked": ["/a.py"], "last_active": %s}' % literal.encode()
                path = self.put("state-foo.json", content, age=0)
                self.assertEqual(gateguard_fact_force.load_state(path)["checked"], [])


class TestPruneDeletesOnlyGateguardState(StateFilesCase):
    def prune(self):
        with mock.patch.object(gateguard_fact_force, "STATE_DIR", self.state_dir):
            self.assertIsNone(gateguard_fact_force.prune_stale_state_files())

    def assertGoes(self, name, content=VALID):
        """The file stays while it is not old, and goes when it is old."""
        path = self.put(name, content, NOT_OLD)
        self.prune()
        self.assertTrue(path.exists(), f"{name!r} is not old and must stay")
        self.set_age(path, OLD)
        self.prune()
        self.assertFalse(path.exists(), f"{name!r} is old and must go")

    def assertStays(self, name, content=VALID):
        """The file stays with its content, old or not."""
        for age in (NOT_OLD, OLD):
            path = self.put(name, content, age)
            self.prune()
            self.assertTrue(path.exists(), f"{name!r} must stay at age {age}")
            self.assertEqual(path.read_bytes(), content)

    # --- state-*.json: the content decides ---

    def test_old_state_goes(self):
        for label, content in STATE_CONTENTS.items():
            with self.subTest(label):
                self.assertGoes("state-foo.json", content)

    def test_old_state_goes_for_every_form_of_session_key(self):
        for key in (
            "0b9f2c1e-1111-4222-8333-444455556666",
            "A-b_9",
            "k" * 64,
            "sid-0123456789abcdef01234567",
        ):
            with self.subTest(key):
                self.assertGoes(f"state-{key}.json")

    def test_state_that_is_not_old_is_not_read(self):
        path = self.put("state-foo.json", age=NOT_OLD)
        with mock.patch.object(gateguard_fact_force, "is_gateguard_state") as check:
            self.prune()
        check.assert_not_called()
        self.assertTrue(path.exists())

    def test_old_file_with_other_content_stays(self):
        for label, content in OTHER_CONTENTS.items():
            with self.subTest(label):
                self.assertStays("state-foo.json", content)

    def test_old_unreadable_state_file_stays(self):
        self.skip_if_root()
        path = self.put("state-foo.json")
        path.chmod(0)
        self.prune()
        self.assertTrue(path.exists())

    def test_valid_state_under_another_name_stays(self):
        for name in (
            "foo.json",
            "session-foo.json",
            "my-state-foo.json",
            "state.json",
            "state-foo.txt",
            "state-foo.json.bak",
            "state-foo.json\n",
        ):
            with self.subTest(name):
                self.assertStays(name)

    def test_old_state_in_a_subdirectory_stays(self):
        (self.state_dir / "sub").mkdir()
        self.assertStays("sub/state-foo.json")
        self.assertStays(f"sub/{TEMP_NAME}")

    # --- leftover temporary files: the whole name decides ---

    def test_old_file_named_by_mkstemp_goes(self):
        for key in ("foo", "A-b_9", "k" * 64):
            with self.subTest(key):
                fd, made = tempfile.mkstemp(dir=self.state_dir, prefix=f"state-{key}.json.tmp.")
                os.close(fd)
                self.assertGoes(Path(made).name, b"")

    def test_old_temporary_file_goes_whatever_it_contains(self):
        for content in (VALID, VALID[:9], b"\xff\x00", padded(SIZE_LIMIT + 1)):
            with self.subTest(content[:12]):
                self.assertGoes(TEMP_NAME, content)

    def test_old_temporary_file_goes_without_a_read(self):
        self.skip_if_root()
        path = self.put(TEMP_NAME)
        path.chmod(0)
        self.prune()
        self.assertFalse(path.exists())

    def test_near_miss_of_a_temporary_name_stays(self):
        for name in (
            "state-foo.json.tmp",
            "state-foo.json.tmp.",
            "state-foo.json.tmp.backup",
            "state-foo.json.tmp.abcdefg",
            "state-foo.json.tmp.abcdefghi",
            "state-foo.json.tmp.ABCDEFGH",
            "state-foo.json.tmp.abcd-fgh",
            "state-foo.json.tmp.abcdefgh.bak",
            "state-foo.json.tmp.abcdefgh\n",
            "state-foo.json-tmp.abcdefgh",
            "state-foo.txt.tmp.abcdefgh",
            "state-.json.tmp.abcdefgh",
            "state-a.b.json.tmp.abcdefgh",
            "state-a b.json.tmp.abcdefgh",
            "state-" + "k" * 65 + ".json.tmp.abcdefgh",
            "my-state-foo.json.tmp.abcdefgh",
            "session-foo.json.tmp.abcdefgh",
            "foo.json.tmp.abcdefgh",
        ):
            with self.subTest(name):
                self.assertStays(name)

    # --- only regular files ---

    def test_old_symbolic_link_and_its_target_stay(self):
        target = self.outside / "state-real.json"
        target.write_bytes(VALID)
        self.set_age(target, OLD)
        for name in ("state-foo.json", TEMP_NAME):
            for age in (NOT_OLD, OLD):
                with self.subTest(name=name, age=age):
                    link = self.state_dir / name
                    link.unlink(missing_ok=True)
                    link.symlink_to(target)
                    self.set_age(link, age)
                    self.prune()
                    self.assertTrue(link.is_symlink())
                    self.assertEqual(target.read_bytes(), VALID)

    def test_old_empty_directory_stays(self):
        for name in ("state-x.json", TEMP_NAME):
            path = self.state_dir / name
            path.mkdir()
            for age in (NOT_OLD, OLD):
                with self.subTest(name=name, age=age):
                    self.set_age(path, age)
                    self.prune()
                    self.assertTrue(path.is_dir())

    def test_old_named_pipe_stays_and_does_not_block_the_run(self):
        for name in ("state-foo.json", TEMP_NAME):
            with self.subTest(name):
                path = self.state_dir / name
                os.mkfifo(path)
                self.set_age(path, OLD)
                with self.assertDoesNotBlock():
                    self.prune()
                self.assertTrue(path.is_fifo())

    # --- the run survives a directory that changes under it ---

    def test_missing_state_directory_is_not_an_error(self):
        self.state_dir.rmdir()
        self.prune()

    def test_file_that_vanishes_before_its_delete_does_not_stop_the_run(self):
        for name in ("state-a.json", "state-b.json"):
            self.put(name)
        # Patch Path: up to Python 3.10 Path.unlink does not look up os.unlink.
        real_unlink = Path.unlink
        calls = []

        def fail_first(path, *args, **kwargs):
            calls.append(path)
            if len(calls) == 1:
                raise FileNotFoundError(path)
            real_unlink(path, *args, **kwargs)

        with mock.patch.object(Path, "unlink", fail_first):
            self.prune()
        self.assertEqual(len(set(os.listdir(self.state_dir)) - {LOCK_NAME}), 1)

    # --- one run over a mixed directory ---

    def test_one_run_removes_all_old_state_and_nothing_else(self):
        for i, content in enumerate(OTHER_CONTENTS.values()):
            self.put(f"state-m{i:02}.json", content)
        self.put("notes.txt")
        self.put("state-new.json", age=NOT_OLD)
        keep = set(os.listdir(self.state_dir))
        for name in ("state-a.json", "state-m05x.json", "state-z.json", TEMP_NAME):
            self.put(name)
        self.prune()
        self.assertEqual(set(os.listdir(self.state_dir)) - {LOCK_NAME}, keep)


@unittest.skipIf(os.geteuid() == 0, "root can write to a read-only directory")
class TestUnwritableStateDirectory(StateFilesCase):
    def assertBlocksAndNamesTheDirectory(self):
        self.addCleanup(self.state_dir.chmod, 0o700)
        self.state_dir.chmod(0o500)
        env = scrubbed_env(self.outside, self.state_dir)
        env.pop("BUVIS_DISABLED_HOOKS", None)
        # The hook passes a file below the temp directory without a state write.
        payload = {
            "session_id": "s1",
            "tool_name": "Write",
            "tool_input": {"file_path": "/no-such-dir/a.py", "content": "x = 1\n"},
        }
        r = subprocess.run(
            [sys.executable, str(HOOKS_DIR / "dispatch.py")],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=10,
            cwd=self.outside,
            env=env,
        )
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(str(self.state_dir), r.stderr)
        self.assertIn("`gateguard_fact_force`", r.stderr)

    def test_blocks_and_names_the_directory_without_a_lock_file(self):
        self.assertBlocksAndNamesTheDirectory()

    def test_blocks_and_names_the_directory_with_a_writable_lock_file(self):
        self.put(LOCK_NAME, b"")
        self.assertBlocksAndNamesTheDirectory()


if __name__ == "__main__":
    unittest.main()
