"""points, curves, flats and solids to start from"""
from math import cos, pi, radians, sin

from ..core.matrix import is_point, number, point
from ..core.shape import Shape, need, points_shape
from .font import font_file

__all__ = ['Point', 'Grid', 'Ring', 'Line', 'Arc', 'Circle', 'Spline', 'Disc', 'Rectangle', 'Square', 'Polygon',
           'RegularPolygon', 'Slot', 'Text', 'Sphere', 'Cube', 'RectangularPrism', 'Thread']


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
    return points_shape([point((x, y, z))])


def Grid(nx, ny, dx, dy=None):
    nx, ny, dx = whole(nx, 'nx'), whole(ny, 'ny'), number(dx, 'dx')
    dy = dx if dy is None else number(dy, 'dy')
    return points_shape([((i - (nx - 1) / 2) * dx, (j - (ny - 1) / 2) * dy, 0) for j in range(ny) for i in range(nx)])


def Ring(count, radius=None, *, r=None, diameter=None, d=None, start=0):
    r = radius_of('Ring', radius, r=r, diameter=diameter, d=d)
    count, start = whole(count, 'count'), radians(number(start, 'start'))
    return points_shape([(r * cos(start + 2 * pi * i / count), r * sin(start + 2 * pi * i / count), 0) for i in range(count)])


# ---------- 1D

def one_by_one(name, points):
    if len(points) == 1 and isinstance(points[0], list):
        raise TypeError(f'{name} takes the points one by one: {name}(p, q, r), or {name}(*points)')
    return [x for p in points for x in point(p)]


def Line(*points, **how):
    if how and not points and not set(how) - set('xyz'):
        points = tuple(number(how.get(axis, 0), axis) for axis in 'xyz'),
    elif how:
        if points or set(how) - {'start', 'end'} or 'end' not in how:
            raise TypeError('Line(p), Line(p, q, ...), Line(start=p, end=q) or Line(z=5)')
        points = how.get('start', (0, 0, 0)), how['end']
    points = one_by_one('Line', points)
    return Shape('line', numbers=points if len(points) > 3 else [0, 0, 0, *points])


def Arc(*points, **how):
    if points or 'mid' in how:
        points = dict(zip(('start', 'mid', 'end'), points), **how)
        if set(points) == {'start', 'mid', 'end'}:
            return Shape('arc through', numbers=[x for name in ('start', 'mid', 'end') for x in point(points[name])])
    elif {'start', 'end'} < set(how) and len(set(how) & {'r', 'radius'}) == 1:
        start, end, r = how['start'], how['end'], number(how.pop('radius', how.get('r')), 'r', 0)
        more = set(how) - {'start', 'end', 'r'}
        if more <= {'clockwise'} and is_point(start) and is_point(end):
            return Shape('arc between', numbers=[*point(start), *point(end), r, -1 if how.get('clockwise') else 1])
        if more <= {'center'}:
            return arc_around(number(start, 'start'), number(end, 'end'), r, point(how.get('center', (0, 0)), 'center'))
    raise TypeError('Arc(start, mid, end), Arc(start=p, end=q, r=5) or Arc(center=p, r=5, start=0, end=90) with angles')


def arc_around(start, end, r, center=(0, 0, 0)):
    if start == end:
        raise ValueError('start and end are the same angle')
    turn = 360 if abs(end - start) >= 360 else (end - start) % 360
    return Shape('arc around', numbers=[*center, r, start, turn])


def Circle(radius=None, *, r=None, diameter=None, d=None):
    return arc_around(0, 360, radius_of('Circle', radius, r=r, diameter=diameter, d=d))


def Spline(*points, closed=False):
    if closed and len(points) > 1 and point(points[0]) == point(points[-1]):
        points = points[:-1]
    if len(points) < 2 + closed:
        raise ValueError(f'this spline needs {2 + closed} points')
    return Shape('spline', numbers=[closed, *one_by_one('Spline', points)])


# ---------- 2D

def Disc(radius=None, *, r=None, diameter=None, d=None):
    return Shape('disc', numbers=[radius_of('Disc', radius, r=r, diameter=diameter, d=d)])


def Rectangle(width, height):
    return Shape('rectangle', numbers=[number(width, 'width', 0), number(height, 'height', 0)])


def Square(size):
    return Rectangle(size, size)


def Polygon(*points):
    if len(points) == 1 and isinstance(points[0], (list, tuple)) and not is_point(points[0]):
        points = points[0]
    return Shape('polygon', numbers=[x for p in points for x in point(p, 'a corner')])


def RegularPolygon(sides, radius=None, *, r=None, diameter=None, d=None, flats=None):
    sides = whole(sides, 'sides', 3)
    r = radius_of('RegularPolygon', radius, r=r, diameter=diameter, d=d, flats=flats)
    return Shape('regular polygon', numbers=[r if flats is None else r / cos(pi / sides), sides])


def Slot(line, width):
    return Shape('slot line', [need(line, 'Slot')]) * Disc(d=width)


def Text(text, size, *, bold=False):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Text needs something to write')
    return Shape('text', numbers=[number(size, 'size', 0)], text=text, font=font_file(bool(bold)))


# ---------- 3D

def Sphere(radius=None, *, r=None, diameter=None, d=None):
    return Shape('sphere', numbers=[radius_of('Sphere', radius, r=r, diameter=diameter, d=d)])


def Cube(size):
    return RectangularPrism(size, size, size)


def RectangularPrism(x, y, z):
    return Shape('box', numbers=[number(x, 'x', 0), number(y, 'y', 0), number(z, 'z', 0)])


def Thread(radius=None, *, r=None, diameter=None, d=None, pitch, length):
    radius = radius_of('Thread', radius, r=r, diameter=diameter, d=d)
    return Shape('thread', numbers=[radius, number(pitch, 'pitch', 0), number(length, 'length', 0)])
