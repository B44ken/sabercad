"""solids: triangles in manifold3d, and for every triangle the number of the exact surface it lies on. a sketch is one too"""
from bisect import bisect_right
from math import atan2, cos, pi, sin

import numpy as np
from manifold3d import Error, Manifold, Mesh64, OpType

from .curves import Edge, ShapeList, Traced, Vertex, Wire, chain
from .space import Axis, BoundBox, GeomType, Known, Location, Plane, Unsupported, Vector

# every surface has a number, which the triangles carry through all booleans. they are described only when asked for
_starts, _makers, _count = [], [], 0


def number(count, maker):
    """numbers for `count` surfaces. maker(i) describes one, see Surface"""
    global _count
    start = _count
    _starts.append(start)
    _makers.append(maker)
    _count += count
    return start


class Surface:
    """`goes_around`: it can meet itself, unlike what a fillet makes in a corner. `x`: what x of a plane made from a flat face is
    in build123d, if that is certain. `drawn`: that is the way a line was drawn. `wide`: how far the middle of a ring is from its axis"""
    __slots__ = 'kind', 'point', 'way', 'radius', 'goes_around', 'x', 'wide', 'drawn'

    def __init__(self, kind, point=None, way=None, radius=None, goes_around=True, x=None, wide=None, drawn=False):
        self.wide, self.drawn = wide, drawn
        self.kind, self.radius, self.goes_around = kind, radius, goes_around and point is not None
        self.point, self.way, self.x = (v if v is None or isinstance(v, Vector) else Vector(v) for v in (point, way, x))

    def moved(self, place):
        """a sketch that was extruded is stretched along its normal, so `place` can change lengths"""
        return Surface(self.kind, self.point and place.point(self.point), self.way and place.turn(self.way).normalized(),
                       self.radius, self.goes_around, self.x and place.turn(self.x), self.wide, self.drawn)

    def same(self, other):
        if self is other:
            return True
        if self.kind != other.kind:
            return False
        if self.kind == GeomType.OTHER:  # radius is the curve it comes from
            return (self.radius is not None and self.radius == other.radius and (self.point - other.point).length < 1e-6
                    and (self.way - other.way).length < 1e-6 and (self.x - other.x).length < 1e-6)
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


# faces and edges of solids

