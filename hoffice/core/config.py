"""사용자 설정과 최근 문서.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("HOFFICE_DATA", ROOT / "data"))
_MAX_RECENT = 20


def _config_file():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "hoffice" / "settings.json"


def load():
    try:
        value = json.loads(_config_file().read_text("utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def update(**changes):
    """설정을 합쳐 쓴다. 다른 창이 동시에 읽어도 반쯤 쓴 파일을 보지 않는다."""
    path, settings = _config_file(), load()
    settings.update(changes)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(f".{os.getpid()}.tmp")
        temp.write_text(json.dumps(settings, ensure_ascii=False, indent=1), "utf-8")
        temp.replace(path)
    except OSError:
        pass  # 설정을 못 써도 문서 작업은 계속되어야 한다


def recent():
    return [p for p in load().get("recent", []) if isinstance(p, str) and os.path.exists(p)]


def add_recent(path):
    path = os.path.abspath(path)
    update(recent=([path] + [p for p in recent() if p != path])[:_MAX_RECENT])
