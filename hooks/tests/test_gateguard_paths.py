"""Tests for the path exemptions of hooks/gateguard_fact_force.py: a path is
exempt for the place it points to, not for the text it holds.

Sibling of test_gateguard_fact_force.py, split out to keep both files under the
800-line limit. Shares fixtures from that module.
"""

import itertools
import json
import os
import subprocess
import sys
import unittest

from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_gateguard_fact_force import (
    _SESSION_ENV,
    HOOK,
    GateGuardTestCase,
    _load_gateguard_module,
)

FIXED_ROOTS = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")
HOME = "/home/u"
PROJECT = "/work/team/proj"


class PathCase(GateGuardTestCase):
    """Base: the hook runs in-process, with an environment the test controls."""

    def setUp(self):
        super().setUp()
        env_patch = mock.patch.dict(os.environ)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        for name in list(os.environ):
            if name.startswith("GATEGUARD_") or name in _SESSION_ENV or name == "TMPDIR":
                del os.environ[name]
        os.environ["GATEGUARD_STATE_DIR"] = str(self.state_dir)
        os.environ["HOME"] = HOME
        os.environ["CLAUDE_PROJECT_DIR"] = PROJECT
        path_patch = mock.patch.object(sys, "path", [str(HOOK.parent), *sys.path])
        path_patch.start()
        self.addCleanup(path_patch.stop)
        # Load last: the hook binds STATE_DIR at import time.
        self.module = _load_gateguard_module()
        self.sessions = (f"p{number}" for number in itertools.count())

    def attempt(self, path, tool="Edit", session=None):
        """Edit `path`, by default as the first edit of a new session."""
        payload = self.edit(path, session=session or next(self.sessions), tool=tool)
        return subprocess.CompletedProcess([], *self.module.run(payload))

    def assertGated(self, *paths):
        for path in paths:
            with self.subTest(gated=path):
                self.assertDenied(self.attempt(path))

    def assertExempt(self, *paths):
        for path in paths:
            with self.subTest(exempt=path):
                self.assertAllowed(self.attempt(path))


