"""마우스로 끌 때의 동작들. 각 동작은 move(x, y)와 finish()를 가진다.

좌표는 도면 좌표이고, finish()는 도면이 실제로 바뀌었는지를 돌려준다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
import copy
import math

from . import routing
from .model import Edge, End, Style

GRID = 10
_GUIDE = 5
_MIN_SIZE = 4
_MIN_DRAG = 4
HANDLES = ((0, 0), (.5, 0), (1, 0), (1, .5), (1, 1), (.5, 1), (0, 1), (0, .5))


def snap(value, on=True):
    return round(value / GRID) * GRID if on else value


class Move:
    """고른 항목을 옮긴다. 다른 도형의 가장자리나 가운데에 가까우면 달라붙는다."""

    def __init__(self, canvas, x, y):
        self.canvas, self.origin = canvas, (x, y)
        self.items = canvas.selected()
        self.before = copy.deepcopy(self.items)
        self.nodes = [i for i in self.items if not isinstance(i, Edge)]
        chosen = {i.id for i in self.items}
        self.others = [n for n in canvas.page.nodes() if n.id not in chosen]
        self.guides, self.moved = [], False

    def move(self, x, y):
        dx, dy = x - self.origin[0], y - self.origin[1]
        if not self.moved and math.hypot(dx, dy) * self.canvas.zoom < _MIN_DRAG:
            return
        self.moved = True
        if self.nodes:
            first = self.before[self.items.index(self.nodes[0])]
            dx = snap(first.x + dx, self.canvas.snap) - first.x
            dy = snap(first.y + dy, self.canvas.snap) - first.y
            dx, dy = self._guided(first, dx, dy)
        else:
            dx, dy = snap(dx, self.canvas.snap), snap(dy, self.canvas.snap)
        for item, old in zip(self.items, self.before):
            self._shift(item, old, dx, dy)

    @staticmethod
    def _shift(item, old, dx, dy):
        if not isinstance(item, Edge):
            item.x, item.y = old.x + dx, old.y + dy
            return
        item.points = [(px + dx, py + dy) for px, py in old.points]
        for end, was in ((item.start, old.start), (item.end, old.end)):
            end.x, end.y = was.x + dx, was.y + dy

    def _guided(self, node, dx, dy):
        self.guides = []
        limit = _GUIDE / self.canvas.zoom
        for axis in (0, 1):
            size = (node.w, node.h)[axis]
            start = (node.x + dx, node.y + dy)[axis]
            best = None
            for other in self.others:
                low, length = (other.x, other.w) if axis == 0 else (other.y, other.h)
                for mine in (0, size / 2, size):
                    for line in (low, low + length / 2, low + length):
                        gap = line - (start + mine)
                        if abs(gap) <= limit and (best is None or abs(gap) < abs(best[0])):
                            best = (gap, line)
            if best:
                self.guides.append((axis, best[1]))
                dx, dy = (dx + best[0], dy) if axis == 0 else (dx, dy + best[0])
        return dx, dy

    def finish(self):
        return self.moved


class Resize:
    guides = ()

    def __init__(self, canvas, node, handle):
        self.canvas, self.node, self.handle = canvas, node, handle
        self.before, self.moved = copy.deepcopy(node), False

    def move(self, x, y, keep_ratio=False):
        old, (hx, hy) = self.before, self.handle
        # 회전한 도형은 돌리기 전 좌표에서 크기를 정한다.
        x, y = routing.rotate(x, y, *old.center, -old.rotation)
        on = self.canvas.snap and not old.rotation
        left, top, right, bottom = old.x, old.y, old.x + old.w, old.y + old.h
        if hx == 0:
            left = min(snap(x, on), right - _MIN_SIZE)
        elif hx == 1:
            right = max(snap(x, on), left + _MIN_SIZE)
        if hy == 0:
            top = min(snap(y, on), bottom - _MIN_SIZE)
        elif hy == 1:
            bottom = max(snap(y, on), top + _MIN_SIZE)
        w, h = right - left, bottom - top
        if keep_ratio and hx != .5 and hy != .5:
            h = w * old.h / old.w
            top = bottom - h if hy == 0 else top
        self._place(left, top, w, h)
        self.moved = True

    def _place(self, x, y, w, h):
        """반대쪽 모서리가 화면에서 움직이지 않게 놓는다."""
        old, node = self.before, self.node
        cx, cy = routing.rotate(x + w / 2, y + h / 2, *old.center, old.rotation)
        node.x, node.y, node.w, node.h = cx - w / 2, cy - h / 2, w, h

    def finish(self):
        return self.moved


class Rotate:
    guides = ()

    def __init__(self, canvas, node):
        self.canvas, self.node, self.moved = canvas, node, False

    def move(self, x, y):
        cx, cy = self.node.center
        angle = math.degrees(math.atan2(y - cy, x - cx)) + 90
        step = 15 if self.canvas.snap else 1
        self.node.rotation = round(angle / step) * step % 360
        self.moved = True

    def finish(self):
        return self.moved


class Marquee:
    guides = ()

    def __init__(self, canvas, x, y, extend):
        self.canvas, self.a, self.b = canvas, (x, y), (x, y)
        self.kept = set(canvas.selection) if extend else set()

    @property
    def rect(self):
        (ax, ay), (bx, by) = self.a, self.b
        return min(ax, bx), min(ay, by), abs(ax - bx), abs(ay - by)

    def move(self, x, y):
        self.b = (x, y)
        self.canvas.select(self.kept | self.canvas.items_inside(self.rect))

    def finish(self):
        return False


class Connect:
    """새 연결선이나 치수선을 그린다."""
    guides = ()

    def __init__(self, canvas, start, dimension=False):
        self.canvas, page = canvas, canvas.page
        self.edge = Edge(page.fresh_id(), start, End(x=start.x, y=start.y),
                         style=Style(fill=None), routing=canvas.routing)
        if dimension:
            self.edge.routing, self.edge.dimension = "straight", True
            self.edge.start_arrow = self.edge.end_arrow = "open"
        self.origin = routing.port_point(page.find(start.node), start.port) if start.node else (start.x, start.y)
        page.items.append(self.edge)
        self.moved = False

    def move(self, x, y, straight=False):
        self.moved = self.moved or math.dist(self.origin, (x, y)) * self.canvas.zoom >= _MIN_DRAG
        self.edge.end = self.canvas.end_at(x, y, exclude=self.edge.start.node)
        if straight and not self.edge.end.node:
            ox, oy = self.origin
            if abs(x - ox) >= abs(y - oy):
                self.edge.end.y = oy
            else:
                self.edge.end.x = ox

    def finish(self):
        if not self.moved:
            self.canvas.page.items.remove(self.edge)
            return False
        self.canvas.select({self.edge.id})
        return True


class MoveEnd:
    """이미 있는 선의 한쪽 끝을 다른 도형이나 자리로 옮긴다."""
    guides = ()

    def __init__(self, canvas, edge, side):
        self.canvas, self.edge, self.side, self.moved = canvas, edge, side, False

    def move(self, x, y):
        setattr(self.edge, self.side, self.canvas.end_at(x, y))
        self.moved = True

    def finish(self):
        return self.moved


class Bend:
    """선의 가운데를 끌어 꺾이는 점을 만들거나 옮긴다."""
    guides = ()

    def __init__(self, canvas, edge, index, insert):
        self.canvas, self.edge, self.index, self.insert = canvas, edge, index, insert
        self.moved = False

    def move(self, x, y):
        point = (snap(x, self.canvas.snap), snap(y, self.canvas.snap))
        if self.insert:
            self.edge.points.insert(self.index, point)
            self.insert = False
        else:
            self.edge.points[self.index] = point
        self.moved = True

    def finish(self):
        return self.moved
