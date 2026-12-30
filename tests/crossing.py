"""where a mesh goes through itself"""
import numpy as np


def crossings(points, triangles, least=1e-3, new=None):
    """the places where an edge of one triangle goes through another by more than least on either side.
    With new, only pairs of which one is new are looked at"""
    corners = points[triangles]
    cell = np.ptp(points, axis=0).max() / 1023 + 1e-9
    where = ((corners.mean(1) - points.min(0)) / cell).astype(int)
    order = np.argsort(sum(((where[:, axis] >> bit) & 1) << (3 * bit + axis) for axis in range(3) for bit in range(10)))
    new = np.ones(len(order), bool) if new is None else new[order]
    corners, triangles = corners[order], triangles[order]  # neighbors in space are neighbors in the list
    low, high = corners.min(1), corners.max(1)
    blocks = np.arange(0, len(corners), 16)
    block_low, block_high = np.minimum.reduceat(low, blocks), np.maximum.reduceat(high, blocks)
    found = []
    for i, start in enumerate(blocks):
        near = np.flatnonzero((block_low[i:] <= block_high[i]).all(1) & (block_high[i:] >= block_low[i]).all(1)) + i
        others = (blocks[near][:, None] + np.arange(16)).ravel()
        others = others[others < len(corners)]
        own = np.arange(start, min(start + 16, len(corners)))
        meet = (low[own][:, None] <= high[others]).all(2) & (high[own][:, None] >= low[others]).all(2)
        a, b = np.nonzero(meet)
        a, b = own[a], others[b]
        apart = (a < b) & (new[a] | new[b]) & ~(triangles[a][:, :, None] == triangles[b][:, None]).any((1, 2))
        a, b = a[apart], b[apart]
        for one, two in (a, b), (b, a):
            found.append(through(corners[one], corners[two], least))
    return np.concatenate(found)


def through(one, two, least):
    """the points where edges of one go through two"""
    a, b, c = two.transpose(1, 0, 2)
    out = np.cross(b - a, c - a)
    size = np.linalg.norm(out, axis=1)
    keep = size > 1e-9
    one, two, out = one[keep], two[keep], out[keep] / size[keep, None]
    far = ((one - two[:, :1]) * out[:, None]).sum(2)
    points = []
    for i in range(3):
        d, e = far[:, i], far[:, i - 1]
        cross = (np.minimum(d, e) < -least) & (np.maximum(d, e) > least)
        spot = one[cross, i] + (d / np.where(cross, d - e, 1))[cross, None] * (one[cross, i - 1] - one[cross, i])
        inside = np.ones(len(spot), bool)
        for k in range(3):
            side = two[cross, k] - two[cross, k - 1]
            inward = np.cross(out[cross], side)
            inward /= np.maximum(np.linalg.norm(inward, axis=1, keepdims=True), 1e-12)
            inside &= ((spot - two[cross, k]) * inward).sum(1) > least
        points.append(spot[inside])
    return np.concatenate(points)
