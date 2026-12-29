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
    __slots__ = 'kind', 'point', 'way', 'radius', 'x'

    def __init__(self, kind, point=None, way=None, radius=None, x=None):
        self.kind, self.radius = kind, radius
        self.point, self.way, self.x = (v if v is None or isinstance(v, Vector) else Vector(v) for v in (point, way, x))

    def moved(self, place):
        turn = lambda vector: None if vector is None else place.turn(vector)
        return Surface(self.kind, None if self.point is None else place.point(self.point), turn(self.way), self.radius, turn(self.x))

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
                    return GeomType.SPHERE, middle(z if by < next_by else next_z), None, size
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
    owner = fill = _surface = _way = _rings = None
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
        if self._way is None:
            axis, points = self.axis_of_rotation, self._points()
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
            middle = float(along.min() + along.max()) / 2
            radius = self.surface.radius if self.geom_type == GeomType.CYLINDER else abs(self.surface.radius * middle)
            self._way = (axis.position + axis.direction * middle, radius,
                         Vector(x * cos(half) + y * sin(half)) if gaps[widest] > 0.15 else None)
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
        return ShapeList(self._edges)

    def vertices(self):
        return corners_of(self._edges, self.owner)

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
                    for edge in face._edges:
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
                out.append(Solid(prisms=body.prisms, solid=body._solid))
            elif body:
                pieces = body.solid.decompose()
                out += [Solid(solid=body.solid)] if len(pieces) == 1 else [Solid(solid=piece) for piece in pieces]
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


class Solid(Part):
    @classmethod
    def make_box(cls, length, width, height, plane=Plane.XY):
        return box(length, width, height).moved(plane.location * Location((length / 2, width / 2, height / 2)))

    @classmethod
    def make_cylinder(cls, radius, height, plane=Plane.XY, angle=360):
        return cylinder(radius, height, angle).moved(plane.location)

    @classmethod
    def make_cone(cls, base_radius, top_radius, height, plane=Plane.XY, angle=360):
        return cone(base_radius, top_radius, height, angle).moved(plane.location)

    @classmethod
    def make_sphere(cls, radius, plane=Plane.XY, angle1=-90, angle2=90, angle3=360):
        if (angle1, angle2, angle3) != (-90, 90, 360):
            raise Unsupported('a piece of a ball')
        return sphere(radius).moved(plane.location)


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


# making them

def box(length, width, height):
    if min(length, width, height) <= 0:
        raise ValueError('a box needs sizes above 0')
    x, y = length / 2, width / 2
    made = Part(prisms=[Prism([Loop.polygon([(-x, -y), (x, -y), (x, y), (-x, y)])], Location(), -height / 2, height / 2)])
    made.prisms[0].is_box = True
    return made


def _ring(radius, count):
    angle = np.linspace(0, 2 * pi, count, endpoint=False)
    return np.stack([radius * np.cos(angle), radius * np.sin(angle)], 1)


def _round(radius):
    loop = Loop(np.array(_ring(radius, steps(radius, 2 * pi))), [])
    loop.runs = [(('arc', 0.0, 0.0, float(radius)), 0, len(loop.points))]
    return loop


def _kept(make):
    """the same ball or cone is often used again. what is made here never changes, but a model may put a label on it"""
    make = lru_cache(make)
    return lambda *sizes: Part(prisms=(made := make(*sizes)).prisms, solid=made.solid)


def cylinder(radius, height, angle=360):
    if angle != 360:
        raise Unsupported('a piece of a cylinder')
    if min(radius, height) <= 0:
        raise ValueError('a cylinder needs sizes above 0')
    return Part(prisms=[Prism([_round(radius)], Location(), 0.0, height)])


@_kept
def cone(bottom, top, height, angle=360):
    if angle != 360:
        raise Unsupported('a piece of a cone')
    if min(bottom, top) < 0 or height <= 0 or bottom == top:
        raise ValueError('a cone needs sizes above 0, and two different radii')
    return revolved([[Loop.polygon([p for p in ((0, 0), (bottom, 0), (top, height), (0, height)) if p != (0, 0) or bottom])
                      if top else Loop.polygon([(0, 0), (bottom, 0), (0, height)])]] if bottom else
                    [[Loop.polygon([(0, 0), (top, height), (0, height)])]], Location())


@_kept
def sphere(radius):
    if radius <= 0:
        raise ValueError('a ball needs a radius above 0')
    count = 32
    angle = np.linspace(-pi / 2, pi / 2, count + 1)
    points = np.stack([radius * np.cos(angle), radius * np.sin(angle)], 1)
    points[0, 0] = points[-1, 0] = 0.0
    loop = Loop.join([(('arc', 0.0, 0.0, float(radius)), points), (LINE, points[[-1, 0]])])
    return revolved([[loop]], Location(), around=2 * count)


