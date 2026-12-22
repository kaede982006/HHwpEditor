"""도형 목록과 그리는 방법.

도형 함수는 (cr, w, h)로 0~w, 0~h 안에 경로를 그린다. 채울 바깥선은 fill()로,
안쪽 장식선은 line()으로 표시한다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
import math
from dataclasses import dataclass
from typing import Callable

_K = 0.5523  # 원을 베지어로 근사하는 상수


@dataclass(frozen=True)
class Shape:
    key: str
    label: str
    category: str
    outline: Callable
    size: tuple = (120, 60)
    detail: Callable | None = None
    drawio: str = ""  # draw.io 스타일 문자열
    ellipse: bool = False  # 연결선이 타원 둘레에서 끊기게 한다
    diamond: bool = False
    fill: str | None = "#ffffff"
    text: str = ""
    valign: str = "middle"


_HEADER = 30  # 클래스·엔터티의 이름 칸 높이


def _poly(*points):
    def draw(cr, w, h):
        for index, (x, y) in enumerate(points):
            (cr.line_to if index else cr.move_to)(x * w, y * h)
        cr.close_path()
    return draw


def _lines(*segments):
    def draw(cr, w, h):
        for segment in segments:
            for index, (x, y) in enumerate(segment):
                (cr.line_to if index else cr.move_to)(x * w, y * h)
    return draw


def _compartments(count):
    """이름 칸은 도형을 키우거나 줄여도 글자 한 줄 높이를 지키고, 나머지를 고르게 나눈다."""
    def draw(cr, w, h):
        top = min(_HEADER, h / 2)
        for index in range(count):
            y = top + (h - top) * index / count
            cr.move_to(0, y)
            cr.line_to(w, y)
    return draw


def _ellipse(cr, w, h, x0=0.0, y0=0.0):
    rx, ry = w / 2, h / 2
    cx, cy = x0 + rx, y0 + ry
    cr.move_to(cx + rx, cy)
    for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        nx, ny = -b, a
        cr.curve_to(cx + rx * (a + _K * nx), cy + ry * (b + _K * ny),
                    cx + rx * (nx + _K * a), cy + ry * (ny + _K * b), cx + rx * nx, cy + ry * ny)
    cr.close_path()


def rounded(cr, w, h, radius=None):
    r = min(w, h) * 0.15 if radius is None else min(radius, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(w - r, r, r, -math.pi / 2, 0)
    cr.arc(w - r, h - r, r, 0, math.pi / 2)
    cr.arc(r, h - r, r, math.pi / 2, math.pi)
    cr.arc(r, r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def _pill(cr, w, h):
    rounded(cr, w, h, min(w, h) / 2)


def _cap(w, h):
    return min(h * 0.18, w * 0.25)


def _cylinder(cr, w, h):
    c = _cap(w, h)
    cr.move_to(0, c)
    cr.curve_to(0, -c * 0.33, w, -c * 0.33, w, c)
    cr.line_to(w, h - c)
    cr.curve_to(w, h + c * 0.33, 0, h + c * 0.33, 0, h - c)
    cr.close_path()


def _cylinder_rim(cr, w, h):
    c = _cap(w, h)
    cr.move_to(0, c)
    cr.curve_to(0, c * 2.33, w, c * 2.33, w, c)


def _document(cr, w, h):
    cr.move_to(0, 0)
    cr.line_to(w, 0)
    cr.line_to(w, h * 0.85)
    cr.curve_to(w * 0.75, h * 0.65, w * 0.3, h * 1.15, 0, h * 0.88)
    cr.close_path()


def _cloud(cr, w, h):
    points = ((.25, .25), (.05, .25, 0, .5, .16, .55), (0, .66, .18, .9, .31, .8),
              (.4, 1, .7, 1, .8, .8), (1, .8, 1, .6, .875, .5), (1, .3, .8, .1, .625, .2),
              (.5, .05, .3, .05, .25, .25))
    cr.move_to(points[0][0] * w, points[0][1] * h)
    for p in points[1:]:
        cr.curve_to(*(v * (h if i % 2 else w) for i, v in enumerate(p)))
    cr.close_path()


def _actor(cr, w, h):
    r = min(w / 4, h / 8)
    cr.new_sub_path()
    cr.arc(w / 2, r, r, 0, 2 * math.pi)
    cr.close_path()


def _actor_body(cr, w, h):
    top = 2 * min(w / 4, h / 8)
    _lines(((.5, top / h), (.5, .67)), ((0, .36), (1, .36)), ((0, 1), (.5, .67), (1, 1)))(cr, w, h)


def _note_fold(cr, w, h):
    f = min(w, h) * 0.25
    cr.move_to(w - f, 0)
    cr.line_to(w - f, f)
    cr.line_to(w, f)


def _note(cr, w, h):
    f = min(w, h) * 0.25
    cr.move_to(0, 0)
    for x, y in ((w - f, 0), (w, f), (w, h), (0, h)):
        cr.line_to(x, y)
    cr.close_path()


def _empty(_cr, _w, _h):
    pass


def _rect(cr, w, h):
    cr.rectangle(0, 0, w, h)


def _circle_sign(*detail):
    """원 안에 장식을 넣는 전기 기호."""
    return lambda cr, w, h: _lines(*detail)(cr, w, h)


def _door_arc(cr, w, h):
    cr.move_to(0, h)
    cr.line_to(0, 0)
    cr.curve_to(w * _K, 0, w, h * (1 - _K), w, h)
    cr.move_to(0, h)
    cr.line_to(w, h)


def _coil(cr, w, h):
    cr.move_to(0, h / 2)
    cr.line_to(w * .15, h / 2)
    step = w * .7 / 4
    for i in range(4):
        x = w * .15 + step * i
        cr.curve_to(x, -h * .15, x + step, -h * .15, x + step, h / 2)
    cr.line_to(w, h / 2)


def _toilet(cr, w, h):
    cr.rectangle(0, 0, w, h * .28)
    _ellipse(cr, w * .84, h * .7, w * .08, h * .3)


def _stairs(cr, w, h):
    for i in range(1, 8):
        cr.move_to(w * i / 8, 0)
        cr.line_to(w * i / 8, h)
    cr.move_to(w * .06, h / 2)
    cr.line_to(w * .92, h / 2)
    cr.move_to(w * .84, h * .38)
    cr.line_to(w * .92, h / 2)
    cr.line_to(w * .84, h * .62)


_G, _F, _U, _N, _E, _P = "일반", "순서도", "UML·ER", "네트워크", "전기", "건축 도면"

_ALL = (
    Shape("rect", "사각형", _G, _rect, drawio="rounded=0"),
    Shape("rounded", "둥근 사각형", _G, rounded, drawio="rounded=1"),
    Shape("ellipse", "타원", _G, _ellipse, drawio="ellipse", ellipse=True),
    Shape("circle", "원", _G, _ellipse, (80, 80), drawio="ellipse;aspect=fixed", ellipse=True),
    Shape("text", "글자", _G, _empty, (100, 30), drawio="text", fill=None, text="글자"),
    Shape("triangle", "삼각형", _G, _poly((0, 0), (1, .5), (0, 1)), (70, 80), drawio="triangle"),
    Shape("diamond", "마름모", _G, _poly((.5, 0), (1, .5), (.5, 1), (0, .5)), (90, 90), drawio="rhombus", diamond=True),
    Shape("hexagon", "육각형", _G, _poly((.2, 0), (.8, 0), (1, .5), (.8, 1), (.2, 1), (0, .5)), drawio="shape=hexagon"),
    Shape("parallelogram", "평행사변형", _G, _poly((.2, 0), (1, 0), (.8, 1), (0, 1)), drawio="shape=parallelogram"),
    Shape("trapezoid", "사다리꼴", _G, _poly((.2, 0), (.8, 0), (1, 1), (0, 1)), drawio="shape=trapezoid"),
    Shape("cylinder", "원통", _G, _cylinder, (70, 90), _cylinder_rim, "shape=cylinder3"),
    Shape("cloud", "구름", _G, _cloud, (130, 80), drawio="ellipse;shape=cloud"),
    Shape("arrow", "블록 화살표", _G, _poly((0, .3), (.65, .3), (.65, 0), (1, .5), (.65, 1), (.65, .7), (0, .7)), (110, 60), drawio="shape=singleArrow"),
    Shape("note", "메모", _G, _note, (100, 80), _note_fold, "shape=note", fill="#fff2cc"),

    Shape("terminator", "시작/끝", _F, _pill, (120, 46), drawio="shape=mxgraph.flowchart.terminator", text="시작"),
    Shape("process", "처리", _F, _rect, drawio="shape=mxgraph.flowchart.process", text="처리"),
    Shape("decision", "판단", _F, _poly((.5, 0), (1, .5), (.5, 1), (0, .5)), (120, 80), drawio="shape=mxgraph.flowchart.decision", diamond=True, text="조건?"),
    Shape("data", "입출력", _F, _poly((.18, 0), (1, 0), (.82, 1), (0, 1)), drawio="shape=mxgraph.flowchart.data", text="입출력"),
    Shape("document", "문서", _F, _document, (120, 74), drawio="shape=document", text="문서"),
    Shape("subprocess", "하위 처리", _F, _rect, detail=_lines(((.1, 0), (.1, 1)), ((.9, 0), (.9, 1))), drawio="shape=process", text="하위 처리"),
    Shape("manual", "수동 입력", _F, _poly((0, .3), (1, 0), (1, 1), (0, 1)), drawio="shape=manualInput", text="수동 입력"),
    Shape("connector", "연결점", _F, _ellipse, (40, 40), drawio="shape=mxgraph.flowchart.on-page_reference", ellipse=True),

    Shape("class", "클래스", _U, _rect, (150, 100), _compartments(2), "shape=hoffice.class", text="클래스", valign="top"),
    Shape("actor", "행위자", _U, _actor, (36, 72), _actor_body, "shape=umlActor"),
    Shape("usecase", "유스케이스", _U, _ellipse, (140, 60), drawio="ellipse;hofficeShape=usecase", ellipse=True, text="유스케이스"),
    Shape("package", "패키지", _U, _poly((0, 0), (.4, 0), (.4, .18), (1, .18), (1, 1), (0, 1)), (140, 90), _lines(((0, .18), (.4, .18))), "shape=folder"),
    Shape("component", "컴포넌트", _U, _rect, (140, 70), lambda cr, w, h: (cr.rectangle(-8, h * .2, 16, h * .18), cr.rectangle(-8, h * .6, 16, h * .18)), "shape=component", text="컴포넌트"),
    Shape("entity", "엔터티", _U, _rect, (130, 90), _compartments(1), "shape=hoffice.entity", text="엔터티", valign="top"),
    Shape("relation", "관계", _U, _poly((.5, 0), (1, .5), (.5, 1), (0, .5)), (110, 60), drawio="rhombus;hofficeShape=relation", diamond=True, text="관계"),

    Shape("server", "서버", _N, _rect, (70, 90), _lines(((0, .25), (1, .25)), ((0, .5), (1, .5)), ((.12, .125), (.45, .125)), ((.12, .375), (.45, .375)), ((.8, .125), (.88, .125)), ((.8, .375), (.88, .375))), "shape=hoffice.server"),
    Shape("database", "데이터베이스", _N, _cylinder, (70, 90), _cylinder_rim, "shape=datastore"),
    Shape("computer", "컴퓨터", _N, _poly((0, 0), (1, 0), (1, .75), (0, .75)), (90, 80), _lines(((.5, .75), (.5, .95)), ((.25, .97), (.75, .97))), "shape=hoffice.computer"),
    Shape("router", "라우터", _N, _ellipse, (80, 80), _lines(((.5, .15), (.5, .42)), ((.42, .25), (.5, .15), (.58, .25)), ((.5, .85), (.5, .58)), ((.42, .75), (.5, .85), (.58, .75)), ((.15, .5), (.42, .5)), ((.32, .42), (.42, .5), (.32, .58)), ((.85, .5), (.58, .5)), ((.68, .42), (.58, .5), (.68, .58))), "shape=hoffice.router", ellipse=True),
    Shape("firewall", "방화벽", _N, _rect, (90, 70), _lines(((0, .33), (1, .33)), ((0, .66), (1, .66)), ((.33, 0), (.33, .33)), ((.66, 0), (.66, .33)), ((.5, .33), (.5, .66)), ((.17, .33), (.17, .66)), ((.83, .33), (.83, .66)), ((.33, .66), (.33, 1)), ((.66, .66), (.66, 1))), "shape=hoffice.firewall", fill="#f8cecc"),

    Shape("resistor", "저항", _E, _empty, (100, 30), _lines(((0, .5), (.2, .5), (.25, 0), (.35, 1), (.45, 0), (.55, 1), (.65, 0), (.75, 1), (.8, .5), (1, .5))), "shape=hoffice.resistor", fill=None),
    Shape("capacitor", "콘덴서", _E, _empty, (80, 40), _lines(((0, .5), (.44, .5)), ((.44, 0), (.44, 1)), ((.56, 0), (.56, 1)), ((.56, .5), (1, .5))), "shape=hoffice.capacitor", fill=None),
    Shape("inductor", "코일", _E, _empty, (100, 30), _coil, "shape=hoffice.inductor", fill=None),
    Shape("battery", "전지", _E, _empty, (80, 40), _lines(((0, .5), (.44, .5)), ((.44, 0), (.44, 1)), ((.56, .25), (.56, .75)), ((.56, .5), (1, .5))), "shape=hoffice.battery", fill=None),
    Shape("ground", "접지", _E, _empty, (40, 40), _lines(((.5, 0), (.5, .45)), ((0, .45), (1, .45)), ((.2, .68), (.8, .68)), ((.38, .9), (.62, .9))), "shape=hoffice.ground", fill=None),
    Shape("diode", "다이오드", _E, _poly((.3, .1), (.68, .5), (.3, .9)), (80, 40), _lines(((0, .5), (.3, .5)), ((.68, .1), (.68, .9)), ((.68, .5), (1, .5))), "shape=hoffice.diode"),
    Shape("switch", "스위치", _E, _empty, (80, 40), _lines(((0, .7), (.28, .7), (.72, .15)), ((.72, .7), (1, .7))), "shape=hoffice.switch", fill=None),
    Shape("lamp", "전등", _E, _ellipse, (44, 44), _circle_sign(((.15, .15), (.85, .85)), ((.85, .15), (.15, .85))), "shape=hoffice.lamp", ellipse=True),

    Shape("wall", "벽", _P, _rect, (200, 12), drawio="shape=hoffice.wall", fill="#595959"),
    Shape("room", "방", _P, _rect, (220, 160), lambda cr, w, h: cr.rectangle(8, 8, max(0, w - 16), max(0, h - 16)), "shape=hoffice.room", text="방"),
    Shape("door", "문", _P, _empty, (60, 60), _door_arc, "shape=hoffice.door", fill=None),
    Shape("window", "창문", _P, _rect, (100, 12), _lines(((0, .5), (1, .5))), "shape=hoffice.window"),
    Shape("stairs", "계단", _P, _rect, (140, 60), _stairs, "shape=hoffice.stairs"),
    Shape("column", "기둥", _P, _rect, (24, 24), _lines(((0, 0), (1, 1)), ((1, 0), (0, 1))), "shape=hoffice.column", fill="#d9d9d9"),
    Shape("table", "탁자", _P, rounded, (110, 60), drawio="shape=hoffice.table"),
    Shape("bed", "침대", _P, _rect, (90, 120), lambda cr, w, h: (cr.rectangle(w * .1, h * .06, w * .8, h * .18), cr.move_to(0, h * .34), cr.line_to(w, h * .34)), "shape=hoffice.bed"),
    Shape("toilet", "변기", _P, _toilet, (36, 54), drawio="shape=hoffice.toilet"),
    Shape("sink", "세면대", _P, _rect, (56, 44), lambda cr, w, h: _ellipse(cr, w * .7, h * .6, w * .15, h * .28), "shape=hoffice.sink"),
    Shape("image", "그림", "", _empty, (160, 120), drawio="shape=image", fill=None),
)

SHAPES = {shape.key: shape for shape in _ALL}
CATEGORIES = (_G, _F, _U, _N, _E, _P)


def get(key):
    return SHAPES.get(key, SHAPES["rect"])
