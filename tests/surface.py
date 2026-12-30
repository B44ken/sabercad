"""STL files compared as surfaces, not by their triangles"""
import numpy as np

OFF = 0.04  # mm. each surface may be 0.02 off the true shape


def records(file):
    return np.frombuffer(open(file, 'rb').read(), np.dtype([('n', '<f4', 3), ('c', '<f4', (3, 3)), ('u', '<u2')]), offset=84)


def names(corners):
    """each triangle as one value, the same whichever of its corners comes first"""
    c = corners.astype('<f4') + 0.0
    x, y, z = c.transpose(2, 0, 1)
    first = np.lexsort((z, y, x))[:, 0]  # the least corner
    c = np.take_along_axis(c, ((first[:, None] + (0, 1, 2)) % 3)[..., None], 1)
    return np.ascontiguousarray(c.reshape(-1, 9)).view('V36').ravel()


def same(one, two):
    """two files have exactly the same triangles, in any order: then there is nothing to measure"""
    a, b = (np.sort(names(records(file)['c'])) for file in (one, two))
    return len(a) == len(b) and bool((a == b).all())


def new(mesh, other):
    """which triangles of the mesh the other one doesn't have"""
    return ~np.isin(names(mesh[0][mesh[1]]), names(other[0][other[1]]))


def read(file):
    data = records(file)
    points, inverse = np.unique(data['c'].reshape(-1, 3) + 0.0, axis=0, return_inverse=True)
    triangles = inverse.reshape(-1, 3)
    a, b, c = triangles.T
    return points.astype(float), triangles[(a != b) & (b != c) & (c != a)]


def shape_of(points, triangles):
    """closed, bodies, tunnels, volume"""
    a, b = triangles.ravel(), triangles[:, [1, 2, 0]].ravel()
    count = len(points)
    closed = len(triangles) > 0 and np.array_equal(np.sort(a * count + b), np.sort(b * count + a))
    lowest = np.arange(count)
    while True:
        low = lowest.copy()
        np.minimum.at(low, a, lowest[b])
        np.minimum.at(low, b, lowest[a])
        low = low[low]
        if (low == lowest).all():
            break
        lowest = low
    used = np.unique(triangles)
    bodies = len(np.unique(lowest[used]))
    edges = len(np.unique(np.minimum(a, b) * count + np.maximum(a, b)))
    tunnels = bodies - (len(used) - edges + len(triangles)) // 2
    x, y, z = points[triangles].transpose(1, 0, 2)
    return closed, bodies, tunnels, float((x * np.cross(y, z)).sum() / 6)


def lips(points, triangles, thick=.01):
    """the edges where the surface turns back by more than 120 degrees and what lies between is thicker than this: from, to"""
    a, b = triangles.ravel(), triangles[:, [1, 2, 0]].ravel()
    order = np.argsort(a * len(points) + b)
    back = order[np.searchsorted(a * len(points) + b, b * len(points) + a, sorter=order) % len(a)] // 3
    x, y, z = points[triangles].transpose(1, 0, 2)
    across = np.cross(y - x, z - x)
    area = np.linalg.norm(across, axis=1)
    normal, one = across / np.maximum(area, 1e-30)[:, None], np.arange(len(a)) // 3
    long = np.maximum(np.linalg.norm(points[a] - points[b], axis=1), 1e-30)
    high = np.minimum(area[one], area[back]) / long * np.linalg.norm(np.cross(normal[one], normal[back]), axis=1)
    found = (a < b) & (high > thick) & (long > thick) & ((normal[one] * normal[back]).sum(1) < -.5)
    return points[a[found]], points[b[found]]


def open_when_glued(points, triangles):
    """how many edges don't lie between two triangles once corners that agree to 8 places of a mm are one, which is how
    trimesh reads a file: exactly, two faces 2e-9 apart are closed"""
    one = np.unique(points.round(8) + 0.0, axis=0, return_inverse=True)[1].reshape(-1)
    corners = one[triangles]  # also the triangles that are only a line now: trimesh keeps them
    edges = np.sort(np.stack([corners.ravel(), corners[:, [1, 2, 0]].ravel()], 1), 1)
    return int((np.unique(edges, axis=0, return_counts=True)[1] != 2).sum())


def spread(points, triangles, count=8000):
    """the corners, and points spread evenly over the triangles"""
    a, b, c = points[triangles].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    random = np.random.default_rng(1)
    at = np.searchsorted(area.cumsum(), (np.arange(count) + .5) / count * area.sum())
    u, v = random.random((2, count, 1))
    u, v = np.where(u + v > 1, 1 - u, u), np.where(u + v > 1, 1 - v, v)
    return np.concatenate([points[np.unique(triangles)], a[at] + u * (b - a)[at] + v * (c - a)[at]])