class Face(Known):
    """a face of a solid or a sketch. its surface and edges are worked out when they are asked for"""
    owner = fill = _way = _rings = _side = None

    def __init__(self, surface, area, center, points):
        self.surface, self.kind, self.area, self._center, self._points = surface, surface.kind, area, center, points
        self._edge_list, self.is_planar = [], surface.kind == GeomType.PLANE

    @property
    def geom_type(self):
        if self.kind == GeomType.OTHER and self.surface.radius is None:
            raise Unsupported('the kind of a face made by a sweep')
        return self.kind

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
        middle, radius, out = self._around()
        if out is None or self.kind not in (GeomType.CYLINDER, GeomType.CONE):
            raise Unsupported('the center of a round face')
        return middle + out * radius

    def _around(self):
        """build123d has the center of a cylinder or cone on the surface, halfway up and around: the point on the axis, the
        radius there, and the way out to it, None if the face goes all around"""
        if self.surface.way is None:
            raise Unsupported('the center of a round face')
        if self._way is None:
            way = np.array([*self.surface.way])
            away = self._points() - np.array([*self.surface.point])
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
            radius = abs(self.surface.radius * middle) if self.kind == GeomType.CONE else self.surface.radius
            self._way = (self.surface.point + self.surface.way * middle, radius,
                         Vector(x * cos(half) + y * sin(half)) if gaps[widest] > 0.15 else None)
        return self._way

    def _reach(self, axis):
        along = (self._points() - np.array([*axis.position])) @ np.array([*axis.direction])
        return float(along.min()), float(along.max())

    def span(self, axis):
        if self.is_planar or self.kind in (GeomType.CYLINDER, GeomType.CONE):
            if self.is_planar or self._around()[2] is not None:
                at = axis.along(self.center())
                return at, at
            middle, radius, _ = self._around()
            at, reach = axis.along(middle), radius * axis.direction.cross(self.surface.way).length
            return (at - reach, at + reach) if reach > 1e-9 else (at, at)
        low, high = self._reach(axis)
        inside = (high - low) / 20  # it is somewhere in the middle, never on the border
        return low + inside, high - inside

    def out_at(self, point):
        """the way out of the material"""
        own = self.surface
        if self.is_planar:
            return own.way
        if self.kind == GeomType.OTHER:
            raise Unsupported('a fillet or chamfer next to a free face')
        if self._side is None:
            a, b, c = (Vector(corner) for corner in self._points()[:3])
            self._side = 1 if self._from_middle(a).dot((b - a).cross(c - a)) > 0 else -1
        return self._from_middle(point) * self._side

    def _from_middle(self, point):
        own, away = self.surface, point - self.surface.point
        if self.kind == GeomType.SPHERE:
            return away.normalized()
        out = (away - own.way * away.dot(own.way)).normalized()
        if self.kind == GeomType.CONE:
            return (out - own.way * own.radius).normalized()
        return out if self.kind == GeomType.CYLINDER else (away - out * own.wide).normalized()

    def normal_at(self, *place):
        if not self.is_planar:
            raise Unsupported('the normal of a round face')
        return self.surface.way

    def workplane(self):
        if not self.is_planar or self.surface.x is None:
            raise Unsupported('a plane on a face whose x direction is not certain')
        return self._center, self.surface.x, self.surface.way

    @property
    def radius(self):
        if self.kind not in (GeomType.CYLINDER, GeomType.SPHERE):
            raise Unsupported('the radius of a face that is not a cylinder or ball')
        return self.surface.radius

    @property
    def axis_of_rotation(self):
        if self.kind in (GeomType.CYLINDER, GeomType.CONE, GeomType.TORUS):
            return Axis(self.surface.point, self.surface.way)

    def _runs_along(self, way, flat, tolerance):
        if not self.is_planar:
            if flat:
                return False
            if self.kind in (GeomType.OTHER, GeomType.SPHERE):
                raise Unsupported('filtering balls and free faces by an axis')
        return self.surface.way.cross(way).length <= max(tolerance, 1e-9)

    def edges(self):
        """build123d has an edge where a face that goes all around meets itself, which here is nothing special"""
        goes_around = not self.is_planar and self.surface.goes_around and (self.surface.way is None or self._around()[2] is None)
        return ShapeList([*self._edges, *([Seam(self)] if goes_around else [])])

    def vertices(self):
        return corners_of(self.edges(), self.owner)

    def faces(self):
        return ShapeList([self], known=True)

    face = lambda self: self
    solids = lambda self: ShapeList()

    def _loops(self):
        """its edges as rings of (edge, is it the other way around), the outline first"""
        if self._rings is None:
            rings = chain(self._edges)
            if any((ring[0][0].ends()[0] - ring[-1][0].ends()[not ring[-1][1]]).length > 1e-5 for ring in rings):
                raise Unsupported('the outline of a face that touches itself')
            if len(rings) > 1:
                sizes = [np.linalg.norm(np.ptp(np.concatenate([edge.polyline() for edge, _ in ring]), 0)) for ring in rings]
                if sorted(sizes)[-2] > max(sizes) - 1e-3 or not self.is_planar:
                    raise Unsupported('which outline of a face is the outer one')
                rings.insert(0, rings.pop(sizes.index(max(sizes))))
            self._rings = rings
        return self._rings

    def wires(self):
        return ShapeList(Wire([edge for edge, _ in ring], owner=self.owner) for ring in self._loops())

    def outer_wire(self):
        return list.__getitem__(self.wires(), 0)

    def inner_wires(self):
        return ShapeList(list.__getitem__(self.wires(), slice(1, None)))

    wire = lambda self: self.wires().wire()

    def label(self):
        """a point to hang a label or dimension on: the center, or another one like it if that is not certain"""
        if self.kind not in (GeomType.CYLINDER, GeomType.CONE):
            return self._center
        middle, radius, out = self._around()
        return middle + (out or Plane(middle, z_dir=self.surface.way).x_dir) * radius