@_kept
def torus(major, minor):
    if minor <= 0 or major <= minor:
        raise Unsupported('a torus that touches its own axis')
    loop = _round(minor).changed(((1, 0), (0, 1)), np.array([major, 0.0]))
    return revolved([[loop]], Location())


def extruded(faces, amount, both=False, taper=0.0, way=None):
    """faces along their own normal, or along `way`"""
    prisms = []
    for face in faces:
        if isinstance(face, BodyFace):
            face = face.flat()
        place, loops, up = face.place, face.loops, face.place.z_axis.direction
        reach = amount
        if way is not None:
            way = Vector(way).normalized()
            along = way.dot(up)
            if abs(along) < 1 - 1e-9:
                raise Unsupported('extruding at a slant')
            reach = amount * (1 if along > 0 else -1)
        else:
            face._sure()
        if abs(reach) < 1e-9:
            raise ValueError('extruding by nothing')
        low, high = (-abs(reach), abs(reach)) if both else (min(0, reach), max(0, reach))
        if taper:
            if both or reach < 0:
                raise Unsupported('a taper downwards or both ways')
            if len(loops) > 1 or any(source is not LINE and not is_arc(source) for source, _, _ in loops[0].runs):
                raise Unsupported('a taper of anything but lines and arcs around one outline')
        prisms.append(Prism(loops, place, low, high, taper=taper))
    return joined(prisms)


def joined(prisms):
    """prisms as one body. if none touch, their triangles can go into one mesh"""
    if len(prisms) == 1:
        return Part(prisms=prisms)
    boxes = []
    for prism in prisms:
        points = np.concatenate([loop.points for loop in prism.loops])
        ends = np.concatenate([np.column_stack([points, np.full(len(points), z)]) for z in (prism.low, prism.high)])
        ends = ends @ np.array(prism.place.rows).T + prism.place.at
        boxes.append((ends.min(0), ends.max(0)))
    grown = any(prism.taper for prism in prisms)
    for i, (low, high) in enumerate(boxes):
        for other_low, other_high in boxes[:i]:
            if grown or not ((low > other_high + 1e-6).any() or (other_low > high + 1e-6).any()):
                return Part()._add([Part(prisms=[prism]) for prism in prisms])
    return Part(prisms=prisms)


def _disc(count):
    """triangles that fill a ring of points, going back and forth"""
    out, low, high = [], 0, count - 1
    while high - low > 1:
        out.append((low, low + 1, high))
        low += 1
        if high - low > 1:
            out.append((low, high - 1, high))
            high -= 1
    return np.array(out)


def revolved(groups, place, angle=360.0, around=None):
    """loops with x as the distance from the axis, which is z of `place`, and y as the height along it"""
    bodies = []
    for loops in groups:
        reach = max(float(loop.points[:, 0].max()) for loop in loops)
        if min(float(loop.points[:, 0].min()) for loop in loops) < -1e-6:
            raise Unsupported('revolving a shape across its axis')
        whole = abs(angle) >= 360
        size = 2 * pi if whole else radians(angle)
        count = around or steps(reach, size)
        turn = np.arange(count) * (2 * pi / count) if whole else np.linspace(0, size, count + 1)
        points, triangles, faces, base, starts = [], [], [], 0, []
        for loop in loops:
            ring = loop.points.copy()
            ring[np.abs(ring[:, 0]) < 1e-7, 0] = 0.0
            rows = np.empty((len(turn), len(ring), 3))
            rows[..., 0] = np.cos(turn)[:, None] * ring[:, 0]
            rows[..., 1] = np.sin(turn)[:, None] * ring[:, 0]
            rows[..., 2] = ring[:, 1]
            index = np.arange(base, base + rows.shape[0] * len(ring)).reshape(len(turn), -1)
            index[:, ring[:, 0] == 0] = index[0, ring[:, 0] == 0]  # on the axis there is one point, not a ring
            index = np.concatenate([index, index[:, :1]], 1)
            if whole:
                index = np.concatenate([index, index[:1]])
            a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]
            squares = np.stack([a, c, b, a, d, c], -1).reshape(-1, 3)
            start = number(len(loop.runs), lambda i, loop=loop: _turned(loop, i, place))
            run = np.repeat(np.arange(len(loop.runs)), [last - first for _, first, last in loop.runs])
            on = np.repeat(np.tile(start + run, len(index) - 1), 2)
            a, b, c = squares.T
            keep = (a != b) & (b != c) & (c != a)
            for own, (source, first, last) in enumerate(loop.runs, start):
                last %= len(ring)
                if whole and source is LINE and ring[first][1] == ring[last][1] and 0 in (ring[first][0], ring[last][0]):
                    down = ring[first][0] == 0
                    disc = index[:-1, last if down else first][_disc(len(turn))]  # without a point in the middle
                    keep &= on != own
                    squares, on = np.concatenate([squares, disc[:, ::-1] if down else disc]), np.append(on, np.full(len(disc), own))
                    keep = np.append(keep, np.ones(len(disc), bool))
            starts.append(index[[0, -1], :-1])
            points.append(rows.reshape(-1, 3))
            triangles.append(squares[keep])
            faces.append(on[keep])
            base += rows.shape[0] * len(ring)
        if not whole:
            flat = np.asarray(triangulate([loop.points for loop in loops]), 'i8')
            cap = number(2, lambda side, end=turn[-1]: (GeomType.PLANE, place.position, place.turn(
                (-sin(end), cos(end), 0) if side else (0, -1, 0)), None, None))
            for side in (0, 1):
                corners = np.concatenate([ends[side] for ends in starts])
                triangles.append(corners[flat[:, ::-1] if side else flat])
                faces.append(np.full(len(flat), cap + side))
        triangles = np.concatenate(triangles)
        if size < 0:
            triangles = triangles[:, ::-1]
        points = np.concatenate(points) @ np.array(place.rows).T + place.at
        used = np.zeros(len(points), bool)
        used[triangles] = True
        triangles = (np.cumsum(used) - 1)[triangles]
        bodies.append(Part(solid=solid_of(points[used], triangles, np.concatenate(faces))))
    return bodies[0] if len(bodies) == 1 else Part()._add(bodies)


