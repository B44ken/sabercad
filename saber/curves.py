"""lists of shapes with build123d's selectors, and edges and wires that know exactly what they are"""
from math import acos, atan2, ceil, copysign, cos, pi, radians, sin, sqrt, tan

import numpy as np

from .space import (Known, TOLERANCE, AngularDirection, Axis, BoundBox, GeomType, LengthMode, Location, Plane, SortBy, Unsupported,
                    Vector, any_x)

TIE = 1e-6


def steps(radius, angle):
    """how many straight pieces an arc is cut into. whole circles get a multiple of four, so that the box around them is right,
    and short arcs some more, like OCC's"""
    count = ceil((64 if abs(radius) <= 2 else 128) * abs(angle) / (2 * pi) - 1e-9)
    return count if count > 12 else count + 2


def flatten(things):
    """numbers and points in any nesting, as a list of points"""
    if isinstance(things, Vector):
        return [things]
    things = list(things)
    if things and all(isinstance(thing, (int, float, np.number)) for thing in things):
        return [Vector(things)]
    return [point for thing in things for point in flatten(thing)]


def distance(point, triangles):
    """from a point to the nearest place on some triangles, which can also be lines"""
    a, b, c = np.moveaxis(np.asarray(triangles, float), 1, 0)
    point = np.array([*point])
    normal = np.cross(b - a, c - a)
    size = np.linalg.norm(normal, axis=1)
    inside, best = size > 1e-12, np.inf
    for one, two in ((a, b), (b, c), (c, a)):
        way = two - one
        at = np.clip(((point - one) * way).sum(1) / np.maximum((way * way).sum(1), 1e-30), 0, 1)
        best = min(best, np.linalg.norm(point - one - way * at[:, None], axis=1).min())
        inside &= (np.cross(way, point - one) * normal).sum(1) >= 0
    if inside.any():
        best = min(best, np.abs(((point - a) * normal).sum(1)[inside] / size[inside]).min())
    return float(best)


def new_in(things, *before):
    """what is not a part of anything in the lists from before, for Select.LAST and NEW"""
    before = [old for things_before in before for old in things_before]

    def part_of(thing, old):
        if isinstance(thing, Vector):
            return thing == old
        if isinstance(thing, Edge):
            return thing.geom_type == old.geom_type and old.holds(thing.spot(0.5))
        return thing.surface.same(old.surface)
    return ShapeList(thing for thing in things if not any(part_of(thing, old) for old in before))


