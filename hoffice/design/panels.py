"""도면 창 양쪽의 도형 상자와 속성 패널.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import Gdk, Gtk

from . import render, shapes
from .model import MM, Edge, Node, Style

_THUMB = (46, 38)
_DRAG = Gtk.TargetEntry.new("application/x-hoffice-shape", Gtk.TargetFlags.SAME_APP, 0)
_ARROWS = (("none", "없음"), ("classic", "화살표"), ("block", "삼각형"), ("blockEmpty", "빈 삼각형"),
           ("open", "열린 화살표"), ("diamond", "마름모"), ("diamondEmpty", "빈 마름모"), ("oval", "점"))
_ROUTING = (("orthogonal", "직각"), ("straight", "직선"), ("curved", "곡선"))
_PAPERS = (("A4 가로", 297, 210), ("A4 세로", 210, 297), ("A3 가로", 420, 297), ("A3 세로", 297, 420),
           ("A2 가로", 594, 420), ("A1 가로", 841, 594))
_SCALES = (1, 2, 5, 10, 20, 50, 100, 200, 500)


def shape_palette(view):
    """끌어다 놓거나 눌러서 도형을 넣는 상자."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for index, category in enumerate(shapes.CATEGORIES):
        flow = Gtk.FlowBox(max_children_per_line=3, min_children_per_line=3, homogeneous=True,
                           selection_mode=Gtk.SelectionMode.NONE)
        for shape in shapes.SHAPES.values():
            if shape.category == category:
                flow.add(_shape_button(view, shape))
        expander = Gtk.Expander(label=category, expanded=index < 2)
        expander.add(flow)
        box.pack_start(expander, False, False, 3)
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroller.set_size_request(226, -1)
    scroller.add(box)
    _accept_shapes(view)
    return scroller


def _shape_button(view, shape):
    button = Gtk.Button(relief=Gtk.ReliefStyle.NONE, tooltip_text=shape.label, focus_on_click=False)
    thumb = Gtk.DrawingArea()
    thumb.set_size_request(*_THUMB)
    thumb.connect("draw", _draw_thumb, shape)
    button.add(thumb)
    button.connect("clicked", lambda *_: view.canvas.add_shape(shape.key))
    button.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [_DRAG], Gdk.DragAction.COPY)
    button.connect("drag-data-get", lambda _b, _c, data, _i, _t: data.set(
        data.get_target(), 8, shape.key.encode()))
    return button


def _draw_thumb(widget, cr, shape):
    ratio = min((_THUMB[0] - 8) / shape.size[0], (_THUMB[1] - 8) / shape.size[1])
    w, h = shape.size[0] * ratio, max(4, shape.size[1] * ratio)
    color = widget.get_style_context().get_color(Gtk.StateFlags.NORMAL)
    line = "#%02x%02x%02x" % tuple(round(c * 255) for c in (color.red, color.green, color.blue))
    alloc = widget.get_allocation()
    text = "가" if shape.key == "text" else ""
    filled = shape.fill if shape.key == "wall" else None
    render.draw_node(cr, Node("", shape.key, (alloc.width - w) / 2, (alloc.height - h) / 2, w, h, text,
                              Style(fill=filled, stroke=line, width=1.2, font_color=line, font_size=15)))
    return True


def _accept_shapes(view):
    area = view.canvas.area
    area.drag_dest_set(Gtk.DestDefaults.ALL, [_DRAG], Gdk.DragAction.COPY)
    area.connect("drag-data-received", lambda _w, _c, x, y, data, _i, _t: view.canvas.add_shape(
        data.get_data().decode(), *view.canvas.to_page(x, y)))


