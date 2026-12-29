"""solids between sections. a section is a ring of pieces, each a line, an arc or the points of a free curve, in space"""
from itertools import permutations
from math import comb, pi

import numpy as np

from .curves import steps
from .flat import LINE, is_arc, layered, outlines
from .kernel import Part, number
from .space import GeomType, Unsupported, Vector


def _pieces(loop, place):
    """as (kind, data): a line has its ends, an arc its middle, two radii and two angles, a curve its points"""
    out = []
    for source, first, last in loop.runs:
        points = loop.points[np.arange(first, last + 1) % len(loop.points)]
        if is_arc(source):
            away = points - source[1:3]
            angle = np.unwrap(np.arctan2(away[:, 1], away[:, 0]))
            middle, x, y = place.points(np.array([[*source[1:3], 0], [source[1] + source[3], source[2], 0], [source[1], source[2] + source[3], 0]]))
            if len(loop.runs) == 1:  # a circle, which starts where it was drawn from
                way = loop.drawn[0]
                angle = np.array([0, 2 * pi]) + (np.nan if way is None else np.arctan2(way[1], way[0]))
            out.append(('arc', (middle, x - middle, y - middle, angle[0], angle[-1])))
        else:
            space = place.points(np.column_stack([points, np.zeros(len(points))]))
            out.append(('line', space[[0, -1]]) if source is LINE else ('curve', space))
    return out


def _at(piece, t):
    kind, data = piece
    t = np.asarray(t, float)[..., None]
    if kind == 'line':
        return data[0] + (data[1] - data[0]) * t
    if kind == 'arc':
        middle, x, y, start, end = data
        angle = start + (end - start) * t
        return middle + x * np.cos(angle) + y * np.sin(angle)
    raise Unsupported('a loft from a free curve to something else')


def _cut(piece, t):
    kind, data = piece
    if kind == 'line':
        point = _at(piece, t)
        return ('line', np.array([data[0], point])), ('line', np.array([point, data[1]]))
    *frame, start, end = data
    angle = start + (end - start) * t
    return ('arc', (*frame, start, angle)), ('arc', (*frame, angle, end))


def _middle(pieces):
    """the center of what is inside, which has to be that of the outline too: which of them counts is not certain"""
    ring = np.concatenate([_at(piece, np.linspace(0, 1, 65)[:-1]) for piece in pieces])
    ahead = np.roll(ring, -1, 0)
    size = np.linalg.norm(ahead - ring, axis=1)
    line = ((ring + ahead) / 2 * size[:, None]).sum(0) / size.sum()
    across = np.cross(ring - line, ahead - line)
    share = across @ across.sum(0)
    if np.linalg.norm(((ring + ahead + line) / 3 * share[:, None]).sum(0) / share.sum() - line) > 1e-3 * size.sum():
        raise Unsupported('a loft between different numbers of corners, not around one middle')
    return line


def _same_corners(sections, normal):
    """each section gets a corner wherever another one has one, seen from its middle"""
    x = np.cross(normal, np.eye(3)[np.abs(normal).argmin()])
    x, y = x / np.linalg.norm(x), np.cross(normal, x) / np.linalg.norm(x)
    middles = [_middle(pieces) for pieces in sections]
    if any(kind == 'arc' and np.isnan(data[3]) for pieces in sections for kind, data in pieces):
        raise Unsupported('where a circle starts')
    angle = lambda points, middle: np.arctan2((points - middle) @ y, (points - middle) @ x)
    wanted = []
    for pieces, middle in zip(sections, middles):
        if any(kind == 'arc' and abs(abs(data[4] - data[3]) - pi) < 1e-6 for kind, data in pieces):
            raise Unsupported('a loft from a slot to something else')  # its sides have a corner halfway, which is not known here
        for piece in pieces:
            at = float(angle(_at(piece, 0.0), middle))
            near = min((abs((at - other + pi) % (2 * pi) - pi) for other in wanted), default=pi)
            if 1e-4 < near < 0.1:
                raise Unsupported('a loft between corners that are almost in the same direction')
            if near > 1e-4:
                wanted.append(at)
    out = []
    for pieces, middle in zip(sections, middles):
        done = []
        for piece in pieces:
            around = np.unwrap(angle(_at(piece, np.linspace(0, 1, 129)), middle))
            if (np.diff(around) <= 0).any():
                raise Unsupported('a loft of a shape that goes back and forth around its middle')
            inside = sorted(at for at in ((want - around[0]) % (2 * pi) for want in wanted) if 1e-4 < at < around[-1] - around[0] - 1e-4)
            before = 0.0
            for at in inside:
                low, high = 0.0, 1.0
                for _ in range(50):
                    t = (low + high) / 2
                    there = (float(angle(_at(piece, t), middle)) - around[0] - before) % (2 * pi)
                    low, high = (t, high) if there < at - before else (low, t)
                one, piece = _cut(piece, low)
                done.append(one)
                around, before = around, at
                around = np.array([around[0], around[-1]])
            done.append(piece)
        first = min(range(len(done)), key=lambda i: (float(angle(_at(done[i], 0.0), middle)) - wanted[0] + 1e-3) % (2 * pi))
        out.append(done[first:] + done[:first])
    return out


