"""solids: triangles in manifold3d, and for every triangle the number of the exact surface it lies on. a sketch is one too"""
import sys
from bisect import bisect_right
from math import asin, atan2, cos, degrees, pi, sin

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
        self.x = self.x and self.x.normalized()

    def moved(self, place):
        """a sketch that was extruded is stretched along its normal, so `place` can change lengths"""
        return Surface(self.kind, self.point and place.point(self.point), self.way and place.turn(self.way).normalized(),
                       self.radius, self.goes_around, self.x and place.turn(self.x), self.wide, self.drawn)

    def same(self, other):
        if self is other:
            return True
        if self.kind != other.kind:
            return False
        close = lambda a, b: (a - b).length < 1e-6
        if self.kind == GeomType.OTHER:  # radius is the curve it comes from
            return self.radius is not None and self.radius == other.radius and all(
                close(*pair) for pair in ((self.point, other.point), (self.way, other.way), (self.x, other.x)))
        if self.kind == GeomType.PLANE:
            return close(self.way, other.way) and abs((self.point - other.point).dot(self.way)) < 1e-6
        if self.kind == GeomType.CONE:  # point is the tip, radius how much it opens per length
            return close(self.point, other.point) and close(self.way * self.radius, other.way * other.radius)
        if abs(self.radius - other.radius) > 1e-6 or self.way and self.way.cross(other.way).length > 1e-6:
            return False
        if self.kind == GeomType.CYLINDER:
            return (other.point - self.point).cross(self.way).length < 1e-6
        return close(self.point, other.point) and abs((self.wide or 0) - (other.wide or 0)) < 1e-6  # a ball or a ring

    def nearest(self, point):
        """on a plane or a cylinder"""
        away = point - self.point
        if self.kind == GeomType.PLANE:
            return point - self.way * away.dot(self.way)
        out = away - self.way * away.dot(self.way)
        return point + out * (self.radius / out.length - 1)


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


def _set_flats(points, wanted):
    for axis, value in wanted:
        points[np.abs(points[:, axis] - value) < 1e-9, axis] = value
    return points


def joined(solids, how):
    """1.8 + 2.2 is not quite 4, which would leave a gap or a sheet between two shapes that touch. so where flats of two of them
    are that close, the later one gets the value of the first"""
    solids = list(solids)
    points = [solid.to_mesh64().vert_properties[:, :3] for solid in solids]
    moves = [[] for _ in solids]
    for axis in range(3):
        flats = []
        for own in points:
            values, times = np.unique(own[:, axis], return_counts=True)
            flats.append(values[times > 2])
        values, whose = np.concatenate(flats), np.repeat(np.arange(len(flats)), [len(own) for own in flats])
        order = np.argsort(values, kind='stable')
        apart = np.diff(values[order])
        for at in np.flatnonzero((apart > 0) & (apart < 1e-9)):
            one, two = sorted((order[at], order[at + 1]), key=lambda k: whose[k])
            moves[whose[two]].append((axis, values[one]))
    for i, wanted in enumerate(moves):
        if wanted:
            solids[i] = solids[i].warp_batch(lambda points, wanted=wanted: _set_flats(np.array(points), wanted))
    return Manifold.batch_boolean(solids, how)


# faces and edges of solids

class Mistake(ValueError):
    """one in the model that is certain, so build123d is not tried after it"""


class Settable(Known):
    """a model can set what is a property here. anything else would do nothing without a word, so it is refused"""
    def __setattr__(self, name, value):
        if name not in ('label', 'color') and type(self).__module__.startswith('saber.') and not isinstance(
                getattr(type(self), name, None), property) and not sys._getframe(1).f_globals.get('__name__', '').startswith('saber.'):
            raise Unsupported(f'setting {type(self).__name__}.{name}')
        object.__setattr__(self, name, value)


