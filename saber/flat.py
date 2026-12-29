"""flat shapes. a loop is a ring of points, and the runs of points that came from one curve each, so that it is known which part
is a straight line and which is an arc around where. a sketch is a solid 1 thick, so that cutting and rounding it, and finding
its edges and corners, is the same as for any solid. extruding only stretches it"""
from math import atan2, cos, pi, radians, sin

import numpy as np
from manifold3d import CrossSection, FillRule, Manifold, OpType, triangulate

from .curves import ShapeList, Wire, chain, flatten, steps
from .kernel import Body, Face, number, reflection, solid_of
from .space import Align, GeomType, Location, Plane, Unsupported, Vector

LINE = 'line'  # what a straight run came from. an arc is ('arc', x, y, radius), anything else a tuple of its own


def is_arc(source):
    return source[0] == 'arc'


def positive(*sizes):
    if min(sizes) <= 0:
        raise ValueError(f'a size that is not above 0: {min(sizes)}')


class Loop:
    """`points`: n rows, the last one joins the first. `runs`: (source, first, last) with last > first, the first run
    starts at point 0 and the last one ends at n, which is point 0 again. `drawn`: for each run the direction in which its line
    was drawn, None if not known. it is x of a plane on the wall that is made from it"""
    __slots__ = 'points', 'runs', 'drawn'

    def __init__(self, points, runs, drawn=None):
        self.points, self.runs, self.drawn = points, runs, drawn or [None] * len(runs)

    @classmethod
    def polygon(cls, points):
        points = np.array(points, float)
        return cls(points, [(LINE, i, i + 1) for i in range(len(points))], [*(np.roll(points, -1, 0) - points)])

    @classmethod
    def join(cls, parts, drawn=None):
        """from (source, points with both ends) end to end"""
        points, runs, at = [], [], 0
        for source, piece in parts:
            points.append(np.asarray(piece, float)[:-1])
            runs.append((source, at, at + len(piece) - 1))
            at += len(piece) - 1
        return cls(np.concatenate(points), runs, drawn)

    def upwards(self):
        """all lines drawn towards +x or +y"""
        self.drawn = [way if way is None or way[0] + way[1] > 0 else -way for way in self.drawn]
        return self

    def area(self):
        x, y = self.points.T
        return float(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2

    def reversed(self):
        count = len(self.points)
        points = np.roll(self.points[::-1], 1, 0)
        return Loop(points, [(source, count - last, count - first) for source, first, last in reversed(self.runs)], self.drawn[::-1])

    def moved(self, by):
        """not for free curves, which are only known where they were drawn"""
        runs = [(source if source is LINE else ('arc', source[1] + by[0], source[2] + by[1], source[3]), first, last)
                for source, first, last in self.runs]
        return Loop(self.points + by, runs, self.drawn)


def prism(loops, x):
    """a solid from z = -1 to 0. `x`: of its flat ends, see Surface"""
    points = np.concatenate([loop.points for loop in loops])
    count, flat = len(points), np.asarray(triangulate([loop.points for loop in loops]), 'i8')
    cap = number(2, lambda i: (GeomType.PLANE, (0, 0, i - 1), (0, 0, 2 * i - 1), None, True, x))
    triangles, faces, base = [flat[:, ::-1], flat + count], [np.full(len(flat), cap), np.full(len(flat), cap + 1)], 0
    for loop in loops:
        ring = np.array([*range(base, base + len(loop.points)), base])
        triangles.append(grid(np.stack([ring, ring + count])))
        start = number(len(loop.runs), lambda i, loop=loop: wall(loop, i))
        faces.append(np.repeat(np.arange(start, start + len(loop.runs)), [2 * (last - first) for _, first, last in loop.runs]))
        base += len(loop.points)
    points = np.concatenate([np.column_stack([points, np.full(count, z)]) for z in (-1.0, 0.0)])
    return solid_of(points, np.concatenate(triangles), np.concatenate(faces))


def grid(index):
    """two triangles for each square between the rows and columns of point numbers"""
    a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]
    return np.stack([a, b, c, a, c, d], -1).reshape(-1, 3)


