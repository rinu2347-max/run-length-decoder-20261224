"""Tests for main.py, exercised through its real stdin/stdout interface.

Run with:  python3 -m unittest -v
"""

import random
import re
import string
import subprocess
import sys
import unittest
from pathlib import Path

MAIN = Path(__file__).with_name("main.py")


def run(data: bytes) -> bytes:
    proc = subprocess.run(
        [sys.executable, str(MAIN)],
        input=data,
        capture_output=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"exit {proc.returncode} for input {data[:80]!r}: "
            f"{proc.stderr.decode(errors='replace')}"
        )
    return proc.stdout


def reference(data: bytes) -> bytes:
    """Independent oracle: regex pairs + repeat (test code only)."""
    return b"".join(
        letter * int(count)
        for letter, count in re.findall(rb"([a-z])(\d+)", data)
    )


class TestInterface(unittest.TestCase):
    def test_brief_example(self):
        self.assertEqual(run(b"a3b2c1\n"), b"aaabbc")

    def test_no_extra_trailing_newline(self):
        # The brief says write the decoded string; stdout is exactly that.
        self.assertEqual(run(b"a3b2c1\n"), b"aaabbc")
        self.assertFalse(run(b"z1\n").endswith(b"\n"))

    def test_no_trailing_newline_on_input(self):
        self.assertEqual(run(b"a3b2c1"), b"aaabbc")

    def test_crlf_input(self):
        self.assertEqual(run(b"a3b2c1\r\n"), b"aaabbc")

    def test_empty_input(self):
        self.assertEqual(run(b""), b"")

    def test_only_newline(self):
        self.assertEqual(run(b"\n"), b"")

    def test_surrounding_whitespace_ignored(self):
        self.assertEqual(run(b"  a2b1  \n"), b"aab")
        self.assertEqual(run(b"\ta2 b1\n"), b"aab")


class TestDecoding(unittest.TestCase):
    def test_single_pair(self):
        self.assertEqual(run(b"a1\n"), b"a")
        self.assertEqual(run(b"z9\n"), b"z" * 9)

    def test_every_letter(self):
        data = "".join(f"{c}1" for c in string.ascii_lowercase).encode()
        self.assertEqual(run(data + b"\n"), string.ascii_lowercase.encode())

    def test_every_letter_repeated(self):
        data = "".join(f"{c}3" for c in string.ascii_lowercase).encode()
        expected = "".join(c * 3 for c in string.ascii_lowercase).encode()
        self.assertEqual(run(data + b"\n"), expected)

    def test_count_boundaries(self):
        for count in (1, 2, 9, 10, 11, 19, 99, 100, 101, 999, 1000, 12345):
            with self.subTest(count=count):
                self.assertEqual(run(f"q{count}\n".encode()), b"q" * count)

    def test_multi_digit_counts(self):
        self.assertEqual(run(b"a10b25c100\n"), b"a" * 10 + b"b" * 25 + b"c" * 100)
        self.assertEqual(run(b"a123b45c6d789\n"),
                         b"a" * 123 + b"b" * 45 + b"c" * 6 + b"d" * 789)

    def test_leading_zeros_in_count(self):
        self.assertEqual(run(b"a03b007c0001\n"), b"aaa" + b"b" * 7 + b"c")

    def test_zero_count_is_harmless(self):
        # Outside the brief (counts are positive) but must not corrupt
        # neighbouring runs.
        self.assertEqual(run(b"a0b2\n"), b"bb")
        self.assertEqual(run(b"a2b0c2\n"), b"aacc")
        self.assertEqual(run(b"a0\n"), b"")

    def test_same_letter_adjacent_runs(self):
        self.assertEqual(run(b"a3a2\n"), b"a" * 5)
        self.assertEqual(run(b"a2a3a1\n"), b"a" * 6)
        self.assertEqual(run(b"a10a10\n"), b"a" * 20)

    def test_huge_count(self):
        self.assertEqual(run(b"a1000000\n"), b"a" * 1_000_000)
        self.assertEqual(run(b"a500000b500000\n"),
                         b"a" * 500_000 + b"b" * 500_000)


class TestFastPath(unittest.TestCase):
    """Inputs >= 1024 bytes with single-digit counts take the map path;
    multi-digit inputs of the same size fall back to the byte loop."""

    def test_single_digit_above_threshold(self):
        data = b"a3b2c1d9e5" * 200 + b"\n"  # 2000 bytes, 1000 pairs
        self.assertEqual(run(data), reference(data))

    def test_single_digit_random_large(self):
        rng = random.Random(20261224)
        data = "".join(
            rng.choice(string.ascii_lowercase) + str(rng.randint(0, 9))
            for _ in range(50_000)
        ).encode() + b"\n"
        self.assertEqual(run(data), reference(data))

    def test_single_digit_all_ones_large(self):
        data = b"a1b1c1d1e1" * 4000 + b"\n"
        self.assertEqual(run(data), b"abcde" * 4000)

    def test_single_digit_all_nines_large(self):
        data = b"a9b9c9" * 4000 + b"\n"
        self.assertEqual(run(data), (b"a" * 9 + b"b" * 9 + b"c" * 9) * 4000)

    def test_single_digit_same_letter_large(self):
        data = b"a3a2" * 1000 + b"\n"
        self.assertEqual(run(data), b"a" * 5000)

    def test_multi_digit_above_threshold_falls_back(self):
        data = b"a123b45c6d789" * 500 + b"\n"
        self.assertEqual(run(data), reference(data))

    def test_mixed_digit_lengths_large(self):
        rng = random.Random(7)
        data = "".join(
            rng.choice(string.ascii_lowercase) + str(rng.randint(1, 9999))
            for _ in range(5000)
        ).encode() + b"\n"
        self.assertEqual(run(data), reference(data))

    def test_threshold_boundary_sizes(self):
        # Around the 1024-byte fast-path threshold, both paths must agree
        # with the oracle (511/512/513 pairs of single-digit counts).
        for pairs in (510, 511, 512, 513, 514):
            data = b"a3b2" * (pairs // 2) + (b"a3" if pairs % 2 else b"")
            with self.subTest(pairs=pairs, length=len(data)):
                self.assertEqual(run(data + b"\n"), reference(data))


class TestRandomAgainstOracle(unittest.TestCase):
    def test_random_small(self):
        rng = random.Random(42)
        for _ in range(200):
            pairs = rng.randint(0, 30)
            data = "".join(
                rng.choice(string.ascii_lowercase)
                + str(rng.randint(0, 999))
                for _ in range(pairs)
            ).encode()
            self.assertEqual(run(data + b"\n"), reference(data))

    def test_random_single_digit_small(self):
        rng = random.Random(43)
        for _ in range(100):
            pairs = rng.randint(0, 40)
            data = "".join(
                rng.choice(string.ascii_lowercase) + str(rng.randint(0, 9))
                for _ in range(pairs)
            ).encode()
            self.assertEqual(run(data + b"\n"), reference(data))


class TestConstraints(unittest.TestCase):
    def test_stdlib_only_imports(self):
        source = MAIN.read_text()
        imported = set(re.findall(r"^(?:from|import)\s+([a-z_]+)", source, re.M))
        imported |= set(re.findall(r"^\s+from\s+([a-z_]+)\s+import", source, re.M))
        self.assertLessEqual(imported, {"sys", "operator"})

    def test_repository_size_under_1_mib(self):
        total = sum(
            p.stat().st_size
            for p in MAIN.parent.rglob("*")
            if p.is_file() and ".git" not in p.parts
        )
        self.assertLess(total, 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
