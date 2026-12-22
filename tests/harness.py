"""편집기 창을 화면 밖에서 실제로 띄워 조작하는 시험 도구.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import atexit
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HHWPEDITOR_OFFSCREEN"] = "1"
# 시험이 사용자의 설정과 최근 문서를 건드리지 않게 한다.
_CONFIG = tempfile.mkdtemp(prefix="hhwpeditor-test-")
atexit.register(shutil.rmtree, _CONFIG, ignore_errors=True)
os.environ["XDG_CONFIG_HOME"] = _CONFIG

from hhwpeditor.__main__ import load_toolkit  # noqa: E402

load_toolkit()
from gi.repository import Gdk, Gtk  # noqa: E402

from hhwpeditor.ui import dialogs  # noqa: E402
from hhwpeditor.ui.window import EditorWindow  # noqa: E402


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


def wait(until, what, seconds=20):
    assert pump(seconds, until), f"시간 초과: {what}"


class Editor:
    """창 하나와, 사용자가 하듯 키보드와 메뉴로 다루는 방법들. 상자에는 미리 정한 답을 준다."""

    def __init__(self, path=None, open_window=None):
        self.asked, self.answers, self.save_path, self.opened = [], [], None, []
        self._patches = [mock.patch.object(dialogs, "message", self._answer),
                         mock.patch.object(dialogs, "choose_save", lambda *_args: self.save_path),
                         mock.patch.object(EditorWindow, "open_uri", lambda _w, uri: self.opened.append(uri))]
        for patch in self._patches:
            patch.start()
        self.window = EditorWindow(str(path) if path else None, open_window)
        self.view = self.window.view
        self.closed = False
        self.window.connect("destroy", lambda _w: setattr(self, "closed", True))
        wait(lambda: self.window._ready, "편집 화면 준비")
        if path:
            self.wait_status(Path(path).name)

    def _answer(self, _parent, text, title="", kind="info", buttons=("확인",)):
        self.asked.append(f"{title}\n{text}".strip())
        return self.answers.pop(0) if self.answers else buttons[-1]

    def close(self):
        for patch in self._patches:
            patch.stop()
        if not self.closed:
            self.window.destroy()

    def js(self, body):
        """화면에서 스크립트를 돌리고 결과를 돌려준다."""
        result = []
        self.view.call(f"return JSON.stringify(await (async () => {{ {body} }})() ?? null)",
                       lambda value, error: result.append((value, error)))
        wait(lambda: result, "스크립트")
        value, error = result[0]
        assert error is None, error
        return json.loads(value.to_string())

    def status(self):
        return self.js("return document.getElementById('sb-message').textContent")

    def wait_status(self, text, seconds=20):
        deadline = time.monotonic() + seconds
        while text not in (status := self.status()):
            assert time.monotonic() < deadline, f"상태 표시줄: {status!r}, 기다린 말: {text!r}"
            pump(0.1)

    def command(self, name):
        """메뉴 항목을 누른다."""
        clicked = self.js(f"""const item = document.querySelector('.md-item[data-cmd="{name}"]');
            item.closest('.menu-item').querySelector('.menu-title')
              .dispatchEvent(new MouseEvent('mousedown', {{bubbles: true}}));
            item.click();
            return !item.classList.contains('disabled');""")
        assert clicked, f"쓸 수 없는 메뉴: {name}"

    def new_document(self):
        self.js("document.querySelectorAll('.home-action')[1].click()")
        wait(lambda: self.title().startswith("새 문서"), "새 문서")
        pump(0.5)

    def title(self):
        return self.window.get_title()

    def close_window(self):
        self.window.emit("delete-event", Gdk.Event.new(Gdk.EventType.DELETE))

    def screenshot(self, path):
        pump(0.3)
        result = []
        from gi.repository import WebKit2
        self.view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None,
                               lambda view, r: result.append(view.get_snapshot_finish(r)))
        wait(lambda: result, "화면 그림")
        result[0].write_to_png(str(path))