class ShapeList(Known, list):
    """faces, edges or corners"""

    def __getitem__(self, key):
        found = super().__getitem__(key)
        return ShapeList(found) if isinstance(key, slice) else found

    first = property(lambda self: self[0])
    last = property(lambda self: self[-1])

    def __add__(self, other):
        return ShapeList([*self, *(other if isinstance(other, (list, tuple)) else [other])])

    __gt__ = lambda self, by: self.sort_by(by)
    __lt__ = lambda self, by: self.sort_by(by, reverse=True)
    __rshift__ = lambda self, by: self.group_by(by)[-1]
    __lshift__ = lambda self, by: self.group_by(by)[0]
    __or__ = lambda self, by: self.filter_by(by)

    def filter_by(self, by, reverse=False, tolerance=1e-5):
        if isinstance(by, GeomType):
            test = lambda item: item.geom_type == by
        elif isinstance(by, (Axis, Plane)):
            way = by.direction if isinstance(by, Axis) else by.z_dir
            flat = isinstance(by, Plane)
            test = lambda item: item._runs_along(way, flat, radians(tolerance))
        elif isinstance(by, property):
            test = by.fget
        elif callable(by):
            test = by
        else:
            raise Unsupported(f'filter_by({by})')
        return ShapeList(item for item in self if bool(test(item)) != reverse)

    def filter_by_position(self, axis, minimum, maximum, inclusive=(True, True)):
        def inside(item):
            at = axis.along(item.center())
            low, high = (TIE if included else -TIE for included in inclusive)
            return minimum - low < at < maximum + high
        return ShapeList(item for item in self if inside(item)).sort_by(axis)

    @staticmethod
    def _key(by):
        if isinstance(by, Axis):
            return lambda item: by.along(item.center())
        if isinstance(by, SortBy):
            return {SortBy.LENGTH: lambda item: item.length, SortBy.RADIUS: lambda item: item.radius,
                    SortBy.AREA: lambda item: item.area, SortBy.VOLUME: lambda item: item.volume,
                    SortBy.DISTANCE: lambda item: item.center().length}[by]
        if isinstance(by, property):
            return by.fget
        if callable(by):
            return by
        raise Unsupported(f'sorting by {type(by).__name__}')

    def sort_by(self, by=Axis.Z, reverse=False):
        return ShapeList(sorted(self, key=self._key(by), reverse=reverse))

    def sort_by_distance(self, other, reverse=False):
        if not isinstance(other, (tuple, list, Vector)):
            raise Unsupported('sorting by the distance to a shape')
        other = Vector(other)

        def away(item):
            if isinstance(item, Vector):
                return (item - other).length
            if isinstance(item, Edge):
                line = item.polyline()
                return distance(other, np.stack([line[:-1], line[1:], line[1:]], 1))
            return distance(other, item._points().reshape(-1, 3, 3))
        return self.sort_by(away, reverse)

    def group_by(self, by=Axis.Z, reverse=False, tol_digits=6):
        key, groups = self._key(by), {}
        for item in self:
            value = key(item)
            groups.setdefault(round(value, tol_digits) + 0.0 if isinstance(value, (float, np.floating)) else value, []).append(item)
        keys = sorted(groups, reverse=reverse)
        return Groups([ShapeList(groups[key]) for key in keys], keys)

    def _all(self, what):
        return ShapeList(part for item in self for part in getattr(item, what)())

    def _one(self, what):
        found = self._all(what)
        if len(found) != 1:
            raise ValueError(f'expected one of {what}, found {len(found)}')
        return found[0]

    vertices = lambda self: self._all('vertices')
    edges = lambda self: self._all('edges')
    wires = lambda self: self._all('wires')
    faces = lambda self: self._all('faces')
    solids = lambda self: self._all('solids')
    vertex = lambda self: self._one('vertices')
    edge = lambda self: self._one('edges')
    wire = lambda self: self._one('wires')
    face = lambda self: self._one('faces')
    solid = lambda self: self._one('solids')


class Groups(Known, list):
    """lists of what has the same key"""

    def __init__(self, groups, keys):
        super().__init__(groups)
        self.keys = keys

    def group(self, key):
        for own, group in zip(self.keys, self):
            if own == key or isinstance(own, float) and abs(own - key) < TIE:
                return group
        raise KeyError(key)


class Vertex(Vector):
    """a corner. `owner` is the shape it is on"""
    __slots__ = ('owner',)

    def __init__(self, *args, owner=None):
        super().__init__(*args)
        self.owner = owner

    vertices = lambda self: ShapeList([self])
    edges = faces = lambda self: ShapeList()