def _turned(loop, i, place):
    """the surface that a run of a loop makes when it goes around"""
    source, first, last = loop.runs[i]
    up, x = place.z_axis.direction, place.x_axis.direction
    a, b = loop.points[first], loop.points[last % len(loop.points)]
    if source is LINE:
        if abs(a[1] - b[1]) < 1e-9:
            return GeomType.PLANE, place.point((0, 0, a[1])), up if b[0] < a[0] else -up, None, x
        if abs(a[0] - b[0]) < 1e-9:
            return GeomType.CYLINDER, place.position, up, float(a[0]), x
        opens = (b[0] - a[0]) / (b[1] - a[1])
        return GeomType.CONE, place.point((0, 0, a[1] - a[0] / opens)), up, float(opens), x
    if is_arc(source):
        _, away, height, radius = source
        if abs(away) < 1e-9:
            return GeomType.SPHERE, place.point((0, 0, height)), None, radius
        return GeomType.TORUS, place.point((0, 0, height)), up, radius
    return GeomType.OTHER, place.position, up, source


def revolve_faces(faces, axis, angle):
    groups, place = [], None
    for face in faces:
        if isinstance(face, BodyFace):
            face = face.flat()
        z = axis.direction
        normal = face.place.z_axis.direction
        if abs(normal.dot(z)) > 1e-9 or abs((axis.position - face.place.position).dot(normal)) > 1e-6:
            raise Unsupported('revolving around an axis that is not in the plane of the sketch')
        # x points from the axis to where the shape is
        out = normal.cross(z)
        points = np.concatenate([loop.points for loop in face.loops])
        reach = points @ np.array([out.dot(face.place.x_axis.direction), out.dot(face.place.y_axis.direction)])
        reach = reach + (face.place.position - axis.position).dot(out)
        if abs(reach.min()) > abs(reach.max()):
            out = -out
        own = Plane(axis.position, out, z).location
        to = own.inverse() * face.place
        rows = np.array(to.rows)
        loops = []
        for loop in face.loops:
            flat = rows[[0, 2]][:, :2]
            moved = loop.changed(flat, np.array([to.at[0], to.at[2]]))
            loops.append(moved if (loop.area() > 0) == (moved.area() > 0) else moved.reversed())
        groups.append(revolved([loops], own, angle))
    return groups[0] if len(groups) == 1 else Part()._add(groups)


