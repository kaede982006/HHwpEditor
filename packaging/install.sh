#!/bin/sh
# HOffice를 현재 사용자에게 설치한다. 관리자 권한이 필요 없다.
#   ./install.sh              ~/.local에 설치
#   ./install.sh --uninstall  설치한 파일 제거
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
here=$(dirname "$(readlink -f "$0")")
prefix=${PREFIX:-"$HOME/.local"}
share="$prefix/share"

refresh() {
    command -v update-desktop-database >/dev/null && update-desktop-database "$share/applications" || true
    command -v update-mime-database >/dev/null && update-mime-database "$share/mime" 2>/dev/null || true
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qtf "$share/icons/hicolor" || true
}

remove() {
    rm -rf "$prefix/lib/hoffice"
    rm -f "$prefix/bin/hoffice" "$share/mime/packages/hoffice.xml"
    for name in hoffice hoffice-writer hoffice-present hoffice-matric hoffice-design; do
        rm -f "$share/applications/$name.desktop"
    done
    rm -f "$share/icons/hicolor/scalable/apps/"hoffice-*.svg
}

if [ "${1:-}" = "--uninstall" ]; then
    remove
    refresh
    echo "HOffice를 제거했습니다."
    exit 0
fi

python3 - <<'PY' || { echo "필요한 패키지를 먼저 설치해 주세요:
  sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 \\
      libreoffice-writer libreoffice-calc libreoffice-impress libreoffice-draw" >&2; exit 1; }
import sys
assert sys.version_info >= (3, 11), "Python 3.11 이상이 필요합니다."
import cairo, gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
gi.require_version("PangoCairo", "1.0")
PY

remove
mkdir -p "$prefix/bin" "$prefix/lib" "$share"
cp -r "$here/lib/hoffice" "$prefix/lib/"
cp "$here/bin/hoffice" "$prefix/bin/"
cp -r "$here/share/applications" "$here/share/icons" "$here/share/mime" "$share/"
# 메뉴가 PATH에 기대지 않도록 절대 경로를 적는다.
for file in "$share/applications/"hoffice*.desktop; do
    sed -i "s|^Exec=hoffice|Exec=\"$prefix/bin/hoffice\"|" "$file"
done
refresh
echo "HOffice를 $prefix에 설치했습니다. 앱 메뉴에서 HOffice를 찾거나 $prefix/bin/hoffice를 실행해 주세요."
