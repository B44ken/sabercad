"""solids: triangles in manifold3d, and for every triangle the number of the exact surface it lies on.
an extruded sketch stays a recipe (Prism) until its triangles are needed, so that fillets and chamfers only change the recipe"""
from bisect import bisect_right
from functools import lru_cache
from math import atan2, ceil, cos, hypot, pi, radians, sin, sqrt, tan

import numpy as np
from manifold3d import Error, Manifold, Mesh64, OpType, triangulate

from .curves import Edge, ShapeList, Vertex, Wire, steps
from .flat import LINE, Face, Loop, Sketch, Traced, check_moved, is_arc, loop_edge, loose_ring, round_corners
from .space import Axis, BoundBox, GeomType, Known, Location, Plane, Unsupported, Vector

BEYOND = 0.01  # how far cutters for fillets and chamfers reach out of the material

# every surface has a number, which the triangles carry through all booleans. they are described only when asked for
_starts, _makers, _count = [], [], 0


def number(count, maker):
    """numbers for `count` surfaces. maker(i) describes one: (kind, point, direction, radius, x direction)"""
    global _count
    start = _count
    _starts.append(start)
    _makers.append(maker)
    _count += count
    return start


class Surface:
    """`goes_around`: it can meet itself, unlike what a fillet makes in a corner"""
    __slots__ = 'kind', 'point', 'way', 'radius', 'x', 'goes_around'

    def __init__(self, kind, point=None, way=None, radius=None, x=None, goes_around=True):
        self.kind, self.radius, self.goes_around = kind, radius, goes_around and (point is not None)
        self.point, self.way, self.x = (v if v is None or isinstance(v, Vector) else Vector(v) for v in (point, way, x))

    def moved(self, place):
        turn = lambda vector: None if vector is None else place.turn(vector)
        return Surface(self.kind, None if self.point is None else place.point(self.point), turn(self.way), self.radius, turn(self.x), self.goes_around)

    def same(self, other):
        if self is other:
            return True
        if self.kind != other.kind:
            return False
        if self.kind == GeomType.OTHER:  # radius is the curve it comes from
            return (self.radius is not None and self.radius == other.radius and (self.point - other.point).length < 1e-6
                    and (self.way - other.way).length < 1e-6)
        if self.kind == GeomType.PLANE:
            return (self.way - other.way).length < 1e-6 and abs((self.point - other.point).dot(self.way)) < 1e-6
        if self.kind == GeomType.CYLINDER:
            return (abs(self.radius - other.radius) < 1e-6 and self.way.cross(other.way).length < 1e-6
                    and (other.point - self.point).cross(self.way).length < 1e-6)
        if self.kind == GeomType.SPHERE:
            return abs(self.radius - other.radius) < 1e-6 and (self.point - other.point).length < 1e-6
        if self.kind == GeomType.CONE:  # point is the tip, radius how much it opens per length
            return ((self.point - other.point).length < 1e-6 and (self.way * self.radius - other.way * other.radius).length < 1e-6)
        return False


def surface(which):
    at = bisect_right(_starts, which) - 1
    return Surface(*_makers[at](which - _starts[at]))


def solid_of(points, triangles, faces):
    """a closed mesh, with the number of the surface of each triangle"""
    made = Manifold(Mesh64(np.ascontiguousarray(points, 'f8'), np.ascontiguousarray(triangles, 'u8'),
                           face_id=np.ascontiguousarray(faces, 'u8')))
    if made.status() != Error.NoError or made.is_empty():
        raise Unsupported('a shape that does not close')
    return made


def _grid(points, around, up, close_around=True, close_up=False):
    """two triangles for each square of a grid of point numbers, `up` rows of `around`"""
    index = np.arange(points, points + around * up).reshape(up, around)
    if close_up:
        index = np.concatenate([index, index[:1]])
    if close_around:
        index = np.concatenate([index, index[:, :1]], 1)
    a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]
    return np.stack([a, b, c, a, c, d], -1).reshape(-1, 3)


def _weld(triangles, faces, points):
    """corners in the very same place are made one, and triangles that have become a line go"""
    _, first, same = np.unique(np.round(points, 9) + 0.0, axis=0, return_index=True, return_inverse=True)
    triangles = first[same.reshape(-1)][triangles]
    a, b, c = triangles.T
    keep = (a != b) & (b != c) & (c != a)
    return triangles[keep], faces[keep]


# extruded sketches

