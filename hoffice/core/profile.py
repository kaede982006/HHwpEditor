"""HOffice 전용 LibreOffice 프로필 설정.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from pathlib import Path
from xml.sax.saxutils import escape

_COMMON = "/org.openoffice.Office.Common"
_SETTINGS = (
    # 비정상 종료로 남은 잠금 파일이 있으면 엔진이 보이지 않는 확인 창을 띄우고
    # 멈춘다. 다른 프로그램이 바꿨는지는 HOffice가 수정 시각으로 직접 확인한다.
    (f"{_COMMON}/Misc", "UseDocumentOOoLockFile", "false"),
    (f"{_COMMON}/Misc", "UseDocumentSystemFileLocking", "false"),
    (f"{_COMMON}/Save/Document", "WarnAlienFormat", "false"),
    # 'HOffice' 같은 이름을 'Hoffice'로 멋대로 고치지 않는다.
    (f"{_COMMON}/AutoCorrect", "TwoCapitalsAtStart", "false"),
    # 받은 문서가 매크로를 실행하거나 외부 주소에 접속하지 못하게 한다.
    (f"{_COMMON}/Security/Scripting", "DisableMacrosExecution", "true"),
    (f"{_COMMON}/Security/Scripting", "MacroSecurityLevel", "3"),
    (f"{_COMMON}/Security/Scripting", "BlockUntrustedRefererLinks", "true"),
    ("/org.openoffice.Office.Writer/Content/Update", "Link", "2"),
    ("/org.openoffice.Office.Calc/Content/Update", "Link", "2"),
)


def write(profile):
    items = "\n".join(
        f'<item oor:path="{escape(path)}"><prop oor:name="{name}" oor:op="fuse">'
        f"<value>{value}</value></prop></item>" for path, name, value in _SETTINGS)
    target = Path(profile) / "user" / "registrymodifications.xcu"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry" '
        'xmlns:xs="http://www.w3.org/2001/XMLSchema" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
        f"{items}\n</oor:items>\n", "utf-8")