def swept(face, path):
    """a face along edges that go on smoothly"""
    if isinstance(face, BodyFace):
        face = face.flat()
    edges = path._edges
    points, ways = [], []
    for edge in edges:
        if edge.points is not None:
            raise Unsupported('a sweep along the edge of a solid')
        cuts = np.linspace(0, 1, len(edge.polyline())) if edge.is_line or edge.is_arc else edge._cuts()
        line, along = edge.at(cuts)
        along = along / np.linalg.norm(along, axis=1)[:, None]
        if points:
            if ways[-1][-1] @ along[0] < cos(radians(1)):
                raise Unsupported('a sweep around a sharp corner')
            middle = ways[-1][-1] + along[0]
            ways[-1][-1] = middle / np.linalg.norm(middle)
            line, along = line[1:], along[1:]
        points.append(line)
        ways.append(along.copy())
    counts = [len(line) for line in points]
    points, ways = np.concatenate(points), np.concatenate(ways)
    closed = np.linalg.norm(points[0] - points[-1]) < 1e-6
    if closed:
        raise Unsupported('a sweep that closes')
    start = np.array([*face.place.z_axis.direction])
    if abs(start @ ways[0]) < 1 - 1e-6:
        raise Unsupported('a sweep of a sketch that is not square to its path')
    # in a plane the section keeps upright. out of it only a circle around the path stays the same however it turns
    flat = np.linalg.svd(points - points.mean(0), full_matrices=False)
    normal = flat[2][-1]
    if flat[1][-1] > 1e-6 or np.abs(ways @ normal).max() > 1e-6:
        loop = face.loops[0]
        middle = face.place.inverse().point(points[0])
        if len(face.loops) > 1 or len(loop.runs) > 1 or not is_arc(loop.runs[0][0]) or hypot(
                loop.runs[0][0][1] - middle.X, loop.runs[0][0][2] - middle.Y) > 1e-6:
            raise Unsupported('a sweep along a path that is not flat')
        sides = [np.array([*face.place.x_axis.direction])]
        for old, new in zip(ways, ways[1:]):
            side = sides[-1] - new * (sides[-1] @ new)
            sides.append(side / np.linalg.norm(side))
        sides = np.array(sides)
    else:
        sides = np.repeat(normal[None], len(points), 0)
    others = np.cross(ways, sides)
    frame = np.stack([sides[0], others[0]])
    corners, triangles, faces, base, rings = [], [], [], 0, []
    looks = 1 if start @ ways[0] > 0 else -1
    for loop in face.loops:
        ring = np.column_stack([loop.points, np.zeros(len(loop.points))]) @ np.array(face.place.rows).T + face.place.at
        ring = (ring - points[0]) @ frame.T
        rows = points[:, None] + ring[None, :, :1] * sides[:, None] + ring[None, :, 1:] * others[:, None]
        if (np.einsum('ijk,ik->ij', np.diff(rows, axis=0), ways[:-1] + ways[1:]) <= 0).any():
            raise Unsupported('a sweep around a bend tighter than the sketch')
        corners.append(rows.reshape(-1, 3))
        triangles.append(_grid(base, len(ring), len(points)))
        straight = [edge.is_line for edge in edges]
        first = number(len(edges) * len(loop.runs), lambda i, loop=loop: _along(face, loop, straight, i))
        run = np.repeat(np.arange(len(loop.runs)), [last - begin for _, begin, last in loop.runs])
        piece = np.repeat(np.arange(len(edges)), [counts[0] - 1, *counts[1:]])
        faces.append(np.repeat((first + piece[:, None] * len(loop.runs) + run).reshape(-1), 2))
        rings.append((np.arange(base, base + len(ring)), np.arange(base + len(ring) * (len(points) - 1), base + len(ring) * len(points))))
        base += len(ring) * len(points)
    flat = np.asarray(triangulate([loop.points for loop in face.loops]), 'i8')
    cap = number(2, lambda side: (GeomType.PLANE, points[-1 if side else 0], ways[-1] if side else -ways[0], None, None))
    for side in (0, 1):
        index = np.concatenate([ring[side] for ring in rings])
        triangles.append(index[flat if side else flat[:, ::-1]])
        faces.append(np.full(len(flat), cap + side))
    triangles = np.concatenate(triangles)
    if looks < 0:
        triangles = triangles[:, ::-1]
    return Part(solid=solid_of(np.concatenate(corners), triangles, np.concatenate(faces)))


def _along(face, loop, straight, i):
    piece, run = divmod(i, len(loop.runs))
    if not straight[piece]:
        return (GeomType.OTHER,)
    if sum(1 for _ in straight) > 1:
        return (GeomType.OTHER,)
    return Prism([loop], face.place, 0.0, 1.0)._side(loop, [[(0.0, 0.0), (0.0, 1.0)]], run)


