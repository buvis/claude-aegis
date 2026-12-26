"""Compares `scan_commands` with the calls that a real bash makes."""

import itertools
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse

BASH = shutil.which("bash")

# Every call writes its name and arguments, NUL-separated, to a file of its own.
_RECORD = 'printf "%s\\0" {name} "$@" > "$(mktemp call.XXXXXX)"'
_NAMES = {"a": 0, "b": 0, "c": 0, "n": 1}  # with the exit status
_PREAMBLE = "".join(
    f"{name}() {{ {_RECORD.format(name=name)}; return {status}; }}\n"
    for name, status in _NAMES.items()
)
_ASSIGNMENT_RE = re.compile(r"\w+=")

# The comparison rule of a row. WORDS: name and all arguments, for calls whose
# argument words are all literal. NAMES: name and number of calls only, because
# bash expands an argument that the scanner keeps as written.
WORDS = "words"
NAMES = "names"
_EXPANSIONS = ("$", "`", "<(", ">(")


class Row(NamedTuple):
    """A text in which bash runs every call of a, b, c and n exactly once.
    `calls` holds them; a NAMES row gives only the name of each."""

    rule: str
    text: str
    calls: tuple
    bash: tuple = (0, 0)  # the first version that can run the text


A, B, C, N = ("a",), ("b",), ("c",), ("n",)

