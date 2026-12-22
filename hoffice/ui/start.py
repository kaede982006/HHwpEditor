"""HOffice 시작 화면: 새 문서와 최근 문서.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os

from gi.repository import Gtk, Pango

from .. import formats
from ..core import config
from . import dialogs, icons
from .launch import spawn

_KINDS = {formats.WRITER: "문서 · 한글, Word, ODT", formats.PRESENT: "발표 · PowerPoint, ODP",
          formats.MATRIC: "표 계산 · Excel, ODS", formats.DESIGN: "도면 · draw.io, Visio, ODG"}


class StartWindow(Gtk.Window):
    def __init__(self):
        offscreen = bool(os.environ.get("HOFFICE_OFFSCREEN"))
        super().__init__(type=Gtk.WindowType.POPUP if offscreen else Gtk.WindowType.TOPLEVEL,
                         title="HOffice")
        if offscreen:
            self.move(-6000, -6000)
        self.set_default_size(820, 600)
        self.get_style_context().add_class("start")
        icon = icons.app_icon("start", 128)
        if icon:
            self.set_icon(icon)
        header = Gtk.HeaderBar(show_close_button=True, title="HOffice")
        self.set_titlebar(header)
        open_button = Gtk.Button(label="파일 열기…")
        open_button.connect("clicked", lambda *_: self._choose())
        header.pack_end(open_button)
        hwp_button = Gtk.Button(label="새 한글 문서")
        hwp_button.connect("clicked", lambda *_: self._launch(formats.NEW_HWP))
        header.pack_end(hwp_button)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=24)
        box.pack_start(self._title("새로 만들기"), False, False, 0)
        box.pack_start(self._cards(), False, False, 0)
        box.pack_start(self._title("최근 문서"), False, False, 0)
        box.pack_start(self._recent(), True, True, 0)
        self.add(box)
        self.connect("destroy", Gtk.main_quit)

    @staticmethod
    def _title(text):
        label = Gtk.Label(label=text, xalign=0)
        label.get_style_context().add_class("panel-title")
        return label

    def _cards(self):
        row = Gtk.Box(spacing=14, homogeneous=True)
        for app, name in formats.APP_NAMES.items():
            card = Gtk.Button()
            card.get_style_context().add_class("app-card")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            icon = icons.app_icon(app, 64)
            if icon:
                box.pack_start(Gtk.Image.new_from_pixbuf(icon), False, False, 0)
            for text, style in ((name, "name"), (_KINDS[app], "kind")):
                label = Gtk.Label(label=text, wrap=True, justify=Gtk.Justification.CENTER)
                label.get_style_context().add_class(style)
                box.pack_start(label, False, False, 0)
            card.add(box)
            card.connect("clicked", lambda _b, a=app: self._launch(a))
            row.pack_start(card, True, True, 0)
        return row

    def _recent(self):
        listing = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        paths = [p for p in config.recent() if formats.app_for(p)]
        for path in paths:
            row = Gtk.ListBoxRow()
            row.path = path
            box = Gtk.Box(spacing=10, margin=6)
            icon = icons.app_icon(formats.app_for(path), 24)
            if icon:
                box.pack_start(Gtk.Image.new_from_pixbuf(icon), False, False, 0)
            box.pack_start(Gtk.Label(label=os.path.basename(path), xalign=0), False, False, 0)
            folder = Gtk.Label(label=os.path.dirname(path), xalign=1,
                               ellipsize=Pango.EllipsizeMode.MIDDLE)
            folder.get_style_context().add_class("recent-path")
            box.pack_end(folder, True, True, 0)
            row.add(box)
            listing.add(row)
        listing.connect("row-activated", lambda _l, row: self._launch(formats.app_for(row.path), row.path))
        listing.set_placeholder(self._placeholder())
        scroller = Gtk.ScrolledWindow(vexpand=True, shadow_type=Gtk.ShadowType.IN)
        scroller.add(listing)
        return scroller

    @staticmethod
    def _placeholder():
        label = Gtk.Label(label="아직 연 문서가 없습니다.", margin=30)
        label.show()
        return label

    def _choose(self):
        path = dialogs.choose_open(self)
        if not path:
            return
        app = formats.app_for(path)
        if app:
            self._launch(app, path)
        else:
            dialogs.message(self, "지원하지 않는 파일 형식입니다.", os.path.basename(path))

    def _launch(self, app, path=None):
        spawn(app, path)
        self.destroy()