def lofted(sections, ruled=False):
    """between two flat faces with the same corners in the same order"""
    if len(sections) != 2:
        raise Unsupported('a loft through more than two sketches')
    low, high = sections
    to = low.place.inverse() * high.place
    if len(low.loops) != 1 or len(high.loops) != 1 or not to.still or abs(to.at[2]) < 1e-6:
        raise Unsupported('a loft between sketches with holes, or turned against each other')
    one, two = low.loops[0], high.loops[0].changed(((1, 0), (0, 1)), np.array(to.at[:2]))
    if len(one.runs) != len(two.runs) or any(a[0] is not b[0] and a[0][0] != b[0][0] for a, b in zip(one.runs, two.runs)):
        raise Unsupported('a loft between different shapes')
    if any(source is not LINE and not is_arc(source) for source, _, _ in one.runs):
        raise Unsupported('a loft between free curves')
    middle = np.abs(_mean(one) - _mean(two)).max()
    if middle > 1e-6:
        raise Unsupported('a loft between sketches that are not above each other')
    parts = [], []
    for (a, first, last), (b, start, end) in zip(one.runs, two.runs):
        pieces = one.piece(first, last), two.piece(start, end)
        count = max(len(piece) for piece in pieces)
        for out, source, piece in zip(parts, (a, b), pieces):
            if len(piece) != count:
                t = np.linspace(0, 1, count)
                angles = np.unwrap(np.arctan2(piece[:, 1] - source[2], piece[:, 0] - source[1]))
                angle = np.interp(t, np.linspace(0, 1, len(piece)), angles)
                piece = np.stack([source[1] + source[3] * np.cos(angle), source[2] + source[3] * np.sin(angle)], 1)
            out.append((source, piece))
        ways = [piece[1] - piece[0] for piece in pieces]
        if ways[0] @ ways[1] < 0.99 * hypot(*ways[0]) * hypot(*ways[1]) and a is LINE:
            raise Unsupported('a loft that twists')
    one, two = Loop.join(parts[0]), Loop.join(parts[1])
    count = len(one.points)
    height = to.at[2]
    points = np.concatenate([np.column_stack([one.points, np.zeros(count)]), np.column_stack([two.points, np.full(count, height)])])
    sides = _grid(0, count, 2)
    start = number(len(one.runs) + 2, lambda i: _lofted_side(low.place, one, two, height, i))
    on = np.repeat(np.repeat(np.arange(len(one.runs)), [last - first for _, first, last in one.runs]), 2) + start
    bottom, top = (np.asarray(triangulate([loop.points]), 'i8') for loop in (one, two))
    triangles = np.concatenate([sides, bottom[:, ::-1], top + count])
    faces = np.concatenate([on, np.full(len(bottom), start + len(one.runs)), np.full(len(top), start + len(one.runs) + 1)])
    if height < 0:
        triangles = triangles[:, ::-1]
    return Part(solid=solid_of(points @ np.array(low.place.rows).T + low.place.at, triangles, faces))


def _mean(loop):
    return (loop.points.min(0) + loop.points.max(0)) / 2


def _lofted_side(place, one, two, height, i):
    up = place.z_axis.direction * (1 if height > 0 else -1)
    if i >= len(one.runs):
        top = i > len(one.runs)
        return GeomType.PLANE, place.point((0, 0, height if top else 0)), up if top else -up, None, place.x_axis.direction
    (source, first, last), (other, start, _) = one.runs[i], two.runs[i]
    a, b, c = (Vector(*one.points[first], 0), Vector(*one.points[last % len(one.points)], 0), Vector(*two.points[start], height))
    if source is LINE:
        d = Vector(*two.points[two.runs[i][2] % len(two.points)], height)
        normal = (b - a).cross(c - a).normalized() * (1 if height > 0 else -1)
        if abs((d - a).dot(normal)) < 1e-6:
            return GeomType.PLANE, place.point(a), place.turn(normal), None, None
    elif hypot(source[1] - other[1], source[2] - other[2]) < 1e-9 and abs(source[3] - other[3]) > 1e-9:
        opens = (other[3] - source[3]) / height
        return GeomType.CONE, place.point((source[1], source[2], -source[3] / opens)), place.z_axis.direction, opens
    return (GeomType.OTHER,)


# fillets and chamfers

def edges_changed(body, edges, end):
    """`end`: ('fillet', radius) or ('chamfer', length, length). edges of `body` get it"""
    body = body.fused()
    edges = list({id(edge): edge for edge in edges}.values())
    if not edges:
        raise ValueError('no edges to fillet or chamfer')
    if min(end[1:]) <= 0:
        raise ValueError('a fillet or chamfer needs a size above 0')
    if any(edge.owner is not body for edge in edges):
        edges = [_found(body, edge) for edge in edges]
    prism = body._prism()
    if prism is not None and body._topology[1] is None:
        changed = _prism_changed(prism, edges, end)
        if changed is not None:
            return Part(prisms=[changed])
        real = Part(solid=body.solid)  # not something the recipe can say, work on the triangles
        return edges_changed(real, [_found(real, edge) for edge in edges], end)
    return _cut_edges(body, edges, end)


def _found(body, edge):
    """the edge of `body` in the same place"""
    middle, length = edge.center(), edge.length
    for own in body.edges():
        if (own.center() - middle).length < 1e-4 and abs(own.length - length) < 1e-3 + 1e-3 * length:
            return own
    raise Unsupported('a fillet or chamfer of an edge that is no longer there')