# The scanner must read these texts exactly.
PARSED_ROWS = (
    # Operators
    Row(WORDS, "a 1; b 2 && c 3", (("a", "1"), ("b", "2"), ("c", "3"))),
    Row(WORDS, "n x || a y", (("n", "x"), ("a", "y"))),
    Row(WORDS, "a | b x | c", (A, ("b", "x"), C)),
    Row(WORDS, "a x |& b y", (("a", "x"), ("b", "y")), (4, 0)),
    Row(WORDS, "a x & b y; wait", (("a", "x"), ("b", "y"))),
    Row(WORDS, "(a x; (b)); c", (("a", "x"), B, C)),
    Row(WORDS, "a x \\\n  y\nb", (("a", "x", "y"), B)),
    # Quotes
    Row(WORDS, "a '; b' \"c && n\" d\\ e ''", (("a", "; b", "c && n", "d e", ""),)),
    Row(WORDS, '\'a\' "x\\"y\\z"; \\b "it\'s"', (("a", 'x"y\\z'), ("b", "it's"))),
    Row(NAMES, "a $'it\\'s; b' ; c $'\\x41\\n'", (A, C)),
    Row(NAMES, "a $$'; b'; c", (A, C)),
    # Redirects
    Row(WORDS, "a x > out 2>&1; 2>err b y", (("a", "x"), ("b", "y"))),
    Row(WORDS, "a 2 > out; b 2>out", (("a", "2"), B)),
    Row(WORDS, "a x &> out; b", (("a", "x"), B)),
    Row(WORDS, "a x &>> out; b", (("a", "x"), B), (4, 0)),
    Row(WORDS, "a x <<< '; b'; c", (("a", "x"), C)),
    # Comments
    Row(WORDS, "a x # ; b\nc", (("a", "x"), C)),
    Row(WORDS, "a x#y; b '#' \\# # c", (("a", "x#y"), ("b", "#", "#"))),
    Row(WORDS, "# it's a comment\na;#b\nc", (A, C)),
    Row(WORDS, "# c\na x", (("a", "x"),)),
    # Here-documents
    Row(WORDS, "a x <<E; b\nc\nE\nc y", (("a", "x"), B, ("c", "y"))),
    Row(WORDS, ": <<E\n$(a x) `b` \\$(c)\nE\nc y", (("a", "x"), B, ("c", "y"))),
    Row(WORDS, ": <<'E'\n$(a) `b`\nE\nc", (C,)),
    Row(WORDS, ": <<-E\n\t$(a)\n\tE\nb", (A, B)),
    Row(WORDS, ": <<E <<'F'\n$(a)\nE\n$(b)\nF\nc", (A, C)),
    Row(WORDS, "a <<EOF\nb\nE\\\nOF\nc x", (A, ("c", "x"))),
    # Keywords
    Row(WORDS, "if n; then :; elif a x; then b; else :; fi", (N, ("a", "x"), B)),
    Row(WORDS, "while n x; do :; done; until a; do :; done", (("n", "x"), A)),
    Row(NAMES, 'for i in 1; do a "$i"; done; b', (A, B)),
    Row(
        WORDS,
        "{ a if; b then }; }; ! c fi",
        (("a", "if"), ("b", "then", "}"), ("c", "fi")),
    ),
    Row(WORDS, "[[ x == y || x > z ]] || a x", (("a", "x"),)),
    Row(WORDS, "if [[ ( -n 1 || -n 2 ) && -n 3 ]] then a x; fi", (("a", "x"),), (5, 0)),
    Row(WORDS, "[[ ((-n 1)) && (-z '') ]] && a x", (("a", "x"),)),
    # A keyword right after (( )) or ]], without a separator
    Row(WORDS, "if (( 1 )) then a x; fi", (("a", "x"),), (5, 0)),
    Row(
        WORDS,
        "if (( 0 )) then :; elif (( (1 + 1) > 1 )) then b y; fi",
        (("b", "y"),),
        (5, 0),
    ),
    Row(WORDS, "if [[ -n 1 ]] then a x; fi", (("a", "x"),), (5, 0)),
    Row(WORDS, "if [[ -n 1 && -n 2 ]] then b y; fi", (("b", "y"),), (5, 0)),
    Row(WORDS, "if [[ -z 1 || -n 2 ]] then a x; fi", (("a", "x"),), (5, 0)),
    Row(WORDS, 'if [[ -n "a;b" ]] then a x; fi', (("a", "x"),), (5, 0)),
    Row(WORDS, 'if [[ -n "a>b" ]] then b y; else :; fi', (("b", "y"),), (5, 0)),
    Row(WORDS, "if time [[ -n 1 ]] then a x; fi", (("a", "x"),), (5, 0)),
    Row(
        WORDS,
        "if n; then (( 1 )) elif a x; then b y; fi",
        (N, ("a", "x"), ("b", "y")),
        (5, 0),
    ),
    Row(WORDS, "if n; then [[ -n 1 ]] else a x; fi", (N, ("a", "x")), (5, 0)),
    Row(WORDS, "if [[ -n 1 ]] then (( 1 )) fi; c z", (("c", "z"),), (5, 0)),
    Row(WORDS, "while (( 1 )) do a x; break; done", (("a", "x"),), (5, 0)),
    Row(WORDS, "until [[ -z 1 && -n 2 ]] do b y; break; done", (("b", "y"),), (5, 0)),
    Row(
        WORDS,
        "for i in 1; do a x; [[ -n 1 ]] done; b y",
        (("a", "x"), ("b", "y")),
        (5, 0),
    ),
    Row(WORDS, "if [[ -z $(a x) ]] then b y; fi", (("a", "x"), ("b", "y")), (5, 0)),
    Row(WORDS, "if (( $(a x)1 )) then b y; fi", (("a", "x"), ("b", "y")), (5, 0)),
    Row(WORDS, "if time [[ -n 1 && -n 2 ]] then b y; fi", (("b", "y"),), (5, 0)),
    Row(WORDS, "a x | if (( 1 )) then b y; fi", (("a", "x"), ("b", "y")), (5, 0)),
    Row(WORDS, ": $(if [[ -n 1 ]] then b y; fi)", (("b", "y"),), (5, 0)),
    Row(WORDS, ": `if [[ -n 1 ]] then b y; fi`", (("b", "y"),), (5, 0)),
    # A second keyword right after the body keyword
    Row(WORDS, "if [[ -n 1 ]] then ! b y; fi", (("b", "y"),), (5, 0)),
    Row(
        WORDS,
        "if [[ -n 1 ]] then if a x; then b y; fi; fi",
        (("a", "x"), ("b", "y")),
        (5, 0),
    ),
    Row(WORDS, "if [[ -n 1 ]] then { b y; }; fi", (("b", "y"),), (5, 0)),
    # case
    Row(WORDS, "case x in y) : ;; (z|x) a x;; esac; b", (("a", "x"), B)),
    Row(WORDS, "case x\nin\n# b\nx) a\nb y\nesac\nc", (A, ("b", "y"), C)),
    Row(WORDS, "case a in b) : ;; *) case x in x) a;; esac; b;; esac", (A, B)),
    Row(WORDS, ": $(case x in x) a;; esac; b)", (A, B), (4, 0)),
    # Substitutions
    Row(WORDS, ': "$(a "x y"; b)" $(c)', (("a", "x y"), B, C)),
    Row(NAMES, 'a "$(b "$(c)")"', (A, B, C)),
    Row(NAMES, "a `b \\`c\\``", (A, B, C)),
    Row(NAMES, "x=$(a; b) c y", (A, B, C)),
    Row(NAMES, 'a "${x:-; b}"; c', (A, C)),
    Row(WORDS, "((1 << 2)); a; : $((1<<2))\nb", (A, B)),
    Row(WORDS, 'echo $(( "$(a; echo 1)" + 1 ))', (A,)),
    # Bash 3.2 does not run `a` here, bash 5.3 does.
    Row(WORDS, "(( '$(a; echo 1)' ))", (A,), (5, 3)),
    Row(WORDS, 'echo "`a \\"it\'s\\"`"', (("a", "it's"),)),
    Row(WORDS, 'echo "$\\\n(a)"', (A,)),
    # Line continuations inside a token
    Row(WORDS, "$\\\n'b' x", (("b", "x"),)),
    Row(WORDS, "echo $\\\n'\\''; b y #'", (("b", "y"),)),
    # Process substitutions: `read` waits for the line that follows the calls
    Row(WORDS, "read -r x < <(a x; b; echo)", (("a", "x"), B)),
    Row(WORDS, "read -r x < <(echo > >(read -r y; a x; echo)); b", (("a", "x"), B)),
)