class Face(Settable):
    """a face of a solid or a sketch. its surface and edges are worked out when they are asked for"""
    owner = fill = _way = _rings = _side = None

    def __new__(cls, surface, area=None, *_, **__):
        if area is None:  # Face(wire), which is a sketch here
            from .flat import face_from
            return face_from([surface])
        return object.__new__(cls)

    def __init__(self, surface, area, center, points):
        self.surface, self.kind, self.area, self._center, self._points = surface, surface.kind, area, center, points
        self._edge_list, self.is_planar = [], surface.kind == GeomType.PLANE

    @property
    def geom_type(self):
        return GeomType.BSPLINE if self.kind == GeomType.OTHER and self.surface.radius is None else self.kind

    @property
    def _edges(self):
        if self.fill:
            self.fill()
        return self._edge_list

    def center(self, center_of=None):
        if center_of is not None:
            raise Unsupported('Face.center(center_of)')
        if self.kind not in (GeomType.CYLINDER, GeomType.CONE):
            return self._center
        middle, radius, out = self._around()
        return middle + (out or -Plane(middle, z_dir=self.surface.way).x_dir) * radius

    def bounding_box(self):
        points = self._points()
        return BoundBox(points.min(0), points.max(0))

    def _around(self):
        """the center of a cylinder or cone is on the surface, halfway up and around: the point on the axis, the radius there, and
        the way out to it, None if the face goes all around"""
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

    def out_at(self, point):
        """the way out of the material"""
        own = self.surface
        if self.is_planar:
            return own.way
        if self.kind == GeomType.OTHER:  # between those of the triangles there
            corners, at = self._points().reshape(-1, 3, 3), np.array([*point])
            near = corners[np.abs(corners - at).max(2).min(1) < 1e-5]
            ways = np.cross(near[:, 1] - near[:, 0], near[:, 2] - near[:, 0])
            if not len(ways):
                raise Unsupported('the way out of a free face')
            ways = np.unique((ways / np.linalg.norm(ways, axis=1)[:, None]).round(6), axis=0)
            return Vector(ways.sum(0)).normalized()
        if self._side is None:
            corners = self._points().reshape(-1, 3, 3)
            ways = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            largest = (ways ** 2).sum(1).argmax()
            self._side = 1 if self._from_middle(Vector(corners[largest].mean(0))).dot(Vector(ways[largest])) > 0 else -1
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
        if not self.is_planar:
            raise Unsupported('a plane on a round face')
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
            if self.surface.way is None or self.kind == GeomType.OTHER:
                return False
        return self.surface.way.cross(way).length <= max(tolerance, 1e-9)

    def edges(self):
        return ShapeList(self._edges)

    def vertices(self):
        return corners_of(self.edges(), self.owner)

    def faces(self):
        return ShapeList([self])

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
    one, two = label[owner], label[other]
    pairs = [divmod(key, len(keys)) for key in set((one * len(keys) + two)[one < two].tolist())]
    pairs = [pair for pair in pairs if surfaces[pair[0]].same(surfaces[pair[1]])]
    if pairs:
        group = _groups(len(keys), *np.array(pairs).T)
        for one, two in pairs:
            low, own, next_to = surfaces[group[one]], surfaces[one], surfaces[two]
            if own.drawn or next_to.drawn or None in (own.x, next_to.x) or (own.x - next_to.x).length > 1e-6:  # lines that are joined in a sketch are drawn anew
                low.x = None
        label = group[label]
    inside = label[owner] == label[other]
    piece = _groups(len(triangles), owner[inside], other[inside])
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


def _groups(count, one, two):
    """things that hang together, by pairs of neighbours: for each the lowest number in its group"""
    group = np.arange(count)
    while True:
        low = group.copy()
        np.minimum.at(low, one, group[two])
        np.minimum.at(low, two, group[one])
        low = low[low]
        if (low == group).all():
            return group
        group = low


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
    circle = _round_edge(one, two, points)
    if closed:  # a ring starts on the side of x
        x = Plane(circle[0], z_dir=circle[1]).x_dir if circle else Vector(1, 0, 0)
        points = np.roll(points[:-1], -np.argmax((points[:-1] @ [*x]).round(6)), 0)
        points = np.concatenate([points, points[:1]])
    a, b = points[0], points[-1]
    if circle is None:
        if not closed and (len(points) == 2 or np.linalg.norm(np.cross(points - a, b - a), axis=1).max() < 1e-6 * np.linalg.norm(b - a)):
            return Edge(GeomType.LINE, (Vector(a), Vector(b)))
        return Traced(points)
    middle, way, radius = circle
    start = Vector(a) - middle
    x = (start - way * start.dot(way)).normalized() * radius
    y = way.cross(x)
    away = points - [*middle]
    turn = np.unwrap(np.arctan2(away @ [*y], away @ [*x]))
    if turn[-1] < 0:
        y = -y
    end = 2 * pi if closed else float(abs(turn[-1]))
    edge = Edge(GeomType.CIRCLE, (middle, x, y, 0.0, end))
    edge.points = points
    return edge


