"""LibreOffice 문서를 보여 주고 편집 입력을 전달하는 GTK 위젯.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import Gdk, GLib, GObject, Gtk, Pango

from ..core import lok_ffi as ffi
from ..core.engine import DRAWING, PRESENTATION, SPREADSHEET
from . import keys
from .clipboard import RichClipboard, read_best
from .tiles import TileCache, numbers

ZOOM_STEPS = (0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4)
_EDIT_WAIT_MS = 1000
_BLINK_MS = 530
_HANDLE_PX = 8
_MARGIN_PX = 16
_ACCENT = (0.16, 0.45, 0.87)
_CURSORS = {"text": "text", "pointer": "default", "crosshair": "crosshair", "move": "move",
            "refhand": "pointer", "nsresize": "ns-resize", "ewresize": "ew-resize",
            "nwse-resize": "nwse-resize", "nesw-resize": "nesw-resize"}


class LokCanvas(Gtk.Grid):
    __gsignals__ = {
        "lok-event": (GObject.SignalFlags.RUN_FIRST, None, (int, str)),
        "view-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, document):
        super().__init__()
        self.doc, self.tiles = document, TileCache(document)
        self.zoom = 1.0
        self.cursor = self.cell = self.graphic = None
        self.selection = []
        self._cursor_shown, self._blink_on = True, True
        self._composing, self._from_keyboard = "", False
        self._held = None  # 글자 편집이 열리기를 기다리는 입력들
        self._handle_drag = None
        self._doc_size = document.size()
        self._build()
        self.clipboard = RichClipboard(self.area)
        document.listeners.append(self._on_event)
        blink = GLib.timeout_add(_BLINK_MS, self._blink)
        self.connect("destroy", lambda *_: GLib.source_remove(blink))

    # 위젯 구성 ---------------------------------------------------------
    def _build(self):
        self.area = Gtk.DrawingArea(can_focus=True, hexpand=True, vexpand=True)
        mask = Gdk.EventMask
        self.area.add_events(
            mask.BUTTON_PRESS_MASK | mask.BUTTON_RELEASE_MASK | mask.POINTER_MOTION_MASK
            | mask.SCROLL_MASK | mask.SMOOTH_SCROLL_MASK | mask.KEY_PRESS_MASK)
        self.hadj, self.vadj = Gtk.Adjustment(), Gtk.Adjustment()
        self.attach(self.area, 0, 0, 1, 1)
        self.attach(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=self.vadj), 1, 0, 1, 1)
        self.attach(Gtk.Scrollbar(orientation=Gtk.Orientation.HORIZONTAL, adjustment=self.hadj), 0, 1, 1, 1)
        for name, handler in (
                ("draw", self._on_draw), ("size-allocate", self._on_resize),
                ("button-press-event", self._on_press), ("button-release-event", self._on_release),
                ("motion-notify-event", self._on_motion), ("scroll-event", self._on_scroll),
                ("key-press-event", self._on_key), ("key-release-event", self._on_key_release),
                ("realize", self._on_realize),
                ("focus-in-event", lambda *_: self._im.focus_in()),
                ("focus-out-event", lambda *_: self._im.focus_out())):
            self.area.connect(name, handler)
        for adjustment in (self.hadj, self.vadj):
            adjustment.connect("value-changed", lambda *_: self._view_moved())
        self._im = Gtk.IMMulticontext()
        self._im.connect("commit", self._on_commit)
        self._im.connect("preedit-changed", self._on_preedit)

    def _on_realize(self, area):
        self._im.set_client_window(area.get_window())
        self.set_zoom(self.zoom)

    # 좌표 -------------------------------------------------------------
    @property
    def scale(self):
        return self.tiles.scale

    def _offset(self):
        """문서 원점이 놓일 화면 좌표. 쪽 문서는 창보다 좁으면 가운데에 둔다."""
        width = self._doc_size[0] * self.scale
        spare = self.area.get_allocated_width() - width
        centered = self.doc.kind != SPREADSHEET and spare > 0
        left = spare / 2 if centered else -self.hadj.get_value()
        return left, -self.vadj.get_value()

    def to_doc(self, x, y):
        left, top = self._offset()
        return (x - left) / self.scale, (y - top) / self.scale

    def to_view(self, x, y):
        left, top = self._offset()
        return x * self.scale + left, y * self.scale + top

    def _view_moved(self):
        x, y = self.to_doc(0, 0)
        alloc = self.area.get_allocation()
        self.doc.set_visible_area(max(0, int(x)), max(0, int(y)),
                                  int(alloc.width / self.scale), int(alloc.height / self.scale))
        self.area.queue_draw()
        self.emit("view-changed")

    def _on_resize(self, *_args):
        self._update_scroll()

    def _update_scroll(self):
        alloc = self.area.get_allocation()
        margin = 0 if self.doc.kind == SPREADSHEET else _MARGIN_PX
        for adjustment, page, length in ((self.hadj, alloc.width, self._doc_size[0]),
                                         (self.vadj, alloc.height, self._doc_size[1])):
            upper = max(page, length * self.scale + margin)
            value = min(adjustment.get_value(), upper - page)
            adjustment.configure(max(0, value), 0, upper, 40, page * 0.9, page)
        self._view_moved()

    def set_zoom(self, zoom):
        x, y = self.to_doc(0, 0)
        self.zoom = min(4.0, max(0.25, zoom))
        self.tiles.set_zoom(self.zoom, self.area.get_scale_factor())
        self._update_scroll()
        self.hadj.set_value(max(0, x) * self.scale)
        self.vadj.set_value(max(0, y) * self.scale)

    def step_zoom(self, direction):
        steps = [z for z in ZOOM_STEPS if (z - self.zoom) * direction > 0.005]
        if steps:
            self.set_zoom(min(steps) if direction > 0 else max(steps))

    def fit_width(self):
        width = self.area.get_allocated_width() - 2 * _MARGIN_PX
        self.set_zoom(width * 15 / max(1, self._doc_size[0]))

    def fit_page(self):
        height = self.area.get_allocated_height() - 2 * _MARGIN_PX
        width = self.area.get_allocated_width() - 2 * _MARGIN_PX
        self.set_zoom(min(width / self._doc_size[0], height / self._doc_size[1]) * 15)

    def reveal(self, rect):
        x, y = self.to_view(rect[0], rect[1])
        w, h = rect[2] * self.scale, rect[3] * self.scale
        alloc, pad = self.area.get_allocation(), 24
        for adjustment, start, size, page in ((self.hadj, x, w, alloc.width),
                                              (self.vadj, y, h, alloc.height)):
            if start < 0:
                adjustment.set_value(adjustment.get_value() + start - pad)
            elif start + size > page:
                adjustment.set_value(adjustment.get_value() + start + size - page + pad)

    # 엔진 이벤트 --------------------------------------------------------
    def _on_event(self, kind, payload):
        cb = ffi.Cb
        if kind == cb.INVALIDATE_TILES:
            self.tiles.invalidate(payload)
        elif kind == cb.CURSOR:
            self._move_cursor(numbers(payload, 4))
        elif kind == cb.CURSOR_VISIBLE:
            self._cursor_shown = payload == "true"
            if self._cursor_shown and self._held is not None:
                self._release_held()
        elif kind == cb.TEXT_SELECTION:
            rects = (numbers(part, 4) for part in payload.split(";"))
            self.selection = [r[:4] for r in rects if r]
        elif kind == cb.GRAPHIC_SELECTION:
            self.graphic = numbers(payload, 4)
        elif kind == cb.CELL_CURSOR:
            self.cell = numbers(payload, 4)
            if self.cell and self._from_keyboard:
                self.reveal(self.cell)
        elif kind == cb.DOCUMENT_SIZE:
            self.refresh_size()
        elif kind == cb.MOUSE_POINTER:
            self._set_pointer(payload)
        self.emit("lok-event", kind, payload)
        self.area.queue_draw()

    def refresh_size(self):
        self._doc_size = self.doc.size()
        self._update_scroll()

    def part_changed(self):
        """시트나 슬라이드를 바꾼 뒤 이전 부분의 그림과 선택을 버린다."""
        self.tiles.clear()
        self.graphic = self.cursor = None
        self.selection = []
        self.refresh_size()

    def _move_cursor(self, rect):
        self.cursor, self._blink_on = rect, True
        if not rect:
            return
        x, y = self.to_view(rect[0], rect[1])
        area = Gdk.Rectangle()
        area.x, area.y = int(x), int(y)
        area.width, area.height = 1, int(rect[3] * self.scale)
        self._im.set_cursor_location(area)
        if self._from_keyboard:
            self.reveal(rect)

    def _set_pointer(self, name):
        window = self.area.get_window()
        if window:
            window.set_cursor(Gdk.Cursor.new_from_name(
                self.get_display(), _CURSORS.get(name, "default")))

    def _blink(self):
        self._blink_on = not self._blink_on
        if self.cursor and self.area.has_focus():
            self.area.queue_draw()
        return True

    # 그리기 -----------------------------------------------------------
    def _on_draw(self, area, cr):
        alloc = area.get_allocation()
        style = area.get_style_context()
        Gtk.render_background(style, cr, 0, 0, alloc.width, alloc.height)
        if self.doc.kind == SPREADSHEET:
            cr.set_source_rgb(1, 1, 1)
        else:
            cr.set_source_rgb(0.91, 0.92, 0.94)
        cr.paint()
        left, top = self._offset()
        cr.translate(round(left), round(top))
        x, y = self.to_doc(0, 0)
        unfinished = self.tiles.draw(cr, x, y, alloc.width / self.scale, alloc.height / self.scale)
        self._draw_overlay(cr)
        if unfinished:
            GLib.idle_add(area.queue_draw)
        return True

    def _rect(self, cr, rect):
        cr.rectangle(*(value * self.scale for value in rect[:4]))

    def _draw_overlay(self, cr):
        if self.selection:
            for rect in self.selection:
                self._rect(cr, rect)
            cr.set_source_rgba(*_ACCENT, 0.25)
            cr.fill()
        if self.cell and self.doc.kind == SPREADSHEET:
            self._rect(cr, self.cell)
            cr.set_source_rgb(*_ACCENT)
            cr.set_line_width(2)
            cr.stroke()
        if self.graphic:
            self._draw_handles(cr)
        if self.cursor and self._cursor_shown and self._blink_on and self.area.has_focus():
            x, y, _w, h = (value * self.scale for value in self.cursor[:4])
            cr.set_source_rgb(0, 0, 0)
            cr.rectangle(round(x), y, 1.5, h)
            cr.fill()

    def _handles(self):
        x, y, w, h = (value * self.scale for value in self.graphic[:4])
        return [(x + w * fx, y + h * fy) for fy in (0, 0.5, 1) for fx in (0, 0.5, 1)
                if (fx, fy) != (0.5, 0.5)]

    def _draw_handles(self, cr):
        self._rect(cr, self.graphic)
        cr.set_source_rgb(*_ACCENT)
        cr.set_line_width(1)
        cr.stroke()
        for hx, hy in self._handles():
            cr.rectangle(hx - _HANDLE_PX / 2, hy - _HANDLE_PX / 2, _HANDLE_PX, _HANDLE_PX)
            cr.set_source_rgb(1, 1, 1)
            cr.fill_preserve()
            cr.set_source_rgb(*_ACCENT)
            cr.stroke()

    # 마우스 -----------------------------------------------------------
    def _handle_at(self, x, y):
        if not self.graphic:
            return None
        left, top = self._offset()
        for hx, hy in self._handles():
            if abs(hx + left - x) <= _HANDLE_PX and abs(hy + top - y) <= _HANDLE_PX:
                return hx / self.scale, hy / self.scale
        return None

    def _on_press(self, area, event):
        area.grab_focus()
        self._from_keyboard = False
        self._finish_composing()
        count = {Gdk.EventType._2BUTTON_PRESS: 2, Gdk.EventType._3BUTTON_PRESS: 3}.get(event.type, 1)
        handle = self._handle_at(event.x, event.y) if event.button == 1 and count == 1 else None
        if handle:
            self._handle_drag = handle
            self.doc.graphic_selection(ffi.SELECT_START, *handle)
            return True
        x, y = self.to_doc(event.x, event.y)
        self.doc.mouse(ffi.MOUSE_DOWN, x, y, count, keys.button_mask(event.button),
                       keys.modifiers(event.state))
        return True

    def _on_release(self, _area, event):
        x, y = self.to_doc(event.x, event.y)
        if self._handle_drag:
            self._handle_drag = None
            self.doc.graphic_selection(ffi.SELECT_END, x, y)
            return True
        self.doc.mouse(ffi.MOUSE_UP, x, y, 1, keys.button_mask(event.button),
                       keys.modifiers(event.state))
        return True

    def _on_motion(self, _area, event):
        if self._handle_drag:
            return True
        x, y = self.to_doc(event.x, event.y)
        self.doc.mouse(ffi.MOUSE_MOVE, x, y, 1, keys.buttons(event.state),
                       keys.modifiers(event.state))
        return True

    def _on_scroll(self, _area, event):
        ok, dx, dy = event.get_scroll_deltas()
        if not ok:
            dx = {Gdk.ScrollDirection.LEFT: -1, Gdk.ScrollDirection.RIGHT: 1}.get(event.direction, 0)
            dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(event.direction, 0)
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            if dy:
                self.step_zoom(-1 if dy > 0 else 1)
            return True
        if event.state & Gdk.ModifierType.SHIFT_MASK:
            dx, dy = dy, 0
        self.hadj.set_value(self.hadj.get_value() + dx * 60)
        self.vadj.set_value(self.vadj.get_value() + dy * 60)
        return True

    # 키보드와 입력기 ------------------------------------------------------
    def _on_key(self, _area, event):
        self._from_keyboard = True
        if self._im.filter_keypress(event):
            return True
        pair = keys.translate(event)
        if not pair:
            return False
        self._finish_composing()
        self._send(self.doc.key, *pair)
        return True

    def _on_key_release(self, _area, event):
        return self._im.filter_keypress(event)

    def _on_commit(self, _context, text):
        self._from_keyboard = True
        composing, self._composing = self._composing, ""
        if composing or not text.isascii():
            self._start_text_edit()
            self._send(self.doc.compose, text, True)
        else:
            self._send(self.doc.type_text, text)

    def _on_preedit(self, context):
        text = context.get_preedit_string()[0]
        if text or self._composing:
            self._start_text_edit()
            self._composing = text
            self._send(self.doc.compose, text)

    def _finish_composing(self):
        if self._composing:
            text, self._composing = self._composing, ""
            self._im.reset()
            self._send(self.doc.compose, text, True)

    def _send(self, action, *args):
        """입력을 엔진에 보낸다. 글자 편집이 열리는 중이면 열릴 때까지 모아 둔다."""
        if self._held is None:
            action(*args)
        else:
            self._held.append((action, args))

    def _start_text_edit(self):
        """글자 편집 중이 아닐 때 조합 입력이 오면 엔진이 버린다. 먼저 편집을 연다.

        영문 키는 엔진이 스스로 편집을 시작하므로 이 처리가 필요 없다. 고른 개체가
        없으면 영문 키와 똑같이 첫 개체(보통 제목)를 고른다.
        """
        editing = self.cursor and self._cursor_shown
        if self.doc.kind not in (PRESENTATION, DRAWING) or editing or self._held is not None:
            return
        self._held = []
        if not self.graphic:
            self.doc.key(0, keys.TAB)
        self.doc.key(0, keys.F2)
        # 편집할 개체가 없는 쪽이면 커서가 오지 않으므로 기다리기를 그만둔다.
        GLib.timeout_add(_EDIT_WAIT_MS, self._release_held)

    def _release_held(self):
        held, self._held = self._held or (), None
        if self.get_realized():
            for action, args in held:
                action(*args)
        return False

    # 클립보드 ----------------------------------------------------------
    def copy(self, cut=False):
        content = {"text/plain": self.doc.selection("text/plain;charset=utf-8"),
                   "text/html": self.doc.selection("text/html")}
        if self.graphic and not content["text/plain"]:
            content["image/png"] = self.doc.selection("image/png")
        self.doc.uno("Cut" if cut else "Copy")
        self.clipboard.offer(content)

    def paste(self, plain=False):
        if self.clipboard.owned and not plain:
            self.doc.uno("Paste")
            return
        content = read_best()
        if not content:
            return
        mime, data = content
        if plain or mime == "application/x-hoffice-diagram":
            text = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
            if not text:
                return
            mime, data = "text/plain;charset=utf-8", text.encode()
        self.doc.paste(mime, data)


def monospace(widget):
    """수식 입력줄처럼 자릿수가 중요한 칸에 쓰는 글꼴."""
    attrs = Pango.AttrList()
    attrs.insert(Pango.attr_family_new("D2Coding, monospace"))
    widget.set_attributes(attrs)
