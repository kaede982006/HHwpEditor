"""배포판을 build 폴더에 만든다: 실행 폴더, tar.gz, deb.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import hashlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import desktop

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
sys.path.insert(0, str(ROOT))
from hoffice import __version__ as VERSION  # noqa: E402

NAME = f"HOffice-{VERSION}"
_DOCS = ("LICENSE", "README.md", "THIRD_PARTY.md")
_DEPENDS = ("python3 (>= 3.11)", "python3-gi", "python3-gi-cairo", "gir1.2-gtk-3.0",
            "gir1.2-webkit2-4.1", "libreoffice-writer", "libreoffice-calc",
            "libreoffice-impress", "libreoffice-draw")
_CONTROL = f"""Package: hoffice
Version: {VERSION}
Section: editors
Priority: optional
Architecture: all
Maintainer: HOffice contributors <hoffice@localhost>
Installed-Size: {{size}}
Depends: {', '.join(_DEPENDS)}
Recommends: libreoffice-l10n-ko, libreoffice-math, fonts-noto-cjk
Description: Office suite for Hancom, Microsoft and open document formats
 HOffice opens and edits HWP/HWPX, Microsoft Office, OpenDocument and
 draw.io files. It contains HOffice Writer (documents), HOffice Present
 (slides), HOffice Matric (spreadsheets) and HOffice Design (diagrams).
"""
_POSTINST = """#!/bin/sh
set -e
if [ "$1" = configure ]; then python3 -m compileall -q /usr/lib/hoffice || true; fi
"""
_PRERM = """#!/bin/sh
set -e
find /usr/lib/hoffice -name __pycache__ -type d -prune -exec rm -rf {} +
"""


def write(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    path.chmod(mode)


def stage(prefix):
    """bin, lib, share 구조로 파일을 놓는다. 세 배포판이 같은 구조를 쓴다."""
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    library = prefix / "lib" / "hoffice"
    shutil.copytree(ROOT / "hoffice", library / "hoffice", ignore=ignore)
    shutil.copytree(ROOT / "data", library / "data")
    write(prefix / "bin" / "hoffice", (ROOT / "packaging/launcher.sh").read_text("utf-8"), 0o755)
    share = prefix / "share"
    for name, text in desktop.entries():
        write(share / "applications" / name, text)
    write(share / "mime/packages/hoffice.xml", desktop.mime_xml())
    icons = share / "icons/hicolor/scalable/apps"
    icons.mkdir(parents=True)
    for icon in (ROOT / "data/icons").glob("*.svg"):
        shutil.copy(icon, icons)
    documents = share / "doc/hoffice"
    documents.mkdir(parents=True)
    for name in _DOCS:
        shutil.copy(ROOT / name, documents)
    shutil.copytree(ROOT / "licenses", documents / "licenses")


def _plain(info):
    """압축 파일에 만든 사람의 계정 이름을 남기지 않는다."""
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    return info


def portable():
    folder = BUILD / NAME
    stage(folder)
    shutil.copy(ROOT / "packaging/install.sh", folder)
    for name in _DOCS:
        shutil.copy(ROOT / name, folder)
    target = BUILD / f"{NAME}-linux.tar.gz"
    with tarfile.open(target, "w:gz", compresslevel=6) as archive:
        archive.add(folder, NAME, filter=_plain)
    return target


def debian():
    target = BUILD / f"hoffice_{VERSION}_all.deb"
    with tempfile.TemporaryDirectory(prefix="hoffice-deb-") as folder:
        root = Path(folder) / "root"
        root.mkdir(mode=0o755)
        stage(root / "usr")
        copyright_text = ("HOffice\nCopyright 2026 HOffice contributors\nLicense: GPL-3.0-or-later\n"
                          "On Debian systems, see /usr/share/common-licenses/GPL-3.\n\n")
        write(root / "usr/share/doc/hoffice/copyright", copyright_text + (ROOT / "THIRD_PARTY.md").read_text("utf-8"))
        (root / "usr/share/doc/hoffice/LICENSE").unlink()
        size = sum(f.stat().st_size for f in root.rglob("*") if f.is_file()) // 1024
        write(root / "DEBIAN/control", _CONTROL.format(size=size))
        write(root / "DEBIAN/postinst", _POSTINST, 0o755)
        write(root / "DEBIAN/prerm", _PRERM, 0o755)
        for path in root.rglob("*"):
            path.chmod(0o755 if path.is_dir() or path.stat().st_mode & 0o100 else 0o644)
        subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(root), str(target)],
                       check=True, stdout=subprocess.DEVNULL)
    return target


def main():
    shutil.rmtree(BUILD, ignore_errors=True)
    BUILD.mkdir()
    made = [portable()]
    if shutil.which("dpkg-deb"):
        made.append(debian())
    else:
        print("dpkg-deb가 없어 .deb는 만들지 않았습니다.")
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in made)
    write(BUILD / "SHA256SUMS", sums)
    for path in (BUILD / NAME, *made, BUILD / "SHA256SUMS"):
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
