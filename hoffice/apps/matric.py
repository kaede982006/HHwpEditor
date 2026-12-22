"""HOffice Matric: Excel·ODS 표 계산.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import GLib, Gtk

from .. import formats
from ..core.engine import SPREADSHEET
from ..core.lok_ffi import Cb
from ..ui import dialogs
from ..ui.canvas import monospace
from ..ui.ribbon import B, G
from . import common as c
from .gridheaders import CORNER, ColumnHeader, RowHeader
from .lokwindow import LokWindow

HOME = ("홈", (
    c.CLIPBOARD, c.font_group("BackgroundColor", "BackgroundColor"),
    G("맞춤", rows=(
        (B("AlignTop", "위쪽 맞춤", "aligntop", toggle=True), B("AlignVCenter", "세로 가운데", "alignvcenter", toggle=True),
         B("AlignBottom", "아래쪽 맞춤", "alignbottom", toggle=True), B("WrapText", "줄 바꿈", "wraptext", toggle=True)),
        (B("AlignLeft", "왼쪽 맞춤", "leftpara", toggle=True), B("AlignHorizontalCenter", "가로 가운데", "centerpara", toggle=True),
         B("AlignRight", "오른쪽 맞춤", "rightpara", toggle=True),
         B("ToggleMergeCells", "셀 병합", "togglemergecells", toggle=True)))),
    G("표시 형식", rows=(
        (B("NumberFormatCurrency", "통화"), B("NumberFormatPercent", "백분율"),
         B("NumberFormatDecimal", "숫자"), B("NumberFormatDate", "날짜")),
        (B("NumberFormatIncDecimals", "소수 자릿수 늘림"), B("NumberFormatDecDecimals", "소수 자릿수 줄임"),
         B("FormatCellDialog", "셀 서식")))),
    G("셀", rows=(
        (B("InsertRowsBefore", "행 삽입"), B("InsertColumnsBefore", "열 삽입")),
        (B("DeleteRows", "행 삭제"), B("DeleteColumns", "열 삭제")))),
    G("테두리", big=(B("app:borders", "테두리", "setborderstyle", big=True, menu=(
        B("app:border", "모든 테두리", args={"sides": "all"}),
        B("app:border", "바깥쪽 테두리", args={"sides": "outer"}),
        B("app:border", "테두리 없음", args={"sides": "none"}))),)),
    c.FIND))
INSERT = ("삽입", (
    G("개체", big=(c.CHART, c.IMAGE, c.SHAPES, B("DataDataPilotRun", "피벗 표", "datadatapilotrun", big=True))),
    G("기타", big=(B("HyperlinkDialog", "링크", "hyperlinkdialog", big=True), c.SYMBOL,
                 B("InsertAnnotation", "메모", "insertannotation", big=True)))))
FORMULA = ("수식", (
    G("함수", big=(B("FunctionDialog", "함수 마법사", "functiondialog", big=True),
                 B("app:autosum", "합계", "autosum", big=True, args={"function": "SUM"}))),
    G("자주 쓰는 함수", rows=(
        (B("app:autosum", "평균", "autosum", text=True, args={"function": "AVERAGE"}),
         B("app:autosum", "개수", "autosum", text=True, args={"function": "COUNT"})),
        (B("app:autosum", "최댓값", "autosum", text=True, args={"function": "MAX"}),
         B("app:autosum", "최솟값", "autosum", text=True, args={"function": "MIN"})))),
    G("이름과 계산", big=(B("DefineName", "이름 관리", "definename", big=True),
                     B("Calculate", "다시 계산", "calculate", big=True)))))
DATA = ("데이터", (
    G("정렬과 필터", big=(B("SortAscending", "오름차순", "sortascending", big=True),
                     B("SortDescending", "내림차순", "sortdescending", big=True),
                     B("DataSort", "정렬", "datasort", big=True),
                     B("DataFilterAutoFilter", "자동 필터", "datafilterautofilter", big=True, toggle=True))),
    G("도구", big=(B("Validation", "유효성", "validation", big=True),
                 B("DataSubTotals", "부분합", "datasubtotals", big=True),
                 B("ConditionalFormatDialog", "조건부\n서식", "conditionalformatmenu", big=True),
                 B("GoalSeekDialog", "목푯값", "goalseekdialog", big=True)))))
VIEW = ("보기", (
    c.VIEW_ZOOM,
    G("창", big=(B("FreezePanes", "틀 고정", "freezepanes", big=True, toggle=True),)),
    G("쪽", big=(B("PageFormatDialog", "쪽 설정", "pageformatdialog", big=True),)), c.FILE_OUT))


class MatricWindow(LokWindow):
    app, kind = formats.MATRIC, SPREADSHEET

    def tabs(self):
        return (HOME, INSERT, FORMULA, DATA, VIEW)

    @property
    def doc(self):
        return self.view.doc

    def wrap(self, view):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(self._formula_bar(), False, False, 0)
        grid = Gtk.Grid()
        self.columns, self.rows = ColumnHeader(view), RowHeader(view)
        corner = Gtk.Button(relief=Gtk.ReliefStyle.NONE, tooltip_text="모두 선택", focus_on_click=False)
        corner.set_size_request(*CORNER)
        corner.connect("clicked", lambda *_: self.run("SelectAll"))
        grid.attach(corner, 0, 0, 1, 1)
        grid.attach(self.columns, 1, 0, 1, 1)
        grid.attach(self.rows, 0, 1, 1, 1)
        grid.attach(view, 1, 1, 1, 1)
        box.pack_start(grid, True, True, 0)
        self._tabs = Gtk.Box()
        self._tabs.get_style_context().add_class("sheettabs")
        scroller = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.add(self._tabs)
        box.pack_start(scroller, False, False, 0)
        view.canvas.connect("lok-event", self._on_event)
        self._sync_tabs()
        return box

    # 수식 입력줄 ----------------------------------------------------------
    def _formula_bar(self):
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class("formulabar")
        self.name_box = Gtk.Entry(width_chars=10, tooltip_text="셀 주소")
        self.name_box.connect("activate", self._on_go_to)
        wizard = Gtk.Button(label="fx", tooltip_text="함수 마법사")
        wizard.connect("clicked", lambda *_: self.run("FunctionDialog"))
        self.formula = Gtk.Entry(hexpand=True, tooltip_text="셀 내용과 수식")
        monospace(self.formula)
        self.formula.connect("activate", self._on_formula)
        bar.pack_start(self.name_box, False, False, 0)
        bar.pack_start(wizard, False, False, 0)
        bar.pack_start(self.formula, True, True, 0)
        return bar

    def _on_go_to(self, entry):
        self.view.execute("GoToCell", {"ToPoint": c.typed("string", entry.get_text().strip())})

    def _on_formula(self, entry):
        self.view.execute("EnterString", {"StringName": c.typed("string", entry.get_text())})

    # 이벤트 ------------------------------------------------------------
    def _on_event(self, _canvas, kind, payload):
        if kind == Cb.CELL_ADDRESS and not self.name_box.has_focus():
            self.name_box.set_text(payload)
        elif kind == Cb.CELL_FORMULA and not self.formula.has_focus():
            self.formula.set_text(payload)
        elif kind in (Cb.INVALIDATE_HEADER, Cb.SHEET_GEOMETRY):
            self.columns.reload()
            self.rows.reload()
        elif kind == Cb.SET_PART:
            self._show_part()
        elif kind == Cb.DOCUMENT_SIZE and self.doc.parts != len(self._tabs.get_children()) - 1:
            self._sync_tabs()
        elif kind == Cb.STATE_CHANGED and payload.startswith(".uno:StateTableCell="):
            self.info.set_text(payload.partition("=")[2].replace(";", " · "))

    # 시트 -------------------------------------------------------------
    def _sync_tabs(self):
        for child in self._tabs.get_children():
            child.destroy()
        for index in range(self.doc.parts):
            tab = Gtk.ToggleButton(label=self.doc.part_name(index), focus_on_click=False)
            tab.set_active(index == self.doc.part)
            tab.connect("button-press-event", self._on_tab, index)
            self._tabs.pack_start(tab, False, False, 0)
        add = Gtk.Button(label="+", tooltip_text="새 시트", focus_on_click=False)
        add.connect("clicked", lambda *_: self.do_add_sheet())
        self._tabs.pack_start(add, False, False, 0)
        self._tabs.show_all()

    def _on_tab(self, _tab, event, index):
        self.go_to(index)
        if event.button == 3:
            menu = Gtk.Menu()
            for label, action in (("이름 바꾸기…", self.do_rename_sheet), ("삭제", self.do_delete_sheet)):
                entry = Gtk.MenuItem(label=label)
                entry.connect("activate", lambda _w, a=action: a())
                menu.append(entry)
            menu.attach_to_widget(self._tabs, None)
            menu.show_all()
            menu.popup_at_pointer(event)
        return True

    def go_to(self, index):
        self.doc.part = index
        self._show_part()

    def _show_part(self):
        self.view.canvas.part_changed()
        self.columns.reload()
        self.rows.reload()
        self._sync_tabs()

    def _later(self):
        """시트 추가·삭제는 엔진이 비동기로 처리하므로 잠시 뒤 목록을 맞춘다."""
        GLib.timeout_add(150, lambda: self.view and self._show_part() and False)

    def do_add_sheet(self):
        names = {self.doc.part_name(i) for i in range(self.doc.parts)}
        number = next(n for n in range(1, len(names) + 2) if f"시트{n}" not in names)
        self.view.execute("Insert", {"Name": c.typed("string", f"시트{number}"),
                                     "Index": c.typed("long", self.doc.parts + 1)})
        self._later()

    def do_rename_sheet(self):
        index = self.doc.part
        name = dialogs.ask_text(self, "시트 이름 바꾸기", "새 이름", self.doc.part_name(index))
        if name:
            self.view.execute("Name", {"Name": c.typed("string", name),
                                       "Index": c.typed("long", index + 1)})
            self._later()

    def do_delete_sheet(self):
        index = self.doc.part
        if self.doc.parts > 1 and dialogs.confirm(
                self, f"'{self.doc.part_name(index)}' 시트를 삭제할까요?",
                "이 시트의 내용이 함께 사라집니다. 실행 취소로 되돌릴 수 있습니다.", "삭제"):
            self.view.execute("Remove", {"Index": c.typed("long", index + 1)})
            self._later()

    # 명령 -------------------------------------------------------------
    def do_autosum(self, function):
        self.view.execute("AutoSum", {"Function": c.typed("string", function.lower())})

    def do_border(self, sides):
        """UNO BorderLine2: 색, 안쪽 폭, 바깥쪽 폭, 간격, 종류, 전체 폭."""
        width = 0 if sides == "none" else 26
        line = {"type": "com.sun.star.table.BorderLine2", "value": {
            "Color": {"type": "com.sun.star.util.Color", "value": 0},
            "InnerLineWidth": {"type": "short", "value": 0},
            "OuterLineWidth": {"type": "short", "value": width},
            "LineDistance": {"type": "short", "value": 0},
            "LineStyle": {"type": "short", "value": 0},
            "LineWidth": {"type": "unsigned long", "value": width}}}
        # 바깥: 선 넷과 여백 다섯. 안쪽: 선 둘, 옵션, 유효한 선을 나타내는 비트(127 = 전부), 여백.
        args = {"OuterBorder": {"type": "[]any", "value": [
            line, line, line, line, *(c.typed("long", 0) for _ in range(5))]}}
        if sides != "outer":
            args["InnerBorder"] = {"type": "[]any", "value": [
                line, line, c.typed("short", 0), c.typed("short", 127), c.typed("long", 0)]}
        self.view.execute("SetBorderStyle", args)
