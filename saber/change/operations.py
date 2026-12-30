"""what the operators can't say"""
from math import ceil, cos, hypot, radians, sqrt

import numpy as np

from ..core.again import is_round, off, remember
from ..core.flat import Flat, on_grid, rings, rounded, sides
from ..core.join import join
from ..core.matrix import frame, is_number, number, spread
from ..core.shape import Shape, as_shape, bodies, mesh, need
from ..core.solids import ADD, CUT, CrossSection, JoinType, Manifold, Mesh64, triangulate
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
    """the corners turn, so there have to be enough of them. at the distance r from the axis a straight line that turns by a is
    off by up to r * a ** 2 / 8, and a line across, of length s, whose ends turn by a leaves a surface off by s * a / 4"""
    need(solid, 'twist', 3)
    angle = radians(number(angle, 'angle'))
    if not angle:
        return solid
    low, high = solid.min, solid.max
    far = max(hypot(x, y) for x in (low[0], high[0]) for y in (low[1], high[1]))
    turn = sqrt(8 * off() / far)  # from one layer to the next
    outline = column(solid.solid, low[2], high[2])
    if outline:
        return Shape(solids=[twisted(outline, low[2], high[2], angle, ceil(abs(angle) / turn), 4 * off() / turn)])
    per = angle / (high[2] - low[2])

    def turned(points):
        x, y, z = points.T
        a = per * (z - low[2])
        return np.column_stack([x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a), z])
    step = min(sqrt(4 * off() / abs(per)), turn / abs(per))
    return Shape(solids=[solid.solid.refine_to_length(step).warp_batch(turned).simplify(off() / 10)])


def column(solid, low, high):
    """the outline of a flat pushed straight up, or None"""
    corners = mesh(solid)[0]
    bottom, top = [np.unique(corners[abs(corners[:, 2] - z) < 1e-9][:, :2].round(9), axis=0) for z in (low, high)]
    if len(bottom) + len(top) == len(corners) and np.array_equal(bottom, top):
        outline = solid.slice((low + high) / 2)
        if abs(outline.area() * (high - low) - solid.volume()) < 1e-7 * solid.volume():
            return outline


def twisted(outline, low, high, angle, layers, longest):
    """one ring of corners above the other"""
    flat = []
    for ring in rings(outline):
        way = np.roll(ring, -1, 0) - ring
        parts = np.ceil(np.linalg.norm(way, axis=1) / longest).astype('i8')
        nth = np.arange(parts.sum()) - np.repeat(np.cumsum(parts) - parts, parts)
        flat.append(np.repeat(ring, parts, 0) + np.repeat(way, parts, 0) * (nth / np.repeat(parts, parts))[:, None])
    x, y = np.concatenate(flat).T
    share = np.linspace(0, 1, layers + 1)[:, None]
    turn = share * angle
    corners = np.stack([x * np.cos(turn) - y * np.sin(turn), x * np.sin(turn) + y * np.cos(turn),
                        np.broadcast_to(low + share * (high - low), (layers + 1, len(x)))], 2)
    here = np.arange(len(x))
    size = [len(ring) for ring in flat]
    last = np.cumsum(size)
    after = here + 1
    after[last - 1] = last - size
    a, b, c, d = here, after, after + len(x), here + len(x)
    first = corners[:2].reshape(-1, 3)
    long = np.linalg.norm(first[a] - first[c], axis=1) > np.linalg.norm(first[b] - first[d], axis=1)  # along the shorter one
    sides = np.concatenate([np.stack([a, b, np.where(long, d, c)], 1), np.stack([np.where(long, b, a), c, d], 1)])
    sides = (sides + len(x) * np.arange(layers)[:, None, None]).reshape(-1, 3)
    cap = triangulate(flat)
    return Manifold(Mesh64(corners.reshape(-1, 3), np.concatenate([sides, cap[:, ::-1], cap + len(x) * layers]).astype('u8')))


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
