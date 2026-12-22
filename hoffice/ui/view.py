"""문서 보기의 공통 약속. 엔진이 달라도 창은 이 인터페이스만 쓴다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import GObject, Gtk


class DocView(Gtk.Box):
    """편집 화면 하나. 저장·내보내기는 끝나면 done(error 또는 None)을 부른다."""

    __gsignals__ = {
        "state": (GObject.SignalFlags.RUN_FIRST, None, (str, str)),
        "modified": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
        "status": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "zoomed": (GObject.SignalFlags.RUN_FIRST, None, (float,)),
    }
    save_formats = {}
    export_formats = {}

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)

    def execute(self, command, args=None):
        raise NotImplementedError

    def supports(self, _command):
        return True

    def save(self, path, ext, done):
        raise NotImplementedError

    def export(self, path, ext, done):
        raise NotImplementedError

    def copy(self, cut=False):
        raise NotImplementedError

    def paste(self, plain=False):
        raise NotImplementedError

    def find(self, text, backward=False, replace=None, everything=False):
        raise NotImplementedError

    def set_zoom(self, zoom):
        raise NotImplementedError

    def step_zoom(self, direction):
        raise NotImplementedError

    def fit(self, _mode):
        """mode는 'width' 또는 'page'."""

    def focus_editor(self):
        raise NotImplementedError

    def close(self):
        """엔진 자원을 돌려준다."""
