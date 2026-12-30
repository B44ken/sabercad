"""what the operators can't say"""
from math import cos, hypot, radians, sqrt

import numpy as np

from ..core.again import is_round, off, remember
from ..core.flat import Flat, on_grid, rounded, sides
from ..core.join import join
from ..core.matrix import frame, is_number, number, spread
from ..core.shape import Shape, as_shape, bodies, mesh, need
from ..core.solids import ADD, CUT, CrossSection, JoinType, Manifold
from .soften import soften as soften_solid


def hull(*shapes):
    return around(*spread(shapes))


@remember
def around(*shapes):
    if not shapes:
        raise TypeError('hull needs a shape')
    corners = np.concatenate([as_shape(shape).corners for shape in shapes])
    middle = corners.mean(0)
    size, axes = np.linalg.svd(corners - middle, full_matrices=False)[1:]
    if len(size) < 3 or size[1] < 1e-9 * max(1, size[0]):
        raise ValueError('hull: all of this lies on one line')
    if size[2] > 1e-9 * size[0]:
        return Shape(solids=[Manifold.hull_points(corners)])
    out = axes[2] * np.sign(axes[2][abs(axes[2]).argmax()])
    rows = frame(out)
    return Shape(flats=[Flat(CrossSection.hull_points((corners - middle) @ rows[:2].T), rows, middle)])


@is_round
def revolve(flat, angle=360):
    need(flat, 'revolve', 2)
    if number(angle, 'angle', 0) > 360:
        raise ValueError('angle goes up to 360')
    ground = Flat(None)
    if len(flat.flats) > 1 or not ground.same_plane(flat.flats[0]):
        raise ValueError('revolve takes a flat in the plane z = 0. Turn and move the result instead')
    outline = ground.view(flat.flats[0])
    left, _, right, _ = outline.bounds()
    if left < -1e-6:
        raise ValueError(f'the flat has to lie at x >= 0, and this one reaches x = {left:.4g}')
    return Shape(solids=[outline.revolve(sides(right), angle).warp_batch(on_grid)])


@is_round
def twist(solid, angle):
    """the corners turn, so there have to be enough of them: twisting a straight line of length s, by k per mm, leaves the
    straight line that is drawn by up to s * s * k / 4, and at the distance r from the axis by r * (s * k) ** 2 / 8"""
    need(solid, 'twist', 3)
    angle = radians(number(angle, 'angle'))
    low, high = solid.min, solid.max
    if not angle:
        return solid
    turn = angle / (high[2] - low[2])
    far = max(hypot(x, y) for x in (low[0], high[0]) for y in (low[1], high[1]))
    step = min(sqrt(4 * off() / abs(turn)), sqrt(8 * off() / far) / abs(turn))

    def turned(points):
        x, y, z = points.T
        a = turn * (z - low[2])
        return np.column_stack([x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a), z])
    return Shape(solids=[solid.solid.refine_to_length(step).warp_batch(turned).simplify(off() / 10)])


@is_round
def shrink(shape, by):
    need(shape, 'shrink', 2, 3)
    number(by, 'by', 0)
    if shape.dimension == 2:
        out = Shape(flats=[flat.with_outline(flat.outline.offset(-by, JoinType.Round, 2, sides(by))) for flat in shape.flats])
        left = any(flat.outline.area() > 1e-9 for flat in out.flats)
    else:
        left = bodies(join([shape.solid, join(close_to_surface(shape.solid, by), ADD)], CUT))
        out = Shape(solids=left)
    if not left:
        raise ValueError(f'nothing is left: the shape is nowhere thicker than {2 * by:g}')
    return out


def close_to_surface(solid, by):
    """solids that hold everything closer than by to the outside"""
    corners, triangles = mesh(solid)
    a, b, c = corners[triangles].transpose(1, 0, 2)
    out = np.cross(b - a, c - a)
    size = np.linalg.norm(out, axis=1)
    keep = size > 1e-12
    triangles, out = triangles[keep], out[keep] / size[keep, None]
    gone = [Manifold.hull_points(np.concatenate([corners[t], corners[t] - by * n, corners[t] + 1e-3 * n]))
            for t, n in zip(triangles, out)]
    # behind an inward edge the slabs of its two faces leave a gap
    ball = mesh(Manifold.sphere(by, sides(by)))[0]
    face = {(int(a), int(b)): i for i, t in enumerate(triangles) for a, b in zip(t, np.roll(t, -1))}
    for (a, b), i in face.items():
        j = face.get((b, a))
        edge = corners[[a, b]]
        way = edge[1] - edge[0]
        if j is None or a > b or np.cross(out[i], out[j]) @ way > -1e-6 * np.linalg.norm(way):
            continue
        if out[i] @ out[j] > cos(radians(20)):
            gone.append(Manifold.hull_points(np.concatenate([edge, edge - by * out[i], edge - by * out[j]])))
        else:
            gone.append(Manifold.hull_points((edge[:, None] + ball[None]).reshape(-1, 3)))
    return gone


@is_round
def soften(shape, by=1):
    if is_number(shape) and shape == 0:
        return Shape()
    need(shape, 'soften', 2, 3)
    number(by, 'by', 0)
    if shape.dimension == 3:
        return Shape(solids=[soften_solid(body, by) for body in bodies(shape.solid)])
    return Shape(flats=[flat.with_outline(sum((rounded(part, by) for part in flat.outline.decompose()), CrossSection()))
                        for flat in shape.flats])
