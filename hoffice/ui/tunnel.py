"""LibreOffice 대화상자를 GTK 창에 그려 주고 입력을 되돌려 보낸다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import json

from gi.repository import Gdk, Gtk

from ..core import lok_ffi as ffi
from . import keys
from .tiles import paint_surface


def _pair(text, default):
    try:
        first, second = (int(v) for v in text.split(",")[:2])
        return first, second
    except (AttributeError, ValueError):
        return default


class _Surface(Gtk.DrawingArea):
    """대화상자나 그 안의 펼침 목록 하나를 그리는 영역."""

    def __init__(self, document, window_id, size):
        super().__init__(can_focus=True)
        self.doc, self.id, self.size = document, window_id, size
        self._image = None
        self._composing = ""
        mask = Gdk.EventMask
        self.add_events(mask.BUTTON_PRESS_MASK | mask.BUTTON_RELEASE_MASK | mask.SCROLL_MASK
                        | mask.POINTER_MOTION_MASK | mask.KEY_PRESS_MASK)
        self._im = Gtk.IMMulticontext()
        self._im.connect("commit", self._on_commit)
        self._im.connect("preedit-changed", self._on_preedit)
        for name, handler in (("draw", self._on_draw), ("button-press-event", self._on_press),
                              ("button-release-event", self._on_release),
                              ("motion-notify-event", self._on_motion),
                              ("scroll-event", self._on_scroll), ("key-press-event", self.on_key),
                              ("focus-in-event", lambda *_: self._im.focus_in()),
                              ("focus-out-event", lambda *_: self._im.focus_out()),
                              ("realize", lambda w: self._im.set_client_window(w.get_window()))):
            self.connect(name, handler)
        self.resize(size)

    def resize(self, size):
        self.size = size
        self.set_size_request(*size)
        self.refresh()

    def refresh(self):
        self._image = None
        self.queue_draw()

    def _on_draw(self, _widget, cr):
        width, height = self.size
        if self._image is None:
            self._image = paint_surface(width, height, lambda buffer: self.doc.paint_window(
                self.id, buffer, 0, 0, width, height))
        cr.set_source_surface(self._image, 0, 0)
        cr.paint()
        return True

    def _mouse(self, kind, event, count, buttons):
        self.doc.window_mouse(self.id, kind, event.x, event.y, count, buttons,
                              keys.modifiers(event.state))
        return True

    def _on_press(self, _widget, event):
        self.grab_focus()
        count = 2 if event.type == Gdk.EventType._2BUTTON_PRESS else 1
        return self._mouse(ffi.MOUSE_DOWN, event, count, keys.button_mask(event.button))

    def _on_release(self, _widget, event):
        return self._mouse(ffi.MOUSE_UP, event, 1, keys.button_mask(event.button))

    def _on_motion(self, _widget, event):
        return self._mouse(ffi.MOUSE_MOVE, event, 1, keys.buttons(event.state))

    def _on_scroll(self, _widget, event):
        code = {Gdk.ScrollDirection.UP: 1025, Gdk.ScrollDirection.DOWN: 1024}.get(event.direction)
        if code:
            self.doc.window_key(self.id, 0, code)
        return True

    def on_key(self, _widget, event):
        if self._im.filter_keypress(event):
            return True
        pair = keys.translate(event)
        if pair:
            self.doc.window_key(self.id, *pair)
        return bool(pair)

    def _on_commit(self, _context, text):
        composing, self._composing = self._composing, ""
        if composing or not text.isascii():
            self.doc.compose(text, commit=True, window=self.id)
            return
        for char in text:
            self.doc.window_key(self.id, ord(char), 0)

    def _on_preedit(self, context):
        text = context.get_preedit_string()[0]
        if text or self._composing:
            self._composing = text
            self.doc.compose(text, window=self.id)


class DialogTunnel:
    """LOK의 WINDOW 콜백에 따라 대화상자 창을 만들고 없앤다."""

    def __init__(self, document, parent):
        self._doc, self._parent, self._windows = document, parent, {}
        document.listeners.append(self._on_event)

    @property
    def open_ids(self):
        return list(self._windows)

    def _on_event(self, kind, payload):
        if kind != ffi.Cb.WINDOW:
            return
        info = json.loads(payload)
        window_id, action = int(info["id"]), info.get("action")
        if action == "created":
            self._create(window_id, info)
            return
        entry = self._windows.get(window_id)
        if not entry:
            return
        window, surface = entry
        if action == "invalidate":
            surface.refresh()
        elif action == "size_changed":
            surface.resize(_pair(info.get("size"), surface.size))
            window.resize(1, 1)
        elif action == "title_changed":
            window.set_title(info.get("title", ""))
        elif action in ("show", "hide"):
            window.set_visible(action == "show")
        elif action == "close":
            del self._windows[window_id]
            window.destroy()

    def _create(self, window_id, info):
        kind, size = info.get("type"), _pair(info.get("size"), (0, 0))
        if kind not in ("dialog", "child") or min(size) <= 0:
            return
        surface = _Surface(self._doc, window_id, size)
        if kind == "child":
            window = self._popup(info)
        else:
            window = Gtk.Window(title=info.get("title", ""), resizable=False,
                                transient_for=self._parent, destroy_with_parent=True,
                                window_position=Gtk.WindowPosition.CENTER_ON_PARENT)
            window.set_type_hint(Gdk.WindowTypeHint.DIALOG)
            window.connect("delete-event", lambda *_: self._doc.close_window(window_id) or True)
        window.add(surface)
        self._windows[window_id] = (window, surface)
        window.show_all()
        surface.grab_focus()

    def _popup(self, info):
        window = Gtk.Window(type=Gtk.WindowType.POPUP)
        parent = self._windows.get(int(info.get("parentId", 0) or 0))
        x, y = _pair(info.get("position"), (0, 0))
        if parent:
            _ok, left, top = parent[1].get_window().get_origin()
            window.set_transient_for(parent[0])
            x, y = x + left, y + top
        window.move(x, y)
        return window

    def close_all(self):
        for window_id in self.open_ids:
            self._doc.close_window(window_id)
