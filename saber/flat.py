"""flat shapes. a loop is a ring of points, and the runs of points that came from one curve each, so that after cutting and
rounding it is still known which part is a straight line and which is an arc around where"""
from math import atan2, ceil, cos, hypot, pi, radians, sin, sqrt, tan

import numpy as np
from manifold3d import CrossSection, FillRule

from .curves import Curve, Edge, ShapeList, Vertex, Wire, flatten, steps
from .space import Known, TOLERANCE, Align, BoundBox, GeomType, Location, Plane, Unsupported, Vector

LINE = 'line'  # what a straight run came from. an arc is ('arc', x, y, radius), anything else a tuple of its own


def is_arc(source):
    return source[0] == 'arc'


def same_source(a, b):
    return a is b or a[0] == b[0] == 'arc' and max(abs(p - q) for p, q in zip(a[1:], b[1:])) < 1e-6


class Loop:
    """`points`: n rows, the last one joins the first. `runs`: (source, first, last) with last > first, the first run
    starts at point 0 and the last one ends at n, which is point 0 again"""
    __slots__ = 'points', 'runs', '_along'

    def __init__(self, points, runs):
        self.points, self.runs, self._along = points, runs, None

    @classmethod
    def polygon(cls, points):
        return cls(np.array(points, float), [(LINE, i, i + 1) for i in range(len(points))])

    @classmethod
    def join(cls, parts):
        """from (source, points with both ends) end to end"""
        points, runs, at = [], [], 0
        for source, piece in parts:
            points.append(np.asarray(piece, float)[:-1])
            runs.append((source, at, at + len(piece) - 1))
            at += len(piece) - 1
        return cls(np.concatenate(points), runs)

    def area(self):
        x, y = self.points.T
        return float(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2

    def reversed(self):
        count = len(self.points)
        points = np.roll(self.points[::-1], 1, 0)
        return Loop(points, [(source, count - last, count - first) for source, first, last in reversed(self.runs)])

    def piece(self, first, last):
        return self.points[np.arange(first, last + 1) % len(self.points)]

    def corners(self):
        """the points where one run ends and the next starts. a circle has one, where its seam is"""
        return [first for _, first, _ in self.runs]

    def changed(self, turn, move, scale=1.0):
        """turn: 2 x 2, that keeps shapes similar"""
        points = self.points @ np.asarray(turn).T + move
        runs = []
        for source, first, last in self.runs:
            if is_arc(source):
                x, y = np.asarray(turn) @ source[1:3] + move
                source = 'arc', float(x), float(y), source[3] * scale
            elif source is not LINE and (np.abs(turn - np.eye(2)).max() > 1e-9 or np.abs(move).max() > 1e-9):
                source = 'curve', source, (np.round([*turn, move], 6) + 0.0).tolist()  # not where it was, so not the same
            runs.append((source, first, last))
        return Loop(points, runs)

    def along(self):
        """for every point the direction in which the edge before it arrives, and in which the one after it leaves"""
        if self._along is None:
            self._along = self._ways()
        return self._along

    def _ways(self):
        ahead = np.roll(self.points, -1, 0) - self.points
        ahead /= np.hypot(*ahead.T)[:, None]
        leave, arrive = ahead.copy(), np.roll(ahead, 1, 0)
        for source, first, last in self.runs:
            if source is LINE:
                continue
            index = np.arange(first, last + 1) % len(self.points)
            if is_arc(source):
                out = self.points[index] - source[1:3]
                out /= np.hypot(*out.T)[:, None]
                along = np.stack([-out[:, 1], out[:, 0]], 1)
                if along[0] @ ahead[first] < 0:
                    along = -along
            else:
                along = arrive[index] + leave[index]
                along[0] = 2 * ahead[first] - ahead[(first + 1) % len(self.points)] if last - first > 1 else ahead[first]
                along[-1] = 2 * arrive[index[-1]] - arrive[index[-2]] if last - first > 1 else arrive[index[-1]]
                along /= np.hypot(*along.T)[:, None]
            leave[index[:-1]], arrive[index[1:]] = along[:-1], along[1:]
        return arrive, leave

    def inward(self):
        """how each point moves when the whole loop is moved inwards by 1 (a hole: into the material)"""
        arrive, leave = self.along()
        both = arrive + leave
        size = 1 + (arrive * leave).sum(1)
        if size.min() < 0.02:
            raise Unsupported('moving a very sharp corner sideways')
        # where an arc meets something at an angle the corner does not move along a straight line
        for source, first, last in self.runs:
            if source is not LINE:
                for corner in (first, last % len(self.points)):
                    if abs(arrive[corner] @ leave[corner]) < 1 - 1e-5:
                        raise Unsupported('a chamfer, fillet or offset where a curve meets something at an angle')
        return np.stack([-both[:, 1], both[:, 0]], 1) / size[:, None]

    def inset(self, by, inward=None):
        inward = self.inward() if inward is None else inward
        runs = []
        for source, first, last in self.runs:
            if is_arc(source):
                # towards the middle if that is on the inside
                radius = source[3] - by * (1 if self._bulges(source, first) else -1)
                if radius < -TOLERANCE:
                    raise Unsupported('a chamfer, fillet or offset larger than an arc')
                source = *source[:3], radius
            elif source is not LINE:
                source = 'curve', object()
            runs.append((source, first, last))
        return Loop(self.points + inward * by, runs)

    def _bulges(self, source, first):
        a, b = self.points[first], self.points[(first + 1) % len(self.points)]
        return (b[0] - a[0]) * (source[2] - a[1]) - (b[1] - a[1]) * (source[1] - a[0]) > 0


def check_moved(before, after):
    """an offset is only right if no edge turned around and nothing ran into anything else"""
    for old, new in zip(before, after):
        a, b = (np.roll(loop.points, -1, 0) - loop.points for loop in (old, new))
        if ((a * b).sum(1) < -1e-9).any():
            raise Unsupported('a chamfer, fillet or offset that swallows an edge')
    area = sum(loop.area() for loop in after)
    if area <= 1e-9 or abs(CrossSection([loop.points for loop in after], FillRule.Positive).area() - area) > 1e-5 * max(1, area):
        raise Unsupported('a chamfer, fillet or offset that runs into itself')


def meet(loops, others, how):
    """add, subtract or intersect two sets of loops, and find out again what each piece of the outcome came from"""
    a, b = (CrossSection([loop.points for loop in group], FillRule.Positive) for group in (loops, others))
    rings = {'+': a.__add__, '-': a.__sub__, '^': a.__xor__}[how](b).to_polygons()
    sources = [*loops, *others]
    known = {}  # corner -> the edges it is an end of, as (loop, index)
    for which, loop in enumerate(sources):
        count = len(loop.points)
        for index, (x, y) in enumerate(loop.points.round(6).tolist()):
            known.setdefault((x + 0.0, y + 0.0), []).extend(((which, index), (which, (index - 1) % count)))
    starts = np.concatenate([loop.points for loop in sources])
    ends = np.concatenate([np.roll(loop.points, -1, 0) for loop in sources])
    names = [(which, index) for which, loop in enumerate(sources) for index in range(len(loop.points))]
    ahead = ends - starts
    sizes = (ahead * ahead).sum(1)
    run_of = []
    for loop in sources:
        owner = [None] * len(loop.points)
        for number, (_, first, last) in enumerate(loop.runs):
            owner[first:last] = [number] * (last - first)
        run_of.append(owner)

    def edges_at(point):
        """all edges that go through a point"""
        along = np.clip(((point - starts) * ahead).sum(1) / sizes, 0, 1)
        away = starts + ahead * along[:, None] - point
        return {names[index] for index in np.flatnonzero((away * away).sum(1) < 1e-11)}

    out = []
    for ring in rings:
        if len(ring) < 3:
            continue
        on = [set(known.get((x + 0.0, y + 0.0), ())) for x, y in ring.round(6).tolist()]
        full = [False] * len(ring)
        tags = []
        for index in range(len(ring)):
            following = (index + 1) % len(ring)
            shared = on[index] & on[following]
            if not shared:  # one of them is new, or lies on an edge of the other shape
                for end in (index, following):
                    if not full[end]:
                        on[end], full[end] = edges_at(ring[end]), True
                shared = on[index] & on[following]
            if shared:
                which, edge = min(shared)
                number = run_of[which][edge]
                tags.append((sources[which].runs[number][0], which, number))
                continue
            # two straight edges in one line became one
            step = ring[following] - ring[index]
            step /= hypot(*step)
            for which, edge in on[index]:
                number = run_of[which][edge]
                if sources[which].runs[number][0] is LINE:
                    line = np.roll(sources[which].points, -1, 0)[edge] - sources[which].points[edge]
                    if abs(line[0] * step[1] - line[1] * step[0]) < 1e-5 * hypot(*line):
                        tags.append((LINE, which, number))
                        break
            else:
                raise Unsupported('a sketch whose outlines nearly touch')
        out.append(_runs(np.array(ring), tags))
    return out


def _runs(points, tags):
    """neighbouring edges from the same line or arc are one run"""
    count = len(points)

    def joined(i):
        (a, *whose), (b, *other) = tags[i - 1], tags[i]
        if a is LINE and b is LINE:
            p, q = points[i] - points[i - 1], points[(i + 1) % count] - points[i]
            return abs(p[0] * q[1] - p[1] * q[0]) < 1e-7 * hypot(*p) * hypot(*q) and p @ q > 0
        return same_source(a, b) if is_arc(a) and is_arc(b) else a is not LINE and b is not LINE and whose == other
    breaks = [i for i in range(count) if not joined(i)]
    start = breaks[0] if breaks else 0
    order = [(start + i) % count for i in range(count)]
    keep, runs = [], []
    for i in order:
        if not runs or not joined(i):
            runs.append([tags[i][0], len(keep), len(keep) + 1])
            keep.append(i)
        elif tags[i][0] is LINE:
            continue  # the point in the middle of a straight line goes
        else:
            runs[-1][2] += 1
            keep.append(i)
    return Loop(points[keep], [tuple(run) for run in runs])


def nest(loops):
    """outlines with the holes that are in them, as lists of loops with the outline first"""
    outer = [[loop] for loop in loops if loop.area() > 0]
    for hole in loops:
        if hole.area() > 0:
            continue
        inside = [group for group in outer if _inside(hole.points[0], group[0].points)]
        if not inside:
            raise Unsupported('a hole outside of everything')
        min(inside, key=lambda group: group[0].area()).append(hole)
    return outer


def _inside(point, ring):
    x, y = (ring - point).T
    a, b = np.roll(x, -1), np.roll(y, -1)
    cross = (y > 0) != (b > 0)
    return bool(((x[cross] - y[cross] * (a - x)[cross] / (b - y)[cross]) > 0).sum() % 2)


def _box(loops):
    points = np.concatenate([loop.points for loop in loops])
    return points.min(0), points.max(0)


def _apart(a, b):
    (low, high), (other_low, other_high) = _box(a), _box(b)
    return (low > other_high + 1e-6).any() or (other_low > high + 1e-6).any()


class Face(Known):
    """a flat face: loops in the x and y of `place`, the outline first and counterclockwise. `up`: is z of `place` known to
    be the way build123d would have it"""
    geom_type = GeomType.PLANE
    owner = None

    def __init__(self, loops=None, place=None, up=True):
        if not isinstance(loops, list):
            if isinstance(loops, (Edge, Wire)):
                made = face_from(loops)
                loops, place, up = made.loops, made.place, made.up
            else:
                raise Unsupported('Face made from this')
        self.loops, self.place, self.up = loops, place or Location(), up

    def workplane(self):
        self._sure()
        return self.center(), self.place.x_axis.direction, self.place.z_axis.direction

    def _sure(self):
        if not self.up:
            raise Unsupported('which side is up of a face made from lines that are not in a sketch')

    area = property(lambda self: sum(loop.area() for loop in self.loops))
    is_planar = True

    def center(self, center_of=None):
        if center_of is not None:
            raise Unsupported('Face.center(center_of)')
        return self.place.point((*_centroid(self.loops), 0))

    def normal_at(self, *_):
        self._sure()
        return self.place.z_axis.direction

    def faces(self):
        return ShapeList([self], known=True)

    face = lambda self: self
    solids = lambda self: ShapeList()

    def _runs_along(self, way, flat, tolerance):
        return self.place.z_axis.direction.cross(way).length <= max(tolerance, 1e-9)

    def wires(self):
        return ShapeList(Wire(loop_edges(loop, self.place, self), owner=self) for loop in self.loops)

    def outer_wire(self):
        return Wire(loop_edges(self.loops[0], self.place, self), owner=self)

    def inner_wires(self):
        return ShapeList(Wire(loop_edges(loop, self.place, self), owner=self) for loop in self.loops[1:])

    def edges(self):
        return ShapeList(edge for loop in self.loops for edge in loop_edges(loop, self.place, self))

    def vertices(self):
        return ShapeList(Vertex(self.place.point((*loop.points[at], 0)), owner=self)
                         for loop in self.loops for at in loop.corners())

    def bounding_box(self):
        return loops_box(self.loops, self.place)

    def moved(self, location):
        return Face(self.loops, Location(location) * self.place, self.up)

    def __rmul__(self, other):
        return self.moved(other.location) if isinstance(other, Plane) else NotImplemented

    def __neg__(self):
        turned = Location.of(((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0)), (0.0, 0.0, 0.0))
        flip = ((1, 0), (0, -1))
        return Face([loop.changed(flip, 0).reversed() for loop in self.loops], self.place * turned, self.up)

    def __add__(self, other):
        return Sketch([self]) + other

    def __sub__(self, other):
        return Sketch([self]) - other

    def __and__(self, other):
        return Sketch([self]) & other


def loose_ring(loop, run):
    """a whole circle that doesn't start at its x, which can be how it was turned, or just what a 2D boolean gave"""
    source, first, last = run
    if not is_arc(source) or last - first < len(loop.points):
        return False
    return abs(loop.points[first][1] - source[2]) > 1e-9 or loop.points[first][0] < source[1]


def loop_edges(loop, place, owner):
    """the exact edges of a loop, in space"""
    return [loop_edge(loop, run, place, owner) for run in loop.runs]


def loop_edge(loop, run, place, owner=None):
    """the exact edge of one run"""
    source, first, last = run
    if source is LINE:
        a, b = loop.points[first], loop.points[last % len(loop.points)]
        edge = Edge(GeomType.LINE, (place.point((*a, 0)), place.point((*b, 0))))
    elif is_arc(source):
        _, x, y, radius = source
        a, b, c = loop.points[first], loop.points[first + 1 if first + 1 < len(loop.points) else 0], loop.points[last % len(loop.points)]
        left = (a[0] - x) * (b[1] - y) - (a[1] - y) * (b[0] - x) > 0
        start, end = atan2(a[1] - y, a[0] - x), atan2(c[1] - y, c[0] - x)
        size = (end - start if left else start - end) % (2 * pi)
        if last - first == len(loop.points) or size < 1e-9:
            size = 2 * pi
        across = place.turn((cos(start), sin(start), 0)) * radius
        along = place.turn((-sin(start), cos(start), 0)) * (radius if left else -radius)
        edge = Edge(GeomType.CIRCLE, (place.point((x, y, 0)), across, along, 0.0, size))
        edge.loose = loose_ring(loop, run)
    else:
        edge = Edge(GeomType.OTHER, None)
        edge.points = np.array([[*place.point((*point, 0))] for point in loop.piece(first, last)])
        edge.__class__ = Traced
    edge.owner = owner
    return edge


class Traced(Edge):
    """an edge known only by points along it"""

    def at(self, t):
        points = self.points
        size = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        t = np.asarray(t, float) * size[-1]
        index = np.clip(np.searchsorted(size, t, 'right') - 1, 0, len(points) - 2)
        step = np.diff(points, axis=0)[index]
        return points[index] + step * ((t - size[index]) / (size[index + 1] - size[index]))[:, None], step

    length = property(lambda self: float(np.linalg.norm(np.diff(self.points, axis=0), axis=1).sum()))

    def _param(self, where):
        return where

    def polyline(self):
        return self.points

    def _with(self, point, turn):
        edge = Traced(self.geom_type, None)
        edge.points = np.array([[*point(Vector(row))] for row in self.points])
        return edge

    def reversed(self):
        edge = Traced(self.geom_type, None)
        edge.points = self.points[::-1]
        return edge


def _centroid(loops):
    x = y = whole = 0.0
    for loop in loops:
        a, b = loop.points.T
        c, d = np.roll(a, -1), np.roll(b, -1)
        cross = a * d - c * b
        x, y, whole = x + float((a + c) @ cross), y + float((b + d) @ cross), whole + float(cross.sum())
    return x / (3 * whole), y / (3 * whole)


def loops_box(loops, place):
    low, high = _box(loops)
    if place.still:
        x, y, z = place.at
        return BoundBox((low[0] + x, low[1] + y, z), (high[0] + x, high[1] + y, z))
    points = np.concatenate([loop.points for loop in loops])
    points = points @ np.array(place.rows)[:, :2].T + place.at
    return BoundBox(points.min(0), points.max(0))


class Sketch(Known):
    """flat faces, side by side"""
    owner = None

    def __init__(self, faces=()):
        self._faces = [part for face in faces for part in (face._faces if isinstance(face, Sketch) else [face])]
        for face in self._faces:
            if not isinstance(face, Face):
                raise Unsupported('a Sketch made from this')

    def __bool__(self):
        return bool(self._faces)

    def __iter__(self):
        return iter(self._faces)

    def faces(self):
        return ShapeList(self._faces)

    def face(self):
        return self.faces().face()

    area = property(lambda self: sum(face.area for face in self._faces))
    solids = lambda self: ShapeList()
    wires = lambda self: self.faces().wires()
    wire = lambda self: self.faces().wire()

    def edges(self):
        edges = self.faces().edges()
        for edge in edges:
            edge.owner = self
        return edges

    def vertices(self):
        corners = self.faces().vertices()
        for corner in corners:
            corner.owner = self
        return corners

    edge = lambda self: self.edges().edge()
    vertex = lambda self: self.vertices().vertex()

    def center(self, center_of=None):
        if center_of is not None:
            raise Unsupported('Sketch.center(center_of)')
        return sum((face.center() * face.area for face in self._faces), Vector()) / self.area

    def workplane(self):
        return self.face().workplane()

    def bounding_box(self):
        boxes = [face.bounding_box() for face in self._faces]
        return BoundBox(np.min([[*box.min] for box in boxes], 0), np.max([[*box.max] for box in boxes], 0))

    def moved(self, location):
        return Sketch([face.moved(location) for face in self._faces])

    def __rmul__(self, other):
        return self.moved(other.location) if isinstance(other, Plane) else NotImplemented

    def mirror(self, plane=Plane.XZ):
        out = []
        for face in self._faces:
            # turned over in its own x, and then put where the mirror puts it
            z = plane.z_dir
            turn = lambda vector: vector - z * (2 * vector.dot(z))
            x, y, up = (turn(axis.direction) for axis in (face.place.x_axis, face.place.y_axis, face.place.z_axis))
            at = turn(face.place.position - plane.origin) + plane.origin
            if abs(up.dot(face.place.z_axis.direction)) < 1 - 1e-9:
                raise Unsupported('mirroring a sketch out of its plane')
            place = Location.of(tuple(zip(-x, y, x.cross(y) * -1)), tuple(at))
            out.append(Face([loop.changed(((-1, 0), (0, 1)), 0).reversed() for loop in face.loops], place, face.up))
        return Sketch(out)

    def _meet(self, others, how):
        faces = [face for other in (others if isinstance(others, (list, tuple)) else [others]) for face in other.faces()]
        if not self._faces:
            return Sketch(faces) if how == '+' else Sketch()
        if not faces:
            return self if how != '^' else Sketch()
        place = self._faces[0].place
        back = place.inverse()
        mine, theirs = [], []
        for face, group in [(face, mine) for face in self._faces] + [(face, theirs) for face in faces]:
            to = back * face.place
            if abs(to.rows[2][2]) < 1 - 1e-9 or abs(to.at[2]) > 1e-6:
                raise Unsupported('combining sketches that are not in one plane')
            if to.rows[2][2] < 0:
                if not (face.up and self._faces[0].up):
                    raise Unsupported('combining faces that look opposite ways')
                face = -face
                to = back * face.place
            turn = np.array(to.rows)[:2, :2]
            group.append(face.loops if to.still and not any(to.at) else
                         [loop.changed(turn, to.at[:2]) for loop in face.loops])
        # shapes that are apart need no work
        if how == '+':
            groups = mine
            for new in theirs:
                near = [group for group in groups if not _apart(group, new)]
                if near:
                    groups = [group for group in groups if not any(group is one for one in near)]
                    groups += nest(meet([loop for group in near for loop in group], new, '+'))
                else:
                    groups = [*groups, new]
        else:
            tool = [loop for group in _merged(theirs) for loop in group]
            groups = []
            for group in mine:
                if _apart(group, tool):
                    groups += [group] if how == '-' else []
                else:
                    groups += nest(meet(group, tool, how))
        return Sketch([Face(group, place, self._faces[0].up) for group in groups])

    def __add__(self, other):
        return self._meet(other, '+')

    def __sub__(self, other):
        return self._meet(other, '-')

    def __and__(self, other):
        return self._meet(other, '^')

    def __radd__(self, other):
        return self if not other else NotImplemented


def _merged(groups):
    out = groups[:1]
    for new in groups[1:]:
        near = [group for group in out if not _apart(group, new)]
        out = [group for group in out if not any(group is one for one in near)]
        out += nest(meet([loop for group in near for loop in group], new, '+')) if near else [new]
    return out


# the shapes there are

def aligned(loops, align, rotation=0.0):
    if align is not None:
        align = align if isinstance(align, tuple) else (align, align)
        low, high = _box(loops)
        move = [{Align.MIN: -a, Align.CENTER: -(a + b) / 2, Align.MAX: -b}.get(how, 0.0) for a, b, how in zip(low, high, align)]
        if any(abs(by) > 1e-12 for by in move):
            loops = [loop.changed(((1, 0), (0, 1)), np.array(move)) for loop in loops]
    if rotation:
        rows = Location((0, 0, 0), rotation).rows
        loops = [loop.changed([rows[0][:2], rows[1][:2]], 0) for loop in loops]
    return Sketch([Face(loops)])


CENTERED = Align.CENTER, Align.CENTER


def _arc(x, y, radius, start, size):
    """as (source, points), counterclockwise for size > 0"""
    angle = start + np.linspace(0, 1, steps(radius, size) + 1) * size
    return ('arc', float(x), float(y), float(radius)), np.stack([x + radius * np.cos(angle), y + radius * np.sin(angle)], 1)


def circle(radius, align=CENTERED):
    if radius <= 0:
        raise ValueError('a circle needs a radius above 0')
    return aligned([Loop.join([_arc(0, 0, radius, 0, 2 * pi)])], None if align == CENTERED else align)


def ellipse(x_radius, y_radius, rotation=0, align=CENTERED):
    if min(x_radius, y_radius) <= 0:
        raise ValueError('an ellipse needs radii above 0')
    angle = np.linspace(0, 2 * pi, steps(max(x_radius, y_radius), 2 * pi) + 1)
    points = np.stack([x_radius * np.cos(angle), y_radius * np.sin(angle)], 1)
    return aligned([Loop.join([(('curve', object()), points)])], None if align == CENTERED else align, rotation)


def _rectangle(width, height):
    if width <= 0 or height <= 0:
        raise ValueError('a rectangle needs sizes above 0')
    x, y = width / 2, height / 2
    return Loop.polygon([(-x, -y), (x, -y), (x, y), (-x, y)])


def rectangle(width, height, rotation=0, align=CENTERED):
    return aligned([_rectangle(width, height)], None if align == CENTERED else align, rotation)


def rectangle_rounded(width, height, radius, rotation=0, align=CENTERED):
    if width <= 2 * radius or height <= 2 * radius:
        raise ValueError('width and height must be > 2*radius')
    loop = _rectangle(width, height)
    return aligned([round_corners(loop, range(4), radius)], None if align == CENTERED else align, rotation)


def polygon(*points, rotation=0, align=None):
    points = [(point.X, point.Y, point.Z) for point in flatten(points)]
    if any(abs(z) > 1e-9 for _, _, z in points):
        raise Unsupported('a Polygon out of the plane')
    points = [point[:2] for point in points]
    if hypot(points[0][0] - points[-1][0], points[0][1] - points[-1][1]) < 1e-6:
        points = points[:-1]
    if len(points) < 3:
        raise ValueError('a polygon needs three points')
    loop = Loop.polygon(points)
    area = loop.area()
    # one that crosses itself is not a face
    if abs(CrossSection([loop.points], FillRule.NonZero).area() - abs(area)) > 1e-6 * max(1, abs(area)):
        raise Unsupported('a polygon that crosses itself')
    if area > 0:
        return aligned([loop], align, rotation)
    # clockwise is a face that looks down
    sketch = aligned([loop.reversed()], align, rotation)
    return Sketch([_seen_from_below(sketch._faces[0])])


def _seen_from_below(face):
    """the same area, looking the other way"""
    return -face


def regular_polygon(radius, side_count, major_radius=True, rotation=0, align=CENTERED):
    if side_count < 3:
        raise ValueError('RegularPolygon must have at least three sides')
    radius = radius if major_radius else radius / cos(pi / side_count)
    angles = [i * 2 * pi / side_count + radians(rotation) for i in range(side_count)]
    points = np.array([(radius * cos(angle), radius * sin(angle)) for angle in angles])
    align = align if isinstance(align, tuple) else (align, align)
    low, high = points.min(0), points.max(0)
    # centered is around the middle of the circle here, not of the box
    points += [{Align.MIN: -a, Align.MAX: -b}.get(how, 0.0) for a, b, how in zip(low, high, align)]
    return Sketch([Face([Loop.polygon(points)])])


def trapezoid(width, height, left_side_angle, right_side_angle=None, rotation=0, align=CENTERED):
    right_side_angle = right_side_angle or left_side_angle
    left, right = (0 if angle == 90 else height / tan(radians(angle)) for angle in (left_side_angle, right_side_angle))
    half = width / 2
    points = [(-half - min(left, 0), -height / 2), (half + min(right, 0), -height / 2),
              (half - max(right, 0), height / 2), (-half + max(left, 0), height / 2)]
    if points[0][0] >= points[1][0] or points[3][0] >= points[2][0]:
        raise ValueError('Trapezoid invalid - change angles')
    return aligned([Loop.polygon(points)], align, rotation)


def slot(ax, ay, bx, by, radius):
    """around the line from a to b"""
    turn = atan2(by - ay, bx - ax)
    end, start = _arc(bx, by, radius, turn - pi / 2, pi), _arc(ax, ay, radius, turn + pi / 2, pi)
    return Loop.join([end, (LINE, [end[1][-1], start[1][0]]), start, (LINE, [start[1][-1], end[1][0]])])


def slot_overall(width, height, rotation=0, align=CENTERED):
    if width < height:
        raise ValueError('Slot requires that width > height')
    if width == height:
        return circle(width / 2)
    half = (width - height) / 2
    return aligned([slot(-half, 0, half, 0, height / 2)], align, rotation)


def slot_center_to_center(center_separation, height, rotation=0):
    if center_separation <= 0:
        raise ValueError('Requires center_separation > 0')
    return aligned([slot(-center_separation / 2, 0, center_separation / 2, 0, height / 2)], None, rotation)


def slot_center_point(center, point, height, rotation=0):
    center, point = Vector(center), Vector(point)
    other = center * 2 - point
    return aligned([slot(other.X, other.Y, point.X, point.Y, height / 2)], None, rotation)


def slot_curve(curve, height, rotation=0):
    edge = curve.edges().edge() if len(curve.edges()) == 1 else None
    if edge is not None and edge.is_line:
        a, b = edge.data
        return aligned([slot(a.X, a.Y, b.X, b.Y, height / 2)], None, rotation)
    if edge is None or edge.geom_type != GeomType.CIRCLE or abs(edge.normal().Z) < 1 - 1e-9:
        raise Unsupported('a slot along anything but one line or arc')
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


# corners

def round_corners(loop, corners, radius, flat=None):
    """fillet the corners, given as indexes into the points, or with `flat` cut them off with two lengths"""
    if not flat and radius <= 0:
        raise ValueError('a fillet needs a radius above 0')
    count, corners = len(loop.points), set(corners)
    before = {last % count: (source, first, last) for source, first, last in loop.runs}
    after = {first: (source, first, last) for source, first, last in loop.runs}
    cuts, used = {}, {}
    for corner in corners:
        (source, first, last), (next_source, next_first, next_last) = before[corner], after[corner]
        if source is not LINE or next_source is not LINE:
            raise Unsupported('a fillet or chamfer in a sketch between anything but straight lines')
        point, a, b = loop.points[corner], loop.points[first], loop.points[next_last % count]
        (ux, uy), (vx, vy) = a - point, b - point
        size, next_size = hypot(ux, uy), hypot(vx, vy)
        ux, uy, vx, vy = ux / size, uy / size, vx / next_size, vy / next_size
        dot, cross = ux * vx + uy * vy, ux * vy - uy * vx
        if abs(cross) < 1e-6:
            raise Unsupported('a fillet or chamfer where a line just goes on')
        px, py = point
        if flat:
            one, two = flat
            cuts[corner] = (LINE, [(px + ux * one, py + uy * one), (px + vx * two, py + vy * two)])
        else:
            half = sqrt((1 + dot) / (1 - dot))  # 1 / tan of half the angle
            one = two = radius * half
            sx, sy, ex, ey = px + ux * one, py + uy * one, px + vx * two, py + vy * two
            side = radius if cross < 0 else -radius  # the middle is to the left of the way in when it turns left
            mx, my = sx + uy * side, sy - ux * side
            start, end = atan2(sy - my, sx - mx), atan2(ey - my, ex - mx)
            turn = (end - start) % (2 * pi)
            turn = turn - 2 * pi if turn > pi else turn
            source, piece = _arc(mx, my, radius, start, turn)
            piece[0], piece[-1] = (sx, sy), (ex, ey)
            cuts[corner] = (source, piece)
        for key, length, whole in (((first, last), one, size), ((next_first, next_last), two, next_size)):
            used[key] = used.get(key, 0) + length
            if used[key] > whole + 1e-9:
                raise ValueError('Failed creating a fillet or chamfer that size, try a smaller one')
            if used[key] > whole - 1e-6:
                raise Unsupported('a fillet or chamfer that takes up all of a line')
    parts = []
    for source, first, last in loop.runs:
        piece = loop.piece(first, last)
        if first in cuts:
            parts.append(cuts[first])
            piece = np.concatenate([[cuts[first][1][-1]], piece[1:]])
        if last % count in cuts:
            piece = np.concatenate([piece[:-1], [cuts[last % count][1][0]]])
        parts.append((source, piece))
    return Loop.join(parts)


def corner_change(sketch, vertices, radius, flat=None):
    """fillet or chamfer the corners of a sketch"""
    left = [Vector(vertex) for vertex in vertices]
    faces = []
    for face in sketch._faces:
        back, loops = face.place.inverse(), []
        wanted = [back.point(vertex) for vertex in left]
        for loop in face.loops:
            at = loop.corners()
            places = loop.points[at]
            chosen = [at[int(near)] for point in wanted if abs(point.Z) < 1e-6
                      for near in np.flatnonzero(np.hypot(*(places - (point.X, point.Y)).T) < 1e-6)]
            loops.append(round_corners(loop, chosen, radius, flat) if chosen else loop)
        faces.append(Face(loops, face.place, face.up))
    changed = Sketch(faces)
    for face in faces:
        check_moved([], face.loops)
    return changed


def offset_face(face, amount, round_outside=True):
    """moved outwards by `amount`. the corners become arcs, or stay sharp"""
    loops = []
    for loop in face.loops:
        sharp = loop.inset(-amount)
        if round_outside:
            arrive, leave = loop.along()
            turn = arrive[:, 0] * leave[:, 1] - arrive[:, 1] * leave[:, 0]
            parts = []
            for source, first, last in sharp.runs:
                corner = first
                if turn[corner] * amount > 1e-6:
                    x, y = loop.points[corner]
                    start = atan2(-arrive[corner, 0], arrive[corner, 1])
                    size = atan2(turn[corner], arrive[corner] @ leave[corner])
                    if amount < 0:
                        start += pi
                    parts.append(_arc(x, y, abs(amount), start, size))
                piece = sharp.piece(first, last).copy()
                for end, at in ((0, first), (-1, last % len(loop.points))):
                    if turn[at] * amount > 1e-6:
                        way = leave[at] if end == 0 else arrive[at]
                        piece[end] = loop.points[at] + amount * np.array([way[1], -way[0]])
                parts.append((source, piece))
            loops.append(Loop.join(parts))
        else:
            loops.append(sharp)
        check_moved([loop], [sharp]) if loop.area() > 0 else None
    check_moved([], loops)
    return Face(loops, face.place, face.up)


# from lines

def face_from(edges):
    """the face inside of edges that go around once"""
    wires = Curve([edges] if isinstance(edges, (Edge, Wire)) else edges).wires()
    if len(wires) != 1:
        raise Unsupported('a face of edges that do not go around once')
    wire = list.__getitem__(wires, 0)
    if not wire.is_closed:
        raise ValueError('a face needs edges that close')
    lines = [(edge, edge.polyline()) for edge in wire._edges]
    ring = np.concatenate([points[:-1] for _, points in lines])
    around = np.cross(ring, np.roll(ring, -1, 0)).sum(0)
    size = np.linalg.norm(around)
    if size < 1e-9:
        raise ValueError('a face needs some area')
    normal = Vector(around / size)
    if abs(normal.Z) > 1 - 1e-9:
        place, up = Location((0, 0, ring[0, 2])), True  # make_face turns it up, whichever way the lines go
    else:
        place, up = Plane(Vector(ring[0]), z_dir=normal).location, False
    back = place.inverse()
    rows, at = np.array(back.rows), np.array(back.at)
    parts = []
    for edge, points in lines:
        flat = points @ rows.T + at
        if np.abs(flat[:, 2]).max() > 1e-6:
            raise Unsupported('a face that is not flat')
        source = LINE
        if edge.geom_type == GeomType.CIRCLE:
            middle = back.point(edge.arc_center)
            source = 'arc', middle.X, middle.Y, edge.radius
        elif not edge.is_line:
            source = 'curve', edge
        parts.append((source, flat[:, :2]))
    loop = Loop.join(parts)
    if loop.area() < 0:
        loop = loop.reversed()
    if abs(CrossSection([loop.points], FillRule.Positive).area() - loop.area()) > 1e-6 * max(1, loop.area()):
        raise Unsupported('a face with an outline that crosses itself')
    return Face([loop], place, up)