def distance(p, a, b, c):
    """from each point to its triangle"""
    dot = lambda u, v: np.einsum('...i,...i->...', u, v)
    normal = np.cross(b - a, c - a)
    area = np.sqrt(dot(normal, normal))
    normal /= np.maximum(area, 1e-30)[..., None]
    # a triangle that is only a line has no inside: without this every point near it would lie on it
    inside, edges = area > 1e-6 * np.maximum(dot(b - a, b - a), dot(c - a, c - a)), np.inf
    for start, end in (a, b), (b, c), (c, a):
        side, rest = end - start, p - start
        inside = inside & (dot(np.cross(side, rest), normal) >= 0)
        t = np.clip(dot(rest, side) / np.maximum(dot(side, side), 1e-30), 0, 1)
        away = rest - t[..., None] * side
        edges = np.minimum(edges, dot(away, away))
    return np.sqrt(np.where(inside, dot(p - a, normal) ** 2, edges))


def tree(corners):
    """the triangles sorted into halves of halves, and the box around each part, level by level"""
    middle = corners.mean(1)
    depth = max(0, int(np.ceil(np.log2(len(corners) / 6))))
    order = np.arange(len(corners))
    levels = []
    for level in range(depth + 1):
        starts = np.arange(2 ** level) * len(corners) // 2 ** level
        low = np.minimum.reduceat(corners[order].min(1), starts)
        high = np.maximum.reduceat(corners[order].max(1), starts)
        levels.append((low - OFF, high + OFF))
        if level < depth:  # halve every part across its longest side
            part = np.repeat(np.arange(len(starts)), np.diff(np.append(starts, len(corners))))
            axis = (high - low).argmax(1)[part]
            order = order[np.lexsort((middle[order, axis], part))]
    return corners[order], np.append(starts, len(corners)), levels


def farthest(points, mesh):
    """the largest distance from a point to the surface, and where"""
    corners, starts, levels = tree(mesh[0][mesh[1]])
    nearest = np.full(len(points), np.inf)  # right wherever it is OFF or less
    for first in range(0, len(points), 5000):
        point = np.arange(first, min(first + 5000, len(points)))
        part = np.zeros(len(point), int)
        for level, (low, high) in enumerate(levels):
            if level:
                point, part = np.repeat(point, 2), (2 * part[:, None] + (0, 1)).ravel()
            inside = ((points[point] >= low[part]) & (points[point] <= high[part])).all(1)
            point, part = point[inside], part[inside]
        counts = starts[part + 1] - starts[part]
        point = np.repeat(point, counts)
        triangle = np.repeat(starts[part] - counts.cumsum() + counts, counts) + np.arange(counts.sum())
        np.minimum.at(nearest, point, distance(points[point], *corners[triangle].transpose(1, 0, 2)))
    if (nearest <= OFF).all():
        return nearest.max(), points[nearest.argmax()]
    far = points[nearest > OFF]
    far = far[:: len(far) // 200 + 1]
    a, b, c = corners.transpose(1, 0, 2)
    exact = np.array([distance(p, a, b, c).min() for p in far])
    return exact.max(), far[exact.argmax()]


def compare(got, want, offs=None):
    """what differs, as messages. offs collects how far apart the surfaces are"""
    _, bodies, tunnels, volume = shape_of(*got)
    _, wanted_bodies, wanted_tunnels, wanted_volume = shape_of(*want)
    wrong = []
    if bodies != wanted_bodies:
        wrong.append(f'{bodies} bodies instead of {wanted_bodies}')
    if tunnels != wanted_tunnels:
        wrong.append(f'{tunnels} tunnels instead of {wanted_tunnels}')
    opened = open_when_glued(*got)
    if opened and not open_when_glued(*want):  # where the reference is open too, two sheets of the shape itself touch
        wrong.append(f'{opened} edges open when corners 1e-8 apart are glued')
    for one, two, what in (want, got, 'something is missing'), (got, want, 'something is there that should not be'):
        unlike = one[1][new(one, two)]  # the others lie on the other surface as they are
        if not len(unlike):
            continue
        off, place = farthest(spread(one[0], unlike), two)
        if offs is not None:
            offs.append(off)
        if off > OFF:
            wrong.append(f'{what}: {off:.3f} mm off at {place.round(2).tolist()}')
    if wrong:
        box = lambda mesh: np.ptp(mesh[0], axis=0).round(2).tolist()
        wrong.append(f'volume {volume:.1f} instead of {wanted_volume:.1f}, box {box(got)} instead of {box(want)}')
    return wrong
