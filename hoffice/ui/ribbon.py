"""리본 도구 모음: 앱은 데이터로 단추를 선언하고, 여기서 위젯으로 바꾼다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from dataclasses import dataclass, field

from gi.repository import Gdk, Gtk, PangoCairo

from . import icons

_ROW = 2
FONT_SIZES = (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 40, 48, 60, 72, 96)
PALETTE = (
    "000000", "434343", "666666", "999999", "cccccc", "ffffff",
    "c00000", "ff0000", "ffc000", "ffff00", "92d050", "00b050",
    "00b0f0", "0070c0", "002060", "7030a0", "f4b6c2", "ffe5cc",
    "fff2cc", "e2f0d9", "ddebf7", "d9e2f3", "ead1dc", "8b5a2b")


@dataclass(frozen=True)
class B:
    """단추 하나. command는 UNO 명령 이름이거나 'app:이름'이다."""
    command: str
    label: str
    icon: str = ""
    big: bool = False
    toggle: bool = False
    text: bool = False
    args: dict = None
    menu: tuple = None


@dataclass(frozen=True)
class W:
    """글꼴·색처럼 값을 고르는 위젯. kind: font, size, color."""
    kind: str
    command: str = ""
    label: str = ""
    argument: str = ""
    icon: str = ""


@dataclass(frozen=True)
class G:
    title: str
    big: tuple = ()
    rows: tuple = field(default=())


def typed(kind, value):
    return {"type": kind, "value": value}


def system_fonts():
    families = PangoCairo.FontMap.get_default().list_families()
    return sorted({family.get_name() for family in families})


class Ribbon(Gtk.Notebook):
    """execute(command, args)를 부르고, set_state로 받은 상태를 단추에 반영한다."""

    def __init__(self, tabs, execute, supports):
        super().__init__(scrollable=True, show_border=False)
        self.get_style_context().add_class("ribbon")
        self._execute, self._supports = execute, supports
        self._buttons, self._loading = {}, False
        self._fonts = self._sizes = None
        for title, groups in tabs:
            self.append_page(self._page(groups), Gtk.Label(label=title))

    def _page(self, groups):
        box = Gtk.Box(spacing=2)
        for index, group in enumerate(groups):
            if index:
                box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 3)
            box.pack_start(self._group(group), False, False, 0)
        scroller = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER,
                                      hscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        scroller.add(box)
        return scroller

    def _group(self, group):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body = Gtk.Box(spacing=2)
        for item in group.big:
            body.pack_start(self._widget(item), False, False, 0)
        if group.rows:
            rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=_ROW,
                           valign=Gtk.Align.CENTER)
            for items in group.rows:
                row = Gtk.Box(spacing=1)
                for item in items:
                    row.pack_start(self._widget(item), False, False, 0)
                rows.pack_start(row, False, False, 0)
            body.pack_start(rows, False, False, 0)
        outer.pack_start(body, True, True, 0)
        caption = Gtk.Label(label=group.title)
        caption.get_style_context().add_class("ribbon-caption")
        outer.pack_end(caption, False, False, 0)
        return outer

    def _widget(self, item):
        if isinstance(item, W):
            maker = {"font": self._font_box, "size": self._size_box, "color": self._color_button}
            widget = maker[item.kind](item)
        elif item.menu:
            widget = self._menu_button(item)
        else:
            widget = self._button(item)
        self._buttons.setdefault(item.command, []).append(widget)
        widget.set_sensitive(self._supports(item.command))
        return widget

    # 단추 -------------------------------------------------------------
    def _decorate(self, button, item):
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_focus_on_click(False)
        button.set_tooltip_text(item.label)
        icon = item.icon or item.command.split("?")[0]
        if not item.big and not item.text:
            button.add(icons.image(icon, 20))
            return
        box = Gtk.Box(spacing=4, orientation=Gtk.Orientation.VERTICAL if item.big
                      else Gtk.Orientation.HORIZONTAL)
        box.pack_start(icons.image(icon, 32 if item.big else 18), item.big, True, 0)
        box.pack_start(Gtk.Label(label=item.label, justify=Gtk.Justification.CENTER), False, False, 0)
        button.add(box)

    def _button(self, item):
        button = Gtk.ToggleButton() if item.toggle else Gtk.Button()
        self._decorate(button, item)
        button.connect("clicked", self._on_clicked, item)
        return button

    def _on_clicked(self, _button, item):
        if not self._loading:
            self._execute(item.command, item.args)

    def _menu_button(self, item):
        button, menu = Gtk.MenuButton(), Gtk.Menu()
        self._decorate(button, item)
        for entry in item.menu:
            if entry is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            choice = Gtk.MenuItem(label=entry.label)
            choice.connect("activate", lambda _w, e=entry: self._execute(e.command, e.args))
            choice.set_sensitive(self._supports(entry.command))
            menu.append(choice)
        menu.show_all()
        button.set_popup(menu)
        return button

    # 값 위젯 -----------------------------------------------------------
    def _combo(self, item, values, width):
        combo = Gtk.ComboBoxText.new_with_entry()
        for value in values:
            combo.append_text(str(value))
        entry = combo.get_child()
        entry.set_width_chars(width)
        entry.set_max_width_chars(width)
        combo.set_tooltip_text(item.label)
        combo.connect("changed", lambda c: c.get_active() >= 0 and self._apply(item, entry.get_text()))
        entry.connect("activate", lambda e: self._apply(item, e.get_text()))
        return combo

    def _font_box(self, item):
        self._fonts = self._combo(item, system_fonts(), 16)
        return self._fonts

    def _size_box(self, item):
        self._sizes = self._combo(item, FONT_SIZES, 4)
        return self._sizes

    def _apply(self, item, text):
        text = text.strip()
        if self._loading or not text:
            return
        if item.kind == "font":
            args = {"CharFontName.FamilyName": typed("string", text)}
        else:
            try:
                args = {"FontHeight.Height": typed("float", float(text))}
            except ValueError:
                return
        self._execute(item.command, args)

    def _color_button(self, item):
        button = Gtk.MenuButton()
        self._decorate(button, B(item.command, item.label, item.icon))
        popover = Gtk.Popover()
        grid = Gtk.Grid(row_spacing=3, column_spacing=3, margin=8)
        for index, code in enumerate(PALETTE):
            swatch = Gtk.Button(tooltip_text=f"#{code}")
            swatch.add(self._swatch(code))
            swatch.connect("clicked", lambda _b, c=code: self._pick(popover, item, int(c, 16)))
            grid.attach(swatch, index % 6, index // 6, 1, 1)
        none = Gtk.Button(label="없음/자동")
        none.connect("clicked", lambda _b: self._pick(popover, item, -1))
        more = Gtk.Button(label="다른 색…")
        more.connect("clicked", lambda _b: self._custom_color(popover, item))
        grid.attach(none, 0, 4, 3, 1)
        grid.attach(more, 3, 4, 3, 1)
        grid.show_all()
        popover.add(grid)
        button.set_popover(popover)
        return button

    @staticmethod
    def _swatch(code):
        area, color = Gtk.DrawingArea(), Gdk.RGBA()
        color.parse(f"#{code}")
        area.set_size_request(18, 18)

        def draw(_area, cr):
            Gdk.cairo_set_source_rgba(cr, color)
            cr.paint()
        area.connect("draw", draw)
        return area

    def _pick(self, popover, item, value):
        popover.popdown()
        self._execute(item.command, {item.argument: typed("long", value)})

    def _custom_color(self, popover, item):
        popover.popdown()
        dialog = Gtk.ColorChooserDialog(title=item.label, transient_for=self.get_toplevel(),
                                        use_alpha=False)
        if dialog.run() == Gtk.ResponseType.OK:
            c = dialog.get_rgba()
            value = (round(c.red * 255) << 16) + (round(c.green * 255) << 8) + round(c.blue * 255)
            self._execute(item.command, {item.argument: typed("long", value)})
        dialog.destroy()

    # 상태 반영 ----------------------------------------------------------
    def set_state(self, command, value):
        self._loading = True
        try:
            if command == "CharFontName" and self._fonts:
                self._fonts.get_child().set_text(value)
            elif command == "FontHeight" and self._sizes:
                self._sizes.get_child().set_text(value)
            else:
                for button in self._buttons.get(command, ()):
                    self._set_button(button, command, value)
        finally:
            self._loading = False

    def _set_button(self, button, command, value):
        button.set_sensitive(value != "disabled" and self._supports(command))
        if isinstance(button, Gtk.ToggleButton) and value in ("true", "false"):
            button.set_active(value == "true")

    def refresh_support(self):
        for command, widgets in self._buttons.items():
            for widget in widgets:
                widget.set_sensitive(self._supports(command))