# The scanner may refuse these texts. The coarse reading must keep every call.
REFUSED_ROWS = (
    # A `#` here is part of the test, not a comment that drops the rest of the line.
    Row(WORDS, "[[ x =~ (#) ]]; a y\n[[ -n x ]]", (("a", "y"),)),
    Row(WORDS, "echo $[1<<2]\na", (A,)),
    Row(WORDS, "x[1<<2]=3\na", (A,)),
    Row(WORDS, "echo ${ a; }", (A,), (5, 3)),
    Row(WORDS, "echo $(cat <<E\nhi\nE)\na", (A,)),
    Row(WORDS, "case x in x) a x;& y) b;; esac", (("a", "x"), B), (4, 0)),
    Row(WORDS, "cat <<\\\n-E\nbody\nE\nb y", (("b", "y"),)),
    Row(WORDS, "(\\\n(x<<E))\nb y\nE", (("b", "y"),)),
    Row(WORDS, "x=(1); echo a\\\\\nb y", (("b", "y"),)),
    Row(WORDS, "x=(1) # note \\\nb y", (("b", "y"),)),
    Row(WORDS, "set -- 1; for x do b 1; done", (("b", "1"),)),
    Row(WORDS, "a[1\n<<2]=3\nb x", (("b", "x"),)),
    Row(WORDS, "time a[1 <<2]=3\nb x", (("b", "x"),)),
    Row(WORDS, "!(a x); b", (("a", "x"), B)),
    Row(WORDS, "if(a x) then b; fi", (("a", "x"), B)),
    Row(WORDS, "if time (( 1 )) then b y; fi", (("b", "y"),), (5, 0)),
)


def _count(rule, calls) -> Counter:
    return Counter(tuple(call) if rule == WORDS else call[0] for call in calls)


def _scanned_calls(commands) -> list:
    """The words of each command named a, b, c or n, without assignments."""
    calls = [
        tuple(itertools.dropwhile(_ASSIGNMENT_RE.match, command.words))
        for command in commands
    ]
    return [call for call in calls if call and call[0] in _NAMES]


def _bash_calls(text) -> list:
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(
            [BASH, "-c", _PREAMBLE + text],
            cwd=directory,
            env={"PATH": os.environ["PATH"]},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        return [
            tuple(path.read_bytes().decode().split("\0")[:-1])
            for path in Path(directory).glob("call.*")
        ]


@unittest.skipUnless(BASH, "needs bash")
class TestScanAgreesWithBash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        version = subprocess.run(
            [BASH, "-c", 'echo "${BASH_VERSINFO[0]} ${BASH_VERSINFO[1]}"'],
            env={"PATH": os.environ["PATH"]},
            capture_output=True,
            check=True,
            text=True,
            timeout=30,
        )
        cls.bash_version = tuple(int(part) for part in version.stdout.split())

    def _assert_bash_makes_the_calls(self, row):
        if self.bash_version < row.bash:
            self.skipTest(f"needs bash {row.bash}: {row.text!r}")
        self.assertEqual(
            _count(row.rule, _bash_calls(row.text)),
            _count(row.rule, row.calls),
        )

    def test_parsed_text_has_exactly_the_calls_of_bash(self):
        for row in PARSED_ROWS:
            with self.subTest(text=row.text):
                commands = shell_parse.scan_commands(row.text)
                self.assertFalse(any(command.coarse for command in commands))
                scanned = _count(row.rule, _scanned_calls(commands))
                self.assertEqual(scanned, _count(row.rule, row.calls))
                self._assert_bash_makes_the_calls(row)

    def test_refused_text_keeps_every_call_of_bash(self):
        for row in REFUSED_ROWS:
            with self.subTest(text=row.text):
                commands = shell_parse.scan_commands(row.text)
                scanned = _count(row.rule, _scanned_calls(commands))
                expected = _count(row.rule, row.calls)
                if any(command.coarse for command in commands):
                    self.assertEqual(expected - scanned, Counter())
                else:
                    self.assertEqual(scanned, expected)
                self._assert_bash_makes_the_calls(row)

    def test_only_a_row_with_an_expansion_may_ignore_arguments(self):
        for row in PARSED_ROWS + REFUSED_ROWS:
            if row.rule == NAMES:
                with self.subTest(text=row.text):
                    self.assertTrue(any(sign in row.text for sign in _EXPANSIONS))


if __name__ == "__main__":
    unittest.main()
