"""창 없이 한글 문서를 PDF, HWP, HWPX로 바꾼다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import sys

from gi.repository import Gtk

from .core import config
from .ui.commands import Commands
from .ui.webview import HOME, EditorView

FORMATS = ("pdf", "hwp", "hwpx")
_CONVERT = "return await window.hhwpConvert(source, target)"


class Converter:
    """보이지 않는 창의 편집 화면에서 파일을 차례로 바꾼다. Commands의 host 노릇을 한다."""

    def __init__(self, jobs):
        self._jobs, self.failed, self.notice = list(jobs), 0, None
        self.view = EditorView(Commands(self))
        self.view.connect("web-process-terminated", lambda *_: self._stop("편집 엔진이 멈췄습니다."))
        self._window = Gtk.OffscreenWindow()
        self._window.set_default_size(1000, 1200)  # 크기가 없으면 인쇄할 쪽을 만들지 않는다
        self._window.add(self.view)
        self._window.show_all()

    def run(self):
        self.view.load_uri(HOME)
        Gtk.main()
        self.view.commands.close()
        self._window.destroy()
        return self.failed

    def take_pending_paths(self):
        self._next()
        return []

    def set_title(self, title):
        pass

    def dialog_parent(self):
        return None

    def _next(self):
        if not self._jobs:
            Gtk.main_quit()
            return
        source, target = self._jobs[0]
        self.notice = None

        def done(_value, error):
            self._jobs.pop(0)
            self._report(source, target, error)
            self._next()
        self.view.call(_CONVERT, done, source=source, target=target)

    def _report(self, source, target, error):
        self.failed += bool(error)
        if error:
            print(f"{source}: {error}", file=sys.stderr)
            return
        print(f"{source} → {target}")
        if self.notice:
            print(f"{target}: {self.notice}", file=sys.stderr)

    def _stop(self, reason):
        self.failed += len(self._jobs)
        print(reason, file=sys.stderr)
        self._jobs.clear()
        Gtk.main_quit()


def convert_files(files, ext, out=None):
    """종료 코드를 돌려준다: 0 성공, 1 일부 실패, 2 잘못된 사용법."""
    if ext not in FORMATS:
        print(f"{ext} 형식으로는 바꿀 수 없습니다. ({', '.join(FORMATS)} 가능)", file=sys.stderr)
        return 2
    if not files or (out and len(files) > 1):
        print("변환할 파일을 지정해 주세요. --out은 파일이 하나일 때만 쓸 수 있습니다.", file=sys.stderr)
        return 2
    jobs, failed = [], 0
    for source in files:
        target = out or f"{os.path.splitext(source)[0]}.{ext}"
        problem = _problem(source, target)
        if problem:
            print(f"{source}: {problem}", file=sys.stderr)
            failed += 1
        else:
            jobs.append((os.path.abspath(source), os.path.abspath(target)))
    if jobs:
        failed += Converter(jobs).run()
    return 1 if failed else 0


def _problem(source, target):
    if not os.path.isfile(source):
        return "파일이 없습니다."
    if config.extension(source) not in config.DOCUMENT_EXTENSIONS:
        return "한글 문서가 아닙니다."
    if config.extension(target) not in FORMATS:
        return f"결과 파일의 확장자는 {', '.join(FORMATS)} 가운데 하나여야 합니다."
    if os.path.exists(target) and os.path.samefile(source, target):
        return "원본과 결과 파일이 같습니다."
    return None