class TestTempPathIsAPlace(PathCase):
    def test_path_in_a_temp_root_or_working_doc_directory_is_exempt(self):
        self.assertExempt(
            "/tmp/a.py",
            "/tmp/x/y/b.py",
            "/private/tmp/a.py",
            "/var/folders/x/a.py",
            "/private/var/folders/x/a.py",
            "/repo/docs/dev/tmp/a.py",
            "/repo/scratchpad/a.py",
        )

    def test_repository_folder_named_like_a_temp_root_is_gated(self):
        self.assertGated(
            "/repo/tmp/a.py",
            "/repo/private/tmp/a.py",
            "/repo/var/folders/x/a.py",
            "/repo/private/var/folders/x/a.py",
        )

    def test_relative_path_that_names_a_temp_folder_is_gated(self):
        self.assertGated("tmp/a.py", "./tmp/a.py", "../tmp/a.py", "var/folders/x/a.py")

    def test_directory_that_only_shares_a_prefix_with_a_temp_root_is_gated(self):
        self.assertGated("/tmpfiles/a.py", "/tmp.py", "/private/tmp2/a.py", "/var/folders2/a.py")

    def test_dot_dot_path_that_leaves_an_exempt_directory_is_gated(self):
        self.assertGated(
            "/tmp/../repo/src/a.py",
            "/repo/tmp/../src/a.py",
            "/private/var/folders/x/../../../../repo/src/a.py",
            "/repo/docs/dev/tmp/../../../src/a.py",
            "/repo/scratchpad/../src/a.py",
            "\\tmp\\..\\repo\\src\\a.py",
        )

    def test_path_that_ends_in_an_exempt_directory_is_exempt_in_any_spelling(self):
        self.assertExempt(
            "/repo/../tmp/a.py",
            "/tmp/x/../a.py",
            "//tmp/a.py",
            "///tmp//a.py",
            "\\tmp\\a.py",
            "/repo/src/../docs/dev/tmp/a.py",
        )

    def test_every_edit_tool_uses_the_real_place(self):
        for tool in ("Edit", "Write", "MultiEdit"):
            with self.subTest(tool=tool):
                self.assertDenied(self.attempt("/tmp/../repo/src/a.py", tool))
                self.assertDenied(self.attempt("/repo/tmp/a.py", tool))
                self.assertAllowed(self.attempt("/tmp/a.py", tool))

    def test_claude_settings_exemption_uses_the_real_place(self):
        self.assertExempt("/repo/.claude/x/../settings.json", "/repo/.CLAUDE/x/../Settings.json")
        self.assertGated("/repo/.claude/../settings.json", "/repo/.claude/settings.json/../../a.py")

    def test_operator_globs_match_the_real_place(self):
        os.environ["GATEGUARD_EXEMPT_GLOBS"] = "*/generated/*,/repo/vendor/*"
        self.module = _load_gateguard_module()
        self.assertExempt(
            "/repo/generated/a.py",
            "/repo/src/../generated/a.py",
            "/repo/vendor/a.py",
            "/repo//vendor/a.py",
        )
        self.assertGated(
            "/repo/generated/../src/a.py",
            "/repo/vendor/../src/a.py",
            "/repo/vendored/a.py",
        )

    def test_relative_working_doc_path_is_exempt(self):
        self.assertExempt(
            "scratchpad/a.py",
            "docs/dev/tmp/a.py",
            "prds/wip/a.py",
            "./scratchpad/a.py",
            "src/../prds/wip/a.py",
        )
        self.assertGated(
            "myscratchpad/a.py",
            "docs/dev/tmp2/a.py",
            "prds/wip2/a.py",
            "scratchpad/../src/a.py",
        )

    def test_deny_message_and_state_key_keep_the_path_as_given(self):
        for number, given in enumerate(("/tmp/../repo/src/a.py", "/repo//src/./b.py")):
            with self.subTest(given):
                session = f"raw{number}"
                self.assertDenied(self.attempt(given, session=session), contains=[given])
                state = json.loads((self.state_dir / f"state-{session}.json").read_bytes())
                self.assertEqual(state["checked"], [given])
                self.assertAllowed(self.attempt(given, session=session))

    def test_normalized_path_is_absolute_only_when_the_given_path_is(self):
        cases = {
            "": "",
            "/": "/",
            "/tmp/a.py": "/tmp/a.py",
            "/tmp/": "/tmp",
            "tmp/a.py": "tmp/a.py",
            "../tmp/a.py": "../tmp/a.py",
            "/tmp/../repo/./src//a.py": "/repo/src/a.py",
            "/../../repo/a.py": "/repo/a.py",
            "//tmp/a.py": "/tmp/a.py",
            "///tmp/a.py": "/tmp/a.py",
            "\\\\tmp\\x\\..\\a.py": "/tmp/a.py",
            "C:\\repo\\a.py": "C:/repo/a.py",
        }
        for given, expected in cases.items():
            with self.subTest(given=given):
                self.assertEqual(self.module._normalize_path(given), expected)


