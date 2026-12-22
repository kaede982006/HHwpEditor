#!/bin/sh
# HHwpEditor 실행 파일. 설치 위치와 관계없이 옆의 lib/hhwpeditor를 찾아 실행한다.
# SPDX-License-Identifier: GPL-3.0-or-later
here=$(dirname "$(readlink -f "$0")")
PYTHONPATH="$here/../lib/hhwpeditor${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONPATH
# -P: 문서 폴더에 놓인 json.py 같은 파일이 대신 실행되지 않게 한다.
exec python3 -P -m hhwpeditor "$@"
