"""lists of shapes with build123d's selectors, and edges and wires that know exactly what they are"""
from math import atan2, ceil, cos, pi, radians, sin, sqrt

import numpy as np

from .space import Known, TOLERANCE, Axis, BoundBox, GeomType, Location, Plane, SortBy, Unsupported, Vector

TIE = 1e-6


def steps(radius, angle):
    """how many straight pieces an arc is cut into. whole circles get a multiple of four, so that the box around them is right"""
    whole = 64 if abs(radius) <= 2 else 128
    return max(2, ceil(whole * abs(angle) / (2 * pi) - 1e-9))


def flatten(things):
    """numbers and points in any nesting, as a list of points"""
    if isinstance(things, Vector):
        return [things]
    things = list(things)
    if things and all(isinstance(thing, (int, float, np.number)) for thing in things):
        return [Vector(things)]
    return [point for thing in things for point in flatten(thing)]


def span(item, axis):
    """the lowest and highest place along the axis where build123d could see the center of something. mostly they are one"""
    if hasattr(type(item), 'span'):
        return item.span(axis)
    at = axis.along(item.center())
    return at, at


class ShapeList(Known, list):
    """`keys` are what the list was sorted by, each from lowest to highest that it could be. the order in which build123d finds faces and edges is not known here, so
    picking one of several that could each come first is not supported. `known`: the order was given by the model"""

    def __init__(self, items=(), keys=None, known=False):
        super().__init__(items)
        self.keys, self.known = keys, known

    def _sure(self, index):
        """is what comes before `index` apart from what comes after it"""
        if self.known or index <= 0 or index >= len(self):
            return
        lower, higher = (self.keys[:index], self.keys[index:]) if self.keys else ([(0, 0)], [(0, 0)])
        if lower[0] > higher[-1]:
            lower, higher = higher, lower
        if max(high for _, high in lower) > min(low for low, _ in higher) - TIE:
            raise Unsupported('picking one of several equal faces, edges or corners by its place in a list')

    def __getitem__(self, key):
        if isinstance(key, slice):
            if key.step not in (None, 1):
                if not self.known:
                    raise Unsupported('a slice with a step')
                return ShapeList(super().__getitem__(key), known=True)
            start, stop, _ = key.indices(len(self))
            self._sure(start)
            self._sure(stop)
            return ShapeList(super().__getitem__(key), self.keys and self.keys[key], self.known)
        index = key + len(self) if key < 0 else key
        item = super().__getitem__(key)
        self._sure(index)
        self._sure(index + 1)
        return item

    first = property(lambda self: self[0])
    last = property(lambda self: self[-1])

    def __add__(self, other):
        return ShapeList([*self, *(other if isinstance(other, (list, tuple)) else [other])])

    def __sub__(self, other):
        return ShapeList(item for item in self if not any(item is one or item == one for one in other))

    def __and__(self, other):
        return ShapeList(item for item in self if any(item is one or item == one for one in other))

    def __eq__(self, other):
        return len(self) == len(other) and not self - other

    def __ne__(self, other):
        return not self == other

    __hash__ = None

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
        kept = [index for index, item in enumerate(self) if bool(test(item)) != reverse]
        return ShapeList((list.__getitem__(self, index) for index in kept),
                         self.keys and [self.keys[index] for index in kept], self.known)

    def filter_by_position(self, axis, minimum, maximum, inclusive=(True, True)):
        def inside(item):
            low, at = span(item, axis)
            for limit in (minimum, maximum):
                if 0 < abs(at - limit) < TIE or low != at and low < limit + TIE and at > limit - TIE:
                    raise Unsupported('filter_by_position right on its limit')
            return (minimum <= at if inclusive[0] else minimum < at) and (at <= maximum if inclusive[1] else at < maximum)
        return ShapeList(item for item in self if inside(item)).sort_by(axis)

    @staticmethod
    def _key(by):
        if isinstance(by, Axis):
            return lambda item: span(item, by)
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
        key = self._key(by)
        keys = [key(item) for item in self]
        if not isinstance(by, Axis):
            if any(not isinstance(value, (int, float, np.number)) for value in keys):
                raise Unsupported('sorting by something that is not a number')
            keys = [(value, value) for value in keys]
        order = sorted(range(len(keys)), key=lambda index: keys[index][0] + keys[index][1], reverse=reverse)
        return ShapeList((list.__getitem__(self, index) for index in order), [keys[index] for index in order])

    def sort_by_distance(self, other, reverse=False):
        point = other if isinstance(other, Vector) else Vector(other) if isinstance(other, tuple) else None
        if point is None or not all(isinstance(item, Vector) for item in self):
            raise Unsupported('sort_by_distance of anything but corners to a point')
        return self.sort_by(lambda item: (item - point).length, reverse)

    def group_by(self, by=Axis.Z, reverse=False, tol_digits=6):
        key, groups, loose = self._key(by), {}, []
        for item in self:
            value = key(item)
            if isinstance(by, Axis):
                if value[0] != value[1]:
                    loose.append(value)
                    continue
                value = value[0]
            groups.setdefault(round(value, tol_digits) + 0.0 if isinstance(value, (float, np.floating)) else value, []).append(item)
        keys = sorted(groups, reverse=reverse)
        if any(isinstance(a, float) and abs(a - b) < 3 * 10 ** -tol_digits for a, b in zip(keys, keys[1:])):
            raise Unsupported('group_by with groups that nearly touch')
        return Groups([ShapeList(groups[key]) for key in keys], keys, loose)

    def __gt__(self, by):
        return self.sort_by(by)

    def __lt__(self, by):
        return self.sort_by(by, reverse=True)

    def __or__(self, by):
        return self.filter_by(by)

    def __rshift__(self, by):
        return self.group_by(by)[-1]

    def __lshift__(self, by):
        return self.group_by(by)[0]

    def center(self):
        return sum((item.center() for item in self), Vector()) / len(self) if self else Vector()

    def _all(self, what):
        return ShapeList(part for item in self for part in getattr(item, what)())

    def _one(self, what):
        found = self._all(what)
        if len(found) != 1:
            raise ValueError(f'expected one of {what}, found {len(found)}')
        return list.__getitem__(found, 0)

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
    """`loose`: from where to where things could be whose group is not certain. they are in none of them"""

    def __init__(self, groups, keys, loose):
        super().__init__(groups)
        self.keys, self.loose = keys, loose

    def __getitem__(self, index):
        if self.loose:
            if isinstance(index, slice) or not -len(self.keys) <= index < len(self.keys):
                self._unclear()
            at = self.keys[index]
            # nothing loose may lie in it, nor on the side that is counted from
            from_top = (index < 0) == (self.keys[0] <= self.keys[-1])
            if any(high > at - TIE if from_top else low < at + TIE for low, high in self.loose):
                self._unclear()
        return super().__getitem__(index)

    def _unclear(self):
        raise Unsupported('groups of round faces')

    def __iter__(self):
        return self._unclear() if self.loose else super().__iter__()

    def __len__(self):
        return self._unclear() if self.loose else super().__len__()

    def group(self, key):
        for own, items in zip(self.keys, self):
            if own == key or isinstance(own, float) and abs(own - key) < 1e-6:
                return items
        raise KeyError(key)

    def group_for(self, item):
        return next(items for items in self if any(item is one for one in items))