class Seam(Edge):
    """the line on a face that goes all around where it starts. it is not known here where that is"""
    data = None

    def __init__(self, face):
        kind = {GeomType.CYLINDER: GeomType.LINE, GeomType.CONE: GeomType.LINE, GeomType.OTHER: GeomType.OTHER}
        self.geom_type, self.face, self.owner = kind.get(face.kind, GeomType.CIRCLE), face, face.owner

    def span(self, axis):
        return self.face.span(axis) if self.geom_type == GeomType.LINE else self.face._reach(axis)

    def _runs_along(self, way, flat, tolerance):
        if flat or self.face.kind == GeomType.CONE:
            raise Unsupported('the seam of a round face')
        return self.face.kind == GeomType.CYLINDER and self.face.surface.way.cross(way).length <= max(tolerance, 1e-9)

    def ends(self):
        raise Unsupported('the seam of a round face')

    center = spot = position_at = tangent_at = vertices = ends
    length = radius = property(ends)


def corners_of(edges, owner):
    seen = {}
    for edge in edges:
        for vertex in edge.vertices():
            seen.setdefault(vertex._key(), Vertex(vertex, owner=owner))
    return ShapeList(seen.values())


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
            # lines that are joined in a sketch are drawn anew
            if surfaces[one].drawn or surfaces[two].drawn or None in (surfaces[one].x, surfaces[two].x) or (surfaces[one].x - surfaces[two].x).length > 1e-6:
                surfaces[one].x = None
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
        own, center = surfaces[at], Vector(*center)
        if own.kind == GeomType.PLANE:  # exactly on it, a cutter that starts there must not be off by a rounding error
            center -= own.way * (center - own.point).dot(own.way)
        faces.append(Face(own, size, center, lambda which=len(faces): corners[face == which].reshape(-1, 3)))
    # edges: runs of triangle sides between the same two faces
    border = np.flatnonzero((face[owner] != face[other]) & (a < b))
    between = np.sort(np.stack([face[owner[border]], face[other[border]]], 1), 1)
    turned = face[owner[border]] != between[:, 0]  # so that the first of the two faces is on the left
    ends = np.stack([np.where(turned, b[border], a[border]), np.where(turned, a[border], b[border])], 1)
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
    """sides put end to end, up to the corners, in the direction that they have"""
    next_to, ahead = {}, set(map(tuple, sides))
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
            lines.append(line if (line[0], line[1]) in ahead else line[::-1])
    return lines


def _edge_between(one, two, points, closed):
    kinds = {one.kind, two.kind}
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
            return Edge(GeomType.LINE, (Vector(a), Vector(b)))
    circle = _round_edge(one, two, points)
    if circle is None:
        return Traced(points, closed)
    middle, way, radius = circle
    start = Vector(a) - middle
    x = (start - way * start.dot(way)).normalized() * radius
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
    edge.points, edge.loose = points, closed
    return edge


def _round_edge(one, two, points):
    """the middle, axis and radius if two surfaces meet in a circle"""
    round_ones = [face.surface for face in (one, two) if face.kind in (GeomType.CYLINDER, GeomType.CONE, GeomType.TORUS)]
    balls = [face.surface for face in (one, two) if face.kind == GeomType.SPHERE]
    flats = [face.surface for face in (one, two) if face.kind == GeomType.PLANE]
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

