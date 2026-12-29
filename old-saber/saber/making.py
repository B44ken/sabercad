"""solids from scratch: boxes, balls, and sketches that are extruded or revolved"""
from math import cos, pi, radians, sin, tan

import numpy as np
from manifold3d import CrossSection, FillRule, triangulate

from .curves import steps
from .flat import LINE, Loop, Sketch, circle, drafted, face_from, grid, is_arc, layered, outlines, positive, rectangle_loop
from .kernel import Part, number, solid_of
from .lofts import lofted
from .space import GeomType, Location, Plane, Unsupported, Vector


def box(length, width, height):
    positive(height)
    loop = rectangle_loop(length, width)
    loop.drawn = [(0, 0, 1)] * 4
    return extruded(Sketch.of([loop], Location((0, 0, -height / 2))), height)


def cylinder(radius, height):
    positive(height)
    return extruded(circle(radius), height)


def cone(bottom_radius, top_radius, height):
    positive(height, max(bottom_radius, top_radius))
    if min(bottom_radius, top_radius) < 0 or bottom_radius == top_radius:
        raise ValueError('a cone needs two different radii')
    corners = [(0, 0), (bottom_radius, 0), (top_radius, height), (0, height)]
    return revolved([Loop.polygon(list(dict.fromkeys(corners)))], Location())


def sphere(radius):
    positive(radius)
    count = 32 if radius <= 12 else 64
    angle = np.linspace(-pi / 2, pi / 2, count + 1)
    points = np.stack([radius * np.cos(angle), radius * np.sin(angle)], 1)
    return revolved([Loop.join([(('arc', 0.0, 0.0, float(radius)), points), (LINE, points[[-1, 0]])])], Location(), around=2 * count)


def extruded(sketch, amount, both=False, way=None, taper=0):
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
    if taper:
        parts = [tapered(sketch, face, by, taper) for face in sketch.faces() for by in ((amount, -amount) if both else (amount,))]
        return parts[0] + parts[1:]
    low, high = (-abs(amount), abs(amount)) if both else (min(0, amount), max(0, amount))
    stretch = Location.of(((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, high - low)), (0.0, 0.0, high))
    return Part(solid=sketch.solid.transform((sketch.place * stretch).matrix()))


def tapered(sketch, face, amount, taper):
    """flat sides stay flat and round ones become cones. all of it gets smaller, so holes get wider"""
    place, by, up = sketch.place, -tan(radians(taper)) * abs(amount), sketch.place.z_axis.direction
    loops = outlines(face, place)
    ends = [drafted(loop, by) for loop in loops]
    area = sum(loop.area() for loop in ends)
    if abs(CrossSection([loop.points for loop in ends], FillRule.Positive).area() - area) > 1e-6 * max(1, area):
        raise Unsupported('a taper that runs into itself')
    # where a line meets an arc at an angle, the edge between them is a bit curved
    count = 1 if all(source is LINE for loop in loops for source, _, _ in loop.runs) else 8
    levels = [np.column_stack([np.concatenate([drafted(loop, by * i / count).points for loop in loops]), np.full(sum(len(loop.points) for loop in loops), amount * i / count)])
              for i in range(count + 1)]

    def side(i, loop, end):
        (source, first, last), (then, _, _) = loop.runs[i], end.runs[i]
        if source is LINE:
            a, b, c = (Vector(*at, z) for at, z in ((loop.points[first], 0), (loop.points[last % len(loop.points)], 0), (end.points[first], amount)))
            out = (b - a).cross(c - a).normalized()
            return GeomType.PLANE, place.point(a), place.turn(out if amount > 0 else -out)
        opens = (then[3] - source[3]) / amount
        return GeomType.CONE, place.point((*source[1:3], -source[3] / opens)), up, opens
    cap = number(2, lambda i: (GeomType.PLANE, place.point((0, 0, amount * (i == (amount > 0)))), up if i else -up, None, True, place.x_axis.direction))
    sides = [number(len(loop.runs), lambda i, own=own: side(i, *own)) for loop, *own in ((loop, loop, end) for loop, end in zip(loops, ends))]
    return Part(solid=layered([place.points(level) for level in levels][::1 if amount > 0 else -1], [loop.sizes() for loop in loops], sides, cap))


