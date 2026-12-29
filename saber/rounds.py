"""fillets and chamfers: cutters for whole outlines of flat faces with straight walls, and for single straight edges. sketches
have these too, their corners are the edges that go down"""
from math import atan2, ceil, cos, pi, sin, tan

import numpy as np
from manifold3d import Manifold, OpType

from .curves import steps
from .flat import LINE, Loop, check_moved, ring_loop, walls
from .kernel import Part, Seam
from .space import GeomType, Plane, Unsupported

BEYOND = 0.01  # how far cutters reach out of the material


def edges_changed(body, edges, how, size):
    """the manifold of `body` with a fillet or chamfer along its edges"""
    # like OCC, which skips seams, and edges where there is nothing to round
    edges = list({id(edge): edge for edge in edges if not isinstance(edge, Seam) and not _smooth(edge)}.values())
    if not edges:
        raise ValueError('no edges to fillet or chamfer')
    if size <= 0:
        raise ValueError('a fillet or chamfer needs a size above 0')
    left = {id(own): own for own in (edge if edge.owner is body else _found(body, edge) for edge in edges)}
    rims = []  # (face, its rings, those that are chosen)
    faces = {id(face): face for edge in left.values() for face in edge.on if face.is_planar}
    for face in sorted(faces.values(), key=lambda face: -len(face._edges)):
        if not any(id(edge) in left for edge in face._edges):
            continue
        chosen = [ring for ring in face._loops() if any(id(edge) in left for edge, _ in ring) and _whole(face, ring, left)
                  and all(_wall(face, edge, size) for edge, _ in ring)]
        if chosen:
            rims.append((face, chosen))
            for ring in chosen:
                for edge, _ in ring:
                    left.pop(id(edge), None)
    corners = [corner._key() for edge in left.values() for corner in edge.ends()]
    on_rims = {end._key() for _, chosen in rims for ring in chosen for edge, _ in ring for end in edge.ends()}
    if on_rims & set(corners):
        if how == 'chamfer':
            raise Unsupported('a chamfer of all edges that meet in a corner')
        # first the edges that go up, then the rims with their new corners: that makes the same balls as all at once
        first = Part(solid=edges_changed(body, left.values(), how, size))
        again = [edge for face, chosen in rims for ring in chosen for edge in _ring_again(first, face, ring)]
        return edges_changed(first, again, how, size)
    if len(set(corners)) < len(corners):
        raise Unsupported('a fillet or chamfer of only some of the edges that meet in a corner')
    cut = [_rim_cutter(face, chosen, how, size) for face, chosen in rims]
    add = []
    for edge in left.values():
        convex, cutter = _edge_cutter(body, edge, how, size)
        (cut if convex else add).append(cutter)
    solid = body.in_place()
    solid = Manifold.batch_boolean([solid, *add], OpType.Add) if add else solid
    return Manifold.batch_boolean([solid, *cut], OpType.Subtract) if cut else solid


def _smooth(edge):
    """does one face go on in the other along this straight edge"""
    if not edge.is_line:
        return False
    ways = []
    for face in edge.on:
        way = face.surface.way
        if face.kind == GeomType.CYLINDER:
            away = edge.data[0] - face.surface.point
            way = (away - way * away.dot(way)).normalized()
        elif not face.is_planar:
            return False
        ways.append(way)
    return ways[0].cross(ways[1]).length < 1e-6


def _found(body, edge):
    """the edge of `body` in the same place"""
    middle, length = edge.center(), edge.length
    for own in body.edges():
        if not isinstance(own, Seam) and (own.spot(0.5) - middle).length < 1e-4 and abs(own.length - length) < 1e-3 + 1e-3 * length:
            return own
    raise Unsupported('a fillet or chamfer of an edge that is no longer there')


def _ring_again(body, face, ring):
    """the edges of the ring in the same place, after its corners were rounded"""
    lines = [edge.data for edge, _ in ring if edge.is_line]
    for own in body.faces():
        if own.is_planar and own.surface.same(face.surface):
            for other in own._loops():
                for edge, _ in other:
                    if edge.is_line:
                        middle = edge.center()
                        for a, b in lines:
                            if abs((middle - a).length + (b - middle).length - (b - a).length) < 1e-7:
                                return [edge for edge, _ in other]
    raise Unsupported('a fillet or chamfer of an edge that is no longer there')


def _whole(face, ring, left):
    """are all edges of the ring chosen. like in OCC, a fillet goes on where the outline goes on smoothly"""
    picked = {index for index, (edge, _) in enumerate(ring) if id(edge) in left}
    if len(picked) == len(ring):
        return True
    loop = ring_loop(ring, Plane(face.center(), z_dir=face.surface.way).location.inverse())
    arrive, leave = loop.along()
    smooth = [float(arrive[first] @ leave[first]) > 1 - 1e-7 for _, first, _ in loop.runs]
    for run in [*range(len(ring)), *range(len(ring)), *reversed(range(len(ring))), *reversed(range(len(ring)))]:
        if smooth[run] and (run in picked or (run - 1) % len(ring) in picked):
            picked |= {run, (run - 1) % len(ring)}
    return len(picked) == len(ring)


def _wall(face, edge, size):
    """does the material go straight down from this edge of a flat face, further than `size`"""
    other = edge.on[0] if edge.on[1] is face else edge.on[1]
    up = face.surface.way
    if other.is_planar:
        if abs(other.surface.way.dot(up)) > 1e-6:
            return False
    elif other.kind != GeomType.CYLINDER or other.surface.way.cross(up).length > 1e-6:
        return False
    level = face.center().dot(up)
    for own in other._edges:
        depth = level - own.polyline() @ np.array([*up])
        least, most = depth.min(), depth.max()
        if least < -1e-6:
            return False  # the wall goes up, this is an inside corner
        if own is not edge and most > 1e-6 and least < size + 1e-6 and not (own.is_line and least < 1e-6 and most > size + 1e-6):
            return False
    return True


