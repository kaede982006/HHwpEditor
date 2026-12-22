"""한글 문서 보기: WebKit 안에서 HOP의 rhwp 엔진과 HOffice 편집기를 돌린다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import base64
import json
import mimetypes
import os
import tempfile
from pathlib import Path

import gi
gi.require_version("WebKit2", "4.1")
from gi.repository import GdkPixbuf, Gio, GLib, Gtk, WebKit2  # noqa: E402

from .. import formats  # noqa: E402
from ..core import config  # noqa: E402
from ..ui.canvas import ZOOM_STEPS  # noqa: E402
from ..ui.clipboard import RichClipboard, read_best  # noqa: E402
from ..ui.view import DocView  # noqa: E402

_WEB = Path(__file__).parent / "web"
_MM_PER_PX = 25.4 / 96
_PASSWORD_HINTS = ("비밀번호", "암호", "password", "encrypt")
_COMMANDS = {
    "Bold", "Italic", "Underline", "Strikeout", "SuperScript", "SubScript", "CharFontName",
    "FontHeight", "Grow", "Shrink", "Color", "CharBackColor", "LeftPara", "CenterPara",
    "RightPara", "JustifyPara", "SpacePara1", "SpacePara15", "SpacePara2", "Undo", "Redo",
    "SelectAll", "InsertPagebreak", "InsertRowsAfter", "InsertColumnsAfter", "DeleteRows",
    "DeleteColumns", "DeleteTable", "InsertTable"}
_UNSUPPORTED_APP = {"app:styles", "app:shapes"}


def _color(value):
    """UNO 색 번호를 CSS 색으로. -1(자동)은 글자색 검정, 배경 흰색으로 쓴다."""
    return None if value < 0 else f"#{value:06x}"


class HwpView(DocView):
    save_formats = {ext: formats.SAVE[formats.WRITER][ext] for ext in ("hwpx", "hwp")}
    export_formats = {"pdf": "PDF 문서", "html": "웹 페이지"}

    def __init__(self, path=None):
        super().__init__()
        self._path, self._zoom, self._on_ready = path, 1.0, None
        self._ask_password, self._opened = None, None
        context = WebKit2.WebContext.new_ephemeral()
        context.register_uri_scheme("hoffice", self._serve)
        security = context.get_security_manager()
        security.register_uri_scheme_as_cors_enabled("hoffice")
        security.register_uri_scheme_as_secure("hoffice")
        self.web = WebKit2.WebView.new_with_context(context)
        manager = self.web.get_user_content_manager()
        manager.register_script_message_handler("hoffice")
        manager.connect("script-message-received::hoffice", self._on_message)
        self.web.connect("decide-policy", self._on_policy)
        self.web.connect("web-process-terminated", lambda *_: self.emit(
            "status", "한글 문서 엔진이 멈췄습니다. 저장된 파일을 다시 열어 주세요."))
        self.clipboard = RichClipboard(self.web)
        self.pack_start(self.web, True, True, 0)
        self.web.load_uri("hoffice://app/index.html")

    @classmethod
    def open(cls, path, ask_password, done):
        """문서를 열어 done(view, error)를 부른다. path가 없으면 새 문서다."""
        view = cls(path)
        view._ask_password, view._opened = ask_password, done
        view._on_ready = lambda: view._load(None)
        return view

    # 웹 화면과의 통신 -------------------------------------------------------
    def _serve(self, request):
        name = request.get_path().lstrip("/")
        if name == "document" and self._path:
            target = Path(self._path)
        elif name.startswith("fonts/"):
            target = config.DATA / "fonts" / os.path.basename(name)
        else:
            target = (_WEB / name).resolve()
            if not target.is_relative_to(_WEB):
                target = Path("/nonexistent")
        try:
            data = target.read_bytes()
        except OSError as error:
            request.finish_error(GLib.Error(str(error), "hoffice", 404))
            return
        mime = {".wasm": "application/wasm", ".js": "text/javascript"}.get(
            target.suffix) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        request.finish(Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data)), len(data), mime)

    @staticmethod
    def _on_policy(_web, decision, kind):
        """문서 내용이 어떤 주소로든 화면을 옮기지 못하게 한다."""
        if kind != WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        if uri.startswith("hoffice://app/"):
            return False
        decision.ignore()
        return True

    def call(self, function, *args, done=None):
        """window.hoffice.function(...args)의 결과를 done(value, error)로 준다."""
        body = f"return await window.hoffice.{function}(...JSON.parse(args));"
        arguments = GLib.Variant("a{sv}", {
            "args": GLib.Variant("s", json.dumps(args, ensure_ascii=False))})

        def finish(web, result):
            try:
                value = web.call_async_javascript_function_finish(result)
            except GLib.Error as error:
                if done:
                    done(None, error.message)
                else:
                    self.emit("status", error.message)
                return
            if done:
                done(value, None)
        self.web.call_async_javascript_function(body, -1, arguments, None, None, None, finish)

    def _on_message(self, _manager, result):
        message = json.loads(result.get_js_value().to_string())
        kind = message["type"]
        if kind == "ready" and self._on_ready:
            self._on_ready()
        elif kind == "failed" and self._opened:
            self._opened(None, message["text"])
        elif kind == "state":
            for name, value in message["state"].items():
                self.emit("state", name, value)
            self.emit("status", f"쪽 {message['page']} / {message['pages']}")
        elif kind == "modified":
            self.emit("modified", True)
        elif kind == "status":
            self.emit("status", message["text"])
        elif kind == "zoom":
            self.step_zoom(message["direction"])

    def _load(self, password):
        name = os.path.basename(self._path) if self._path else ""

        def done(_value, error):
            if error and any(hint in error.lower() for hint in _PASSWORD_HINTS):
                answer = self._ask_password(None, None) if self._ask_password else None
                if answer is not None:
                    self._load(answer)
                    return
                error = "암호를 입력하지 않아 문서를 열지 않았습니다."
            self._opened(None if error else self, error)
        self.call("open", name, password, done=done)

    # 명령 -------------------------------------------------------------
    def supports(self, command):
        if command.startswith("app:"):
            return command not in _UNSUPPORTED_APP
        return command in _COMMANDS

    def execute(self, command, args=None):
        if not self.supports(command):
            return
        first = next(iter(args.values()), None) if args else None
        if command in ("CharFontName", "FontHeight"):
            args = {"value": first["value"]}
        elif command in ("Color", "CharBackColor"):
            fallback = "#000000" if command == "Color" else "#ffffff"
            args = {"value": _color(first["value"]) or fallback}
        self.call("execute", command, args)
        self.focus_editor()

    def insert_image(self, path):
        extension = formats.extension(path)
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
            data = Path(path).read_bytes()
            if extension not in ("png", "jpg", "jpeg", "gif", "bmp"):
                _ok, data = pixbuf.save_to_bufferv("png", [], [])
                extension = "png"
        except (GLib.Error, OSError) as error:
            self.emit("status", f"그림을 읽지 못했습니다: {error}")
            return
        self.call("insertImage", base64.b64encode(data).decode(), extension,
                  pixbuf.get_width(), pixbuf.get_height(), os.path.basename(path))

    def copy(self, cut=False):
        def done(value, error):
            content = json.loads(value.to_string()) if value and not error else None
            if content:
                self.clipboard.offer({"text/plain": content["text"].encode(),
                                      "text/html": content["html"].encode()})
        self.call("copy", cut, done=done)

    def paste(self, plain=False):
        if self.clipboard.owned and not plain:
            self.call("paste", {"internal": True})
            return
        content = read_best()
        if not content:
            return
        mime, data = content
        if mime == "text/html" and not plain:
            self.call("paste", {"html": data.decode("utf-8", "replace")})
        elif mime == "image/png" and not plain:
            self._paste_image(data)
        else:
            from gi.repository import Gdk
            text = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
            self.call("paste", {"text": text or ""})

    def _paste_image(self, data):
        with tempfile.NamedTemporaryFile(suffix=".png") as file:
            file.write(data)
            file.flush()
            self.insert_image(file.name)

    def find(self, text, backward=False, replace=None, everything=False):
        def done(value, error):
            count = value.to_int32() if value and not error else 0
            if everything:
                self.emit("status", f"{count}곳을 바꾸었습니다.")
            else:
                self.emit("status", f"{count}곳에서 찾았습니다." if count
                          else f"'{text}'을(를) 찾을 수 없습니다.")
        if replace is None:
            self.call("find", text, backward, done=done)
        else:
            self.call("replace", text, replace, everything, done=done)

    # 확대 -------------------------------------------------------------
    def set_zoom(self, zoom):
        self._zoom = min(4.0, max(0.25, zoom))
        self.call("setZoom", self._zoom)
        self.emit("zoomed", self._zoom)

    def step_zoom(self, direction):
        steps = [z for z in ZOOM_STEPS if (z - self._zoom) * direction > 0.005]
        if steps:
            self.set_zoom(min(steps) if direction > 0 else max(steps))

    def fit(self, mode):
        self.call("fit", mode, done=lambda value, error: error or self.set_zoom(value.to_double()))

    def focus_editor(self):
        self.web.grab_focus()
        self.call("focus")

    # 저장 -------------------------------------------------------------
    def save(self, path, ext, done):
        def finish(value, error):
            if error:
                done(error)
                return
            result = json.loads(value.to_string())
            failure = write_atomically(path, base64.b64decode(result["data"]))
            done(failure)
            if not failure and result["losses"]:
                self.emit("status", f"저장했지만 이 형식에 담지 못한 항목이 {result['losses']}개 있습니다.")
        self.call("save", ext, done=finish)

    def html(self, done):
        self.call("html", done=lambda value, error: done(value and value.to_string(), error))

    def import_html(self, html, done):
        self.call("importHtml", html, done=lambda _value, error: done(error))

    def export(self, path, ext, done):
        if ext == "html":
            self.html(lambda html, error: done(error or write_atomically(path, html.encode())))
        else:
            self.call("preparePrint", done=lambda value, error: done(error) if error
                      else self._print_pdf(path, json.loads(value.to_string()), done))

    def _print_pdf(self, path, size, done):
        settings, setup = Gtk.PrintSettings(), Gtk.PageSetup()
        # GTK는 이 가상 프린터의 이름을 사용자 언어로 번역해 둔다.
        settings.set(Gtk.PRINT_SETTINGS_PRINTER, GLib.dgettext("gtk30", "Print to File"))
        settings.set(Gtk.PRINT_SETTINGS_OUTPUT_FILE_FORMAT, "pdf")
        settings.set(Gtk.PRINT_SETTINGS_OUTPUT_URI, Path(path).absolute().as_uri())
        setup.set_paper_size(Gtk.PaperSize.new_custom(
            "hwp", "hwp", size["width"] * _MM_PER_PX, size["height"] * _MM_PER_PX, Gtk.Unit.MM))
        for side in ("top", "bottom", "left", "right"):
            getattr(setup, f"set_{side}_margin")(0, Gtk.Unit.MM)
        operation, errors = WebKit2.PrintOperation.new(self.web), []
        operation.set_print_settings(settings)
        operation.set_page_setup(setup)
        operation.connect("failed", lambda _op, error: errors.append(error.message))

        def finished(_operation):
            self.call("finishPrint")
            done(errors[0] if errors else None)
        operation.connect("finished", finished)
        self._printing = operation  # 끝날 때까지 참조를 잡아 둔다
        operation.print_()


def write_atomically(path, data):
    """같은 폴더의 임시 파일에 다 쓴 뒤 바꿔치기한다. 실패하면 이유를 돌려준다."""
    temp = None
    try:
        folder = os.path.dirname(os.path.abspath(path))
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".hoffice-", delete=False) as file:
            temp = file.name
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        mode = os.stat(path).st_mode if os.path.exists(path) else 0o666 & ~_umask()
        os.chmod(temp, mode & 0o777)
        os.replace(temp, path)
        return None
    except OSError as error:
        if temp and os.path.exists(temp):
            os.unlink(temp)
        return error.strerror or str(error)


def _umask():
    value = os.umask(0)
    os.umask(value)
    return value
