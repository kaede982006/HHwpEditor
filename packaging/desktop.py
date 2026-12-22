"""바탕 화면 통합 파일(.desktop, MIME 형식)을 만든다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from xml.sax.saxutils import escape

_MIMES = ("application/x-hwp", "application/hwp+zip", "application/x-hwpml")
# 시스템 MIME 데이터베이스에 없는 형식
_NEW_TYPES = {
    "application/hwp+zip": ("한글 표준 문서 (HWPX)", "hwpx"),
    "application/x-hwpml": ("한글 XML 문서 (HWPML)", "hml"),
}


def entry():
    lines = ["[Desktop Entry]", "Type=Application", "Version=1.0", "Name=HHwpEditor", "GenericName=한글 문서 편집기",
             "Comment=한글 문서(HWP, HWPX)를 열고 편집합니다", "Exec=hhwpeditor %F", "Icon=hhwpeditor",
             "Terminal=false", "Categories=Office;WordProcessor;", "StartupWMClass=hhwpeditor",
             "Keywords=hwp;hwpx;hangul;한글;문서;", f"MimeType={';'.join(_MIMES)};"]
    return "\n".join(lines) + "\n"


def mime_xml():
    types = "".join(
        f'  <mime-type type="{mime}">\n    <comment>{escape(label)}</comment>\n'
        f'    <glob pattern="*.{ext}"/>\n  </mime-type>\n' for mime, (label, ext) in _NEW_TYPES.items())
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">\n{types}</mime-info>\n')