class Edge(Known):
    """a line from a to b, an arc of a circle or ellipse `middle + x cos + y sin` between two angles (x and y hold the radii), or
    a run of bezier pieces and where each starts, from 0 to 1.
    `on`: the faces it lies between, for the edge of a solid"""
    owner = role = points = _keys = _table = None
    on = ()
    bend = None  # above 0 if the edge sticks out of its solid, below in an inside corner, see rounds.py

    def __init__(self, geom_type, data):
        self.geom_type, self.data = geom_type, data

    # making them

    @classmethod
    def make_circle(cls, radius, plane=Plane.XY, start_angle=360.0, end_angle=360.0, angular_direction=AngularDirection.COUNTER_CLOCKWISE):
        return Edge._arc(GeomType.CIRCLE, plane, radius, radius, start_angle, end_angle, angular_direction)

    @classmethod
    def make_ellipse(cls, x_radius, y_radius, plane=Plane.XY, start_angle=360.0, end_angle=360.0,
                     angular_direction=AngularDirection.COUNTER_CLOCKWISE):
        if start_angle == end_angle and y_radius > x_radius:
            start_angle = end_angle = 90.0  # a whole one starts at its longer radius
        return Edge._arc(GeomType.ELLIPSE, plane, x_radius, y_radius, start_angle, end_angle, angular_direction)

    @classmethod
    def _arc(cls, kind, plane, x_radius, y_radius, first, last, direction):
        if min(x_radius, y_radius) <= 0:
            raise ValueError('an arc needs a radius above 0')
        size = radians((last - first) % 360 or 360)
        if direction == AngularDirection.CLOCKWISE and first != last:
            size -= 2 * pi
        if size == 0:
            raise ValueError('an arc needs a size')
        return Edge(kind, (plane.origin, plane.x_dir * x_radius, plane.y_dir * y_radius, radians(first), radians(first) + size))

    @classmethod
    def make_spline(cls, points, tangents=None, periodic=False, scale=True):
        """the cubic curve through the points whose second derivative is the same on both sides of each, like OCC's"""
        points = np.array([[*Vector(point)] for point in points])
        if periodic:
            if tangents or len(points) < 3:
                raise Unsupported('a periodic spline with tangents or of two points')
            points = np.concatenate([points, points[:1]])
        at = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        if np.diff(at).min() < 1e-6:
            raise ValueError('a spline needs points that are apart')

        def slope(which, where):
            """the derivative of the one polynomial through some of the points"""
            return np.polyfit(at[which] - where, points[which], len(at[which]) - 1)[-2]
        count, gap = len(points), np.diff(at)
        rise = np.diff(points, axis=0) / gap[:, None]
        matrix, wanted = np.eye(count), np.zeros_like(points)  # for the slopes at the points
        for i in range(1, count - 1):
            matrix[i, i - 1:i + 2] = gap[i], 2 * (gap[i - 1] + gap[i]), gap[i - 1]
            wanted[i] = 3 * (gap[i] * rise[i - 1] + gap[i - 1] * rise[i])
        if periodic:  # OCC doesn't make it smoother than that where it closes
            wanted[0] = wanted[-1] = slope(slice(min(4, count - 1)), at[0])
        elif tangents:
            if len(tangents) not in (2, count):
                raise ValueError('a spline needs a tangent at both ends or at every point')
            places = range(count) if len(tangents) == count else (0, count - 1)
            for place, tangent in zip(places, tangents):
                matrix[place] = np.eye(count)[place]
                wanted[place] = [*Vector(tangent)]
                if scale:  # like OCC as long as those of the parabola through the points there, with two always the first ones
                    three = max(0, min(place - 1, count - 3)) if len(tangents) == count else 0
                    wanted[place] *= np.abs(slope(slice(three, three + 3), at[place])).sum() / np.abs(wanted[place]).sum()
        else:
            wanted[0], wanted[-1] = slope(slice(4), at[0]), slope(slice(-4, None), at[-1])
        if count == 3 and not tangents:  # one parabola
            ends = points[0] + slope(slice(3), at[0]) * at[-1] / 2
            return Edge(GeomType.BSPLINE, (np.stack([points[0], ends, points[-1]])[None], np.array([0.0, 1.0])))
        slopes, third = np.linalg.solve(matrix, wanted), gap[:, None] / 3
        pieces = np.stack([points[:-1], points[:-1] + slopes[:-1] * third, points[1:] - slopes[1:] * third, points[1:]], 1)
        return Edge(GeomType.BSPLINE, (pieces, at / at[-1]))

    make_line = staticmethod(lambda point1, point2: line(point1, point2))
    make_three_point_arc = staticmethod(lambda point1, point2, point3: three_point_arc(point1, point2, point3))
    make_tangent_arc = staticmethod(lambda start, tangent, end: tangent_arc(start, end, tangent=tangent))
    make_bezier = staticmethod(lambda *points, weights=None: bezier(*points, weights=weights))

    # what they are

    is_line = property(lambda self: self.geom_type == GeomType.LINE)
    is_arc = property(lambda self: self.geom_type == GeomType.CIRCLE)
    is_conic = property(lambda self: self.geom_type in (GeomType.CIRCLE, GeomType.ELLIPSE))

    @property
    def is_closed(self):
        return not self.is_line and (self.spot(0) - self.spot(1)).length < TOLERANCE

    @property
    def radius(self):
        if not self.is_arc:
            raise ValueError('only an arc has a radius')
        return self.data[1].length

    @property
    def arc_center(self):
        if not self.is_conic:
            raise ValueError('only an arc has a center')
        return self.data[0]

    def normal(self):
        if self.is_conic:
            return self.data[1].cross(self.data[2]).normalized()
        raise Unsupported('the normal of an edge that is not an arc')

    def _derivative(self, t, order):
        """points at an array of parameters from 0 to 1, or how they change with the parameter"""
        t = np.asarray(t, float)[:, None]
        if self.is_line:
            a, b = (np.array([*point]) for point in self.data)
            return a + (b - a) * t if order == 0 else np.repeat((b - a)[None], len(t), 0) * (order == 1)
        if self.is_conic:
            middle, x, y = (np.array([*vector]) for vector in self.data[:3])
            start, end = self.data[3:]
            angle = start + (end - start) * t + order * pi / 2
            return middle * (order == 0) + (x * np.cos(angle) + y * np.sin(angle)) * (end - start) ** order
        pieces, knots = self.data
        which = np.clip(np.searchsorted(knots, t[:, 0], 'right') - 1, 0, len(pieces) - 1)
        width, own = (knots[which + 1] - knots[which])[:, None], pieces[which]
        t = ((t - knots[which][:, None]) / width)[:, None]
        for _ in range(order):
            own = np.diff(own, axis=1) * (own.shape[1] - 1) / width[:, None]
        while own.shape[1] > 1:
            own = own[:, :-1] * (1 - t) + own[:, 1:] * t
        return own[:, 0] if own.shape[1] else np.zeros((len(t), 3))

    def at(self, t):
        return self._derivative(t, 0), self._derivative(t, 1)

    def _measured(self, a, b, count=5):
        """how long it is from parameters `a` to `b`, by Gauss with a number of places"""
        places, weights = np.polynomial.legendre.leggauss(count)
        half, middle = (b - a) / 2, (a + b) / 2
        return half * sum(weight * np.linalg.norm(self._derivative(middle + place * half, 1), axis=1) for place, weight in zip(places, weights))

    def _lengths(self):
        """parameters along a free curve or an ellipse, how long it is up to each, and how long all of it is for OCC, which
        measures with so few places that it can be 1 % off"""
        if self._table is None:
            spans, count = np.array([0.0, 1.0]), 10
            if not self.is_conic:
                pieces, spans = self.data
                closed = np.abs(pieces[0, 0] - pieces[-1, -1]).max() < 1e-9
                count = 2 * (len(pieces) + pieces.shape[1] - 1 - 2 * (closed and len(pieces) > 1)) - 1
            fine = np.interp(np.linspace(0, len(spans) - 1, 32 * (len(spans) - 1) + 1), np.arange(len(spans)), spans)
            self._table = (fine, np.concatenate([[0], np.cumsum(self._measured(fine[:-1], fine[1:]))]),
                           float(self._measured(spans[:-1], spans[1:], count).sum()))
        return self._table

    @property
    def length(self):
        if self.is_line:
            return (self.data[1] - self.data[0]).length
        if self.is_arc:
            return self.radius * abs(self.data[4] - self.data[3])
        return self._lengths()[2]

    def _param(self, where):
        """the parameter where a part of its length is behind"""
        if self.is_line or self.is_arc or where in (0, 1):
            return where
        if not 0 < where < 1:
            raise Unsupported('a place beyond the ends of a curve')
        table, lengths, length = self._lengths()
        want = where * length
        index = min(int(np.searchsorted(lengths, want)), len(table) - 1) - 1
        start = table[index:index + 1]
        t = np.interp([want], lengths, table)
        for _ in range(3):
            t = t + (want - lengths[index] - self._measured(start, t)) / np.linalg.norm(self._derivative(t, 1))
        return float(t[0])

    def spot(self, where):
        if self.is_line:
            a, b = self.data
            return a + (b - a) * where
        if self.is_arc:
            middle, x, y, start, end = self.data
            angle = start + (end - start) * where
            return middle + x * cos(angle) + y * sin(angle)
        return Vector(*self._derivative([self._param(where)], 0)[0])

    def ends(self):
        """where it starts and stops"""
        if self.is_line:
            return self.data
        if self.points is not None:
            return Vector(self.points[0]), Vector(self.points[-1])
        return self.spot(0), self.spot(1)

    def holds(self, point):
        """does it go through a point"""
        a, b = self.ends()
        if self.is_line:
            return abs((point - a).length + (b - point).length - (b - a).length) < 1e-7
        if not self.is_arc:
            return distance(point, np.stack([self.polyline()[:-1], *[self.polyline()[1:]] * 2], 1)) < 1e-3
        middle, x, y, start, end = self.data
        away = point - middle
        turn = (atan2(away.dot(y), away.dot(x)) - start) % (2 * pi)
        return abs(away.length - x.length) < 1e-5 and abs(away.dot(x.cross(y))) < 1e-5 * x.length ** 2 and turn < end - start

    def keys(self):
        """names of where it starts and stops, the same for all edges that meet there"""
        if self._keys is None:
            self._keys = [end._key() for end in self.ends()]
        return self._keys

    def position_at(self, where):
        return self.spot(1 - where if self._turned() else where)

    def _turned(self):
        """the edge of a solid starts at the end with the lower x, then y, then z, and a ring goes around the x, y or z it is
        closest to"""
        if not self.on:
            return False
        if not self.is_closed:
            return self.keys()[0] > self.keys()[1]
        return self.is_conic and max(self.normal(), key=abs) < 0

    def tangent_at(self, where=0.5):
        if isinstance(where, (tuple, list, Vector)):
            raise Unsupported('the direction of an edge at a point')
        turned = self._turned()
        way = Vector(*self._derivative([self._param(1 - where if turned else where)], 1)[0]).normalized()
        return -way if turned else way

    def location_at(self, where, *, x_dir=None):
        """z goes along it, and x to where it bends"""
        z = self.tangent_at(where)
        if x_dir is None and self.is_line:
            x_dir = any_x(z)
        elif x_dir is None:
            bend = Vector(*self._derivative([self._param(1 - where if self._turned() else where)], 2)[0])
            x_dir = bend - z * bend.dot(z)
            if x_dir.length < 1e-6 * self.length:
                x_dir = any_x(z)
        return Plane(self.position_at(where), x_dir, z).location

    def positions(self, places):
        return [self.position_at(where) for where in places]

    __matmul__ = position_at
    __mod__ = tangent_at
    __xor__ = location_at

    def center(self, center_of=None):
        """the middle of its length"""
        if center_of is not None:
            raise Unsupported('Edge.center(center_of)')
        return self.spot(0.5)

    def bounding_box(self):
        points = [Vector(end) for end in self.ends()]
        if self.is_conic:
            middle, x, y, start, end = self.data
            for one, two in zip(x, y):  # where it goes farthest along an axis
                for angle in (atan2(two, one), atan2(-two, -one)):
                    turn = (angle - min(start, end)) % (2 * pi)
                    if turn <= abs(end - start):
                        points.append(middle + x * cos(angle) + y * sin(angle))
        elif not self.is_line:
            points = self.polyline()
        points = np.array([[*point] for point in points])
        return BoundBox(points.min(0), points.max(0))

    def polyline(self):
        """points fine enough to print, both ends included. for the edge of a solid, those of its triangles"""
        if self.points is not None:
            return self.points
        return self.at(self.cuts())[0]

    def cuts(self):
        """where it is cut into straight pieces: a free curve by how much it turns, and never very long ones"""
        if self.is_line:
            return np.array([0.0, 1.0])
        if self.is_conic:
            return np.linspace(0, 1, steps(max(self.data[1].length, self.data[2].length), self.data[4] - self.data[3]) + 1)
        fine = np.linspace(0, 1, 64 * len(self.data[0]) + 1)
        points, along = self.at(fine)
        along /= np.linalg.norm(along, axis=1)[:, None]
        turn = 2 * np.arcsin(np.clip(np.linalg.norm(np.diff(along, axis=0), axis=1) / 2, 0, 1))
        size = np.linalg.norm(np.diff(points, axis=0), axis=1)
        cost = np.concatenate([[0], np.cumsum(turn / 0.05 + size / size.sum() * 8)])
        return np.interp(np.linspace(0, cost[-1], ceil(cost[-1]) + 1), cost, fine)

    # selecting

    def _runs_along(self, way, flat, tolerance):
        if flat:
            return bool(np.ptp(self.polyline() @ np.array([*way])) < 1e-5)
        return self.is_line and (self.data[1] - self.data[0]).normalized().cross(way).length <= max(tolerance, 1e-9)

    def vertices(self):
        ends = self.ends()[:1 if self.is_closed else 2]
        return ShapeList([Vertex(end, owner=self.owner) for end in ends])

    edges = lambda self: ShapeList([self])
    faces = solids = lambda self: ShapeList()
    wires = lambda self: ShapeList([Wire([self])])
    edge = lambda self: self
    wire = lambda self: Wire([self])

    # changing

    def reversed(self):
        if self.is_line:
            return Edge(self.geom_type, self.data[::-1])
        if self.is_conic:
            middle, x, y, start, end = self.data
            return Edge(self.geom_type, (middle, x, y, end, start))
        pieces, knots = self.data
        return Edge(self.geom_type, (pieces[::-1, ::-1], 1 - knots[::-1]))

    def moved(self, location):
        """where a Location puts it, which can also be a mirror"""
        place = Location(location)
        if self.data is None:
            raise Unsupported('moving an edge that is only known by its points')
        if self.is_line:
            return Edge(self.geom_type, tuple(map(place.point, self.data)))
        if self.is_conic:
            middle, x, y, start, end = self.data
            return Edge(self.geom_type, (place.point(middle), place.turn(x), place.turn(y), start, end))
        pieces, knots = self.data
        return Edge(self.geom_type, (place.points(pieces), knots))


