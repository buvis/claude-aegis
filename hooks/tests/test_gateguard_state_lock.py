"""Tests for the lock of hooks/gateguard_fact_force.py: how it keeps the marks
of parallel runs, and what it covers in the heartbeat and in the pruner.

Sibling of test_gateguard_state.py, split out to keep both files under the
800-line limit. Shares fixtures from that module.
"""

import contextlib
import errno
import fcntl
import json
import os
import subprocess
import sys
import time
import unittest

from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

# This import puts hooks/ on sys.path, so it comes before gateguard_fact_force.
from test_gateguard_state import (
    HOOK,
    HOOKS_DIR,
    LOCK_NAME,
    NOT_OLD,
    OLD,
    TEMP_NAME,
    StateFilesCase,
    scrubbed_env,
)

import gateguard_fact_force

# The tests replace fcntl.flock, and their own probe must not use the replacement.
REAL_FLOCK = fcntl.flock

# Seconds without activity, on both sides of the heartbeat and the timeout.
DUE, NOT_DUE = 60 + 30, 60 - 30
EXPIRED, NOT_EXPIRED = 1800 + 60, 1800 - 60


class LockCase(StateFilesCase):
    """Base: the module uses the state directory of the test."""

    def setUp(self):
        super().setUp()
        self.use_state_dir(self.state_dir)
        self.state_file = self.state_dir / "state-foo.json"
        self.lock_file = self.state_dir / LOCK_NAME

    def use_state_dir(self, path):
        patcher = mock.patch.object(gateguard_fact_force, "STATE_DIR", path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def put_marks(self, checked, idle=0, name="state-foo.json") -> bytes:
        """Write state that was last active `idle` seconds ago. Return its bytes."""
        content = json.dumps({"checked": checked, "last_active": time.time() - idle}).encode()
        self.put(name, content, idle)
        return content

    def marks(self) -> list:
        return json.loads(self.state_file.read_bytes())["checked"]

    def last_active(self) -> float:
        return json.loads(self.state_file.read_bytes())["last_active"]

    def is_locked(self) -> bool:
        """Whether another open handle is refused the lock."""
        with open(self.lock_file, "a") as handle:
            try:
                REAL_FLOCK(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            return False

    @contextlib.contextmanager
    def just_before_the_lock(self, action):
        """Run `action` when the code under test asks for the lock, as another
        process would that held the lock until then."""

        def flock(handle, operation):
            if operation & fcntl.LOCK_EX:
                action()
            return REAL_FLOCK(handle, operation)

        with mock.patch("fcntl.flock", flock), self.assertDoesNotBlock():
            yield

    @contextlib.contextmanager
    def lock_at_each(self, *names, of=os):
        """Watch the functions `names` of `of`. Yield a list that gets, for each
        call, the name of the last path argument and whether the lock is held."""
        seen = []

        def watch(real):
            def call(*args, **kwargs):
                seen.append((Path(args[-1]).name, self.is_locked()))
                return real(*args, **kwargs)

            return call

        with mock.patch.multiple(of, **{name: watch(getattr(of, name)) for name in names}):
            yield seen


class TestParallelMarks(LockCase):
    ROUNDS = 10
    HOOKS = 20

    def start_hook(self, state_dir):
        process = subprocess.Popen(
            [sys.executable, str(HOOK)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=self.outside,
            env=scrubbed_env(self.outside, state_dir),
        )
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def run_hooks_at_the_same_time(self, state_dir, paths):
        # Every process gets its input before the first wait, so they overlap.
        processes = [self.start_hook(state_dir) for _ in paths]
        for process, path in zip(processes, paths):
            payload = {
                "session_id": "s1",
                "tool_name": "Edit",
                "tool_input": {"file_path": path, "old_string": "a", "new_string": "b"},
            }
            process.stdin.write(json.dumps(payload).encode())
            process.stdin.close()
        for process in processes:
            self.assertEqual(process.wait(timeout=60), 0)

    def test_parallel_hooks_of_one_session_keep_every_mark(self):
        for number in range(self.ROUNDS):
            with self.subTest(round=number):
                state_dir = self.outside / f"round-{number}"
                paths = [f"/r{number}/file{i}.py" for i in range(self.HOOKS)]
                self.run_hooks_at_the_same_time(state_dir, paths)
                state = json.loads((state_dir / "state-s1.json").read_bytes())
                self.assertEqual(sorted(state["checked"]), sorted(paths))

    def test_mark_is_recorded_without_fcntl(self):
        with mock.patch.object(gateguard_fact_force, "fcntl", None):
            for target in ("/a/one.py", "/a/two.py"):
                gateguard_fact_force.mark_checked(self.state_file, target)
                self.assertIn(target, self.marks())
        self.assertEqual(self.marks(), ["/a/one.py", "/a/two.py"])
        self.assertFalse(self.lock_file.exists())


class TestWithoutFcntl(LockCase):
    def test_module_loads_where_fcntl_cannot_be_imported(self):
        # None in sys.modules makes "import fcntl" raise ImportError.
        code = (
            "import sys\n"
            "sys.modules['fcntl'] = None\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import gateguard_fact_force\n"
            "print(gateguard_fact_force.fcntl)\n"
        )
        r = subprocess.run(
            [sys.executable, "-c", code, str(HOOKS_DIR)],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=self.outside,
            env=scrubbed_env(self.outside, self.state_dir),
        )
        self.assertEqual((r.returncode, r.stdout), (0, "None\n"), r.stderr)

    def test_due_heartbeat_is_saved_without_fcntl(self):
        self.put_marks(["/a.py", "/b.py"], DUE)
        start = time.time()
        with mock.patch.object(gateguard_fact_force, "fcntl", None):
            self.assertIs(gateguard_fact_force.is_checked(self.state_file, "/b.py"), True)
        self.assertGreaterEqual(self.last_active(), start)
        self.assertEqual(self.marks(), ["/a.py", "/b.py"])
        self.assertFalse(self.lock_file.exists())

    def test_prune_deletes_old_state_without_fcntl(self):
        old = [self.put("state-a.json"), self.put("state-z.json")]
        recent = self.put("state-foo.json", age=NOT_OLD)
        with mock.patch.object(gateguard_fact_force, "fcntl", None):
            self.assertIsNone(gateguard_fact_force.prune_stale_state_files())
        self.assertEqual([path.exists() for path in old], [False, False])
        self.assertTrue(recent.exists())
        self.assertFalse(self.lock_file.exists())


class TestStateLock(LockCase):
    def test_lock_is_held_in_the_block_and_free_after_it(self):
        self.use_state_dir(self.state_dir / "new" / "deep")
        self.lock_file = self.state_dir / "new" / "deep" / LOCK_NAME
        with gateguard_fact_force.state_lock():
            self.assertTrue(self.is_locked())
        self.assertFalse(self.is_locked())

    def test_error_in_the_block_propagates_and_frees_the_lock(self):
        for error in (OSError(errno.ENOSPC, "full"), ValueError("bad")):
            with self.subTest(error=error):
                with self.assertRaises(type(error)) as caught:
                    with gateguard_fact_force.state_lock():
                        raise error
                self.assertIs(caught.exception, error)
                self.assertFalse(self.is_locked())

    def test_error_in_the_block_propagates_when_flock_fails(self):
        refused = OSError(errno.ENOLCK, "no locks")
        for error in (OSError(errno.ENOSPC, "full"), ValueError("bad")):
            with self.subTest(error=error):
                with mock.patch("fcntl.flock", side_effect=refused):
                    with self.assertRaises(type(error)) as caught:
                        with gateguard_fact_force.state_lock():
                            raise error
                self.assertIs(caught.exception, error)

    def test_every_block_closes_its_lock_file(self):
        for flock_fails in (False, True):
            with self.subTest(flock_fails=flock_fails):
                # A kept handle stays open unless the code under test closes it.
                handles = []

                def flock(handle, operation):
                    handles.append(handle)
                    if flock_fails:
                        raise OSError(errno.ENOLCK, "no locks")
                    return REAL_FLOCK(handle, operation)

                before = len(os.listdir("/dev/fd"))
                with mock.patch("fcntl.flock", flock), self.assertDoesNotBlock():
                    for number in range(20):
                        with contextlib.suppress(ValueError):
                            with gateguard_fact_force.state_lock():
                                if number % 2:
                                    raise ValueError("bad")
                self.assertEqual(len(os.listdir("/dev/fd")), before)
                self.assertGreaterEqual(len(handles), 20)

    def test_mark_is_recorded_when_flock_fails(self):
        for number in (errno.ENOLCK, errno.ENOTSUP, errno.EIO):
            with self.subTest(errno=number):
                target = f"/a/{number}.py"
                asked = []

                def fail(handle, operation):
                    asked.append((os.fstat(handle.fileno()).st_ino, operation))
                    raise OSError(number, os.strerror(number))

                with mock.patch("fcntl.flock", fail):
                    gateguard_fact_force.mark_checked(self.state_file, target)
                self.assertIn(target, self.marks())
                # The refused request was an exclusive lock on the lock file.
                self.assertEqual(asked[0], (self.lock_file.stat().st_ino, fcntl.LOCK_EX))

    def assertLockFails(self, error):
        entered = []
        with self.assertRaises(error):
            with gateguard_fact_force.state_lock():
                entered.append(True)
        self.assertEqual(entered, [])
        state_file = self.outside / "state-foo.json"
        with self.assertRaises(error):
            gateguard_fact_force.mark_checked(state_file, "/a.py")
        self.assertFalse(state_file.exists())

    def test_error_of_mkdir_propagates(self):
        # A file in the place of the directory: mkdir fails, before any open.
        blocked = self.outside / "file"
        blocked.write_bytes(b"")
        self.use_state_dir(blocked)
        self.assertLockFails(FileExistsError)

    def test_error_of_open_propagates(self):
        self.lock_file.mkdir()
        self.assertLockFails(IsADirectoryError)


class TestMarkChecked(LockCase):
    def test_mark_keeps_a_mark_written_while_it_waited_for_the_lock(self):
        self.put_marks(["/old.py"])
        with self.just_before_the_lock(lambda: self.put_marks(["/old.py", "/other.py"])):
            gateguard_fact_force.mark_checked(self.state_file, "/mine.py")
        self.assertEqual(self.marks(), ["/old.py", "/other.py", "/mine.py"])

    def test_mark_is_saved_under_the_one_lock_it_takes(self):
        self.put_marks(["/old.py"])
        asked = []
        with self.just_before_the_lock(lambda: asked.append(True)):
            with self.lock_at_each("replace") as saves:
                gateguard_fact_force.mark_checked(self.state_file, "/mine.py")
        self.assertEqual(saves, [("state-foo.json", True)])
        # A second request would mean that the load and the save are apart.
        self.assertEqual(asked, [True])

    def test_new_mark_does_not_revive_expired_marks(self):
        for idle, kept in ((EXPIRED, []), (NOT_EXPIRED, ["/old.py", "/older.py"])):
            with self.subTest(idle=idle):
                self.put_marks(["/old.py", "/older.py"], idle)
                gateguard_fact_force.mark_checked(self.state_file, "/new.py")
                self.assertEqual(self.marks(), [*kept, "/new.py"])

    def test_target_marked_twice_is_recorded_once(self):
        for target in ("/a.py", "/b.py", "/a.py", "/b.py"):
            gateguard_fact_force.mark_checked(self.state_file, target)
        self.assertEqual(self.marks(), ["/a.py", "/b.py"])


class TestLoadState(LockCase):
    def test_expired_state_reads_as_fresh_and_its_file_stays(self):
        for idle, expected in ((EXPIRED, []), (NOT_EXPIRED, ["/a.py", "/b.py"])):
            with self.subTest(idle=idle):
                content = self.put_marks(["/a.py", "/b.py"], idle)
                state = gateguard_fact_force.load_state(self.state_file)
                self.assertEqual(state["checked"], expected)
                self.assertEqual(self.state_file.read_bytes(), content)

    def test_edit_records_its_mark_over_deeply_nested_state(self):
        nested = b"[" * 200_000 + b"]" * 200_000
        contents = {
            "/array.py": nested,
            "/object.py": b'{"checked": ' + nested + b', "last_active": 99999999999}',
        }
        for target, content in contents.items():
            with self.subTest(target):
                self.put("state-foo.json", content, age=0)
                payload = {"session_id": "foo", "tool_name": "Edit"}
                payload["tool_input"] = {"file_path": target, "old_string": "a", "new_string": "b"}
                r = subprocess.run(
                    [sys.executable, str(HOOK)],
                    input=json.dumps(payload),
                    capture_output=True,
                    text=True,
                    timeout=30,
                    cwd=self.outside,
                    env=scrubbed_env(self.outside, self.state_dir),
                )
                self.assertEqual(r.returncode, 0, r.stderr[-500:])
                self.assertEqual(self.marks(), [target])


class TestHeartbeat(LockCase):
    def test_heartbeat_keeps_a_mark_written_before_the_locked_reload(self):
        self.put_marks(["/a.py"], DUE)
        start = time.time()
        with self.just_before_the_lock(lambda: self.put_marks(["/a.py", "/new.py"], DUE)):
            self.assertIs(gateguard_fact_force.is_checked(self.state_file, "/a.py"), True)
        self.assertEqual(self.marks(), ["/a.py", "/new.py"])
        self.assertGreaterEqual(self.last_active(), start)

    def test_due_heartbeat_is_saved_for_every_marked_target(self):
        for key in ("/a.py", "/b.py", "/c.py"):
            with self.subTest(key=key):
                self.put_marks(["/a.py", "/b.py", "/c.py"], DUE)
                start = time.time()
                self.assertIs(gateguard_fact_force.is_checked(self.state_file, key), True)
                self.assertGreaterEqual(self.last_active(), start)
                self.assertEqual(self.marks(), ["/a.py", "/b.py", "/c.py"])

    def test_heartbeat_is_saved_under_the_one_lock_it_takes(self):
        self.put_marks(["/a.py", "/b.py"], DUE)
        asked = []
        with self.just_before_the_lock(lambda: asked.append(True)):
            with self.lock_at_each("replace") as saves:
                self.assertIs(gateguard_fact_force.is_checked(self.state_file, "/b.py"), True)
        self.assertEqual(saves, [("state-foo.json", True)])
        # A second request would mean that the reload and the save are apart.
        self.assertEqual(asked, [True])

    def test_heartbeat_does_not_write_when_the_mark_is_gone_at_the_reload(self):
        self.put_marks(["/a.py"], DUE)
        written = []
        with self.just_before_the_lock(lambda: written.append(self.put_marks(["/new.py"], DUE))):
            # The answer comes from the first lookup.
            self.assertIs(gateguard_fact_force.is_checked(self.state_file, "/a.py"), True)
        self.assertEqual([self.state_file.read_bytes()], written)

    def test_lookup_without_a_due_heartbeat_does_not_lock_or_write(self):
        cases = (
            ("/a.py", NOT_DUE, True),
            ("/b.py", NOT_DUE, True),
            ("/a.p", DUE, False),
            ("/a.py.bak", DUE, False),
            ("", DUE, False),
        )
        for key, idle, expected in cases:
            with self.subTest(key=key, idle=idle):
                content = self.put_marks(["/a.py", "/b.py"], idle)
                self.assertIs(gateguard_fact_force.is_checked(self.state_file, key), expected)
                self.assertEqual(self.state_file.read_bytes(), content)
                self.assertFalse(self.lock_file.exists())


class TestPruneUnderLock(LockCase):
    def test_candidate_replaced_between_the_two_checks_stays(self):
        # Each replacement passes one of the two checks, so both must run again.
        replacements = {
            "fresh valid state": (b'{"checked": ["/new.py"], "last_active": 2}', 0),
            "old foreign content": (b'{"checked": "mine"}', OLD),
        }
        for label, (content, age) in replacements.items():
            with self.subTest(label):
                self.put("state-foo.json")
                other = self.put("state-other.json")
                with self.just_before_the_lock(lambda: self.put("state-foo.json", content, age)):
                    gateguard_fact_force.prune_stale_state_files()
                self.assertTrue(self.state_file.exists())
                self.assertEqual(self.state_file.read_bytes(), content)
                self.assertFalse(other.exists())

    def test_state_file_is_deleted_under_the_one_lock_taken_for_it(self):
        for name in ("state-foo.json", "state-z.json"):
            with self.subTest(name):
                path = self.put(name)
                asked = []
                with self.just_before_the_lock(lambda: asked.append(True)):
                    # Watch Path: up to Python 3.10 it does not look up os.unlink.
                    with self.lock_at_each("unlink", of=Path) as deletes:
                        gateguard_fact_force.prune_stale_state_files()
                self.assertEqual(deletes, [(name, True)])
                # A second request would mean that the check and the delete are apart.
                self.assertEqual(asked, [True])
                self.assertFalse(path.exists())

    def test_lock_file_that_cannot_be_opened_keeps_old_state_and_is_no_error(self):
        self.lock_file.mkdir()
        old = [self.put("state-a.json"), self.put("state-z.json")]
        self.assertIsNone(gateguard_fact_force.prune_stale_state_files())
        self.assertEqual([path.exists() for path in old], [True, True])

    def test_candidate_that_vanishes_before_the_lock_does_not_stop_the_run(self):
        self.put("state-foo.json")
        others = [self.put("state-a.json"), self.put("state-z.json")]
        with self.just_before_the_lock(lambda: self.state_file.unlink(missing_ok=True)):
            gateguard_fact_force.prune_stale_state_files()
        self.assertEqual([path.exists() for path in others], [False, False])

    def test_old_temporary_file_goes_without_the_lock(self):
        path = self.put(TEMP_NAME)
        gateguard_fact_force.prune_stale_state_files()
        self.assertFalse(path.exists())
        self.assertFalse(self.lock_file.exists())

    def test_old_lock_file_is_never_deleted(self):
        self.put(LOCK_NAME, b"")
        inode = self.lock_file.stat().st_ino
        state = self.put("state-foo.json")
        gateguard_fact_force.prune_stale_state_files()
        self.assertFalse(state.exists())
        self.assertEqual(self.lock_file.stat().st_ino, inode)


if __name__ == "__main__":
    unittest.main()