class TestTmpdirValue(PathCase):
    def assertTmpdirAdds(self, tmpdir, root):
        os.environ["TMPDIR"] = tmpdir
        self.assertEqual(self.module.temp_roots(), (*FIXED_ROOTS, root))

    def assertTmpdirIgnored(self, tmpdir, *paths):
        with self.subTest(tmpdir=tmpdir):
            os.environ["TMPDIR"] = tmpdir
            self.assertEqual(self.module.temp_roots(), FIXED_ROOTS)
            self.assertGated(*paths)
            self.assertExempt("/tmp/a.py")

    def test_valid_directory_exempts_the_paths_below_it(self):
        for tmpdir, root in (
            ("/scratch/u/T", "/scratch/u/T/"),
            ("/scratch/u/T/", "/scratch/u/T/"),
            ("//scratch/x/../v/S//", "/scratch/v/S/"),
        ):
            with self.subTest(tmpdir=tmpdir):
                self.assertTmpdirAdds(tmpdir, root)
                self.assertExempt(f"{root}a.py", f"{root}x/b.py", "/tmp/a.py")
                self.assertGated(
                    f"{root[:-1]}2/a.py",
                    f"{root}../a.py",
                    f"/repo{root}a.py",
                    "/repo/src/a.py",
                )

    def test_unset_variable_adds_no_root(self):
        self.assertEqual(self.module.temp_roots(), FIXED_ROOTS)
        self.assertGated("/scratch/u/T/a.py", "/repo/src/a.py")

    def test_root_directory_exempts_nothing(self):
        for tmpdir in ("/", "//", "/x/.."):
            self.assertTmpdirIgnored(tmpdir, "/repo/src/a.py", "/a.py")

    def test_empty_value_exempts_nothing(self):
        self.assertTmpdirIgnored("", "/repo/src/a.py", "/a.py", "a.py")

    def test_relative_path_exempts_nothing(self):
        for tmpdir in ("T", "./T", "x/T"):
            name = tmpdir.removeprefix("./")
            self.assertTmpdirIgnored(tmpdir, f"{name}/a.py", f"/{name}/a.py")

    def test_home_directory_exempts_nothing(self):
        for home, tmpdir in (
            ("/home/u", "/home/u"),
            ("/home/u", "/home/u/"),
            ("/home/v/", "/home/v"),
            ("/home/v", "/home/x/../v"),
        ):
            os.environ["HOME"] = home
            self.assertTmpdirIgnored(tmpdir, f"{home}/a.py", f"{home}/src/b.py")

    def test_directory_below_the_home_directory_is_valid(self):
        self.assertTmpdirAdds("/home/u/T", "/home/u/T/")
        self.assertExempt("/home/u/T/a.py")
        self.assertGated("/home/u/a.py")

    def test_project_directory_or_its_parent_exempts_nothing(self):
        for project, tmpdir in (
            (PROJECT, PROJECT),
            (PROJECT, "/work/team"),
            (PROJECT, "/work/"),
            ("/srv/x/../app/", "/srv/app"),
            ("/srv/app", "/srv/x/.."),
        ):
            os.environ["CLAUDE_PROJECT_DIR"] = project
            self.assertTmpdirIgnored(tmpdir, f"{project}/a.py", f"{project}/src/b.py")

    def test_directory_that_does_not_hold_the_project_is_valid(self):
        # A text prefix of the project path, a sibling, and a directory inside it.
        for tmpdir in ("/work/te", "/work/team/proj2", "/work/team/proj/build"):
            with self.subTest(tmpdir=tmpdir):
                self.assertTmpdirAdds(tmpdir, f"{tmpdir}/")
                self.assertExempt(f"{tmpdir}/a.py")
                self.assertGated("/work/team/proj/a.py")

    def test_working_directory_is_the_project_without_the_project_variable(self):
        del os.environ["CLAUDE_PROJECT_DIR"]
        for cwd, parent, other in (
            ("/work/team/proj", "/work/team", "/srv"),
            ("/srv/app", "/srv", "/work/team"),
        ):
            with self.subTest(cwd=cwd), mock.patch("os.getcwd", return_value=cwd):
                self.assertTmpdirIgnored(cwd, f"{cwd}/a.py")
                self.assertTmpdirIgnored(parent, f"{cwd}/a.py")
                self.assertTmpdirAdds(other, f"{other}/")

    def test_working_directory_is_the_project_with_an_empty_project_variable(self):
        os.environ["CLAUDE_PROJECT_DIR"] = ""
        for cwd, parent, other in (
            ("/work/team/proj", "/work/team", "/srv"),
            ("/srv/app", "/srv", "/work/team"),
        ):
            with self.subTest(cwd=cwd), mock.patch("os.getcwd", return_value=cwd):
                self.assertTmpdirIgnored(cwd, f"{cwd}/a.py")
                self.assertTmpdirIgnored(parent, f"{cwd}/a.py")
                self.assertTmpdirAdds(other, f"{other}/")

    def test_valid_directory_is_a_root_without_the_home_variable(self):
        del os.environ["HOME"]
        for tmpdir in ("/scratch/u/T", "/scratch/v/S"):
            with self.subTest(tmpdir=tmpdir):
                self.assertTmpdirAdds(tmpdir, f"{tmpdir}/")
                self.assertExempt(f"{tmpdir}/a.py")
                self.assertGated(f"{tmpdir}2/a.py", "/repo/src/a.py")

    def test_project_variable_wins_over_the_working_directory(self):
        with mock.patch("os.getcwd", return_value="/srv/app"):
            self.assertTmpdirIgnored("/work/team", f"{PROJECT}/a.py")
            self.assertTmpdirAdds("/srv", "/srv/")


if __name__ == "__main__":
    unittest.main()
