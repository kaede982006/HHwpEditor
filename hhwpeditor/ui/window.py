"""편집기 창. 메뉴와 도구 모음은 모두 편집 화면(HOP)에 있고, 창은 화면과 운영체제를 잇는다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

from gi.repository import Gdk, GLib, Gtk, WebKit2

from ..core import config
from . import dialogs
from .commands import Commands
from .webview import HOME, EditorView

_SIZE = (1200, 860)
_MARGIN = 80  # 화면 가장자리에 남기는 여백
# 시험은 사용자의 화면에 창을 띄우지 않는다.
_BASE = Gtk.OffscreenWindow if os.environ.get("HHWPEDITOR_OFFSCREEN") else Gtk.Window


class EditorWindow(_BASE):
    def __init__(self, path=None, open_window=None):
        super().__init__(title="HHwpEditor")
        self.set_icon_name("hhwpeditor")
        self._pending = path
        self._open_window = open_window
        self._ready = False
        self._dropped = []
        self.commands = Commands(self)
        self.view = EditorView(self.commands, str(config.folder("web")))
        self.view.connect("script-dialog", self._on_script_dialog)
        self.view.connect("web-process-terminated", self._on_crash)
        self.view.connect("drag-data-received", self._on_drag_data)
        self.view.connect("drag-leave", lambda *_: self.view.emit_event("tauri://drag-leave"))
        self.view.connect("drag-drop", self._on_drop)
        self.connect("delete-event", self._on_delete)
        self.connect("destroy", lambda _w: self.commands.close())
        self.add(self.view)
        self._restore_size()
        self.show_all()  # 숨은 보기에 읽어 들이면 화면 크기를 0으로 알고 배율을 잘못 잡는다
        self.view.load_uri(HOME)
        self.view.grab_focus()

    # 편집 화면이 쓰는 것 (Commands의 host) ------------------------------------
    def dialog_parent(self):
        return self if self.is_toplevel() else None

    def document_path(self):
        return self.commands.documents.current_path()

    def shows(self, path):
        current = self._pending or self.document_path()
        return bool(current) and os.path.realpath(current) == os.path.realpath(path)

    def take_pending_paths(self):
        self._ready = True
        path, self._pending = self._pending, None
        return [path] if path else []

    def open_new_window(self):
        if self._open_window:
            self._open_window()

    def open_uri(self, uri):
        Gtk.show_uri_on_window(self.dialog_parent(), uri, Gdk.CURRENT_TIME)

    def leave(self):
        """화면이 저장 여부를 다 물은 뒤에 부른다. 화면에 답을 보낸 다음 창을 없앤다."""
        if not self.is_maximized():
            config.update(window=list(self.get_size()))
        GLib.idle_add(self.destroy)

    # 창 -------------------------------------------------------------------
    def _restore_size(self):
        saved = config.load().get("window")
        size = saved if isinstance(saved, list) and len(saved) == 2 and all(
            isinstance(v, int) and v > 0 for v in saved) else _SIZE
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        area = monitor.get_workarea()
        self.set_default_size(min(size[0], area.width - _MARGIN), min(size[1], area.height - _MARGIN))

    def _on_delete(self, *_args):
        if not self._ready:
            self.leave()
        elif not self.view.get_is_web_process_responsive():
            if dialogs.message(self.dialog_parent(), "강제로 닫으면 저장하지 않은 내용이 사라집니다.",
                               "편집 화면이 응답하지 않습니다.", "warning", ("기다리기", "강제로 닫기")) == "강제로 닫기":
                self.leave()
        else:
            self.view.emit_event("tauri://close-requested")
        return True

    def _on_crash(self, *_args):
        self._ready = False
        dialogs.message(self.dialog_parent(), "저장하지 않은 내용은 되살릴 수 없습니다. 마지막으로 저장한 파일은 그대로입니다.",
                        "편집 엔진이 멈췄습니다.", "error")
        self._pending = self.document_path()
        self.view.load_uri(HOME)

    def _on_script_dialog(self, _view, dialog):
        """화면의 alert와 confirm을 앱의 상자로 보여 준다."""
        kind = dialog.get_dialog_type()
        if kind == WebKit2.ScriptDialogType.CONFIRM:
            answer = dialogs.message(self.dialog_parent(), dialog.get_message(), kind="question",
                                     buttons=("확인", "취소"))
            dialog.confirm_set_confirmed(answer == "확인")
            return True
        if kind == WebKit2.ScriptDialogType.ALERT:
            dialogs.message(self.dialog_parent(), dialog.get_message())
            return True
        return False

    # 끌어다 놓기 -------------------------------------------------------------
    def _on_drag_data(self, _view, _context, _x, _y, data, _info, _time):
        """한글 문서를 끌고 있을 때만 가로챈다. 그림은 화면이 직접 받는다."""
        paths = [unquote(urlsplit(uri).path) for uri in data.get_uris() or () if uri.startswith("file:")]
        documents = [path for path in paths if config.extension(path) in config.DOCUMENT_EXTENSIONS]
        if documents and documents != self._dropped:
            self._dropped = documents
            self.view.emit_event("tauri://drag-enter", {"paths": documents})

    def _on_drop(self, _view, context, _x, _y, time):
        documents, self._dropped = self._dropped, []
        if not documents:
            return False
        self.view.emit_event("tauri://drag-drop", {"paths": documents})
        self.view.emit_event("hop-open-paths", {"paths": [str(Path(path)) for path in documents]})
        Gtk.drag_finish(context, True, False, time)
        return True
