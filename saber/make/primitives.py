"""points, curves, flats and solids to start from"""
from math import ceil, cos, pi, radians, sin, sqrt

import numpy as np

from ..core.again import is_round, off, shared
from ..core.flat import Flat, sides
from ..core.matrix import is_point, number, point
from ..core.shape import Shape, need
from ..core.solids import CrossSection, FillRule, Manifold
from .text import outline_of

__all__ = ['Point', 'Grid', 'Ring', 'Line', 'Arc', 'Circle', 'Spline', 'Disc', 'Rectangle', 'Square', 'Polygon',
           'RegularPolygon', 'Slot', 'Text', 'Sphere', 'Cube', 'RectangularPrism']


def radius_of(name, radius, **more):
    given = {key: value for key, value in dict(radius=radius, **more).items() if value is not None}
    if len(given) != 1:
        raise TypeError(f'{name} takes exactly one of radius, {", ".join(more)}, not {len(given)}')
    (key, value), = given.items()
    return number(value, key, 0) / (1 if key in ('radius', 'r') else 2)


def whole(x, name, least=1):
    if number(x, name) != int(x) or x < least:
        raise ValueError(f'{name} has to be a whole number from {least} up, not {x}')
    return int(x)


# ---------- 0D

def Point(x, y, z=0):
    return Shape([point((x, y, z))])


def Grid(nx, ny, dx, dy=None):
    nx, ny, dx = whole(nx, 'nx'), whole(ny, 'ny'), number(dx, 'dx')
    dy = dx if dy is None else number(dy, 'dy')
    return Shape([((i - (nx - 1) / 2) * dx, (j - (ny - 1) / 2) * dy, 0) for j in range(ny) for i in range(nx)])


def Ring(count, radius=None, *, r=None, diameter=None, d=None, start=0):
    r = radius_of('Ring', radius, r=r, diameter=diameter, d=d)
    count, start = whole(count, 'count'), radians(number(start, 'start'))
    return Shape([(r * cos(start + 2 * pi * i / count), r * sin(start + 2 * pi * i / count), 0) for i in range(count)])


# ---------- 1D

def curve(points):
    points = np.array(points)
    points = points[np.append(True, np.linalg.norm(np.diff(points, axis=0), axis=1) > 1e-9)]
    if len(points) < 2:
        raise ValueError('a line needs two different points')
    return Shape(curves=[points])


def one_by_one(name, points):
    if len(points) == 1 and isinstance(points[0], list):
        raise TypeError(f'{name} takes the points one by one: {name}(p, q, r), or {name}(*points)')
    return [point(p) for p in points]


def Line(*points, **how):
    if how and not points and not set(how) - set('xyz'):
        points = tuple(number(how.get(axis, 0), axis) for axis in 'xyz'),
    elif how:
        if points or set(how) - {'start', 'end'} or 'end' not in how:
            raise TypeError('Line(p), Line(p, q, ...), Line(start=p, end=q) or Line(z=5)')
        points = how.get('start', (0, 0, 0)), how['end']
    points = one_by_one('Line', points)
    return curve(points if len(points) > 1 else [np.zeros(3), *points])


def around(center, x, y, turn):
    """from center + x towards y. Both are as long as the radius"""
    count = max(2, ceil(turn / (2 * pi) * sides(np.linalg.norm(x)) - 1e-9))
    t = np.linspace(0, turn, count + 1)[:, None]
    return center + x * np.cos(t) + y * np.sin(t)


@is_round
def Arc(*points, **how):
    if points or 'mid' in how:
        points = dict(zip(('start', 'mid', 'end'), points), **how)
        if set(points) == {'start', 'mid', 'end'}:
            return arc_through(*(point(points[name]) for name in ('start', 'mid', 'end')))
    elif {'start', 'end'} < set(how) and len(set(how) & {'r', 'radius'}) == 1:
        how['r'] = number(how.pop('radius', how.get('r')), 'r', 0)
        if set(how) <= {'start', 'end', 'r', 'clockwise'} and is_point(how['start']) and is_point(how['end']):
            return arc_between(**how)
        if set(how) <= {'start', 'end', 'r', 'center'}:
            return arc_around(**how)
    raise TypeError('Arc(start, mid, end), Arc(start=p, end=q, r=5) or Arc(center=p, r=5, start=0, end=90) with angles')


def arc_through(a, b, c):
    u, v = b - a, c - a
    out = np.cross(u, v)
    if np.linalg.norm(out) <= 1e-9 * np.linalg.norm(u) * np.linalg.norm(v):
        raise ValueError('these three points lie on a straight line')
    center = a + (np.cross(out, u) * (v @ v) + np.cross(v, out) * (u @ u)) / (2 * out @ out)
    x = a - center
    y = np.cross(out / np.linalg.norm(out), x)
    points = around(center, x, y, np.arctan2((c - center) @ y, (c - center) @ x) % (2 * pi))
    points[0], points[-1] = a, c
    return curve(points)


def arc_between(start, end, r, clockwise=False):
    a, b = point(start), point(end)
    if a[2] != b[2]:
        raise ValueError('an arc between two points needs both at the same height. Through three points it can lie anywhere')
    way = b - a
    far = np.linalg.norm(way)
    if not 0 < far <= 2 * r * (1 + 1e-9):
        raise ValueError(f'start and end are {far:.4g} apart, which an arc with r={r:g} cannot join')
    side = -1 if clockwise else 1
    left = np.array((-way[1], way[0], 0)) / far * side
    x = -way / 2 - left * sqrt(max(0, r * r - far * far / 4))
    y = np.array((-x[1], x[0], 0)) * side
    points = around(a - x, x, y, 2 * np.arcsin(min(1, far / 2 / r)))
    points[0], points[-1] = a, b
    return curve(points)


