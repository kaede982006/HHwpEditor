"""LibreOfficeKit을 파이썬 객체로 감싼 문서 엔진.

LOK 콜백은 LibreOffice 스레드에서 오므로 큐에 모아 GTK 메인 루프로 넘긴다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
import atexit
import ctypes as C
import json
import os
import shutil
import subprocess
import tempfile
import threading
from collections import deque
from pathlib import Path

from gi.repository import GLib

from .. import formats
from . import lok_ffi as ffi
from . import process, profile, tables

TEXT, SPREADSHEET, PRESENTATION, DRAWING = range(4)
FACTORY = {TEXT: "swriter", SPREADSHEET: "scalc",
           PRESENTATION: "simpress", DRAWING: "sdraw"}

_PROFILE = "hoffice-profile-"
_PROGRAM_DIRS = (
    "/usr/lib/libreoffice/program", "/usr/lib64/libreoffice/program",
    "/opt/libreoffice/program", "/usr/local/lib/libreoffice/program")


class EngineError(RuntimeError):
    """문서 엔진을 준비하거나 문서를 처리하지 못했을 때."""


def find_program_dir():
    env = os.environ.get("HOFFICE_LO_PATH")
    candidates = ([env] if env else []) + list(_PROGRAM_DIRS)
    candidates += sorted(map(str, Path("/opt").glob("libreoffice*/program")), reverse=True)
    for path in candidates:
        if os.path.exists(os.path.join(path, "libmergedlo.so")):
            return path
    raise EngineError("LibreOffice를 찾지 못했습니다. LibreOffice를 설치하거나 "
                      "HOFFICE_LO_PATH에 program 폴더 경로를 지정해 주세요.")


def share_dir():
    return os.path.join(os.path.dirname(find_program_dir()), "share")


class _Mailbox:
    """다른 스레드의 콜백을 받은 순서대로 메인 루프에서 실행한다."""

    def __init__(self, deliver):
        self._deliver, self._queue = deliver, deque()
        self._lock, self._scheduled = threading.Lock(), False

    def put(self, kind, payload):
        with self._lock:
            self._queue.append((kind, payload))
            if self._scheduled:
                return
            self._scheduled = True
        GLib.idle_add(self._flush, priority=GLib.PRIORITY_DEFAULT)

    def _flush(self):
        with self._lock:
            items, self._queue = self._queue, deque()
            self._scheduled = False
        for kind, payload in items:
            self._deliver(kind, payload)
        return False


def _decode(ptr):
    return C.string_at(ptr).decode("utf-8", "replace") if ptr else ""


def _remove_stale_profiles():
    """강제로 끝난 HOffice가 남긴 임시 프로필을 지운다. 실행 중인 것은 두고 간다."""
    for path in Path(tempfile.gettempdir()).glob(f"{_PROFILE}*"):
        pid = path.name.removeprefix(_PROFILE).partition("-")[0]
        if pid.isdigit() and not os.path.exists(f"/proc/{pid}"):
            # 다른 사용자의 것은 권한이 없어, 이미 지워진 것은 없어서 그냥 지나간다.
            shutil.rmtree(path, ignore_errors=True)


class Engine:
    """프로세스마다 하나만 존재하는 LibreOfficeKit 인스턴스."""

    _instance = None

    @classmethod
    def get(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        program = find_program_dir()
        os.environ["SAL_USE_VCLPLUGIN"] = "svp"
        # 창마다 프로세스가 다르므로 프로필도 나눠야 설정 잠금이 충돌하지 않는다.
        _remove_stale_profiles()
        self._profile = tempfile.mkdtemp(prefix=f"{_PROFILE}{os.getpid()}-")
        atexit.register(shutil.rmtree, self._profile, ignore_errors=True)
        profile.write(self._profile)
        self._lib = C.CDLL(os.path.join(program, "libmergedlo.so"))
        hook = self._lib.libreofficekit_hook_2
        hook.restype, hook.argtypes = C.c_void_p, [C.c_char_p, C.c_char_p]
        self._kit = hook(program.encode(), Path(self._profile).as_uri().encode())
        if not self._kit:
            raise EngineError("LibreOffice 엔진을 시작하지 못했습니다.")
        self._cls = ffi.table_of(self._kit, ffi.OfficeClass)
        if self._cls.nSize < C.sizeof(ffi.OfficeClass):
            raise EngineError("설치된 LibreOffice가 너무 오래되었습니다. 7.0 이상이 필요합니다.")
        self._box = _Mailbox(self._on_event)
        self._callback = ffi.Callback(
            lambda kind, data, _user: self._box.put(kind, _decode(data)))
        self._cls.setOptionalFeatures(
            self._kit, ffi.FEATURE_PASSWORD | ffi.FEATURE_PASSWORD_TO_MODIFY
            | ffi.FEATURE_PART_IN_INVALIDATION)
        self._cls.registerCallback(self._kit, self._callback, None)
        self.password_handler = None

    @property
    def version(self):
        try:
            info = json.loads(_decode(self._cls.getVersionInfo(self._kit)))
            return f"{info['ProductName']} {info['ProductVersion']}{info['ProductExtension']}"
        except (ValueError, KeyError):
            return "LibreOffice"

    def _on_event(self, kind, payload):
        if kind not in (ffi.Cb.PASSWORD, ffi.Cb.PASSWORD_TO_MODIFY):
            return
        password = self.password_handler(payload, kind) if self.password_handler else None
        self._cls.setDocumentPassword(
            self._kit, payload.encode(), None if password is None else password.encode())

    def load(self, url, options=""):
        """문서를 연다. 암호 문서는 메인 루프가 돌아야 하므로 load_async를 쓴다."""
        settings = ",".join(filter(None, (options, "Language=ko-KR")))
        handle = self._cls.documentLoadWithOptions(self._kit, url.encode(), settings.encode())
        if not handle:
            raise EngineError(_decode(self._cls.getError(self._kit)) or "문서를 열지 못했습니다.")
        return Document(handle)

    def new(self, kind):
        return self.load(f"private:factory/{FACTORY[kind]}")

    def load_async(self, url, done):
        """작업 스레드에서 열고 메인 루프에서 done(document, error)를 부른다."""
        run_async(lambda: self.load(url), done)

    def open_file(self, path, done, quiet=False):
        """파일을 연다. 엔진이 묻거나 알아보지 못하는 형식은 미리 손본다.

        quiet는 창이 없는 변환용으로, 엔진이 확인 창을 띄워 멈추지 않게 한다.
        이 설정은 엔진 전체에 남아 이후의 대화 상자까지 막으므로 편집 창에서는 쓰지 않는다.
        """
        run_async(lambda: self._load_file(path, quiet), done)

    def _load_file(self, path, quiet):
        ext, options = formats.extension(path), tables.QUIET if quiet else ""
        try:
            if ext in ("csv", "tsv"):
                if quiet:
                    path, options = tables.prepare(path, self._profile)
                else:
                    path = self._sheet_copy(path)
            elif ext in ("cell", "show"):
                path = self._hancom_copy(path)
        except OSError as error:
            raise EngineError(error.strerror or str(error)) from error
        return self.load(Path(path).absolute().as_uri(), options)

    def _sheet_copy(self, path):
        """CSV를 다른 프로세스에서 조용히 ODS로 바꿔, 이 엔진의 대화 상자를 살려 둔다."""
        copy = os.path.join(tempfile.mkdtemp(dir=self._profile), f"{Path(path).stem}.ods")
        result = subprocess.run(
            process.command("--convert", "ods", "--out", copy, "--", os.path.abspath(path)),
            env=process.environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, check=False)
        if not os.path.exists(copy):
            raise EngineError(result.stderr.strip()[-300:] or "표를 읽지 못했습니다.")
        return copy

    def _hancom_copy(self, path):
        """한셀·한쇼 파일은 내용이 OOXML이면 알맞은 확장자의 사본으로 연다."""
        ext = formats.hancom_ooxml_extension(path)
        if not ext:
            return path
        folder = tempfile.mkdtemp(dir=self._profile)
        return shutil.copy(path, os.path.join(folder, f"{Path(path).stem}.{ext}"))


def run_async(work, done):
    """work()를 작업 스레드에서 돌리고 메인 루프에서 done(결과, 오류)를 부른다.

    엔진이 도중에 확인 창을 띄우면 메인 루프가 그려야 하므로 여기서 기다리면 안 된다.
    """
    def run():
        try:
            result = (work(), None)
        except EngineError as error:
            result = (None, str(error))
        GLib.idle_add(lambda: done(*result) and False)
    threading.Thread(target=run, daemon=True).start()


class Document:
    """열린 문서 하나. 좌표는 모두 twip(1/1440인치)이다."""

    def __init__(self, handle):
        self._handle, self._cls = handle, ffi.table_of(handle, ffi.DocumentClass)
        if self._cls.nSize < C.sizeof(ffi.DocumentClass):
            raise EngineError("설치된 LibreOffice가 너무 오래되었습니다. 7.0 이상이 필요합니다.")
        self.listeners = []
        self._box = _Mailbox(self._dispatch)
        self._callback = ffi.Callback(
            lambda kind, data, _user: self._box.put(kind, _decode(data)))
        self._cls.initializeForRendering(self._h, b"{}")
        self._cls.registerCallback(self._h, self._callback, None)

    def _dispatch(self, kind, payload):
        if self._handle:
            for listener in list(self.listeners):
                listener(kind, payload)

    @property
    def _h(self):
        """닫힌 문서를 부르면 프로세스가 죽는 대신 파이썬 오류가 나게 한다."""
        if not self._handle:
            raise EngineError("이미 닫힌 문서입니다.")
        return self._handle

    def close(self):
        if self._handle:
            handle, self._handle = self._handle, None
            self.listeners.clear()
            self._cls.registerCallback(handle, ffi.Callback(0), None)
            self._cls.destroy(handle)

    # 구조 -------------------------------------------------------------
    @property
    def kind(self):
        return self._cls.getDocumentType(self._h)

    @property
    def parts(self):
        return self._cls.getParts(self._h)

    @property
    def part(self):
        return self._cls.getPart(self._h)

    @part.setter
    def part(self, index):
        self._cls.setPart(self._h, index)

    def part_name(self, index):
        return _decode(self._cls.getPartName(self._h, index))

    def size(self):
        width, height = C.c_long(), C.c_long()
        self._cls.getDocumentSize(self._h, C.byref(width), C.byref(height))
        return width.value, height.value

    def page_rects(self):
        text = _decode(self._cls.getPartPageRectangles(self._h))
        return [tuple(int(v) for v in rect.split(",")) for rect in text.split(";") if rect.strip()]

    # 그리기 -----------------------------------------------------------
    def paint(self, buffer, px_w, px_h, x, y, w, h):
        self._cls.paintTile(self._h, buffer, px_w, px_h, x, y, w, h)

    def paint_part(self, buffer, part, px_w, px_h, x, y, w, h):
        self._cls.paintPartTile(self._h, buffer, part, 0, px_w, px_h, x, y, w, h)

    def set_zoom(self, tile_px, tile_twips):
        self._cls.setClientZoom(self._h, tile_px, tile_px, tile_twips, tile_twips)

    def set_visible_area(self, x, y, w, h):
        self._cls.setClientVisibleArea(self._h, x, y, w, h)

    # 입력 -------------------------------------------------------------
    def key(self, char, code):
        self._cls.postKeyEvent(self._h, ffi.KEY_DOWN, char, code)
        self._cls.postKeyEvent(self._h, ffi.KEY_UP, char, code)

    def type_text(self, text):
        for char in text:
            self.key(ord(char), 0)

    def compose(self, text, commit=False, window=0):
        """입력기 조합 문자열을 보여 주고, commit이면 확정한다."""
        self._cls.postWindowExtTextInputEvent(self._h, window, ffi.IME_PREEDIT, text.encode())
        if commit:
            self._cls.postWindowExtTextInputEvent(self._h, window, ffi.IME_COMMIT, text.encode())

    def mouse(self, kind, x, y, count, buttons, modifiers):
        self._cls.postMouseEvent(self._h, kind, int(x), int(y), count, buttons, modifiers)

    def graphic_selection(self, kind, x, y):
        self._cls.setGraphicSelection(self._h, kind, int(x), int(y))

    def uno(self, command, args=None, notify=False):
        payload = json.dumps(args, ensure_ascii=False).encode() if args else None
        self._cls.postUnoCommand(self._h, f".uno:{command}".encode(), payload, notify)

    def values(self, command):
        text = _decode(self._cls.getCommandValues(self._h, f".uno:{command}".encode()))
        try:
            return json.loads(text) if text else {}
        except ValueError:
            return {}

    # 클립보드 ---------------------------------------------------------
    def selection(self, mime):
        ptr = self._cls.getTextSelection(self._h, mime.encode(), None)
        return C.string_at(ptr) if ptr else b""

    def paste(self, mime, data):
        return bool(self._cls.paste(self._h, mime.encode(), data, len(data)))

    # 대화상자 ---------------------------------------------------------
    def paint_window(self, window, buffer, x, y, w, h):
        self._cls.paintWindow(self._h, window, buffer, x, y, w, h)

    def close_window(self, window):
        self._cls.postWindow(self._h, window, ffi.WINDOW_CLOSE, None)

    def window_key(self, window, char, code):
        self._cls.postWindowKeyEvent(self._h, window, ffi.KEY_DOWN, char, code)
        self._cls.postWindowKeyEvent(self._h, window, ffi.KEY_UP, char, code)

    def window_mouse(self, window, kind, x, y, count, buttons, modifiers):
        self._cls.postWindowMouseEvent(
            self._h, window, kind, int(x), int(y), count, buttons, modifiers)

    # 저장 -------------------------------------------------------------
    def save(self, path, fmt, options="", take_ownership=False):
        """path에 저장한다. take_ownership이면 이 파일이 현재 문서가 된다."""
        if fmt == "csv":
            options = formats.CSV_OPTIONS
        if take_ownership:
            options = ",".join(filter(None, (options, "TakeOwnership")))
        ok = self._cls.saveAs(self._h, Path(path).absolute().as_uri().encode(),
                              fmt.encode(), options.encode() or None)
        if not ok or not os.path.exists(path):
            raise EngineError(f"{os.path.basename(path)}에 저장하지 못했습니다.")
        if fmt == "csv":
            tables.add_bom(path)