def _round(size):
    """a quarter circle from the wall to the flat end, as (inwards, up)"""
    count = max(4, ceil(steps(size, pi / 2) / 2))
    angles = [i * pi / 2 / count for i in range(count, -1, -1)]
    return [(0.0, -size), *((size * (1 - sin(angle)), size * (cos(angle) - 1)) for angle in angles[1:])]


def _rim_cutter(face, chosen, how, size):
    place = Plane(face.center(), z_dir=face.surface.way).location
    before, after, parts = [], [], []
    for index, ring in enumerate(face._loops()):
        loop = ring_loop(ring, place.inverse())
        loop = loop if (loop.area() > 0) == (index == 0) else loop.reversed()
        picked = any(ring is one for one in chosen)
        before.append(loop)
        after.append(loop.inset(size) if picked else loop)
        if picked:
            parts.append(loop)
    check_moved(before, after)
    if how == 'chamfer':
        slope = [(-BEYOND, -size - BEYOND), (size + BEYOND, BEYOND)]
        around = [slope[-1], (-BEYOND, BEYOND), slope[0]]
    else:
        slope = _round(size)
        around = [slope[-1], (size, BEYOND), (-BEYOND, BEYOND), (-BEYOND, -size), slope[0]]
    # the slope is what stays, the other sides end up in the air
    made = walls(parts, [slope, around], place, closed=True)
    if made.volume() < 0:
        raise Unsupported('a fillet or chamfer that turned inside out')
    return made


def _edge_cutter(body, edge, how, size):
    """for one straight edge between two flat faces that ends square on both sides: is it an outside edge, and the solid to take
    away there, or to add"""
    if not edge.is_line or not all(face.is_planar for face in edge.on):
        raise Unsupported('a fillet or chamfer of this kind of edge')
    a, b = edge.data
    along, length = (b - a).normalized(), (b - a).length
    one, two = (face.surface.way for face in edge.on)
    angle = atan2(one.cross(two).length, one.dot(two))  # between the normals
    if angle < 1e-3 or angle > pi - 1e-2:
        raise Unsupported('a fillet or chamfer of an edge that is nearly flat')
    back = size if how == 'chamfer' else size * tan(angle / 2)
    into = []  # directions into each face, away from the edge
    for face, normal in zip(edge.on, (one, two)):
        way = normal.cross(along)
        points = np.concatenate([own.polyline() for own in face._edges if own is not edge]) - np.array([*a])
        reach, beside = points @ np.array([*way]), points @ np.array([*along])
        if abs(reach.min()) > abs(reach.max()):
            way, reach = -way, -reach
        beside = (beside > -1e-6) & (beside < length + 1e-6)
        if reach[beside].max() < back - 1e-9:
            raise ValueError('Failed creating a fillet or chamfer that size, try a smaller one')
        if ((reach > 1e-6) & (reach < back + 1e-6) & beside).any():
            raise Unsupported('a fillet or chamfer that swallows an edge')
        into.append(way)
    convex = into[0].dot(two) < 0
    for point, out in ((a, -along), (b, along)):
        others = {id(face): face for own in edge.on[0]._edges + edge.on[1]._edges for face in own.on
                  if any((end - point).length < 1e-6 for end in own.ends()) and face not in edge.on}
        if len(others) != 1:
            raise Unsupported('a fillet or chamfer of an edge with a complicated end')
        only = next(iter(others.values()))
        if not only.is_planar or only.surface.way.dot(out) < 1 - 1e-6:
            raise Unsupported('a fillet or chamfer of an edge with a slanted end')
    # the section, in a plane across the edge. an inside corner is filled, and the filling reaches into the material
    place = Plane(a, into[0], along).location
    flat = lambda vector: np.array([*place.inverse().turn(vector)])[:2]
    first, last, sign = flat(into[0] * back), flat(into[1] * back), 1 if convex else -1
    outer = flat((one + two).normalized() * (2 * BEYOND * sign))
    sides = [first + flat(one) * (BEYOND * sign), last + flat(two) * (BEYOND * sign)] if convex else [first, last]
    slope = LINE, np.array([first, last])
    if how == 'fillet':
        middle = first - flat(one) * size * sign
        x, y = first - middle, last - middle
        turn = atan2(x[0] * y[1] - x[1] * y[0], x @ y)
        count = max(4, ceil(steps(size, angle) / 2))
        angles = atan2(x[1], x[0]) + np.linspace(0, turn, count + 1)
        points = np.stack([middle[0] + size * np.cos(angles), middle[1] + size * np.sin(angles)], 1)
        points[0], points[-1] = first, last
        slope = ('arc', *middle.tolist(), float(size)), points
    corners = [last, *([sides[1]] if convex else []), outer, *([sides[0]] if convex else []), first]
    loop = Loop.join([slope, *((LINE, np.array(pair)) for pair in zip(corners, corners[1:]))])
    if loop.area() < 0:
        loop = loop.reversed()
    more = BEYOND if convex else 0.0
    return convex, walls([loop], [[(0.0, -more), (0.0, length + more)]], place)


def corners_changed(sketch, corners, how, size):
    """the same for corners of a sketch"""
    wanted = {corner._key() for corner in corners}
    edges = [edge for edge in sketch._edges_down() if any(end._key() in wanted for end in edge.ends())]
    if len(edges) != len(wanted):
        raise Unsupported('a fillet or chamfer of a corner that is no longer there')
    return edges_changed(sketch, edges, how, size).transform(sketch.place.inverse().matrix())
