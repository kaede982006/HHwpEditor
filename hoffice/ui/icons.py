"""설치된 LibreOffice의 Colibre 아이콘을 명령 이름으로 찾아 준다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import zipfile
from functools import lru_cache

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from ..core import config
from ..core.engine import EngineError, share_dir


missing = set()  # 아이콘을 찾지 못한 이름. 시험에서 비어 있는지 확인한다


@lru_cache(maxsize=2)
def _archive(dark):
    name = "images_colibre_dark_svg.zip" if dark else "images_colibre_svg.zip"
    try:
        archive = zipfile.ZipFile(os.path.join(share_dir(), "config", name))
        paths = {path: path for path in archive.namelist()}
        # links.txt는 여러 명령이 같은 그림을 쓰도록 '별칭 실제파일'로 적혀 있다.
        for line in archive.read("links.txt").decode().splitlines():
            alias, _space, target = line.partition(" ")
            if target in paths:
                paths.setdefault(alias, target)
        return archive, paths
    except (OSError, KeyError, EngineError, zipfile.BadZipFile):
        return None, {}


@lru_cache(maxsize=1)
def _is_dark():
    """테마 이름은 믿을 수 없으므로 실제 배경색의 밝기로 판단한다."""
    found, color = Gtk.Window().get_style_context().lookup_color("theme_bg_color")
    return found and 0.299 * color.red + 0.587 * color.green + 0.114 * color.blue < 0.5


@lru_cache(maxsize=512)
def _pixbuf(name, size):
    archive, paths = _archive(_is_dark())
    for path in (f"cmd/32/{name}.svg", f"cmd/lc_{name}.svg", f"cmd/sc_{name}.svg"):
        if path in paths:
            data = GLib.Bytes.new(archive.read(paths[path]))
            stream = Gio.MemoryInputStream.new_from_bytes(data)
            try:
                return GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream, size, size, True, None)
            except GLib.Error:
                return None
    return None


def image(name, size=20):
    """명령 아이콘 이미지. 없으면 같은 이름의 테마 아이콘을 쓴다."""
    widget = Gtk.Image()
    factor = Gdk.Display.get_default().get_monitor(0)
    factor = factor.get_scale_factor() if factor else 1
    pixbuf = _pixbuf(name.lower(), size * factor)
    if pixbuf:
        widget.set_from_surface(Gdk.cairo_surface_create_from_pixbuf(pixbuf, factor, None))
    elif Gtk.IconTheme.get_default().has_icon(name):
        widget.set_from_icon_name(name, Gtk.IconSize.BUTTON)
        widget.set_pixel_size(size)
    else:
        missing.add(name)
    return widget


def app_icon(app, size=64):
    path = str(config.DATA / "icons" / f"hoffice-{app}.svg")
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True)
    except GLib.Error:
        return None
