"""join(solids, how): a boolean of manifold3d solids that is right where numbers that should be the same are not.

manifold is only clean where they are bit for bit. 1.8 + 2.2 is not quite 4, and in a turned part hardly anything is: a cut
then leaves a skin, parts that touch stay apart. this can only happen where two solids have a flat face in the same plane,
or all but. only such a boolean is done a second time, with what cuts a hair bigger, or with what is joined a hair bigger
and the result then that much smaller. it leaves slivers, so it only counts if it changes something."""
import numpy as np
from manifold3d import Manifold, OpType

NEAR = 1e-7
_WAY = np.array((0.5377, 0.6391, 0.5492))  # a direction no model is square to


def join(solids, how, flat=False):
    """`solids` as for Manifold.batch_boolean. `flat`: they are sketches, thin prisms along z, which only grow sideways"""
    plain = Manifold.batch_boolean(solids, how)
    if how == OpType.Intersect or len(solids) < 2:
        return plain
    met = _met(solids, how, flat)
    if not met:
        return plain
    if max(met.values()) == 1:  # all of it along the axes: a fine grid makes the numbers the same, which leaves no slivers
        snapped = [solid.warp_batch(lambda points: points.round(9)) if at in met else solid for at, solid in enumerate(solids)]
        if not _met(snapped, how, flat):
            return Manifold.batch_boolean(snapped, how).simplify(1e-7)
    if how == OpType.Subtract:
        fat = Manifold.batch_boolean(
            [solids[0], *(_grown(solid, 1e-8, flat) if at in met else solid for at, solid in enumerate(solids[1:], 1))], how)
        return plain if _same(plain, fat) else fat.simplify(1e-7)
    # first a cheap look: does it change anything if all but the largest are a hair bigger
    largest = max(met, key=lambda at: solids[at].num_tri())
    probe = [_grown(solid, 3e-8, flat) if at in met and at != largest else solid for at, solid in enumerate(solids)]
    if _same(plain, Manifold.batch_boolean(probe, how)):
        return plain
    # all of them, and the result then that much smaller: the larger hair, to reach the floor that a cut left
    fat = Manifold.batch_boolean([_grown(solid, 3e-8, flat) for solid in solids], how)
    return _grown(fat, -3e-8, flat).simplify(1e-7)


def _same(one, two):
    return abs(one.surface_area() - two.surface_area()) < 1e-3 and len(one.decompose()) == len(two.decompose())


def _met(solids, how, flat):
    """which solids have a flat face in a plane of another, where the two boxes meet and the numbers are not exact: for each
    of them 1 if that plane is square to an axis, and 2 if not"""
    boxes = np.array([solid.bounding_box() for solid in solids])
    low, high = boxes[:, :3] - NEAR, boxes[:, 3:] + NEAR
    near = (low[:, None] <= high[None]).all(2) & (low[None] <= high[:, None]).all(2)
    pairs = np.argwhere(np.triu(near, 1))
    met, seen = {}, {}
    for one, two in pairs.tolist():
        if met.get(one) == 2 and met.get(two) == 2:
            continue
        for at in (one, two):
            if at not in seen:
                seen[at] = _planes(solids[at], flat)
        found = _same_plane(seen[one], seen[two])
        if found:
            for at in one, two:
                met[at] = max(found, met.get(at, 0))
    return met


def _planes(solid, flat):
    """of each triangle the plane, as normal and distance from 0, turned so that two sides of a plane are the same, a number
    to search by, and the corners; all in the order of that number"""
    mesh = solid.to_mesh64()
    corners = mesh.vert_properties[:, :3][mesh.tri_verts.astype('i8')]
    one = corners[:, 1] - corners[:, 0]
    two = corners[:, 2] - corners[:, 0]
    across = one[:, [1, 2, 0]] * two[:, [2, 0, 1]] - one[:, [2, 0, 1]] * two[:, [1, 2, 0]]
    size = np.sqrt((across * across).sum(1))
    keep = size > 1e-9
    if flat:  # the two faces that all sketches have in common do not count
        keep &= np.abs(across[:, 2]) < 0.5 * size
    normal, corners = across[keep] / size[keep, None], corners[keep]
    turn = np.where(normal @ _WAY < 0, -1.0, 1.0)
    normal = normal * turn[:, None]
    far = (normal * corners[:, 0]).sum(1)
    key = (normal @ _WAY) * 7919 + far
    order = np.argsort(key)
    return key[order], normal[order], far[order], corners[order]


def _same_plane(one, two):
    if len(one[0]) > len(two[0]):
        one, two = two, one
    key, normal, far, corners = one
    others, normals, fars, more = two
    first, last = np.searchsorted(others, key - 1e-2), np.searchsorted(others, key + 1e-2)
    count = last - first
    found = 0
    for start in range(0, len(key), 4096):  # a block at a time: the first that is slanted is enough
        some = count[start:start + 4096]
        total = some.sum()
        if not total:
            continue
        a = np.repeat(np.arange(start, start + len(some)), some)
        b = np.arange(total) - np.repeat(some.cumsum() - some, some) + np.repeat(first[start:start + 4096], some)
        same = (np.abs(far[a] - fars[b]) < NEAR) & (np.abs(normal[a] - normals[b]).max(1) < NEAR)
        a, b = a[same], b[same]
        if not len(a):
            continue
        exact = (far[a] == fars[b]) & ((normal[a] == 0).sum(1) == 2)  # along an axis, numbers that are the same are exact
        a, b = a[~exact], b[~exact]
        a = a[((corners[a].min(1) <= more[b].max(1) + NEAR) & (more[b].min(1) <= corners[a].max(1) + NEAR)).all(1)]
        if len(a):
            if ((np.abs(normal[a]) < 1e-12).sum(1) != 2).any():
                return 2
            found = 1
    return found


def _grown(solid, by, flat):
    """`solid` with every face moved out by `by`, a sketch only sideways"""
    mesh = solid.to_mesh64()
    points, triangles = mesh.vert_properties[:, :3], mesh.tri_verts.astype('i8')
    a, b, c = points[triangles].transpose(1, 0, 2)
    across = np.cross(b - a, c - a)
    size = np.linalg.norm(across, axis=1)
    ways = np.where(size[:, None] > 1e-12, across / np.maximum(size, 1e-12)[:, None], 0.0)
    at, ways = triangles.ravel(), ways.repeat(3, 0)
    summed = lambda values: np.stack([np.bincount(at, column, len(points)) for column in values.T], 1)
    lean = summed((ways[:, :, None] * ways[:, None, :]).reshape(-1, 9)).reshape(-1, 3, 3) + 1e-9 * np.eye(3)
    move = np.linalg.solve(lean, summed(ways)[..., None])[..., 0]
    move /= np.maximum(np.linalg.norm(move, axis=1) / 10, 1)[:, None]
    if flat:
        move[:, 2] = 0
    return solid.warp_batch(lambda corners: corners + by * move)
