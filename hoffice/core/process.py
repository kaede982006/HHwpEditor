"""다른 HOffice 프로세스를 띄울 때 쓰는 명령과 환경.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import sys

from .config import ROOT


def command(*args):
    # -P: 문서 폴더에 놓인 json.py 같은 파일이 대신 실행되지 않게 한다.
    return [sys.executable, "-P", "-m", "hoffice", *args]


def environment():
    paths = (str(ROOT), os.environ.get("PYTHONPATH"))
    return {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, paths))}
