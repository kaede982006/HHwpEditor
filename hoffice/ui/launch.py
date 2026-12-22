"""앱 창을 별도 프로세스로 띄운다. 한 문서가 멈춰도 다른 문서는 안전하다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import subprocess

from .. import formats
from ..core import process


def spawn(app=None, path=None):
    args = []
    if app == formats.NEW_HWP:
        args.append("--hwp")
    elif app:
        args += ["--app", app]
    if path:
        args += ["--", os.path.abspath(path)]
    subprocess.Popen(process.command(*args), env=process.environment(), start_new_session=True)
