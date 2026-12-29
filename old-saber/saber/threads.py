"""Helix, and sweeps along one with is_frenet: the frame of a helix only turns around the axis and climbs, so that the sweep
is the sketch moved like a screw, wherever it is and however it is turned"""
from math import ceil, pi, sqrt

import numpy as np
from manifold3d import CrossSection, FillRule, triangulate

from .curves import Edge, steps
from .flat import grid, outlines
from .kernel import Part, number, solid_of
from .space import GeomType, Location, Unsupported, Vector

TURN = 2 * pi


class Helix(Edge):
    """from `center` + radius along x, around `axis`, `pitch` up for every turn"""

    def __init__(self, pitch, height, radius, center=(0, 0, 0), direction=(0, 0, 1), cone_angle=0, lefthand=False):
        super().__init__(GeomType.OTHER, None)
        if cone_angle:
            raise Unsupported('a helix on a cone')
        if min(pitch, height, radius) <= 0:
            raise ValueError('a helix needs a pitch, height and radius above 0')
        axis = Vector(direction).normalized()
        # where it starts, as OCC has it for up and down. for another axis that is not copied here
        x = Vector(1 if axis.Z > 0 else -1, 0, 0) if abs(axis.Z) > 1 - 1e-12 else None
        self.pitch, self.height, self._radius, self.lefthand = float(pitch), float(height), float(radius), bool(lefthand)
        self.middle, self.axis, self.x = Vector(center), axis, x
        self.angle = TURN * self.height / self.pitch

    def moved(self, location):
        location = Location(location)
        out = Helix(self.pitch, self.height, self._radius, location.point(self.middle), location.turn(self.axis), 0, self.lefthand)
        out.x = self.x and location.turn(self.x)
        return out

    def screw(self, points, angles):
        """the rows of `points` after turning and climbing by each of `angles`: angles x points x 3"""
        axis, middle = np.array([*self.axis]), np.array([*self.middle])
        away = points - middle
        along = away @ axis
        out = away - along[:, None] * axis
        side = np.cross(axis, out) * (-1 if self.lefthand else 1)
        angles = angles[:, None, None]
        climb = (along[None, :, None] + angles * self.pitch / TURN) * axis
        return middle + np.cos(angles) * out + np.sin(angles) * side + climb

    def at(self, t):
        if self.x is None:
            raise Unsupported('a place on a helix around this axis')
        t = np.asarray(t, float)
        start = np.array([[*(self.middle + self.x * self._radius)]])
        points = self.screw(start, t * self.angle)[:, 0]
        axis = np.array([*self.axis])
        away = points - np.array([*self.middle])
        out = away - (away @ axis)[:, None] * axis
        ways = np.cross(axis, out) * (-self.angle if self.lefthand else self.angle) + axis * self.height
        return points, ways

    def cuts(self):
        return np.linspace(0, 1, steps(self._radius, self.angle) + 1)

    def spot(self, where):
        return Vector(*self.at([where])[0][0])

    def position_at(self, where):
        return self.spot(where)

    def tangent_at(self, where=0.5):
        return Vector(*self.at([where])[1][0]).normalized()

    __matmul__ = position_at
    __mod__ = tangent_at

    length = property(lambda self: sqrt((self._radius * self.angle) ** 2 + self.height ** 2))


def _clear(helix, points):
    """the turns of the sweep must not run into each other"""
    axis, middle = np.array([*helix.axis]), np.array([*helix.middle])
    away = points - middle
    along = away @ axis
    out = away - along[:, None] * axis
    reach = np.linalg.norm(out, axis=1)
    if reach.min() < 1e-6:
        raise Unsupported('a sweep around a helix of a sketch that touches its axis')
    x = out[0] / reach[0]
    angle = np.arctan2(out @ np.cross(axis, x), out @ x)
    level = along - angle * helix.pitch / TURN * (-1 if helix.lefthand else 1)
    # as it lies in one half plane through the axis
    cut = CrossSection([np.column_stack([reach, level])], FillRule.NonZero)
    if helix.angle > TURN - 0.5 and (cut ^ cut.translate((0, helix.pitch - 1e-3))).area() > 1e-12:
        raise Unsupported('turns of a thread that run into each other')


