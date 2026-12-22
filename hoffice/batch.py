"""창 없이 문서 형식을 변환한다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import sys

from gi.repository import Gtk

from . import formats
from .core.engine import Engine, EngineError


def convert_files(files, ext, out=None):
    if not files:
        print("변환할 파일을 지정해 주세요.", file=sys.stderr)
        return 2
    if out and len(files) > 1:
        print("--out은 파일이 하나일 때만 쓸 수 있습니다.", file=sys.stderr)
        return 2
    failed = 0
    for source in files:
        target = out or f"{os.path.splitext(source)[0]}.{ext}"
        error = _convert(os.path.abspath(source), os.path.abspath(target), ext)
        print(f"{source} → {target}" if not error else f"{source}: {error}",
              file=sys.stderr if error else sys.stdout)
        failed += bool(error)
    return 1 if failed else 0


def _convert(source, target, ext):
    kind = formats.extension(source)
    if not os.path.exists(source):
        return "파일이 없습니다."
    if os.path.exists(target) and os.path.samefile(source, target):
        return "원본과 결과 파일이 같습니다."
    if kind in formats.DIAGRAM_FORMATS:
        from .design import drawio, export
        try:
            return export.write(drawio.load(source), target, ext)
        except (OSError, ValueError) as error:
            return str(error)
    if kind in formats.HWP_FORMATS:
        return _from_hwp(source, target, ext)
    return _from_office(source, target, ext)


def _from_office(source, target, ext):
    opened = []

    def on_opened(document, error):
        opened.append(document)
        return error
    try:
        # 암호 문서는 메인 루프가 돌아야 '암호 없음'이라고 답할 수 있어 비동기로 연다.
        error = _wait(lambda done: Engine.get().open_file(
            source, lambda document, problem: done(on_opened(document, problem)), quiet=True))
        if error:
            return error
        document = opened[0]
        try:
            if ext in ("hwp", "hwpx"):
                from .hwp.convert import office_to_hwp
                return _wait(lambda done: office_to_hwp(document, target, ext, done))
            document.save(target, ext)
        finally:
            document.close()
    except EngineError as error:
        return str(error)
    return None


def _from_hwp(source, target, ext):
    from .hwp.convert import convert
    from .hwp.view import HwpView
    host = Gtk.OffscreenWindow()
    host.set_default_size(1000, 1200)  # 크기가 없으면 WebKit이 인쇄할 쪽을 만들지 않는다

    def run(done):
        def opened(view, error):
            if error:
                done(error)
            elif ext in view.save_formats:
                view.save(target, ext, done)
            elif ext in view.export_formats:
                view.export(target, ext, done)
            else:
                convert(view, target, ext, done)
        host.add(HwpView.open(source, None, opened))
        host.show_all()
    error = _wait(run)
    host.destroy()
    return error


def _wait(start):
    result = []

    def done(error):
        result.append(error)
        Gtk.main_quit()
    start(done)
    if not result:
        Gtk.main()
    return result[0]