class Vertex(Vector):
    """a corner. `owner` is the shape it is on"""
    __slots__ = ('owner',)

    def __init__(self, *args, owner=None):
        super().__init__(*args)
        self.owner = owner

    vertices = lambda self: ShapeList([self])
    edges = faces = lambda self: ShapeList()

    def moved(self, location):
        return Vertex(location.point(self))


class Edge(Known):
    """a line from a to b, an arc `middle + x cos + y sin` between two angles (x and y hold the radii), or a run of cubic
    bezier pieces. `on`: the faces it lies between. `loose`: it is a ring, and where it starts is not known"""
    owner = role = points = None
    on = ()
    loose = False

    def __init__(self, geom_type, data):
        self.geom_type, self.data = geom_type, data
        self._table = None

    # making them

    @classmethod
    def make_line(cls, a, b):
        a, b = Vector(a), Vector(b)
        if (b - a).length < 1e-7:
            raise ValueError('a line needs two different points')
        return Edge(GeomType.LINE, (a, b))

    @classmethod
    def make_circle(cls, radius, plane=Plane.XY, start_angle=360.0, end_angle=360.0, angular_direction=None):
        if angular_direction is not None:
            raise Unsupported('make_circle(angular_direction)')
        if radius <= 0:
            raise ValueError('a circle needs a radius above 0')
        if start_angle == end_angle:
            start, end = 0.0, 2 * pi
        else:
            start, end = radians(start_angle), radians(end_angle)
            start, end = start % (2 * pi), end % (2 * pi)
            if end <= start + 1e-12:
                end += 2 * pi
        return Edge(GeomType.CIRCLE, (plane.origin, plane.x_dir * radius, plane.y_dir * radius, start, end))

    @classmethod
    def make_three_point_arc(cls, a, b, c):
        a, b, c = Vector(a), Vector(b), Vector(c)
        u, v = b - a, c - a
        w = u.cross(v)
        if w.length < 1e-9 * max(1, v.length):
            raise ValueError('an arc needs three points that are not in line')
        middle = a + (w.cross(u) * v.dot(v) + v.cross(w) * u.dot(u)) / (2 * w.dot(w))
        x = a - middle
        y = w.normalized().cross(x)
        end = _angle(c - middle, x, y)
        return Edge(GeomType.CIRCLE, (middle, x, y, 0.0, end))

    @classmethod
    def make_tangent_arc(cls, start, tangent, end):
        start, end, tangent = Vector(start), Vector(end), Vector(tangent).normalized()
        chord = end - start
        side = chord - tangent * chord.dot(tangent)
        if side.length < 1e-9:
            raise ValueError('a tangent arc can not go straight on')
        x = side.normalized() * -(chord.dot(chord) / (2 * side.length))
        y = tangent * x.length
        middle = start - x
        return Edge(GeomType.CIRCLE, (middle, x, y, 0.0, _angle(end - middle, x, y)))

    @classmethod
    def make_bezier(cls, *points, weights=None):
        points = np.array([[*Vector(point)] for point in points])
        if weights is not None or len(points) > 4 or len(points) < 2:
            raise Unsupported('a bezier with weights or more than 4 points')
        if len(points) == 2:
            return Edge.make_line(*points)
        if len(points) == 3:
            a, b, c = points
            points = np.array([a, (a + 2 * b) / 3, (2 * b + c) / 3, c])
        return Edge(GeomType.BEZIER, (points[None], np.array([0.0, 1.0])))

    @classmethod
    def make_spline(cls, points, tangents=None, periodic=False, scale=True):
        if periodic:
            raise Unsupported('a periodic spline')
        points = np.array([[*Vector(point)] for point in points])
        count = len(points)
        at = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        if np.diff(at).min() < 1e-6:
            raise ValueError('a spline needs points that are apart')
        if tangents is None:
            window = min(4, count)
            ends = _slope(points[:window], at[:window], at[0]), _slope(points[-window:], at[-window:], at[-1])
        else:
            if len(tangents) != 2:
                raise Unsupported('a spline with a tangent at every point')
            ends = [np.array([*Vector(tangent)]) for tangent in tangents]
            if scale:  # both by the curve through the first three points, that is how OCC does it
                window = min(3, count)
                ends = [end * np.abs(_slope(points[:window], at[:window], where)).sum() / np.abs(end).sum()
                        for end, where in zip(ends, (at[0], at[-1]))]
        # the slopes at the points in between, from the second derivative being the same on both sides
        gap = np.diff(at)
        slopes = np.zeros_like(points)
        slopes[0], slopes[-1] = ends
        if count > 2:
            rise = np.diff(points, axis=0) / gap[:, None]
            left, right = gap[:-1], gap[1:]
            matrix = np.diag(2 * (left + right)) + np.diag(right[1:], -1) + np.diag(left[:-1], 1)
            wanted = 3 * (right[:, None] * rise[:-1] + left[:, None] * rise[1:])
            wanted[0] -= right[0] * slopes[0]
            wanted[-1] -= left[-1] * slopes[-1]
            slopes[1:-1] = np.linalg.solve(matrix, wanted)
        third = gap[:, None] / 3
        pieces = np.stack([points[:-1], points[:-1] + slopes[:-1] * third, points[1:] - slopes[1:] * third, points[1:]], 1)
        return Edge(GeomType.BSPLINE, (pieces, at / at[-1]))

    # what they are

    is_line = property(lambda self: self.geom_type == GeomType.LINE)
    is_arc = property(lambda self: self.geom_type in (GeomType.CIRCLE, GeomType.ELLIPSE))

    @property
    def is_closed(self):
        return not self.is_line and (self.spot(0) - self.spot(1)).length < TOLERANCE

    @property
    def radius(self):
        if self.geom_type != GeomType.CIRCLE:
            raise ValueError('only an arc has a radius')
        return self.data[1].length

    @property
    def arc_center(self):
        if not self.is_arc:
            raise ValueError('only an arc has a center')
        return self.data[0]

    def normal(self):
        if not self.is_arc:
            raise Unsupported('the normal of an edge that is not an arc')
        return self.data[1].cross(self.data[2]).normalized()

    def at(self, t):
        """points and derivatives at an array of parameters from 0 to 1"""
        t = np.asarray(t, float)[:, None]
        if self.is_line:
            a, b = (np.array([*point]) for point in self.data)
            return a + (b - a) * t, np.repeat((b - a)[None], len(t), 0)
        if self.is_arc:
            middle, x, y = (np.array([*vector]) for vector in self.data[:3])
            start, end = self.data[3:]
            angle = start + (end - start) * t
            c, s = np.cos(angle), np.sin(angle)
            return middle + x * c + y * s, (y * c - x * s) * (end - start)
        pieces, knots = self.data
        which = np.clip(np.searchsorted(knots, t[:, 0], 'right') - 1, 0, len(pieces) - 1)
        width = (knots[which + 1] - knots[which])[:, None]
        t = (t - knots[which][:, None]) / width
        a, b, c, d = np.moveaxis(pieces[which], 1, 0)
        s = 1 - t
        return (s ** 3 * a + 3 * s * s * t * b + 3 * s * t * t * c + t ** 3 * d,
                3 * (s * s * (b - a) + 2 * s * t * (c - b) + t * t * (d - c)) / width)

    def _lengths(self):
        """a table of parameters and the length up to each"""
        if self._table is None:
            count = 1024 if self.is_arc else 512 * len(self.data[0])
            t = np.linspace(0, 1, count + 1)
            half = (t[:-1] + t[1:]) / 2
            speed, middle = (np.linalg.norm(self.at(where)[1], axis=1) for where in (t, half))
            self._table = t, np.concatenate([[0], np.cumsum((speed[:-1] + 4 * middle + speed[1:]) / 6 / count)])
        return self._table

    @property
    def length(self):
        if self.is_line:
            return (self.data[1] - self.data[0]).length
        if self.geom_type == GeomType.CIRCLE:
            return self.radius * abs(self.data[4] - self.data[3])
        return float(self._lengths()[1][-1])

    def _param(self, where):
        if self.is_line or self.geom_type == GeomType.CIRCLE or where in (0, 1):
            return where
        t, length = self._lengths()
        return float(np.interp(where * length[-1], length, t))

    def spot(self, where):
        if self.is_line:
            a, b = self.data
            return a + (b - a) * where
        if self.is_arc:
            middle, x, y, start, end = self.data
            angle = start + (end - start) * self._param(where)
            return middle + x * cos(angle) + y * sin(angle)
        return Vector(self.at([self._param(where)])[0][0])

    def position_at(self, where):
        self._check(where)
        return self.spot(where)

    def _check(self, where):
        if self.loose or self.on and where != 0.5 and not (self.is_closed and where in (0, 1)):
            raise Unsupported('a place on the edge of a solid, which could go either way')

    def tangent_at(self, where=0.5):
        if isinstance(where, (tuple, Vector)):
            raise Unsupported('tangent_at(a point)')
        if self.on:
            raise Unsupported('the direction of the edge of a solid')
        return Vector(self.at([self._param(where)])[1][0]).normalized()

    def positions(self, places):
        return [self.spot(where) for where in places]

    __matmul__ = position_at
    __mod__ = tangent_at

    def location_at(self, where):
        raise Unsupported('a location along a curve')

    __xor__ = location_at

    def center(self, center_of=None):
        """the middle of its length"""
        if center_of is not None:
            raise Unsupported('Edge.center(center_of)')
        if self.is_line:
            return (self.data[0] + self.data[1]) / 2
        return self.position_at(0.5)

    def span(self, axis):
        if not self.loose:
            at = axis.along(self.center())
            return at, at
        box = [axis.along(Vector(point)) for point in self.at(np.linspace(0, 1, 129))[0]]
        return min(box), max(box)

    def polyline(self):
        """points fine enough to print, both ends included"""
        if self.is_line:
            return np.array([[*point] for point in self.data])
        if self.is_arc:
            count = steps(max(self.data[1].length, self.data[2].length), self.data[4] - self.data[3])
            return self.at(np.linspace(0, 1, count + 1))[0]
        return self.at(self._cuts())[0]

    def _cuts(self):
        """where a curve is cut into straight pieces: by how much it turns, and never very long ones"""
        fine = np.linspace(0, 1, 64 * len(self.data[0]) + 1)
        points, along = self.at(fine)
        along /= np.linalg.norm(along, axis=1)[:, None]
        turn = 2 * np.arcsin(np.clip(np.linalg.norm(np.diff(along, axis=0), axis=1) / 2, 0, 1))
        size = np.linalg.norm(np.diff(points, axis=0), axis=1)
        cost = np.concatenate([[0], np.cumsum(turn / 0.05 + size / size.sum() * 8)])
        return np.interp(np.linspace(0, cost[-1], ceil(cost[-1]) + 1), cost, fine)

    def bounding_box(self):
        if self.is_line:
            points = np.array([[*point] for point in self.data])
        else:
            points = self.at(np.linspace(0, 1, 1025))[0]
        return BoundBox(points.min(0), points.max(0))

    # selecting

    def _runs_along(self, way, flat, tolerance):
        if flat:
            points = self.at(np.linspace(0, 1, 33))[0] @ np.array([*way])
            return bool(np.ptp(points) < 1e-5)
        if self.is_line:
            along = (self.data[1] - self.data[0]).normalized()
        else:
            return False
        return along.cross(way).length <= max(tolerance, 1e-9)

    def vertices(self):
        if self.loose:
            raise Unsupported('the corner of a ring')
        ends = [Vertex(self.spot(0), owner=self.owner)]
        if not self.is_closed:
            ends.append(Vertex(self.spot(1), owner=self.owner))
        return ShapeList(ends, known=True)

    edges = lambda self: ShapeList([self], known=True)
    faces = solids = lambda self: ShapeList()
    wires = lambda self: ShapeList([Wire([self])], known=True)
    edge = lambda self: self
    wire = lambda self: Wire([self])

    # changing

    def _with(self, point, turn):
        if self.is_line:
            return Edge(self.geom_type, tuple(point(end) for end in self.data))
        if self.is_arc:
            middle, x, y, start, end = self.data
            return Edge(self.geom_type, (point(middle), turn(x), turn(y), start, end))
        pieces, knots = self.data
        moved = [[[*point(Vector(corner))] for corner in piece] for piece in pieces]
        return Edge(self.geom_type, (np.array(moved), knots))

    def moved(self, location):
        location = Location(location)
        return self._with(location.point, location.turn)

    def __rmul__(self, other):
        if isinstance(other, Plane):
            return self.moved(other.location)
        return NotImplemented

    def mirror(self, plane=Plane.XZ):
        z = plane.z_dir
        turn = lambda vector: vector - z * (2 * vector.dot(z))
        return self._with(lambda point: turn(point - plane.origin) + plane.origin, turn)

    def reversed(self):
        if self.is_line:
            return Edge(self.geom_type, self.data[::-1])
        if self.is_arc:
            middle, x, y, start, end = self.data
            return Edge(self.geom_type, (middle, x, -y, -end, -start))
        pieces, knots = self.data
        return Edge(self.geom_type, (pieces[::-1, ::-1], 1 - knots[::-1]))

    def __add__(self, other):
        return Curve([self, *other.edges()])


