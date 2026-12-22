"""명령줄 진입점.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import argparse
import os
import sys

from . import __version__
from .core import config

_REQUIRED = ("HHwpEditor를 실행하려면 python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, "
             "gir1.2-soup-3.0이 필요합니다.")


def _parse(argv):
    parser = argparse.ArgumentParser(prog="hhwpeditor", description="한글 문서(HWP, HWPX) 편집기")
    parser.add_argument("--version", action="version", version=f"HHwpEditor {__version__}")
    parser.add_argument("--convert", metavar="형식", help="창을 띄우지 않고 pdf, hwp, hwpx로 변환")
    parser.add_argument("--out", metavar="파일", help="변환 결과 파일 (기본: 원본 옆)")
    parser.add_argument("files", nargs="*", help="열 문서")
    return parser.parse_args(argv)


def load_toolkit():
    # WebKit의 GPU 공유 버퍼는 가상 머신과 일부 드라이버에서 빈 화면을 만든다.
    os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")
    import gi
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    gi.require_version("Soup", "3.0")
    from gi.repository import Gdk, GLib, Gtk
    GLib.set_prgname("hhwpeditor")  # 앱 메뉴의 아이콘과 창을 짝짓는 이름
    if not Gtk.init_check(sys.argv)[0]:
        sys.exit("화면(디스플레이)에 연결할 수 없습니다.")
    Gdk.set_program_class("hhwpeditor")


def main(argv=None):
    options = _parse(sys.argv[1:] if argv is None else argv)
    if not options.convert:
        for path in options.files:
            if not os.path.isfile(path):
                sys.exit(f"파일이 없습니다: {path}")
            if config.extension(path) not in config.DOCUMENT_EXTENSIONS:
                sys.exit(f"한글 문서(hwp, hwpx, hml)만 열 수 있습니다: {path}")
    try:
        load_toolkit()
    except (ImportError, ValueError):
        sys.exit(_REQUIRED)
    if options.convert:
        from .batch import convert_files
        return convert_files(options.files, options.convert.lower(), options.out)
    from .app import Application
    return Application().run(["hhwpeditor", *options.files])


if __name__ == "__main__":
    sys.exit(main())
