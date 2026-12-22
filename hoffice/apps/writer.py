"""HOffice Writer: 한글·Word·ODT 문서 편집기.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os

from .. import formats
from ..core.engine import TEXT
from ..hwp import convert
from ..hwp.view import HwpView
from ..ui import dialogs
from ..ui.launch import spawn
from ..ui.ribbon import B, G
from . import common as c
from .lokwindow import LokWindow

_STYLES = (("Text body", "본문"), ("Title", "제목"), ("Subtitle", "부제목"),
           ("Heading 1", "제목 1"), ("Heading 2", "제목 2"), ("Heading 3", "제목 3"),
           ("Quotations", "인용"))


def _style(name, label):
    return B("StyleApply", label, args={
        "Style": c.typed("string", name), "FamilyName": c.typed("string", "ParagraphStyles")})


HOME = ("홈", (
    c.CLIPBOARD, c.font_group("CharBackColor", "CharBackColor"), c.PARAGRAPH,
    G("스타일", big=(B("app:styles", "스타일", "designerdialog", big=True,
                    menu=tuple(_style(*s) for s in _STYLES)),)),
    c.FIND))
INSERT = ("삽입", (
    G("개체", big=(c.TABLE, c.IMAGE, c.CHART, c.SHAPES)),
    G("쪽", big=(B("InsertPagebreak", "쪽 나누기", "insertpagebreak", big=True),
                B("InsertPageHeader", "머리글", "insertpageheader", big=True, args={
                    "PageStyle": c.typed("string", "Default Page Style"), "On": c.typed("boolean", True)}),
                B("InsertPageFooter", "바닥글", "insertpagefooter", big=True, args={
                    "PageStyle": c.typed("string", "Default Page Style"), "On": c.typed("boolean", True)}),
                B("InsertPageNumberField", "쪽 번호", "insertpagenumberfield", big=True))),
    G("참조", big=(B("HyperlinkDialog", "링크", "hyperlinkdialog", big=True),
                 B("InsertFootnote", "각주", "insertfootnote", big=True),
                 B("InsertMultiIndex", "차례", "insertmultiindex", big=True))),
    G("기호", big=(c.SYMBOL, B("InsertObject", "수식·개체", "insertobject", big=True)))))
TABLE = ("표", (
    G("행과 열", big=(B("InsertRowsAfter", "아래 행", "insertrowsafter", big=True),
                    B("InsertColumnsAfter", "오른쪽 열", "insertcolumnsafter", big=True),
                    B("DeleteRows", "행 삭제", "deleterows", big=True),
                    B("DeleteColumns", "열 삭제", "deletecolumns", big=True),
                    B("DeleteTable", "표 삭제", "deletetable", big=True))),
    G("셀", big=(B("MergeCells", "셀 병합", "mergecells", big=True),
                B("SplitCell", "셀 나누기", "splitcell", big=True))),
    G("속성", big=(B("TableDialog", "표 속성", "tabledialog", big=True),))))
LAYOUT = ("레이아웃", (
    G("쪽 설정", big=(B("PageDialog", "쪽 설정", "pagedialog", big=True),
                   B("FormatColumns", "단", "formatcolumns", big=True))),
    c.SHAPE_STYLE))
REVIEW = ("검토", (
    G("언어 교정", big=(B("SpellingAndGrammarDialog", "맞춤법", "spelldialog", big=True),
                    B("WordCountDialog", "낱말 수", "wordcountdialog", big=True))),
    G("변경 추적", big=(B("TrackChanges", "변경 기록", "trackchanges", big=True, toggle=True),
                    B("AcceptTrackedChange", "적용", "accepttrackedchange", big=True),
                    B("RejectTrackedChange", "취소", "rejecttrackedchange", big=True))),
    G("메모", big=(B("InsertAnnotation", "메모", "insertannotation", big=True),))))
VIEW = ("보기", (c.VIEW_ZOOM, G("표시", big=(
    B("ControlCodes", "편집 기호", "controlcodes", big=True, toggle=True),)), c.FILE_OUT))


class WriterWindow(LokWindow):
    app, kind = formats.WRITER, TEXT
    new_hwp = False  # 새 문서를 Word 대신 한글 문서로 만든다

    def tabs(self):
        return (HOME, INSERT, TABLE, LAYOUT, REVIEW, VIEW)

    def create_view(self, path):
        hwp = formats.extension(path) in formats.HWP_FORMATS if path else self.new_hwp
        if hwp:
            HwpView.open(path, self._ask_password, self._on_hwp_opened)
        else:
            super().create_view(path)

    def _on_hwp_opened(self, view, error):
        if error:
            self.open_failed(error)
        else:
            self.install(view)

    def do_insert_table(self):
        size = dialogs.ask_table(self)
        if not size:
            return
        if self._is_hwp():
            self.view.execute("InsertTable", {"rows": size[0], "columns": size[1]})
        else:
            self.view.execute("InsertTable", {"Columns": c.typed("long", size[1]),
                                              "Rows": c.typed("long", size[0])})

    def do_insert_image(self):
        if not self._is_hwp():
            super().do_insert_image()
            return
        path = dialogs.choose_image(self)
        if path:
            self.view.insert_image(path)

    def _is_hwp(self):
        return isinstance(self.view, HwpView)

    # 엔진이 다른 형식으로 저장 --------------------------------------------------
    def save_choices(self):
        return formats.SAVE[formats.WRITER]

    def _save_to(self, path, ext, then=None):
        if ext in self.view.save_formats:
            super()._save_to(path, ext, then)
            return
        # 한글과 Word는 문서 구조가 달라 변환본이 원본을 대신할 수 없다.
        # 그래서 지금 문서는 그대로 두고 변환한 사본을 만든다.
        if not dialogs.confirm(
                self, "형식을 바꾼 사본을 만듭니다.",
                "글자와 표, 기본 서식은 옮겨지지만 머리말, 각주, 개체 배치 등은 "
                "달라지거나 빠질 수 있습니다. 지금 문서는 바뀌지 않습니다.", "사본 만들기"):
            return
        self.status("변환하는 중…")
        convert.convert(self.view, path, ext, lambda error: self._on_converted(path, error))

    def _on_converted(self, path, error):
        if error:
            dialogs.message(self, "변환하지 못했습니다.", error)
            return
        self.status(f"사본 {os.path.basename(path)}을(를) 만들었습니다.")
        spawn(formats.WRITER, path)