class Traced(Edge):
    """an edge known only by points along it"""

    def __init__(self, points):
        super().__init__(GeomType.OTHER, None)
        self.points = points

    length = property(lambda self: float(np.linalg.norm(np.diff(self.points, axis=0), axis=1).sum()))

    def spot(self, where):
        sizes = np.linalg.norm(np.diff(self.points, axis=0), axis=1)
        at = np.concatenate([[0], np.cumsum(sizes)]) / sizes.sum()
        return Vector(*(np.interp(where, at, own) for own in self.points.T))


def chain(edges):
    """edges put end to end, as a list of runs of (edge, does it have to be turned around). the first one never is"""
    ends, at = [edge.ends() for edge in edges], {}
    key = lambda point: (round(point.X, 4), round(point.Y, 4), round(point.Z, 4))
    for index, pair in enumerate(ends):
        for point in pair:
            at.setdefault(key(point), []).append(index)
    left, runs = dict.fromkeys(range(len(ends))), []
    near = lambda a, b: abs(a.X - b.X) < 1e-5 and abs(a.Y - b.Y) < 1e-5 and abs(a.Z - b.Z) < 1e-5
    while left:
        index = next(iter(left))
        del left[index]
        run, tips = [(edges[index], False)], list(ends[index])
        for tip in (1, 0):  # on from the end, then back from the start
            while not near(*tips):
                index = next((other for other in (*at.get(key(tips[tip]), ()), *left) if other in left
                              and (near(ends[other][0], tips[tip]) or near(ends[other][1], tips[tip]))), None)
                if index is None:
                    break
                del left[index]
                turned = not near(ends[index][1 - tip], tips[tip])
                run.insert(len(run) if tip else 0, (edges[index], turned))
                tips[tip] = ends[index][tip != turned]
        runs.append(run)
    return runs


