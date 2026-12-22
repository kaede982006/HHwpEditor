"""네 앱이 함께 쓰는 문서 창: 제목줄, 리본, 상태줄, 파일 작업.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import tempfile
from pathlib import Path

from gi.repository import Gdk, Gio, GLib, Gtk

from .. import formats
from ..core import config
from . import dialogs, icons
from .findbar import FindBar
from .launch import spawn
from .ribbon import Ribbon

_CTRL, _SHIFT = Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK
_SHORTCUTS = {
    ("n", False): "app:new", ("o", False): "app:open", ("s", False): "app:save",
    ("s", True): "app:save_as", ("p", False): "app:print", ("f", False): "app:find",
    ("h", False): "app:find", ("w", False): "app:close",
    ("c", False): "app:copy", ("x", False): "app:cut", ("v", False): "app:paste",
    ("v", True): "app:paste_plain",
    ("plus", False): "app:zoom_in", ("equal", False): "app:zoom_in",
    ("minus", False): "app:zoom_out", ("0", False): "app:zoom_reset",
    ("z", False): "Undo", ("y", False): "Redo", ("z", True): "Redo",
}
_ENTRY_KEYS = {"c", "x", "v", "z", "y"}


def install_css():
    provider = Gtk.CssProvider()
    provider.load_from_path(str(config.DATA / "style.css"))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


class DocWindow(Gtk.Window):
    app = None

    def __init__(self):
        offscreen = bool(os.environ.get("HOFFICE_OFFSCREEN"))
        super().__init__(type=Gtk.WindowType.POPUP if offscreen else Gtk.WindowType.TOPLEVEL)
        if offscreen:  # 자동 시험용: 사용자 화면을 가리지 않는다
            self.move(-6000, -6000)
        self.view = self.path = None
        self.modified, self._mtime = False, None
        self.set_default_size(1240, 860)
        icon = icons.app_icon(self.app, 128)
        if icon:
            self.set_icon(icon)
        self.get_style_context().add_class(self.app)
        self._build()
        self.connect("delete-event", lambda *_: not self._may_close())
        self.connect("destroy", self._on_destroy)
        self.connect("key-press-event", self._on_key)
        self._accept_drops()

    # 앱마다 바꾸는 부분 ---------------------------------------------------
    def tabs(self):
        """리본 탭 선언."""
        raise NotImplementedError

    def create_view(self, path):
        """문서를 열고 준비되면 self.install(view)를 부른다."""
        raise NotImplementedError

    def wrap(self, view):
        """편집 화면 둘레에 앱 고유의 패널을 붙인다."""
        return view

    # 화면 구성 ----------------------------------------------------------
    def _build(self):
        self.header = Gtk.HeaderBar(show_close_button=True)
        self.set_titlebar(self.header)
        icon = icons.app_icon(self.app, 24)
        if icon:
            self.header.pack_start(Gtk.Image.new_from_pixbuf(icon))
        for command, name, tip in (("app:save", "save", "저장 (Ctrl+S)"),
                                   ("Undo", "undo", "실행 취소 (Ctrl+Z)"),
                                   ("Redo", "redo", "다시 실행 (Ctrl+Y)")):
            button = Gtk.Button(tooltip_text=tip, focus_on_click=False)
            button.add(icons.image(name, 18))
            button.connect("clicked", lambda _b, c=command: self.run(c))
            self.header.pack_start(button)
        self.header.pack_end(self._file_menu())
        self._body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(self._body)
        self.stack = Gtk.Stack(vexpand=True)
        spinner = Gtk.Spinner(active=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        spinner.set_size_request(48, 48)
        self.stack.add_named(spinner, "loading")
        self.ribbon = None
        self._body.pack_start(self.stack, True, True, 0)
        self.findbar = FindBar(lambda: self.view)
        self._body.pack_start(self.findbar, False, False, 0)
        self._body.pack_end(self._statusbar(), False, False, 0)
        self._refresh_title()

    def _file_menu(self):
        menu = Gio.Menu()
        new = Gio.Menu()
        for app, name in formats.APP_NAMES.items():
            new.append(name, f"win.new::{app}")
        new.insert(1, "한글 문서 (HWPX)", f"win.new::{formats.NEW_HWP}")
        files = Gio.Menu()
        files.append_submenu("새로 만들기", new)
        files.append("열기…", "win.run::app:open")
        self._recent_menu = Gio.Menu()
        files.append_submenu("최근 문서", self._recent_menu)
        output = Gio.Menu()
        for label, command in (("저장", "save"), ("다른 이름으로 저장…", "save_as"),
                               ("내보내기…", "export"), ("인쇄…", "print")):
            output.append(label, f"win.run::app:{command}")
        rest = Gio.Menu()
        rest.append("HOffice 정보", "win.run::app:about")
        rest.append("닫기", "win.run::app:close")
        for section in (files, output, rest):
            menu.append_section(None, section)
        group = Gio.SimpleActionGroup()
        for name, handler in (("run", self.run), ("new", spawn),
                              ("recent", self._open_path)):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            action.connect("activate", lambda _a, value, h=handler: h(value.get_string()))
            group.add_action(action)
        self.insert_action_group("win", group)
        button = Gtk.MenuButton(menu_model=menu, tooltip_text="파일 메뉴")
        button.add(Gtk.Label(label="파일"))
        button.connect("toggled", lambda *_: self._fill_recent())
        return button

    def _fill_recent(self):
        self._recent_menu.remove_all()
        for path in config.recent()[:10]:
            item = Gio.MenuItem.new(os.path.basename(path).replace("_", "__"), None)
            item.set_action_and_target_value("win.recent", GLib.Variant("s", path))
            self._recent_menu.append_item(item)

    def _statusbar(self):
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class("statusbar")
        self._status = Gtk.Label(xalign=0, ellipsize=3)
        self.info = Gtk.Label()
        bar.pack_start(self.info, False, False, 8)
        bar.pack_start(self._status, True, True, 0)
        for label, command, tip in (("−", "app:zoom_out", "축소"), (None, None, None),
                                    ("+", "app:zoom_in", "확대"), ("폭 맞춤", "app:fit_width", "창 폭에 맞춤"),
                                    ("쪽 맞춤", "app:fit_page", "한 쪽이 보이게")):
            if label is None:
                self._zoom_label = Gtk.Label(label="100%", width_chars=5)
                bar.pack_start(self._zoom_label, False, False, 0)
                continue
            button = Gtk.Button(label=label, tooltip_text=tip, relief=Gtk.ReliefStyle.NONE,
                                focus_on_click=False)
            button.connect("clicked", lambda _b, c=command: self.run(c))
            bar.pack_start(button, False, False, 0)
        return bar

    def status(self, text):
        self._status.set_text(text)

    # 문서 열기 -----------------------------------------------------------
    def open(self, path=None):
        self.path = os.path.abspath(path) if path else None
        self._refresh_title()
        self.stack.set_visible_child_name("loading")
        self.create_view(self.path)

    def install(self, view):
        self.view = view
        view.connect("state", lambda _v, name, value: self.ribbon.set_state(name, value))
        view.connect("modified", lambda _v, value: self._set_modified(value))
        view.connect("status", lambda _v, text: self.status(text))
        view.connect("zoomed", lambda _v, zoom: self._zoom_label.set_text(f"{round(zoom * 100)}%"))
        self.ribbon = Ribbon(self.tabs(), self.run, self.supports)
        self._body.pack_start(self.ribbon, False, False, 0)
        self._body.reorder_child(self.ribbon, 0)
        content = self.wrap(view)
        self.stack.add_named(content, "document")
        self.ribbon.show_all()
        content.show_all()
        self.stack.set_visible_child_name("document")
        self._remember_file()
        view.focus_editor()

    def open_failed(self, error):
        dialogs.message(self, "문서를 열지 못했습니다.", error)
        self.destroy()

    def _remember_file(self):
        self._mtime = os.stat(self.path).st_mtime_ns if self.path and os.path.exists(self.path) else None
        if self.path:
            config.add_recent(self.path)
        self._refresh_title()

    def _open_path(self, path):
        app = formats.app_for(path)
        if not app:
            dialogs.message(self, "지원하지 않는 파일 형식입니다.", os.path.basename(path))
        elif self._is_pristine() and app == self.app and self.can_reuse():
            self.reopen(path)
        else:
            spawn(app, path)

    def _is_pristine(self):
        return self.view is not None and not self.path and not self.modified

    def can_reuse(self):
        """빈 새 문서 창이면 새 창 대신 그 자리에서 열 수 있다."""
        return True

    def reopen(self, path):
        content = self.stack.get_child_by_name("document")
        view, self.view = self.view, None
        view.close()
        content.destroy()
        self.ribbon.destroy()
        self.ribbon = None
        self.open(path)

    # 명령 -------------------------------------------------------------
    def supports(self, command):
        return command.startswith("app:") or bool(self.view and self.view.supports(command))

    def run(self, command, args=None):
        if command.startswith("app:"):
            getattr(self, "do_" + command[4:])(**(args or {}))
        elif self.view:
            self.view.execute(command, args)

    def do_new(self):
        spawn(self.app)

    def do_open(self):
        path = dialogs.choose_open(self, self.app)
        if path:
            self._open_path(path)

    def do_find(self):
        self.findbar.show_bar()

    def do_copy(self):
        self.view.copy()

    def do_cut(self):
        self.view.copy(cut=True)

    def do_paste(self):
        self.view.paste()

    def do_paste_plain(self):
        self.view.paste(plain=True)

    def do_zoom_in(self):
        self.view.step_zoom(1)

    def do_zoom_out(self):
        self.view.step_zoom(-1)

    def do_zoom_reset(self):
        self.view.set_zoom(1)

    def do_fit_width(self):
        self.view.fit("width")

    def do_fit_page(self):
        self.view.fit("page")

    def do_about(self):
        dialogs.about(self, self.app)

    def do_close(self):
        self.close()

    def _on_key(self, _window, event):
        if not self.view or not event.state & _CTRL or event.state & Gdk.ModifierType.MOD1_MASK:
            return False
        name = (Gdk.keyval_name(event.keyval) or "").removeprefix("KP_")
        name = {"Add": "plus", "Subtract": "minus"}.get(name, name).lower()
        # 한글 자판 상태에서도 Ctrl+C 같은 단축키가 동작하도록 물리 키로 다시 찾는다.
        if not name.isascii() or name.startswith("hangul"):
            found, keyval, *_rest = Gdk.Keymap.get_for_display(
                self.get_display()).translate_keyboard_state(
                    event.hardware_keycode, Gdk.ModifierType(0), 0)
            name = (Gdk.keyval_name(keyval) or "").lower() if found else name
        if isinstance(self.get_focus(), (Gtk.Entry, Gtk.TextView)) and name in _ENTRY_KEYS:
            return False
        command = _SHORTCUTS.get((name, bool(event.state & _SHIFT)))
        if command:
            self.run(command)
        return bool(command)

    # 저장 -------------------------------------------------------------
    def _set_modified(self, value):
        self.modified = value
        self._refresh_title()

    def _refresh_title(self):
        name = os.path.basename(self.path) if self.path else "제목 없음"
        self.header.set_title(("● " if self.modified else "") + name)
        self.header.set_subtitle(formats.APP_NAMES[self.app])
        self.set_title(f"{name} — {formats.APP_NAMES[self.app]}")

    def do_save(self, then=None):
        if not self.view:
            return
        ext = formats.extension(self.path) if self.path else ""
        if not self.path or formats.native_extension(self.path) != ext:
            self.do_save_as(then)
            return
        if self._changed_on_disk() and not dialogs.confirm(
                self, "다른 프로그램이 이 파일을 바꾸었습니다.",
                "저장하면 그 변경 내용을 덮어씁니다.", "덮어쓰기"):
            return
        self._save_to(self.path, ext, then)

    def _changed_on_disk(self):
        try:
            return self._mtime is not None and os.stat(self.path).st_mtime_ns != self._mtime
        except OSError:
            return False

    def do_save_as(self, then=None):
        preferred = formats.native_extension(self.path) if self.path else next(iter(self.view.save_formats))
        path = dialogs.choose_save(self, "다른 이름으로 저장", self.save_choices(),
                                   self.path or os.path.expanduser("~/제목 없음"), preferred)
        if path:
            self._save_to(path, formats.extension(path), then)

    def save_choices(self):
        return self.view.save_formats

    def _save_to(self, path, ext, then=None):
        def done(error):
            if error:
                dialogs.message(self, "저장하지 못했습니다.", error)
                return
            self.path = path
            self._set_modified(False)
            self._remember_file()
            self.status("저장했습니다.")
            if then:
                then()
        self.status("저장하는 중…")
        self.view.save(path, ext, done)

    def do_export(self):
        choices = self.view.export_formats
        path = dialogs.choose_save(self, "내보내기", choices,
                                   self.path or os.path.expanduser("~/제목 없음"))
        if path:
            self.view.export(path, formats.extension(path), lambda error: (
                dialogs.message(self, "내보내지 못했습니다.", error) if error
                else self.status(f"{os.path.basename(path)}(으)로 내보냈습니다.")))

    def do_print(self):
        """PDF로 만들어 시스템 PDF 보기의 인쇄 창에 맡긴다."""
        name = os.path.splitext(os.path.basename(self.path or "문서"))[0]
        target = os.path.join(tempfile.mkdtemp(prefix="hoffice-print-"), f"{name}.pdf")

        def done(error):
            if error:
                dialogs.message(self, "인쇄용 문서를 만들지 못했습니다.", error)
                return
            self.status("PDF 보기에서 인쇄(Ctrl+P)를 선택해 주세요.")
            Gio.AppInfo.launch_default_for_uri(Path(target).as_uri(), None)
        self.view.export(target, "pdf", done)

    # 닫기 -------------------------------------------------------------
    def _may_close(self):
        if not self.view or not self.modified:
            return True
        answer = dialogs.ask_unsaved(self, os.path.basename(self.path or "제목 없음"))
        if answer == "save":
            self.do_save(then=self.destroy)
        return answer == "discard"

    def _on_destroy(self, *_args):
        # 자식 위젯과 타이머가 닫힌 문서를 건드리지 않도록 연결부터 끊는다.
        view, self.view = self.view, None
        if view:
            view.close()
        if Gtk.main_level():
            Gtk.main_quit()

    def _accept_drops(self):
        self.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.drag_dest_add_uri_targets()
        self.connect("drag-data-received", self._on_drop)

    def _on_drop(self, _widget, _context, _x, _y, data, _info, _time):
        for uri in data.get_uris():
            path = Gio.File.new_for_uri(uri).get_path()
            if path:
                self._open_path(path)
