"""명령줄과 시작 화면.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import harness

from hoffice.core import config
from hoffice.ui import start


def hoffice(*args):
    return subprocess.run([sys.executable, "-m", "hoffice", *map(str, args)], text=True, check=False,
                          cwd=harness.ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)


class ProgramTest(unittest.TestCase):
    def test_convert_command(self):
        with tempfile.TemporaryDirectory(prefix="hoffice-test-") as folder:
            source = Path(folder) / "문서.html"
            source.write_text("<p>변환 시험</p>", "utf-8")
            target = Path(folder) / "결과.hwpx"
            result = hoffice("--convert", "hwpx", "--out", target, source)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(target.read_bytes().startswith(b"PK"))
            self.assertEqual(hoffice("--convert", "txt", target).returncode, 0)
            self.assertIn("변환 시험", (Path(folder) / "결과.txt").read_text("utf-8-sig"))
            pdf = Path(folder) / "결과.pdf"
            self.assertEqual(hoffice("--convert", "pdf", target).returncode, 0)
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
            missing = hoffice("--convert", "pdf", Path(folder) / "없음.docx")
            self.assertEqual(missing.returncode, 1)
            self.assertIn("파일이 없습니다", missing.stderr)

    def test_unknown_file(self):
        result = hoffice("a.unknown")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("지원하지 않는", result.stderr)

    def test_start_window(self):
        with tempfile.NamedTemporaryFile(suffix=".docx") as recent:
            config.add_recent(recent.name)
            window = start.StartWindow()
            window.show_all()
            harness.pump(0.3)
            with mock.patch.object(start, "spawn") as spawn, mock.patch.object(harness.Gtk, "main_quit"):
                window._launch("writer", recent.name)
            spawn.assert_called_once_with("writer", recent.name)
            self.assertEqual(config.recent(), [os.path.abspath(recent.name)])


if __name__ == "__main__":
    unittest.main()