def _angle(vector, x, y):
    """from x towards y, between 0 and a whole turn"""
    angle = atan2(vector.dot(y), vector.dot(x)) % (2 * pi)
    return angle if angle > 1e-9 else 2 * pi


def _slope(points, at, where):
    """the derivative of the one polynomial through the points"""
    slope = np.zeros(3)
    for i in range(len(at)):
        for j in range(len(at)):
            if j != i:
                part = 1 / (at[i] - at[j])
                for k in range(len(at)):
                    if k != i and k != j:
                        part *= (where - at[k]) / (at[i] - at[k])
                slope += part * points[i]
    return slope


def chain(edges):
    """edges put end to end, as a list of runs. they are turned around where needed, the first one keeps its direction"""
    left, runs = list(edges), []
    while left:
        run = [left.pop(0)]
        start, end = run[0].spot(0), run[0].spot(1)
        grown = True
        while grown and left and (start - end).length > 1e-5:
            grown = False
            for index, edge in enumerate(left):
                a, b = edge.spot(0), edge.spot(1)
                for near, far, at_end, turn in ((a, end, True, False), (b, end, True, True), (b, start, False, False),
                                                (a, start, False, True)):
                    if (near - far).length < 1e-5:
                        edge = edge.reversed() if turn else edge
                        run.insert(len(run) if at_end else 0, edge)
                        start, end = run[0].spot(0), run[-1].spot(1)
                        left.pop(index)
                        grown = True
                        break
                if grown:
                    break
        runs.append(run)
    return runs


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
            self._edges = runs[0]
        self.owner = owner

    @classmethod
    def make_circle(cls, radius, plane=Plane.XY):
        return Wire([Edge.make_circle(radius, plane)])

    @classmethod
    def make_polygon(cls, points, close=True):
        return Wire(_lines(flatten(points), close))

    def edges(self):
        return ShapeList(self._edges, known=self.owner is None)

    def vertices(self):
        seen = {}
        for edge in self._edges:
            for vertex in edge.vertices():
                seen.setdefault(vertex._key(), vertex)
        return ShapeList(seen.values(), known=self.owner is None)

    faces = solids = lambda self: ShapeList()
    wires = lambda self: ShapeList([self], known=True)
    wire = lambda self: self
    edge = lambda self: self.edges().edge()
    length = property(lambda self: sum(edge.length for edge in self._edges))

    @property
    def is_closed(self):
        return (self._edges[0].position_at(0) - self._edges[-1].position_at(1)).length < 1e-5

    def _place(self, where):
        if where <= 0:
            return self._edges[0], 0
        if where >= 1:
            return self._edges[-1], 1
        left = where * self.length
        for edge in self._edges:
            if left <= edge.length:
                break
            left -= edge.length
        return edge, left / edge.length

    def position_at(self, where):
        edge, where = self._place(where)
        return edge.position_at(where)

    def tangent_at(self, where=0.5):
        edge, where = self._place(where)
        return edge.tangent_at(where)

    __matmul__ = position_at
    __mod__ = tangent_at

    def location_at(self, where):
        raise Unsupported('a location along a wire')

    __xor__ = location_at

    def center(self, center_of=None):
        raise Unsupported('the center of a wire')

    def moved(self, location):
        return type(self)._of(edge.moved(location) for edge in self._edges)

    def mirror(self, plane=Plane.XZ):
        return type(self)._of(edge.mirror(plane) for edge in self._edges)

    @classmethod
    def _of(cls, edges):
        new = object.__new__(Curve if issubclass(cls, Curve) else Wire)
        new._edges, new.owner = list(edges), None
        return new

    def __rmul__(self, other):
        return self.moved(other.location) if isinstance(other, Plane) else NotImplemented

    def __add__(self, other):
        return Curve([*self._edges, *other.edges()])

    def bounding_box(self):
        boxes = [edge.bounding_box() for edge in self._edges]
        return BoundBox(np.min([[*box.min] for box in boxes], 0), np.max([[*box.max] for box in boxes], 0))

    def __iter__(self):
        return iter(self._edges)

    def __bool__(self):
        return bool(self._edges)