def _turned(run):
    return [edge.reversed() if turned else edge for edge, turned in run]


class Wire(Known):
    """edges end to end"""
    owner = None

    def __init__(self, edges=(), owner=None):
        if isinstance(edges, (Edge, Wire)):
            edges = edges.edges()
        self._edges = list(edges)
        if len(self._edges) > 1 and owner is None:
            runs = chain(self._edges)
            if len(runs) != 1:
                raise Unsupported('a wire of edges that do not connect')
            self._edges = _turned(runs[0])
        self.owner = owner

    make_polygon = staticmethod(lambda vertices, close=True: polyline(*vertices, close=close))
    make_circle = staticmethod(lambda radius, plane=Plane.XY: Wire([Edge.make_circle(radius, plane)]))

    @staticmethod
    def make_rect(width, height, plane=Plane.XY):
        x, y = plane.x_dir * (width / 2), plane.y_dir * (height / 2)
        return polyline(*(plane.origin + corner for corner in (-x - y, x - y, x + y, y - x)), close=True)

    def edges(self):
        return ShapeList(self._edges)

    def vertices(self):
        seen = {}
        for edge in self._edges:
            for vertex in edge.vertices():
                seen.setdefault(vertex._key(), vertex)
        return ShapeList(seen.values())

    faces = solids = lambda self: ShapeList()
    wires = lambda self: ShapeList([self])
    wire = lambda self: self
    edge = lambda self: self.edges().edge()
    length = property(lambda self: sum(edge.length for edge in self._edges))

    @property
    def is_closed(self):
        return (self._edges[0].position_at(0) - self._edges[-1].position_at(1)).length < 1e-5

    def _place(self, where):
        """which edge, and where on it. measured along all of them"""
        runs = chain(self._edges)
        if len(runs) != 1:
            raise Unsupported('a place along edges that do not connect')
        edges, left = _turned(runs[0]), min(max(where, 0), 1) * self.length
        for edge in edges:
            if left <= edge.length * (1 + 1e-9) or edge is edges[-1]:
                return edge, min(left / edge.length, 1)
            left -= edge.length

    def position_at(self, where):
        edge, where = self._place(where)
        return edge.spot(where)

    def tangent_at(self, where=0.5):
        edge, where = self._place(where)
        return edge.tangent_at(where)

    def location_at(self, where, **how):
        if self.is_closed:
            raise Unsupported('the way a closed wire goes')
        edge, where = self._place(where)
        return edge.location_at(where, **how)

    __matmul__ = position_at
    __mod__ = tangent_at
    __xor__ = location_at

    def moved(self, location):
        return self._of([edge.moved(location) for edge in self._edges])

    @classmethod
    def _of(cls, edges):
        new = object.__new__(Curve if issubclass(cls, Curve) else Wire)
        new._edges, new.owner = list(edges), None
        return new

    def __bool__(self):
        return bool(self._edges)

    _some = __bool__