def revolved(loops, place, angle=360.0, around=None):
    """loops of one face with x as the distance from the axis, which is z of `place`, and y as the height along it"""
    rings = np.concatenate([loop.points for loop in loops])
    if rings[:, 0].min() < -1e-6:
        raise Unsupported('revolving a shape across its axis')
    rings[np.abs(rings[:, 0]) < 1e-7, 0] = 0.0
    whole = angle == 360
    count = around or steps(rings[:, 0].max(), radians(angle))
    turn = np.linspace(0, radians(angle), count + 1)[:, None]
    rows = np.stack([np.cos(turn) * rings[:, 0], np.sin(turn) * rings[:, 0], np.broadcast_to(rings[:, 1], (count + 1, len(rings)))], 2)
    index = np.arange(rows[..., 0].size).reshape(count + 1, -1)
    index[:, rings[:, 0] == 0] = index[0, rings[:, 0] == 0]  # on the axis there is one point, not a ring
    if whole:
        index[-1] = index[0]
    triangles, faces, base = [], [], 0
    for loop in loops:
        for at, near in ((at, base + (at - base + step) % len(loop.points)) for at in range(base, base + len(loop.points)) for step in (-1, 1)):
            if whole and rings[at, 0] == 0 < rings[near, 0] and abs(rings[at, 1] - rings[near, 1]) < 1e-9:
                index[:, at] = index[0, near]  # a disc has no point in its middle, where another solid may have one too
        own = index[:, [*range(base, base + len(loop.points)), base]]
        start = number(len(loop.runs), lambda i, loop=loop: turned_surface(loop, i, place))
        run = np.repeat(np.arange(len(loop.runs)), [last - first for _, first, last in loop.runs])
        triangles.append(grid(own)[:, ::-1])
        faces.append(np.repeat(np.tile(start + run, count), 2))
        base += len(loop.points)
    if not whole:
        flat = np.asarray(triangulate([loop.points for loop in loops]), 'i8')
        cap = number(2, lambda i: (GeomType.PLANE, place.position, place.turn((-sin(turn[-1, 0]), cos(turn[-1, 0]), 0) if i else (0, -1, 0))))
        triangles += [index[0][flat], index[-1][flat[:, ::-1]]]
        faces += [np.full(len(flat), cap), np.full(len(flat), cap + 1)]
    triangles, faces = np.concatenate(triangles), np.concatenate(faces)
    a, b, c = triangles.T
    keep = (a != b) & (b != c) & (c != a)
    used, triangles = np.unique(triangles[keep], return_inverse=True)
    return Part(solid=solid_of(place.points(rows.reshape(-1, 3)[used]), triangles.reshape(-1, 3), faces[keep]))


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
    away = np.concatenate([face._points() for face in sketch.faces()]) @ np.array([*out]) - axis.position.dot(out)
    if abs(away.min()) > abs(away.max()):
        out = -out
    # x of the first place is the distance from the axis and y goes along it, in the second one z does
    flat, place = Location.of(tuple(zip(out, z, out.cross(z))), tuple(axis.position)), Plane(axis.position, out, z).location
    first, *others = [revolved(outlines(face, flat), place, angle) for face in sketch.faces()]
    return first + others


class Solid(Part):
    @classmethod
    def make_cylinder(cls, radius, height, plane=Plane.XY):
        return cylinder(radius, height).moved(plane.location)

    @classmethod
    def loft(cls, objs, ruled=False):
        return lofted([face_from([wire]) for wire in objs], ruled)

    make_loft = loft

    @classmethod
    def make_cone(cls, base_radius, top_radius, height, plane=Plane.XY):
        return cone(base_radius, top_radius, height).moved(plane.location)
