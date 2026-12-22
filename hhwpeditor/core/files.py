"""파일을 안전하게 바꿔 쓰는 도구.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import os
import tempfile


def write_atomically(path, data):
    """같은 폴더의 임시 파일에 다 쓴 뒤 바꿔치기한다. 바로 가기(심볼릭 링크)는 가리키는 파일을 바꾼다."""
    path = os.path.realpath(path)
    mode = os.stat(path).st_mode if os.path.exists(path) else 0o666 & ~_umask()
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(path), prefix=".hhwpeditor-", delete=False) as file:
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            os.chmod(file.name, mode & 0o777)
            os.replace(file.name, path)
        except OSError:
            os.unlink(file.name)
            raise


def _umask():
    value = os.umask(0)
    os.umask(value)
    return value
