"""설정, 최근 문서, 데이터 폴더.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
WEB = ROOT / "hhwpeditor" / "web"
DOCUMENT_EXTENSIONS = ("hwp", "hwpx", "hml")
_MAX_RECENT = 10


def extension(path):
    return os.path.splitext(path)[1].lower().lstrip(".")


def folder(name=""):
    """설정 폴더. 편집 화면의 저장소도 이 아래에 둔다."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "hhwpeditor" / name


def load():
    try:
        value = json.loads((folder() / "settings.json").read_text("utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def update(**changes):
    """설정을 합쳐 쓴다. 쓰지 못해도 문서 작업은 계속한다."""
    path, settings = folder() / "settings.json", {**load(), **changes}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(f".{os.getpid()}.tmp")
        temp.write_text(json.dumps(settings, ensure_ascii=False, indent=1), "utf-8")
        temp.replace(path)
    except OSError:
        pass


def recent():
    saved = load().get("recent")
    return [p for p in saved if isinstance(p, str) and os.path.isfile(p)] if isinstance(saved, list) else []


def add_recent(path):
    path = os.path.abspath(path)
    update(recent=([path] + [p for p in recent() if p != path])[:_MAX_RECENT])
