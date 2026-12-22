"""Design: 도면 모델, draw.io 형식, 마우스로 하는 편집.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import base64
import re
import shutil
import tempfile
import unittest
import urllib.parse
import zlib
from pathlib import Path
from types import SimpleNamespace

from harness import Gdk, open_window, pump

from hoffice.design import drawio, export, model, routing, shapes
from hoffice.design.model import MM, Diagram, Edge, End, Node, Page

_SHIFT = int(Gdk.ModifierType.SHIFT_MASK)


class ModelTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hoffice-test-"))
        self.addCleanup(shutil.rmtree, self.dir)

    def diagram(self):
        """모든 도형과 여러 연결선이 든 도면."""
        page = Page("시험")
        for index, key in enumerate(shapes.SHAPES):
            w, h = shapes.get(key).size
            page.items.append(Node(f"n{index}", key, index % 9 * 120, index // 9 * 110, w, h, f"글자 {index}\n<&\"'>"))
        for index, kind in enumerate(("orthogonal", "straight", "curved")):
            page.items.append(Edge(f"e{index}", End(f"n{index}", (1, .5)), End(f"n{index + 12}"),
                                   text="연결", routing=kind))
        page.items.append(Edge("d", End(x=0, y=600), End(x=100 * MM, y=600), dimension=True, routing="straight"))
        return Diagram([page])

    def test_drawio_round_trip(self):
        diagram, path = self.diagram(), self.dir / "a.drawio"
        path.write_bytes(drawio.serialize(diagram))
        loaded = drawio.load(str(path))
        self.assertEqual(len(loaded.pages[0].items), len(diagram.pages[0].items))
        for old, new in zip(diagram.pages[0].items, loaded.pages[0].items):
            self.assertEqual((old.text, type(old)), (new.text, type(new)))
            if isinstance(old, Node):
                self.assertEqual((old.shape, round(old.x), round(old.w)), (new.shape, round(new.x), round(new.w)))
            else:
                self.assertEqual((old.start.node, old.end.node, old.routing), (new.start.node, new.end.node, new.routing))

    def test_reads_files_made_by_drawio(self):
        """draw.io가 쓰는 압축 저장 형식과 HTML 글자."""
        xml = ('<mxGraphModel dx="800" dy="600" grid="1" pageWidth="827" pageHeight="1169"><root>'
               '<mxCell id="0"/><mxCell id="1" parent="0"/>'
               '<mxCell id="a" value="&lt;b&gt;시작&lt;/b&gt;&lt;br&gt;점" style="ellipse;whiteSpace=wrap;html=1;'
               'fillColor=#dae8fc;strokeColor=#6c8ebf;" vertex="1" parent="1">'
               '<mxGeometry x="40" y="40" width="120" height="80" as="geometry"/></mxCell>'
               '<mxCell id="b" value="끝" style="rounded=1;html=1;" vertex="1" parent="1">'
               '<mxGeometry x="300" y="40" width="120" height="60" as="geometry"/></mxCell>'
               '<mxCell id="c" style="edgeStyle=orthogonalEdgeStyle;html=1;exitX=1;exitY=0.5;" edge="1" '
               'parent="1" source="a" target="b"><mxGeometry relative="1" as="geometry"/></mxCell></root></mxGraphModel>')
        packer = zlib.compressobj(9, zlib.DEFLATED, -15)
        packed = packer.compress(urllib.parse.quote(xml).encode()) + packer.flush()
        data = f'<mxfile host="app.diagrams.net"><diagram name="Page-1">{base64.b64encode(packed).decode()}</diagram></mxfile>'
        page = drawio.parse(data.encode()).pages[0]
        self.assertEqual(page.find("a").text, "시작\n점")
        self.assertEqual(page.find("a").style.fill, "#dae8fc")
        self.assertEqual((page.find("c").start.node, page.find("c").end.node), ("a", "b"))

    def test_broken_file_is_reported(self):
        for data in (b"", b"<mxfile", b"<html/>", b"<mxfile><diagram>!!</diagram></mxfile>"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                drawio.parse(data)

    def test_export(self):
        for ext, magic in (("pdf", b"%PDF"), ("svg", b"<?xml"), ("png", b"\x89PNG")):
            path = self.dir / f"a.{ext}"
            self.assertIsNone(export.write(self.diagram(), str(path), ext))
            self.assertTrue(path.read_bytes().startswith(magic))

    def test_edges_follow_and_die_with_nodes(self):
        page = self.diagram().pages[0]
        before = routing.path(page, page.find("e0"))[0]
        page.find("n0").x += 50
        after = routing.path(page, page.find("e0"))[0]
        self.assertAlmostEqual(after[0] - before[0], 50)
        model.remove(page, {"n0"})
        for edge in page.edges():
            self.assertNotIn("n0", (edge.start.node, edge.end.node))
            self.assertGreaterEqual(len(routing.path(page, edge)), 2)


class CanvasTest(unittest.TestCase):
    def setUp(self):
        self.window = open_window("design")
        self.addCleanup(self.window.destroy)
        self.view, self.canvas = self.window.view, self.window.view.canvas

    def event(self, x, y, state=0):
        x, y = self.canvas.to_view(x, y)
        return SimpleNamespace(x=x, y=y, button=1, state=Gdk.ModifierType(state), type=Gdk.EventType.BUTTON_PRESS)

    def drag(self, start, end, state=0):
        canvas = self.canvas
        canvas._on_motion(canvas.area, self.event(*start))
        canvas._on_press(canvas.area, self.event(*start, state))
        middle = [(a + b) / 2 for a, b in zip(start, end)]
        for point in (middle, end):
            canvas._on_motion(canvas.area, self.event(*point, state))
        canvas._on_release(canvas.area, self.event(*end, state))

    def two_nodes(self):
        a, b = self.canvas.add_shape("rect", 200, 100), self.canvas.add_shape("ellipse", 200, 300)
        self.canvas.select(())
        return a, b

    def test_connect_move_and_undo(self):
        a, b = self.two_nodes()
        self.drag((200, a.y + a.h), (200, b.y))
        edge = self.canvas.page.edges()[0]
        self.assertEqual((edge.start.node, edge.end.node), (a.id, b.id))
        self.assertEqual((edge.start.port, edge.end.port), ((.5, 1), (.5, 0)))
        self.assertTrue(self.window.modified)
        self.canvas.select(())
        x = b.x
        self.drag((200, 300), (400, 300))
        self.assertAlmostEqual(b.x - x, 200, delta=5)
        self.view.execute("Undo")
        self.assertAlmostEqual(self.canvas.page.find(b.id).x, x)
        self.view.execute("Undo")
        self.assertFalse(self.canvas.page.edges())

    def test_click_does_not_add_undo_step(self):
        self.two_nodes()
        self.drag((200, 100), (200, 100))
        self.view.execute("Undo")
        self.assertEqual(len(self.canvas.page.items), 1)

    def test_resize_and_rotate(self):
        a, _b = self.two_nodes()
        self.canvas.select({a.id})
        left, width = a.x, a.w
        self.drag((a.x + a.w, a.y + a.h / 2), (a.x + a.w + 60, a.y + a.h / 2))
        self.assertAlmostEqual(a.x, left)
        self.assertAlmostEqual(a.w, width + 60, delta=10)
        handle = self.canvas._rotate_handle(a)
        self.drag(handle, (a.center[0] + 100, a.center[1]))
        self.assertEqual(a.rotation, 90)

    def test_dimension_line_uses_scale(self):
        from hoffice.design.render import dimension_text
        self.view.execute("ToolDimension")
        self.drag((100, 500), (100 + 100 * MM, 500), _SHIFT)
        line = self.canvas.page.items[-1]
        self.assertTrue(line.dimension)
        self.canvas.page.scale = 50
        value = float(re.sub(r"[^\d.]", "", dimension_text(self.canvas.page, routing.path(self.canvas.page, line))))
        self.assertAlmostEqual(value, 5000, delta=100)

    def test_group_copy_paste(self):
        a, b = self.two_nodes()
        self.canvas.select({a.id, b.id})
        self.view.execute("FormatGroup")
        self.canvas.select({a.id})
        self.assertEqual(self.canvas.selection, {a.id, b.id})
        copies = self.view._insert(self.canvas.selected())
        self.assertIsNone(copies)
        self.assertEqual(len(self.canvas.page.items), 4)
        self.canvas.delete()
        self.assertEqual({i.id for i in self.canvas.page.items}, {a.id, b.id})

    def test_edit_text_and_pages(self):
        a, _b = self.two_nodes()
        popover, buffer = self.canvas.edit_text(a)
        buffer.set_text("재고가\n있나?")
        popover.popdown()
        self.assertTrue(pump(3, lambda: a.text == "재고가\n있나?"))
        self.window.do_add_page()
        self.assertEqual((len(self.canvas.diagram.pages), self.canvas.index), (2, 1))
        self.window.do_delete_page()
        self.assertEqual(len(self.canvas.diagram.pages), 1)


if __name__ == "__main__":
    unittest.main()