class Prism:
    """`loops` of one flat face in the x and y of `place`, from z = low to high. `ends`: what was done to the edges around
    the bottom and the top, for each loop None, ('chamfer', inwards, along the wall) or ('fillet', radius)"""

    def __init__(self, loops, place, low, high, ends=None, taper=0.0):
        self.loops, self.place, self.low, self.high, self.taper = loops, place, low, high, taper
        self.ends = ends or [[None] * len(loops), [None] * len(loops)]

    def moved(self, location):
        return Prism(self.loops, location * self.place, self.low, self.high, self.ends, self.taper)

    plain = property(lambda self: not self.taper and not any(end for ends in self.ends for end in ends))

    def bands(self, which):
        """the levels of one loop, as (moved inwards, z), and how they are grouped into surfaces"""
        if self.taper:
            by = tan(radians(self.taper)) * (self.high - self.low)
            return [[(0.0, self.low), (by, self.high)]] if self.taper else None
        bottom, top = self.ends[0][which], self.ends[1][which]
        out, low, high = [], self.low, self.high
        if bottom:
            shape = _corner(bottom)
            out.append([(inwards, low + along) for inwards, along in shape])
            low += shape[-1][1]
        if top:
            high -= _corner(top)[-1][1]
        if high - low < 1e-6:
            raise Unsupported('fillets or chamfers that take up the whole height')
        out.append([(0.0, low), (0.0, high)])
        if top:
            out.append([(inwards, self.high - along) for inwards, along in reversed(_corner(top))])
        return out

    def rings(self):
        """checked: the outlines of the bottom and the top"""
        if not hasattr(self, '_rings'):
            self._rings = []
            for at in (0, -1):
                moved = []
                for which, loop in enumerate(self.loops):
                    by = self.bands(which)[at][at][0]
                    moved.append(loop.inset(by) if by else loop)
                if any(new is not old for new, old in zip(moved, self.loops)):
                    check_moved(self.loops, moved)
                self._rings.append(moved)
        return self._rings

    def mesh(self):
        """points, triangles and surface numbers, in space"""
        ends = self.rings()
        points, triangles, faces, base = [], [], [], 0
        first, last = [], []  # where the bottom and top rings start
        cap = number(2, self._cap)
        welded = False
        for which, loop in enumerate(self.loops):
            bands = self.bands(which)
            levels = [bands[0][0]] + [level for band in bands for level in band[1:]]
            count = len(loop.points)
            inward = loop.inward() if any(by for by, _ in levels) else 0.0
            rows = np.empty((len(levels), count, 3))
            for row, (by, z) in zip(rows, levels):
                row[:, :2] = loop.points + inward * by if by else loop.points
                row[:, 2] = z
            welded = welded or any(is_arc(source) and by and abs(self._arc_radius(loop, source, start, by)) < 1e-9
                                   for source, start, _ in loop.runs for by in (levels[0][0], levels[-1][0]))
            triangles.append(_grid(base, count, len(levels)))
            start = number(len(bands) * len(loop.runs), lambda i, loop=loop, bands=bands: self._side(loop, bands, i))
            run = np.repeat(np.arange(len(loop.runs)), [b - a for _, a, b in loop.runs])
            band = np.repeat(np.arange(len(bands)), [len(levels) - 1 for levels in bands])
            faces.append(np.repeat((start + band[:, None] * len(loop.runs) + run).reshape(-1), 2))
            points.append(rows.reshape(-1, 3))
            first.append(np.arange(base, base + count))
            last.append(first[-1] + count * (len(levels) - 1))
            base += count * len(levels)
        for side, (rings, index) in enumerate(zip(ends, (first, last))):
            index = np.concatenate(index)
            flat = np.asarray(triangulate([ring.points for ring in rings]), 'i8')
            triangles.append(index[flat[:, ::-1] if side == 0 else flat])
            faces.append(np.full(len(flat), cap + side))
        points, triangles, faces = np.concatenate(points), np.concatenate(triangles), np.concatenate(faces)
        if welded:
            triangles, faces = _weld(triangles, faces, points)
        return points @ np.array(self.place.rows).T + self.place.at, triangles, faces

    @staticmethod
    def _arc_radius(loop, source, first, by):
        return source[3] - by * (1 if loop._bulges(source, first) else -1)

    def _cap(self, side):
        z = self.place.z_axis.direction
        return (GeomType.PLANE, self.place.point((0, 0, self.high if side else self.low)), z if side else -z, None,
                self.place.x_axis.direction)

    def _side(self, loop, bands, i):
        band, (source, first, last) = bands[i // len(loop.runs)], loop.runs[i % len(loop.runs)]
        place, up = self.place, self.place.z_axis.direction
        (by, z), (next_by, next_z) = band[0], band[-1]
        fillet = len(band) > 2
        if source is LINE:
            a, b = loop.points[first].tolist(), loop.points[last % len(loop.points)].tolist()
            along = Vector(b[0] - a[0], b[1] - a[1], 0).normalized()
            if by == next_by:
                x = place.turn(along)
                return (GeomType.PLANE, place.point((*a, z)), place.turn((along.Y, -along.X, 0)), None,
                        x if max(x, key=abs) > 0 else -x)
            inside = Vector(-along.Y, along.X, 0)
            if fillet:
                radius = max(by, next_by)
                middle = Vector(a) + inside * radius + Vector(0, 0, z if by < next_by else next_z)
                return GeomType.CYLINDER, place.point(middle), place.turn(along), radius, None
            slope = (inside * (next_by - by) + Vector(0, 0, next_z - z)).normalized()
            return GeomType.PLANE, place.point(Vector(a) + inside * by + Vector(0, 0, z)), place.turn(along.cross(slope)), None, None
        if is_arc(source):
            _, x, y, radius = source
            middle = lambda z: place.point((x, y, z))
            if fillet:
                size = max(by, next_by)
                if abs(self._arc_radius(loop, source, first, size)) < 1e-9:
                    return GeomType.SPHERE, middle(z if by < next_by else next_z), None, size, None, False
                return GeomType.TORUS, middle(z if by < next_by else next_z), up, size
            low, high = (self._arc_radius(loop, source, first, by) for by in (by, next_by))
            seam = None if loose_ring(loop, loop.runs[i % len(loop.runs)]) else place.x_axis.direction
            if abs(high - low) < 1e-9:
                return GeomType.CYLINDER, middle(0), up, low, seam
            opens = (high - low) / (next_z - z)
            return GeomType.CONE, middle(z - low / opens), up, opens, seam
        return GeomType.OTHER, place.position, up, source if self.plain else None

    def topology(self):
        """faces straight from the recipe, and their edges once they are asked for"""
        caps = []
        for side, rings in enumerate(self.rings()):
            place = self.place * Location((0, 0, self.high if side else self.low))
            caps.append(BodyFace(lambda side=side: Surface(*self._cap(side)), GeomType.PLANE,
                                 sum(ring.area() for ring in rings), Face(rings, place).center(), None))
        faces, sides = list(caps), []
        turn, at, up = np.array(self.place.rows).T, np.array(self.place.at), self.place.z_axis.direction
        for which, loop in enumerate(self.loops):
            bands, own = self.bands(which), []
            inward = loop.inward() if any(by for band in bands for by, _ in band) else 0.0
            starts = [first for _, first, _ in loop.runs]
            for level, band in enumerate(bands):
                rows = np.stack([np.column_stack([loop.points + inward * by if by else loop.points, np.full(len(loop.points), z)])
                                 for by, z in band])
                a, b, c, d = rows[:-1], np.roll(rows[:-1], -1, 1), np.roll(rows[1:], -1, 1), rows[1:]
                size, weight = 0.0, 0.0
                for one, two in ((b, c), (c, d)):
                    part = np.linalg.norm(np.cross(one - a, two - a), axis=2) / 2
                    size = size + part.sum(0)
                    weight = weight + (part[..., None] * (a + one + two) / 3).sum(0)
                size, weight = np.add.reduceat(size, starts), np.add.reduceat(weight, starts)
                middles = weight / np.maximum(size, 1e-300)[:, None] @ turn + at
                for run, (area, middle) in enumerate(zip(size.tolist(), middles.tolist())):
                    i = level * len(loop.runs) + run
                    own.append(BodyFace(lambda loop=loop, bands=bands, i=i: Surface(*self._side(loop, bands, i)),
                                        self._kind(loop, bands, i), area, Vector(*middle),
                                        lambda rows=rows, run=loop.runs[run]:
                                        rows[:, np.arange(run[1], run[2] + 1) % rows.shape[1]].reshape(-1, 3) @ turn + at))
                    if band[0][0] == band[-1][0] and own[-1].is_planar:
                        own[-1].upright = up
            sides.append(own)
            faces += own

        def fill():
            for face in faces:
                face.fill, face._edge_list = None, []
            for which in range(len(self.loops)):
                self._edges(which, caps, sides[which])
            for face in faces:
                for edge in face._edge_list:
                    edge.owner = face.owner
        for face in faces:
            face.fill = fill
        return faces

    def _kind(self, loop, bands, i):
        """the kind of surface, without working it out"""
        band, source = bands[i // len(loop.runs)], loop.runs[i % len(loop.runs)][0]
        if source is LINE:
            return GeomType.CYLINDER if len(band) > 2 else GeomType.PLANE
        if is_arc(source):
            return self._side(loop, bands, i)[0]
        return GeomType.OTHER

    def _edges(self, which, caps, sides):
        """the edges of one loop. they carry their `role`, for more fillets and chamfers"""
        loop, bands = self.loops[which], self.bands(which)
        runs = len(loop.runs)
        levels = [bands[0][0]] + [band[-1] for band in bands]
        rings = [loop.inset(by) if by else loop for by, _ in levels]
        for level, ((_, z), ring) in enumerate(zip(levels, rings)):
            place = self.place * Location((0, 0, z))
            side = int(level > 0)
            fixed = level not in (0, len(bands)) or self.ends[side][which] or self.taper
            for run, source in enumerate(ring.runs):
                if is_arc(source[0]) and source[0][3] < 1e-9:
                    continue  # an arc that shrank to a point
                edge = _edge_of_loop(ring, source, place)
                edge.role = None if fixed else ('end', side, which, run)
                _join(edge, caps[0] if level == 0 else sides[(level - 1) * runs + run],
                      caps[1] if level == len(bands) else sides[level * runs + run])
        if runs == 1:
            return  # only a seam
        plain = self.plain
        for level, band in enumerate(bands):
            for run in range(runs):
                corner = loop.runs[run][1]
                edge = self._upright(loop, band, corner, rings[level].points[corner], rings[level + 1].points[corner])
                edge.role = ('side', which, corner) if plain else None
                _join(edge, sides[level * runs + (run - 1) % runs], sides[level * runs + run])

    def _upright(self, loop, band, corner, a, b):
        """the edge that goes up at a corner of the outline"""
        (by, z), (next_by, next_z) = band[0], band[-1]
        if len(band) == 2:
            return Later(GeomType.LINE, lambda: (self.place.point((*a, z)), self.place.point((*b, next_z))))
        inward = loop.inward()[corner]
        if abs(hypot(*inward) - 1) < 1e-9:  # a quarter of a circle, where the outline goes on smoothly
            radius = max(by, next_by)
            middle = Vector(*(loop.points[corner] + inward * radius), z if by < next_by else next_z)
            return Edge(GeomType.CIRCLE, (self.place.point(middle), self.place.turn(Vector(*a, z) - middle),
                                          self.place.turn(Vector(*b, next_z) - middle), 0.0, pi / 2))
        edge = Traced(GeomType.OTHER, None)
        edge.points = np.array([[*self.place.point((*(loop.points[corner] + inward * by), z))] for by, z in band])
        return edge


class Later(Edge):
    """an edge that is worked out when it is asked for"""

    def __init__(self, geom_type, make):
        self.geom_type, self.make, self._table, self._data = geom_type, make, None, None

    @property
    def data(self):
        if self._data is None:
            self._data = self.make()
        return self._data


class Seam(Later):
    """the line on a face that goes all around where it starts. mostly that is only known for cylinders and cones"""

    def __init__(self, kind, face):
        super().__init__(kind, self._line)
        self.face, self.on, self.owner = face, (face, face), face.owner

    def _line(self):
        surface = self.face.surface
        if self.geom_type != GeomType.LINE or surface.x is None:
            raise Unsupported('the seam of a round face')
        away = self.face._points() - np.array([*surface.point])
        along = away @ np.array([*surface.way])
        out = away @ np.array([*surface.x])
        here = np.linalg.norm(away - along[:, None] * [*surface.way] - out[:, None] * [*surface.x], axis=1) < 1e-6
        ends = [surface.point + surface.way * float(along[i]) + surface.x * float(out[i])
                for i in np.flatnonzero(here & (out > -1e-6))[[along[here & (out > -1e-6)].argmin(), along[here & (out > -1e-6)].argmax()]]]
        return tuple(ends)

    def span(self, axis):
        if self.geom_type == GeomType.LINE and self.face.surface.x is not None:
            return super().span(axis)
        along = (self.face._points() - np.array([*axis.position])) @ np.array([*axis.direction])
        return float(along.min()), float(along.max())

    def _runs_along(self, way, flat, tolerance):
        if flat or self.geom_type != GeomType.LINE:
            return super()._runs_along(way, flat, tolerance)
        return self.geom_type == GeomType.LINE and self.face.geom_type == GeomType.CYLINDER and (
            self.face.surface.way.cross(way).length <= max(tolerance, 1e-9))


def _edge_of_loop(ring, run, place):
    if run[0] is LINE or is_arc(run[0]):
        edge = Later(GeomType.LINE if run[0] is LINE else GeomType.CIRCLE, lambda: loop_edge(ring, run, place).data)
        edge.loose = loose_ring(ring, run)
        return edge
    return loop_edge(ring, run, place)


def _corner(end):
    """how a chamfer or fillet runs from the flat end to the wall, as (inwards, along the wall)"""
    if end[0] == 'chamfer':
        return [(end[1], 0.0), (0.0, end[2])]
    radius = end[1]
    count = max(4, ceil(steps(radius, pi / 2) / 2))
    angles = [i * pi / 2 / count for i in range(count + 1)]
    out = [(radius * (1 - sin(angle)), radius * (1 - cos(angle))) for angle in angles]
    out[-1] = 0.0, radius
    return out


# faces and edges of solids

class BodyFace(Known):
    """a face of a solid. its surface and edges are worked out when they are asked for"""
    owner = fill = _surface = _way = _rings = _seams = None
    upright = None  # for a flat wall, the way up

    def __init__(self, surface, geom_type, area, center, points):
        self._make, self.geom_type, self.area, self._center, self._edge_list = surface, geom_type, area, center, []
        self._points = points
        self.is_planar = geom_type == GeomType.PLANE

    @property
    def surface(self):
        if self._surface is None:
            self._surface = self._make()
        return self._surface

    @property
    def _edges(self):
        if self.fill:
            self.fill()
        return self._edge_list

    def center(self, center_of=None):
        if center_of is not None:
            raise Unsupported('Face.center(center_of)')
        if self.is_planar:
            return self._center
        middle, radius, out = self._turned()
        if out is None and self.surface.x is None:
            raise Unsupported('the center of a round face')
        return middle + (-self.surface.x if out is None else out) * radius

    def _turned(self):
        """build123d has the center of a cylinder or cone on the surface, halfway up and around: the point on the axis, the
        radius there, and the way out to it, None if the face goes all around"""
        if self.geom_type not in (GeomType.CYLINDER, GeomType.CONE):
            raise Unsupported('the center of a round face')
        low, high, middle, out = self._around()
        radius = self.surface.radius if self.geom_type == GeomType.CYLINDER else abs(self.surface.radius * middle)
        return self.surface.point + self.surface.way * middle, radius, out

    def _around(self):
        """along the axis from where to where, and in the middle, and halfway around the way out, None if it goes all around"""
        if self._way is None:
            axis, points = Axis(self.surface.point, self.surface.way), self._points()
            way = np.array([*axis.direction])
            away = points - np.array([*axis.position])
            along = away @ way
            x = np.cross(way, np.eye(3)[np.abs(way).argmin()])
            x /= np.linalg.norm(x)
            y = np.cross(way, x)
            u, v = away @ x, away @ y
            off = np.hypot(u, v) > 1e-6  # not the tip of a cone
            angles = np.sort(np.arctan2(v[off], u[off]))
            gaps = np.diff(angles, append=angles[0] + 2 * pi)
            widest = gaps.argmax()
            half = angles[widest] + gaps[widest] / 2 + pi
            low, high = float(along.min()), float(along.max())
            self._way = low, high, (low + high) / 2, Vector(x * cos(half) + y * sin(half)) if gaps[widest] > 0.15 else None
        return self._way

    def span(self, axis):
        if self.geom_type == GeomType.CYLINDER and self.surface.way.cross(axis.direction).length < 1e-9:
            along = (self._points() - np.array([*axis.position])) @ np.array([*axis.direction])
            at = float(along.min() + along.max()) / 2
            return at, at
        if self.geom_type in (GeomType.PLANE, GeomType.CYLINDER, GeomType.CONE):
            if self.is_planar or self._turned()[2] is not None:
                at = axis.along(self.center())
                return at, at
            middle, radius, _ = self._turned()
            at, way = axis.along(middle), self.surface.way
            reach = radius * axis.direction.cross(way).length
            return (at - reach, at + reach) if reach > 1e-9 else (at, at)
        along = (self._points() - np.array([*axis.position])) @ np.array([*axis.direction])
        low, high = float(along.min()), float(along.max())
        inside = (high - low) / 20  # it is somewhere in the middle, never on the border
        return low + inside, high - inside

    def normal_at(self, *place):
        if not self.is_planar:
            raise Unsupported('the normal of a round face')
        return self.surface.way

    @property
    def radius(self):
        if self.geom_type not in (GeomType.CYLINDER, GeomType.SPHERE):
            raise Unsupported('the radius of a face that is not a cylinder or ball')
        return self.surface.radius

    @property
    def axis_of_rotation(self):
        if self.geom_type not in (GeomType.CYLINDER, GeomType.CONE, GeomType.TORUS):
            return None
        return Axis(self.surface.point, self.surface.way)

    def workplane(self):
        if not self.is_planar:
            raise ValueError('Planes can only be created from planar faces')
        x = self.surface.x
        if x is None or max(abs(value) for value in x) < 1 - 1e-9:
            raise Unsupported('a plane on a slanted face')
        return self._center, x, self.surface.way

    def _runs_along(self, way, flat, tolerance):
        if self.upright and self.upright.cross(way).length < 1e-9:
            return False
        if self.is_planar:
            own = self.surface.way
        elif flat or self.geom_type not in (GeomType.CYLINDER, GeomType.CONE, GeomType.TORUS):
            if self.geom_type in (GeomType.OTHER, GeomType.SPHERE) and not flat:
                raise Unsupported('filtering balls and free faces by an axis')
            return False
        else:
            own = self.surface.way
        return own.cross(way).length <= max(tolerance, 1e-9)

    def edges(self):
        return ShapeList([*self._edges, *self.seams()])

    def seams(self):
        """build123d has an edge where a face that goes all around meets itself, which here is nothing special"""
        if self._seams is None:
            self._seams = []
            if not self.is_planar and self.surface.goes_around and (self.surface.way is None or self._around()[3] is None):
                kind = {GeomType.CYLINDER: GeomType.LINE, GeomType.CONE: GeomType.LINE, GeomType.SPHERE: GeomType.CIRCLE,
                        GeomType.TORUS: GeomType.CIRCLE}.get(self.geom_type, GeomType.OTHER)
                self._seams = [Seam(kind, self)]
        return self._seams

    def vertices(self):
        return corners_of(self.edges(), self.owner)

    def faces(self):
        return ShapeList([self], known=True)

    face = lambda self: self
    edge = lambda self: self.edges().edge()
    solids = lambda self: ShapeList()

    def _loops(self):
        """its edges as rings, the outline first"""
        if self._rings is None:
            self._rings = self._find_rings()
        return self._rings

    def _find_rings(self):
        ends, at = [], {}
        for edge in self._edges:
            a, b = (tuple(edge.points[0].tolist()), tuple(edge.points[-1].tolist())) if edge.points is not None else (
                tuple(edge.spot(0)), tuple(edge.spot(1)))
            for end in (a, b):
                at.setdefault(tuple([round(value, 4) for value in end]), []).append(len(ends))
            ends.append((a, b))
        near = lambda a, b: abs(a[0] - b[0]) < 1e-5 and abs(a[1] - b[1]) < 1e-5 and abs(a[2] - b[2]) < 1e-5
        rings, left = [], set(range(len(ends)))
        while left:
            index = min(left)
            left.remove(index)
            ring, (start, end) = [index], ends[index]
            while not near(start, end):
                following = [other for other in at[tuple([round(value, 4) for value in end])] if other in left] or left
                index = next((other for other in following if near(ends[other][0], end) or near(ends[other][1], end)), None)
                if index is None:
                    raise Unsupported('the outline of a face that touches itself')
                left.remove(index)
                ring.append(index)
                a, b = ends[index]
                end = b if near(a, end) else a
            rings.append([self._edges[index] for index in ring])
        if len(rings) > 1:
            sizes = [float(np.linalg.norm(np.ptp(np.concatenate([edge_points(edge) for edge in ring]), 0))) for ring in rings]
            most = max(sizes)
            if sorted(sizes)[-2] > most - 1e-3 or not self.is_planar:
                raise Unsupported('which outline of a face is the outer one')
            outer = sizes.index(most)
            rings = [rings[outer], *rings[:outer], *rings[outer + 1:]]
        return rings

    def wires(self):
        return ShapeList(Wire(ring, owner=self.owner) for ring in self._loops())

    def outer_wire(self):
        return Wire(self._loops()[0], owner=self.owner)

    def inner_wires(self):
        return ShapeList(Wire(ring, owner=self.owner) for ring in self._loops()[1:])

    wire = lambda self: self.wires().wire()

    def bounding_box(self):
        if not self.is_planar:
            raise Unsupported('the box around a round face')
        return Wire(self._edges, owner=self).bounding_box()

    def position_at(self, u, v):
        if self.geom_type != GeomType.CYLINDER or self.surface.x is None or (u, v) != (0.5, 0.5) or len(self._edges) != 2:
            raise Unsupported('a place on a face')
        return self.center()

    def label(self):
        """a point to hang a label or dimension on: the center, or another one like it if that is not certain"""
        if self.geom_type not in (GeomType.CYLINDER, GeomType.CONE):
            return self._center
        middle, radius, out = self._turned()
        out = out or self.surface.x and -self.surface.x or Plane(middle, z_dir=self.surface.way).x_dir
        return middle + out * radius

    def flat(self):
        """the same face on its own, to extrude"""
        origin, x, z = self.workplane()
        plane = Plane(origin, x, z)
        back = plane.location.inverse()
        loops = []
        for index, ring in enumerate(self._loops()):
            loop = ring_loop(ring, back)
            loops.append(loop if (loop.area() > 0) == (index == 0) else loop.reversed())
        return Face(loops, plane.location)


def ring_loop(ring, back):
    """edges that go around, as a Loop in the x and y that `back` leads to"""
    parts, end = [], None
    for index, edge in enumerate(ring):
        points = edge_points(edge)
        if end is None:
            following = ring[(index + 1) % len(ring)]
            if len(ring) > 1:
                ends = [following.spot(0), following.spot(1)]
                if min((Vector(points[-1]) - other).length for other in ends) > 1e-5 or (
                        len(ring) == 2 and (Vector(points[-1]) - ends[0]).length > 1e-5):
                    points = points[::-1]
        elif np.linalg.norm(points[0] - end) > 1e-5:
            points = points[::-1]
        end = points[-1]
        flat = points @ np.array(back.rows).T + back.at
        source = LINE
        if edge.geom_type == GeomType.CIRCLE:
            middle = back.point(edge.arc_center)
            source = 'arc', middle.X, middle.Y, edge.radius
        elif not edge.is_line:
            source = 'curve', edge
        parts.append((source, flat[:, :2]))
    return Loop.join(parts)


def edge_points(edge):
    """the points of the triangles along an edge"""
    return edge.polyline() if edge.points is None else edge.points


def corners_of(edges, owner):
    seen = {}
    for edge in edges:
        for vertex in edge.vertices():
            seen.setdefault(vertex._key(), Vertex(vertex, owner=owner))
    return ShapeList(seen.values())


def _join(edge, *faces):
    edge.on = faces
    for face in faces:
        face._edge_list.append(edge)


def topology_of(solid):
    """the faces of triangles: neighbours on the same surface are one. and the edges between them"""
    mesh = solid.to_mesh64()
    points, triangles = mesh.vert_properties[:, :3], mesh.tri_verts.astype('i8')
    face_id = np.asarray(mesh.face_id, 'i8')
    runs = np.asarray(mesh.run_index, 'i8') // 3
    places = []  # of the solids that went into it
    for *rows, at in mesh.run_transform.tolist():
        place = Location.of(tuple(zip(*rows)), tuple(at))
        places.append(None if place == Location() else place)
    run = np.repeat(np.arange(len(runs) - 1), np.diff(runs))
    keys, label = np.unique(run * _count + face_id, return_inverse=True)
    surfaces = []
    for which, own in (divmod(key, _count) for key in keys.tolist()):
        surfaces.append(surface(own) if places[which] is None else surface(own).moved(places[which]))
    # what was cut out left its faces behind, which now look the other way
    corners = points[triangles]
    across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    facing = np.stack([np.bincount(label, across[:, axis], len(surfaces)) for axis in range(3)], 1)
    for own, way in zip(surfaces, facing.tolist()):
        if own.kind == GeomType.PLANE and own.way.dot(Vector(*way)) < 0:
            own.way = -own.way
    # which triangle is on the other side of each edge
    count = len(points)
    a, b = triangles.reshape(-1), triangles[:, [1, 2, 0]].reshape(-1)
    owner = np.repeat(np.arange(len(triangles)), 3)
    order, back = np.argsort(a * count + b), np.argsort(b * count + a)
    other = np.empty_like(owner)
    other[order] = owner[back]
    # surfaces that are the same where they touch become one
    parent = list(range(len(surfaces)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i
    one, two = label[owner], label[other]
    for one, two in (divmod(key, len(keys)) for key in set((one * len(keys) + two)[one < two].tolist())):
        if surfaces[one].same(surfaces[two]):
            one, two = sorted((root(one), root(two)))
            parent[two] = one
            if None in (surfaces[one].x, surfaces[two].x) or (surfaces[one].x - surfaces[two].x).length > 1e-6:
                surfaces[one].x = None  # there is no telling which one it starts from
    label = np.array([root(i) for i in range(len(surfaces))])[label]
    # pieces that hang together: the lowest number spreads to the neighbours
    inside = label[owner] == label[other]
    one, two = owner[inside], other[inside]
    piece = np.arange(len(triangles))
    while True:
        low = piece.copy()
        np.minimum.at(low, one, piece[two])
        low = low[low]
        if (low == piece).all():
            break
        piece = low
    _, first, face = np.unique(piece, return_index=True, return_inverse=True)
    face = face.reshape(-1)
    double = np.linalg.norm(across, axis=1)
    area = np.bincount(face, double) / 2
    small = area < 1e-4
    if small.any() and not small.all():
        # surfaces that lay on each other leave slivers without a width: they go to the largest face next to them
        near = np.array(sorted(set(zip(face[owner].tolist(), face[other].tolist()))))
        into = np.arange(len(area))
        for own in np.argsort(-area).tolist():  # from large to small, so that slivers behind slivers find it too
            for next_to in near[near[:, 0] == own, 1].tolist():
                if small[next_to] and into[next_to] == next_to and not small[into[own]]:
                    into[next_to] = into[own]
        kept, face = np.unique(into[face], return_inverse=True)
        first, area = first[kept], np.bincount(face, double) / 2
    middle = np.stack([np.bincount(face, double * corners[:, :, axis].mean(1)) for axis in range(3)], 1) / (2 * np.maximum(area, 1e-300))[:, None]
    faces = []
    for at, size, center in zip(label[first].tolist(), area.tolist(), middle.tolist()):
        faces.append(BodyFace(lambda own=surfaces[at]: own, surfaces[at].kind, size, Vector(*center),
                              lambda which=len(faces): corners[face == which].reshape(-1, 3)))
    # edges: runs of triangle sides between the same two faces
    border = np.flatnonzero((face[owner] != face[other]) & (a < b))
    between = np.sort(np.stack([face[owner[border]], face[other[border]]], 1), 1)
    ends = np.stack([a[border], b[border]], 1)
    pair = between[:, 0] * len(faces) + between[:, 1]
    # a corner is where not just two of these sides meet, or not between the same faces
    at = ends.reshape(-1)
    low, high = np.full(count, pair.max(initial=0) + 1), np.full(count, -1)
    np.minimum.at(low, at, np.repeat(pair, 2))
    np.maximum.at(high, at, np.repeat(pair, 2))
    stop = (np.bincount(at, minlength=count) != 2) | (low != high)
    made = {}

    order = np.argsort(pair, kind='stable')
    pairs, starts = np.unique(pair[order], return_index=True)
    ends_of = dict(zip(pairs.tolist(), zip(starts.tolist(), [*starts[1:].tolist(), len(pair)])))
    ends = ends[order].tolist()
    pairs_of = [[] for _ in faces]
    for own in ends_of:
        one, two = divmod(own, len(faces))
        pairs_of[one].append(own)
        pairs_of[two].append(own)

    def fill(which):
        faces[which].fill = None
        for own in pairs_of[which]:
            if own not in made:
                one, two = divmod(own, len(faces))
                start, end = ends_of[own]
                made[own] = [_edge_between(faces[one], faces[two], points[line], line[0] == line[-1])
                             for line in _lines_of(ends[start:end], stop)]
                for edge in made[own]:
                    edge.on, edge.owner = (faces[one], faces[two]), faces[one].owner
            faces[which]._edge_list += made[own]
    for which, own in enumerate(faces):
        own.fill = lambda which=which: fill(which)
    return faces, face, points, triangles


def _lines_of(sides, stop):
    """sides put end to end, up to the corners"""
    next_to = {}
    for p, q in sides:
        next_to.setdefault(p, []).append(q)
        next_to.setdefault(q, []).append(p)
    done, lines = set(), []
    for start in [*(p for p in next_to if stop[p]), *next_to]:
        for following in next_to[start]:
            if (start, following) in done:
                continue
            line = [start, following]
            while not stop[line[-1]] and line[-1] != line[0]:
                near = next_to[line[-1]]
                line.append(near[0] if near[0] != line[-2] else near[1])
            done.update(zip(line, line[1:]))
            done.update(zip(line[1:], line))
            lines.append(line)
    return lines


def _edge_between(one, two, points, closed):
    kinds = {one.geom_type, two.geom_type}
    a, b = points[0], points[-1]
    if not closed:
        straight = len(points) == 2
        if not straight:
            way = (b - a) / np.linalg.norm(b - a)
            away = points - a
            straight = np.abs(away - (away @ way)[:, None] * way).max() < 1e-6
        if straight and (kinds == {GeomType.PLANE} or (
                len(points) == 2 or kinds == {GeomType.PLANE, GeomType.CYLINDER} or GeomType.OTHER in kinds)
                and not _round_edge(one, two, points)):
            edge = Edge(GeomType.LINE, (Vector(a), Vector(b)))
            edge.points = points[[0, -1]]
            return edge
    circle = _round_edge(one, two, points)
    if circle is None:
        edge = Traced(GeomType.OTHER, None)
        edge.points = points
        edge.loose = closed
        return edge
    middle, way, radius = circle
    start = Vector(a) - middle
    seams = [face.surface.x for face in (one, two) if face.surface.x and not face.is_planar] if closed else []
    x = (seams[0] if seams else (start - way * start.dot(way)).normalized()) * radius
    y = way.cross(x)
    step = Vector(points[1]) - middle
    if step.dot(y) < 0:
        y = -y
    if closed:
        end = 2 * pi
    else:
        last = Vector(b) - middle
        end = atan2(last.dot(y), last.dot(x)) % (2 * pi)
    edge = Edge(GeomType.CIRCLE, (middle, x, y, 0.0, end))
    edge.points = points
    edge.loose = closed and not seams
    return edge


def _round_edge(one, two, points):
    """the middle, axis and radius if two surfaces meet in a circle"""
    round_ones = [face.surface for face in (one, two) if face.geom_type in (GeomType.CYLINDER, GeomType.CONE, GeomType.TORUS)]
    balls = [face.surface for face in (one, two) if face.geom_type == GeomType.SPHERE]
    flats = [face.surface for face in (one, two) if face.geom_type == GeomType.PLANE]
    if flats and balls:
        point, way = balls[0].point, flats[0].way
    elif flats and round_ones:
        point, way = round_ones[0].point, round_ones[0].way
        if way.cross(flats[0].way).length > 1e-6:
            return None
    elif len(round_ones) == 2 or round_ones and balls:
        point, way = round_ones[0].point, round_ones[0].way
        other = (round_ones[1:] or balls)[0]
        if (other.point - point).cross(way).length > 1e-6 or (other.way and other.way.cross(way).length > 1e-6):
            return None
    elif len(balls) == 2:
        way = balls[1].point - balls[0].point
        if way.length < 1e-6:
            return None
        point, way = balls[0].point, way.normalized()
    else:
        return None
    away = points - np.array([*point])
    along = away @ np.array([*way])
    if np.ptp(along) > 2e-3:
        return None
    radii = np.linalg.norm(away - along[:, None] * np.array([*way]), axis=1)
    radius = float(radii.max())  # the corners of the triangles are on the circle, what was cut later is a hair inside
    for surface in round_ones:
        if surface.kind == GeomType.CYLINDER and abs(surface.radius - radius) < 0.01 * radius:
            radius = surface.radius
    if np.ptp(radii) > 0.005 * radius + 1e-5:
        return None
    height = (flats[0].point - point).dot(way) if flats and abs(flats[0].way.dot(way)) > 1 - 1e-9 else float(along.mean())
    return point + way * height, way, radius


# solids

class Compound(Known):
    """one or more solids. `parts` are kept apart (a Compound of children), everything else is one body"""
    label = ''

    def __init__(self, obj=None, children=None, label='', prisms=None, solid=None):
        self.prisms, self._solid, self._topology, self.parts = prisms, solid, None, None
        if label:
            self.label = label
        things = children if children is not None else obj
        if things is not None:
            self.parts = [part for thing in _listed(things) for part in _bodies(thing)]
            if len(self.parts) == 1:
                only = self.parts[0]
                self.prisms, self._solid, self.parts = only.prisms, only._solid, None

    @property
    def solid(self):
        """the triangles, in manifold3d"""
        if self._solid is None:
            if self.parts is not None:
                raise Unsupported('a compound used as one solid')
            if not self.prisms:
                return Manifold()
            meshes = [prism.mesh() for prism in self.prisms]
            base, points, triangles, faces = 0, [], [], []
            for own, corners, on in meshes:
                points.append(own)
                triangles.append(corners + base)
                faces.append(on)
                base += len(own)
            self._solid = solid_of(np.concatenate(points), np.concatenate(triangles), np.concatenate(faces))
        return self._solid

    def bodies(self):
        return self.parts if self.parts is not None else [self]

    def _some(self):
        """could there be anything in it. does not work it out"""
        return any(part._some() for part in self.parts) if self.parts is not None else bool(self.prisms) or self._solid is not None

    def fused(self):
        """as one body, which it must be for a boolean"""
        if self.parts is None:
            return self
        return Part(solid=Manifold.batch_boolean([part.solid for part in self.parts], OpType.Add)) if self.parts else Part()

    def __bool__(self):
        if self.parts is not None:
            return any(self.parts)
        return bool(self.prisms) or self._solid is not None and not self._solid.is_empty()

    def _prism(self):
        """the recipe, if it is still just one"""
        return self.prisms[0] if self.prisms and len(self.prisms) == 1 else None

    def moved(self, location):
        location = Location(location)
        if self.parts is not None:
            return Compound([part.moved(location) for part in self.parts])
        solid = self._solid
        if solid is not None:
            solid = solid.transform(np.column_stack([location.rows, location.at]))
        return Part(prisms=self.prisms and [prism.moved(location) for prism in self.prisms], solid=solid)

    def __rmul__(self, other):
        return self.moved(other.location) if isinstance(other, Plane) else NotImplemented

    def rotate(self, axis, angle):
        return self.moved(axis.turned(angle))

    def translate(self, by):
        return self.moved(Location(by))

    # booleans

    def __add__(self, other):
        others = [body.fused() for thing in _listed(other) for body in _bodies(thing)]
        if not self._some():
            return others[0] if len(others) == 1 else Part()._add(others)
        return self.fused()._add(others)

    def _add(self, others):
        solids = [body.solid for body in [self, *others] if body._some()]
        return Part(solid=Manifold.batch_boolean(solids, OpType.Add) if len(solids) > 1 else solids[0]) if solids else Part()

    def __radd__(self, other):
        return self if not other else Part() + other + self

    def __sub__(self, other):
        others = [body.solid for thing in _listed(other) for body in _bodies(thing) if body._some()]
        if not others or not self._some():
            return self
        mine = self.fused().solid
        return Part(solid=mine - others[0] if len(others) == 1 else Manifold.batch_boolean([mine, *others], OpType.Subtract))

    def __and__(self, other):
        others = [body.fused().solid for body in _listed(other)]
        return Part(solid=Manifold.batch_boolean([self.fused().solid, *others], OpType.Intersect))

    def mirror(self, plane=Plane.XZ):
        z = np.array([*plane.z_dir])
        turn = np.eye(3) - 2 * np.outer(z, z)
        move = np.array([*plane.origin]) - turn @ [*plane.origin]
        parts = [Part(solid=body.solid.transform(np.column_stack([turn, move]))) for body in self.bodies()]
        return parts[0] if self.parts is None else Compound(parts)

    # what it is made of

    def _known(self):
        if self._topology is None:
            prism = self._prism()
            if prism and (self._solid is None or prism.plain):
                self._topology = prism.topology(), None, None, None
            else:
                self._topology = topology_of(self.solid)
            for face in self._topology[0]:
                face.owner = self
        return self._topology

    def faces(self):
        return ShapeList(face for body in self.bodies() if body for face in body._known()[0])

    def edges(self):
        seen = {}
        for body in self.bodies():
            if body:
                for face in body._known()[0]:
                    for edge in face.edges():
                        seen[id(edge)] = edge
        return ShapeList(seen.values())

    def vertices(self):
        return ShapeList(corner for body in self.bodies() for corner in corners_of(body.edges(), body))

    def wires(self):
        return self.faces().wires()

    face = lambda self: self.faces().face()
    edge = lambda self: self.edges().edge()

    def solids(self):
        out = []
        for body in self.bodies():
            if body._prism() is not None:
                out.append(Part(prisms=body.prisms, solid=body._solid))
            elif body:
                pieces = body.solid.decompose()
                out += [Part(solid=body.solid)] if len(pieces) == 1 else [Part(solid=piece) for piece in pieces]
        return ShapeList(out)

    def solid_(self):
        return self.solids().solid()

    volume = property(lambda self: sum(body.solid.volume() for body in self.bodies()))
    area = property(lambda self: sum(body.solid.surface_area() for body in self.bodies()))
    is_valid = property(lambda self: all(body.solid.status() == Error.NoError for body in self.bodies()))

    def bounding_box(self):
        boxes = np.array([body.solid.bounding_box() for body in self.bodies() if body])
        if not len(boxes):
            raise ValueError('nothing has no box around it')
        return BoundBox(boxes[:, :3].min(0), boxes[:, 3:].max(0))

    def center(self, center_of=None):
        if center_of is not None and center_of.name == 'BOUNDING_BOX':
            return self.bounding_box().center()
        if center_of is not None:
            raise Unsupported('center(center_of) of a solid')
        whole, middle = 0.0, np.zeros(3)
        for body in self.bodies():
            mesh = body.solid.to_mesh64()
            corners = mesh.vert_properties[:, :3][mesh.tri_verts.astype('i8')]
            size = np.einsum('ij,ij->i', corners[:, 0], np.cross(corners[:, 1], corners[:, 2]))
            whole += size.sum()
            middle += size @ corners.sum(1) / 4
        return Vector(middle / whole)

    def triangles(self):
        """corners, and three numbers of them for each triangle"""
        points, triangles, base = [], [], 0
        for body in self.bodies():
            mesh = body.solid.to_mesh64()
            points.append(mesh.vert_properties[:, :3])
            triangles.append(mesh.tri_verts.astype('i8') + base)
            base += len(points[-1])
        if not base:
            raise Unsupported('a shape with nothing in it')
        return np.concatenate(points), np.concatenate(triangles)

    def by_face(self):
        """corners, triangles and the face of each triangle, in the order of faces(). no two faces share a corner"""
        points, triangles, face_of, base, before = [], [], [], 0, 0
        for body in self.bodies():
            body._topology = faces, face, corners, sides = topology_of(body.solid)
            for own in faces:
                own.owner = body
            order = np.argsort(face, kind='stable')
            face = face[order]
            keys, numbers = np.unique(face[:, None] * len(corners) + sides[order], return_inverse=True)
            points.append(corners[keys % len(corners)])
            triangles.append(numbers.reshape(-1, 3) + base)
            face_of.append(face + before)
            base, before = base + len(keys), before + len(faces)
        return np.concatenate(points), np.concatenate(triangles), np.concatenate(face_of)

    def __iter__(self):
        return iter(self.parts if self.parts is not None else self.solids())


class Part(Compound):
    pass


def _listed(things):
    if isinstance(things, (Compound, Sketch, Face)) or not hasattr(things, '__iter__'):
        return [things]
    return list(things)


def _bodies(thing):
    if not isinstance(thing, Compound):
        raise Unsupported(f'a solid together with {type(thing).__name__}')
    return thing.bodies()


def write_stl(path, points, triangles):
    # in single precision some corners fall together. their triangles are only a line then, and closing them up leaves no gap
    points = (points.round(6) + 0.0).astype('f4')
    a, b, c = (points[corner].T for corner in triangles.T)
    u, v = b - a, c - a
    line = ~(u.any(0) & v.any(0) & (c != b).any(0))
    if line.any():
        return write_stl(path, points, triangles[~line])
    across = np.stack([u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]])
    size = np.sqrt((across * across).sum(0))
    rows = np.zeros((len(triangles), 25), '<u2')  # 12 numbers of 4 bytes and 2 bytes more
    rows[:, :24] = np.concatenate([across / np.where(size, size, 1), a, b, c]).T.astype('<f4').copy().view('<u2')
    with open(path, 'wb') as file:
        file.write(bytes(80) + len(rows).to_bytes(4, 'little'))
        rows.tofile(file)
