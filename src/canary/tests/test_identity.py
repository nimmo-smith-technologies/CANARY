"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import identity  # noqa: E402


class ReadSystemIdTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "system-id"

    def tearDown(self):
        self._tmp.cleanup()

    def read(self, text):
        self.path.write_text(text)
        return identity.read_system_id(self.path)

    def test_a_valid_id_is_returned(self):
        self.assertEqual(self.read("canary-22e5\n"), ("canary-22e5", None))

    def test_surrounding_whitespace_is_ignored(self):
        self.assertEqual(self.read("  canary-22e5  \n")[0], "canary-22e5")

    def test_only_the_first_line_is_used(self):
        self.assertEqual(self.read("canary-22e5\nsomething else\n")[0], "canary-22e5")

    def test_a_missing_file_gives_a_reason(self):
        sid, why = identity.read_system_id(self.path)
        self.assertIsNone(sid)
        self.assertIn("cannot be read", why)

    def test_an_empty_file_gives_a_reason(self):
        for text in ("", "\n", "   \n"):
            sid, why = self.read(text)
            self.assertIsNone(sid)
            self.assertIn("empty", why)

    def test_characters_that_would_break_the_trailer_are_rejected(self):
        for bad in ("a;b", "a=b", "a b", "canary\t22e5", "é", "x" * 65):
            sid, why = self.read(bad + "\n")
            self.assertIsNone(sid, bad)
            self.assertIn("valid ID", why)

    def test_the_longest_valid_id_is_accepted(self):
        self.assertEqual(self.read("x" * 64)[0], "x" * 64)


if __name__ == "__main__":
    unittest.main()
