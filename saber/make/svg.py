"""outlines and curves from the d of an SVG path"""
import re
from math import atan2, ceil, cos, pi, radians, sin, sqrt

import numpy as np

from ..core.again import is_round, off
from ..core.matrix import brief
from ..core.shape import Shape
from ..core.solids import CrossSection, FillRule
from .primitives import curve, flat

TAKES = dict(M=2, L=2, H=1, V=1, C=6, S=4, Q=4, T=2, A=7, Z=0)  # numbers after each command
SKIP = re.compile(r'\s*,?\s*')
NUMBER = re.compile(r'[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?')


def wrong(what, d, at):
    return ValueError(f'SVGPath: {what} at position {at}: {d[max(0, at - 12):at]!r} then {d[at:at + 12]!r}')


def commands(d):
    """(letter, its numbers, where it stands), with a letter for every repeat"""
    at, letter = SKIP.match(d).end(), None
    while at < len(d):
        start = at
        if d[at].isalpha():
            letter, at = d[at], at + 1
            if letter.upper() not in TAKES:
                raise wrong(f'there is no command {letter!r}', d, start)
        elif letter is None or letter in 'Zz':
            raise wrong('a command is missing', d, at)
        numbers = []
        for i in range(TAKES[letter.upper()]):
            at = SKIP.match(d, at).end()
            flag = letter in 'Aa' and i in (3, 4)  # one digit, which need not stand apart from what follows
            found = re.compile('[01]').match(d, at) if flag else NUMBER.match(d, at)
            if not found:
                raise wrong(f'{letter} needs {"0 or 1" if flag else "a number"}', d, at)
            numbers.append(float(found[0]))
            at = found.end()
        yield letter, numbers, start
        letter = {'M': 'L', 'm': 'l'}.get(letter, letter)
        at = SKIP.match(d, at).end()


def thinned(dense, tolerance):
    """as few of these points as keep all of them within tolerance of the line through those"""
    def reaches(i, j):
        way = dense[j] - dense[i]
        rest = dense[i:j] - dense[i]
        along = np.clip(rest @ way / max(way @ way, 1e-30), 0, 1)
        return (((rest - along[:, None] * way) ** 2).sum(1) <= tolerance ** 2).all()

    keep = [0]
    while keep[-1] < len(dense) - 1:
        low, high, step = keep[-1] + 1, len(dense), 1  # low reaches, high does not
        while low + step < high and reaches(keep[-1], low + step):
            low, step = low + step, 2 * step
        high = min(high, low + step)
        while high - low > 1:
            middle = (low + high) // 2
            low, high = (middle, high) if reaches(keep[-1], middle) else (low, middle)
        keep.append(low)
    return dense[keep]


def bezier(*control):
    """the points after the first, at most off() from the curve"""
    p = np.array(control)
    bend = np.linalg.norm(np.diff(p, 2, axis=0), axis=1).max() * len(p[1:]) * (len(p) - 2)
    count = max(1, ceil(sqrt(bend / 8 / (off() / 20))))  # so many are 20 times as close as needed
    t = np.linspace(0, 1, count + 1)[:, None, None]
    while p.shape[-2] > 1:  # de Casteljau, at all t at once
        p = p[..., :-1, :] * (1 - t) + p[..., 1:, :] * t
    return thinned(p[:, 0], 0.95 * off())[1:]


def arc(a, rx, ry, turn, large, sweep, b):
    """the same for an arc, worked out as in the SVG standard, appendix B.2"""
    rx, ry, turn = abs(rx), abs(ry), radians(turn)
    if not rx or not ry:
        return b[None]
    if np.array_equal(a, b):
        return np.empty((0, 2))
    axes = np.array([(cos(turn), sin(turn)), (-sin(turn), cos(turn))])
    x, y = axes @ (a - b) / 2 / (rx, ry)
    far = x * x + y * y
    if far > 1:  # too small to reach: they are made larger
        rx, ry, x, y, far = rx * sqrt(far), ry * sqrt(far), x / sqrt(far), y / sqrt(far), 1
    side = sqrt(max(0, 1 / far - 1)) * (-1 if large == sweep else 1)
    cx, cy = side * y, -side * x
    start, end = atan2(y - cy, x - cx), atan2(-y - cy, -x - cx)
    angle = (end - start) % (2 * pi) - (0 if sweep else 2 * pi)
    count = max(1, ceil(abs(angle) / sqrt(8 * off() / 20 / max(rx, ry))))
    t = start + np.linspace(0, angle, count + 1)
    points = (a + b) / 2 + np.column_stack([rx * (cx + np.cos(t)), ry * (cy + np.sin(t))]) @ axes
    points[0], points[-1] = a, b
    return thinned(points, 0.95 * off())[1:]


def subpaths(d):
    """[where it starts in d, its points, whether it ends with Z]"""
    out, now, start, control, before = [], np.zeros(2), np.zeros(2), None, ''
    for letter, n, at in commands(d):
        kind = letter.upper()
        if not before and kind != 'M':
            raise wrong('a path starts with M', d, at)
        base = now if letter.islower() else np.zeros(2)
        if kind == 'H':
            n, kind = [n[0], now[1] - base[1]], 'L'
        elif kind == 'V':
            n, kind = [now[0] - base[0], n[0]], 'L'
        p = [base + n[i:i + 2] for i in range(0, len(n) - 1, 2)] if kind != 'A' else [base + n[5:]]
        if kind == 'M':
            now = start = p[0]
            out.append([at, [now], False])
        elif kind == 'Z':
            out[-1][2], now = True, start
        else:
            if before == 'Z':  # goes on from where the last one started
                out.append([at, [now], False])
            if kind in 'ST':  # the control point before, mirrored
                p.insert(0, 2 * now - control if before in {'S': 'CS', 'T': 'QT'}[kind] else now)
            if kind == 'A':
                out[-1][1].extend(arc(now, *n[:5], p[0]))
            elif kind == 'L':
                out[-1][1].append(p[0])
            else:
                out[-1][1].extend(bezier(now, *p))
            control, now = (p[-2] if len(p) > 1 else None), p[-1]
        before = letter.upper()
    return out


@is_round
def SVGPath(d):
    if not isinstance(d, str):
        raise TypeError(f'SVGPath takes the d of a path as a string, not {brief.repr(d)}')
    parts, ends = [], set()
    for at, points, closed in subpaths(d):
        points = np.array(points) * (1, -1)  # y goes down in SVG and up here
        points = points[np.append(True, np.linalg.norm(np.diff(points, axis=0), axis=1) > 1e-9)]
        if len(points) < 2:
            continue  # SVG draws nothing for it
        ends.add(closed or np.linalg.norm(points[0] - points[-1]) < 1e-6)
        if len(ends) > 1:
            raise wrong('some parts are closed and some are not (Z closes one)', d, at)
        parts.append(points)
    if not parts:
        raise ValueError(f'SVGPath: nothing is drawn by {d[:40]!r}')
    if not ends.pop():
        return Shape(curves=[curve(np.pad(points, ((0, 0), (0, 1)))).curves[0] for points in parts])
    outline = CrossSection(parts, FillRule.NonZero)
    if outline.area() < 1e-9:
        raise ValueError(f'SVGPath: {d[:40]!r} is closed but has no area')
    return flat(outline)
