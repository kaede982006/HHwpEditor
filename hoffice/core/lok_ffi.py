"""LibreOfficeKit C ABI 선언 (ctypes).

LibreOfficeKit.h의 함수 테이블은 뒤에만 항목이 추가되므로, 앞부분의 순서만
정확하면 새 버전에서도 그대로 쓸 수 있다. 짧은 테이블은 engine.py가 거부한다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
import ctypes as C

PTR, INT, STR, BOOL, SIZE, UINT = (
    C.c_void_p, C.c_int, C.c_char_p, C.c_bool, C.c_size_t, C.c_uint)
LONG_P, INT_P = C.POINTER(C.c_long), C.POINTER(C.c_int)

Callback = C.CFUNCTYPE(None, INT, PTR, PTR)


def _table(name, rows):
    fields = [("nSize", SIZE)]
    fields += [(fn, C.CFUNCTYPE(ret, PTR, *args)) for fn, ret, *args in rows]
    return type(name, (C.Structure,), {"_fields_": fields})


OfficeClass = _table("OfficeClass", [
    ("destroy", None),
    ("documentLoad", PTR, STR),
    ("getError", PTR),
    ("documentLoadWithOptions", PTR, STR, STR),
    ("freeError", None),  # 유일하게 this가 아니라 해제할 포인터를 받는다
    ("registerCallback", None, Callback, PTR),
    ("getFilterTypes", PTR),
    ("setOptionalFeatures", None, C.c_ulonglong),
    ("setDocumentPassword", None, STR, STR),
    ("getVersionInfo", PTR),
])

DocumentClass = _table("DocumentClass", [
    ("destroy", None),
    ("saveAs", INT, STR, STR, STR),
    ("getDocumentType", INT),
    ("getParts", INT),
    ("getPartPageRectangles", PTR),
    ("getPart", INT),
    ("setPart", None, INT),
    ("getPartName", PTR, INT),
    ("setPartMode", None, INT),
    ("paintTile", None, PTR, INT, INT, INT, INT, INT, INT),
    ("getTileMode", INT),
    ("getDocumentSize", None, LONG_P, LONG_P),
    ("initializeForRendering", None, STR),
    ("registerCallback", None, Callback, PTR),
    ("postKeyEvent", None, INT, INT, INT),
    ("postMouseEvent", None, INT, INT, INT, INT, INT, INT),
    ("postUnoCommand", None, STR, STR, BOOL),
    ("setTextSelection", None, INT, INT, INT),
    ("getTextSelection", PTR, STR, PTR),
    ("paste", BOOL, STR, STR, SIZE),
    ("setGraphicSelection", None, INT, INT, INT),
    ("resetSelection", None),
    ("getCommandValues", PTR, STR),
    ("setClientZoom", None, INT, INT, INT, INT),
    ("setClientVisibleArea", None, INT, INT, INT, INT),
    ("createView", INT),
    ("destroyView", None, INT),
    ("setView", None, INT),
    ("getView", INT),
    ("getViewsCount", INT),
    ("renderFont", PTR, STR, STR, INT_P, INT_P),
    ("getPartHash", PTR, INT),
    ("paintPartTile", None, PTR, INT, INT, INT, INT, INT, INT, INT, INT),
    ("getViewIds", BOOL, INT_P, SIZE),
    ("setOutlineState", None, BOOL, INT, INT, BOOL),
    ("paintWindow", None, UINT, PTR, INT, INT, INT, INT),
    ("postWindow", None, UINT, INT, STR),
    ("postWindowKeyEvent", None, UINT, INT, INT, INT),
    ("postWindowMouseEvent", None, UINT, INT, INT, INT, INT, INT, INT),
    ("setViewLanguage", None, INT, STR),
    ("postWindowExtTextInputEvent", None, UINT, INT, STR),
])


class Handle(C.Structure):
    """LibreOfficeKit과 LibreOfficeKitDocument의 공통 머리: 함수 테이블 포인터."""
    _fields_ = [("pClass", PTR)]


def table_of(handle, table):
    ptr = C.cast(handle, C.POINTER(Handle)).contents.pClass
    return C.cast(ptr, C.POINTER(table)).contents


class Cb:
    """LibreOfficeKitCallbackType 가운데 HOffice가 쓰는 값."""
    INVALIDATE_TILES = 0
    CURSOR = 1
    TEXT_SELECTION = 2
    CURSOR_VISIBLE = 5
    GRAPHIC_SELECTION = 6
    HYPERLINK_CLICKED = 7
    STATE_CHANGED = 8
    SEARCH_NOT_FOUND = 12
    DOCUMENT_SIZE = 13
    SET_PART = 14
    COMMAND_RESULT = 16
    CELL_CURSOR = 17
    MOUSE_POINTER = 18
    CELL_FORMULA = 19
    PASSWORD = 20
    PASSWORD_TO_MODIFY = 21
    ERROR = 22
    CONTEXT_MENU = 23
    INVALIDATE_HEADER = 33
    CELL_ADDRESS = 34
    WINDOW = 36
    VALIDITY_LIST_BUTTON = 37
    CELL_AUTO_FILL_AREA = 43
    SHEET_GEOMETRY = 50


KEY_DOWN, KEY_UP = 0, 1
MOUSE_DOWN, MOUSE_UP, MOUSE_MOVE = 0, 1, 2
SELECT_START, SELECT_END, SELECT_RESET = 0, 1, 2
IME_PREEDIT, IME_COMMIT = 0, 2
WINDOW_CLOSE, WINDOW_PASTE = 0, 1
FEATURE_PASSWORD, FEATURE_PASSWORD_TO_MODIFY = 1, 2
# 이 기능을 켜지 않으면 최근 LibreOffice는 타일 무효화 알림을 보내지 않는다.
FEATURE_PART_IN_INVALIDATION = 4
