"""HOffice Present: PowerPoint·ODP 발표 자료 편집기.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import GLib, Gtk

from .. import formats
from ..core.engine import PRESENTATION
from ..core.lok_ffi import Cb
from ..ui.ribbon import B, G
from ..ui.tiles import numbers, paint_surface
from . import common as c
from .lokwindow import LokWindow
from .slideshow import SlideShow

_THUMB_WIDTH = 168
_REFRESH_MS = 600
_LAYOUTS = ((20, "빈 슬라이드"), (19, "제목만"), (0, "제목 슬라이드"), (1, "제목과 내용"),
            (3, "제목과 내용 2개"), (32, "가운데 글"))


def _layout(number, label):
    return B("AssignLayout", label, args={"WhatLayout": c.typed("long", number)})


HOME = ("홈", (
    c.CLIPBOARD,
    G("슬라이드", big=(B("app:add_slide", "새 슬라이드", "insertslide", big=True),
                    B("app:layout", "레이아웃", "presentationlayout", big=True,
                      menu=tuple(_layout(*item) for item in _LAYOUTS))),
      rows=((B("app:duplicate_slide", "복제", "duplicateslide", text=True),),
            (B("app:delete_slide", "삭제", "deleteslide", text=True),))),
    c.font_group("CharBackColor", "CharBackColor"), c.PARAGRAPH, c.SHAPE_STYLE, c.FIND))
INSERT = ("삽입", (
    G("개체", big=(c.TABLE, c.IMAGE, c.CHART, c.SHAPES, B("Text", "글상자", "text", big=True))),
    G("기타", big=(B("HyperlinkDialog", "링크", "hyperlinkdialog", big=True), c.SYMBOL,
                 B("InsertObject", "수식·개체", "insertobject", big=True)))))
DESIGN = ("디자인", (
    G("슬라이드", big=(B("PageSetup", "슬라이드\n속성", "slidesetup", big=True),
                    B("SlideMasterPage", "마스터\n보기", "slidemasterpage", big=True),
                    B("NormalMultiPaneGUI", "기본\n보기", "normalmultipanegui", big=True))),
    c.ALIGN_SHAPES))
SHOW = ("슬라이드 쇼", (
    G("발표", big=(B("app:show_first", "처음부터\n(F5)", "presentation", big=True),
                 B("app:show_current", "현재부터\n(Shift+F5)", "presentationcurrentslide", big=True))),))
VIEW = ("보기", (c.VIEW_ZOOM, c.FILE_OUT))


class PresentWindow(LokWindow):
    app, kind = formats.PRESENT, PRESENTATION

    def __init__(self):
        super().__init__()
        self._selecting = False
        self._timer = 0
        self._dirty = set()

    def tabs(self):
        return (HOME, INSERT, DESIGN, SHOW, VIEW)

    def wrap(self, view):
        self.slides = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        self.slides.connect("row-selected", self._on_row)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_size_request(_THUMB_WIDTH + 56, -1)
        scroller.add(self.slides)
        box = Gtk.Box()
        box.pack_start(scroller, False, False, 0)
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        box.pack_start(view, True, True, 0)
        view.canvas.connect("lok-event", self._on_event)
        self._sync_slides()
        GLib.idle_add(lambda: self.view and view.fit("page") and False)
        return box

    # 슬라이드 목록 --------------------------------------------------------
    @property
    def doc(self):
        return self.view.doc

    def _sync_slides(self):
        """엔진의 슬라이드 수에 맞춰 목록을 늘리거나 줄인다."""
        rows = self.slides.get_children()
        count = self.doc.parts
        for row in rows[count:]:
            row.destroy()
        for index in range(len(rows), count):
            self.slides.add(self._slide_row(index))
        self.slides.show_all()
        self._dirty = set(range(count))
        self._schedule()
        self._select(self.doc.part)

    @staticmethod
    def _slide_row(index):
        row, box = Gtk.ListBoxRow(), Gtk.Box(spacing=6, margin=6)
        row.image = Gtk.Image()
        box.pack_start(Gtk.Label(label=str(index + 1), width_chars=2, valign=Gtk.Align.START),
                       False, False, 0)
        box.pack_start(row.image, False, False, 0)
        row.add(box)
        return row

    def _select(self, index):
        self._selecting = True
        self.slides.select_row(self.slides.get_row_at_index(index))
        self._selecting = False
        self.info.set_text(f"슬라이드 {index + 1} / {self.doc.parts}")

    def _on_row(self, _listing, row):
        if row and self.view and not self._selecting:
            self.go_to(row.get_index())

    def go_to(self, index):
        self.doc.part = index
        self.view.canvas.part_changed()
        self._select(index)

    def _on_event(self, _canvas, kind, payload):
        if kind == Cb.DOCUMENT_SIZE and self.doc.parts != len(self.slides.get_children()):
            self._sync_slides()
        elif kind == Cb.SET_PART:
            part = (numbers(payload) or [self.doc.part])[0]
            self.view.canvas.part_changed()
            self._select(part)
        elif kind == Cb.INVALIDATE_TILES:
            rect = numbers(payload.replace("EMPTY,", "0,0,0,0,"))
            self._dirty.add(rect[4] if rect and len(rect) > 4 else self.doc.part)
            self._schedule()

    def _schedule(self):
        if not self._timer:
            self._timer = GLib.timeout_add(_REFRESH_MS, self._draw_thumbs)

    def _draw_thumbs(self):
        self._timer = 0
        if not self.view:
            return False
        width, height = self.doc.size()
        px_h = max(1, round(_THUMB_WIDTH * height / max(1, width)))
        dirty, self._dirty = self._dirty, set()
        for part in dirty:
            row = self.slides.get_row_at_index(part)
            if row:
                row.image.set_from_surface(paint_surface(
                    _THUMB_WIDTH, px_h, lambda buffer, p=part: self.doc.paint_part(
                        buffer, p, _THUMB_WIDTH, px_h, 0, 0, width, height)))
        return False

    # 명령 -------------------------------------------------------------
    def do_add_slide(self):
        self.view.execute("InsertPage")
        GLib.timeout_add(150, self._after_change)

    def do_duplicate_slide(self):
        self.view.execute("DuplicatePage")
        GLib.timeout_add(150, self._after_change)

    def do_delete_slide(self):
        if self.doc.parts > 1:
            self.view.execute("DeletePage")
            GLib.timeout_add(150, self._after_change)

    def _after_change(self):
        if self.view:
            self.view.canvas.part_changed()
            self._sync_slides()
        return False

    def do_show_first(self):
        self.show_slides(0)

    def do_show_current(self):
        self.show_slides(self.doc.part)

    def show_slides(self, start):
        SlideShow(self, self.doc, start, on_end=self.go_to)

    def _on_key(self, window, event):
        from gi.repository import Gdk
        if event.keyval == Gdk.KEY_F5 and self.view:
            shifted = event.state & Gdk.ModifierType.SHIFT_MASK
            self.do_show_current() if shifted else self.do_show_first()
            return True
        return super()._on_key(window, event)
