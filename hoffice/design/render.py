"""도면을 cairo로 그린다. 화면, PNG, SVG, PDF가 모두 이 코드를 쓴다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import base64
import math
from functools import lru_cache

import cairo
import gi
gi.require_version("PangoCairo", "1.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Pango, PangoCairo  # noqa: E402

from . import routing, shapes  # noqa: E402
from .model import MM, Edge  # noqa: E402

_PAD = 6
_ARROW = 11
_ALIGN = {"left": Pango.Alignment.LEFT, "center": Pango.Alignment.CENTER, "right": Pango.Alignment.RIGHT}


def rgb(code):
    """'#rrggbb'나 색 이름을 0~1 값으로. 알 수 없는 값은 검정."""
    color = Gdk.RGBA()
    if not code or not color.parse(code):
        return 0, 0, 0
    return color.red, color.green, color.blue


def draw_page(cr, page, background=True):
    if background:
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(0, 0, page.width, page.height)
        cr.fill()
    for item in page.items:
        draw_item(cr, page, item)


def draw_item(cr, page, item):
    cr.save()
    translucent = item.style.opacity < 1
    if translucent:
        cr.push_group()
    if isinstance(item, Edge):
        _draw_edge(cr, page, item)
    else:
        draw_node(cr, item)
    if translucent:
        cr.pop_group_to_source()
        cr.paint_with_alpha(item.style.opacity)
    cr.restore()


def _stroke(cr, style):
    if style.stroke:
        cr.set_source_rgb(*rgb(style.stroke))
        cr.set_line_width(style.width)
        cr.set_dash([style.width * 4, style.width * 3] if style.dash else [])
        cr.stroke()
        cr.set_dash([])
    else:
        cr.new_path()


def draw_node(cr, node):
    shape, style = shapes.get(node.shape), node.style
    cr.save()
    cr.translate(*node.center)
    cr.rotate(math.radians(node.rotation))
    cr.translate(-node.w / 2, -node.h / 2)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    if node.image:
        _draw_image(cr, node)
    cr.new_path()
    shape.outline(cr, node.w, node.h)
    if style.fill and shape.fill is not None:
        cr.set_source_rgb(*rgb(style.fill))
        cr.fill_preserve()
    _stroke(cr, style)
    if shape.detail:
        shape.detail(cr, node.w, node.h)
        _stroke(cr, style)
    if node.text:
        _draw_text(cr, node.text, style, node.w, node.h)
    cr.restore()


@lru_cache(maxsize=64)
def _pixbuf(uri):
    try:
        data = base64.b64decode(uri.partition(",")[2])
        stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data))
        return GdkPixbuf.Pixbuf.new_from_stream(stream, None)
    except (ValueError, GLib.Error):
        return None


def _draw_image(cr, node):
    pixbuf = _pixbuf(node.image)
    if not pixbuf:
        cr.set_source_rgb(0.9, 0.9, 0.9)
        cr.rectangle(0, 0, node.w, node.h)
        cr.fill()
        return
    cr.save()
    cr.scale(node.w / pixbuf.get_width(), node.h / pixbuf.get_height())
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
    cr.paint()
    cr.restore()


def text_layout(cr, text, style, width=None):
    layout = PangoCairo.create_layout(cr)
    PangoCairo.context_set_resolution(layout.get_context(), 96)
    description = Pango.FontDescription()
    description.set_family(style.font)
    description.set_absolute_size(max(1, style.font_size) * Pango.SCALE)
    if style.bold:
        description.set_weight(Pango.Weight.BOLD)
    if style.italic:
        description.set_style(Pango.Style.ITALIC)
    layout.set_font_description(description)
    layout.set_text(text, -1)
    if width:
        layout.set_width(int(width * Pango.SCALE))
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        layout.set_alignment(_ALIGN.get(style.align, Pango.Alignment.CENTER))
    return layout


def _draw_text(cr, text, style, w, h):
    layout = text_layout(cr, text, style, max(10, w - 2 * _PAD))
    _width, height = layout.get_pixel_size()
    y = {"top": _PAD, "bottom": h - height - _PAD}.get(style.valign, (h - height) / 2)
    cr.move_to(_PAD if w > 2 * _PAD + 10 else (w - 10) / 2, y)
    cr.set_source_rgb(*rgb(style.font_color))
    PangoCairo.show_layout(cr, layout)


# 연결선 ---------------------------------------------------------------
def _draw_edge(cr, page, edge):
    points = routing.path(page, edge)
    _trace(cr, points, edge.routing)
    _stroke(cr, edge.style)
    _arrow(cr, points[1], points[0], edge.start_arrow, edge.style)
    _arrow(cr, points[-2], points[-1], edge.end_arrow, edge.style)
    if edge.dimension:
        _dimension_ticks(cr, points, edge.style)
    text = edge.text or (dimension_text(page, points) if edge.dimension else "")
    if text:
        _edge_text(cr, text, points, edge)


def dimension_text(page, points):
    """축척을 반영한 실제 길이."""
    return f"{routing.length(points) / MM * page.scale:,.0f}"


def _trace(cr, points, kind):
    cr.new_path()
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(*points[0])
    if kind != "curved" or len(points) < 3:
        if kind == "curved":
            (ax, ay), (bx, by) = points
            cr.curve_to((ax + bx) / 2, ay, (ax + bx) / 2, by, bx, by)
            return
        for point in points[1:]:
            cr.line_to(*point)
        return
    for control, following in zip(points[1:-1], points[2:]):
        last = following is points[-1]
        target = following if last else ((control[0] + following[0]) / 2, (control[1] + following[1]) / 2)
        x, y = cr.get_current_point()
        cr.curve_to(x + (control[0] - x) * 2 / 3, y + (control[1] - y) * 2 / 3,
                    target[0] + (control[0] - target[0]) * 2 / 3,
                    target[1] + (control[1] - target[1]) * 2 / 3, *target)


def _arrow(cr, before, tip, kind, style):
    if kind == "none" or not style.stroke:
        return
    size = _ARROW + style.width
    cr.save()
    cr.translate(*tip)
    cr.rotate(math.atan2(tip[1] - before[1], tip[0] - before[0]))
    cr.new_path()
    outline = {
        "classic": ((0, 0), (-size, -size * .4), (-size * .72, 0), (-size, size * .4)),
        "block": ((0, 0), (-size, -size * .45), (-size, size * .45)),
        "blockEmpty": ((0, 0), (-size, -size * .45), (-size, size * .45)),
        "open": ((-size, -size * .45), (0, 0), (-size, size * .45)),
        "diamond": ((0, 0), (-size * .8, -size * .4), (-size * 1.6, 0), (-size * .8, size * .4)),
        "diamondEmpty": ((0, 0), (-size * .8, -size * .4), (-size * 1.6, 0), (-size * .8, size * .4)),
    }.get(kind)
    if kind == "oval":
        cr.arc(-size * .3, 0, size * .3, 0, 2 * math.pi)
    elif outline:
        for index, point in enumerate(outline):
            (cr.line_to if index else cr.move_to)(*point)
        if kind != "open":
            cr.close_path()
    if kind.endswith("Empty"):
        cr.set_source_rgb(1, 1, 1)
        cr.fill_preserve()
    cr.set_source_rgb(*rgb(style.stroke))
    if kind != "open" and not kind.endswith("Empty"):
        cr.fill_preserve()
    cr.set_line_width(style.width)
    cr.stroke()
    cr.restore()


def _dimension_ticks(cr, points, style):
    for tip, other in ((points[0], points[1]), (points[-1], points[-2])):
        angle = math.atan2(other[1] - tip[1], other[0] - tip[0]) + math.pi / 2
        dx, dy = math.cos(angle) * 8, math.sin(angle) * 8
        cr.move_to(tip[0] - dx, tip[1] - dy)
        cr.line_to(tip[0] + dx, tip[1] + dy)
    _stroke(cr, style)


def _edge_text(cr, text, points, edge):
    (x, y), angle = routing.midpoint(points)
    layout = text_layout(cr, text, edge.style)
    width, height = layout.get_pixel_size()
    cr.save()
    cr.translate(x, y)
    if edge.dimension:
        # 제도 관례: 가로 치수는 바로, 세로 치수는 아래에서 위로 읽힌다.
        if angle > math.pi / 2 - 0.01 or angle < -math.pi / 2 - 0.01:
            angle += math.pi
        cr.rotate(angle)
        cr.move_to(-width / 2, -height - 3)
    else:
        cr.set_source_rgba(1, 1, 1, 0.9)
        cr.rectangle(-width / 2 - 2, -height / 2, width + 4, height)
        cr.fill()
        cr.move_to(-width / 2, -height / 2)
    cr.set_source_rgb(*rgb(edge.style.font_color))
    PangoCairo.show_layout(cr, layout)
    cr.restore()


def bounds(page, items=None):
    """항목 전체를 감싸는 (x, y, w, h). 비어 있으면 None."""
    xs, ys = [], []
    for item in page.items if items is None else items:
        if isinstance(item, Edge):
            corners = routing.path(page, item)
        else:
            x, y, w, h = item.rect
            corners = [routing.rotate(cx, cy, *item.center, item.rotation)
                       for cx, cy in ((x, y), (x + w, y), (x, y + h), (x + w, y + h))]
        xs += [c[0] for c in corners]
        ys += [c[1] for c in corners]
    if not xs:
        return None
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
