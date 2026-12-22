"""화면이 준비한 쪽들을 프린터나 PDF로 보낸다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from pathlib import Path

from gi.repository import GLib, Gtk, WebKit2


def _setup(paper):
    setup = Gtk.PageSetup()
    setup.set_paper_size(Gtk.PaperSize.new_custom(
        "hhwpeditor", "문서 용지", paper["widthMm"], paper["heightMm"], Gtk.Unit.MM))
    for side in ("top", "bottom", "left", "right"):
        getattr(setup, f"set_{side}_margin")(0, Gtk.Unit.MM)
    return setup


def _operation(view, paper, done):
    """인쇄가 끝나면 done(error=이유 또는 None)을 부른다."""
    operation, errors = WebKit2.PrintOperation.new(view), []
    operation.set_page_setup(_setup(paper))
    operation.connect("failed", lambda _op, error: errors.append(error.message))

    def finished(_operation):
        view.printing = None
        done(error=errors[0] if errors else None)
    operation.connect("finished", finished)
    view.printing = operation  # 끝날 때까지 참조를 잡아 둔다
    return operation


def print_document(view, window, paper, done):
    operation = _operation(view, paper, done)
    if operation.run_dialog(window) != WebKit2.PrintOperationResponse.PRINT:
        view.printing = None
        done()


def print_pdf(view, path, paper, done):
    settings = Gtk.PrintSettings()
    # GTK는 이 가상 프린터의 이름을 사용자 언어로 번역해 둔다.
    settings.set(Gtk.PRINT_SETTINGS_PRINTER, GLib.dgettext("gtk30", "Print to File"))
    settings.set(Gtk.PRINT_SETTINGS_OUTPUT_FILE_FORMAT, "pdf")
    settings.set(Gtk.PRINT_SETTINGS_OUTPUT_URI, Path(path).absolute().as_uri())
    operation = _operation(view, paper, done)
    operation.set_print_settings(settings)
    operation.print_()