class Curve(Wire):
    """any edges, end to end or not"""

    def __init__(self, edges=()):
        self._edges, self.owner = [part for edge in edges for part in edge.edges()], None

    def wires(self):
        return ShapeList([Wire(_turned(run)) for run in chain(self._edges)])

    wire = lambda self: self.wires().wire()


def line(*points):
    a, b = flatten(points)
    if (b - a).length < 1e-7:
        raise ValueError('a line needs two different points')
    return Edge(GeomType.LINE, (a, b))


def polyline(*points, close=False):
    points = flatten(points)
    if close and (points[0] - points[-1]).length > 1e-5:
        points.append(points[0])
    return Wire._of([line(a, b) for a, b in zip(points, points[1:])])


def spline(*points, tangents=None, tangent_scalars=None, periodic=False):
    if tangents and tangent_scalars:
        tangents = [Vector(tangent).normalized() * by for tangent, by in zip(tangents, tangent_scalars)]
    return Edge.make_spline(flatten(points), tangents, periodic, tangent_scalars is None)


def bezier(*points, weights=None):
    if weights is not None:
        raise Unsupported('a bezier with weights')
    points = flatten(points)
    if len(points) < 2:
        raise ValueError('a bezier needs two points or more')
    return Edge(GeomType.BEZIER, (np.array([[[*point] for point in points]]), np.array([0.0, 1.0])))


