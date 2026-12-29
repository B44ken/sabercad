"""flat shapes. a loop is a ring of points, and the runs of points that came from one curve each, so that it is known which part
is a straight line and which is an arc around where. a sketch is a solid 1 thick, so that cutting and rounding it, and finding
its edges and corners, is the same as for any solid. extruding only stretches it"""
from math import atan2, cos, hypot, pi, radians, sin

import numpy as np
from manifold3d import CrossSection, FillRule, Manifold, OpType, triangulate

from .curves import ShapeList, Wire, chain, flatten, steps
from .kernel import Body, Face, number, reflection, solid_of
from .space import TOLERANCE, Align, BoundBox, GeomType, Location, Plane, Unsupported, Vector

LINE = 'line'  # what a straight run came from. an arc is ('arc', x, y, radius), anything else a tuple of its own


def is_arc(source):
    return source[0] == 'arc'


class Loop:
    """`points`: n rows, the last one joins the first. `runs`: (source, first, last) with last > first, the first run
    starts at point 0 and the last one ends at n, which is point 0 again. `drawn`: for each run the direction in which its line
    was drawn, None if not known. it is x of a plane on the wall that is made from it"""
    __slots__ = 'points', 'runs', 'drawn', '_along'

    def __init__(self, points, runs, drawn=None):
        self.points, self.runs, self.drawn, self._along = points, runs, drawn or [None] * len(runs), None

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

    def piece(self, first, last):
        return self.points[np.arange(first, last + 1) % len(self.points)]

    def corners(self):
        """the points where one run ends and the next starts. a circle has one, where its seam is"""
        return [first for _, first, _ in self.runs]

    def changed(self, turn, move, scale=1.0):
        """turn: 2 x 2, that keeps shapes similar"""
        turn = np.asarray(turn)
        points, runs = self.points @ turn.T + move, []
        for source, first, last in self.runs:
            if is_arc(source):
                x, y = turn @ source[1:3] + move
                source = 'arc', float(x), float(y), source[3] * scale
            elif source is not LINE and (np.abs(turn - np.eye(2)).max() > 1e-9 or np.abs(move).max() > 1e-9):
                source = 'curve', source, (np.round([*turn, move], 6) + 0.0).tolist()  # not where it was, so not the same
            runs.append((source, first, last))
        return Loop(points, runs, [None if way is None else turn @ way for way in self.drawn])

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
                radius = source[3] - by * (1 if self.bulges(source, first) else -1)
                if radius < -TOLERANCE:
                    raise Unsupported('a chamfer, fillet or offset larger than an arc')
                source = *source[:3], radius
            elif source is not LINE:
                source = 'curve', object()
            runs.append((source, first, last))
        return Loop(self.points + inward * by, runs, self.drawn)

    def bulges(self, source, first):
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


