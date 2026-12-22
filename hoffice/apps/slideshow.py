"""전체 화면 슬라이드 쇼.

편집 안내 문구가 보이지 않도록 화면 타일이 아니라 PNG 내보내기로 그린다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
import json
import os
import shutil
import tempfile

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from ..core.engine import EngineError

_NEXT = {Gdk.KEY_Right, Gdk.KEY_Down, Gdk.KEY_Page_Down, Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_n}
_BACK = {Gdk.KEY_Left, Gdk.KEY_Up, Gdk.KEY_Page_Up, Gdk.KEY_BackSpace, Gdk.KEY_p}
_MAX_SIDE = 3840


class SlideShow(Gtk.Window):
    def __init__(self, parent, document, start, on_end):
        offscreen = bool(os.environ.get("HOFFICE_OFFSCREEN"))
        super().__init__(type=Gtk.WindowType.POPUP if offscreen else Gtk.WindowType.TOPLEVEL,
                         title="슬라이드 쇼")
        if offscreen:
            self.move(-6000, -6000)
        else:
            self.set_transient_for(parent)
        self._doc, self._on_end = document, on_end
        self._folder = tempfile.mkdtemp(prefix="hoffice-show-")
        self._images, self._finished = {}, False
        self.index, self._count = start, document.parts
        self._area = Gtk.DrawingArea(can_focus=True)
        self._area.connect("draw", self._on_draw)
        self.add(self._area)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK)
        self.connect("key-press-event", self._on_key)
        self.connect("button-press-event", self._on_button)
        self.connect("destroy", self._on_destroy)
        self.show_all()
        self.fullscreen()
        window = self.get_window()
        window.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), "none"))
        self._area.grab_focus()

    def _size(self):
        width, height = self._doc.size()
        geometry = self.get_display().get_monitor(0).get_geometry()
        ratio = min(geometry.width / width, geometry.height / height, _MAX_SIDE / max(width, height))
        return round(width * ratio), round(height * ratio)

    def slide(self, index):
        """슬라이드 그림. 한 번 만든 것은 다시 쓴다."""
        if index not in self._images:
            width, height = self._size()
            path = os.path.join(self._folder, f"{index}.png")
            options = json.dumps({"PixelWidth": {"type": "long", "value": str(width)},
                                  "PixelHeight": {"type": "long", "value": str(height)}})
            self._doc.part = index
            try:
                self._doc.save(path, "png", options)
                self._images[index] = GdkPixbuf.Pixbuf.new_from_file(path)
            except (EngineError, GLib.Error):
                self._images[index] = None
        return self._images[index]

    def _on_draw(self, area, cr):
        cr.set_source_rgb(0, 0, 0)
        cr.paint()
        if self.index >= self._count:
            cr.set_source_rgb(0.8, 0.8, 0.8)
            cr.set_font_size(20)
            cr.move_to(24, 40)
            cr.show_text("슬라이드 쇼가 끝났습니다. 누르면 돌아갑니다.")
            return True
        image = self.slide(self.index)
        if image:
            width, height = area.get_allocated_width(), area.get_allocated_height()
            ratio = min(width / image.get_width(), height / image.get_height())
            cr.translate((width - image.get_width() * ratio) / 2,
                         (height - image.get_height() * ratio) / 2)
            cr.scale(ratio, ratio)
            Gdk.cairo_set_source_pixbuf(cr, image, 0, 0)
            cr.paint()
        return True

    def step(self, delta):
        if self.index + delta > self._count:
            self.destroy()
            return
        self.index = max(0, self.index + delta)
        self._area.queue_draw()

    def _on_key(self, _window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
        elif event.keyval in _NEXT:
            self.step(1)
        elif event.keyval in _BACK:
            self.step(-1)
        elif event.keyval == Gdk.KEY_Home:
            self.step(-self.index)
        return True

    def _on_button(self, _window, event):
        self.step(-1 if event.button == 3 else 1)
        return True

    def _on_destroy(self, *_args):
        if not self._finished:
            self._finished = True
            shutil.rmtree(self._folder, ignore_errors=True)
            self._on_end(min(self.index, self._count - 1))
