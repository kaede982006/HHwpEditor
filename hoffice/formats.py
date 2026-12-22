"""파일 형식과 담당 앱의 대응표.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import zipfile

WRITER, PRESENT, MATRIC, DESIGN = "writer", "present", "matric", "design"
APP_NAMES = {WRITER: "HOffice Writer", PRESENT: "HOffice Present",
             MATRIC: "HOffice Matric", DESIGN: "HOffice Design"}

HWP_FORMATS = {"hwp", "hwpx", "hml"}
DIAGRAM_FORMATS = {"drawio", "dio"}

OPEN = {
    WRITER: ["hwp", "hwpx", "hml", "docx", "doc", "docm", "dotx", "dot", "rtf",
             "odt", "ott", "fodt", "txt", "html", "htm", "wpd", "wps", "epub"],
    PRESENT: ["pptx", "ppt", "pptm", "ppsx", "pps", "potx", "pot", "odp", "otp", "fodp", "show"],
    MATRIC: ["xlsx", "xls", "xlsm", "xlsb", "xltx", "ods", "ots", "fods", "csv", "tsv", "cell"],
    DESIGN: ["drawio", "dio", "odg", "otg", "fodg", "vsdx", "vsd", "svg", "cdr", "wmf", "emf"],
}

# 확장자: (표시 이름, LibreOffice 형식 이름). HWP와 drawio는 자체 엔진이 저장한다.
SAVE = {
    WRITER: {"docx": "Word 문서", "odt": "OpenDocument 텍스트", "hwp": "한글 문서",
             "hwpx": "한글 표준 문서", "doc": "Word 97-2003 문서",
             "rtf": "서식 있는 텍스트", "txt": "일반 텍스트"},
    PRESENT: {"pptx": "PowerPoint 프레젠테이션", "odp": "OpenDocument 프레젠테이션",
              "ppt": "PowerPoint 97-2003 프레젠테이션"},
    MATRIC: {"xlsx": "Excel 통합 문서", "ods": "OpenDocument 스프레드시트",
             "xls": "Excel 97-2003 통합 문서", "csv": "쉼표로 구분된 값"},
    DESIGN: {"drawio": "draw.io 다이어그램"},
}
SAVE_DRAW = {"odg": "OpenDocument 그리기"}

EXPORT = {
    WRITER: {"pdf": "PDF 문서", "epub": "EPUB 전자책", "html": "웹 페이지"},
    PRESENT: {"pdf": "PDF 문서", "png": "PNG 그림 (현재 슬라이드)", "svg": "SVG 그림"},
    MATRIC: {"pdf": "PDF 문서", "html": "웹 페이지"},
    DESIGN: {"pdf": "PDF 문서", "svg": "SVG 그림", "png": "PNG 그림"},
}

# 저장할 때 원래 형식을 유지할 수 없는 확장자와 대신 쓸 형식
_SAVE_AS = {"docm": "docx", "dotx": "docx", "dot": "doc", "ott": "odt", "fodt": "odt",
            "html": "odt", "htm": "odt", "wpd": "odt", "wps": "docx", "epub": "odt",
            "hml": "hwpx", "pptm": "pptx", "ppsx": "pptx", "pps": "ppt", "potx": "pptx",
            "pot": "ppt", "otp": "odp", "fodp": "odp", "show": "pptx", "xlsm": "xlsx",
            "xlsb": "xlsx", "xltx": "xlsx", "ots": "ods", "fods": "ods", "tsv": "csv",
            "cell": "xlsx", "dio": "drawio", "otg": "odg", "fodg": "odg", "vsdx": "odg",
            "vsd": "odg", "svg": "odg", "cdr": "odg", "wmf": "odg", "emf": "odg"}

CSV_OPTIONS = "44,34,76,1,,0,false,true"  # 쉼표, 큰따옴표, UTF-8, 첫 줄부터, 필요한 칸만 따옴표, 보이는 대로


NEW_HWP = "hwp"  # '새로 만들기'에서 Word 대신 한글 문서를 고를 때 쓰는 이름


def extension(path):
    return os.path.splitext(path)[1].lower().lstrip(".")


def app_for(path):
    ext = extension(path)
    return next((app for app, exts in OPEN.items() if ext in exts), None)


def native_extension(path):
    """이 파일을 그대로 덮어쓸 수 있으면 같은 확장자, 아니면 권장 확장자."""
    ext = extension(path)
    return _SAVE_AS.get(ext, ext)


def hancom_ooxml_extension(path):
    """한셀(.cell)·한쇼(.show) 파일이 OOXML 구조면 엔진이 이해하는 확장자를 준다."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return None
    if "xl/workbook.xml" in names:
        return "xlsx"
    if "ppt/presentation.xml" in names:
        return "pptx"
    return None
