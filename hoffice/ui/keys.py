"""GDK 키·마우스 상태를 LibreOffice(VCL) 코드로 바꾼다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from gi.repository import Gdk

SHIFT, CTRL, ALT = 0x1000, 0x2000, 0x4000
RETURN, ESCAPE, TAB, BACKSPACE, DELETE = 1280, 1281, 1282, 1283, 1286
F2 = 769

_SPECIAL = {
    "Down": 1024, "Up": 1025, "Left": 1026, "Right": 1027,
    "Home": 1028, "End": 1029, "Page_Up": 1030, "Page_Down": 1031,
    "Return": RETURN, "Escape": ESCAPE, "Tab": TAB, "ISO_Left_Tab": TAB,
    "BackSpace": BACKSPACE, "space": 1284, "Insert": 1285, "Delete": DELETE,
    "plus": 1287, "minus": 1288, "asterisk": 1289, "slash": 1290,
    "period": 1291, "comma": 1292, "less": 1293, "greater": 1294, "equal": 1295,
}


def modifiers(state):
    result = 0
    if state & Gdk.ModifierType.SHIFT_MASK:
        result |= SHIFT
    if state & Gdk.ModifierType.CONTROL_MASK:
        result |= CTRL
    if state & Gdk.ModifierType.MOD1_MASK:
        result |= ALT
    return result


def buttons(state):
    result = 0
    if state & Gdk.ModifierType.BUTTON1_MASK:
        result |= 1
    if state & Gdk.ModifierType.BUTTON2_MASK:
        result |= 2
    if state & Gdk.ModifierType.BUTTON3_MASK:
        result |= 4
    return result


def button_mask(button):
    return {1: 1, 2: 2, 3: 4}.get(button, 0)


def _key_code(name):
    if name.startswith("KP_"):
        name = {"KP_Enter": "Return", "KP_Add": "plus", "KP_Subtract": "minus",
                "KP_Multiply": "asterisk", "KP_Divide": "slash",
                "KP_Decimal": "period"}.get(name, name[3:])
    if name in _SPECIAL:
        return _SPECIAL[name]
    if len(name) == 1 and name.isascii():
        if name.isdigit():
            return 256 + int(name)
        if name.isalpha():
            return 512 + ord(name.upper()) - ord("A")
    if name.startswith("F") and name[1:].isdigit():
        return 768 + int(name[1:]) - 1
    return 0


_CONTROL_CHARS = {RETURN: 13, ESCAPE: 27, TAB: 9, BACKSPACE: 8}


def translate(event):
    """(문자 코드, VCL 키 코드)를 준다. 처리할 수 없는 키면 None."""
    code = _key_code(Gdk.keyval_name(event.keyval) or "")
    mods = modifiers(event.state)
    char = Gdk.keyval_to_unicode(event.keyval)
    if code in _CONTROL_CHARS:
        char = _CONTROL_CHARS[code]
    elif mods & (CTRL | ALT) or char < 32 or char == 127:
        char = 0
    if not char and not code:
        return None
    return char, code | mods
