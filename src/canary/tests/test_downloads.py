"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from web import downloads  # noqa: E402


class StreamZipTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def files(self):
        out = []
        for i, content in enumerate((b"A" * 5000, bytes(range(256)) * 40, b"")):
            p = self.dir / "f{}.bin".format(i)
            p.write_bytes(content)
            out.append(p)
        return out

    def test_the_streamed_zip_reads_back_exactly_and_is_deflated(self):
        paths = self.files()
        sink = io.BytesIO()
        chunks = []

        def write(b):
            chunks.append(len(b))
            sink.write(b)

        downloads.stream_zip(write, "20261007T180000", paths)
        with zipfile.ZipFile(io.BytesIO(sink.getvalue())) as zf:
            self.assertIsNone(zf.testzip())
            self.assertEqual(zf.namelist(), ["20261007T180000/f0.bin", "20261007T180000/f1.bin", "20261007T180000/f2.bin"])
            for p in paths:
                self.assertEqual(zf.read("20261007T180000/" + p.name), p.read_bytes())
            info = zf.getinfo("20261007T180000/f0.bin")
            self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)
            self.assertLess(info.compress_size, info.file_size // 10)  # compressible data shrinks
        self.assertGreater(len(chunks), 3)  # written as it goes, not as one block at the end

    def test_it_never_seeks_so_it_can_stream_to_a_socket(self):
        class OneWay:
            def __init__(self):
                self.data = bytearray()

            def write(self, b):
                self.data += b

        sink = OneWay()
        downloads.stream_zip(sink.write, "r", self.files())
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(bytes(sink.data))))

    def test_an_empty_run_is_a_valid_empty_zip(self):
        sink = io.BytesIO()
        downloads.stream_zip(sink.write, "r", [])
        with zipfile.ZipFile(io.BytesIO(sink.getvalue())) as zf:
            self.assertEqual(zf.namelist(), [])

    def test_a_large_file_is_copied_in_chunks(self):
        p = self.dir / "big.bin"
        p.write_bytes(os.urandom(700_000))
        sink = io.BytesIO()
        downloads.stream_zip(sink.write, "r", [p], chunk=65536)
        with zipfile.ZipFile(io.BytesIO(sink.getvalue())) as zf:
            self.assertEqual(zf.read("r/big.bin"), p.read_bytes())


class RangeTests(unittest.TestCase):
    def test_ranges(self):
        pr = downloads.parse_range
        self.assertIsNone(pr(None, 100))
        self.assertIsNone(pr("", 100))
        self.assertEqual(pr("bytes=0-9", 100), (0, 9))
        self.assertEqual(pr("bytes=90-", 100), (90, 99))
        self.assertEqual(pr("bytes=50-1000", 100), (50, 99))   # clipped to the file
        self.assertEqual(pr("bytes=-10", 100), (90, 99))       # the last 10 bytes
        self.assertEqual(pr("bytes=-1000", 100), (0, 99))
        self.assertEqual(pr("bytes=0-0", 100), (0, 0))

    def test_unsatisfiable_ranges_are_invalid(self):
        pr = downloads.parse_range
        for header in ("bytes=100-", "bytes=200-300", "bytes=9-3", "bytes=-0"):
            self.assertEqual(pr(header, 100), "invalid", header)
        self.assertEqual(pr("bytes=0-", 0), "invalid")  # nothing to range over

    def test_unusable_headers_mean_the_whole_file(self):
        pr = downloads.parse_range
        for header in ("items=0-9", "bytes=0-9,20-29", "bytes=abc-def", "bytes=5", "garbage"):
            self.assertIsNone(pr(header, 100), header)

    def test_send_range_sends_exactly_the_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x"
            p.write_bytes(bytes(range(256)) * 10)
            out = io.BytesIO()
            downloads.send_range(out.write, p, 100, 599, chunk=64)
            self.assertEqual(out.getvalue(), p.read_bytes()[100:600])


if __name__ == "__main__":
    unittest.main()
