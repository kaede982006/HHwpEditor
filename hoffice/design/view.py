"""도면 보기: 공통 문서 창의 명령을 도면 편집으로 옮긴다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import base64
import os
import tempfile

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from .. import formats
from ..ui.canvas import ZOOM_STEPS
from ..ui.clipboard import RichClipboard, read_best
from ..ui.view import DocView
from . import drawio, export, model
from .canvas import DiagramCanvas
from .model import Diagram, Edge, Node, Page

_MIME = "application/x-hoffice-diagram"
_ALIGN = {"ObjectAlignLeft": "left", "AlignCenter": "hcenter", "ObjectAlignRight": "right",
          "AlignUp": "top", "AlignMiddle": "vcenter", "AlignDown": "bottom",
          "DistributeHorz": "hspace", "DistributeVert": "vspace"}
_TEXT_ALIGN = {"LeftPara": "left", "CenterPara": "center", "RightPara": "right"}
_COLORS = {"Color": "font_color", "FillColor": "fill", "XLineColor": "stroke"}
_TOGGLES = {"Bold": "bold", "Italic": "italic"}
_MENU = (("잘라내기", "app:cut"), ("복사", "app:copy"), ("붙여넣기", "app:paste"), ("복제", "Duplicate"), None,
         ("맨 앞으로", "BringToFront"), ("맨 뒤로", "SendToBack"), None,
         ("묶기", "FormatGroup"), ("풀기", "FormatUngroup"), None, ("삭제", "Delete"))


class DiagramView(DocView):
    save_formats = formats.SAVE[formats.DESIGN]
    export_formats = formats.EXPORT[formats.DESIGN]

    def __init__(self, diagram):
        super().__init__()
        self.canvas = DiagramCanvas(diagram)
        self.canvas.connect("edited", lambda *_: self.emit("modified", True))
        self.canvas.connect("selection", lambda *_: self._publish_state())
        self.canvas.connect("zoomed", lambda _c, zoom: self.emit("zoomed", zoom))
        self.canvas.popup = self._popup
        self.clipboard = RichClipboard(self.canvas.area)
        self.pack_start(self.canvas, True, True, 0)
        self._commands = {
            "Undo": self.canvas.undo, "Redo": lambda: self.canvas.undo(redo=True),
            "SelectAll": lambda: self.canvas.select({i.id for i in self.page.items}),
            "Delete": self.canvas.delete, "Duplicate": self._duplicate,
            "BringToFront": lambda: self._edit(lambda: model.reorder(self.page, self.canvas.selection, True)),
            "SendToBack": lambda: self._edit(lambda: model.reorder(self.page, self.canvas.selection, False)),
            "FormatGroup": lambda: self._group(True), "FormatUngroup": lambda: self._group(False),
            "ToolLine": lambda: self.canvas.set_tool("line"),
            "ToolDimension": lambda: self.canvas.set_tool("dimension"),
            "ToolSelect": lambda: self.canvas.set_tool("select"),
            "Grid": lambda: self._toggle("show_grid"), "Snap": lambda: self._toggle("snap")}

    @property
    def page(self):
        return self.canvas.page

    def supports(self, command):
        return (command.startswith("app:") or command in self._commands or command in _ALIGN
                or command in _TEXT_ALIGN or command in _COLORS or command in _TOGGLES
                or command in ("CharFontName", "FontHeight", "Routing"))

    def _edit(self, action):
        if self.canvas.selection:
            self.canvas.edit(action)

    def _toggle(self, name):
        setattr(self.canvas, name, not getattr(self.canvas, name))
        self._publish_state()
        self.canvas.area.queue_draw()

    # 명령 -------------------------------------------------------------
    def execute(self, command, args=None):
        value = next(iter(args.values()))["value"] if args else None
        if command in self._commands:
            self._commands[command]()
        elif command in _ALIGN:
            nodes = [i for i in self.canvas.selected() if isinstance(i, Node)]
            self._edit(lambda: model.align(nodes, _ALIGN[command]))
        elif command in _TEXT_ALIGN:
            self.set_style(align=_TEXT_ALIGN[command])
        elif command in _COLORS:
            empty = "#000000" if command == "Color" else None
            self.set_style(**{_COLORS[command]: empty if value < 0 else f"#{value:06x}"})
        elif command in _TOGGLES:
            items, name = self.canvas.selected(), _TOGGLES[command]
            if items:
                self.set_style(**{name: not getattr(items[0].style, name)})
        elif command == "CharFontName":
            self.set_style(font=value)
        elif command == "FontHeight":
            self.set_style(font_size=float(value) * 96 / 72)
        elif command == "Routing":
            self.set_routing(value)
        self.focus_editor()

    def set_style(self, **changes):
        def apply():
            for item in self.canvas.selected():
                for name, value in changes.items():
                    setattr(item.style, name, value)
        self._edit(apply)

    def set_items(self, kind, **changes):
        """선택한 항목 가운데 kind(Node 또는 Edge)의 속성을 바꾼다."""
        def apply():
            for item in self.canvas.selected():
                if isinstance(item, kind):
                    for name, value in changes.items():
                        setattr(item, name, value)
        self._edit(apply)

    def set_routing(self, kind):
        self.canvas.routing = kind
        self.set_items(Edge, routing=kind)

    def _group(self, on):
        def apply():
            name = model.new_group() if on else None
            for item in self.canvas.selected():
                item.group = name
        if on and len(self.canvas.selection) < 2:
            self.emit("status", "묶으려면 두 개 이상을 선택해 주세요.")
            return
        self._edit(apply)

    def _duplicate(self):
        self._insert(self.canvas.selected())

    def _insert(self, items, offset=(20, 20)):
        if items:
            copies = self.canvas.edit(lambda: model.duplicate(self.page, items, offset))
            self.canvas.select({i.id for i in copies})

    def _publish_state(self):
        items = self.canvas.selected()
        style = items[0].style if items else None
        for command, name in _TOGGLES.items():
            self.emit("state", command, str(bool(style and getattr(style, name))).lower())
        for command, name in _TEXT_ALIGN.items():
            self.emit("state", command, str(bool(style and style.align == name)).lower())
        for command, name in (("Grid", "show_grid"), ("Snap", "snap")):
            self.emit("state", command, str(getattr(self.canvas, name)).lower())
        for command, name in (("ToolLine", "line"), ("ToolDimension", "dimension")):
            self.emit("state", command, str(self.canvas.tool == name).lower())
        if style:
            self.emit("state", "CharFontName", style.font)
            self.emit("state", "FontHeight", f"{style.font_size * 72 / 96:g}")

    def _popup(self, event):
        menu = Gtk.Menu()
        for entry in _MENU:
            if entry is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            label, command = entry
            item = Gtk.MenuItem(label=label)
            item.set_sensitive(command == "app:paste" or bool(self.canvas.selection))
            action = {"app:cut": lambda: self.copy(cut=True), "app:copy": self.copy,
                      "app:paste": self.paste}.get(command, lambda c=command: self.execute(c))
            item.connect("activate", lambda _w, a=action: a())
            menu.append(item)
        menu.attach_to_widget(self.canvas.area, None)
        menu.show_all()
        menu.popup_at_pointer(event)

    # 클립보드와 그림 -----------------------------------------------------------
    def copy(self, cut=False):
        items = self.canvas.selected()
        if not items:
            return
        data = drawio.serialize(Diagram([Page(items=items)]))
        text = "\n".join(i.text for i in items if i.text)
        self.clipboard.offer({_MIME: data, "text/plain": text.encode(),
                              "image/png": self.canvas.selection_png()})
        if cut:
            self.canvas.delete()

    def paste(self, plain=False):
        content = read_best()
        if not content:
            return
        mime, data = content
        if mime == _MIME and not plain:
            self._insert(drawio.parse(data).pages[0].items)
        elif mime == "image/png" and not plain:
            with tempfile.NamedTemporaryFile(suffix=".png") as file:
                file.write(data)
                file.flush()
                self.insert_image(file.name)
        else:
            text = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
            if text:
                node = self.canvas.add_shape("text")
                node.text = text

    def insert_image(self, path):
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
            ok, data = pixbuf.save_to_bufferv("png", [], [])
        except GLib.Error as error:
            self.emit("status", f"그림을 읽지 못했습니다: {error.message}")
            return
        if ok:
            node = self.canvas.add_shape("image")
            ratio = min(1, 480 / max(pixbuf.get_width(), pixbuf.get_height()))
            node.w, node.h = pixbuf.get_width() * ratio, pixbuf.get_height() * ratio
            node.style.stroke = None
            node.image = "data:image/png;base64," + base64.b64encode(data).decode()

    # 찾기, 확대, 저장 --------------------------------------------------------
    def find(self, text, backward=False, replace=None, everything=False):
        matches = [i for i in self.page.items if text.lower() in i.text.lower()]
        if not matches:
            self.emit("status", f"'{text}'을(를) 찾을 수 없습니다.")
            return
        if replace is not None:
            chosen = matches if everything else [i for i in matches if i.id in self.canvas.selection][:1]
            if chosen:
                self.canvas.edit(lambda: [setattr(i, "text", i.text.replace(text, replace)) for i in chosen])
                self.emit("status", f"{len(chosen)}개 항목의 글자를 바꾸었습니다.")
            if everything:
                return
        current = next((n for n, i in enumerate(matches) if i.id in self.canvas.selection), None)
        step = -1 if backward else 1
        self.canvas.select({matches[0 if current is None else (current + step) % len(matches)].id})

    def set_zoom(self, zoom):
        self.canvas.set_zoom(zoom)

    def step_zoom(self, direction):
        steps = [z for z in ZOOM_STEPS if (z - self.canvas.zoom) * direction > 0.005]
        if steps:
            self.set_zoom(min(steps) if direction > 0 else max(steps))

    def fit(self, mode):
        self.canvas.fit(mode)

    def focus_editor(self):
        self.canvas.area.grab_focus()

    def save(self, path, _ext, done):
        from ..hwp.view import write_atomically
        done(write_atomically(path, drawio.serialize(self.canvas.diagram)))

    def export(self, path, ext, done):
        done(export.write(self.canvas.diagram, path, ext, self.canvas.index))


def load(path):
    """(도면, 오류)를 준다. path가 없으면 새 도면."""
    if not path:
        return Diagram(), None
    try:
        return drawio.load(path), None
    except (OSError, ValueError) as error:
        return None, f"{os.path.basename(path)}: {error}"
