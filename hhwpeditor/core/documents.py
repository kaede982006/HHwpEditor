"""열린 문서의 저장 상태. HOP의 state.rs가 하던 일을 한다.

문서 내용은 편집 화면(WebAssembly)에만 있고, 여기서는 어느 파일을 언제 읽고 썼는지만 안다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
import hashlib
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .files import write_atomically

_SIGNATURES = {"hwp": b"\xd0\xcf\x11\xe0", "hwpx": b"PK\x03\x04"}


class DocumentError(Exception):
    """사용자에게 그대로 보여 줄 오류."""


@dataclass
class Document:
    name: str
    path: str | None = None
    kind: str = "hwp"
    mark: tuple | None = None  # 마지막으로 읽거나 쓴 파일의 크기와 해시
    revision: int = 1
    dirty: bool = False
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def result(self):
        return {"docId": self.id, "fileName": self.name, "sourcePath": self.path, "format": self.kind,
                "pageCount": 0, "revision": self.revision, "dirty": self.dirty, "warnings": []}


def _fingerprint(data):
    return len(data), hashlib.sha256(data).digest()


def modified_millis(path):
    return os.stat(path).st_mtime_ns // 1_000_000


def check_extension(path, allowed=config.DOCUMENT_EXTENSIONS):
    if config.extension(path) not in allowed:
        raise DocumentError(f"지원하지 않는 파일 형식입니다: {path}")


class Documents:
    def __init__(self):
        self._items = {}

    def create(self):
        return self._add(Document("새 문서.hwp"))

    def open(self, path, seen=None):
        """seen은 화면이 파일을 읽을 때 본 크기와 시각. 그 사이에 바뀌었으면 저장할 때 알린다."""
        check_extension(path)
        data = Path(path).read_bytes()
        mark = _fingerprint(data)
        if seen and (seen["len"], seen["modifiedMillis"]) != (len(data), modified_millis(path)):
            mark = (seen["len"], None)
        return self._add(Document(os.path.basename(path), path, config.extension(path), mark))

    def _add(self, document):
        self._items[document.id] = document
        return document

    def get(self, doc_id):
        try:
            return self._items[doc_id]
        except KeyError:
            raise DocumentError("닫힌 문서입니다.") from None

    def current_path(self):
        """화면에 보이는(마지막으로 연) 문서의 경로."""
        return next((item.path for item in reversed(self._items.values())), None)

    def close(self, doc_id):
        self.get(doc_id)
        del self._items[doc_id]

    def external_change(self, doc_id, target):
        """target이 이 문서의 원본일 때, 마지막으로 읽은 뒤 밖에서 바뀌었는지 알려 준다."""
        document = self.get(doc_id)
        reason = None
        if document.path and os.path.realpath(target or document.path) == os.path.realpath(document.path):
            try:
                if _fingerprint(Path(document.path).read_bytes()) != document.mark:
                    reason = "디스크의 파일이 마지막으로 읽은 내용과 다릅니다."
            except FileNotFoundError:
                reason = "원본 파일이 삭제되었거나 이동되었습니다."
        return {"changed": reason is not None, "sourcePath": document.path, "reason": reason}

    def commit(self, doc_id, data, target, revision=None, overwrite=False):
        """화면이 내보낸 바이트를 target에 쓰고 문서의 상태를 새로 고친다."""
        document = self.get(doc_id)
        if revision not in (None, document.revision):
            raise DocumentError("저장하는 동안 문서 상태가 바뀌었습니다. 다시 저장해 주세요.")
        change = self.external_change(doc_id, target)
        if change["changed"] and not overwrite:
            raise DocumentError(change["reason"])
        write_document(target, data)
        document.path, document.name = target, os.path.basename(target)
        document.kind, document.mark = config.extension(target), _fingerprint(data)
        document.revision += 1
        document.dirty = False
        return document


def write_document(target, data):
    check_extension(target, tuple(_SIGNATURES))
    if not data.startswith(_SIGNATURES[config.extension(target)]):
        raise DocumentError("저장할 내용이 올바른 한글 문서가 아니어서 파일을 바꾸지 않았습니다.")
    write_atomically(target, data)
