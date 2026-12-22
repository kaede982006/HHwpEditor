"""앱 창을 화면 밖에서 실제로 띄워 조작하는 시험 도구.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import atexit
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOFFICE_OFFSCREEN"] = "1"
# 시험이 사용자의 최근 문서 목록을 건드리지 않게 한다.
_CONFIG = tempfile.mkdtemp(prefix="hoffice-test-")
atexit.register(shutil.rmtree, _CONFIG, ignore_errors=True)
os.environ["XDG_CONFIG_HOME"] = _CONFIG

from hoffice.__main__ import _load_toolkit, _window_class  # noqa: E402

Gtk = _load_toolkit()
import cairo  # noqa: E402
from gi.repository import Gdk, GLib  # noqa: E402

from hoffice.ui.window import install_css  # noqa: E402

install_css()


def pump(seconds=0.3, until=None):
    """메인 루프를 돌린다. until이 참이 되면 바로 끝낸다."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if until and until():
            return True
        time.sleep(0.005)
    return until is None


def open_window(app, path=None, timeout=20):
    window = _window_class(app)()
    window.show_all()
    window.open(str(path) if path else None)
    assert pump(timeout, lambda: window.view is not None), "문서가 열리지 않았습니다"
    pump(0.5)
    return window


def screenshot(widget, path):
    """GTK 위젯을 PNG로 저장한다."""
    pump(0.2)
    alloc = widget.get_allocation()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, alloc.width, alloc.height)
    widget.draw(cairo.Context(surface))
    surface.write_to_png(str(path))


class NoInputMethod:
    """시험 컴퓨터의 입력기 설정에 결과가 흔들리지 않게 한다."""
    def filter_keypress(self, _event):
        return False

    def set_cursor_location(self, _area):
        pass

    reset = focus_in = focus_out = lambda self: None


def key(canvas, name, state=0):
    """키 하나를 편집 영역의 실제 처리 경로로 보낸다."""
    canvas._im = NoInputMethod()
    canvas._on_key(canvas.area, SimpleNamespace(
        keyval=Gdk.keyval_from_name(name), state=Gdk.ModifierType(state)))


def click(canvas, x, y, count=1, button=1):
    """문서 좌표(twip)를 클릭한다."""
    from hoffice.core import lok_ffi as ffi
    mask = {1: 1, 3: 4}[button]
    canvas.doc.mouse(ffi.MOUSE_DOWN, x, y, count, mask, 0)
    canvas.doc.mouse(ffi.MOUSE_UP, x, y, count, mask, 0)
