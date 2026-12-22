"""명령줄 진입점.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import argparse
import os
import sys

from . import __version__, formats

_REQUIRED = "HOffice를 실행하려면 python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1이 필요합니다."


def _parse(argv):
    parser = argparse.ArgumentParser(prog="hoffice", description="HOffice 오피스 제품군")
    parser.add_argument("--version", action="version", version=f"HOffice {__version__}")
    parser.add_argument("--app", choices=list(formats.APP_NAMES), help="실행할 앱")
    parser.add_argument("--hwp", action="store_true", help="Writer에서 새 한글 문서 만들기")
    parser.add_argument("--convert", metavar="형식", help="창을 띄우지 않고 이 형식으로 변환")
    parser.add_argument("--out", metavar="파일", help="변환 결과 파일 (기본: 원본 옆)")
    parser.add_argument("files", nargs="*", help="열 문서")
    return parser.parse_args(argv)


def _window_class(app):
    if app == formats.WRITER:
        from .apps.writer import WriterWindow as window
    elif app == formats.PRESENT:
        from .apps.present import PresentWindow as window
    elif app == formats.MATRIC:
        from .apps.matric import MatricWindow as window
    else:
        from .design.window import DesignWindow as window
    return window


def _load_toolkit():
    # WebKit의 GPU 공유 버퍼는 가상 머신과 일부 드라이버에서 빈 화면을 만든다.
    os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Gtk
    if not Gtk.init_check(sys.argv)[0]:
        sys.exit("화면(디스플레이)에 연결할 수 없습니다.")
    return Gtk


def main(argv=None):
    options = _parse(sys.argv[1:] if argv is None else argv)
    try:
        Gtk = _load_toolkit()
    except (ImportError, ValueError):
        sys.exit(_REQUIRED)
    from gi.repository import Gdk, GLib
    if options.convert:
        from .batch import convert_files
        return convert_files(options.files, options.convert.lower(), options.out)

    from .ui.launch import spawn
    from .ui.window import install_css
    unknown = [f for f in options.files if not options.app and not formats.app_for(f)]
    if unknown:
        sys.exit(f"지원하지 않는 파일 형식입니다: {', '.join(unknown)}")
    first, *others = options.files or [None]
    for path in others:
        spawn(options.app or formats.app_for(path), path)
    app = options.app or (formats.app_for(first) if first else None)
    if options.hwp and not first:
        app = formats.WRITER
    GLib.set_prgname(f"hoffice-{app or 'start'}")
    Gdk.set_program_class(GLib.get_prgname())  # 앱 메뉴 아이콘과 창을 짝짓는 이름
    install_css()
    if app:
        window = _window_class(app)()
        window.new_hwp = options.hwp and not first
        window.show_all()
        window.open(first)
    else:
        from .ui.start import StartWindow
        StartWindow().show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    status = main()
    sys.stdout.flush()
    sys.stderr.flush()
    # LibreOffice의 종료 처리는 파이썬 종료와 겹치면 멈출 수 있어 바로 끝낸다.
    # 임시 프로필은 atexit 대신 여기서 지운다.
    import atexit
    atexit._run_exitfuncs()
    os._exit(status)