def _round_edge(one, two, points):
    """the middle, axis and radius if two surfaces meet in a circle"""
    round_ones = [face.surface for face in (one, two) if face.kind in (GeomType.CYLINDER, GeomType.CONE, GeomType.TORUS)]
    turned = [face.surface for face in (one, two) if face.kind == GeomType.OTHER and face.surface.point]
    round_ones = round_ones or turned  # something free that was revolved
    balls = [face.surface for face in (one, two) if face.kind == GeomType.SPHERE]
    flats = [face.surface for face in (one, two) if face.kind == GeomType.PLANE]
    if not round_ones and not (balls and flats):
        return None
    point, way = (round_ones or balls)[0].point, (round_ones or flats)[0].way
    away = points - np.array([*point])
    along = away @ np.array([*way])
    radii = np.linalg.norm(away - along[:, None] * np.array([*way]), axis=1)
    radius = float(radii.max())  # the corners of the triangles are on the circle, what was cut later is a hair inside
    off = 0.02 if flats and not turned else 1e-5  # it ends a little off where it meets the flat of something else
    if np.ptp(along) > 2e-3 or np.ptp(radii) > 0.005 * radius + off or flats and way.cross(flats[0].way).length > 1e-6:
        return None
    for surface in round_ones:
        if surface.kind == GeomType.CYLINDER and abs(surface.radius - radius) < 0.01 * radius:
            radius = surface.radius
    height = (flats[0].point - point).dot(way) if flats else float(along.mean())
    return point + way * height, way, radius


# solids

def reflection(plane):
    """what a mirror does, as a Location"""
    z = plane.z_dir
    rows = tuple(tuple(float(i == j) - 2 * a * b for j, b in enumerate(z)) for i, a in enumerate(z))
    return Location.of(rows, tuple(z * (2 * plane.origin.dot(z))))


class Singles(Settable):
    vertex = lambda self: self.vertices().vertex()
    edge = lambda self: self.edges().edge()
    wire = lambda self: self.wires().wire()
    face = lambda self: self.faces().face()
    solid = lambda self: self.solids().solid()


class Body(Singles):
    """what solids and sketches have in common. `solid` is None if there is nothing"""
    label, owner, parts, _topology = '', None, None, None
    _spot = Location()  # where it was moved to since it was made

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

    @property
    def location(self):
        return self._spot

    @location.setter
    def location(self, to):
        new = self.moved(to * self._spot.inverse())
        self.solid, self.parts, self._topology, self._spot = new.solid, new.parts, None, to
        if 'place' in vars(new):  # a sketch
            self.place = new.place

    @property
    def position(self):
        return self._spot.position

    @position.setter
    def position(self, to):
        self.location = Location(Vector(to)) * Location((0, 0, 0), self.orientation)

    @property
    def orientation(self):
        """angles around x, y and z, as Rotation takes them"""
        (a, b, c), (_, _, f), (_, _, i) = self._spot.rows
        if abs(c) > 1 - 1e-9:  # straight up or down: all of it around x
            (_, e, _), (_, h, _) = self._spot.rows[1:]
            return Vector(degrees(atan2(h, e)), 90 if c > 0 else -90, 0)
        return Vector(degrees(atan2(-f, i)), degrees(asin(c)), degrees(atan2(-b, a)))

    @orientation.setter
    def orientation(self, to):
        self.location = Location(self.position) * Location((0, 0, 0), tuple(to))

    def _at_spot(self, location, new):
        new._spot = location * self._spot
        return new

    def clean(self):
        return self

    def rotate(self, axis, angle):
        return self.moved(axis.turned(angle))

    def mirror(self, plane=Plane.XY):
        new = self.moved(reflection(plane))
        new._spot = Location()
        return new

    def faces(self):
        return ShapeList(face for body in self.bodies() if body for face in body._known()[0])

    def edges(self):
        return ShapeList({id(edge): edge for face in self.faces() for edge in face.edges()}.values())

    def vertices(self):
        return corners_of(self.edges(), self)

    wires = lambda self: self.faces().wires()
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
        return self.solid if self.parts is None else joined([part.solid for part in self.parts], OpType.Add)

    def moved(self, location):
        if self.parts is not None:
            return self._at_spot(location, Compound([part.moved(location) for part in self.parts]))
        return self._at_spot(location, Part(solid=self.solid and self.solid.transform(Location(location).matrix())))

    def _with(self, other, how):
        solids = [body.fused() for body in _listed(other) if _bodies(body) and body._some()]
        if self._some():
            solids.insert(0, self.fused())
        elif how != OpType.Add:
            return self
        elif not solids:
            return Part()
        return Part(solid=joined(solids, how) if len(solids) > 1 else solids[0])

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
