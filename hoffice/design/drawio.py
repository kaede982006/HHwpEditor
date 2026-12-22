"""draw.io(mxGraph) 파일 읽기와 쓰기.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import base64
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
import zlib

from . import shapes
from .model import Diagram, Edge, End, Node, Page, Style

_MAX_INFLATED = 256 * 1024 * 1024  # 압축 폭탄 방지
_BOLD, _ITALIC = 1, 2
_EDGE_KEYS = {"edgeStyle", "curved", "startArrow", "endArrow", "startFill", "endFill",
              "exitX", "exitY", "entryX", "entryY", "hofficeDimension"}
_STYLE_KEYS = {"fillColor", "strokeColor", "strokeWidth", "dashed", "opacity", "fontFamily", "fontSize",
               "fontColor", "fontStyle", "align", "verticalAlign", "rotation", "shape", "rounded",
               "whiteSpace", "html", "image", "hofficeShape"}
# draw.io 도형 이름 가운데 HOffice 도형과 이름이 다른 것
_ALIASES = {"cylinder": "cylinder", "umlActor": "actor", "mxgraph.flowchart.document": "document",
            "mxgraph.flowchart.start_1": "connector", "mxgraph.flowchart.start_2": "connector",
            "mxgraph.flowchart.database": "database", "mxgraph.flowchart.predefined_process": "subprocess",
            "swimlane": "entity"}


class DrawioError(ValueError):
    """draw.io 파일이 아니거나 손상되었을 때."""


# 읽기 -----------------------------------------------------------------
def load(path):
    with open(path, "rb") as file:
        return parse(file.read())


def parse(data):
    if b"<!DOCTYPE" in data[:4096] or b"<!ENTITY" in data:
        raise DrawioError("안전하지 않은 XML 선언이 들어 있습니다.")
    try:
        root = ET.fromstring(data)
        if root.tag == "mxGraphModel":
            return Diagram([_page(root, "페이지 1")])
        if root.tag != "mxfile":
            raise DrawioError("draw.io 도면 파일이 아닙니다.")
        pages = [_page(_model(node), node.get("name") or f"페이지 {i}")
                 for i, node in enumerate(root.findall("diagram"), 1)]
    except (ET.ParseError, zlib.error, UnicodeDecodeError, base64.binascii.Error) as error:
        raise DrawioError(f"도면 파일이 손상되었습니다: {error}") from error
    return Diagram(pages or [Page()])


def _model(diagram):
    model = diagram.find("mxGraphModel")
    if model is not None:
        return model
    text = (diagram.text or "").strip()
    if not text:
        return ET.Element("mxGraphModel")
    inflater = zlib.decompressobj(-15)
    raw = inflater.decompress(base64.b64decode(text), _MAX_INFLATED)
    if inflater.unconsumed_tail:
        raise DrawioError("도면이 너무 큽니다.")
    return ET.fromstring(urllib.parse.unquote(raw.decode()))


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_style(text):
    result = {}
    for part in (text or "").split(";"):
        key, eq, value = part.partition("=")
        if key.strip():
            result[key.strip()] = value if eq else True
    return result


def _plain(value):
    """draw.io의 HTML 글자를 줄바꿈만 살린 일반 글자로 바꾼다."""
    if not value or not re.search(r"<[a-zA-Z/]|&[a-z#]", value):
        return value or ""
    value = re.sub(r"<br\s*/?>|</(div|p|li|tr|h\d)>\s*(?=.)", "\n", value, flags=re.I | re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip("\n")


def _page(model, name):
    page = Page(name=name, width=_number(model.get("pageWidth"), 1123),
                height=_number(model.get("pageHeight"), 794),
                scale=_number(model.get("hofficeScale"), 1.0))
    cells = {}
    for element in model.iter():
        if element.tag == "mxCell" and element.get("id"):
            cells[element.get("id")] = (element, element.get("value"), element.get("id"))
        elif element.tag in ("object", "UserObject") and element.find("mxCell") is not None:
            cells[element.get("id")] = (element.find("mxCell"), element.get("label"), element.get("id"))
    for cell, value, cell_id in list(cells.values()):
        if cell.get("vertex") == "1":
            page.items.append(_node(cell, value, cell_id, cells))
        elif cell.get("edge") == "1":
            page.items.append(_edge(cell, value, cell_id, cells))
    _attach_labels(page, cells)
    return page


def _origin(cell, cells):
    """부모 도형의 절대 위치. draw.io 좌표는 부모 기준이다."""
    x = y = 0.0
    seen, parent = set(), cell.get("parent")
    while parent in cells and parent not in seen:
        seen.add(parent)
        element = cells[parent][0]
        geometry = element.find("mxGeometry")
        if element.get("vertex") == "1" and geometry is not None:
            x += _number(geometry.get("x"))
            y += _number(geometry.get("y"))
        parent = element.get("parent")
    return x, y


def _group(cell, cells):
    parent = cell.get("parent")
    if parent in cells and cells[parent][0].get("vertex") == "1":
        return f"g{parent}"
    return cell.get("hofficeGroup")


def _color(value, default):
    if value in (None, "default", True):
        return default
    return None if value == "none" else value


def _style(raw, shape_fill="#ffffff"):
    font_style = int(_number(raw.get("fontStyle")))
    default = Style()
    return Style(
        fill=_color(raw.get("fillColor"), shape_fill), stroke=_color(raw.get("strokeColor"), "#000000"),
        width=_number(raw.get("strokeWidth"), 1), dash=raw.get("dashed") == "1",
        opacity=_number(raw.get("opacity"), 100) / 100,
        font=raw.get("fontFamily") if isinstance(raw.get("fontFamily"), str) else default.font,
        font_size=_number(raw.get("fontSize"), 12), font_color=_color(raw.get("fontColor"), "#000000") or "#000000",
        bold=bool(font_style & _BOLD), italic=bool(font_style & _ITALIC),
        align=raw.get("align", "center"), valign=raw.get("verticalAlign", "middle"))


def _shape_key(raw):
    if raw.get("hofficeShape") in shapes.SHAPES:
        return raw["hofficeShape"]
    name = raw.get("shape")
    if isinstance(name, str):
        if name in _ALIASES:
            return _ALIASES[name]
        for shape in shapes.SHAPES.values():
            if _parse_style(shape.drawio).get("shape") == name:
                return shape.key
    for flag, key in (("ellipse", "ellipse"), ("rhombus", "diamond"), ("triangle", "triangle"),
                      ("text", "text"), ("swimlane", "entity"), ("image", "image"), ("group", "text")):
        if flag in raw:
            return key
    return "rounded" if raw.get("rounded") == "1" else "rect"


def _node(cell, value, cell_id, cells):
    raw = _parse_style(cell.get("style"))
    key = _shape_key(raw)
    geometry = cell.find("mxGeometry")
    geometry = geometry if geometry is not None else ET.Element("mxGeometry")
    x, y = _origin(cell, cells)
    style = _style(raw, shapes.get(key).fill)
    if key == "text":
        style.fill = _color(raw.get("fillColor"), None)
        style.stroke = _color(raw.get("strokeColor"), None)
    image = raw.get("image")
    if isinstance(image, str) and image.startswith("data:image/") and "base64" not in image:
        image = image.replace(",", ";base64,", 1)  # draw.io는 ';'를 못 써 base64 표시를 뺀다
    return Node(id=cell_id, shape=key, x=x + _number(geometry.get("x")), y=y + _number(geometry.get("y")),
                w=_number(geometry.get("width"), 1) or 1, h=_number(geometry.get("height"), 1) or 1,
                text=_plain(value), style=style, rotation=_number(raw.get("rotation")),
                group=_group(cell, cells),
                image=image if isinstance(image, str) and image.startswith("data:image/") else None,
                extra={k: v for k, v in raw.items() if k not in _STYLE_KEYS and not _is_shape_flag(k)})


def _is_shape_flag(key):
    return key in ("ellipse", "rhombus", "triangle", "text", "aspect")


def _point(element, offset):
    return _number(element.get("x")) + offset[0], _number(element.get("y")) + offset[1]


def _end(cell, geometry, side, raw, offset, cells):
    prefix = "exit" if side == "source" else "entry"
    node = cell.get(side) if cell.get(side) in cells else None
    port = None
    if f"{prefix}X" in raw:
        port = (_number(raw[f"{prefix}X"]), _number(raw.get(f"{prefix}Y")))
    point = geometry.find(f"mxPoint[@as='{side}Point']")
    x, y = _point(point, offset) if point is not None else (0, 0)
    return End(node, port, x, y)


def _arrow_name(raw, side, default):
    name = raw.get(f"{side}Arrow", default)
    empty = raw.get(f"{side}Fill") == "0" and name in ("block", "diamond")
    if name in ("none", "classic", "block", "open", "diamond", "oval"):
        return name + ("Empty" if empty else "")
    return {"diamondThin": "diamondEmpty" if raw.get(f"{side}Fill") == "0" else "diamond",
            "classicThin": "classic", "blockThin": "block", "openThin": "open"}.get(name, default)


def _edge(cell, value, cell_id, cells):
    raw = _parse_style(cell.get("style"))
    geometry = cell.find("mxGeometry")
    geometry = geometry if geometry is not None else ET.Element("mxGeometry")
    offset = _origin(cell, cells)
    array = geometry.find("Array[@as='points']")
    points = [_point(p, offset) for p in array.findall("mxPoint")] if array is not None else []
    if raw.get("curved") == "1":
        routing = "curved"
    else:
        routing = "orthogonal" if isinstance(raw.get("edgeStyle"), str) and raw["edgeStyle"] != "none" else "straight"
    style = _style(raw)
    style.fill = None
    return Edge(id=cell_id, start=_end(cell, geometry, "source", raw, offset, cells),
                end=_end(cell, geometry, "target", raw, offset, cells), points=points,
                text=_plain(value), style=style, routing=routing,
                start_arrow=_arrow_name(raw, "start", "none"), end_arrow=_arrow_name(raw, "end", "classic"),
                dimension=raw.get("hofficeDimension") == "1", group=_group(cell, cells),
                extra={k: v for k, v in raw.items() if k not in _STYLE_KEYS | _EDGE_KEYS})


def _attach_labels(page, cells):
    """draw.io는 선 위의 글자를 선의 자식 도형으로 둔다. 선의 글자로 합친다."""
    for node in page.nodes():
        parent = page.find(cells[node.id][0].get("parent"))
        if isinstance(parent, Edge):
            parent.text = "\n".join(filter(None, (parent.text, node.text)))
            page.items.remove(node)


# 쓰기 -----------------------------------------------------------------
def save(diagram, path):
    with open(path, "wb") as file:
        file.write(serialize(diagram))


def serialize(diagram):
    root = ET.Element("mxfile", host="HOffice", agent="HOffice Design")
    for index, page in enumerate(diagram.pages, 1):
        holder = ET.SubElement(root, "diagram", id=f"page{index}", name=page.name)
        model = ET.SubElement(holder, "mxGraphModel", grid="1", gridSize="10", page="1", pageScale="1",
                              pageWidth=_text(page.width), pageHeight=_text(page.height),
                              hofficeScale=_text(page.scale))
        cells = ET.SubElement(model, "root")
        ET.SubElement(cells, "mxCell", id="0")
        ET.SubElement(cells, "mxCell", id="1", parent="0")
        for item in page.items:
            (_write_edge if isinstance(item, Edge) else _write_node)(cells, item)
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _text(value):
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _html(text):
    """html=1 스타일이므로 꺾쇠를 글자로 남기고 줄바꿈을 <br>로 적는다."""
    return html.escape(text, quote=False).replace("\n", "<br>")


def _common(style):
    font_style = (_BOLD if style.bold else 0) | (_ITALIC if style.italic else 0)
    return {"strokeColor": style.stroke or "none", "strokeWidth": _text(style.width),
            "dashed": "1" if style.dash else "0", "opacity": _text(style.opacity * 100),
            "fontFamily": style.font, "fontSize": _text(style.font_size), "fontColor": style.font_color,
            "fontStyle": str(font_style), "align": style.align, "verticalAlign": style.valign, "html": "1"}


def _join(prefix, values):
    parts = [prefix] if prefix else []
    parts += [k if v is True else f"{k}={v}" for k, v in values.items()]
    return ";".join(parts) + ";"


def _write_node(cells, node):
    shape = shapes.get(node.shape)
    values = {**_common(node.style), "fillColor": node.style.fill or "none", "whiteSpace": "wrap",
              "hofficeShape": node.shape, **node.extra}
    if node.rotation:
        values["rotation"] = _text(node.rotation)
    if node.image:
        values["image"] = node.image.replace(";base64,", ",", 1)
    cell = ET.SubElement(cells, "mxCell", id=node.id, value=_html(node.text),
                         style=_join(shape.drawio, values), vertex="1", parent="1")
    if node.group:
        cell.set("hofficeGroup", node.group)
    ET.SubElement(cell, "mxGeometry", {"x": _text(node.x), "y": _text(node.y), "width": _text(node.w),
                                       "height": _text(node.h), "as": "geometry"})


def _write_edge(cells, edge):
    values = {**_common(edge.style), **edge.extra}
    if edge.routing == "orthogonal":
        values["edgeStyle"] = "orthogonalEdgeStyle"
    elif edge.routing == "curved":
        values["curved"] = "1"
    for side, arrow in (("start", edge.start_arrow), ("end", edge.end_arrow)):
        values[f"{side}Arrow"] = arrow.removesuffix("Empty")
        if arrow.endswith("Empty"):
            values[f"{side}Fill"] = "0"
    if edge.dimension:
        values["hofficeDimension"] = "1"
    cell = ET.SubElement(cells, "mxCell", id=edge.id, value=_html(edge.text), edge="1", parent="1")
    geometry = ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
    for side, prefix, end in (("source", "exit", edge.start), ("target", "entry", edge.end)):
        if end.node:
            cell.set(side, end.node)
            if end.port:
                values[f"{prefix}X"], values[f"{prefix}Y"] = (_text(v) for v in end.port)
        else:
            ET.SubElement(geometry, "mxPoint", {"x": _text(end.x), "y": _text(end.y), "as": f"{side}Point"})
    if edge.points:
        array = ET.SubElement(geometry, "Array", {"as": "points"})
        for x, y in edge.points:
            ET.SubElement(array, "mxPoint", x=_text(x), y=_text(y))
    if edge.group:
        cell.set("hofficeGroup", edge.group)
    cell.set("style", _join("", values))
