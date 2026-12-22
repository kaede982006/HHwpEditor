"""여러 형식을 한꺼번에 내보내고 받는 클립보드.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import Gdk, Gtk

_SELECTION = Gdk.SELECTION_CLIPBOARD
_TEXT_TARGETS = ("UTF8_STRING", "text/plain;charset=utf-8", "text/plain")
_PASTE_ORDER = ("application/x-hoffice-diagram", "text/html", "image/png")


class RichClipboard:
    """위젯 하나를 주인으로 삼아 {mime: bytes}를 클립보드에 올린다."""

    def __init__(self, widget):
        self._widget, self._data, self._owned = widget, {}, False
        widget.connect("selection-get", self._on_get)
        widget.connect("selection-clear-event", self._on_clear)

    @property
    def owned(self):
        return self._owned

    def offer(self, data):
        data = {mime: value for mime, value in data.items() if value}
        if not data:
            return
        self._data = dict(data)
        Gtk.selection_clear_targets(self._widget, _SELECTION)
        for mime in data:
            names = _TEXT_TARGETS if mime == "text/plain" else (mime,)
            for name in names:
                Gtk.selection_add_target(
                    self._widget, _SELECTION, Gdk.Atom.intern(name, False), 0)
        self._owned = Gtk.selection_owner_set(
            self._widget, _SELECTION, Gtk.get_current_event_time())

    def _on_get(self, _widget, selection, _info, _time):
        target = selection.get_target()
        name = target.name()
        value = self._data.get("text/plain" if name in _TEXT_TARGETS else name)
        if value:
            selection.set(target, 8, value)

    def _on_clear(self, _widget, _event):
        self._owned = False
        return False


def read_best():
    """클립보드에서 가장 풍부한 형식을 (mime, bytes)로 읽는다. 없으면 None."""
    board = Gtk.Clipboard.get(_SELECTION)
    found, targets = board.wait_for_targets()
    names = {atom.name() for atom in targets} if found else set()
    for mime in _PASTE_ORDER:
        if mime in names:
            content = board.wait_for_contents(Gdk.Atom.intern(mime, False))
            if content and content.get_data():
                return mime, content.get_data()
    image = board.wait_for_image() if any(n.startswith("image/") for n in names) else None
    if image:
        ok, data = image.save_to_bufferv("png", [], [])
        if ok:
            return "image/png", data
    text = board.wait_for_text()
    return ("text/plain;charset=utf-8", text.encode()) if text else None
