"""HOffice Design: draw.io 방식의 도면 편집기.

draw.io 도면은 자체 엔진으로, ODG·Visio·SVG는 LibreOffice 엔진으로 연다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import Gdk, GLib, Gtk

from .. import formats
from ..apps import common as c
from ..apps.lokwindow import LokWindow
from ..core.engine import DRAWING
from ..ui import dialogs
from ..ui.ribbon import B, G, W
from .model import Page
from .panels import PropertyPanel, shape_palette
from .view import DiagramView, load

_FONT = G("글꼴", rows=(
    (W("font", "CharFontName", "글꼴"), W("size", "FontHeight", "글자 크기")),
    (B("Bold", "굵게", toggle=True), B("Italic", "기울임", toggle=True),
     W("color", "Color", "글자색", "Color", "color"),
     B("LeftPara", "왼쪽 맞춤", toggle=True), B("CenterPara", "가운데 맞춤", toggle=True),
     B("RightPara", "오른쪽 맞춤", toggle=True))))
_ARRANGE = G("정돈", rows=(
    (B("BringToFront", "맨 앞으로"), B("SendToBack", "맨 뒤로"),
     B("FormatGroup", "묶기 (Ctrl+G)"), B("FormatUngroup", "풀기 (Ctrl+Shift+G)")),
    (B("ObjectAlignLeft", "왼쪽 맞춤"), B("AlignCenter", "가로 가운데 맞춤"), B("ObjectAlignRight", "오른쪽 맞춤"),
     B("AlignUp", "위 맞춤"), B("AlignMiddle", "세로 가운데 맞춤"), B("AlignDown", "아래 맞춤"),
     B("DistributeHorz", "가로 간격 같게", "distributehorzdistance"),
     B("DistributeVert", "세로 간격 같게", "distributevertdistance"))))

DIAGRAM_HOME = ("홈", (
    G("클립보드", big=(B("app:paste", "붙여넣기", "paste", big=True),), rows=(
        (B("app:cut", "잘라내기", "cut", text=True),), (B("app:copy", "복사", "copy", text=True),),
        (B("Duplicate", "복제 (Ctrl+D)", "duplicatepage"), B("Delete", "삭제 (Del)", "delete")))),
    G("그리기", big=(B("ToolLine", "연결선", "connector", big=True, toggle=True),
                  B("ToolDimension", "치수선", "measureline", big=True, toggle=True), c.IMAGE)),
    _FONT,
    G("도형 서식", rows=((W("color", "FillColor", "채우기 색", "FillColor", "fillcolor"),
                     W("color", "XLineColor", "선 색", "XLineColor", "xlinecolor")),)),
    _ARRANGE, c.FIND))
DIAGRAM_VIEW = ("보기", (
    c.VIEW_ZOOM, G("표시", big=(B("Grid", "모눈", "gridvisible", big=True, toggle=True),
                              B("Snap", "모눈에 맞춤", "griduse", big=True, toggle=True))), c.FILE_OUT))
DRAW_HOME = ("홈", (c.CLIPBOARD, c.font_group("CharBackColor", "CharBackColor"), c.PARAGRAPH,
                    c.SHAPE_STYLE, c.ALIGN_SHAPES, c.FIND))
DRAW_INSERT = ("삽입", (G("개체", big=(c.TABLE, c.IMAGE, c.CHART, c.SHAPES,
                                   B("Text", "글상자", "text", big=True))),))
DRAW_VIEW = ("보기", (c.VIEW_ZOOM, c.FILE_OUT))


class DesignWindow(LokWindow):
    app, kind = formats.DESIGN, DRAWING

    def create_view(self, path):
        if path and formats.extension(path) not in formats.DIAGRAM_FORMATS:
            super().create_view(path)
            return
        diagram, error = load(path)
        if error:
            self.open_failed(error)
        else:
            self.install(DiagramView(diagram))

    def _is_diagram(self):
        return isinstance(self.view, DiagramView)

    def tabs(self):
        if self._is_diagram():
            return (DIAGRAM_HOME, DIAGRAM_VIEW)
        return (DRAW_HOME, DRAW_INSERT, DRAW_VIEW)

    def wrap(self, view):
        if not self._is_diagram():
            return view
        middle = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        middle.pack_start(view, True, True, 0)
        self._tabs = Gtk.Box()
        self._tabs.get_style_context().add_class("sheettabs")
        middle.pack_start(self._tabs, False, False, 0)
        box = Gtk.Box()
        box.pack_start(shape_palette(view), False, False, 0)
        box.pack_start(middle, True, True, 0)
        box.pack_start(PropertyPanel(view), False, False, 0)
        view.canvas.connect("edited", lambda *_: self._sync_pages())
        self._sync_pages()
        GLib.idle_add(lambda: self.view and view.fit("page") and False)
        return box

    # 페이지 -------------------------------------------------------------
    def _sync_pages(self):
        canvas = self.view.canvas if self.view else None
        for child in self._tabs.get_children():
            child.destroy()
        for index, page in enumerate(canvas.diagram.pages):
            tab = Gtk.ToggleButton(label=page.name, focus_on_click=False)
            tab.set_active(index == canvas.index)
            tab.connect("button-press-event", self._on_tab, index)
            self._tabs.pack_start(tab, False, False, 0)
        add = Gtk.Button(label="+", tooltip_text="새 페이지", focus_on_click=False)
        add.connect("clicked", lambda *_: self.do_add_page())
        self._tabs.pack_start(add, False, False, 0)
        self._tabs.show_all()

    def _on_tab(self, _tab, event, index):
        self.view.canvas.go_to(index)
        GLib.idle_add(lambda: self.view and self._sync_pages() and False)
        if event.button == 3:
            menu = Gtk.Menu()
            for label, action in (("이름 바꾸기…", self.do_rename_page), ("삭제", self.do_delete_page)):
                item = Gtk.MenuItem(label=label)
                item.connect("activate", lambda _w, a=action: a())
                menu.append(item)
            menu.attach_to_widget(self._tabs, None)
            menu.show_all()
            menu.popup_at_pointer(event)
        return True

    def do_add_page(self):
        canvas, current = self.view.canvas, self.view.page
        page = Page(f"페이지 {len(canvas.diagram.pages) + 1}", current.width, current.height,
                    scale=current.scale)

        def add():
            canvas.diagram.pages.append(page)
            canvas.index = len(canvas.diagram.pages) - 1
        canvas.edit(add)

    def do_rename_page(self):
        name = dialogs.ask_text(self, "페이지 이름 바꾸기", "새 이름", self.view.page.name)
        if name:
            self.view.canvas.edit(lambda: setattr(self.view.page, "name", name))

    def do_delete_page(self):
        canvas = self.view.canvas
        if len(canvas.diagram.pages) < 2:
            return

        def delete():
            del canvas.diagram.pages[canvas.index]
            canvas.index = min(canvas.index, len(canvas.diagram.pages) - 1)
        canvas.edit(delete)

    def do_insert_image(self):
        if not self._is_diagram():
            super().do_insert_image()
            return
        path = dialogs.choose_image(self)
        if path:
            self.view.insert_image(path)

    def _on_key(self, window, event):
        if self._is_diagram() and event.state & Gdk.ModifierType.CONTROL_MASK \
                and not isinstance(self.get_focus(), (Gtk.Entry, Gtk.TextView)):
            shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
            command = {("d", False): "Duplicate", ("g", False): "FormatGroup", ("g", True): "FormatUngroup",
                       ("a", False): "SelectAll", ("b", False): "Bold", ("i", False): "Italic"}.get(
                           ((Gdk.keyval_name(event.keyval) or "").lower(), shift))
            if command:
                self.run(command)
                return True
        return super()._on_key(window, event)
