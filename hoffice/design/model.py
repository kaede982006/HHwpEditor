"""도면의 자료 구조. 화면과 파일 형식에서 독립적이다. 단위는 96dpi 픽셀이다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import copy
import itertools
import uuid
from dataclasses import dataclass, field

MM = 96 / 25.4  # 1mm의 픽셀 수
A4 = (1123, 794)


@dataclass
class Style:
    fill: str | None = "#ffffff"
    stroke: str | None = "#333333"
    width: float = 1.5
    dash: bool = False
    opacity: float = 1.0
    font: str = "Noto Sans CJK KR"
    font_size: float = 13
    font_color: str = "#1a1a1a"
    bold: bool = False
    italic: bool = False
    align: str = "center"
    valign: str = "middle"


@dataclass
class Node:
    id: str
    shape: str
    x: float
    y: float
    w: float
    h: float
    text: str = ""
    style: Style = field(default_factory=Style)
    rotation: float = 0
    group: str | None = None
    image: str | None = None  # data: URI
    extra: dict = field(default_factory=dict)  # HOffice가 모르는 draw.io 속성을 보존

    @property
    def rect(self):
        return self.x, self.y, self.w, self.h

    @property
    def center(self):
        return self.x + self.w / 2, self.y + self.h / 2


@dataclass
class End:
    """연결선의 한쪽 끝: 도형에 붙어 있거나(node) 허공의 점(x, y)이다."""
    node: str | None = None
    port: tuple | None = None  # 도형 안의 상대 위치 (0~1). None이면 자동
    x: float = 0
    y: float = 0


@dataclass
class Edge:
    id: str
    start: End
    end: End
    points: list = field(default_factory=list)
    text: str = ""
    style: Style = field(default_factory=lambda: Style(fill=None))
    routing: str = "orthogonal"  # orthogonal, straight, curved
    start_arrow: str = "none"
    end_arrow: str = "classic"
    dimension: bool = False  # 치수선: 길이를 자동으로 적는다
    group: str | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class Page:
    name: str = "페이지 1"
    width: float = A4[0]
    height: float = A4[1]
    items: list = field(default_factory=list)  # 뒤에 있을수록 위에 그린다
    scale: float = 1.0  # 도면 축척: 도면 1mm가 나타내는 실제 mm

    def find(self, item_id):
        return next((item for item in self.items if item.id == item_id), None)

    def nodes(self):
        return [item for item in self.items if isinstance(item, Node)]

    def edges(self):
        return [item for item in self.items if isinstance(item, Edge)]

    def fresh_id(self):
        used = {item.id for item in self.items}
        return next(i for i in (f"h{n}" for n in itertools.count(len(used) + 2)) if i not in used)


@dataclass
class Diagram:
    pages: list = field(default_factory=lambda: [Page()])


class History:
    """바꾸기 직전 상태를 통째로 보관하는 실행 취소."""
    LIMIT = 100

    def __init__(self, diagram):
        self.diagram = diagram
        self._undo, self._redo = [], []

    def checkpoint(self):
        self._undo.append(copy.deepcopy(self.diagram.pages))
        del self._undo[:-self.LIMIT]
        self._redo.clear()

    def discard(self):
        """checkpoint 뒤에 실제로는 아무것도 바뀌지 않았을 때."""
        if self._undo:
            self._undo.pop()

    def _swap(self, source, target):
        if not source:
            return False
        target.append(self.diagram.pages)
        self.diagram.pages = source.pop()
        return True

    def undo(self):
        return self._swap(self._undo, self._redo)

    def redo(self):
        return self._swap(self._redo, self._undo)


def new_group():
    """다른 도면에서 붙여넣은 묶음과도 겹치지 않는 이름."""
    return f"g-{uuid.uuid4().hex[:12]}"


def with_groups(page, ids):
    """고른 항목과 같은 묶음에 든 항목까지 포함한 id 집합."""
    groups = {i.group for i in page.items if i.id in ids and i.group}
    return set(ids) | {i.id for i in page.items if i.group in groups and i.group}


def remove(page, ids):
    """항목을 지운다. 지워진 도형에 붙어 있던 선도 함께 지운다."""
    ids = set(ids)
    page.items = [i for i in page.items if i.id not in ids and not (
        isinstance(i, Edge) and (i.start.node in ids or i.end.node in ids))]


def duplicate(page, items, offset=(0, 0)):
    """items의 사본을 page에 넣고 새 항목 목록을 준다."""
    names, groups, copies = {}, {}, copy.deepcopy(items)
    for item in copies:
        old = item.id
        item.id = page.fresh_id()
        names[old] = item.id
        if item.group:
            item.group = groups.setdefault(item.group, new_group())
        page.items.append(item)
    for item in copies:
        if isinstance(item, Node):
            item.x += offset[0]
            item.y += offset[1]
            continue
        item.points = [(x + offset[0], y + offset[1]) for x, y in item.points]
        for end in (item.start, item.end):
            end.node = names.get(end.node)
            end.x += offset[0]
            end.y += offset[1]
    return copies


def reorder(page, ids, to_front):
    chosen = [i for i in page.items if i.id in ids]
    others = [i for i in page.items if i.id not in ids]
    page.items = others + chosen if to_front else chosen + others


def align(nodes, mode):
    """left, hcenter, right, top, vcenter, bottom 맞춤과 hspace, vspace 균등 배치."""
    if len(nodes) < 2:
        return
    left, top = min(n.x for n in nodes), min(n.y for n in nodes)
    right, bottom = max(n.x + n.w for n in nodes), max(n.y + n.h for n in nodes)
    if mode in ("hspace", "vspace"):
        _distribute(nodes, *(("x", "w", left, right) if mode == "hspace" else ("y", "h", top, bottom)))
        return
    for n in nodes:
        if mode == "left":
            n.x = left
        elif mode == "right":
            n.x = right - n.w
        elif mode == "hcenter":
            n.x = (left + right - n.w) / 2
        elif mode == "top":
            n.y = top
        elif mode == "bottom":
            n.y = bottom - n.h
        elif mode == "vcenter":
            n.y = (top + bottom - n.h) / 2


def _distribute(nodes, axis, size, first, last):
    nodes = sorted(nodes, key=lambda n: getattr(n, axis))
    gap = (last - first - sum(getattr(n, size) for n in nodes)) / (len(nodes) - 1)
    position = first
    for n in nodes:
        setattr(n, axis, position)
        position += getattr(n, size) + gap
