"""LibreOffice 엔진을 쓰는 앱 창의 공통 부분: 비동기 열기와 암호 입력.

SPDX-License-Identifier: GPL-3.0-or-later
"""
from pathlib import Path

from .. import formats
from ..core.engine import FACTORY, Engine, EngineError
from ..ui import dialogs
from ..ui.lokview import LokView
from ..ui.window import DocWindow


class LokWindow(DocWindow):
    kind = None  # core.engine의 문서 종류

    def create_view(self, path):
        try:
            engine = Engine.get()
            engine.password_handler = self._ask_password
        except EngineError as error:
            self.open_failed(str(error))
            return
        if path:
            engine.open_file(path, self._on_opened)
        else:
            engine.load_async(f"private:factory/{FACTORY[self.kind]}", self._on_opened)

    def _on_opened(self, document, error):
        if error:
            self.open_failed(error)
            return
        view = LokView(document, self.app)
        view.attach_window(self)
        self.install(view)

    def _ask_password(self, _url, _kind):
        return dialogs.ask_text(self, "암호로 보호된 문서", "이 문서의 암호를 입력해 주세요.", secret=True)

    # 여러 앱이 함께 쓰는 명령 ------------------------------------------------
    def do_insert_image(self):
        path = dialogs.choose_image(self)
        if path:
            self.view.execute("InsertGraphic", {
                "FileName": {"type": "string", "value": Path(path).as_uri()}})

    def do_insert_table(self):
        size = dialogs.ask_table(self)
        if size:
            rows, columns = size
            self.view.execute("InsertTable", {
                "Columns": {"type": "long", "value": columns},
                "Rows": {"type": "long", "value": rows}})
