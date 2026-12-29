"""solids from scratch: boxes, balls, and sketches that are extruded or revolved"""
from math import cos, pi, radians, sin, tan

import numpy as np
from manifold3d import triangulate

from .curves import steps
from .flat import LINE, Loop, check_moved, circle, grid, is_arc, outlines, rectangle_loop, walls
from .kernel import Part, number, solid_of
from .space import GeomType, Location, Plane, Unsupported, Vector


def box(length, width, height):
    if min(length, width, height) <= 0:
        raise ValueError('a box needs sizes above 0')
    loop, levels = rectangle_loop(length, width), [[(0.0, -height / 2), (0.0, height / 2)]]
    loop.drawn = [(0, 0, 1)] * 4
    return Part(solid=walls([loop], levels, Location(), x=(1, 0, 0)))


def cylinder(radius, height):
    if height <= 0:
        raise ValueError('a cylinder needs sizes above 0')
    return extruded(circle(radius), height)


def cone(bottom, top, height):
    if min(bottom, top) < 0 or height <= 0 or bottom == top:
        raise ValueError('a cone needs sizes above 0, and two different radii')
    corners = [(0, 0), (bottom, 0), (top, height), (0, height)]
    return revolved([[Loop.polygon(list(dict.fromkeys(corners)))]], Location())


def sphere(radius):
    if radius <= 0:
        raise ValueError('a ball needs a radius above 0')
    count = 32 if radius <= 12 else 64
    angle = np.linspace(-pi / 2, pi / 2, count + 1)
    points = np.stack([radius * np.cos(angle), radius * np.sin(angle)], 1)
    points[0, 0] = points[-1, 0] = 0.0
    loop = Loop.join([(('arc', 0.0, 0.0, float(radius)), points), (LINE, points[[-1, 0]])])
    return revolved([[loop]], Location(), around=2 * count)


def extruded(sketch, amount, both=False, taper=0.0, way=None):
    """a sketch along its normal, or along `way`"""
    if way is None:
        sketch.normal()
    else:
        along = Vector(way).normalized().dot(sketch.place.z_axis.direction)
        if abs(along) < 1 - 1e-9:
            raise Unsupported('extruding at a slant')
        amount = amount if along > 0 else -amount
    if abs(amount) < 1e-9:
        raise ValueError('extruding by nothing')
    low, high = (-abs(amount), abs(amount)) if both else (min(0, amount), max(0, amount))
    if not taper:
        stretch = Location.of(((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, high - low)), (0.0, 0.0, high))
        return Part(solid=sketch.solid.transform((sketch.place * stretch).matrix()))
    if both or amount < 0:
        raise Unsupported('a taper downwards or both ways')
    parts = []
    for face in sketch.faces():
        loops, by = outlines(face, sketch.place), tan(radians(taper)) * amount
        if len(loops) > 1 or any(source is not LINE and not is_arc(source) for source, _, _ in loops[0].runs):
            raise Unsupported('a taper of anything but lines and arcs around one outline')
        check_moved(loops, [loops[0].inset(by)])
        parts.append(Part(solid=walls(loops, [[(0.0, 0.0), (by, amount)]], sketch.place)))
    return parts[0] + parts[1:]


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
            squares = grid(index)[:, ::-1]
            start = number(len(loop.runs), lambda i, loop=loop: turned_surface(loop, i, place))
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
                (-sin(end), cos(end), 0) if side else (0, -1, 0))))
            for side in (0, 1):
                corners = np.concatenate([ends[side] for ends in starts])
                triangles.append(corners[flat[:, ::-1] if side else flat])
                faces.append(np.full(len(flat), cap + side))
        triangles = np.concatenate(triangles)
        if size < 0:
            triangles = triangles[:, ::-1]
        points = place.points(np.concatenate(points))
        used = np.zeros(len(points), bool)
        used[triangles] = True
        triangles = (np.cumsum(used) - 1)[triangles]
        bodies.append(Part(solid=solid_of(points[used], triangles, np.concatenate(faces))))
    return bodies[0] if len(bodies) == 1 else bodies[0] + bodies[1:]


def turned_surface(loop, i, place):
    """the surface that a run of a loop makes when it goes around"""
    source, first, last = loop.runs[i]
    up = place.z_axis.direction
    a, b = loop.points[first], loop.points[last % len(loop.points)]
    if source is LINE:
        if abs(a[1] - b[1]) < 1e-9:
            return GeomType.PLANE, place.point((0, 0, a[1])), up if b[0] < a[0] else -up
        if abs(a[0] - b[0]) < 1e-9:
            return GeomType.CYLINDER, place.position, up, float(a[0])
        opens = (b[0] - a[0]) / (b[1] - a[1])
        return GeomType.CONE, place.point((0, 0, a[1] - a[0] / opens)), up, float(opens)
    if is_arc(source):
        _, away, height, radius = source
        if abs(away) < 1e-9:
            return GeomType.SPHERE, place.point((0, 0, height)), None, radius
        return GeomType.TORUS, place.point((0, 0, height)), up, radius, True, None, abs(away)
    return GeomType.OTHER, place.position, up, source, True, place.x_axis.direction


def revolve(sketch, axis, angle):
    z, normal = axis.direction, sketch.place.z_axis.direction
    if abs(normal.dot(z)) > 1e-9 or abs((axis.position - sketch.place.position).dot(normal)) > 1e-6:
        raise Unsupported('revolving around an axis that is not in the plane of the sketch')
    out = normal.cross(z)  # from the axis to where the shape is
    box = [out.dot(Vector(point) - axis.position) for face in sketch.faces() for point in face._points()]
    if abs(min(box)) > abs(max(box)):
        out = -out
    # x of this place is the distance from the axis and y goes along it
    groups = [outlines(face, Location.of(tuple(zip(out, z, out.cross(z))), tuple(axis.position))) for face in sketch.faces()]
    return revolved(groups, Plane(axis.position, out, z).location, angle)


class Solid(Part):
    @classmethod
    def make_cylinder(cls, radius, height, plane=Plane.XY):
        return cylinder(radius, height).moved(plane.location)

    @classmethod
    def make_cone(cls, base_radius, top_radius, height, plane=Plane.XY):
        return cone(base_radius, top_radius, height).moved(plane.location)