def _spread(loop, picked):
    """like OCC, a fillet goes on where the outline goes on smoothly"""
    arrive, leave = loop.along()
    count, picked = len(loop.runs), set(picked)
    smooth = [float(arrive[first] @ leave[first]) > 1 - 1e-7 for _, first, _ in loop.runs]
    grown = True
    while grown:
        grown = False
        for run in range(count):
            before = (run - 1) % count
            if smooth[run] and (run in picked) != (before in picked):
                picked |= {run, before}
                grown = True
    return picked


def _prism_changed(prism, edges, end):
    roles = [edge.role for edge in edges]
    if None in roles or prism.taper:
        return None
    corners = [(role[1], role[2]) for role in roles if role[0] == 'side']
    rims = {}
    for role in roles:
        if role[0] == 'end':
            rims.setdefault((role[1], role[2]), set()).add(role[3])
    for (side, which), picked in rims.items():
        if prism.ends[side][which] or len(_spread(prism.loops[which], picked)) != len(prism.loops[which].runs):
            return None
    loops, ends = list(prism.loops), [list(own) for own in prism.ends]
    ways = [loop.along() for loop in loops] if corners else []

    def turn(which, corner):
        arrive, leave = ways[which][0][corner], ways[which][1][corner]
        return arrive[0] * leave[1] - arrive[1] * leave[0]
    corners = [(which, corner) for which, corner in corners if abs(turn(which, corner)) > 1e-7]  # the others are smooth already
    if corners:
        if rims:
            # with all edges around a corner rounded alike the corner becomes part of a ball
            whole = {(side, which) for side in (0, 1) for which in range(len(loops))}
            every = [(which, corner) for which, loop in enumerate(loops) for corner in loop.corners()
                     if abs(turn(which, corner)) > 1e-7]
            if end[0] != 'fillet' or set(rims) != whole or set(corners) != set(every):
                raise Unsupported('a fillet or chamfer of only some of the edges that meet in a corner')
        for which in {which for which, _ in corners}:
            wanted = [corner for own, corner in corners if own == which]
            if rims and any(turn(which, corner) < 0 for corner in wanted):
                raise Unsupported('a fillet of all edges around an inside corner')
            loops[which] = round_corners(loops[which], wanted, end[1], None if end[0] == 'fillet' else end[1:])
        if end[0] == 'chamfer' and abs(end[1] - end[2]) > 1e-9:
            raise Unsupported('a chamfer with two lengths')
    if rims and end[0] == 'chamfer' and abs(end[1] - end[2]) > 1e-9:
        raise Unsupported('a chamfer with two lengths')
    for side, which in rims:
        ends[side][which] = end
    changed = Prism(loops, prism.place, prism.low, prism.high, ends)
    changed.rings()  # raises if it does not fit
    for which in range(len(loops)):
        changed.bands(which)
    return changed


def _cut_edges(body, edges, end):
    """with cutters, on any solid: whole outlines of flat faces with straight walls, and single straight edges"""
    if end[0] == 'chamfer' and abs(end[1] - end[2]) > 1e-9:
        raise Unsupported('a chamfer with two lengths')
    size = end[1]
    left = {id(edge): edge for edge in edges}
    cut, add = [], []
    for face in body._known()[0]:
        if not left or not face.is_planar or not any(face is own for edge in left.values() for own in edge.on):
            continue
        rings = face._loops() if len(face._edges) > 1 else [face._edges]
        chosen = [ring for ring in rings if all(id(edge) in left and _wall(face, edge, size) for edge in ring)]
        if chosen:
            cut.append(_rim_cutter(face, rings, chosen, end))
            for ring in chosen:
                for edge in ring:
                    left.pop(id(edge))
    straight = list(left.values())
    seen = set()
    for edge in straight:
        for corner in edge.vertices():
            if corner._key() in seen:
                raise Unsupported('a fillet or chamfer of only some of the edges that meet in a corner')
            seen.add(corner._key())
    for edge in straight:
        convex, cutter = _edge_cutter(body, edge, end)
        (cut if convex else add).append(cutter)
    solid = body.solid
    if add:
        solid = Manifold.batch_boolean([solid, *add], OpType.Add)
    if cut:
        solid = Manifold.batch_boolean([solid, *cut], OpType.Subtract)
    return Part(solid=solid)


def _wall(face, edge, size):
    """does the material go straight down from this edge of a flat face, further than `size`"""
    other = edge.on[0] if edge.on[1] is face else edge.on[1]
    up = face.surface.way
    if other.is_planar:
        if abs(other.surface.way.dot(up)) > 1e-6:
            return False
    elif other.geom_type == GeomType.CYLINDER:
        if other.surface.way.cross(up).length > 1e-6:
            return False
    else:
        return False
    level = face.center().dot(up)
    for own in other._edges:
        points = own.data if own.is_line else edge_points(own).tolist()
        depth = [level - up.dot(point) for point in points]
        least, most = min(depth), max(depth)
        if least < -1e-6:
            return False  # the wall goes up, this is an inside corner
        if own is not edge and most > 1e-6 and least < size + 1e-6 and not (own.is_line and least < 1e-6 and most > size + 1e-6):
            return False
    return True


