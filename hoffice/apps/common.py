"""여러 앱의 리본에 똑같이 들어가는 단추 묶음.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from ..ui.ribbon import B, G, W, typed

CLIPBOARD = G("클립보드", big=(B("app:paste", "붙여넣기", "paste", big=True),), rows=(
    (B("app:cut", "잘라내기", "cut", text=True),),
    (B("app:copy", "복사", "copy", text=True),),
    (B("FormatPaintbrush", "서식 복사", text=True),)))


def font_group(highlight, argument):
    return G("글꼴", rows=(
        (W("font", "CharFontName", "글꼴"), W("size", "FontHeight", "글자 크기"),
         B("Grow", "글자 크게"), B("Shrink", "글자 작게")),
        (B("Bold", "굵게 (Ctrl+B)", toggle=True), B("Italic", "기울임 (Ctrl+I)", toggle=True),
         B("Underline", "밑줄 (Ctrl+U)", toggle=True), B("Strikeout", "취소선", toggle=True),
         B("SuperScript", "위 첨자", toggle=True), B("SubScript", "아래 첨자", toggle=True),
         W("color", "Color", "글자색", "Color", "color"),
         W("color", highlight, "강조·배경색", argument, "backcolor"),
         B("ResetAttributes", "서식 지우기"))))


PARAGRAPH = G("단락", rows=(
    (B("DefaultBullet", "글머리 기호", toggle=True), B("DefaultNumbering", "번호 매기기", toggle=True),
     B("DecrementIndent", "내어쓰기"), B("IncrementIndent", "들여쓰기")),
    (B("LeftPara", "왼쪽 맞춤", toggle=True), B("CenterPara", "가운데 맞춤", toggle=True),
     B("RightPara", "오른쪽 맞춤", toggle=True), B("JustifyPara", "양쪽 맞춤", toggle=True),
     B("app:spacing", "줄 간격", "linespacing", menu=(
         B("SpacePara1", "1줄"), B("SpacePara15", "1.5줄"), B("SpacePara2", "2줄"))),
     B("ParagraphDialog", "단락 설정"))))

FIND = G("찾기", big=(B("app:find", "찾기·\n바꾸기", "searchdialog", big=True),))

VIEW_ZOOM = G("확대/축소", big=(
    B("app:zoom_reset", "100%", "zoom100percent", big=True),
    B("app:fit_width", "폭 맞춤", "zoompagewidth", big=True),
    B("app:fit_page", "쪽 맞춤", "zoompage", big=True)))

FILE_OUT = G("파일", big=(
    B("app:save_as", "다른 이름\n저장", "saveas", big=True),
    B("app:export", "내보내기", "exporttopdf", big=True),
    B("app:print", "인쇄", "print", big=True)))

_SHAPES = (("BasicShapes.rectangle", "사각형"), ("BasicShapes.round-rectangle", "둥근 사각형"),
           ("BasicShapes.ellipse", "타원"), ("BasicShapes.isosceles-triangle", "삼각형"),
           ("BasicShapes.diamond", "마름모"), ("SymbolShapes.heart", "하트"),
           ("StarShapes.star5", "별"), ("ArrowShapes.right-arrow", "오른쪽 화살표"),
           ("ArrowShapes.left-right-arrow", "양쪽 화살표"),
           ("CalloutShapes.rectangular-callout", "말풍선"),
           ("FlowChartShapes.flowchart-process", "순서도: 처리"),
           ("FlowChartShapes.flowchart-decision", "순서도: 판단"),
           ("FlowChartShapes.flowchart-terminator", "순서도: 시작/끝"),
           ("Line", "선"), ("LineArrowEnd", "화살표 선"))
SHAPES = B("app:shapes", "도형", "basicshapes", big=True,
           menu=tuple(B(command, label) for command, label in _SHAPES))

SHAPE_STYLE = G("도형 서식", rows=(
    (W("color", "FillColor", "채우기 색", "FillColor", "fillcolor"),
     W("color", "XLineColor", "선 색", "XLineColor", "xlinecolor"),
     B("FormatArea", "채우기 설정"), B("FormatLine", "선 설정")),
    (B("BringToFront", "맨 앞으로"), B("SendToBack", "맨 뒤로"),
     B("TransformDialog", "위치와 크기"), B("FormatGroup", "묶기"), B("FormatUngroup", "풀기"))))

ALIGN_SHAPES = G("도형 맞춤", rows=(
    (B("ObjectAlignLeft", "왼쪽"), B("AlignCenter", "가로 가운데"), B("ObjectAlignRight", "오른쪽")),
    (B("AlignUp", "위"), B("AlignMiddle", "세로 가운데"), B("AlignDown", "아래"))))

IMAGE = B("app:insert_image", "그림", "insertgraphic", big=True)
TABLE = B("app:insert_table", "표", "inserttable", big=True)
CHART = B("InsertObjectChart", "차트", big=True)
SYMBOL = B("InsertSymbol", "기호", "insertsymbol", big=True)

__all__ = ["CLIPBOARD", "font_group", "PARAGRAPH", "FIND", "VIEW_ZOOM", "FILE_OUT", "SHAPES",
           "SHAPE_STYLE", "ALIGN_SHAPES", "IMAGE", "TABLE", "CHART", "SYMBOL", "typed"]
