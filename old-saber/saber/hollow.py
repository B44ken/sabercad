"""a solid with its faces moved in, or hollowed out with some of its faces open"""
import numpy as np
from manifold3d import Manifold, OpType

from .kernel import Part, _groups, joined, number, solid_of
from .space import GeomType, Kind, Unsupported, Vector


def hollowed(body, wall, openings, kind):
    """every face that is not open gets a slab as thick as the wall, made from its own triangles. they are the walls, and what
    they leave free is the cavity"""
    faces, face, points, triangles = body._known()
    if any(own.kind == GeomType.OTHER for own in faces):
        raise Unsupported('moving free faces in')
    opened = np.array([any((own._center - other._center).length < 1e-6 and own.kind == other.kind for other in openings) for own in faces])
    if opened.sum() != len(openings):
        raise ValueError('offset: an opening is not a face of this solid')
    if not all(own.is_planar for own, is_open in zip(faces, opened) if is_open):
        raise Unsupported('an opening that is not flat')
    opened, past = opened[face], 0.1 * wall  # a slab goes a bit past the skin and the openings, so that nothing just touches
    # for each side of a triangle: its corners, the side of the triangle next to it, and the ways out at both ends
    a, b = triangles.reshape(-1), triangles[:, [1, 2, 0]].reshape(-1)
    other = np.empty_like(a)
    other[np.argsort(a * len(points) + b)] = np.argsort(b * len(points) + a)
    corners, which = np.unique(face[:, None] * len(points) + triangles, return_inverse=True)
    out = np.array([[*faces[key // len(points)].out_at(Vector(*points[key % len(points)]))] for key in corners.tolist()])[which.reshape(-1)]
    here, following = np.arange(len(a)) // 3, np.arange(len(a)).reshape(-1, 3)[:, [1, 2, 0]].reshape(-1)
    there, start, end = here[other], out, out[following]
    start_there, end_there = end[other], start[other]
    # up to the middle of what is rounder than the wall is thick, the slabs next to it do the rest
    deep = np.array([min(wall, own.surface.radius) if own.kind in (GeomType.CYLINDER, GeomType.SPHERE, GeomType.TORUS) and
                     own.out_at(Vector(*points[triangles[np.argmax(face == i), 0]])) == own._from_middle(Vector(*points[triangles[np.argmax(face == i), 0]]))
                     else wall for i, own in enumerate(faces)])[face]
    closed = ~opened[here]
    sharp = ((start * start_there).sum(1) < 1 - 1e-6) | ((end * end_there).sum(1) < 1 - 1e-6)
    one = ~sharp & closed & closed[other] & (deep[here] == deep[there])  # goes on smoothly in the same slab
    group = _groups(len(triangles), here[one], there[one])
    folded = np.isin(group, group[here[sharp & closed & (group[here] == group[there])]])  # it would run into itself, so by face
    one &= ~folded[here] | (face[here] == face[there])
    corner = _groups(len(a), np.concatenate([np.flatnonzero(one), following[one]]), np.concatenate([following[other[one]], other[one]]))
    group = _groups(len(triangles), here[one], there[one])
    inner = number(len(faces), lambda i: _moved(faces[i], min(wall, deep[np.argmax(face == i)])))
    pieces = []
    for own in np.unique(group[~opened]).tolist():
        sides = np.flatnonzero((group == own)[here])
        used, first, index = np.unique(corner[sides], return_index=True, return_inverse=True)
        first, index = sides[first], index.reshape(-1, 3)
        skin, way = points[a[first]], out[first]
        low, high, labels = skin - way * deep[here[first]][:, None], skin + way * past, inner + face[here[sides[::3]]]
        # on past the opening in the direction of the wall. and past every other end too, a bit under the slab next to it, so
        # that there is no gap
        number_of = dict(zip(corner[first].tolist(), range(len(first))))
        beyond, strips, strip_labels, ends = {}, [], [], sides[~one[sides]].tolist()
        for side in ends:
            on = np.cross(points[b[side]] - points[a[side]], out[side])
            for at in (side, following[side]):
                key = number_of[int(corner[at])], int(face[there[side]])
                beyond[key] = beyond.get(key, 0) + on / np.linalg.norm(on)
        met = {}
        for (base, next_to), on in beyond.items():
            met.setdefault(base, []).append(next_to)
        shared = {base for base, two in met.items() if len(two) == 2 and _turns_in(base, two, ends, beyond, number_of, corner, following, face[there], way)}
        for base in shared:
            for next_to in met[base]:
                beyond[base, next_to] = sum(beyond[base, own] / np.linalg.norm(beyond[base, own]) for own in met[base])
        spots = {}
        for side in ends:
            quad = []
            for at in (side, following[side]):
                base, next_to = number_of[int(corner[at])], int(face[there[side]])
                key = base, -1 if base in shared else next_to
                if key not in spots:
                    if opened[there[side]]:
                        up = start_there[side]
                        lean = way[base] @ up
                        if abs(lean) > 0.999:
                            raise Unsupported('a wall that is almost as flat as the opening it ends at')
                        along = sunk = (up - way[base] * lean) / (1 - lean ** 2) * max(past, past + wall * lean)
                    else:
                        along = beyond[base, next_to] * past / np.linalg.norm(beyond[base, next_to])
                        sunk = along + way[base] * 0.2 * past
                    spots[key] = len(low)
                    low, high = np.vstack([low, low[base] + sunk]), np.vstack([high, high[base] + along])
                quad.append((base, spots[key]))
            (p, p_on), (q, q_on) = quad
            strips += [[q, p, p_on], [q, p_on, q_on]]
            strip_labels += [inner + face[here[side]]] * 2
        if strips:
            index, labels = np.concatenate([index, strips]), np.concatenate([labels, strip_labels])
        pieces.append(_slab(high, low, index, labels))
    inside = np.flatnonzero(sharp & closed & closed[other] & (a < b) & ((np.cross(start, start_there) * (points[b] - points[a])).sum(1) < -1e-9))
    if len(inside):
        if kind != Kind.ARC:
            raise Unsupported('moving faces in at an inside corner, with sharp corners')
        pieces += _around(faces, face, points, a, b, here, there, (start, end, start_there, end_there), inside, opened, wall, past)
    walls, whole = joined(pieces, OpType.Add), body.in_place()
    made = joined([whole, walls], OpType.Intersect if openings else OpType.Subtract)
    parts = [part for part in made.decompose() if part.volume() > 1e-6 * whole.volume()]
    if not parts or openings and whole.volume() - made.volume() < 1e-6 * whole.volume():
        raise ValueError('offset: the walls are so thick that nothing is left inside')
    return Part(solid=Manifold.compose(parts) if len(parts) > 1 else parts[0])


def _turns_in(base, two, ends, beyond, number_of, corner, following, next_to, way):
    before = next((int(next_to[side]) for side in ends if number_of[int(corner[following[side]])] == base), None)
    after = next((int(next_to[side]) for side in ends if number_of[int(corner[side])] == base), None)
    return before != after and np.cross(beyond[base, before], beyond[base, after]) @ way[base] < -1e-9


def _slab(high, low, index, labels):
    """between two sheets with the same triangles"""
    count = len(high)
    p, q = index.reshape(-1), index[:, [1, 2, 0]].reshape(-1)
    edge = ~np.isin(p * count + q, q * count + p)
    p, q, side = p[edge], q[edge], np.repeat(labels, 3)[edge]
    return solid_of(np.concatenate([high, low]), np.concatenate([index, index[:, ::-1] + count, np.stack([q, p, p + count], 1), np.stack([q, p + count, q + count], 1)]),
                    np.concatenate([labels, labels, side, side]))


def _around(faces, face, points, a, b, here, there, ways, inside, opened, wall, past):
    """around the inside corners of the solid, where the cavity stays as far away as the wall is thick"""
    start, end, start_there, end_there = ways
    near_opening = np.zeros(len(points), bool)
    near_opening[a[opened[here]]] = True
    edges, pieces = {}, []
    for i in inside.tolist():
        edges.setdefault(tuple(sorted((int(face[here[i]]), int(face[there[i]])))), []).append(i)
    for pair, sides in edges.items():
        line = next(edge for edge in faces[pair[0]].edges() if edge in faces[pair[1]].edges())
        if line.is_line:
            ends = line.ends()
            label = GeomType.CYLINDER, ends[0], (ends[1] - ends[0]).normalized(), wall
        elif line.is_arc:
            middle, x, y = line.data[:3]
            label = GeomType.TORUS, middle, x.cross(y).normalized(), wall, True, None, x.length
        else:
            label = (GeomType.OTHER,)
        own, spots, sections, quads = number(1, lambda _, label=label: label), {}, [], []
        turned = {i: face[here[i]] != pair[0] for i in sides}
        times = np.bincount(np.concatenate([a[sides], b[sides]]), minlength=len(points))
        for i in sides:
            run = []
            for at, one, two, on in ((a[i], start[i], start_there[i], -1), (b[i], end[i], end_there[i], 1)):
                if int(at) not in spots:
                    spots[int(at)] = len(sections)
                    if turned[i]:
                        one, two = two, one
                    angle = np.arccos(np.clip(one @ two, -1, 1))
                    aside = (two - one * np.cos(angle)) / np.sin(angle)
                    turns = np.concatenate([[-0.1], np.linspace(0, angle, max(2, int(np.ceil(angle / (np.pi / 32))) + 1)), [angle + 0.1]])
                    along = (points[b[i]] - points[a[i]]) / np.linalg.norm(points[b[i]] - points[a[i]])
                    middle = points[at] + along * on * (past if times[at] == 1 and near_opening[at] else 0)
                    sections.append(np.vstack([middle, middle - wall * (np.cos(turns)[:, None] * one + np.sin(turns)[:, None] * aside)]))
                run.append(spots[int(at)])
            quads.append(run[::-1] if turned[i] else run)
        size = max(map(len, sections))
        if min(map(len, sections)) != size:
            raise Unsupported('moving faces in at an inside corner that changes its angle')
        around, made = [(k, (k + 1) % size) for k in range(size)], []
        for p, q in quads:
            made += [t for k, l in around for t in ((p * size + k, q * size + k, q * size + l), (p * size + k, q * size + l, p * size + l))]
        froms, tos = {p for p, _ in quads}, {q for _, q in quads}
        made += [(p * size, p * size + k, p * size + k + 1) for p in froms - tos for k in range(1, size - 1)]
        made += [(q * size, q * size + k + 1, q * size + k) for q in tos - froms for k in range(1, size - 1)]
        made, corners = np.array(made), np.concatenate(sections)
        solid = solid_of(corners, made, np.full(len(made), own))
        pieces.append(solid if solid.volume() > 0 else solid_of(corners, made[:, ::-1], np.full(len(made), own)))
    met = {}
    for pair, sides in edges.items():
        times = np.bincount(np.concatenate([a[sides], b[sides]]))
        for at in np.flatnonzero(times == 1).tolist():
            met[at] = met.get(at, 0) + 1
    for at in (at for at, times in met.items() if times > 1):
        mesh = Manifold.sphere(wall, 64).translate(points[at]).to_mesh64()
        pieces.append(solid_of(np.array(mesh.vert_properties[:, :3]), np.array(mesh.tri_verts), np.full(len(mesh.tri_verts), number(1, lambda _, at=at: (GeomType.SPHERE, Vector(*points[at]), None, wall)))))
    return pieces


def _moved(face, wall):
    """the surface of a face that was moved in"""
    own, at = face.surface, face._points()[0]
    way = [*face.out_at(Vector(*at))]
    point = Vector(*(at - np.array(way) * wall))
    if own.kind == GeomType.PLANE:
        return own.kind, point, own.way
    away = point - own.point
    if own.kind == GeomType.SPHERE:
        return own.kind, own.point, None, away.length
    up = away.dot(own.way)
    side = away - own.way * up
    if own.kind == GeomType.CYLINDER:
        return own.kind, own.point, own.way, side.length
    if own.kind == GeomType.CONE:
        return own.kind, own.point + own.way * (up - side.length / own.radius), own.way, own.radius
    return own.kind, own.point, own.way, (away - side.normalized() * own.wide).length, True, None, own.wide
