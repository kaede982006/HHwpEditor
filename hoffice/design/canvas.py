"""도면 편집 화면: 그리기, 선택, 마우스와 키보드 입력.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import math

import cairo
from gi.repository import Gdk, GObject, Gtk

from . import drags, model, render, routing, shapes
from .model import Edge, End, Node, Style

_MARGIN = 60
_HANDLE = 8
_ACCENT = (0.42, 0.25, 0.71)
_ARROWS = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0), Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1)}


class DiagramCanvas(Gtk.Grid):
    __gsignals__ = {
        "edited": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "selection": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "zoomed": (GObject.SignalFlags.RUN_FIRST, None, (float,)),
    }

    def __init__(self, diagram):
        super().__init__()
        self.diagram, self.history = diagram, model.History(diagram)
        self.index, self.zoom, self.selection = 0, 1.0, set()
        self.snap, self.show_grid = True, True
        self.tool, self.routing = "select", "orthogonal"
        self._drag = self._pan = self._hover = None
        self._build()

    def _build(self):
        self.area = Gtk.DrawingArea(can_focus=True, hexpand=True, vexpand=True)
        mask = Gdk.EventMask
        self.area.add_events(mask.BUTTON_PRESS_MASK | mask.BUTTON_RELEASE_MASK | mask.KEY_PRESS_MASK
                             | mask.POINTER_MOTION_MASK | mask.SCROLL_MASK | mask.SMOOTH_SCROLL_MASK)
        self.hadj, self.vadj = Gtk.Adjustment(), Gtk.Adjustment()
        self.attach(self.area, 0, 0, 1, 1)
        self.attach(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=self.vadj), 1, 0, 1, 1)
        self.attach(Gtk.Scrollbar(orientation=Gtk.Orientation.HORIZONTAL, adjustment=self.hadj), 0, 1, 1, 1)
        for name, handler in (("draw", self._on_draw), ("size-allocate", lambda *_: self._update_scroll()),
                              ("button-press-event", self._on_press), ("button-release-event", self._on_release),
                              ("motion-notify-event", self._on_motion), ("scroll-event", self._on_scroll),
                              ("key-press-event", self._on_key)):
            self.area.connect(name, handler)
        for adjustment in (self.hadj, self.vadj):
            adjustment.connect("value-changed", lambda *_: self.area.queue_draw())

    # 상태 -------------------------------------------------------------
    @property
    def page(self):
        return self.diagram.pages[self.index]

    def selected(self):
        return [i for i in self.page.items if i.id in self.selection]

    def select(self, ids):
        self.selection = model.with_groups(self.page, ids)
        self.emit("selection")
        self.area.queue_draw()

    def go_to(self, index):
        self.index = max(0, min(index, len(self.diagram.pages) - 1))
        self.select(())
        self._update_scroll()

    def edit(self, action):
        """도면을 바꾸는 모든 명령은 여기를 거쳐 실행 취소에 남는다."""
        self.history.checkpoint()
        result = action()
        self.changed()
        return result

    def changed(self):
        self.selection &= {i.id for i in self.page.items}
        self.emit("edited")
        self.emit("selection")
        self._update_scroll()

    def undo(self, redo=False):
        if self.history.redo() if redo else self.history.undo():
            self.index = min(self.index, len(self.diagram.pages) - 1)
            self.changed()

    # 좌표 -------------------------------------------------------------
    def _origin(self):
        width = self.page.width * self.zoom + 2 * _MARGIN
        spare = max(0, self.area.get_allocated_width() - width)
        return _MARGIN + spare / 2 - self.hadj.get_value(), _MARGIN - self.vadj.get_value()

    def to_page(self, x, y):
        left, top = self._origin()
        return (x - left) / self.zoom, (y - top) / self.zoom

    def to_view(self, x, y):
        left, top = self._origin()
        return x * self.zoom + left, y * self.zoom + top

    def _update_scroll(self):
        alloc = self.area.get_allocation()
        for adjustment, length, page in ((self.hadj, self.page.width, alloc.width),
                                         (self.vadj, self.page.height, alloc.height)):
            upper = max(page, length * self.zoom + 2 * _MARGIN)
            adjustment.configure(min(adjustment.get_value(), upper - page), 0, upper, 40, page * .9, page)
        self.area.queue_draw()

    def set_zoom(self, zoom, focus=None):
        alloc = self.area.get_allocation()
        fx, fy = focus or (alloc.width / 2, alloc.height / 2)
        x, y = self.to_page(fx, fy)
        self.zoom = min(6.0, max(0.1, zoom))
        self._update_scroll()
        nx, ny = self.to_view(x, y)
        self.hadj.set_value(self.hadj.get_value() + nx - fx)
        self.vadj.set_value(self.vadj.get_value() + ny - fy)
        self.emit("zoomed", self.zoom)

    def fit(self, mode):
        alloc = self.area.get_allocation()
        wide = (alloc.width - 40) / self.page.width
        self.set_zoom(wide if mode == "width" else min(wide, (alloc.height - 40) / self.page.height))
        self.hadj.set_value(_MARGIN - 20)
        self.vadj.set_value(_MARGIN - 20)

    # 찾아내기 -----------------------------------------------------------
    def item_at(self, x, y):
        reach = 6 / self.zoom
        for item in reversed(self.page.items):
            if isinstance(item, Edge):
                if routing.distance(routing.path(self.page, item), x, y) <= reach:
                    return item
            elif self._inside(item, x, y, 2 / self.zoom):
                return item
        return None

    @staticmethod
    def _inside(node, x, y, pad=0):
        x, y = routing.rotate(x, y, *node.center, -node.rotation)
        return node.x - pad <= x <= node.x + node.w + pad and node.y - pad <= y <= node.y + node.h + pad

    def items_inside(self, rect):
        x, y, w, h = rect
        found = set()
        for item in self.page.items:
            bx, by, bw, bh = render.bounds(self.page, [item])
            if bx >= x and by >= y and bx + bw <= x + w and by + bh <= y + h:
                found.add(item.id)
        return found

    def _node_at(self, x, y, pad=0, exclude=None):
        return next((n for n in reversed(self.page.nodes())
                     if n.id != exclude and self._inside(n, x, y, pad)), None)

    def _port_at(self, node, x, y):
        reach = 9 / self.zoom
        return next((p for p in routing.PORTS
                     if math.dist(routing.port_point(node, p), (x, y)) <= reach), None)

    def end_at(self, x, y, exclude=None):
        """선 끝이 놓일 자리: 연결점, 도형, 빈 곳 순서로 찾는다."""
        node = self._node_at(x, y, 9 / self.zoom, exclude)
        self._hover = node
        if node:
            return End(node.id, self._port_at(node, x, y), x, y)
        return End(None, None, drags.snap(x, self.snap), drags.snap(y, self.snap))

    # 그리기 -----------------------------------------------------------
    def _on_draw(self, area, cr):
        cr.set_source_rgb(0.90, 0.91, 0.93)
        cr.paint()
        cr.translate(*self._origin())
        cr.scale(self.zoom, self.zoom)
        page = self.page
        cr.set_source_rgba(0, 0, 0, .15)
        cr.rectangle(2, 2, page.width + 1, page.height + 1)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(0, 0, page.width, page.height)
        cr.fill()
        if self.show_grid:
            self._draw_grid(cr)
        render.draw_page(cr, page, background=False)
        self._draw_selection(cr)
        return True

    def _draw_grid(self, cr):
        step = drags.GRID if self.zoom >= .7 else drags.GRID * 5
        cr.set_line_width(1 / self.zoom)
        for strong in (False, True):
            cr.set_source_rgb(*((.85,) * 3 if strong else (.945,) * 3))
            size = drags.GRID * 5 if strong else step
            for i in range(1, int(self.page.width / size) + 1):
                cr.move_to(i * size, 0)
                cr.line_to(i * size, self.page.height)
            for i in range(1, int(self.page.height / size) + 1):
                cr.move_to(0, i * size)
                cr.line_to(self.page.width, i * size)
            cr.stroke()

    def _draw_selection(self, cr):
        px = 1 / self.zoom
        cr.set_line_width(px)
        for item in self.selected():
            cr.set_source_rgb(*_ACCENT)
            if isinstance(item, Edge):
                for x, y, _kind in self._edge_handles(item):
                    self._dot(cr, x, y, 4 * px)
                continue
            cr.save()
            cr.translate(*item.center)
            cr.rotate(math.radians(item.rotation))
            cr.rectangle(-item.w / 2, -item.h / 2, item.w, item.h)
            cr.restore()
            cr.stroke()
        node = self._single_node()
        if node:
            for hx, hy, _handle in self._node_handles(node):
                self._dot(cr, hx, hy, 4 * px, square=True)
            self._dot(cr, *self._rotate_handle(node), 5 * px)
        if self._hover:
            for port in routing.PORTS:
                self._dot(cr, *routing.port_point(self._hover, port), 4.5 * px)
        if isinstance(self._drag, drags.Marquee):
            cr.rectangle(*self._drag.rect)
            cr.set_source_rgba(*_ACCENT, .12)
            cr.fill_preserve()
            cr.set_source_rgb(*_ACCENT)
            cr.stroke()
        for axis, line in getattr(self._drag, "guides", ()):
            cr.set_source_rgb(.9, .2, .5)
            cr.move_to(*((line, 0) if axis == 0 else (0, line)))
            cr.line_to(*((line, self.page.height) if axis == 0 else (self.page.width, line)))
            cr.stroke()

    @staticmethod
    def _dot(cr, x, y, r, square=False):
        cr.new_path()
        if square:
            cr.rectangle(x - r, y - r, 2 * r, 2 * r)
        else:
            cr.arc(x, y, r, 0, 2 * math.pi)
        cr.set_source_rgb(1, 1, 1)
        cr.fill_preserve()
        cr.set_source_rgb(*_ACCENT)
        cr.stroke()

    # 손잡이 ------------------------------------------------------------
    def _single_node(self):
        items = self.selected()
        return items[0] if len(items) == 1 and isinstance(items[0], Node) else None

    @staticmethod
    def _node_handles(node):
        return [(*routing.port_point(node, h), h) for h in drags.HANDLES]

    def _rotate_handle(self, node):
        x, y = node.x + node.w / 2, node.y - 24 / self.zoom
        return routing.rotate(x, y, *node.center, node.rotation)

    def _edge_handles(self, edge):
        points = routing.path(self.page, edge)
        handles = [(*points[0], "start"), (*points[-1], "end")]
        handles += [(x, y, i) for i, (x, y) in enumerate(edge.points)]
        if not edge.dimension and not edge.points:
            handles.append((*routing.midpoint(points)[0], "middle"))
        return handles

    def _handle_drag(self, x, y):
        """(x, y)에 손잡이가 있으면 알맞은 끌기 동작을 만든다."""
        reach, items = _HANDLE / self.zoom, self.selected()
        node = self._single_node()
        if node:
            if math.dist(self._rotate_handle(node), (x, y)) <= reach:
                return drags.Rotate(self, node)
            for hx, hy, handle in self._node_handles(node):
                if math.dist((hx, hy), (x, y)) <= reach:
                    return drags.Resize(self, node, handle)
        if len(items) == 1 and isinstance(items[0], Edge):
            for hx, hy, kind in self._edge_handles(items[0]):
                if math.dist((hx, hy), (x, y)) <= reach:
                    if kind in ("start", "end"):
                        return drags.MoveEnd(self, items[0], kind)
                    return drags.Bend(self, items[0], 0 if kind == "middle" else kind, kind == "middle")
        return None

    # 마우스 ------------------------------------------------------------
    def _on_press(self, area, event):
        area.grab_focus()
        x, y = self.to_page(event.x, event.y)
        if event.button == 2:
            self._pan = (event.x, event.y, self.hadj.get_value(), self.vadj.get_value())
        elif event.button == 3:
            item = self.item_at(x, y)
            if item and item.id not in self.selection:
                self.select({item.id})
            self.popup(event)
        elif event.type == Gdk.EventType._2BUTTON_PRESS:
            self._cancel_drag()
            item = self.item_at(x, y)
            if item:
                self.edit_text(item)
        elif event.button == 1 and event.type == Gdk.EventType.BUTTON_PRESS:
            self.history.checkpoint()
            self._drag = self._start_drag(x, y, bool(event.state & Gdk.ModifierType.SHIFT_MASK))
        return True

    def popup(self, event):
        """오른쪽 단추 메뉴. 보기(DiagramView)가 채운다."""

    def _start_drag(self, x, y, shift):
        if self.tool in ("line", "dimension"):
            return drags.Connect(self, self.end_at(x, y), self.tool == "dimension")
        drag = self._handle_drag(x, y)
        if drag:
            return drag
        if self._hover:
            port = self._port_at(self._hover, x, y)
            if port and self._hover.id not in self.selection:
                return drags.Connect(self, End(self._hover.id, port, x, y))
        item = self.item_at(x, y)
        if not item:
            if not shift:
                self.select(())
            return drags.Marquee(self, x, y, shift)
        if shift:
            self.select(self.selection ^ model.with_groups(self.page, {item.id}))
        elif item.id not in self.selection:
            self.select({item.id})
        return drags.Move(self, x, y)

    def _on_motion(self, _area, event):
        if self._pan:
            px, py, h, v = self._pan
            self.hadj.set_value(h + px - event.x)
            self.vadj.set_value(v + py - event.y)
            return True
        x, y = self.to_page(event.x, event.y)
        if not self._drag:
            hover = self._node_at(x, y, 10 / self.zoom)
            if hover is not self._hover:
                self._hover = hover
                self.area.queue_draw()
            return True
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        if isinstance(self._drag, (drags.Resize, drags.Connect)):
            self._drag.move(x, y, shift)
        else:
            self._drag.move(x, y)
        self.area.queue_draw()
        return True

    def _on_release(self, _area, _event):
        self._pan = None
        drag, self._drag = self._drag, None
        if drag:
            if drag.finish():
                self.changed()
            else:
                self.history.discard()
            if isinstance(drag, drags.Connect):
                self.set_tool("select")
        self.area.queue_draw()
        return True

    def _cancel_drag(self):
        if self._drag:
            self._drag.finish()
            self._drag = None
            self.history.discard()

    def set_tool(self, tool):
        self.tool = tool
        window = self.area.get_window()
        if window:
            window.set_cursor(Gdk.Cursor.new_from_name(
                self.get_display(), "default" if tool == "select" else "crosshair"))
        self.emit("selection")

    def _on_scroll(self, _area, event):
        ok, dx, dy = event.get_scroll_deltas()
        if not ok:
            dx = {Gdk.ScrollDirection.LEFT: -1, Gdk.ScrollDirection.RIGHT: 1}.get(event.direction, 0)
            dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(event.direction, 0)
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            self.set_zoom(self.zoom * 1.12 ** -dy, (event.x, event.y))
            return True
        if event.state & Gdk.ModifierType.SHIFT_MASK:
            dx, dy = dy, 0
        self.hadj.set_value(self.hadj.get_value() + dx * 50)
        self.vadj.set_value(self.vadj.get_value() + dy * 50)
        return True

    # 키보드 -------------------------------------------------------------
    def _on_key(self, _area, event):
        key = event.keyval
        if key in _ARROWS and self.selection:
            step = 1 if event.state & Gdk.ModifierType.SHIFT_MASK else drags.GRID
            self.edit(lambda: self._nudge(*(v * step for v in _ARROWS[key])))
        elif key in (Gdk.KEY_Delete, Gdk.KEY_BackSpace) and self.selection:
            self.delete()
        elif key == Gdk.KEY_Escape:
            self.set_tool("select")
            self.select(())
        elif key in (Gdk.KEY_F2, Gdk.KEY_Return) and len(self.selection) == 1:
            self.edit_text(self.selected()[0])
        else:
            return False
        return True

    def _nudge(self, dx, dy):
        for item in self.selected():
            drags.Move._shift(item, _snapshot(item), dx, dy)

    def delete(self):
        self.edit(lambda: model.remove(self.page, self.selection))

    # 만들기와 글자 편집 -----------------------------------------------------
    def add_shape(self, key, x=None, y=None):
        """도형을 (x, y) 가운데에 놓는다. 자리를 안 주면 보이는 영역 가운데."""
        shape = shapes.get(key)
        if x is None:
            alloc = self.area.get_allocation()
            x, y = self.to_page(alloc.width / 2, alloc.height / 2)
            offset = len(self.page.items) % 8 * drags.GRID * 2
            x, y = x + offset, y + offset
        w, h = shape.size
        node = Node(self.page.fresh_id(), key, drags.snap(x - w / 2), drags.snap(y - h / 2), w, h,
                    shape.text, Style(fill=shape.fill, valign=shape.valign))
        self.edit(lambda: self.page.items.append(node))
        self.select({node.id})
        self.area.grab_focus()
        return node

    def edit_text(self, item):
        """항목 바로 위에 글자 상자를 띄운다. 닫으면 적용하고 Esc는 취소한다."""
        text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=6, right_margin=6,
                            top_margin=6, bottom_margin=6)
        text.set_size_request(220, 80)
        buffer = text.get_buffer()
        buffer.set_text(item.text)
        buffer.select_range(*buffer.get_bounds())
        popover = Gtk.Popover(relative_to=self.area)
        popover.set_pointing_to(self._view_rect(item))
        popover.add(text)
        text.connect("key-press-event", self._on_text_key, popover)
        popover.connect("closed", lambda *_: self._finish_text(popover, item.id, buffer))
        text.show()
        popover.popup()
        text.grab_focus()
        return popover, buffer

    def _view_rect(self, item):
        x, y, w, h = render.bounds(self.page, [item])
        left, top = self.to_view(x, y)
        rect = Gdk.Rectangle()
        rect.x, rect.y = int(left), int(top)
        rect.width, rect.height = max(1, int(w * self.zoom)), max(1, int(h * self.zoom))
        return rect

    @staticmethod
    def _on_text_key(_text, event, popover):
        if event.keyval == Gdk.KEY_Escape:
            popover.cancelled = True
            popover.popdown()
            return True
        if event.keyval == Gdk.KEY_Return and event.state & Gdk.ModifierType.CONTROL_MASK:
            popover.popdown()
            return True
        return False

    def _finish_text(self, popover, item_id, buffer):
        value = buffer.get_text(*buffer.get_bounds(), False)
        item = self.page.find(item_id)
        if item and item.text != value and not getattr(popover, "cancelled", False):
            self.edit(lambda: setattr(item, "text", value))
        popover.destroy()
        self.area.grab_focus()

    def selection_png(self):
        """선택한 항목만 담은 PNG 바이트."""
        import io
        box = render.bounds(self.page, self.selected())
        if not box:
            return b""
        x, y, w, h = box
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(w * 2) + 24, int(h * 2) + 24)
        cr = cairo.Context(surface)
        cr.scale(2, 2)
        cr.translate(6 - x, 6 - y)
        for item in self.selected():
            render.draw_item(cr, self.page, item)
        output = io.BytesIO()
        surface.write_to_png(output)
        return output.getvalue()


def _snapshot(item):
    import copy
    return copy.deepcopy(item)
