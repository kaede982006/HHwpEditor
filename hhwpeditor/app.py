"""앱: 창을 만들고, 이미 떠 있는 앱에 새 문서를 넘긴다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os

from gi.repository import Gio, Gtk

from .ui.window import EditorWindow


class Application(Gtk.Application):
    def __init__(self):
        flags = Gio.ApplicationFlags.HANDLES_OPEN
        if os.environ.get("HHWPEDITOR_OFFSCREEN"):
            flags |= Gio.ApplicationFlags.NON_UNIQUE
        super().__init__(application_id="org.hhwpeditor.HHwpEditor", flags=flags)

    def do_activate(self):
        self.open_window()

    def do_open(self, files, _count, _hint):
        for file in files:
            self.open_window(file.get_path())

    def open_window(self, path=None):
        """문서마다 창 하나. 이미 열린 문서면 그 창을 앞으로 가져온다."""
        window = next((w for w in self.get_windows() if path and w.shows(path)), None)
        if not window:
            window = EditorWindow(path, self.open_window)
            self.add_window(window)
        window.present()