def _drawn_at(path, middle, normal):
    """OCC takes the sketch to be drawn where its plane meets the helix nearest to it, and moves it back from there to the start"""
    if path.x is None:
        raise Unsupported('a sweep along a helix around this axis')
    angles = np.linspace(0, path.angle, 64 * ceil(path.angle / TURN) + 1)
    start = np.array([[*(path.middle + path.x * path._radius)]])

    def side(angle):
        return path.screw(start, angle)[:, 0] @ np.array([*normal]) - middle @ np.array([*normal])
    values = side(angles)
    values[np.abs(values) < 1e-9] = 0.0
    low = np.flatnonzero((values[:-1] * values[1:] < 0) | (values[:-1] == 0))
    found = [*(angles[low] - values[low] * (angles[low + 1] - angles[low]) / (values[low + 1] - values[low])),
             *([path.angle] if values[-1] == 0 else [])]
    if not found:
        raise Unsupported('a sketch whose plane does not meet the helix')
    away = np.linalg.norm(path.screw(start, np.array(found))[:, 0] - middle, axis=1)
    best = away.argmin()
    if np.sum(away < away[best] + 1e-3) > 1:
        raise Unsupported('a sketch that is as near to two places of the helix')
    return found[best]


def swept(sketch, path):
    """each face of a sketch along a helix"""
    out = []
    for face in sketch.faces():
        loops = outlines(face, sketch.place)
        rings = [sketch.place.points(np.column_stack([loop.points, np.zeros(len(loop.points))])) for loop in loops]
        _clear(path, rings[0])
        normal = sketch.place.z_axis.direction
        drawn = _drawn_at(path, np.array([*face.center()]), normal)
        count = steps(max(path._radius, max(np.linalg.norm(np.cross(ring - np.array([*path.middle]), [*path.axis]), axis=1).max()
                                            for ring in rings)), TURN)
        # at the same angles as a cylinder around the same axis has its corners
        angles = np.append(np.arange(0, path.angle - 1e-6, TURN / count), path.angle)
        runs = [len(loop.runs) for loop in loops]
        first = number(sum(runs), lambda i: (GeomType.OTHER,))
        points, triangles, faces, base, ends = [], [], [], 0, []
        for loop, ring, before in zip(loops, rings, np.cumsum([0, *runs])):
            rows = path.screw(ring, angles - drawn)
            index = np.arange(base, base + rows.size // 3).reshape(len(angles), -1)
            points.append(rows.reshape(-1, 3))
            triangles.append(grid(np.concatenate([index, index[:, :1]], 1)))
            run = np.repeat(np.arange(len(loop.runs)), [last - start for _, start, last in loop.runs])
            faces.append(np.repeat(np.tile(first + before + run, len(angles) - 1), 2))
            ends.append(index[[0, -1]])
            base += index.size
        flat = np.asarray(triangulate([loop.points for loop in loops]), 'i8')
        ends_at = np.array([0.0, path.angle]) - drawn
        turned = path.screw(np.array([[*(path.middle + normal)], [*path.middle]]), ends_at)
        start = path.screw(rings[0][:1], ends_at)[:, 0]
        cap = number(2, lambda i: (GeomType.PLANE, start[i], turned[i, 0] - turned[i, 1]))
        for side in (0, 1):
            corners = np.concatenate([end[side] for end in ends])
            triangles.append(corners[flat if side else flat[:, ::-1]])
            faces.append(np.full(len(flat), cap + side))
        points, triangles = np.concatenate(points), np.concatenate(triangles)
        a, b, c = (points[triangles[:, i]] - points[0] for i in range(3))
        if np.einsum('ij,ij->i', a, np.cross(b, c)).sum() < 0:
            triangles = triangles[:, ::-1]
        out.append(Part(solid=solid_of(points, triangles, np.concatenate(faces))))
    return out
