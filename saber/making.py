"""solids from scratch: boxes, balls, and sketches that are extruded or revolved"""
from functools import lru_cache
from math import cos, pi, radians, sin

import numpy as np
from manifold3d import triangulate

from .curves import steps
from .flat import LINE, Loop, is_arc
from .kernel import BodyFace, Part, Prism, number, solid_of, surface
from .space import GeomType, Location, Plane, Unsupported, Vector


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
    count = 32 if radius <= 12 else 64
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