def three_point_arc(*points):
    a, b, c = flatten(points)
    u, v = b - a, c - a
    w = u.cross(v)
    if w.length < 1e-9 * max(1, v.length):
        raise ValueError('an arc needs three points that are not in line')
    middle = a + (w.cross(u) * v.dot(v) + v.cross(w) * u.dot(u)) / (2 * w.dot(w))
    x = a - middle
    y = w.normalized().cross(x)
    return Edge(GeomType.CIRCLE, (middle, x, y, 0.0, atan2((c - middle).dot(y), (c - middle).dot(x)) % (2 * pi)))


def _signed(kind, center, x_radius, y_radius, start, size, x=(1, 0, 0)):
    """an arc that goes the other way for a size below 0"""
    if not isinstance(size, (int, float)):
        raise Unsupported('an arc up to something')
    size = copysign(abs(size) % 360 or 360, size)
    way = AngularDirection.COUNTER_CLOCKWISE if size > 0 else AngularDirection.CLOCKWISE
    return Edge._arc(kind, Plane(center, x), x_radius, y_radius, start, start + size, way)


def center_arc(center, radius, start_angle, arc_size):
    if isinstance(arc_size, (int, float)) and arc_size % 360 == 0:
        return Edge.make_circle(radius, Plane(center))
    return _signed(GeomType.CIRCLE, center, radius, radius, start_angle, arc_size)


def elliptical_center_arc(center, x_radius, y_radius, start_angle=0.0, *, arc_size=90.0, rotation=0.0):
    return _signed(GeomType.ELLIPSE, center, x_radius, y_radius, start_angle, arc_size, Vector(1, 0, 0).rotate(Axis.Z, rotation))


