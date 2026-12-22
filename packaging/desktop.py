"""바탕 화면 통합 파일(.desktop, MIME 형식)을 만든다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from xml.sax.saxutils import escape

_OOXML = "application/vnd.openxmlformats-officedocument."
_ODF = "application/vnd.oasis.opendocument."

APPS = {
    "writer": ("HOffice Writer", "문서 편집기", "한글, Word, ODT 문서를 열고 편집합니다", "WordProcessor", (
        "application/x-hwp", "application/hwp+zip", "application/x-hwpml", "application/msword",
        _OOXML + "wordprocessingml.document", _OOXML + "wordprocessingml.template",
        "application/vnd.ms-word.document.macroEnabled.12", "application/rtf", _ODF + "text",
        _ODF + "text-template", _ODF + "text-flat-xml", "application/vnd.wordperfect", "application/vnd.ms-works")),
    "present": ("HOffice Present", "프레젠테이션", "PowerPoint, ODP, 한쇼 발표 자료를 만들고 보여 줍니다", "Presentation", (
        "application/vnd.ms-powerpoint", _OOXML + "presentationml.presentation",
        _OOXML + "presentationml.slideshow", _OOXML + "presentationml.template",
        "application/vnd.ms-powerpoint.presentation.macroEnabled.12", _ODF + "presentation",
        _ODF + "presentation-template", _ODF + "presentation-flat-xml", "application/vnd.hancom.show")),
    "matric": ("HOffice Matric", "스프레드시트", "Excel, ODS, CSV, 한셀 표를 계산합니다", "Spreadsheet", (
        "application/vnd.ms-excel", _OOXML + "spreadsheetml.sheet", _OOXML + "spreadsheetml.template",
        "application/vnd.ms-excel.sheet.macroEnabled.12",
        "application/vnd.ms-excel.sheet.binary.macroEnabled.12", _ODF + "spreadsheet",
        _ODF + "spreadsheet-template", _ODF + "spreadsheet-flat-xml", "text/csv",
        "text/tab-separated-values", "application/vnd.hancom.cell")),
    "design": ("HOffice Design", "도면 편집기", "순서도, UML, 회로, 평면도를 그리고 draw.io와 Visio 파일을 엽니다",
               "FlowChart", (
        "application/vnd.jgraph.mxfile", _ODF + "graphics", _ODF + "graphics-template",
        _ODF + "graphics-flat-xml", "application/vnd.ms-visio.drawing.main+xml", "application/vnd.visio",
        "application/vnd.corel-draw", "image/wmf", "image/emf", "image/svg+xml")),
}

# 시스템 MIME 데이터베이스에 없는 형식
_NEW_TYPES = {
    "application/hwp+zip": ("한글 표준 문서 (HWPX)", "hwpx"),
    "application/x-hwpml": ("한글 XML 문서 (HWPML)", "hml"),
    "application/vnd.hancom.cell": ("한셀 문서", "cell"),
    "application/vnd.hancom.show": ("한쇼 문서", "show"),
    "application/vnd.jgraph.mxfile": ("draw.io 다이어그램", "drawio", "dio"),
}


def entries(command="hoffice"):
    """파일 이름과 내용. command는 실행 파일의 이름이나 절대 경로."""
    yield "hoffice.desktop", _entry("HOffice", "오피스 제품군", "문서, 발표, 표, 도면을 만들고 엽니다",
                                    command, "hoffice-start", "Office;", ())
    for app, (name, generic, comment, category, mimes) in APPS.items():
        yield f"hoffice-{app}.desktop", _entry(
            name, generic, comment, f"{command} --app {app} %F", f"hoffice-{app}", f"Office;{category};", mimes)


def _entry(name, generic, comment, command, icon, categories, mimes):
    lines = ["[Desktop Entry]", "Type=Application", "Version=1.0", f"Name={name}", f"GenericName={generic}",
             f"Comment={comment}", f"Exec={command}", f"Icon={icon}", "Terminal=false",
             f"Categories={categories}", f"StartupWMClass={icon}"]
    if mimes:
        lines.append(f"MimeType={';'.join(mimes)};")
    return "\n".join(lines) + "\n"


def mime_xml():
    types = "".join(
        f'  <mime-type type="{mime}">\n    <comment>{escape(label)}</comment>\n'
        + "".join(f'    <glob pattern="*.{ext}"/>\n' for ext in extensions) + "  </mime-type>\n"
        for mime, (label, *extensions) in _NEW_TYPES.items())
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">\n{types}</mime-info>\n')
