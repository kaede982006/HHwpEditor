"""설치된 글꼴 목록. fontconfig의 fc-list에 묻는다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import subprocess

_FORMAT = "%{family}\t%{postscriptname}\t%{slant}\t%{weight}\t%{file}\n"
# fontconfig 굵기 → CSS 굵기
_WEIGHTS = ((0, 100), (40, 200), (50, 300), (80, 400), (100, 500), (180, 600), (200, 700), (205, 800), (210, 900))


def installed():
    try:
        output = subprocess.run(["fc-list", "--format", _FORMAT], check=True, timeout=20,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    entries = []
    for line in output.decode("utf-8", "replace").splitlines():
        families, name, slant, weight, path = line.split("\t")
        style = "normal" if slant in ("", "0") else "italic"
        entries += [{"family": family, "postScriptName": name, "style": style, "weight": _css_weight(weight),
                     "sourceKind": "system-installed", "path": path}
                    for family in dict.fromkeys(families.split(",")) if family]
    return entries


def _css_weight(value):
    try:
        number = float(value)
    except ValueError:  # 가변 글꼴은 [40 210]처럼 범위를 준다
        return 400
    return min(_WEIGHTS, key=lambda pair: abs(pair[0] - number))[1]
