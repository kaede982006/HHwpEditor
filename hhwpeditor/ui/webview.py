"""편집 화면을 담는 WebKit 보기와, 화면에 파일과 명령 결과를 주는 hhwp:// 주소.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import json
import mimetypes
from functools import cache
from pathlib import Path
from urllib.parse import unquote

import gi

gi.require_version("WebKit2", "4.1")
gi.require_version("Soup", "3.0")
from gi.repository import Gio, GLib, Soup, WebKit2  # noqa: E402

from ..core import config  # noqa: E402

HOME = "hhwp://app/index.html"
_FOLDERS = {"engine": config.DATA / "engine", "fonts": config.DATA / "fonts"}
_MIME = {".wasm": "application/wasm", ".js": "text/javascript", ".woff2": "font/woff2"}
# 문서 내용이 어떤 주소에도 접속하지 못하게 한다.
_CSP = ("default-src 'self'; base-uri 'none'; object-src 'none'; form-action 'none'; frame-ancestors 'none'; "
        "connect-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:")


@cache
def _context(storage):
    """storage가 있으면 화면 설정(배율, 언어)을 그 폴더에 남긴다. 창들이 한 저장소를 함께 쓴다."""
    if storage:
        manager = WebKit2.WebsiteDataManager(base_data_directory=storage, base_cache_directory=storage)
        context = WebKit2.WebContext.new_with_website_data_manager(manager)
    else:
        context = WebKit2.WebContext.new_ephemeral()
    context.register_uri_scheme("hhwp", _serve)
    security = context.get_security_manager()
    security.register_uri_scheme_as_cors_enabled("hhwp")
    security.register_uri_scheme_as_secure("hhwp")
    return context


def _serve(request):
    path = unquote(request.get_path())
    if path.startswith("/ipc/"):
        request.get_web_view().run_command(path.removeprefix("/ipc/"), request)
        return
    target = _resolve(path.lstrip("/"))
    try:
        data = target.read_bytes()
    except (OSError, AttributeError):
        respond(request, b"", "text/plain", status=404)
        return
    mime = _MIME.get(target.suffix) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    respond(request, data, mime)


def _resolve(name):
    """요청한 이름의 파일. 정해 둔 폴더 밖은 주지 않는다."""
    first, _, rest = name.partition("/")
    root, name = (_FOLDERS[first], rest) if first in _FOLDERS else (config.WEB, name)
    target = (root / name).resolve()
    return target if target.is_relative_to(root.resolve()) else None


def respond(request, data, mime, status=200):
    stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data))
    response = WebKit2.URISchemeResponse.new(stream, len(data))
    response.set_status(status, None)
    headers = Soup.MessageHeaders.new(Soup.MessageHeadersType.RESPONSE)
    headers.append("Content-Type", mime)
    headers.append("Content-Security-Policy", _CSP)
    response.set_http_headers(headers)
    request.finish_with_response(response)


class EditorView(WebKit2.WebView):
    """HOP 편집 화면. 화면이 보낸 명령은 commands가 처리한다."""

    def __init__(self, commands, storage=None):
        manager = WebKit2.UserContentManager()
        manager.add_script(WebKit2.UserScript.new(
            (Path(__file__).parent / "native.js").read_text("utf-8"), WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserScriptInjectionTime.START, None, None))
        super().__init__(web_context=_context(storage), user_content_manager=manager)
        self.commands = commands
        self.get_settings().set_javascript_can_access_clipboard(True)
        # 조합 중인 한글을 문서의 커서 자리에 그리려면 GTK가 조합 내용을 화면에 넘겨야 한다.
        self.get_input_method_context().set_enable_preedit(True)
        self.connect("decide-policy", _on_policy)

    def run_command(self, name, request):
        """명령 하나를 처리해 답한다. 명령이 함수를 돌려주면 일이 끝날 때 답한다."""
        def reply(value=None, error=None):
            if isinstance(value, bytes):
                respond(request, value, "application/octet-stream")
            else:
                answer = {"value": value} if error is None else {"error": error}
                respond(request, json.dumps(answer, ensure_ascii=False).encode(), "application/json")
        arguments = json.loads(unquote(request.get_http_headers().get_one("X-Arguments") or "{}"))
        try:
            value = self.commands.run(name, arguments, lambda: _body(request))
        except Exception as error:  # noqa: BLE001 - 어떤 실패든 화면이 사용자에게 알린다
            reply(error=_explain(error))
            return
        if callable(value):
            value(reply)
        else:
            reply(value)

    def emit_event(self, event, payload=None):
        self.call("return window.hhwpEmit(event, JSON.parse(payload))", event=event, payload=json.dumps(payload))

    def call(self, body, done=None, **arguments):
        """화면에서 자바스크립트를 돌려 done(값, 오류)로 준다."""
        values = GLib.Variant("a{sv}", {name: GLib.Variant("s", value) for name, value in arguments.items()})

        def finish(_view, result):
            try:
                value, error = self.call_async_javascript_function_finish(result), None
            except GLib.Error as failure:
                value, error = None, failure.message
            if done:
                done(value, error)
        self.call_async_javascript_function(body, -1, values, None, None, None, finish)


def _body(request):
    stream = request.get_http_body()
    chunks = []
    while stream and (chunk := stream.read_bytes(1 << 20, None).get_data()):
        chunks.append(chunk)
    return b"".join(chunks)


def _explain(error):
    if isinstance(error, OSError) and error.strerror:
        return f"{error.strerror}: {error.filename}" if error.filename else error.strerror
    return str(error) or type(error).__name__


def _on_policy(_view, decision, kind):
    """문서나 화면이 다른 주소로 옮기거나 새 창을 띄우지 못하게 한다."""
    if kind == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
        decision.ignore()
        return True
    if kind != WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
        return False
    uri = decision.get_navigation_action().get_request().get_uri()
    if uri.startswith(("hhwp://app/", "about:", "blob:hhwp://app/")):
        return False
    decision.ignore()
    return True