class Curve(Wire):
    """any edges, end to end or not"""

    def __init__(self, edges=()):
        self._edges, self.owner = [part for edge in edges for part in edge.edges()], None

    def wires(self):
        return ShapeList([Wire(run) for run in chain(self._edges)], known=True)

    def wire(self):
        return self.wires().wire()

    def _whole(self):
        runs = chain(self._edges)
        if len(runs) != 1:
            raise Unsupported('a place along edges that do not connect')
        return Wire._of(runs[0])

    def position_at(self, where):
        return self._whole().position_at(where)

    def tangent_at(self, where=0.5):
        return self._whole().tangent_at(where)

    __matmul__ = position_at
    __mod__ = tangent_at


def _lines(points, close):
    edges = [Edge.make_line(a, b) for a, b in zip(points, points[1:])]
    if close and (points[0] - points[-1]).length > 1e-5:
        edges.append(Edge.make_line(points[-1], points[0]))
    return edges


def _two(points, name):
    points = flatten(points)
    if len(points) != 2:
        raise ValueError(f'{name} takes two points')
    return points


def line(*points):
    return Edge.make_line(*_two(points, 'Line'))


def polyline(*points, close=False):
    points = flatten(points)
    if len(points) < 2:
        raise ValueError('Polyline takes two or more points')
    return Wire._of(_lines(points, close))


