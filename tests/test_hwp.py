"""한글 문서 편집기를 실제 WebKit 창에서 확인한다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from harness import open_window, pump

from hoffice.apps.writer import WriterWindow
from hoffice.hwp import convert

_HELPERS = """
const t = document.getElementById('input'); t.focus();
const press = k => t.dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, cancelable: true}));
const type = s => { t.value = s; t.dispatchEvent(new InputEvent('input', {inputType: 'insertText'})); };
const compose = (...steps) => {
  t.dispatchEvent(new CompositionEvent('compositionstart'));
  steps.forEach(data => t.dispatchEvent(new CompositionEvent('compositionupdate', {data})));
  t.dispatchEvent(new CompositionEvent('compositionend', {data: steps.at(-1)}));
};
"""


def finished(start, timeout=30):
    result = []
    start(lambda *values: result.append(values))
    assert pump(timeout, lambda: result), "시간 초과"
    return result[0]


class HwpTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hoffice-test-"))
        self.addCleanup(shutil.rmtree, self.dir)
        WriterWindow.new_hwp = True
        self.addCleanup(setattr, WriterWindow, "new_hwp", False)
        self.window = self.open()
        self.view = self.window.view
        self.messages = []
        self.view.connect("status", lambda _v, text: self.messages.append(text))

    def open(self, path=None):
        window = open_window("writer", path)
        self.addCleanup(window.destroy)
        return window

    def script(self, code):
        finished(lambda done: self.view.web.call_async_javascript_function(
            _HELPERS + code, -1, None, None, None, None,
            lambda web, result: done(web.call_async_javascript_function_finish(result))))
        pump(0.2)

    def html(self, view=None):
        value, error = finished((view or self.view).html)
        self.assertIsNone(error)
        return value

    def save(self, ext):
        path = self.dir / f"out.{ext}"
        self.assertEqual(finished(lambda done: self.view.save(str(path), ext, done)), (None,))
        return path

    def fill(self):
        self.script("type('HOffice '); compose('ㅎ','하','한'); compose('ㄱ','그','글'); press('Enter');"
                    "type('사과 사과')")
        self.view.execute("InsertTable", {"rows": 2, "columns": 2})
        pump(0.3)
        self.script("type('셀1'); press('Tab'); type('셀2')")

    def test_edit_save_and_reopen(self):
        self.fill()
        self.assertTrue(self.window.modified)
        for ext in ("hwpx", "hwp"):
            with self.subTest(ext=ext):
                html = self.html(self.open(self.save(ext)).view)
                for text in ("HOffice 한글", "사과 사과", "셀1", "셀2"):
                    self.assertIn(text, html)

    def test_replace_and_undo(self):
        self.fill()
        self.view.find("사과", replace="배", everything=True)
        pump(0.5)
        self.assertIn("배 배", self.html())
        self.view.execute("Undo")
        pump(0.5)
        self.assertIn("사과 사과", self.html())
        self.view.execute("Redo")
        pump(0.5)
        self.assertIn("배 배", self.html())

    def test_paste_from_other_office(self):
        self.view.call("paste", {"html": '<p><b>굵은\n글</b> <font color="#c00000" size="5">빨강</font></p>'})
        pump(0.5)
        html = self.html()
        self.assertIn("굵은 글", re.sub(r"<[^>]+>", "", html))
        self.assertRegex(html, r"font-weight:\s*bold")
        self.assertRegex(html, r"(?i)color:\s*#c00000")
        self.assertRegex(html, r"font-size:\s*18")

    def test_pdf_has_one_page(self):
        self.fill()
        path = self.dir / "out.pdf"
        self.assertEqual(finished(lambda done: self.view.export(str(path), "pdf", done)), (None,))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", path.read_bytes())), 1)

    def test_convert_to_word_and_back(self):
        self.fill()
        docx, back = self.dir / "out.docx", self.dir / "back.hwpx"
        self.assertEqual(finished(lambda done: convert.convert(self.view, str(docx), "docx", done)), (None,))
        from hoffice import batch
        self.assertIsNone(batch._convert(str(docx), str(back), "hwpx"))
        html = self.html(self.open(back).view)
        self.assertIn("<table", html)
        self.assertNotIn("\t", html)
        plain = re.sub(r"<[^>]+>", "", html)
        for text in ("HOffice 한글", "사과 사과", "셀1", "셀2"):
            self.assertIn(text, plain)


if __name__ == "__main__":
    unittest.main()
