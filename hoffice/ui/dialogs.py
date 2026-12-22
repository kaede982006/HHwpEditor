"""여러 창이 함께 쓰는 짧은 대화상자.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os

from gi.repository import Gtk

from .. import __version__, formats
from ..core.engine import Engine, EngineError


def message(parent, text, detail="", kind=Gtk.MessageType.ERROR):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=kind,
                               buttons=Gtk.ButtonsType.CLOSE, text=text, secondary_text=detail)
    dialog.run()
    dialog.destroy()


def confirm(parent, text, detail, accept):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True,
                               message_type=Gtk.MessageType.WARNING, text=text,
                               secondary_text=detail)
    dialog.add_buttons("취소", Gtk.ResponseType.CANCEL, accept, Gtk.ResponseType.OK)
    answer = dialog.run()
    dialog.destroy()
    return answer == Gtk.ResponseType.OK


def ask_unsaved(parent, name):
    """'save', 'discard', 'cancel' 가운데 하나."""
    dialog = Gtk.MessageDialog(
        transient_for=parent, modal=True, message_type=Gtk.MessageType.QUESTION,
        text=f"'{name}'의 변경 내용을 저장할까요?",
        secondary_text="저장하지 않으면 마지막 저장 이후의 변경 내용이 사라집니다.")
    dialog.add_buttons("저장 안 함", Gtk.ResponseType.NO, "취소", Gtk.ResponseType.CANCEL,
                       "저장", Gtk.ResponseType.YES)
    dialog.set_default_response(Gtk.ResponseType.YES)
    answer = dialog.run()
    dialog.destroy()
    return {Gtk.ResponseType.YES: "save", Gtk.ResponseType.NO: "discard"}.get(answer, "cancel")


def ask_text(parent, title, label, value="", secret=False):
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    dialog.add_buttons("취소", Gtk.ResponseType.CANCEL, "확인", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    entry = Gtk.Entry(text=value, visibility=not secret, activates_default=True, width_chars=32)
    box = dialog.get_content_area()
    box.set_spacing(8)
    box.set_border_width(12)
    box.add(Gtk.Label(label=label, xalign=0))
    box.add(entry)
    box.show_all()
    answer = dialog.run()
    result = entry.get_text() if answer == Gtk.ResponseType.OK else None
    dialog.destroy()
    return result


def ask_table(parent):
    """표 크기를 물어 (행, 열)을 준다. 취소하면 None."""
    dialog = Gtk.Dialog(title="표 삽입", transient_for=parent, modal=True)
    dialog.add_buttons("취소", Gtk.ResponseType.CANCEL, "삽입", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    grid = Gtk.Grid(row_spacing=8, column_spacing=12, margin=12)
    spins = []
    for row, name in enumerate(("줄 수", "칸 수")):
        spin = Gtk.SpinButton.new_with_range(1, 60, 1)
        spin.set_value(3)
        spin.set_activates_default(True)
        grid.attach(Gtk.Label(label=name, xalign=0), 0, row, 1, 1)
        grid.attach(spin, 1, row, 1, 1)
        spins.append(spin)
    dialog.get_content_area().add(grid)
    grid.show_all()
    accepted = dialog.run() == Gtk.ResponseType.OK
    result = tuple(s.get_value_as_int() for s in spins) if accepted else None
    dialog.destroy()
    return result


def _filter(name, extensions):
    item = Gtk.FileFilter()
    item.set_name(name)
    for ext in extensions:
        # GTK 패턴은 대소문자를 구분하므로 .DOCX도 보이게 한다.
        item.add_pattern("*." + "".join(f"[{c}{c.upper()}]" if c.isalpha() else c for c in ext))
    return item


def choose_open(parent, app=None):
    dialog = Gtk.FileChooserNative.new("문서 열기", parent, Gtk.FileChooserAction.OPEN, "열기", "취소")
    everything = [ext for exts in formats.OPEN.values() for ext in exts]
    if app:
        dialog.add_filter(_filter(f"{formats.APP_NAMES[app]} 문서", formats.OPEN[app]))
    dialog.add_filter(_filter("HOffice에서 열 수 있는 모든 문서", everything))
    path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
    dialog.destroy()
    return path


def choose_image(parent):
    dialog = Gtk.FileChooserNative.new("그림 삽입", parent, Gtk.FileChooserAction.OPEN, "삽입", "취소")
    dialog.add_filter(_filter("그림 파일", ("png", "jpg", "jpeg", "gif", "bmp", "svg", "webp")))
    path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
    dialog.destroy()
    return path


def choose_save(parent, title, choices, current, preferred=None):
    """저장 위치를 물어 경로를 준다. 확장자는 고른 형식에 맞춰 붙인다."""
    dialog = Gtk.FileChooserDialog(title=title, transient_for=parent, modal=True,
                                   action=Gtk.FileChooserAction.SAVE)
    dialog.add_buttons("취소", Gtk.ResponseType.CANCEL, "저장", Gtk.ResponseType.ACCEPT)
    dialog.set_default_response(Gtk.ResponseType.ACCEPT)
    filters = {}
    for ext, name in choices.items():
        filters[ext] = _filter(f"{name} (*.{ext})", (ext,))
        dialog.add_filter(filters[ext])
    start = preferred if preferred in filters else next(iter(choices))
    dialog.set_filter(filters[start])
    folder, base = os.path.split(current)
    if folder:
        dialog.set_current_folder(folder)
    stem = os.path.splitext(base)[0] or "제목 없음"
    dialog.set_current_name(f"{stem}.{start}")

    def on_filter(*_args):
        ext = next(e for e, f in filters.items() if f == dialog.get_filter())
        name = os.path.splitext(dialog.get_current_name() or stem)[0]
        dialog.set_current_name(f"{name}.{ext}")
    dialog.connect("notify::filter", on_filter)
    try:
        while dialog.run() == Gtk.ResponseType.ACCEPT:
            path = dialog.get_filename()
            if formats.extension(path) not in choices:
                path += "." + next(e for e, f in filters.items() if f == dialog.get_filter())
            if not os.path.exists(path) or confirm(
                    dialog, f"'{os.path.basename(path)}' 파일이 이미 있습니다.",
                    "바꾸면 기존 내용이 사라집니다.", "바꾸기"):
                return path
        return None
    finally:
        dialog.destroy()


def about(parent, app):
    try:
        version = Engine.get().version
    except EngineError as error:
        version = str(error)
    dialog = Gtk.AboutDialog(
        transient_for=parent, modal=True, program_name=formats.APP_NAMES.get(app, "HOffice"),
        version=__version__, license_type=Gtk.License.GPL_3_0,
        comments=f"한컴·MS·오픈 문서를 함께 다루는 자유 오피스\n문서 엔진: {version}, rhwp 0.9.1",
        copyright="Copyright © 2026 HOffice contributors\n"
                  "rhwp, HOP © 2025-2026 Edward Kim (MIT)\n\n"
                  "본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp)\n공개 문서를 참고하여 개발하였습니다.")
    dialog.run()
    dialog.destroy()
