"""편집 화면이 부르는 명령. HOP의 commands.rs와 Tauri 플러그인(파일, 대화 상자, 창)이 하던 일을 한다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from ..core import config, fonts
from ..core.documents import DocumentError, Documents, check_extension, modified_millis, write_document
from ..core.files import write_atomically
from . import dialogs, printing

_FONT_EXTENSIONS = ("ttf", "otf", "ttc", "otc")


class Commands:
    """창 하나의 명령. host는 창(EditorWindow)이나 변환기(batch.Converter)다."""

    def __init__(self, host):
        self.host = host
        self.documents = Documents()
        self._readable = set()  # 화면이 읽어도 되는 문서
        self._handles, self._next_handle = {}, 1
        self._fonts = set()
        self._stage = None  # 저장할 바이트를 모아 두는, 이 창만 쓰는 폴더

    def run(self, name, arguments, body):
        if name == "plugin:fs|write":
            return self._handle(arguments["rid"]).write(body())
        handler = _HANDLERS.get(name)
        if not handler:
            raise DocumentError(f"지원하지 않는 명령입니다: {name}")
        return handler(self, **arguments)

    def close(self):
        for file in self._handles.values():
            file.close()
        if self._stage:
            shutil.rmtree(self._stage, ignore_errors=True)

    # 문서 -----------------------------------------------------------------
    def create_document(self):
        return self.documents.create().result()

    def prepare_document_open(self, path):
        check_extension(path)
        if not os.path.isfile(path):
            raise DocumentError(f"파일을 찾을 수 없습니다: {path}")
        self._readable.add(path)

    def open_document_tracking(self, path, sourceFingerprint=None):
        return self.documents.open(path, sourceFingerprint).result()

    def close_document(self, docId):
        self.documents.close(docId)

    def mark_document_dirty(self, docId):
        self.documents.get(docId).dirty = True

    def check_external_modification(self, docId, targetPath=None):
        return self.documents.external_change(docId, targetPath)

    def prepare_staged_hwp_save(self, targetPath):
        folder = os.path.dirname(targetPath)
        if not os.path.isdir(folder):
            raise DocumentError(f"저장할 폴더가 없습니다: {folder}")
        self._stage = self._stage or tempfile.mkdtemp(prefix="hhwpeditor-")
        return os.path.join(self._stage, uuid.uuid4().hex)

    def _staged(self, path):
        if not self._stage or os.path.dirname(path) != self._stage:
            raise DocumentError(f"쓸 수 없는 위치입니다: {path}")
        return path

    def commit_staged_hwp_save(self, docId, stagedPath, targetPath, expectedRevision=None,
                               allowExternalOverwrite=False):
        data = Path(self._staged(stagedPath)).read_bytes()
        document = self.documents.commit(docId, data, targetPath, expectedRevision, allowExternalOverwrite)
        config.add_recent(targetPath)
        return document.result()

    def commit_conversion(self, stagedPath, targetPath, notice=None):
        write_document(targetPath, Path(self._staged(stagedPath)).read_bytes())
        self.host.notice = notice

    # 파일 플러그인 --------------------------------------------------------
    def fs_open(self, path, options=None):
        if (options or {}).get("write"):
            file = open(self._staged(path), "wb")
        elif path in self._readable:
            file = open(path, "rb")
        else:
            raise DocumentError(f"읽을 수 없는 위치입니다: {path}")
        handle, self._next_handle = self._next_handle, self._next_handle + 1
        self._handles[handle] = file
        return handle

    def _handle(self, rid):
        if rid not in self._handles:
            raise DocumentError("닫힌 파일입니다.")
        return self._handles[rid]

    def fs_read(self, rid, len):  # noqa: A002 - 플러그인이 쓰는 이름
        data = self._handle(rid).read(len)
        return data + self._count(data)

    @staticmethod
    def _count(data):
        """플러그인은 읽은 바이트 수를 뒤에 8바이트로 붙여 받는다."""
        return len(data).to_bytes(8, "big")

    def fs_close(self, rid):
        self._handle(rid).close()
        del self._handles[rid]

    def fs_stat(self, path, options=None):
        if path not in self._readable:
            self._staged(path)
        return {"isFile": os.path.isfile(path), "isDirectory": False, "isSymlink": False,
                "size": os.path.getsize(path), "mtime": modified_millis(path), "atime": None, "birthtime": None,
                "readonly": not os.access(path, os.W_OK)}

    def fs_remove(self, path, options=None):
        os.unlink(self._staged(path))

    # 대화 상자 플러그인 ----------------------------------------------------
    def dialog_open(self, options):
        return dialogs.choose_open(self.host.dialog_parent(), options["filters"])

    def dialog_save(self, options):
        path = self.host.document_path()
        return dialogs.choose_save(self.host.dialog_parent(), options["filters"],
                                   os.path.dirname(path) if path else None, options["defaultPath"])

    def dialog_message(self, message, title=None, kind=None, buttons=None):
        labels = ("확인",)
        if isinstance(buttons, dict):
            value = next(iter(buttons.values()))
            labels = (value,) if isinstance(value, str) else tuple(value)
        return dialogs.message(self.host.dialog_parent(), message, title or "", kind or "info", labels)

    # 인쇄 -----------------------------------------------------------------
    def print_webview(self, **paper):
        return lambda reply: printing.print_document(self.host.view, self.host.dialog_parent(), paper, reply)

    def print_to_pdf(self, targetPath, openAfter=False, **paper):
        """임시 파일에 인쇄한 뒤 옮긴다. 실패해도 이미 있던 PDF는 그대로다."""
        staged = self.prepare_staged_hwp_save(targetPath)

        def start(reply):
            def finished(error=None):
                try:
                    if error:
                        raise DocumentError(error)
                    write_atomically(targetPath, Path(staged).read_bytes())
                    os.unlink(staged)
                    if openAfter:
                        self.host.open_uri(Path(targetPath).as_uri())
                except (DocumentError, OSError) as failure:
                    reply(error=f"PDF를 만들지 못했습니다: {failure}")
                    return
                reply()
            printing.print_pdf(self.host.view, staged, paper, finished)
        return start

    # 창 -------------------------------------------------------------------
    def set_title(self, value, label=None):
        self.host.set_title(value)

    def create_editor_window(self):
        self.host.open_new_window()

    def destroy_current_window(self, label=None):
        self.host.leave()

    def take_pending_open_paths(self):
        """화면이 준비를 마쳤을 때 한 번 부른다."""
        return self.host.take_pending_paths()

    def reveal_in_folder(self, path):
        self.host.open_uri(Path(path).parent.as_uri())

    def open_web_link(self, uri):
        parts = urlsplit(uri)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            raise DocumentError("열 수 없는 주소입니다.")
        self.host.open_uri(uri)

    # 최근 문서와 글꼴 -------------------------------------------------------
    def list_recent_documents(self):
        return [{"path": path, "fileName": os.path.basename(path)} for path in config.recent()]

    def clear_recent_documents(self):
        config.update(recent=[])

    def record_recent_document(self, path):
        config.add_recent(path)

    def list_local_fonts(self):
        entries = fonts.installed()
        self._fonts = {entry["path"] for entry in entries}
        return entries

    def read_local_font(self, path):
        if path not in self._fonts or config.extension(path) not in _FONT_EXTENSIONS:
            raise DocumentError(f"읽을 수 없는 글꼴입니다: {path}")
        return Path(path).read_bytes()


_HANDLERS = {name: getattr(Commands, name) for name in (
    "create_document", "prepare_document_open", "open_document_tracking", "close_document", "mark_document_dirty",
    "check_external_modification", "prepare_staged_hwp_save", "commit_staged_hwp_save", "commit_conversion",
    "print_webview", "print_to_pdf", "create_editor_window", "destroy_current_window", "take_pending_open_paths",
    "reveal_in_folder", "open_web_link", "list_recent_documents", "clear_recent_documents",
    "record_recent_document", "list_local_fonts", "read_local_font")} | {
    "plugin:fs|open": Commands.fs_open, "plugin:fs|read": Commands.fs_read, "plugin:fs|stat": Commands.fs_stat,
    "plugin:fs|remove": Commands.fs_remove, "plugin:resources|close": Commands.fs_close,
    "plugin:dialog|open": Commands.dialog_open, "plugin:dialog|save": Commands.dialog_save,
    "plugin:dialog|message": Commands.dialog_message, "plugin:window|set_title": Commands.set_title,
    "plugin:window|destroy": Commands.destroy_current_window,
    # 리눅스 배포판에는 자동 업데이트와 macOS Finder 기록이 없다.
    "get_update_state": lambda _self: {"status": "idle"}, "init_ui_locale": lambda _self, locale: locale,
    "note_finder_recent_document": lambda _self, path: None, "cancel_app_quit": lambda _self: None,
}