def wall(loop, run):
    """the surface above one run of a loop"""
    source, first, last = loop.runs[run]
    if source is LINE:
        a, b = loop.points[first], loop.points[last % len(loop.points)]
        x = loop.drawn[run]  # of a box it is up
        return GeomType.PLANE, (*a, 0), Vector(b[1] - a[1], a[0] - b[0], 0).normalized(), None, True, x, None, x is not None and len(x) == 2
    if is_arc(source):
        return GeomType.CYLINDER, (*source[1:3], 0), (0, 0, 1), source[3]
    return GeomType.OTHER, (0, 0, 0), (0, 0, 1), source, True, (1, 2, 0)  # x tells it from its mirror image


def outlines(face, place):
    """the loops of a flat face, in the x and y of `place`, which lies in it: the outline counterclockwise, holes the other way"""
    back = place.inverse()
    loops = [ring_loop(ring, back) for ring in face._loops()]
    return [loop if (loop.area() > 0) == (index == 0) else loop.reversed() for index, loop in enumerate(loops)]


def ring_loop(ring, back):
    """edges that go around, as chain() gives them, as a Loop in the x and y that `back` leads to. those of a sketch lie on a
    wall, which knows how they were drawn"""
    parts, drawn = [], []
    for edge, turned in ring:
        points = back.points(edge.polyline())
        if np.abs(points[:, 2]).max() > 1e-6:
            raise Unsupported('a face that is not flat')
        wall = next((face.surface for face in edge.on if face.kind == GeomType.OTHER or face.is_planar and
                     abs(face.surface.way.dot(edge.owner.place.z_axis.direction)) < 0.5), None) if isinstance(edge.owner, Sketch) else None
        source, way = LINE, None
        if edge.geom_type == GeomType.CIRCLE:
            middle = back.point(edge.arc_center)
            source = 'arc', middle.X, middle.Y, edge.radius
        elif not edge.is_line:
            source = 'curve', edge
            if wall and wall.kind == GeomType.OTHER:  # the same curve in the same place is still the same
                source = 'curve', wall.radius, back.point(wall.point)._key(), back.turn(wall.x)._key()
        else:
            way = wall.x if wall else None if edge.on else edge.data[1] - edge.data[0]
        parts.append((source, points[::-1, :2] if turned else points[:, :2]))
        drawn.append(way and np.array([*back.turn(way)][:2]))
    return Loop.join(parts, drawn)


FLIP = Location.of(((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0)), (0.0, 0.0, 0.0))