def _turned(section, to):
    """the same ring, starting where its corners are nearest to those of the one before"""
    if len(section) == 1:
        return section
    a, b = (np.array([data[0] if kind == 'curve' else _at((kind, data), 0.0) for kind, data in own]) for own in (to, section))
    a, b = a - a.mean(0), b - b.mean(0)
    far = [np.linalg.norm(np.roll(b, -i, 0) - a, axis=1).sum() for i in range(len(b))]
    best, second = np.argsort(far)[:2]
    if far[second] - far[best] < 1e-3 * far[second]:
        raise Unsupported('a loft that could turn either way')
    return section[best:] + section[:best]


def _rows(sections):
    """the points of each section, as many for all, and how many each piece has"""
    rows, counts = [[] for _ in sections], []
    for pieces in zip(*sections):
        kinds = {kind for kind, _ in pieces}
        if 'curve' in kinds:
            if len(kinds) > 1 or len({len(data) for _, data in pieces}) > 1:
                raise Unsupported('a loft between free curves that are not alike')
            count = len(pieces[0][1]) - 1
        else:
            count = max((2 * steps(np.linalg.norm(data[1]), data[4] - data[3]) for kind, data in pieces if kind == 'arc'), default=1)
            ways = [(data[1] - data[0]) / np.linalg.norm(data[1] - data[0]) for kind, data in pieces if kind == 'line']
            if any(np.linalg.norm(np.cross(ways[0], way)) > 1e-9 for way in ways[1:]):
                count = max(count, 32)
        for row, (kind, data) in zip(rows, pieces):
            row.append(data[:-1] if kind == 'curve' else _at((kind, data), np.linspace(0, 1, count + 1)[:-1]))
        counts.append(count)
    return np.array([np.concatenate(row) for row in rows]), counts


def _poles(section, degree):
    """the control points of its pieces as polynomials, which OpenCASCADE measures the distance between sections with"""
    t = (1 - np.cos(np.linspace(0, pi, degree + 1))) / 2
    basis = np.stack([comb(degree, i) * t ** i * (1 - t) ** (degree - i) for i in range(degree + 1)], 1)
    return np.concatenate([piece[1] if piece[0] == 'curve' else np.linalg.solve(basis, _at(piece, t)) for piece in section])


def _surface(low, high):
    """of a piece between two sections: flat if it does not change, a cone between circles, else a free one like in build123d"""
    (kind, a), (then, b) = low, high
    if kind == then == 'line' and np.abs((a[1] - a[0]) - (b[1] - b[0])).max() < 1e-7:
        out = np.cross(a[1] - a[0], b[0] - a[0])
        return GeomType.PLANE, Vector(*a[0]), Vector(*out).normalized()
    if kind == then == 'arc' and np.abs(np.subtract(a[3:], b[3:])).max() < 1e-9:
        way = Vector(*np.cross(a[1], a[2])).normalized()
        up, r, s = Vector(*(b[0] - a[0])), np.linalg.norm(a[1]), np.linalg.norm(b[1])
        if up.cross(way).length < 1e-7 and np.linalg.norm(a[1] / r - b[1] / s) < 1e-7:
            opens = float((s - r) / up.dot(way))
            return (GeomType.CYLINDER, Vector(*a[0]), way, float(r)) if abs(s - r) < 1e-9 else (
                GeomType.CONE, Vector(*a[0]) - way * (r / opens), way, opens)
    return GeomType.OTHER, None, None, None


