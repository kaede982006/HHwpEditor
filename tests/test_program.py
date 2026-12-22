"""명령줄, 앱, 화면이 부를 수 있는 명령의 한계.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import harness

from hhwpeditor.app import Application
from hhwpeditor.core import documents, fonts
from hhwpeditor.core.documents import DocumentError, Documents
from hhwpeditor.ui import dialogs
from hhwpeditor.ui.commands import Commands
from hhwpeditor.ui.webview import _resolve

_HWP = b"\xd0\xcf\x11\xe0"


def run(*args):
    return subprocess.run([sys.executable, "-m", "hhwpeditor", *map(str, args)], text=True, check=False,
                          cwd=harness.ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)


class _Folder(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hhwpeditor-test-"))
        self.addCleanup(shutil.rmtree, self.dir)


class CommandLineTest(_Folder):
    def sample(self):
        editor = harness.Editor()
        self.addCleanup(editor.close)
        editor.new_document()
        editor.js("document.execCommand('insertText', false, '변환 시험')")
        editor.save_path = str(self.dir / "글.hwp")
        editor.command("file:save")
        editor.wait_status("저장 완료")
        return Path(editor.save_path)

    def test_convert(self):
        source = self.sample()
        before = source.read_bytes()
        for ext, head in (("hwpx", b"PK\x03\x04"), ("pdf", b"%PDF")):
            with self.subTest(ext=ext):
                result = run("--convert", ext, source)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(source.with_suffix(f".{ext}").read_bytes().startswith(head))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", source.with_suffix(".pdf").read_bytes())), 1)
        back = self.dir / "다시.hwp"
        self.assertEqual(run("--convert", "hwp", "--out", back, source.with_suffix(".hwpx")).returncode, 0)
        self.assertTrue(back.read_bytes().startswith(_HWP))
        self.assertEqual(source.read_bytes(), before)

    def test_convert_reports_failures(self):
        broken = self.dir / "깨짐.hwp"
        broken.write_bytes(b"nothing")
        result = run("--convert", "pdf", broken, self.dir / "없음.hwp")
        self.assertEqual(result.returncode, 1)
        self.assertIn("없음.hwp: 파일이 없습니다", result.stderr)
        self.assertIn("깨짐.hwp", result.stderr)
        self.assertFalse(broken.with_suffix(".pdf").exists())
        self.assertEqual(run("--convert", "docx", broken).returncode, 2)

    def test_only_hangul_documents(self):
        other = self.dir / "a.docx"
        other.write_bytes(b"PK")
        result = run(other)
        self.assertEqual(result.returncode, 1)
        self.assertIn("한글 문서", result.stderr)


class AppTest(unittest.TestCase):
    def test_same_document_uses_one_window(self):
        class Window(harness.Gtk.Window):  # 사용자 화면에 띄우지 않는 대역
            def __init__(self, path, _open_window):
                super().__init__()
                self.path, self.presented = path, 0

            def shows(self, path):
                return self.path == path

            def present(self):
                self.presented += 1
        app = Application()
        app.register(None)
        with mock.patch("hhwpeditor.app.EditorWindow", Window):
            for path in ("/a.hwp", "/b.hwp", "/a.hwp", None, None):
                app.open_window(path)
        self.assertEqual({w.path: w.presented for w in app.get_windows() if w.path}, {"/a.hwp": 2, "/b.hwp": 1})
        self.assertEqual(len(app.get_windows()), 4)


class LimitsTest(_Folder):
    """화면(문서를 해석하는 쪽)이 아무 파일이나 읽고 쓰지 못해야 한다."""

    def setUp(self):
        super().setUp()
        self.commands = Commands(mock.Mock())
        self.addCleanup(self.commands.close)

    def call(self, name, body=b"", **arguments):
        return self.commands.run(name, arguments, lambda: body)

    def test_files_outside_the_opened_document(self):
        secret, target = self.dir / "비밀.txt", self.dir / "글.hwp"
        secret.write_text("비밀")
        target.write_bytes(_HWP)
        for name, arguments in (
                ("prepare_document_open", {"path": str(secret)}),
                ("plugin:fs|open", {"path": str(secret), "options": {"read": True}}),
                ("plugin:fs|open", {"path": str(target), "options": {"write": True}}),
                ("plugin:fs|remove", {"path": str(target)}),
                ("plugin:fs|stat", {"path": str(secret)}),
                ("read_local_font", {"path": str(secret)}),
                ("open_web_link", {"uri": "file:///etc/passwd"}),
                ("open_web_link", {"uri": "https://user:pw@example.com"}),
                ("없는 명령", {})):
            with self.subTest(name=name), self.assertRaises(DocumentError):
                self.call(name, **arguments)
        self.assertEqual(target.read_bytes(), _HWP)

    def test_read_in_chunks(self):
        path = self.dir / "글.hwp"
        path.write_bytes(_HWP + b"12")
        self.call("prepare_document_open", path=str(path))
        handle = self.call("plugin:fs|open", path=str(path), options={"read": True})
        self.assertEqual(self.call("plugin:fs|read", rid=handle, len=4), _HWP + (4).to_bytes(8, "big"))
        self.assertEqual(self.call("plugin:fs|read", rid=handle, len=4), b"12" + (2).to_bytes(8, "big"))
        self.assertEqual(self.call("plugin:fs|read", rid=handle, len=4), bytes(8))
        self.call("plugin:resources|close", rid=handle)

    def test_paths_stay_inside_the_app(self):
        self.assertTrue(_resolve("index.html").is_file())
        self.assertTrue(_resolve("engine/rhwp_bg.wasm").is_file())
        for name in ("../__init__.py", "fonts/../../README.md", "engine/../../LICENSE", "/etc/passwd"):
            self.assertIsNone(_resolve(name), name)


class DocumentsTest(_Folder):
    def test_save_rules(self):
        store, path = Documents(), self.dir / "글.hwp"
        path.write_bytes(_HWP + b"1")
        path.chmod(0o640)
        link = self.dir / "바로가기.hwp"
        link.symlink_to(path)
        item = store.open(str(link))
        with self.assertRaises(DocumentError):  # 한글 문서가 아닌 바이트
            store.commit(item.id, b"text", str(link))
        with self.assertRaises(DocumentError):  # 오래된 저장 요청
            store.commit(item.id, _HWP, str(link), revision=7)
        self.assertEqual(path.read_bytes(), _HWP + b"1")
        store.commit(item.id, _HWP + b"2", str(link), revision=1)
        self.assertTrue(link.is_symlink())
        self.assertEqual((path.read_bytes(), path.stat().st_mode & 0o777), (_HWP + b"2", 0o640))
        self.assertFalse(store.external_change(item.id, str(path))["changed"])
        path.touch()  # 내용이 같으면 바뀐 것이 아니다
        self.assertFalse(store.external_change(item.id, str(path))["changed"])
        path.write_bytes(_HWP + b"3")
        with self.assertRaises(DocumentError):
            store.commit(item.id, _HWP, str(path))
        store.commit(item.id, _HWP, str(path), overwrite=True)

    def test_change_while_opening_is_noticed(self):
        store, path = Documents(), self.dir / "글.hwp"
        path.write_bytes(_HWP)
        seen = {"len": 4, "modifiedMillis": documents.modified_millis(path) - 5000}
        self.assertTrue(store.external_change(store.open(str(path), seen).id, None)["changed"])

    def test_fonts_and_extension(self):
        entry = fonts.installed()[0]
        self.assertTrue(Path(entry["path"]).is_file())
        self.assertIn(entry["weight"], range(100, 901, 100))
        self.assertEqual(dialogs.with_extension("/a/글", "hwpx", ["hwp", "hwpx"]), "/a/글.hwpx")
        self.assertEqual(dialogs.with_extension("/a/글.HWP", "hwpx", ["hwp", "hwpx"]), "/a/글.HWP")


if __name__ == "__main__":
    unittest.main()