def arc_around(start, end, r, center=(0, 0)):
    start, end = number(start, 'start'), number(end, 'end')
    if start == end:
        raise ValueError('start and end are the same angle')
    turn = 360 if abs(end - start) >= 360 else (end - start) % 360
    x = r * np.array((cos(radians(start)), sin(radians(start)), 0))
    points = around(point(center, 'center'), x, np.array((-x[1], x[0], 0)), radians(turn))
    if turn == 360:
        points[-1] = points[0]
    return curve(points)


@is_round
def Circle(radius=None, *, r=None, diameter=None, d=None):
    return arc_around(0, 360, radius_of('Circle', radius, r=r, diameter=diameter, d=d))


@is_round
def Spline(*points, closed=False):
    p = np.reshape(one_by_one('Spline', points), (-1, 3))
    if closed and len(p) > 1 and np.allclose(p[0], p[-1]):
        p = p[:-1]
    count = len(p)
    if count < 2 + closed:
        raise ValueError(f'this spline needs {2 + closed} points')
    if closed:
        p = np.concatenate([p, p[:1]])
    gap = np.sqrt(np.linalg.norm(np.diff(p, axis=0), axis=1))  # the root keeps it calm between points of uneven distance
    if gap.min() < 1e-6:
        raise ValueError('two neighboring points of this spline are the same')
    slope = np.diff(p, axis=0) / gap[:, None]
    # a cubic from each point to the next. Slope and bend go on smoothly, and at open ends the bend is 0
    ways, bends = np.eye(len(p)), np.zeros((len(p), 3))
    for i in range(0 if closed else 1, len(p) - 1):
        before = i - 1 if i else len(p) - 2
        ways[i] = 0
        ways[i, [before, i, i + 1]] = gap[i - 1], 2 * (gap[i - 1] + gap[i]), gap[i]
        bends[i] = 6 * (slope[i] - slope[i - 1])
    if closed:
        ways[-1, 0] = -1
    bend = np.linalg.solve(ways, bends)
    out = [p[:1]]
    for a, b, bend_a, bend_b, h in zip(p, p[1:], bend, bend[1:], gap):
        most = max(np.linalg.norm(bend_a), np.linalg.norm(bend_b)) * h * h
        t = np.linspace(0, 1, max(8, ceil(sqrt(most / 8 / off()))) + 1)[1:, None]
        s = 1 - t
        out.append(s * a + t * b + h * h / 6 * ((s ** 3 - s) * bend_a + (t ** 3 - t) * bend_b))
    return curve(np.concatenate(out))


# ---------- 2D

def flat(outline):
    return Shape(flats=[Flat(outline)])


@is_round
def Disc(radius=None, *, r=None, diameter=None, d=None):
    r = radius_of('Disc', radius, r=r, diameter=diameter, d=d)
    return disc(r)


@shared
def disc(r):
    return flat(CrossSection.circle(r, sides(r)))


def Rectangle(width, height):
    return flat(CrossSection.square((number(width, 'width', 0), number(height, 'height', 0)), True))


def Square(size):
    return Rectangle(size, size)


def Polygon(*points):
    if len(points) == 1 and isinstance(points[0], (list, tuple)) and not is_point(points[0]):
        points = points[0]
    corners = np.reshape([point(p, 'a corner') for p in points], (-1, 3))
    if len(corners) < 3:
        raise ValueError('a polygon needs three corners')
    if abs(corners[:, 2]).max() > 1e-9:
        raise ValueError('the corners of a polygon all have z = 0. @ and * put it elsewhere')
    x, y = corners[:, 0], corners[:, 1]
    area = (x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2
    outline = CrossSection([corners[::1 if area > 0 else -1, :2]], FillRule.NonZero)
    if outline.area() < 1e-9:
        raise ValueError('this polygon has no area')
    if abs(outline.area() - abs(area)) > 1e-6 * outline.area():
        raise ValueError('the outline of this polygon crosses itself')
    return flat(outline)


def RegularPolygon(sides, radius=None, *, r=None, diameter=None, d=None, flats=None):
    sides = whole(sides, 'sides', 3)
    r = radius_of('RegularPolygon', radius, r=r, diameter=diameter, d=d, flats=flats)
    return flat(CrossSection.circle(r if flats is None else r / cos(pi / sides), sides))


def Slot(line, width):
    return need(line, 'Slot', 1) * Disc(d=width)


@is_round
def Text(text, size, *, bold=False):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Text needs something to write')
    return flat(outline_of(text, number(size, 'size', 0), bold))


# ---------- 3D

@is_round
def Sphere(radius=None, *, r=None, diameter=None, d=None):
    r = radius_of('Sphere', radius, r=r, diameter=diameter, d=d)
    out = Shape(solids=[Manifold.sphere(r, 4 * ceil(0.4 * sides(r)))])  # its triangles lie deeper than the sides of a circle
    out.ball = r * np.eye(3), np.zeros(3)
    return out


def Cube(size):
    return RectangularPrism(size, size, size)


def RectangularPrism(x, y, z):
    return Shape(solids=[Manifold.cube((number(x, 'x', 0), number(y, 'y', 0), number(z, 'z', 0)), True)])
