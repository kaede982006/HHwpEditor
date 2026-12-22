"""문서 아래에 나타나는 찾기·바꾸기 줄.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import Gdk, Gtk


class FindBar(Gtk.Revealer):
    def __init__(self, get_view):
        super().__init__(transition_type=Gtk.RevealerTransitionType.SLIDE_UP)
        self._view = get_view
        box = Gtk.Box(spacing=6, margin=6)
        self._text = Gtk.SearchEntry(placeholder_text="찾을 내용", width_chars=24)
        self._replacement = Gtk.Entry(placeholder_text="바꿀 내용", width_chars=20)
        self._text.connect("activate", lambda *_: self._find())
        for entry in (self._text, self._replacement):
            entry.connect("key-press-event", self._on_key)
            box.pack_start(entry, False, False, 0)
        for label, action in (
                ("이전", lambda: self._find(backward=True)), ("다음", self._find),
                ("바꾸기", lambda: self._replace(False)), ("모두 바꾸기", lambda: self._replace(True))):
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _b, a=action: a())
            box.pack_start(button, False, False, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON)
        close.set_tooltip_text("찾기 닫기")
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.connect("clicked", lambda *_: self.hide_bar())
        box.pack_end(close, False, False, 0)
        self.add(box)

    def show_bar(self):
        self.set_reveal_child(True)
        self._text.grab_focus()

    def hide_bar(self):
        self.set_reveal_child(False)
        self._view().focus_editor()

    def _on_key(self, _entry, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide_bar()
            return True
        return False

    def _find(self, backward=False):
        if self._text.get_text():
            self._view().find(self._text.get_text(), backward=backward)

    def _replace(self, everything):
        if self._text.get_text():
            self._view().find(self._text.get_text(), replace=self._replacement.get_text(),
                              everything=everything)
