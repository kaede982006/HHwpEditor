"""표 계산 화면의 행·열 머리글: 선택과 크기 조절.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import Gdk, Gtk, Pango, PangoCairo

from ..ui import keys
from ..ui.ribbon import typed

CORNER = (52, 24)
_GRAB_PX = 4
_MIN_PX = 6


class _Header(Gtk.DrawingArea):
    """axis는 엔진이 주는 목록 이름('columns' 또는 'rows')이다."""
    axis = None

    def __init__(self, view):
        super().__init__()
        self.view, self.canvas = view, view.canvas
        self._items, self._drag = [], None
        mask = Gdk.EventMask
        self.add_events(mask.BUTTON_PRESS_MASK | mask.BUTTON_RELEASE_MASK | mask.POINTER_MOTION_MASK)
        self.connect("draw", self._on_draw)
        self.connect("button-press-event", self._on_press)
        self.connect("button-release-event", self._on_release)
        self.connect("motion-notify-event", self._on_motion)
        self.canvas.connect("view-changed", lambda *_: self.reload())
        self.canvas.connect("lok-event", lambda *_: self.queue_draw())

    def reload(self):
        canvas = self.canvas
        x, y = canvas.to_doc(0, 0)
        alloc = canvas.area.get_allocation()
        width, height = alloc.width / canvas.scale, alloc.height / canvas.scale
        info = self.view.doc.values(
            f"ViewRowColumnHeaders?x={max(0, int(x))}&y={max(0, int(y))}"
            f"&width={int(width)}&height={int(height)}")
        entries = info.get(self.axis, [])
        # 첫 항목은 화면 밖 바로 앞 칸의 끝 위치이고, 이후는 각 칸의 끝 위치다.
        self._items = []
        for before, entry in zip(entries, entries[1:]):
            start, end = int(before["size"]), int(entry["size"])
            if end > start:
                self._items.append((entry["text"], start, end))
        self.queue_draw()

    def _position(self, value):
        """엔진 픽셀 위치를 이 위젯의 좌표로 바꾼다."""
        return value / self.canvas.tiles.device_scale - self._scroll()

    def _hit(self, position):
        for index, (text, start, end) in enumerate(self._items):
            if abs(self._position(end) - position) <= _GRAB_PX:
                return index, True
            if self._position(start) <= position < self._position(end):
                return index, False
        return None, False

    def _on_draw(self, _area, cr):
        alloc = self.get_allocation()
        style = self.get_style_context()
        Gtk.render_background(style, cr, 0, 0, alloc.width, alloc.height)
        text_color = style.get_color(Gtk.StateFlags.NORMAL)
        active = self._active_range()
        layout = self.create_pango_layout("")
        layout.set_font_description(Pango.FontDescription("9"))
        for text, start, end in self._items:
            x, y, w, h = self._box(self._position(start), self._position(end), alloc)
            if active and start < active[1] and end > active[0]:
                cr.set_source_rgba(0.11, 0.49, 0.29, 0.22)
                cr.rectangle(x, y, w, h)
                cr.fill()
            cr.set_source_rgba(text_color.red, text_color.green, text_color.blue, 0.25)
            cr.set_line_width(1)
            cr.rectangle(round(x) - 0.5, round(y) - 0.5, round(w), round(h))
            cr.stroke()
            Gdk.cairo_set_source_rgba(cr, text_color)
            layout.set_text(str(text), -1)
            tw, th = layout.get_pixel_size()
            cr.save()
            cr.rectangle(x, y, w, h)
            cr.clip()
            cr.move_to(x + (w - tw) / 2, y + (h - th) / 2)
            PangoCairo.show_layout(cr, layout)
            cr.restore()
        return True

    def _active_range(self):
        cell = self.canvas.cell
        if not cell:
            return None
        start, size = self._cell_span(cell)
        factor = self.canvas.scale * self.canvas.tiles.device_scale
        return start * factor + 1, (start + size) * factor - 1

    def _on_press(self, _area, event):
        index, edge = self._hit(self._along(event))
        if index is None:
            return True
        if edge and event.type == Gdk.EventType._2BUTTON_PRESS:
            self._auto_size(self._items[index][0])
        elif edge:
            self._drag = (index, self._along(event))
        else:
            self._select(self._items[index][0], keys.modifiers(event.state))
        return True

    def _on_motion(self, _area, event):
        _index, edge = self._hit(self._along(event))
        name = self.resize_cursor if edge or self._drag else "default"
        self.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))
        return True

    def _on_release(self, _area, event):
        if self._drag:
            (index, origin), self._drag = self._drag, None
            delta = self._along(event) - origin
            text, start, end = self._items[index]
            if abs(delta) >= 1:
                size_px = max(_MIN_PX, (end - start) / self.canvas.tiles.device_scale + delta)
                self._resize(text, round(size_px / self.canvas.scale * 2540 / 1440))
        return True


def column_index(name):
    """'A' → 0, 'AA' → 26."""
    value = 0
    for char in name:
        value = value * 26 + ord(char) - ord("A") + 1
    return value - 1


class ColumnHeader(_Header):
    axis, resize_cursor = "columns", "col-resize"

    def __init__(self, view):
        super().__init__(view)
        self.set_size_request(-1, CORNER[1])

    def _scroll(self):
        return self.canvas.hadj.get_value()

    @staticmethod
    def _along(event):
        return event.x

    @staticmethod
    def _box(start, end, alloc):
        return start, 0, end - start, alloc.height

    @staticmethod
    def _cell_span(cell):
        return cell[0], cell[2]

    def _select(self, text, modifier):
        self.view.execute("SelectColumn", {
            "Col": typed("unsigned short", column_index(text)),
            "Modifier": typed("unsigned short", modifier)})

    def _resize(self, text, size):
        self.view.execute("ColumnWidth", {
            "ColumnWidth": typed("unsigned short", size),
            "Column": typed("unsigned short", column_index(text) + 1)})

    def _auto_size(self, text):
        self._select(text, 0)
        self.view.execute("SetOptimalColumnWidthDirect")


class RowHeader(_Header):
    axis, resize_cursor = "rows", "row-resize"

    def __init__(self, view):
        super().__init__(view)
        self.set_size_request(CORNER[0], -1)

    def _scroll(self):
        return self.canvas.vadj.get_value()

    @staticmethod
    def _along(event):
        return event.y

    @staticmethod
    def _box(start, end, alloc):
        return 0, start, alloc.width, end - start

    @staticmethod
    def _cell_span(cell):
        return cell[1], cell[3]

    def _select(self, text, modifier):
        self.view.execute("SelectRow", {
            "Row": typed("long", int(text) - 1), "Modifier": typed("unsigned short", modifier)})

    def _resize(self, text, size):
        self.view.execute("RowHeight", {
            "RowHeight": typed("unsigned short", size), "Row": typed("long", int(text))})

    def _auto_size(self, text):
        self._select(text, 0)
        self.view.execute("SetOptimalRowHeight")
