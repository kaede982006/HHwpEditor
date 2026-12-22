"""문서 형식: 열기, 저장, 내보내기, 변환을 실제 파일로 확인한다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import re
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from harness import pump

from hoffice import batch, formats
from hoffice.core.engine import PRESENTATION, SPREADSHEET, TEXT, Engine

MARK = "한글 시험 ABC"
# 앞부분만 보고도 형식이 맞는지 알 수 있는 표식
MAGIC = {"pdf": b"%PDF", "png": b"\x89PNG", "rtf": b"{\\rtf",
         **dict.fromkeys(("doc", "xls", "ppt", "hwp"), b"\xd0\xcf\x11\xe0"),
         **dict.fromkeys(("docx", "xlsx", "pptx", "odt", "ods", "odp", "odg", "epub", "hwpx"), b"PK")}


class FormatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="hoffice-test-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir)

    def make(self, kind, name):
        document = Engine.get().new(kind)
        if kind == PRESENTATION:
            document.type_text(" ")
            pump(0.3)
        document.compose(MARK, commit=True)
        pump(0.3)
        if kind == SPREADSHEET:
            document.key(13, 1280)
            pump(0.3)
        path = self.dir / name
        document.save(str(path), formats.extension(name))
        document.close()
        return path

    def convert(self, source, ext, stem=None):
        target = self.dir / f"{stem or source.stem + '-' + source.suffix[1:]}.{ext}"
        self.assertIsNone(batch._convert(str(source), str(target), ext), f"{source.name} → {ext}")
        data = target.read_bytes()
        self.assertTrue(data.startswith(MAGIC.get(ext, b"")), f"{ext}: {data[:8]}")
        return target

    def text_of(self, path, middle):
        """문서를 다시 열어 글자를 읽는다. middle은 글자만 담는 중간 형식."""
        target = self.convert(path, middle, f"check-{path.name}")
        if middle == "odp":
            with zipfile.ZipFile(target) as archive:
                return re.sub(r"<[^>]+>", "", archive.read("content.xml").decode())
        if middle == "csv":
            self.assertTrue(target.read_bytes().startswith(b"\xef\xbb\xbf"), "BOM이 없습니다")
        return target.read_text("utf-8-sig")

    def round_trip(self, app, source, middle):
        for ext in formats.SAVE[app]:
            if ext == formats.extension(source.name):
                continue
            with self.subTest(ext=ext):
                self.assertIn(MARK, self.text_of(self.convert(source, ext), middle))
        for ext in formats.EXPORT[app]:
            with self.subTest(export=ext):
                self.assertGreater(self.convert(source, ext).stat().st_size, 200)

    def test_writer(self):
        self.round_trip(formats.WRITER, self.make(TEXT, "w.docx"), "txt")

    def test_matric(self):
        self.round_trip(formats.MATRIC, self.make(SPREADSHEET, "m.xlsx"), "csv")

    def test_present(self):
        self.round_trip(formats.PRESENT, self.make(PRESENTATION, "p.pptx"), "odp")

    def test_hancom_ooxml_containers(self):
        """한셀·한쇼의 OOXML 저장 형식과 구조가 같은 파일을 만들어 확인한다."""
        for kind, name, alias, middle in ((SPREADSHEET, "c.xlsx", "c.cell", "csv"),
                                          (PRESENTATION, "s.pptx", "s.show", "odp")):
            copy = self.dir / alias
            shutil.copy(self.make(kind, name), copy)
            self.assertIn(MARK, self.text_of(copy, middle))

    def test_csv_encoding_and_delimiter(self):
        """한국어 Excel의 CP949 CSV와 세미콜론, 탭 구분 파일."""
        rows = [["이름", "점수"], ["홍길동", "90"], ["김철수", "85"]]
        for name, mark, encoding in (("a.csv", ",", "cp949"), ("b.csv", ";", "utf-8"),
                                     ("c.tsv", "\t", "utf-16"), ("d.csv", ",", "utf-8-sig")):
            with self.subTest(name=name):
                path = self.dir / name
                path.write_text("\n".join(mark.join(r) for r in rows), encoding)
                text = self.text_of(path, "csv")
                self.assertEqual([line.split(",") for line in text.split()], rows)

    def test_drawing_formats(self):
        svg = self.dir / "d.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100">'
                       '<rect x="10" y="10" width="80" height="50" fill="#c00"/></svg>')
        self.convert(self.convert(svg, "odg"), "pdf")

    def test_errors_do_not_leave_output(self):
        broken = self.dir / "broken.docx"
        broken.write_bytes(b"PK\x03\x04" + os.urandom(400))
        target = self.dir / "broken.pdf"
        self.assertTrue(batch._convert(str(broken), str(target), "pdf"))
        self.assertFalse(target.exists())
        self.assertTrue(batch._convert(str(self.dir / "none.docx"), str(target), "pdf"))

    def test_app_for_every_extension(self):
        for app, extensions in formats.OPEN.items():
            for ext in extensions:
                self.assertEqual(formats.app_for(f"/x/문서.{ext.upper()}"), app)
                saves = set(formats.SAVE[app]) | set(formats.SAVE_DRAW) | {"hwp", "hwpx"}
                self.assertIn(formats.native_extension(f"a.{ext}"), saves)


if __name__ == "__main__":
    unittest.main()
