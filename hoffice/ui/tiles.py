"""문서를 정사각형 타일로 나눠 그리고 재사용한다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import ctypes
import re
import time

import cairo

TILE_PX = 256
_TWIPS_PER_PX = 15  # 96dpi에서 1px
_PAINT_BUDGET = 0.05  # 한 프레임에서 타일 그리기에 쓸 최대 시간(초)
_MAX_TILES = 600


def numbers(payload, count=None):
    """콜백 문자열 앞쪽의 정수 목록."""
    found = []
    for chunk in payload.split(","):
        match = re.fullmatch(r"\s*(-?\d+)\s*", chunk)
        if not match:
            break
        found.append(int(match.group(1)))
    return found if count is None or len(found) >= count else None


def paint_surface(px_w, px_h, paint):
    """paint(buffer)가 채운 BGRA 버퍼로 cairo 그림을 만든다."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, px_w, px_h)
    surface.flush()
    data = surface.get_data()
    paint(ctypes.addressof(ctypes.c_char.from_buffer(data)))
    surface.mark_dirty()
    return surface


class TileCache:
    def __init__(self, document):
        self._doc = document
        self._tiles, self._dirty = {}, set()
        self.twips, self.device_scale = TILE_PX * _TWIPS_PER_PX, 1

    @property
    def scale(self):
        """1 twip이 화면(논리) 픽셀로 얼마인지."""
        return TILE_PX / self.device_scale / self.twips

    def set_zoom(self, zoom, device_scale):
        # 타일 하나가 정수 twip이어야 이음새가 생기지 않는다.
        self.device_scale = device_scale
        self.twips = max(1, round(TILE_PX * _TWIPS_PER_PX / (zoom * device_scale)))
        self.clear()
        self._doc.set_zoom(TILE_PX, self.twips)

    def clear(self):
        self._tiles.clear()
        self._dirty.clear()

    def invalidate(self, payload):
        rect = numbers(payload)
        if not rect or len(rect) < 4:
            self._dirty.update(self._tiles)
            return
        x, y, w, h = rect[:4]
        size = self.twips
        for key in self._tiles:
            tx, ty = key[0] * size, key[1] * size
            if tx < x + w and tx + size > x and ty < y + h and ty + size > y:
                self._dirty.add(key)

    def draw(self, cr, x, y, w, h):
        """twip 영역을 그린다. 시간이 모자라 덜 그렸으면 True."""
        size, unfinished = self.twips, False
        deadline = time.monotonic() + _PAINT_BUDGET
        for ty in range(max(0, int(y // size)), int((y + h) // size) + 1):
            for tx in range(max(0, int(x // size)), int((x + w) // size) + 1):
                key = (tx, ty)
                if key not in self._tiles or key in self._dirty:
                    if time.monotonic() < deadline:
                        self._render(key)
                    else:
                        unfinished = True
                if key in self._tiles:
                    self._blit(cr, key)
        return unfinished

    def _render(self, key):
        if len(self._tiles) > _MAX_TILES:
            self.clear()
        size = self.twips
        self._tiles[key] = paint_surface(TILE_PX, TILE_PX, lambda buffer: self._doc.paint(
            buffer, TILE_PX, TILE_PX, key[0] * size, key[1] * size, size, size))
        self._dirty.discard(key)

    def _blit(self, cr, key):
        cr.save()
        cr.scale(1 / self.device_scale, 1 / self.device_scale)
        cr.set_source_surface(self._tiles[key], key[0] * TILE_PX, key[1] * TILE_PX)
        cr.get_source().set_filter(cairo.FILTER_NEAREST)
        cr.paint()
        cr.restore()