def jern_arc(start, tangent, radius, arc_size):
    """from a point in a direction, bending to the left for a size above 0"""
    if not isinstance(arc_size, (int, float)):
        raise Unsupported('an arc up to something')
    start, along, up = Vector(start), Vector(tangent).normalized(), Vector(0, 0, 1)
    if abs(along.Z) > TOLERANCE:
        up = along.cross(up)
        up = (up if up.length > TOLERANCE else along.cross(Vector(1, 0, 0))).normalized()
    out = along.cross(up) * copysign(abs(radius), arc_size)
    size = copysign(min(abs(arc_size), 360), arc_size)
    return Edge(GeomType.CIRCLE, (start - out, out, up.cross(out), 0.0, radians(size)))


def tangent_arc(*points, tangent, tangent_from_first=True):
    start, end = flatten(points)[::1 if tangent_from_first else -1]
    along, chord = Vector(tangent).normalized(), end - start
    up = along.cross(chord)
    if up.length < 1e-9 * chord.length:
        raise ValueError('a tangent arc needs an end that is not straight ahead')
    up = up.normalized()
    out = along.cross(up) * (chord.dot(chord) / (2 * chord.dot(up.cross(along))))
    return Edge(GeomType.CIRCLE, (start - out, out, up.cross(out), 0.0, 2 * acos(max(-1, min(1, along.dot(chord.normalized()))))))


def sagitta_arc(start_point, end_point, sagitta):
    start, end = Vector(start_point), Vector(end_point)
    out = (end - start).normalized().rotate(Axis.Z, 90) * sagitta
    return three_point_arc(start, (start + end) / 2 + out, end)


def radius_arc(start_point, end_point, radius, short_sagitta=True):
    half = (Vector(end_point) - Vector(start_point)).length / 2
    if abs(radius) < half:
        raise ValueError('Arc radius is not large enough to reach the end point.')
    rest = sqrt(radius ** 2 - half ** 2)
    return sagitta_arc(start_point, end_point, copysign(1, radius) * ((abs(radius) if short_sagitta else -abs(radius)) - rest))


def polar_line(start, length, angle=None, direction=None, length_mode=LengthMode.DIAGONAL):
    if not isinstance(length, (int, float)):
        raise Unsupported('a line up to something')
    if direction is None and angle is None:
        raise ValueError('Either angle or direction must be provided')
    way = Vector(direction).normalized() if direction is not None else Vector(1, 0, 0).rotate(Axis.Z, angle)
    if length_mode != LengthMode.DIAGONAL:
        length = abs(length / (way.X if length_mode == LengthMode.HORIZONTAL else sin(acos(way.X))))
    return line(start, Vector(start) + way * length)


def fillet_polyline(*points, radius, close=False):
    """lines with round corners"""
    points = flatten(points)
    if (points[0] - points[-1]).length < TOLERANCE:
        close, points = True, points[:-1]
    corners = len(points) if close else len(points) - 2
    if corners < 1:
        raise ValueError('a line with round corners needs three points')
    sizes = [radius] * corners if isinstance(radius, (int, float)) else list(radius)
    if len(sizes) != corners or min(sizes) < 0:
        raise ValueError('a radius for each corner is needed, none below 0')
    cuts, arcs = [(points[0], points[0])], []  # where each corner starts and ends
    for index, size in enumerate(sizes, 0 if close else 1):
        before, corner, after = points[index - 1], points[index], points[(index + 1) % len(points)]
        one, two = (before - corner).normalized(), (after - corner).normalized()
        half = acos(max(-1, min(1, one.dot(two)))) / 2
        if size == 0 or pi / 2 - half < 1e-7:
            size = 0
        cuts.append((corner + one * (size / tan(half)), corner + two * (size / tan(half))))
        arcs.append([tangent_arc(*cuts[-1], tangent=-one)] if size else [])
    cuts = [cuts[-1], *cuts[1:]] if close else [*cuts, (points[-1], points[-1])]
    edges = []
    for index, ((_, start), (end, _), arc) in enumerate(zip(cuts, cuts[1:], [*arcs, []])):
        first = index - 1 if close else index
        if (end - start).dot(points[first + 1] - points[first]) <= 0:
            raise ValueError('a radius that is too large for its corner')
        edges += [line(start, end), *arc]
    return Wire._of(edges)