def walls(loops, bands, place, closed=False, x=None):
    """a solid from loops in the x and y of `place`. `bands`: the surfaces from the bottom up, each as its levels (moved inwards,
    z). `closed`: the last level is the first one again,
    without a top and bottom, and what is inside of the levels is solid. `x`: of the flat ends, see Surface"""
    levels = [bands[0][0]] + [level for band in bands for level in band[1:]]
    band = np.repeat(np.arange(len(bands)), [len(own) - 1 for own in bands])
    points, triangles, faces, base = [], [], [], 0
    for loop in loops:
        count, inward = len(loop.points), loop.inward() if any(by for by, _ in levels) else 0.0
        points += [np.column_stack([loop.points + inward * by, np.full(count, z)]) for by, z in levels[:len(levels) - closed]]
        index = np.arange(base, base + count * (len(levels) - closed)).reshape(-1, count)
        index = np.concatenate([index, index[:closed]])
        triangles.append(grid(np.concatenate([index, index[:, :1]], 1)))
        start = number(len(bands) * len(loop.runs), lambda i, loop=loop: side(
            loop, bands[i // len(loop.runs)], place, i % len(loop.runs)))
        run = np.repeat(np.arange(len(loop.runs)), [last - first for _, first, last in loop.runs])
        faces.append(np.repeat((start + band[:, None] * len(loop.runs) + run).reshape(-1), 2))
        base += count * (len(levels) - closed)
    if not closed:
        up = place.z_axis.direction
        cap = number(2, lambda i: (GeomType.PLANE, place.point((0, 0, levels[-i][1])), up if i else -up, None, True, x))
        counts = [len(loop.points) for loop in loops]
        before = np.repeat(np.cumsum([0, *counts[:-1]]) * (len(levels) - 1), counts)  # the rings of other loops lie between
        for i in (0, 1):
            ends = [loop.points + loop.inward() * levels[-i][0] if levels[-i][0] else loop.points for loop in loops]
            index = np.arange(len(before)) + before + (np.repeat(counts, counts) * (len(levels) - 1) if i else 0)
            flat = np.asarray(triangulate(ends), 'i8')
            triangles.append(index[flat if i else flat[:, ::-1]])
            faces.append(np.full(len(flat), cap + i))
    triangles = np.concatenate(triangles)
    return solid_of(place.points(np.concatenate(points)), triangles[:, ::-1] if closed else triangles, np.concatenate(faces))


def grid(index):
    """two triangles for each square between the rows and columns of point numbers"""
    a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]
    return np.stack([a, b, c, a, c, d], -1).reshape(-1, 3)


def side(loop, band, place, run):
    """the surface that one run of a loop makes from the first to the last level of a band. more than two levels are a fillet"""
    source, first, last = loop.runs[run]
    (by, z), (next_by, next_z) = band[0], band[-1]
    size = max(by, next_by)  # of the fillet, and its middle is as far in, and as high as the lower or higher end of the band
    middle = z if by < next_by else next_z
    up = place.z_axis.direction
    if source is LINE:
        (ax, ay), (bx, by_) = loop.points[first].tolist(), loop.points[last % len(loop.points)].tolist()
        along = Vector(bx - ax, by_ - ay, 0).normalized()
        inside = Vector(-along.Y, along.X, 0)
        if len(band) > 2:
            return GeomType.CYLINDER, place.point(inside * size + (ax, ay, middle)), place.turn(along), size
        slope = inside * (next_by - by) + (0, 0, next_z - z)
        x = None if loop.drawn[run] is None else place.turn(Vector(loop.drawn[run]).normalized())
        return (GeomType.PLANE, place.point(inside * by + (ax, ay, z)), place.turn(along.cross(slope).normalized()), None, True, x,
                None, x is not None and abs(x.dot(up)) < 0.5)
    if is_arc(source):
        _, x, y, radius = source
        inwards = 1 if loop.bulges(source, first) else -1
        if len(band) > 2:
            if abs(radius - size * inwards) < 1e-9:
                return GeomType.SPHERE, place.point((x, y, middle)), None, size, False
            return GeomType.TORUS, place.point((x, y, middle)), up, size, True, None, abs(radius - size * inwards)
        low, high = radius - by * inwards, radius - next_by * inwards
        if abs(high - low) < 1e-9:
            return GeomType.CYLINDER, place.point((x, y, 0)), up, low
        opens = (high - low) / (next_z - z)
        return GeomType.CONE, place.point((x, y, z - low / opens)), up, opens
    return GeomType.OTHER, place.position, up, source, True, place.turn((1, 2, 0))  # x tells it from its mirror image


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
        return Sketch(walls(loops, [[(0.0, -1.0), (0.0, 0.0)]], Location(), x=x), place, up)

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

    def center(self, center_of=None):
        faces = self.faces()
        return sum((face.center(center_of) * face.area for face in faces), Vector()) / sum(face.area for face in faces)

    def bounding_box(self):
        points = np.concatenate([face._points() for face in self.faces()])
        return BoundBox(points.min(0), points.max(0))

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
    if align is not None:
        align = align if isinstance(align, tuple) else (align, align)
        points = np.concatenate([loop.points for loop in loops])
        low, high = points.min(0), points.max(0)
        move = [{Align.MIN: -a, Align.CENTER: -(a + b) / 2, Align.MAX: -b}.get(how, 0.0) for a, b, how in zip(low, high, align)]
        if any(abs(by) > 1e-12 for by in move):
            loops = [loop.changed(((1, 0), (0, 1)), np.array(move)) for loop in loops]
    sketch = Sketch.of(loops, x=x)
    return sketch.moved(Location((0, 0, 0), rotation)) if rotation else sketch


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


def rectangle_loop(width, height):
    if width <= 0 or height <= 0:
        raise ValueError('a rectangle needs sizes above 0')
    x, y = width / 2, height / 2
    return Loop.polygon([(-x, -y), (x, -y), (x, y), (-x, y)]).upwards()


def rectangle(width, height, rotation=0, align=CENTERED):
    return aligned([rectangle_loop(width, height)], None if align == CENTERED else align, rotation)


def rectangle_rounded(width, height, radius, rotation=0, align=CENTERED):
    if width <= 2 * radius or height <= 2 * radius:
        raise ValueError('width and height must be > 2*radius')
    x, y = width / 2 - radius, height / 2 - radius
    corners = [_arc(a, b, radius, turn * pi / 2, pi / 2) for turn, (a, b) in enumerate(((x, y), (-x, y), (-x, -y), (x, -y)))]
    parts = [part for i, corner in enumerate(corners) for part in (corner, (LINE, [corner[1][-1], corners[(i + 1) % 4][1][0]]))]
    lines = [None, (1, 0), None, (0, 1)] * 2
    return aligned([Loop.join(parts, [way and np.array(way) for way in lines])], None if align == CENTERED else align, rotation)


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
    return -aligned([loop.reversed()], align, rotation, x=(-1, 0, 0))  # clockwise is a face that looks down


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
    return Sketch.of([Loop.polygon(points)])


def slot(ax, ay, bx, by, radius):
    """around the line from a to b"""
    turn = atan2(by - ay, bx - ax)
    way = np.array([cos(turn), sin(turn)])
    end, start = _arc(bx, by, radius, turn - pi / 2, pi), _arc(ax, ay, radius, turn + pi / 2, pi)
    return Loop.join([end, (LINE, [end[1][-1], start[1][0]]), start, (LINE, [start[1][-1], end[1][0]])],
                     [None, way, None, way])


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


def slot_curve(curve, height, rotation=0):
    edge = curve.edges().edge() if len(curve.edges()) == 1 else None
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


def offset_loops(before, amount, round_outside=True):
    """moved outwards by `amount`. the corners become arcs, or stay sharp"""
    loops = []
    for loop in before:
        sharp = loop.inset(-amount)
        if round_outside:
            arrive, leave = loop.along()
            turn = arrive[:, 0] * leave[:, 1] - arrive[:, 1] * leave[:, 0]
            parts, drawn = [], []
            for (source, first, last), way in zip(sharp.runs, sharp.drawn):
                corner = first
                if turn[corner] * amount > 1e-6:
                    x, y = loop.points[corner]
                    start = atan2(-arrive[corner, 0], arrive[corner, 1])
                    size = atan2(turn[corner], arrive[corner] @ leave[corner])
                    if amount < 0:
                        start += pi
                    parts.append(_arc(x, y, abs(amount), start, size))
                    drawn.append(None)
                piece = sharp.piece(first, last).copy()
                for end, at in ((0, first), (-1, last % len(loop.points))):
                    if turn[at] * amount > 1e-6:
                        along = leave[at] if end == 0 else arrive[at]
                        piece[end] = loop.points[at] + amount * np.array([along[1], -along[0]])
                parts.append((source, piece))
                drawn.append(way)
            loops.append(Loop.join(parts, drawn))
        else:
            loops.append(sharp)
        check_moved([loop], [sharp]) if loop.area() > 0 else None
    check_moved([], loops)
    return loops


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
    if turned:
        loop = loop.reversed()
    if abs(CrossSection([loop.points], FillRule.Positive).area() - loop.area()) > 1e-6 * max(1, loop.area()):
        raise Unsupported('a face with an outline that crosses itself')
    return Sketch.of([loop], place, up, x=(-1 if turned else 1, 0, 0) if up else None)