class PropertyPanel(Gtk.ScrolledWindow):
    """선택한 항목의 위치, 크기, 선 모양과 페이지 설정."""

    def __init__(self, view):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.set_size_request(280, -1)
        self.set_hexpand(False)  # 안쪽 입력칸의 확장이 도면 자리를 빼앗지 않게 한다
        self.view, self._loading = view, False
        self._grid = Gtk.Grid(row_spacing=6, column_spacing=8, margin=8)
        self._row = 0
        self._build_shape()
        self._build_line()
        self._build_page()
        self.add(self._grid)
        view.canvas.connect("selection", lambda *_: self.refresh())
        self.refresh()

    # 만들기 ------------------------------------------------------------
    def _title(self, text):
        label = Gtk.Label(label=text, xalign=0)
        label.get_style_context().add_class("panel-title")
        self._grid.attach(label, 0, self._row, 2, 1)
        self._row += 1

    def _add(self, label, widget):
        self._grid.attach(Gtk.Label(label=label, xalign=0), 0, self._row, 1, 1)
        widget.set_hexpand(True)
        self._grid.attach(widget, 1, self._row, 1, 1)
        self._row += 1
        return widget

    def _spin(self, label, low, high, step, digits, apply):
        spin = Gtk.SpinButton.new_with_range(low, high, step)
        spin.set_digits(digits)
        spin.set_width_chars(7)
        spin.connect("value-changed", lambda s: self._loading or apply(s.get_value()))
        return self._add(label, spin)

    def _choice(self, label, options, apply):
        combo = Gtk.ComboBoxText()
        for key, name in options:
            combo.append(str(key), name)
        combo.connect("changed", lambda c: self._loading or apply(c.get_active_id()))
        return self._add(label, combo)

    def _build_shape(self):
        self._title("위치와 크기")
        view = self.view
        self._geometry = {name: self._spin(label, low, 10000, 1, 1, lambda v, n=name: view.set_items(
            Node, **{n: v * MM})) for name, label, low in (
                ("x", "가로 위치 (mm)", -10000), ("y", "세로 위치 (mm)", -10000),
                ("w", "너비 (mm)", .5), ("h", "높이 (mm)", .5))}
        self._rotation = self._spin("회전 (°)", 0, 359, 15, 0, lambda v: view.set_items(Node, rotation=v))
        self._opacity = self._spin("불투명도 (%)", 0, 100, 10, 0, lambda v: view.set_style(opacity=v / 100))

    def _build_line(self):
        self._title("선")
        view = self.view
        self._width = self._spin("굵기", .25, 40, .5, 2, lambda v: view.set_style(width=v))
        self._dash = Gtk.CheckButton(label="점선")
        self._dash.connect("toggled", lambda b: self._loading or view.set_style(dash=b.get_active()))
        self._add("모양", self._dash)
        self._routing = self._choice("경로", _ROUTING, view.set_routing)
        self._start = self._choice("시작 모양", _ARROWS, lambda v: view.set_items(Edge, start_arrow=v))
        self._end = self._choice("끝 모양", _ARROWS, lambda v: view.set_items(Edge, end_arrow=v))

    def _build_page(self):
        self._title("페이지")
        self._paper = self._choice("용지", [(i, p[0]) for i, p in enumerate(_PAPERS)], self._set_paper)
        self._scale = self._choice("축척", [(s, f"1:{s}") for s in _SCALES], self._set_scale)
        note = Gtk.Label(label="치수선은 축척을 곱한 실제 길이(mm)를 보여 줍니다.", xalign=0, wrap=True,
                         max_width_chars=24)
        note.get_style_context().add_class("recent-path")
        self._grid.attach(note, 0, self._row, 2, 1)

    def _set_paper(self, index):
        _name, width, height = _PAPERS[int(index)]

        def apply():
            self.view.page.width, self.view.page.height = round(width * MM), round(height * MM)
        self.view.canvas.edit(apply)

    def _set_scale(self, value):
        self.view.canvas.edit(lambda: setattr(self.view.page, "scale", float(value)))

    # 선택 반영 -----------------------------------------------------------
    def refresh(self):
        self._loading = True
        items = self.view.canvas.selected()
        node = next((i for i in items if isinstance(i, Node)), None)
        edge = next((i for i in items if isinstance(i, Edge)), None)
        for name, spin in self._geometry.items():
            spin.set_sensitive(node is not None)
            if node:
                spin.set_value(getattr(node, name) / MM)
        self._rotation.set_sensitive(node is not None)
        self._rotation.set_value(node.rotation if node else 0)
        for widget in (self._opacity, self._width, self._dash):
            widget.set_sensitive(bool(items))
        if items:
            style = items[0].style
            self._opacity.set_value(style.opacity * 100)
            self._width.set_value(style.width)
            self._dash.set_active(style.dash)
        self._routing.set_active_id(edge.routing if edge else self.view.canvas.routing)
        for combo, name in ((self._start, "start_arrow"), (self._end, "end_arrow")):
            combo.set_sensitive(edge is not None)
            combo.set_active_id(getattr(edge, name) if edge else None)
        self._show_page()
        self._loading = False

    def _show_page(self):
        page = self.view.page
        size = next((i for i, (_n, w, h) in enumerate(_PAPERS)
                     if abs(w * MM - page.width) < 3 and abs(h * MM - page.height) < 3), None)
        self._paper.set_active_id(None if size is None else str(size))
        self._scale.set_active_id(f"{page.scale:g}")
