"""points, curves, flats and solids to start from"""
from math import cos, isfinite, pi, radians, sin

from ..core import shape as state
from ..core.matrix import brief, dot, hypot, is_number, is_point, number, point
from ..core.shape import Shape, need, points_shape
from .font import font_file
from .svg import SAME

__all__ = ['Point', 'Grid', 'Ring', 'Line', 'Arc', 'Circle', 'Spline', 'Curve', 'Disc', 'Rectangle', 'Square', 'Polygon',
           'RegularPolygon', 'Slot', 'Text', 'Sphere', 'Cylinder', 'Cube', 'RectangularPrism', 'Thread']


def radius_of(name, radius, zero=False, **more):
    given = {key: value for key, value in dict(radius=radius, **more).items() if value is not None}
    if len(given) != 1:
        raise TypeError(f'{name} takes exactly one of radius, {", ".join(more)}, not {len(given)}')
    (key, value), = given.items()
    least = None if zero and number(value, key) == 0 else 0
    return number(value, key, least) / (1 if key[0] == 'r' else 2)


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

def apart(a, b):
    return hypot(*(x - y for x, y in zip(a, b)))


def from_chord(x, p, q):
    """how far x is from the straight piece from p to q"""
    way = [b - a for a, b in zip(p, q)]
    long = dot(way, way)
    along = min(1, max(0, dot([b - a for a, b in zip(p, x)], way) / long)) if long else 0
    return apart(x, [a + along * w for a, w in zip(p, way)])


def Curve(f, start=0, end=1):
    if not callable(f):
        raise TypeError(f'Curve takes a function f(t) first, not {brief(f)}')
    start, end = number(start, 'start'), number(end, 'end')
    if start == end:
        raise ValueError(f'Curve: start and end are both {start:g}, so there is nothing between them')

    def at(t):
        p = f(t)
        if not (isinstance(p, (tuple, list)) and len(p) in (2, 3) and all(map(is_number, p))):
            raise TypeError(f'Curve: f(t) has to give 2 or 3 numbers, but f({t:g}) gives {brief(p)}')
        if not all(map(isfinite, p)):
            raise ValueError(f'Curve: f({t:g}) gives {brief(p)}')
        return float(p[0]), float(p[1]), float(p[2]) if len(p) == 3 else 0.0

    # a piece of t is halved until the curve stays close to the straight line between its ends. 8 pieces to begin with and
    # looks at three uneven places, not only the middle: else an S or a whole turn can hide
    ends = [start + (end - start) * k / 8 for k in range(8)] + [end]
    at_ends = [at(t) for t in ends]
    out = [at_ends[0]]
    todo = [(ends[k], at_ends[k], ends[k + 1], at_ends[k + 1], 0) for k in range(7, -1, -1)]
    while todo:
        a, p, b, q, depth = todo.pop()
        inner = [a + (b - a) * share for share in (0.2764, 0.5, 0.7236)]
        seen = [at(t) for t in inner]
        steps = [p, *seen, q]
        bent = max(from_chord(x, p, q) for x in seen) > 0.8 * state.off  # it may be a little further in between
        # where f jumps, one step stays nearly all of the way however small the piece gets
        torn = apart(p, q) > state.off and max(map(apart, steps, steps[1:])) > 0.75 * apart(p, q)
        if not bent and not torn:
            out.append(q)
        elif depth == 24:
            raise ValueError(f'Curve: f jumps at t = {a:g}')
        elif len(out) > 100000:
            raise ValueError(f'Curve: more than 100,000 points by t = {a:g}. f wiggles too much, or precision is too fine')
        else:
            todo.append((inner[1], seen[1], b, q, depth + 1))
            todo.append((a, p, inner[1], seen[1], depth + 1))
    if apart(out[0], out[-1]) <= SAME:
        out[-1] = out[0]  # closed exactly
    return Shape('line', numbers=[x for p in out for x in p])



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


def Cylinder(*by_place, h=None, r=None, d=None, r2=None, d2=None, radius=None, diameter=None, height=None):
    if by_place:
        raise TypeError('Cylinder takes them by name, as Cylinder(h=10, r=5): programs differ in what comes first')
    if (h is None) == (height is None):
        raise TypeError('Cylinder takes exactly one of h, height')
    h = number(height if h is None else h, 'h')
    if h < 0:
        raise ValueError(f'h has to be more than 0, not {h:g}. To go down, move it: Cylinder(h={-h:g}, ...) * (0, 0, {h:g})')
    h = number(h, 'h', 0)
    r = radius_of('Cylinder', radius, True, r=r, diameter=diameter, d=d)
    if r2 is not None and d2 is not None:
        raise TypeError('Cylinder takes one of r2, d2, not both')
    r2 = r if r2 is None and d2 is None else radius_of('Cylinder', None, True, r2=r2, d2=d2)
    if r == 0 and r2 == 0:
        raise ValueError('a Cylinder cannot be a point at both ends: r or r2 has to be more than 0')
    if r != r2:
        return Shape('cone', numbers=[r, r2, h])
    return Disc(r=r) * Line(z=h)  # this way it is a column, which is fast to add and cut


def Cube(size):
    return RectangularPrism(size, size, size)


def RectangularPrism(x, y, z):
    return Shape('box', numbers=[number(x, 'x', 0), number(y, 'y', 0), number(z, 'z', 0)])


def Thread(radius=None, *, r=None, diameter=None, d=None, pitch, length):
    radius = radius_of('Thread', radius, r=r, diameter=diameter, d=d)
    return Shape('thread', numbers=[radius, number(pitch, 'pitch', 0), number(length, 'length', 0)])
