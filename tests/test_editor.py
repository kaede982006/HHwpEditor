"""HOP 편집 화면을 실제 WebKit 창에서 다루며 문서를 만들고, 저장하고, 다시 연다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness import Editor, pump, wait

from hhwpeditor.core import config

_TYPE = "document.activeElement.focus(); document.execCommand('insertText', false, {!r});"
_COMPOSE = """
const t = document.activeElement;
t.dispatchEvent(new CompositionEvent('compositionstart', {data: ''}));
for (const data of ['ㅎ', '하', '한']) {
  t.value = data;
  t.dispatchEvent(new CompositionEvent('compositionupdate', {data}));
  t.dispatchEvent(new InputEvent('input', {data, inputType: 'insertCompositionText', isComposing: true}));
}
t.dispatchEvent(new CompositionEvent('compositionend', {data: '한'}));
"""


# 화면에 그린 글자마다 실제로 쓴 첫 글꼴을 모은다.
_WATCH_FONTS = """
window.drawnFonts = {};
const draw = CanvasRenderingContext2D.prototype.fillText;
CanvasRenderingContext2D.prototype.fillText = function (text, ...rest) {
  drawnFonts[text] = this.font.split('px ')[1].split(',')[0].replace(/"/g, '').replace('__rhwp_ttf__', '');
  return draw.call(this, text, ...rest);
};
"""
_PICK_INSTALLED_FONT = """
const select = document.querySelector('#font-name');
const option = select.querySelector('optgroup[data-hop-font-group="local"] option');
if (!option) return null;
select.value = option.value;
select.dispatchEvent(new Event('change', {bubbles: true}));
return option.value;
"""


class EditorTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hhwpeditor-test-"))
        self.addCleanup(shutil.rmtree, self.dir)

    def open(self, path=None):
        editor = Editor(path)
        self.addCleanup(editor.close)
        return editor

    def type(self, editor, text):
        editor.js(_TYPE.format(text))
        wait(lambda: editor.title().startswith("•"), "바뀐 표시")

    def written(self, name="글.hwp", text="가나다 ABC"):
        """새 문서에 글을 쓰고 저장한 창과 경로."""
        editor = self.open()
        editor.new_document()
        self.type(editor, text)
        editor.save_path = str(self.dir / name)
        editor.command("file:save")
        editor.wait_status("저장 완료")
        return editor, self.dir / name

    def text(self, path):
        """저장한 파일을 새 창에서 열어 본문을 모두 골라 복사한 글."""
        editor = self.open(path)
        return self.body(editor)

    @staticmethod
    def body(editor):
        return editor.js("""
            const event = new ClipboardEvent('copy', {clipboardData: new DataTransfer(), bubbles: true, cancelable: true});
            document.activeElement.dispatchEvent(new KeyboardEvent('keydown',
              {key: 'a', code: 'KeyA', ctrlKey: true, bubbles: true, cancelable: true}));
            document.activeElement.dispatchEvent(event);
            return event.clipboardData.getData('text/plain');""")

    def test_write_save_and_reopen(self):
        for name, head in (("글.hwp", b"\xd0\xcf\x11\xe0"), ("글.hwpx", b"PK\x03\x04")):
            with self.subTest(name=name):
                editor, path = self.written(name)
                self.assertTrue(path.read_bytes().startswith(head))
                self.assertEqual(editor.title(), f"{name} - HHwpEditor")
                self.assertEqual(self.text(path), "가나다 ABC")
                self.assertEqual(config.recent()[0], str(path))

    def test_save_in_place_keeps_both_formats(self):
        for name in ("글.hwp", "글.hwpx"):
            with self.subTest(name=name):
                editor, path = self.written(name)
                before = path.read_bytes()
                self.type(editor, "추가")
                editor.command("file:save")
                wait(lambda p=path, b=before: p.read_bytes() != b, "저장")
                self.assertEqual(path.read_bytes()[:4], before[:4])
                self.assertIn("추가", self.text(path))
                self.assertEqual(editor.asked, [])

    def test_korean_composition(self):
        editor = self.open()
        editor.new_document()
        editor.js(_COMPOSE)
        pump(0.3)
        self.assertEqual(self.body(editor), "한")

    def test_installed_font_stays_while_typing_korean(self):
        editor = self.open()
        editor.js(_WATCH_FONTS)
        editor.new_document()
        font = editor.js(_PICK_INSTALLED_FONT)
        if not font:
            self.skipTest("설치된 글꼴이 없습니다")
        pump(0.5)
        editor.js(_COMPOSE)
        pump(0.3)
        self.assertEqual(editor.js("return [document.querySelector('#font-name').value, drawnFonts['한']]"), [font, font])
        path = self.dir / "글꼴.hwpx"
        editor.save_path = str(path)
        editor.command("file:save-as")
        editor.wait_status("저장 완료")
        self.assertEqual(self.open(path).js("return document.querySelector('#font-name').value"), font)

    def test_pdf_has_one_page(self):
        editor, _path = self.written()
        target = self.dir / "글.pdf"
        editor.save_path = str(target)
        editor.command("file:export-pdf")
        wait(lambda: editor.opened, "PDF 열기")
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", target.read_bytes())), 1)
        self.assertEqual(editor.opened, [target.as_uri()])
        wait(lambda: not editor.js("return !!document.getElementById('hop-print-root')"), "인쇄용 쪽 정리")

    def test_close_asks_about_changes(self):
        editor, path = self.written()
        before = path.read_bytes()
        self.type(editor, "추가")
        editor.answers = ["취소"]
        editor.close_window()
        wait(lambda: editor.asked, "저장 여부 상자")
        pump(0.3)
        self.assertFalse(editor.closed)
        self.assertEqual(path.read_bytes(), before)
        editor.answers = ["저장"]
        editor.close_window()
        wait(lambda: editor.closed, "창 닫기")
        self.assertIn("추가", self.text(path))

    def test_close_without_changes_does_not_ask(self):
        editor, _path = self.written()
        editor.close_window()
        wait(lambda: editor.closed, "창 닫기")
        self.assertEqual(editor.asked, [])

    def test_outside_change_is_not_overwritten_silently(self):
        editor, path = self.written()
        path.write_bytes(path.read_bytes() + b"\0" * 512)
        outside = path.read_bytes()
        self.type(editor, "추가")
        editor.answers = ["취소"]
        editor.command("file:save")
        wait(lambda: editor.asked, "외부 변경 상자")
        pump(0.5)
        self.assertIn("밖에서 변경", editor.asked[0])
        self.assertEqual(path.read_bytes(), outside)
        editor.answers = ["덮어쓰기"]
        editor.command("file:save")
        wait(lambda: path.read_bytes() != outside, "덮어쓰기")

    def test_recent_documents_show_preview(self):
        _editor, path = self.written()
        home = self.open()
        wait(lambda: home.js("return !!document.querySelector('.home-recent-preview.is-loaded svg')"), "미리보기")
        home.js("document.querySelector('.home-recent-card').click()")
        wait(lambda: home.title() == f"{path.name} - HHwpEditor", "최근 문서 열기")

    def test_dropped_document_opens(self):
        _editor, path = self.written()
        editor = self.open()
        window = editor.window
        data = mock.Mock(get_uris=lambda: [path.as_uri(), "file:///tmp/a.png"])
        window._on_drag_data(None, None, 0, 0, data, 0, 0)
        with mock.patch("hhwpeditor.ui.window.Gtk.drag_finish"):
            self.assertTrue(window._on_drop(None, None, 0, 0, 0))
        wait(lambda: editor.title() == f"{path.name} - HHwpEditor", "놓은 문서 열기")
        picture = mock.Mock(get_uris=lambda: ["file:///tmp/a.png"])
        window._on_drag_data(None, None, 0, 0, picture, 0, 0)
        self.assertFalse(window._on_drop(None, None, 0, 0, 0))

    def test_broken_file_reports_error(self):
        path = self.dir / "깨짐.hwp"
        path.write_bytes(b"not a document")
        editor = Editor()
        self.addCleanup(editor.close)
        editor.view.emit_event("hop-open-paths", {"paths": [str(path)]})
        editor.wait_status("실패")
        self.assertEqual(editor.title(), "HHwpEditor")

    def test_engine_crash_reloads_the_saved_file(self):
        editor, path = self.written()
        editor.view.terminate_web_process()
        wait(lambda: editor.asked, "알림")
        wait(lambda: editor.window._ready, "다시 읽기")
        editor.wait_status(path.name)
        self.assertEqual(self.body(editor), "가나다 ABC")


if __name__ == "__main__":
    unittest.main()
