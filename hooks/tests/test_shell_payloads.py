"""Tests for the positions in which read_commands must find a payload."""

import shlex
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import shell_parse

# The module, not the class: an imported TestCase would run here again.
import test_shell_read


class TestReadCommandsPayloadPositions(unittest.TestCase):
    assert_payload = test_shell_read.TestReadCommands.assert_payload
    assert_no_payload = test_shell_read.TestReadCommands.assert_no_payload

    def assert_texts(self, rows: list[tuple[str, ...]]) -> None:
        """Each row is the texts of its first text; the last one is `rm x`."""
        for texts in rows:
            with self.subTest(text=texts[0]):
                reading = shell_parse.read_commands(texts[0])
                self.assertEqual(reading.texts, texts)
                self.assertIs(reading.truncated, False)
                last = len(reading.commands) - 1
                self.assertEqual(
                    shell_parse.invocations(reading.commands, "rm"),
                    (("rm", ("x",), last),),
                )

    def test_every_payload_source_is_read_inside_a_payload(self) -> None:
        self.assert_texts(
            [
                ("bash -c \"echo 'rm x' | sh\"", "echo 'rm x' | sh", "rm x"),
                ("eval \"su -c 'rm x'\"", "su -c 'rm x'", "rm x"),
                ("eval \"bash <<< 'rm x'\"", "bash <<< 'rm x'", "rm x"),
                ("bash -c \"ssh host 'rm x'\"", "ssh host 'rm x'", "rm x"),
                # The pipe is not at the start of the payload.
                ("bash -c \"ls; echo 'rm x' | sh\"", "ls; echo 'rm x' | sh", "rm x"),
            ]
        )

    def test_twelve_nested_levels_are_read(self) -> None:
        levels = ["rm x"]
        for _ in range(12):
            levels.append(f"bash -c {shlex.quote(levels[-1])}")
        # The limit counts the payloads, not the outermost text.
        self.assertLess(sum(map(len, levels[:-1])), 1_000_000)
        reading = shell_parse.read_commands(levels[-1])
        self.assertIs(reading.truncated, False)
        # Sizes first, because a diff of the texts themselves is very slow.
        self.assertEqual(
            [len(text) for text in reading.texts],
            [len(level) for level in reversed(levels)],
        )
        self.assertTrue(reading.texts == tuple(reversed(levels)), "texts differ")
        self.assertEqual(
            shell_parse.invocations(reading.commands, "rm"), (("rm", ("x",), 12),)
        )

    def test_payload_of_a_coarse_text_is_read(self) -> None:
        text = 'eval rm x; echo "a'
        reading = shell_parse.read_commands(text)
        self.assertEqual(reading.texts, (text, "rm x"))
        self.assertIs(reading.truncated, False)
        self.assertEqual(reading.commands[-1].words, ("rm", "x"))
        self.assertIs(reading.commands[-1].coarse, False)

    def test_call_after_any_operator_is_read(self) -> None:
        self.assert_payload(
            [
                "ls\nbash -c 'rm x'",
                "ls || bash -c 'rm x'",
                "ls & bash -c 'rm x'",
                "(bash -c 'rm x')",
                "{ bash -c 'rm x'; }",
                "echo `bash -c 'rm x'`",
            ]
        )

    def test_c_flag_is_found_in_a_group_and_after_other_flags(self) -> None:
        self.assert_payload(
            [
                "bash -lc 'rm x'",
                "bash -ec 'rm x'",
                "bash -l -c 'rm x'",
                "bash --login -c 'rm x'",
                # A word that starts with `-` is not the operand of a flag.
                "bash -O -c 'rm x'",
                "bash --rcfile -c 'rm x'",
                "bash -o pipefail -c 'rm x'",
                "bash -eo pipefail -c 'rm x'",
                "bash -eO extglob -c 'rm x'",
                "bash +o posix -c 'rm x'",
                "bash +eo posix -c 'rm x'",
                "bash +x -c 'rm x'",
                # o and O take the next word from any place in the group.
                "bash -euoc pipefail 'rm x'",
                "bash -oe pipefail -c 'rm x'",
                "bash -Oe extglob -c 'rm x'",
                "bash +oe posix -c 'rm x'",
            ]
        )

    def test_flags_between_the_c_flag_and_its_argument_are_skipped(self) -> None:
        self.assert_payload(
            [
                "bash -cx 'rm x'",
                "bash -c -x 'rm x'",
                "bash -c +x 'rm x'",
                "bash -c -x -- 'rm x'",
                "bash -c -o pipefail 'rm x'",
                "bash -c +O extglob 'rm x'",
                "bash -c --rcfile f 'rm x'",
                "bash -co pipefail 'rm x'",
                "bash -c -oe pipefail 'rm x'",
                "bash -cx 'rm x' name 'rm y'",
            ]
        )

    def test_word_after_a_double_dash_is_the_argument_of_the_c_flag(self) -> None:
        text = "bash -c -- '-x' 'rm x'"
        self.assertEqual(shell_parse.read_commands(text).texts, (text, "-x"))

    def test_c_flag_with_only_flags_after_it_has_no_payload(self) -> None:
        self.assert_no_payload(["bash -c -x", "bash -c -o pipefail", "bash -c --"])

    def test_c_flag_after_a_script_name_is_not_read(self) -> None:
        self.assert_no_payload(
            [
                "bash script.sh -c x",
                "bash +x script.sh -c x",
                "bash -o pipefail script.sh -c x",
                "bash -eo pipefail script.sh -cx x",
                "bash -o pipefail 'rm x'",
                "bash -oe pipefail 'rm x'",
                "bash -oe pipefail script.sh -c x",
            ]
        )

    def test_c_flag_of_su_is_found_in_a_group(self) -> None:
        self.assert_payload(["su -lc 'rm x' root", "su root -lc 'rm x'"])
        self.assert_no_payload(["su -l 'rm x'", "su --lc 'rm x'", "su -lc"])

    def test_shell_after_an_argument_named_like_a_shell_is_read(self) -> None:
        self.assert_payload(
            ["docker exec sh bash -c 'rm x'", "sudo -u ash bash -c 'rm x'"]
        )

    def test_here_document_of_cat_with_an_argument_is_read(self) -> None:
        self.assert_payload(["cat - <<'EOF' | bash\nrm x\nEOF\n"], "rm x\n")


if __name__ == "__main__":
    unittest.main()
