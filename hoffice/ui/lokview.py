"""LibreOffice 엔진으로 편집하는 문서 보기.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import json

from gi.repository import Gtk

from .. import formats
from ..core import engine
from ..core.lok_ffi import Cb
from .canvas import LokCanvas
from .ribbon import typed
from .tunnel import DialogTunnel
from .view import DocView

_MIN_ZOOM_CHANGE = 0.001


class LokView(DocView):
    def __init__(self, document, app):
        super().__init__()
        self.doc = document
        self.save_formats = (formats.SAVE_DRAW if app == formats.DESIGN else formats.SAVE[app])
        self.export_formats = formats.EXPORT[app]
        self.canvas = LokCanvas(document)
        self.canvas.connect("lok-event", self._on_event)
        self._zoom_seen = self.canvas.zoom
        self.canvas.connect("view-changed", self._on_view_changed)
        self.pack_start(self.canvas, True, True, 0)
        self.tunnel = None

    def attach_window(self, window):
        self.tunnel = DialogTunnel(self.doc, window)

    # 명령 -------------------------------------------------------------
    def execute(self, command, args=None):
        self.doc.uno(command, args)
        self.focus_editor()

    def copy(self, cut=False):
        self.canvas.copy(cut)

    def paste(self, plain=False):
        self.canvas.paste(plain)

    def find(self, text, backward=False, replace=None, everything=False):
        action = (2 if replace is not None else 0) + (1 if everything else 0)
        args = {"SearchItem.SearchString": typed("string", text),
                "SearchItem.ReplaceString": typed("string", replace or ""),
                "SearchItem.Backward": typed("boolean", backward),
                "SearchItem.Command": typed("long", action)}
        self.doc.uno("ExecuteSearch", args)

    def set_zoom(self, zoom):
        self.canvas.set_zoom(zoom)

    def step_zoom(self, direction):
        self.canvas.step_zoom(direction)

    def fit(self, mode):
        self.canvas.fit_width() if mode == "width" else self.canvas.fit_page()

    def focus_editor(self):
        self.canvas.area.grab_focus()

    def _on_view_changed(self, canvas):
        if abs(canvas.zoom - self._zoom_seen) > _MIN_ZOOM_CHANGE:
            self._zoom_seen = canvas.zoom
            self.emit("zoomed", canvas.zoom)

    # 저장 -------------------------------------------------------------
    def save(self, path, ext, done):
        self._write(lambda: self.doc.save(path, ext, take_ownership=True), done)

    def export(self, path, ext, done):
        self._write(lambda: self.doc.save(path, ext), done)

    def _write(self, action, done):
        """저장이 끝날 때까지 편집을 막아 반쯤 바뀐 문서가 저장되지 않게 한다."""
        self.set_sensitive(False)

        def finish(_result, error):
            self.set_sensitive(True)
            done(error)
        engine.run_async(action, finish)

    def close(self):
        if self.tunnel:
            self.tunnel.close_all()
        self.doc.close()

    # 이벤트 ------------------------------------------------------------
    def _on_event(self, _canvas, kind, payload):
        if kind == Cb.STATE_CHANGED:
            self._on_state(payload)
        elif kind == Cb.CONTEXT_MENU:
            self._context_menu(json.loads(payload).get("menu", []))
        elif kind == Cb.SEARCH_NOT_FOUND:
            self.emit("status", f"'{payload}'을(를) 찾을 수 없습니다.")
        elif kind == Cb.HYPERLINK_CLICKED:
            self._open_link(payload)
        elif kind == Cb.ERROR:
            self._on_error(payload)

    def _on_state(self, payload):
        if payload.startswith("{"):
            info = json.loads(payload)
            command, value = info.get("commandName", ""), str(info.get("state", ""))
        else:
            command, _eq, value = payload.partition("=")
        command = command.removeprefix(".uno:")
        if command == "ModifiedStatus":
            self.emit("modified", value == "true")
        self.emit("state", command, value)

    def _on_error(self, payload):
        try:
            message = json.loads(payload).get("message") or payload
        except ValueError:
            message = payload
        self.emit("status", message)

    def _open_link(self, uri):
        """문서 속 링크는 웹과 메일만, 주소를 보여 주고 확인받은 뒤 연다."""
        if not uri.startswith(("http://", "https://", "mailto:")):
            self.emit("status", "안전하지 않은 형식의 링크라 열지 않았습니다.")
            return
        dialog = Gtk.MessageDialog(
            transient_for=self.get_toplevel(), modal=True,
            message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.OK_CANCEL,
            text="이 링크를 열까요?", secondary_text=uri)
        if dialog.run() == Gtk.ResponseType.OK:
            Gtk.show_uri_on_window(self.get_toplevel(), uri, Gtk.get_current_event_time())
        dialog.destroy()

    def _context_menu(self, items):
        menu = self._build_menu(items)
        menu.attach_to_widget(self.canvas.area, None)
        menu.show_all()
        menu.popup_at_pointer(None)

    def _build_menu(self, items):
        menu = Gtk.Menu()
        for item in items:
            if item.get("type") == "separator":
                menu.append(Gtk.SeparatorMenuItem())
                continue
            entry = Gtk.MenuItem(label=item.get("text", "").replace("~", ""))
            entry.set_sensitive(item.get("enabled") != "false")
            if item.get("type") == "menu":
                entry.set_submenu(self._build_menu(item.get("menu", [])))
            else:
                command = item.get("command", "").removeprefix(".uno:")
                entry.connect("activate", lambda _w, c=command: self._menu_command(c))
            menu.append(entry)
        return menu

    def _menu_command(self, command):
        clipboard = {"Copy": self.copy, "Cut": lambda: self.copy(cut=True), "Paste": self.paste}
        clipboard.get(command, lambda: self.execute(command))()