def _between(sections, normal, ruled):
    """a solid from the first section to the last, `ruled` or smooth"""
    if len({len(section) for section in sections}) > 1:
        sections = _same_corners(sections, normal)
    else:
        for i in range(1, len(sections)):
            sections[i] = _turned(sections[i], sections[i - 1])
    if len(sections[0]) == 1 and all(section[0][0] == 'arc' for section in sections):  # circles alone: from the same side
        sections = [[('arc', (*section[0][1][:3], 0.0, 2 * pi))] for section in sections]
    rows, counts = _rows(sections)
    ruled = ruled or len(sections) == 2
    kinds = [_surface(*pair) for one, two in zip(sections, sections[1:]) for pair in zip(one, two)] if ruled else [
        (GeomType.OTHER, None, None, None)] * len(counts)
    start, gaps = number(len(kinds), lambda i: kinds[i]), len(sections) - 1
    each = 1 if ruled and all(kind[0] != GeomType.OTHER for kind in kinds) else 32  # levels from one section to the next
    if ruled:
        t = np.linspace(0, gaps, gaps * each + 1)
        share = np.maximum(0, 1 - np.abs(t[:, None] - np.arange(gaps + 1)))
    else:
        flat = all(kind == 'line' for section in sections for kind, _ in section)
        poles = [_poles(section, 1 if flat else 14 if len(section) == 1 else 8) for section in sections]
        far = np.linalg.norm(np.diff(poles, axis=0), axis=(1, 2))
        at = np.concatenate([[0], np.cumsum(far)]) / far.sum()
        t = np.concatenate([np.linspace(a, b, each + 1)[:-1] for a, b in zip(at, at[1:])] + [[1.0]])
        share = np.stack([np.prod([(t - other) / (own - other) for other in at if other != own], 0) for own in at], 1)
    levels = np.tensordot(share, rows, 1)
    levels[::each] = rows
    first = start + (np.repeat(np.arange(gaps), each) * len(counts) if ruled else np.zeros(gaps * each, int))
    ways = [Vector(*np.cross(row, np.roll(row, -1, 0)).sum(0)).normalized() for row in (rows[0], rows[-1])]
    cap = number(2, lambda i: (GeomType.PLANE, Vector(*rows[-i][0]), ways[i] if i else -ways[i]))
    return Part(solid=layered(list(levels), [counts], [first], cap))


def lofted(sketches, ruled=False):
    if len(sketches) < 2:
        raise ValueError('More than one wire is required')
    if len(sketches) > 9 and not ruled:
        raise Unsupported('a smooth loft of more than nine sections')
    rings, normals = [], []
    for sketch in sketches:
        for face in sketch.faces():
            way = np.array([*sketch.place.z_axis.direction])
            loops = [_pieces(loop if i == 0 else loop.reversed(), sketch.place) for i, loop in enumerate(outlines(face, sketch.place))]
            rings.append(loops)
            normals.append(way)
    if any(way @ normals[0] < 0.5 for way in normals) or len({len(loops) for loops in rings}) > 1:
        raise Unsupported('a loft between faces that look different ways or have different holes')
    up = _at(rings[1][0][0], 0.0) - _at(rings[0][0][0], 0.0) if rings[0][0][0][0] != 'curve' else rings[1][0][0][1][0] - rings[0][0][0][1][0]
    if up @ normals[0] < 0:
        rings, normals = rings[::-1], normals[::-1]
    middle = lambda loop: np.mean([data[0] for _, data in loop], 0) if loop[0][0] != 'arc' else loop[0][1][0]
    for i in range(1, len(rings)):  # holes go to the nearest ones
        first, *holes = rings[i]
        rings[i] = [first, *min(permutations(holes), key=lambda order: sum(
            np.linalg.norm(middle(a) - middle(b)) for a, b in zip(order, rings[i - 1][1:])))]
    first, *holes = [_between(list(loops), normals[0], ruled) for loops in zip(*rings)]
    return first - holes if holes else first
