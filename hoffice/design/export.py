"""도면을 PDF, SVG, PNG로 내보낸다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import cairo

from . import drawio, render

_PNG_SCALE = 2
_PT_PER_PX = 0.75
_MAX_PNG_SIDE = 16000


def write(diagram, path, ext, page_index=0):
    """성공하면 None, 아니면 이유를 돌려준다. PDF는 모든 페이지를 담는다."""
    try:
        if ext in ("drawio", "dio"):
            drawio.save(diagram, path)
        elif ext == "pdf":
            _pdf(diagram, path)
        elif ext == "svg":
            _svg(diagram.pages[page_index], path)
        elif ext == "png":
            _png(diagram.pages[page_index], path)
        else:
            return f"도면은 {ext} 형식으로 내보낼 수 없습니다."
    except (OSError, cairo.Error) as error:
        return str(error)
    return None


def _pdf(diagram, path):
    first = diagram.pages[0]
    surface = cairo.PDFSurface(path, first.width * _PT_PER_PX, first.height * _PT_PER_PX)
    for page in diagram.pages:
        surface.set_size(page.width * _PT_PER_PX, page.height * _PT_PER_PX)
        cr = cairo.Context(surface)
        cr.scale(_PT_PER_PX, _PT_PER_PX)
        render.draw_page(cr, page)
        surface.show_page()
    surface.finish()


def _svg(page, path):
    surface = cairo.SVGSurface(path, page.width, page.height)
    surface.set_document_unit(cairo.SVG_UNIT_PX)
    render.draw_page(cairo.Context(surface), page)
    surface.finish()


def _png(page, path):
    scale = min(_PNG_SCALE, _MAX_PNG_SIDE / max(page.width, page.height))
    surface = cairo.ImageSurface(
        cairo.FORMAT_RGB24, round(page.width * scale), round(page.height * scale))
    cr = cairo.Context(surface)
    cr.scale(scale, scale)
    render.draw_page(cr, page)
    surface.write_to_png(path)
