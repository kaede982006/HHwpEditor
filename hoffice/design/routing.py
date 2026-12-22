"""연결선 경로 계산.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import math

from . import shapes

_STUB = 20  # 도형에서 나와 처음 꺾일 때까지의 길이
_SIDES = {(0.5, 0): (0, -1), (1, 0.5): (1, 0), (0.5, 1): (0, 1), (0, 0.5): (-1, 0)}
PORTS = tuple(_SIDES)


def rotate(x, y, cx, cy, degrees):
    if not degrees:
        return x, y
    a = math.radians(degrees)
    dx, dy = x - cx, y - cy
    return cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)


def port_point(node, port):
    x, y = node.x + node.w * port[0], node.y + node.h * port[1]
    return rotate(x, y, *node.center, node.rotation)


def _port_direction(node, port):
    """연결점에서 바깥으로 나가는 방향. 가장 가까운 변의 법선이다."""
    fx, fy = port
    side = min(_SIDES, key=lambda s: abs(fx - s[0]) + abs(fy - s[1]) if port in _SIDES
               else {(0.5, 0): fy, (0.5, 1): 1 - fy, (0, 0.5): fx, (1, 0.5): 1 - fx}[s])
    dx, dy = _SIDES[side]
    dx, dy = rotate(dx, dy, 0, 0, node.rotation)
    return (round(dx), 0) if abs(dx) >= abs(dy) else (0, round(dy))


def _nearest_port(node, target):
    return min(PORTS, key=lambda p: math.dist(port_point(node, p), target))


def border_point(node, target):
    """도형 가운데에서 target으로 그은 선이 도형 둘레와 만나는 점."""
    cx, cy = node.center
    tx, ty = rotate(*target, cx, cy, -node.rotation)
    dx, dy = tx - cx, ty - cy
    if not dx and not dy:
        return cx, cy
    rx, ry = node.w / 2 or 0.5, node.h / 2 or 0.5
    shape = shapes.get(node.shape)
    if shape.ellipse:
        ratio = 1 / math.hypot(dx / rx, dy / ry)
    elif shape.diamond:
        ratio = 1 / (abs(dx) / rx + abs(dy) / ry)
    else:
        ratio = 1 / max(abs(dx) / rx, abs(dy) / ry)
    return rotate(cx + dx * ratio, cy + dy * ratio, cx, cy, node.rotation)


def path(page, edge):
    """그릴 점들의 목록 (시작과 끝 포함)."""
    source, target = page.find(edge.start.node), page.find(edge.end.node)
    anchors = [edge.start, edge.end]
    rough = [port_point(n, e.port) if n and e.port else n.center if n else (e.x, e.y)
             for n, e in zip((source, target), anchors)]
    if edge.routing != "orthogonal":
        toward = (edge.points[0] if edge.points else rough[1],
                  edge.points[-1] if edge.points else rough[0])
        first, last = (
            rough[i] if not node or anchors[i].port else border_point(node, toward[i])
            for i, node in enumerate((source, target)))
        return [first, *edge.points, last]
    ends = []
    for i, node in enumerate((source, target)):
        if not node:
            ends.append((rough[i], None))
            continue
        aim = (edge.points[0 if i == 0 else -1] if edge.points else rough[1 - i])
        port = anchors[i].port or _nearest_port(node, aim)
        ends.append((port_point(node, port), _port_direction(node, port)))
    return _simplify(_orthogonal(*ends[0], *ends[1], edge.points))


def _orthogonal(start, out, end, back, waypoints):
    first = _step(start, out)
    final = _step(end, back)
    points, horizontal = [start, first], bool(out and out[0])
    for x, y in [*waypoints, final]:
        px, py = points[-1]
        if abs(px - x) > 0.5 and abs(py - y) > 0.5:
            if not waypoints:
                points += _connect((px, py), out, (x, y), back)
            else:
                points.append((x, py) if horizontal else (px, y))
        points.append((x, y))
        horizontal = abs(points[-1][1] - points[-2][1]) < 0.5
    return [*points, end]


def _step(point, direction):
    if not direction:
        return point
    return point[0] + direction[0] * _STUB, point[1] + direction[1] * _STUB


def _connect(a, out, b, back):
    """두 짧은 다리 끝을 직각으로 잇는 중간 점들."""
    (ax, ay), (bx, by) = a, b
    out, back = out or _facing(a, b), back or _facing(b, a)
    if out[0] and back[0]:
        if (bx - ax) * out[0] >= 0 and out[0] != back[0]:
            middle = (ax + bx) / 2
            return [(middle, ay), (middle, by)]
        if out[0] == back[0]:
            edge = max(ax, bx) if out[0] > 0 else min(ax, bx)
            return [(edge, ay), (edge, by)]
        middle = (ay + by) / 2
        return [(ax, middle), (bx, middle)]
    if out[1] and back[1]:
        flipped = _connect((ay, ax), (out[1], 0), (by, bx), (back[1], 0))
        return [(x, y) for y, x in flipped]
    if out[0]:
        ahead = (bx - ax) * out[0] >= 0
        return [(bx, ay)] if ahead else [(ax, by)]
    ahead = (by - ay) * out[1] >= 0
    return [(ax, by)] if ahead else [(bx, ay)]


def _facing(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) >= abs(dy):
        return (1 if dx >= 0 else -1), 0
    return 0, (1 if dy >= 0 else -1)


def _simplify(points):
    """같은 자리의 점과 한 직선 위의 중간 점을 없앤다."""
    result = []
    for point in points:
        if result and math.dist(result[-1], point) < 0.5:
            continue
        while len(result) >= 2 and _collinear(result[-2], result[-1], point):
            result.pop()
        result.append(point)
    return result if len(result) > 1 else [points[0], points[-1]]


def _collinear(a, b, c):
    cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    ahead = (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])
    return abs(cross) < 0.5 and ahead >= 0


def length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def midpoint(points):
    """경로 길이의 한가운데 점과 그 자리의 방향(라디안)."""
    remaining = length(points) / 2
    for a, b in zip(points, points[1:]):
        step = math.dist(a, b)
        if step and step >= remaining:
            t = remaining / step
            angle = math.atan2(b[1] - a[1], b[0] - a[0])
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), angle
        remaining -= step
    return points[0], 0.0


def distance(points, x, y):
    """점 (x, y)에서 경로까지의 최단 거리."""
    best = math.inf
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        dx, dy = bx - ax, by - ay
        size = dx * dx + dy * dy
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / size)) if size else 0
        best = min(best, math.dist((x, y), (ax + dx * t, ay + dy * t)))
    return best