def spline(*points, tangents=None, tangent_scalars=None, periodic=False):
    if tangents:
        tangents = [Vector(tangent).normalized() for tangent in tangents]
        if tangent_scalars is not None:
            tangents = [tangent * by for tangent, by in zip(tangents, tangent_scalars)]
    return Edge.make_spline(flatten(points), tangents or None, periodic, scale=tangent_scalars is None)


def bezier(*points, weights=None):
    return Edge.make_bezier(*flatten(points), weights=weights)


def center_arc(center, radius, start_angle, arc_size):
    if not isinstance(arc_size, (int, float)):
        raise Unsupported('CenterArc up to a limit')
    if radius <= 0:
        raise ValueError('an arc needs a radius above 0')
    if abs(arc_size) > 360 or arc_size == 0:
        raise Unsupported('CenterArc of nothing or more than a whole turn')
    # clockwise ones run from the end back to the start, like build123d's
    if arc_size < 0 and arc_size != -360:
        raise Unsupported('CenterArc that goes clockwise')
    if abs(arc_size) == 360:
        return Edge.make_circle(radius, Plane(Vector(center)))
    start = radians(start_angle)
    plane = Plane(Vector(center))
    return Edge(GeomType.CIRCLE, (plane.origin, plane.x_dir * radius, plane.y_dir * radius, start, start + radians(arc_size)))


