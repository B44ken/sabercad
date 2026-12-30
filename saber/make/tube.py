"""a smooth curve times a ball, as one mesh: rings along the curve and half a ball at each end"""
from math import pi

import numpy as np

from ..core.flat import sides
from ..core.matrix import frame
from ..core.solids import Manifold, Mesh64

SMOOTH = np.cos(np.radians(20))  # a curve that turns more than this at a point has a corner there


def tube(curve, ball):
    """ball is a matrix and a center: the ball of radius 1, times the matrix, moved to the center. all of this happens where the
    ball still has radius 1. None if the tube would touch itself or the curve has corners"""
    matrix, center = ball
    curve = (curve + center) @ np.linalg.inv(matrix)
    ways = np.diff(curve, axis=0)
    lengths = np.linalg.norm(ways, axis=1)
    ways /= lengths[:, None]
    closed = np.linalg.norm(curve[0] - curve[-1]) < 1e-9
    if closed:
        ways = np.concatenate([ways[-1:], ways, ways[:1]])
    if ((ways[1:] * ways[:-1]).sum(1) < SMOOTH).any() or comes_near_itself(curve, lengths, closed):
        return None
    along = ways[1:] + ways[:-1] if closed else np.concatenate([ways[:1], ways[1:] + ways[:-1], ways[-1:]])
    along /= np.linalg.norm(along, axis=1)[:, None]

    count = sides(np.linalg.norm(matrix, 2))
    x, y = carried(along, closed)
    angle = np.arange(count) * 2 * pi / count
    out = np.cos(angle)[:, None] * x[:, None] + np.sin(angle)[:, None] * y[:, None]
    rings = curve[:, None] + out
    steps = ways[1:-1] if closed else ways
    if ((rings[1:] - rings[:-1]) * steps[:, None]).sum(2).min() <= 0:  # the inside of a bend goes backwards
        return None
    if closed:
        points = rings[:-1].reshape(-1, 3)
        triangles = bands(len(rings) - 1, count, True)
    else:
        rise = np.arange(1, count // 4)[:, None, None] * 2 * pi / count
        cap = lambda end, way, out: end + np.sin(rise) * way + np.cos(rise) * out
        rings = np.concatenate([cap(curve[0], -along[0], out[0])[::-1], rings, cap(curve[-1], along[-1], out[-1])])
        points = np.concatenate([rings.reshape(-1, 3), [curve[0] - along[0], curve[-1] + along[-1]]])
        triangles = bands(len(rings), count, False)
    if np.linalg.det(matrix) < 0:
        triangles = triangles[:, ::-1]
    return Manifold(Mesh64(points @ matrix, triangles.astype('u8')))


def comes_near_itself(curve, lengths, closed):
    """whether two places, more than half a turn of the tightest bend apart along the curve, are closer than two radii"""
    pieces = np.ceil(lengths).astype(int)  # so that no step is longer than 1
    at = np.append(0, lengths.cumsum())
    places = np.interp(np.arange(pieces.sum() + 1), np.append(0, pieces.cumsum()), at)
    points = np.column_stack([np.interp(places, at, axis) for axis in curve.T])
    for start in range(0, len(points), 500):
        some = slice(start, start + 500)
        apart = abs(places[some, None] - places)
        if closed:
            apart = np.minimum(apart, at[-1] - apart)
        far = ((points[some, None] - points) ** 2).sum(2)
        if (far[apart > pi] < 2 ** 2 + 1).any():  # + 1 for the steps
            return True
    return False


def carried(along, closed):
    """two directions square to the curve at each of its points, that turn with it and not around it"""
    x, y, _ = frame(along[0])
    xs = [x]
    for before, after in zip(along, along[1:]):
        x = xs[-1] - (xs[-1] @ after) * (before + after) / (1 + before @ after)
        xs.append(x / np.linalg.norm(x))
    xs = np.array(xs)
    ys = np.cross(along, xs)
    if closed:  # it may come back turned: every ring takes its share of that
        turn = np.linspace(0, -np.arctan2(xs[-1] @ ys[0], xs[-1] @ xs[0]), len(xs))[:, None]
        xs, ys = xs * np.cos(turn) + ys * np.sin(turn), ys * np.cos(turn) - xs * np.sin(turn)
    return xs, ys


def bands(rings, count, closed):
    """the triangles between each ring and the next, and to the two points at the ends"""
    i = np.arange(rings * count).reshape(rings, count)
    if closed:
        i = np.concatenate([i, i[:1]])
    a, b = i[:-1], i[1:]
    a_next, b_next = np.roll(a, -1, 1), np.roll(b, -1, 1)
    out = [np.stack([a, a_next, b_next], 2), np.stack([a, b_next, b], 2)]
    if not closed:
        first, last = np.full(count, rings * count), np.full(count, rings * count + 1)
        out += [np.stack([first, np.roll(i[0], -1), i[0]], 1), np.stack([last, i[-1], np.roll(i[-1], -1)], 1)]
    return np.concatenate([triangles.reshape(-1, 3) for triangles in out])