class Sketch(Body):
    """`solid` is in the x, y and z of `place`, from z = -1 to 0. `up`: is z of `place` known to be the way build123d would
    have it"""

    def __init__(self, solid=None, place=None, up=True):
        super().__init__(solid)
        self.place, self.up = place or Location(), up

    @classmethod
    def of(cls, loops, place=None, up=True, x=(1, 0, 0)):
        return Sketch(prism(loops, x), place, up)

    def in_place(self):
        return self.solid.transform(self.place.matrix())

    def normal(self):
        if not self.up:
            raise Unsupported('which side is up of a face made from lines that are not in a sketch')
        return self.place.z_axis.direction

    def faces(self):
        up = self.place.z_axis.direction
        return ShapeList(face for face in super().faces() if face.is_planar and face.surface.way.dot(up) > 0.5)

    def _edges_down(self):
        """what it has at its corners, as a solid"""
        way = self.place.z_axis.direction
        edges = {id(edge): edge for face in self._known()[0] for edge in face._edges if edge.is_line}.values()
        return [edge for edge in edges if abs((edge.data[1] - edge.data[0]).dot(way)) > 0.5
                and (edge.data[1] - edge.data[0]).cross(way).length < 1e-9]

    area = property(lambda self: self.solid.volume() if self.solid else 0.0)

    def moved(self, location):
        return Sketch(self.solid, Location(location) * self.place, self.up)

    def mirror(self, plane=Plane.XY):
        turn = Location.of(((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), (0.0, 0.0, 0.0))
        return Sketch(self.solid.transform(turn.matrix()), reflection(plane) * self.place * turn, self.up)

    def __neg__(self):
        """the same area, looking the other way"""
        return Sketch(self.solid.transform(Location.of(FLIP.rows, (0.0, 0.0, -1.0)).matrix()), self.place * FLIP, self.up)

    def _with(self, others, how):
        others = [other for other in ([others] if isinstance(others, Sketch) else others) if other._some()]
        if not self._some() and others and how == OpType.Add:
            self, *others = others
        if not others or not self._some():
            return Sketch() if how == OpType.Intersect else self
        solids = [self.solid]
        for other in others:
            to = self.place.inverse() * other.place
            if abs(to.rows[2][2]) < 1 - 1e-9 or abs(to.at[2]) > 1e-6:
                raise Unsupported('combining sketches that are not in one plane')
            if to.rows[2][2] < 0:
                if how == OpType.Add:
                    raise Unsupported('adding a face that looks down to one that looks up')
                self.normal(), other.normal()
                other = -other
                to = self.place.inverse() * other.place
            solids.append(other.solid.transform(to.matrix()))
        return Sketch(Manifold.batch_boolean(solids, how), self.place, self.up)

    def __add__(self, other):
        return self._with(other, OpType.Add)

    def __sub__(self, other):
        return self._with(other, OpType.Subtract)

    def __and__(self, other):
        return self._with(other, OpType.Intersect)


def sketches(things):
    """what can be extruded, from sketches and flat faces of solids"""
    out = []
    for thing in things:
        if isinstance(thing, Face):
            if not thing.is_planar:
                raise Unsupported('a sketch from a round face')
            place = Plane(thing.center(), thing.surface.x, thing.normal_at()).location
            thing = Sketch.of(outlines(thing, place), place, x=thing.surface.x and (1, 0, 0))
        if not isinstance(thing, Sketch):
            raise Unsupported(f'a sketch from {type(thing).__name__}')
        out.append(thing)
    return out


# the shapes there are

def aligned(loops, align, rotation=0.0, x=(1, 0, 0)):
    points = np.concatenate([loop.points for loop in loops])
    low, high = points.min(0), points.max(0)
    align = align if isinstance(align, tuple) else (align, align)
    move = np.array([{Align.MIN: -a, Align.CENTER: -(a + b) / 2, Align.MAX: -b}.get(how, 0.0) for a, b, how in zip(low, high, align)])
    if np.abs(move).max() > 1e-12:
        loops = [loop.moved(move) for loop in loops]
    sketch = Sketch.of(loops, x=x)
    return sketch.moved(Location((0, 0, 0), rotation)) if rotation else sketch


CENTERED = Align.CENTER, Align.CENTER


def _arc(x, y, radius, start, size):
    """as (source, points), counterclockwise for size > 0"""
    angle = start + np.linspace(0, 1, steps(radius, size) + 1) * size
    return ('arc', float(x), float(y), float(radius)), np.stack([x + radius * np.cos(angle), y + radius * np.sin(angle)], 1)


def circle(radius, align=CENTERED):
    positive(radius)
    return aligned([Loop.join([_arc(0, 0, radius, 0, 2 * pi)])], align)


def ellipse(x_radius, y_radius, rotation=0):
    positive(x_radius, y_radius)
    angle = np.linspace(0, 2 * pi, steps(max(x_radius, y_radius), 2 * pi) + 1)
    points = np.stack([x_radius * np.cos(angle), y_radius * np.sin(angle)], 1)
    return aligned([Loop.join([(('curve', object()), points)])], None, rotation)


def rectangle_loop(width, height):
    positive(width, height)
    x, y = width / 2, height / 2
    return Loop.polygon([(-x, -y), (x, -y), (x, y), (-x, y)]).upwards()


def rectangle(width, height, rotation=0, align=CENTERED):
    return aligned([rectangle_loop(width, height)], align, rotation)


def rectangle_rounded(width, height, radius, rotation=0, align=CENTERED):
    if width <= 2 * radius or height <= 2 * radius:
        raise ValueError('width and height must be > 2*radius')
    x, y = width / 2 - radius, height / 2 - radius
    corners = [_arc(a, b, radius, turn * pi / 2, pi / 2) for turn, (a, b) in enumerate(((x, y), (-x, y), (-x, -y), (x, -y)))]
    parts = [part for i, corner in enumerate(corners) for part in (corner, (LINE, [corner[1][-1], corners[(i + 1) % 4][1][0]]))]
    lines = [None, (1, 0), None, (0, 1)] * 2
    return aligned([Loop.join(parts, [way and np.array(way) for way in lines])], align, rotation)


def polygon(*points, rotation=0, align=None):
    points = np.array([[*point] for point in flatten(points)])
    if np.abs(points[:, 2]).max() > 1e-9:
        raise Unsupported('a Polygon out of the plane')
    if np.abs(points[0] - points[-1]).max() < 1e-6:
        points = points[:-1]
    if len(points) < 3:
        raise ValueError('a polygon needs three points')
    loop = Loop.polygon(points[:, :2])
    if loop.area() > 0:
        return aligned([_simple(loop)], align, rotation)
    return -aligned([_simple(loop.reversed())], align, rotation, x=(-1, 0, 0))  # clockwise is a face that looks down


def _simple(loop):
    if abs(CrossSection([loop.points], FillRule.Positive).area() - loop.area()) > 1e-6 * max(1, loop.area()):
        raise Unsupported('an outline that crosses itself')
    return loop


def regular_polygon(radius, side_count, major_radius=True, rotation=0, align=CENTERED):
    if side_count < 3:
        raise ValueError('RegularPolygon must have at least three sides')
    radius = radius if major_radius else radius / cos(pi / side_count)
    angle = np.arange(side_count) * 2 * pi / side_count + radians(rotation)
    points = radius * np.stack([np.cos(angle), np.sin(angle)], 1)
    # centered is around the middle of the circle here, not of the box
    return aligned([Loop.polygon(points)], tuple(None if how == Align.CENTER else how for how in (align if isinstance(align, tuple) else (align,) * 2)))


def slot(length, height, rotation=0, align=None):
    """`length`: between the middles of the round ends"""
    positive(length, height)
    end, start = _arc(length / 2, 0, height / 2, -pi / 2, pi), _arc(-length / 2, 0, height / 2, pi / 2, pi)
    way = np.array([1, 0])
    loop = Loop.join([end, (LINE, [end[1][-1], start[1][0]]), start, (LINE, [start[1][-1], end[1][0]])], [None, way, None, way])
    return aligned([loop], align, rotation)


def slot_center_to_center(center_separation, height, rotation=0):
    return slot(center_separation, height, rotation)


def slot_overall(width, height, rotation=0, align=CENTERED):
    return circle(width / 2) if width == height else slot(width - height, height, rotation, align)


def slot_arc(arc, height, rotation=0):
    edge = arc.edges().edge() if len(arc.edges()) == 1 else None
    if edge is None or edge.geom_type != GeomType.CIRCLE or abs(edge.normal().Z) < 1 - 1e-9:
        raise Unsupported('a slot along anything but one arc')
    middle, across, along, start, end = edge.data
    half, size, radius = height / 2, end - start, across.length
    if half >= radius or size > 2 * pi - 2 * half / radius - 1e-3:
        raise Unsupported('a slot along an arc that closes on itself')
    a = edge.spot(0) - middle
    first = atan2(a.Y, a.X)
    if edge.normal().Z < 0:
        first -= size
    last = first + size
    x, y = middle.X, middle.Y
    (outer, there), (inner, back) = _arc(x, y, radius + half, first, size), _arc(x, y, radius - half, last, -size)
    far = _arc(x + radius * cos(last), y + radius * sin(last), half, last, pi)
    near = _arc(x + radius * cos(first), y + radius * sin(first), half, first + pi, pi)
    return aligned([Loop.join([(outer, there), far, (inner, back), near])], None, rotation)


def face_from(edges):
    """the face inside of edges that go around once"""
    runs = chain([edge for thing in edges for edge in thing.edges()])
    if len(runs) != 1:
        raise Unsupported('a face of edges that do not go around once')
    points = np.concatenate([edge.polyline()[::-1 if turned else 1][:-1] for edge, turned in runs[0]])
    if not Wire._of([edge.reversed() if turned else edge for edge, turned in runs[0]]).is_closed:
        raise ValueError('a face needs edges that close')
    around = np.cross(points, np.roll(points, -1, 0)).sum(0)
    if np.linalg.norm(around) < 1e-9:
        raise ValueError('a face needs some area')
    normal = Vector(around).normalized()
    if abs(normal.Z) > 1 - 1e-9:
        place, up = Location((0, 0, points[0, 2])), True  # make_face turns it up, whichever way the lines go
    else:
        place, up = Plane(Vector(points[0]), z_dir=normal).location, False
    loop = ring_loop(runs[0], place.inverse())
    turned = loop.area() < 0
    loop = _simple(loop.reversed() if turned else loop)
    return Sketch.of([loop], place, up, x=(-1 if turned else 1, 0, 0) if up else None)