def _rim_cutter(face, rings, chosen, end):
    up = face.surface.way
    plane = Plane(face.center(), z_dir=up)
    back = plane.location.inverse()
    size = end[1]
    before, after, parts = [], [], []
    for ring in rings:
        loop = ring_loop(ring, back)
        if (loop.area() > 0) != (ring is rings[0]):
            loop = loop.reversed()
        before.append(loop)
        picked = any(ring is one for one in chosen)
        after.append(loop.inset(size) if picked else loop)
        if picked:
            parts.append(loop)
    check_moved(before, after)
    if end[0] == 'chamfer':
        section = [(-BEYOND, size + BEYOND), (size + BEYOND, -BEYOND), (-BEYOND, -BEYOND)]
        flat = 1
    else:
        arc = _corner(end)[::-1]
        section = [(-BEYOND, size), *arc, (size, -BEYOND), (-BEYOND, -BEYOND)]
        flat = len(arc)
    points, triangles, faces, base = [], [], [], 0
    for loop in parts:
        inward, count = loop.inward(), len(loop.points)
        rows = np.stack([np.column_stack([loop.points + inward * by, np.full(count, -down)]) for by, down in section])
        points.append(rows.reshape(-1, 3))
        triangles.append(_grid(base, count, len(section), close_up=True)[:, ::-1])
        # the slope or the arc is what stays, the other sides end up in the air
        start = number(3 * len(loop.runs), lambda i, loop=loop: _rim_side(loop, plane.location, size, end[0], i))
        run = np.repeat(np.arange(len(loop.runs)), [last - first for _, first, last in loop.runs])
        kind = np.full(len(section), 1)
        kind[(1 if end[0] == 'fillet' else 0):][:flat - (end[0] == 'fillet')] = 0
        kind[0] = 2 if end[0] == 'fillet' else 0
        faces.append(np.repeat((start + kind[:, None] * len(loop.runs) + run).reshape(-1), 2))
        base += len(rows) * count
    points = np.concatenate(points) @ np.array(plane.location.rows).T + plane.location.at
    made = solid_of(points, np.concatenate(triangles), np.concatenate(faces))
    if made.volume() < 0:
        raise Unsupported('a fillet or chamfer that turned inside out')
    return made


def _rim_side(loop, place, size, how, i):
    kind, run = divmod(i, len(loop.runs))
    if kind:
        return (GeomType.OTHER,)
    end = ('fillet', size) if how == 'fillet' else ('chamfer', size, size)
    band = [(inwards, -along) for inwards, along in reversed(_corner(end))]
    kind, point, *rest = Prism([loop], place, -1.0, 0.0)._side(loop, [band], run)
    if kind == GeomType.PLANE:  # it faces out of the material that is left
        return kind, point, *rest
    return kind, point, *rest


