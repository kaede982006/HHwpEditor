"""Writer, Present, Matric 창을 실제로 띄워 조작한다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import re
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

from harness import click, key, open_window, pump

from hoffice.core.engine import Engine
from hoffice.ui import icons
from hoffice.ui.ribbon import typed

PLAIN = "text/plain;charset=utf-8"


def finished(start, timeout=20):
    result = []
    start(result.append)
    assert pump(timeout, lambda: result), "시간 초과"
    return result[0]


class AppTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hoffice-test-"))
        self.addCleanup(shutil.rmtree, self.dir)

    def open(self, app, path=None):
        self.window = open_window(app, path)
        self.addCleanup(self.window.destroy)
        self.view, self.canvas = self.window.view, self.window.view.canvas
        return self.window

    def save(self, ext):
        path = self.dir / f"out.{ext}"
        self.assertIsNone(finished(lambda done: self.view.save(str(path), ext, done)))
        return path

    def part(self, path, name):
        with zipfile.ZipFile(path) as archive:
            return archive.read(name).decode()

    def compose(self, *steps):
        """입력기처럼 조합 과정을 거쳐 한 글자를 넣는다."""
        for text in steps:
            self.canvas._on_preedit(SimpleNamespace(get_preedit_string=lambda t=text: (t, 0, 0)))
        self.canvas._on_preedit(SimpleNamespace(get_preedit_string=lambda: ("", 0, 0)))
        self.canvas._on_commit(None, steps[-1])

    def all_text(self):
        self.view.execute("SelectAll")
        pump(0.3)
        return self.view.doc.selection(PLAIN).decode()

    def go_to(self, cell):
        self.view.execute("GoToCell", {"ToPoint": typed("string", cell)})
        pump(0.2)

    def test_writer_editing(self):
        window = self.open("writer")
        self.assertFalse(window.modified)
        self.canvas._on_commit(None, "HOffice is ")
        self.compose("ㅎ", "하", "한")
        self.compose("ㄱ", "그", "글")
        self.assertTrue(pump(3, lambda: window.modified))
        self.assertEqual(self.all_text().strip(), "HOffice is 한글")
        self.view.execute("Bold")
        self.view.find("한글", replace="문서", everything=True)
        pump(0.4)
        self.assertIn("문서", self.all_text())
        body = self.part(self.save("docx"), "word/document.xml")
        self.assertIn("<w:b/>", body)
        self.assertTrue(pump(2, lambda: not window.modified))
        self.view.execute("Undo")
        pump(0.4)
        self.assertIn("한글", self.all_text())

    def test_writer_dialog(self):
        self.open("writer")
        self.view.execute("ParagraphDialog")
        windows = self.view.tunnel._windows
        self.assertTrue(pump(8, lambda: windows))
        dialog = next(iter(windows.values()))[1]
        self.view.doc.window_key(dialog.id, 27, 1281)
        self.assertTrue(pump(5, lambda: not windows))

    def test_writer_password(self):
        self.open("writer")
        self.canvas._on_commit(None, "Secret text")
        path = self.dir / "locked.docx"
        self.view.doc.uno("SaveAs", {
            "URL": typed("string", path.as_uri()), "Password": typed("string", "open sesame"),
            "FilterName": typed("string", "MS Word 2007 XML")})
        self.assertTrue(pump(10, path.exists))
        pump(0.5)
        self.assertFalse(zipfile.is_zipfile(path), "암호화되지 않았습니다")
        opened = _open_with_password(path, "open sesame")
        self.addCleanup(opened.destroy)
        opened.view.execute("SelectAll")
        pump(0.3)
        self.assertIn("Secret", opened.view.doc.selection(PLAIN).decode())

    def test_present(self):
        window = self.open("present")
        self.compose("ㅂ", "바", "발")
        self.compose("ㅍ", "표")
        pump(0.4)
        key(self.canvas, "Escape")
        window.do_add_slide()
        self.assertTrue(pump(3, lambda: self.view.doc.parts == 2))
        path = self.save("pptx")
        slide = re.sub(r"<[^>]+>", "", self.part(path, "ppt/slides/slide1.xml"))
        self.assertIn("발표", slide)
        self._check_slideshow(window)

    def _check_slideshow(self, window):
        from hoffice.apps.slideshow import SlideShow
        show = SlideShow(window, self.view.doc, 0, window.go_to)
        pump(0.6)
        self.assertEqual(show.index, 0)
        show.step(1)
        pump(0.3)
        self.assertEqual(show.index, 1)
        show.destroy()

    def test_matric(self):
        window = self.open("matric")
        for value in ("3", "5"):
            self.canvas._on_commit(None, value)
            key(self.canvas, "Return")
        self.canvas._on_commit(None, "=A1+A2*2")
        key(self.canvas, "Return")
        self.go_to("A3")
        self.assertEqual(self.view.doc.selection(PLAIN), b"13")
        self.assertEqual(window.formula.get_text(), "=A1+A2*2")
        self.go_to("A1:A3")
        window.do_border("all")
        pump(0.3)
        styles = self.part(self.save("xlsx"), "xl/styles.xml")
        borders = [set(re.findall(r'<(\w+) style="thin"', b))
                   for b in re.findall(r"<border .*?</border>", styles)]
        self.assertIn({"left", "right", "top", "bottom"}, borders)

    def test_dialogs_still_open_after_csv(self):
        path = self.dir / "a.csv"
        path.write_text("a,b\n1,2\n")
        self.open("matric", path)
        self.go_to("B2")
        self.assertEqual(self.view.doc.selection(PLAIN), b"2")
        self.canvas._on_commit(None, "7")
        key(self.canvas, "Return")
        pump(0.3)
        saved = self.save("csv").read_text("utf-8-sig")
        self.assertEqual(saved.split(), ["a,b", "1,7"])
        self.view.execute("FormatCellDialog")
        self.assertTrue(pump(8, lambda: self.view.tunnel._windows))

    def test_context_menu(self):
        self.open("writer")
        menus = []
        self.view._context_menu = menus.append
        click(self.canvas, 2000, 1800, button=3)
        self.assertTrue(pump(3, lambda: menus))
        self.assertTrue(self.view._build_menu(menus[0]).get_children())

    def test_copy_between_documents(self):
        self.open("writer")
        self.canvas._on_commit(None, "copied")
        self.view.execute("SelectAll")
        pump(0.3)
        content = {m: self.view.doc.selection(m) for m in ("text/html", PLAIN)}
        self.assertIn(b"copied", content["text/html"])
        other = Engine.get().new(0)
        self.addCleanup(other.close)
        self.assertTrue(other.paste("text/html", content["text/html"]))
        other.uno("SelectAll")
        pump(0.3)
        self.assertIn(b"copied", other.selection(PLAIN))

    def test_every_ribbon_icon_exists(self):
        for app in ("writer", "present", "matric", "design"):
            open_window(app).destroy()
        self.assertEqual(icons.missing, set())


def _open_with_password(path, password):
    """암호 창 대신 암호를 돌려주는 창으로 연다."""
    from hoffice.apps.writer import WriterWindow
    original = WriterWindow._ask_password
    WriterWindow._ask_password = lambda *_: password
    try:
        return open_window("writer", path)
    finally:
        WriterWindow._ask_password = original


if __name__ == "__main__":
    unittest.main()
