"""한글 문서와 LibreOffice 문서 사이의 변환. HTML을 다리로 쓴다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import tempfile
import time
from pathlib import Path

from gi.repository import Gtk

from ..core.engine import TEXT, Engine, EngineError
from .view import HwpView

_PASTE_TRIES = 40


def convert(view, path, ext, done):
    """view의 내용을 다른 엔진의 형식(ext)으로 path에 저장하고 done(error)를 부른다."""
    if isinstance(view, HwpView):
        view.html(lambda html, error: done(error or html_to_office(html, path, ext)))
    else:
        office_to_hwp(view.doc, path, ext, done)


def html_to_office(html, path, ext):
    document = None
    try:
        document = Engine.get().new(TEXT)
        if not _paste(document, html.encode()):
            return "내용을 옮기지 못했습니다."
        document.save(path, ext)
        return None
    except EngineError as error:
        return str(error)
    finally:
        if document:
            document.close()


def _paste(document, data):
    """새 문서의 편집 화면이 준비되기 직전에는 엔진이 붙여넣기를 거절하므로 잠시 뒤 다시 한다."""
    for _attempt in range(_PASTE_TRIES):
        if document.paste("text/html", data):
            return True
        time.sleep(0.05)
    return False


def office_to_hwp(document, path, ext, done):
    """선택 영역을 쓰면 편집 화면이 흔들리므로 HTML 파일을 거쳐 옮긴다."""
    with tempfile.TemporaryDirectory(prefix="hoffice-") as folder:
        page = Path(folder) / "page.html"
        try:
            document.save(str(page), "html", "EmbedImages")
            html = page.read_text("utf-8", "replace")
        except (EngineError, OSError) as error:
            done(str(error))
            return
    html_to_hwp(html, path, ext, done)


def html_to_hwp(html, path, ext, done):
    # WebKit은 창 안에 있어야 동작하므로 보이지 않는 창에서 돌린다.
    host = Gtk.OffscreenWindow()
    host.set_default_size(1000, 1200)  # 크기가 없으면 WebKit이 인쇄할 쪽을 만들지 않는다

    def finish(error):
        host.destroy()
        done(error)

    def opened(view, error):
        if error:
            finish(error)
            return
        view.import_html(html, lambda failure: finish(failure) if failure
                         else view.save(path, ext, finish))
    host.add(HwpView.open(None, None, opened))
    host.show_all()