def reflection(plane):
    """what a mirror does, as a Location"""
    z = plane.z_dir
    rows = tuple(tuple(float(i == j) - 2 * a * b for j, b in enumerate(z)) for i, a in enumerate(z))
    return Location.of(rows, tuple(z * (2 * plane.origin.dot(z))))


class Body(Known):
    """what solids and sketches have in common. `solid` is None if there is nothing"""
    label, owner, parts, _topology = '', None, None, None

    def __init__(self, solid=None):
        self.solid = solid

    def bodies(self):
        return [self] if self.parts is None else self.parts

    def _some(self):
        """could there be anything in it. does not work it out"""
        return any(body.solid is not None for body in self.bodies())

    def __bool__(self):
        return any(body.solid is not None and not body.solid.is_empty() for body in self.bodies())

    def in_place(self):
        """the manifold where it belongs"""
        return self.solid

    def _known(self):
        if self._topology is None:
            self._topology = topology_of(self.in_place())
            for face in self._topology[0]:
                face.owner = self
        return self._topology

    def rotate(self, axis, angle):
        return self.moved(axis.turned(angle))

    def mirror(self, plane=Plane.XY):
        return self.moved(reflection(plane))

    def faces(self):
        return ShapeList(face for body in self.bodies() if body for face in body._known()[0])

    def edges(self):
        return ShapeList({id(edge): edge for face in self.faces() for edge in face.edges()}.values())

    def vertices(self):
        return corners_of(self.edges(), self)

    wires = lambda self: self.faces().wires()
    vertex = lambda self: self.vertices().vertex()
    edge = lambda self: self.edges().edge()
    wire = lambda self: self.wires().wire()
    face = lambda self: self.faces().face()
    solids = lambda self: ShapeList()


class Compound(Body):
    """one or more solids. `parts` are kept apart (a Compound of children), everything else is one body"""

    def __init__(self, obj=None, children=None, label='', solid=None):
        super().__init__(solid)
        self.label = label
        things = children if children is not None else obj
        if things is not None:
            self.parts = [part for thing in _listed(things) for part in _bodies(thing)]
            if len(self.parts) == 1:
                self.solid, self.parts = self.parts[0].solid, None

    def fused(self):
        """as one solid, which it must be for a boolean"""
        return self.solid if self.parts is None else Manifold.batch_boolean([part.solid for part in self.parts], OpType.Add)

    def moved(self, location):
        if self.parts is not None:
            return Compound([part.moved(location) for part in self.parts])
        return Part(solid=self.solid and self.solid.transform(Location(location).matrix()))

    def _with(self, other, how):
        solids = [body.fused() for body in _listed(other) if _bodies(body) and body._some()]
        if self._some():
            solids.insert(0, self.fused())
        elif how != OpType.Add:
            return self
        elif not solids:
            return Part()
        return Part(solid=Manifold.batch_boolean(solids, how) if len(solids) > 1 else solids[0])

    def __add__(self, other):
        return self._with(other, OpType.Add)

    def __radd__(self, other):
        return self if not other else Part() + other + self

    def __sub__(self, other):
        return self._with(other, OpType.Subtract)

    def __and__(self, other):
        if not other:
            return Part()
        return self._with(other, OpType.Intersect)

    def solids(self):
        return ShapeList(Part(solid=piece) for body in self.bodies() if body for piece in body.solid.decompose())

    volume = property(lambda self: sum(body.solid.volume() for body in self.bodies()))
    area = property(lambda self: sum(body.solid.surface_area() for body in self.bodies()))
    is_valid = property(lambda self: all(body.solid.status() == Error.NoError for body in self.bodies()))

    def bounding_box(self):
        boxes = np.array([body.solid.bounding_box() for body in self.bodies() if body])
        if not len(boxes):
            raise ValueError('nothing has no box around it')
        return BoundBox(boxes[:, :3].min(0), boxes[:, 3:].max(0))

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
    return [things] if isinstance(things, Body) else list(things)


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
