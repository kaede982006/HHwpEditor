"""CSV·TSV를 열기 전에 글자 인코딩과 구분자를 알아낸다.

LibreOffice는 이 둘을 가져오기 창으로 묻는데, 문서가 열리기 전이라 HOffice가
그 창을 보여 줄 수 없다. 한국어 Excel이 만드는 CP949 파일도 바로 열리게 한다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
import codecs
import csv
import os
import tempfile

QUIET = "Batch=true"  # 엔진이 가져오기 창을 띄우지 않고 받은 옵션을 그대로 쓰게 한다
_SAMPLE = 64 * 1024
_ENCODINGS = ("utf-8-sig", "cp949", "latin-1")  # latin-1은 어떤 바이트든 읽는다


def prepare(path, folder):
    """(열 파일, 엔진 가져오기 옵션)을 준다. UTF-8이 아니면 folder에 옮긴 사본을 쓴다."""
    with open(path, "rb") as file:
        data = file.read()
    text, encoding = decode(data)
    options = f"{ord(delimiter(text, path))},34,76,1,{QUIET}"
    if encoding == "utf-8-sig" and not data.startswith(codecs.BOM_UTF8):
        return path, options
    copy = os.path.join(tempfile.mkdtemp(dir=folder), os.path.basename(path))
    with open(copy, "w", encoding="utf-8", newline="") as file:
        file.write(text)
    return copy, options


def add_bom(path):
    """UTF-8 표시를 붙인다. 이것이 없으면 한국어 Excel에서 한글이 깨진다."""
    with open(path, "rb+") as file:
        data = file.read()
        if not data.startswith(codecs.BOM_UTF8):
            file.seek(0)
            file.write(codecs.BOM_UTF8 + data)


def decode(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace"), "utf-16"
    for encoding in _ENCODINGS:
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise AssertionError("latin-1은 실패하지 않는다")


def delimiter(text, path):
    if path.lower().endswith(".tsv"):
        return "\t"
    try:
        return csv.Sniffer().sniff(text[:_SAMPLE], ",;\t|").delimiter
    except csv.Error:
        return ","
