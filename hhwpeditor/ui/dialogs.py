"""파일 고르기와 묻는 상자.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os

from gi.repository import Gtk

from ..core import config

_KINDS = {"warning": Gtk.MessageType.WARNING, "error": Gtk.MessageType.ERROR, "question": Gtk.MessageType.QUESTION}


def message(parent, text, title="", kind="info", buttons=("확인",)):
    """누른 단추의 글자를 돌려준다. 창을 그냥 닫으면 마지막 단추(취소)로 본다.

    첫 단추가 권하는 답이라 오른쪽 끝에 놓고 Enter에 맞춘다.
    """
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, text=title or text,
                               secondary_text=text if title else None,
                               message_type=_KINDS.get(kind, Gtk.MessageType.INFO))
    for index in reversed(range(len(buttons))):
        dialog.add_button(buttons[index], index)
    dialog.set_default_response(0)
    answer = dialog.run()
    dialog.destroy()
    return buttons[answer if answer >= 0 else -1]


def _filter(name, extensions):
    item = Gtk.FileFilter()
    item.set_name(f"{name} ({', '.join('*.' + ext for ext in extensions)})")
    for ext in extensions:
        # GTK 패턴은 대소문자를 구분하므로 .HWP도 보이게 한다.
        item.add_pattern("*." + "".join(f"[{c}{c.upper()}]" for c in ext))
    return item


def choose_open(parent, filters):
    dialog = Gtk.FileChooserNative.new("문서 열기", parent, Gtk.FileChooserAction.OPEN, "열기", "취소")
    for item in filters:
        dialog.add_filter(_filter(item["name"], item["extensions"]))
    path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
    dialog.destroy()
    return path


def choose_save(parent, filters, folder, name):
    """저장할 경로. 고른 형식에 맞춰 확장자를 붙인 뒤에 덮어쓸지 묻는다."""
    dialog = Gtk.FileChooserDialog(title="다른 이름으로 저장", transient_for=parent, modal=True,
                                   action=Gtk.FileChooserAction.SAVE)
    dialog.add_buttons("취소", Gtk.ResponseType.CANCEL, "저장", Gtk.ResponseType.ACCEPT)
    dialog.set_default_response(Gtk.ResponseType.ACCEPT)
    choices = [(_filter(item["name"], item["extensions"]), item["extensions"][0]) for item in filters]
    for item, _ext in choices:
        dialog.add_filter(item)
    dialog.set_filter(choices[0][0])
    if folder:
        dialog.set_current_folder(folder)
    dialog.set_current_name(name)

    def chosen():
        return next(ext for item, ext in choices if item == dialog.get_filter())

    def on_filter(*_args):
        dialog.set_current_name(f"{os.path.splitext(dialog.get_current_name() or name)[0]}.{chosen()}")
    dialog.connect("notify::filter", on_filter)
    try:
        while dialog.run() == Gtk.ResponseType.ACCEPT:
            path = with_extension(dialog.get_filename(), chosen(), [ext for _item, ext in choices])
            if not os.path.exists(path) or message(
                    dialog, "바꾸면 기존 내용이 사라집니다.", f"'{os.path.basename(path)}' 파일이 이미 있습니다.",
                    "warning", ("바꾸기", "취소")) == "바꾸기":
                return path
        return None
    finally:
        dialog.destroy()


def with_extension(path, chosen, allowed):
    return path if config.extension(path) in allowed else f"{path}.{chosen}"