def three_point_arc(*points):
    points = flatten(points)
    if len(points) != 3:
        raise ValueError('ThreePointArc takes three points')
    return Edge.make_three_point_arc(*points)


def sagitta_arc(start_point, end_point, sagitta):
    start, end = Vector(start_point), Vector(end_point)
    across = (end - start).normalized().rotate(Axis.Z, 90 if sagitta > 0 else -90)
    return Edge.make_three_point_arc(start, (start + end) / 2 + across * abs(sagitta), end)


def radius_arc(start_point, end_point, radius, short_sagitta=True):
    half = (Vector(end_point) - Vector(start_point)).length / 2
    if abs(radius) < half:
        raise ValueError('Arc radius is not large enough to reach the end point.')
    root = sqrt(radius ** 2 - half ** 2)
    sagitta = abs(radius) - root if short_sagitta else -abs(radius) - root
    return sagitta_arc(start_point, end_point, sagitta if radius > 0 else -sagitta)


def tangent_arc(*points, tangent, tangent_from_first=True):
    start, end = _two(points, 'TangentArc')
    if not tangent_from_first:
        start, end = end, start
    return Edge.make_tangent_arc(start, tangent, end)


def jern_arc(start, tangent, radius, arc_size):
    start, tangent = Vector(start), Vector(tangent).normalized()
    if not isinstance(arc_size, (int, float)) or abs(arc_size) >= 360 or abs(tangent.Z) > 1e-9:
        raise Unsupported('JernArc up to a limit, all around, or out of the plane')
    middle = start + tangent.rotate(Axis.Z, 90 if arc_size > 0 else -90) * abs(radius)
    return Edge.make_tangent_arc(start, tangent, middle + (start - middle).rotate(Axis.Z, arc_size))


def polar_line(start, length, angle=None, direction=None):
    if not isinstance(length, (int, float)):
        raise Unsupported('PolarLine up to a limit')
    if angle is None and direction is None:
        raise ValueError('Either angle or direction must be provided')
    start = Vector(start)
    along = Vector(1, 0, 0).rotate(Axis.Z, angle) if direction is None else Vector(direction).normalized()
    return Edge.make_line(start, start + along * length)