def _edge_cutter(body, edge, end):
    """for one straight edge between two flat faces that ends square on both sides"""
    if not edge.is_line or not all(face.is_planar for face in edge.on):
        raise Unsupported('a fillet or chamfer of this kind of edge')
    a, b = edge.data
    along = (b - a).normalized()
    one, two = (face.surface.way for face in edge.on)
    size = end[1]
    angle = atan2(one.cross(two).length, one.dot(two))  # between the normals
    if angle < 1e-3 or angle > pi - 1e-2:
        raise Unsupported('a fillet or chamfer of an edge that is nearly flat')
    # directions into each face, away from the edge
    into = []
    for face, normal in zip(edge.on, (one, two)):
        way = normal.cross(along)
        points = np.concatenate([edge_points(own) for own in face._edges if own is not edge])
        reach = (points - np.array([*a])) @ np.array([*way])
        if abs(reach.min()) > abs(reach.max()):
            way, reach = -way, -reach
        into.append((way, reach, points))
    convex = into[0][0].dot(two) < 0
    back = size if end[0] == 'chamfer' else size * tan(angle / 2)
    for way, reach, points in into:
        along_edge = (points - np.array([*a])) @ np.array([*along])
        beside = (along_edge > -1e-6) & (along_edge < (b - a).length + 1e-6)
        if ((reach > 1e-6) & (reach < back + 1e-6) & beside).any() or reach.max() < back + 1e-6:
            raise Unsupported('a fillet or chamfer that swallows an edge')
    # square ends, with nothing beyond them
    ends = []
    for point, out in ((a, -along), (b, along)):
        others = {id(face): face for own in body.edges() for face in own.on
                  if any((end - point).length < 1e-6 for end in (own.spot(0), own.spot(1)))
                  and face not in edge.on}
        if len(others) != 1:
            raise Unsupported('a fillet or chamfer of an edge with a complicated end')
        only = next(iter(others.values()))
        if not only.is_planar or only.surface.way.dot(out) < 1 - 1e-6:
            raise Unsupported('a fillet or chamfer of an edge with a slanted end')
        ends.append(point + out * (BEYOND if convex else 0))
    u, v = into[0][0], into[1][0]
    sign = 1 if convex else -1  # an inside corner is filled, and the filling reaches into the material
    outer = (one + two).normalized() * (BEYOND * sign)
    first, last = u * back, v * back
    if end[0] == 'chamfer':
        slope = (last - first).normalized() * BEYOND * 2
        section = [first - slope, last + slope, outer * 3] if convex else [first, last, outer]
        if convex:
            section = [first, last, last + two * BEYOND, outer * 2, first + one * BEYOND]
    else:
        middle = first - one * size * sign
        x, y = (first - middle) / size, None
        turn = angle
        y = (last - middle) / size - x * cos(turn)
        y = y.normalized()
        count = max(4, ceil(steps(size, turn) / 2))
        arc = [middle + (x * cos(turn * i / count) + y * sin(turn * i / count)) * size for i in range(count + 1)]
        section = [*arc, last + two * BEYOND * sign, outer * 2, first + one * BEYOND * sign]
    if not convex:
        section = [*section[:len(section) - (3 if end[0] == 'fillet' else 1)], outer * 2]
    count = len(section)
    points = np.array([[*(at + corner)] for at in ends for corner in section])
    slopes = count - (3 if convex else 1) - 1
    local = Plane(a, u, u.cross(v))
    flat = np.array([[corner.dot(local.x_dir), corner.dot(local.y_dir)] for corner in section])
    if Loop.polygon(flat).area() < 0:
        raise Unsupported('a fillet or chamfer that turned inside out')
    caps = np.asarray(triangulate([flat]), 'i8')
    normal_along = u.cross(v).dot(along) > 0
    sides = _grid(0, count, 2)
    triangles = np.concatenate([sides, caps[:, ::-1], caps + count])
    if not normal_along:
        triangles = triangles[:, ::-1]
    if end[0] == 'chamfer':
        normal = (one + two).normalized() if back else one
        describe = lambda i: (GeomType.PLANE, a + first, normal, None, None)
    else:
        axis = a + first - one * size * sign
        describe = lambda i: (GeomType.CYLINDER, axis, along, size)
    start = number(1, describe)
    rest = number(2 + count, lambda i: (GeomType.PLANE, a if i == 0 else b, -along if i == 0 else along, None, None)
                  if i < 2 else (GeomType.OTHER,))
    which = np.concatenate([np.repeat([start if i < slopes + (0 if end[0] == 'fillet' else 0) else rest + 2 + i for i in range(count)], 2),
                            np.full(len(caps), rest), np.full(len(caps), rest + 1)])
    return convex, solid_of(points, triangles, which)


# hollow and cut

def shelled(body, amount, openings):
    """the walls of an extruded sketch, `-amount` thick, open at the bottom or the top"""
    prism = body._prism()
    if amount >= 0 or prism is None or not prism.plain or len(prism.loops) != 1:
        raise Unsupported('offset of this solid')
    loop, by = prism.loops[0], -amount
    arrive, leave = loop.along()
    if (arrive[:, 0] * leave[:, 1] - arrive[:, 1] * leave[:, 0]).min() < -1e-7:
        raise Unsupported('offset of a solid with an inside corner')
    inner = loop.inset(by)
    if any(is_arc(source) and source[3] < 1e-6 for source, _, _ in inner.runs):
        raise Unsupported('offset of a solid by the radius of its corners')
    check_moved([loop], [inner])
    known = body.faces()
    caps = [any(face is one for one in openings) for face in list.__getitem__(known, slice(0, 2))]
    if sum(caps) != len(openings):
        raise Unsupported('offset with an opening in the side')
    low, high = (prism.low if caps[0] else prism.low + by), (prism.high if caps[1] else prism.high - by)
    if high - low < 1e-6:
        raise Unsupported('offset of a solid that is too thin')
    if not openings:
        return Part(prisms=[Prism([inner], prism.place, low, high)])
    cutter = Prism([inner], prism.place, low - (1 if caps[0] else 0), high + (1 if caps[1] else 0))
    return body - Part(prisms=[cutter])


def halved(body, plane, sign):
    """what is on one side of a plane"""
    box = body.bounding_box()
    size = 2 * (box.diagonal + (box.center() - plane.origin).length) + 1
    loop = Loop.polygon([(-size, -size), (size, -size), (size, size), (-size, size)])
    half = Prism([loop], plane.location, 0.0 if sign > 0 else -size, size if sign > 0 else 0.0)
    return body & Part(prisms=[half])
