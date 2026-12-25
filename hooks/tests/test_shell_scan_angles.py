import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

from test_shell_scan import _command, _is_parsed, _ScanTestCase
from test_shell_scan_coarse import _coarse


class TestEscapedAngleInCoarseText(_ScanTestCase):
    """The open quote at the end of each text makes the reading coarse."""

    def test_command_after_an_escaped_angle_and_ampersand_is_kept(self):
        for angle in "<>":
            self.assert_scans(
                [
                    (f'c\\{angle}&a; "', _coarse("c"), _coarse("a", operator="&")),
                    (
                        f'x 1 \\{angle}&rm -rf y; b "',
                        _coarse("x", "1"),
                        _coarse("rm", "-rf", "y", operator="&"),
                        _coarse("b", operator=";"),
                    ),
                    # The digits are an argument, not a file descriptor.
                    (f'a 2\\{angle}&b "', _coarse("a", "2"), _coarse("b", operator="&")),
                    (f'a \\{angle}&& b "', _coarse("a"), _coarse("b", operator="&&")),
                ]
            )

    def test_command_after_an_escaped_angle_and_pipe_is_kept(self):
        for angle in "<>":
            self.assert_scans(
                [
                    (f'x \\{angle}|c; "', _coarse("x"), _coarse("c", operator="|", previous=0)),
                    (
                        f'a; b\\{angle}|git push --force "',
                        _coarse("a"),
                        _coarse("b", operator=";"),
                        _coarse("git", "push", "--force", operator="|", previous=1),
                    ),
                    (f'a \\{angle}|| b "', _coarse("a"), _coarse("b", operator="||")),
                ]
            )

    def test_escaped_angle_is_a_blank_and_not_a_redirect(self):
        for angle in "<>":
            self.assert_scans(
                [
                    (f'a \\{angle}b c "', _coarse("a", "b", "c")),
                    (f'a b\\{angle}c "', _coarse("a", "b", "c")),
                    (f'a \\{angle}b \\{angle}c "', _coarse("a", "b", "c")),
                    (f'a \\{angle}(b "', _coarse("a"), _coarse("b", operator="(")),
                    (f'\\{angle} "',),
                ]
            )

    def test_only_the_escaped_angle_of_a_pair_is_blanked(self):
        for angle in "<>":
            self.assert_scans(
                [
                    (f'a \\{angle}{angle}f b "', _coarse("a", "b", to=[(angle, "f")])),
                    (f'a {angle}f \\{angle}b "', _coarse("a", "b", to=[(angle, "f")])),
                ]
            )

    def test_escaped_backslash_is_a_pair_so_the_redirect_after_it_is_real(self):
        for operator in (">", "<", ">&", ">|", "<&"):
            redirect = _coarse("a", "b", to=[(operator, "f")])
            self.assert_scans(
                [
                    (f'a \\\\{operator}f b "', redirect),
                    (f'a \\\\\\\\{operator}f b "', redirect),
                ]
            )
        self.assert_scans(
            [
                (r'a \\\>f b "', _coarse("a", "f", "b")),
                (r'a \\\>&b "', _coarse("a"), _coarse("b", operator="&")),
                (r'a \\\>|b "', _coarse("a"), _coarse("b", operator="|", previous=0)),
            ]
        )

    def test_backslash_before_another_character_keeps_the_redirect_after_it(self):
        self.assert_scans(
            [
                (r'a \">f b "', _coarse("a", "b", to=[(">", "f")])),
                (r'a \ >f b "', _coarse("a", "b", to=[(">", "f")])),
                (r'a \x>&f b "', _coarse("a", "x", "b", to=[(">&", "f")])),
            ]
        )

    def test_line_continuations_are_joined_before_the_escape_is_read(self):
        self.assert_scans(
            [
                ('c\\>\\\n&a; "', _coarse("c"), _coarse("a", operator="&")),
                ('x \\>\\\n|c; "', _coarse("x"), _coarse("c", operator="|", previous=0)),
                # The backslash escapes the newline here, not the angle.
                ('a \\\n>f b "', _coarse("a", "b", to=[(">", "f")])),
            ]
        )

    def test_escaped_separator_still_splits_the_coarse_text(self):
        """Only an escaped angle is blanked, not an escaped separator."""
        self.assert_scans(
            [
                (r'a \; rm y "', _coarse("a"), _coarse("rm", "y", operator=";")),
                (r'a \& rm y "', _coarse("a"), _coarse("rm", "y", operator="&")),
                (r'a \| rm y "', _coarse("a"), _coarse("rm", "y", operator="|", previous=0)),
            ]
        )

    def test_escaped_angle_is_blanked_whatever_makes_the_text_coarse(self):
        self.assert_scans(
            [
                (
                    r"a $(b \>&rm y",
                    _coarse("a"),
                    _coarse("b", operator="$("),
                    _coarse("rm", "y", operator="&"),
                ),
                (r"a 'b\>&rm y", _coarse("a", "b"), _coarse("rm", "y", operator="&")),
            ]
        )

    def test_every_escaped_angle_is_blanked(self):
        self.assert_scans(
            [
                (r'a \>\>&rm y "', _coarse("a"), _coarse("rm", "y", operator="&")),
                (r'a \<\>|rm y "', _coarse("a"), _coarse("rm", "y", operator="|", previous=0)),
                (
                    r'a \>b \>c \>&rm y "',
                    _coarse("a", "b", "c"),
                    _coarse("rm", "y", operator="&"),
                ),
            ]
        )

    def test_angle_after_five_backslashes_is_escaped(self):
        self.assert_scans(
            [(r'a \\\\\>&rm y "', _coarse("a"), _coarse("rm", "y", operator="&"))]
        )

    def test_quoted_hash_before_a_backslash_does_not_change_the_escape(self):
        self.assert_scans(
            [
                (
                    r'a "x #" \>&rm y "',
                    _coarse("a", "x", "#"),
                    _coarse("rm", "y", operator="&"),
                ),
                # A line that may end in a comment is not joined to the next one.
                # The backslash escapes the newline, so the redirect is real.
                (
                    'a "x #" \\\n>f b "',
                    _coarse("a", "x", "#"),
                    _coarse("b", operator="\n", to=[(">", "f")]),
                ),
            ]
        )

    def test_closed_text_with_an_escaped_angle_is_read_exactly(self):
        self.assert_scans(
            [
                (r"c\>&a", _command("c>", quoted=(True,)), _command("a", operator="&")),
                (
                    r"x \>|c",
                    _command("x", ">", quoted=(False, True)),
                    _command("c", operator="|", previous=0),
                ),
            ]
        )
        for text in (r"c\>&a", r"x \>|c", r"a \<b", r"a \\>f b"):
            with self.subTest(command=text):
                self.assertIs(_is_parsed(text), True)
                self.assertIs(_is_parsed(text + ' "'), False)


if __name__ == "__main__":
    unittest.main()
