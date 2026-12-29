"""fillets and chamfers"""
from math import atan2, ceil, cos, pi, sin, tan

import numpy as np
from manifold3d import Manifold, OpType, triangulate

from .curves import steps
from .flat import Loop, check_moved, round_corners
from .kernel import BEYOND, Part, Prism, Seam, _corner, _grid, edge_points, number, ring_loop, solid_of
from .space import GeomType, Plane, Unsupported


def edges_changed(body, edges, end):
    """`end`: ('fillet', radius) or ('chamfer', length, length). edges of `body` get it"""
    body = body.fused()
    edges = list({id(edge): edge for edge in edges if not isinstance(edge, Seam)}.values())  # like OCC, which skips seams
    if not edges:
        raise ValueError('no edges to fillet or chamfer')
    if min(end[1:]) <= 0:
        raise ValueError('a fillet or chamfer needs a size above 0')
    if any(edge.owner is not body for edge in edges):
        edges = [_found(body, edge) for edge in edges]
    prism = body._prism()
    if prism is not None and body._topology[1] is None:
        changed = _prism_changed(prism, edges, end)
        if changed is not None:
            return Part(prisms=[changed])
        real = Part(solid=body.solid)  # not something the recipe can say, work on the triangles
        return edges_changed(real, [_found(real, edge) for edge in edges], end)
    return _cut_edges(body, edges, end)


def _found(body, edge):
    """the edge of `body` in the same place"""
    middle, length = edge.center(), edge.length
    for own in body.edges():
        if (own.center() - middle).length < 1e-4 and abs(own.length - length) < 1e-3 + 1e-3 * length:
            return own
    raise Unsupported('a fillet or chamfer of an edge that is no longer there')


def _spread(loop, picked):
    """like OCC, a fillet goes on where the outline goes on smoothly"""
    arrive, leave = loop.along()
    count, picked = len(loop.runs), set(picked)
    smooth = [float(arrive[first] @ leave[first]) > 1 - 1e-7 for _, first, _ in loop.runs]
    grown = True
    while grown:
        grown = False
        for run in range(count):
            before = (run - 1) % count
            if smooth[run] and (run in picked) != (before in picked):
                picked |= {run, before}
                grown = True
    return picked


def _prism_changed(prism, edges, end):
    roles = [edge.role for edge in edges]
    if None in roles or prism.taper:
        return None
    corners = [(role[1], role[2]) for role in roles if role[0] == 'side']
    rims = {}
    for role in roles:
        if role[0] == 'end':
            rims.setdefault((role[1], role[2]), set()).add(role[3])
    for (side, which), picked in rims.items():
        if prism.ends[side][which] or len(_spread(prism.loops[which], picked)) != len(prism.loops[which].runs):
            return None
    loops, ends = list(prism.loops), [list(own) for own in prism.ends]
    ways = [loop.along() for loop in loops] if corners else []

    def turn(which, corner):
        arrive, leave = ways[which][0][corner], ways[which][1][corner]
        return arrive[0] * leave[1] - arrive[1] * leave[0]
    corners = [(which, corner) for which, corner in corners if abs(turn(which, corner)) > 1e-7]  # the others are smooth already
    if corners:
        if rims:
            # with all edges around a corner rounded alike the corner becomes part of a ball
            whole = {(side, which) for side in (0, 1) for which in range(len(loops))}
            every = [(which, corner) for which, loop in enumerate(loops) for corner in loop.corners()
                     if abs(turn(which, corner)) > 1e-7]
            if end[0] != 'fillet' or set(rims) != whole or set(corners) != set(every):
                raise Unsupported('a fillet or chamfer of only some of the edges that meet in a corner')
        for which in {which for which, _ in corners}:
            wanted = [corner for own, corner in corners if own == which]
            if rims and any(turn(which, corner) < 0 for corner in wanted):
                raise Unsupported('a fillet of all edges around an inside corner')
            loops[which] = round_corners(loops[which], wanted, end[1], None if end[0] == 'fillet' else end[1:])
        if end[0] == 'chamfer' and abs(end[1] - end[2]) > 1e-9:
            raise Unsupported('a chamfer with two lengths')
    if rims and end[0] == 'chamfer' and abs(end[1] - end[2]) > 1e-9:
        raise Unsupported('a chamfer with two lengths')
    for side, which in rims:
        ends[side][which] = end
    changed = Prism(loops, prism.place, prism.low, prism.high, ends)
    changed.rings()  # raises if it does not fit
    for which in range(len(loops)):
        changed.bands(which)
    return changed


def _cut_edges(body, edges, end):
    """with cutters, on any solid: whole outlines of flat faces with straight walls, and single straight edges"""
    if end[0] == 'chamfer' and abs(end[1] - end[2]) > 1e-9:
        raise Unsupported('a chamfer with two lengths')
    size = end[1]
    left = {id(edge): edge for edge in edges}
    cut, add = [], []
    for face in body._known()[0]:
        if not left or not face.is_planar or not any(face is own for edge in left.values() for own in edge.on):
            continue
        rings = face._loops() if len(face._edges) > 1 else [face._edges]
        chosen = [ring for ring in rings if all(id(edge) in left and _wall(face, edge, size) for edge in ring)]
        if chosen:
            cut.append(_rim_cutter(face, rings, chosen, end))
            for ring in chosen:
                for edge in ring:
                    left.pop(id(edge))
    straight = list(left.values())
    seen = set()
    for edge in straight:
        for corner in edge.vertices():
            if corner._key() in seen:
                raise Unsupported('a fillet or chamfer of only some of the edges that meet in a corner')
            seen.add(corner._key())
    for edge in straight:
        convex, cutter = _edge_cutter(body, edge, end)
        (cut if convex else add).append(cutter)
    solid = body.solid
    if add:
        solid = Manifold.batch_boolean([solid, *add], OpType.Add)
    if cut:
        solid = Manifold.batch_boolean([solid, *cut], OpType.Subtract)
    return Part(solid=solid)


def _wall(face, edge, size):
    """does the material go straight down from this edge of a flat face, further than `size`"""
    other = edge.on[0] if edge.on[1] is face else edge.on[1]
    up = face.surface.way
    if other.is_planar:
        if abs(other.surface.way.dot(up)) > 1e-6:
            return False
    elif other.geom_type == GeomType.CYLINDER:
        if other.surface.way.cross(up).length > 1e-6:
            return False
    else:
        return False
    level = face.center().dot(up)
    for own in other._edges:
        points = own.data if own.is_line else edge_points(own).tolist()
        depth = [level - up.dot(point) for point in points]
        least, most = min(depth), max(depth)
        if least < -1e-6:
            return False  # the wall goes up, this is an inside corner
        if own is not edge and most > 1e-6 and least < size + 1e-6 and not (own.is_line and least < 1e-6 and most > size + 1e-6):
            return False
    return True


def _rim_cutter(face, rings, chosen, end):
    up = face.surface.way
    plane = Plane(face.center(), z_dir=up)
    back = plane.location.inverse()
    size = end[1]
    before, after, parts = [], [], []
    for ring in rings:
        loop = ring_loop(ring, back)
        if (loop.area() > 0) != (ring is rings[0]):
            loop = loop.reversed()
        before.append(loop)
        picked = any(ring is one for one in chosen)
        after.append(loop.inset(size) if picked else loop)
        if picked:
            parts.append(loop)
    check_moved(before, after)
    if end[0] == 'chamfer':
        section = [(-BEYOND, size + BEYOND), (size + BEYOND, -BEYOND), (-BEYOND, -BEYOND)]
        flat = 1
    else:
        arc = _corner(end)[::-1]
        section = [(-BEYOND, size), *arc, (size, -BEYOND), (-BEYOND, -BEYOND)]
        flat = len(arc)
    points, triangles, faces, base = [], [], [], 0
    for loop in parts:
        inward, count = loop.inward(), len(loop.points)
        rows = np.stack([np.column_stack([loop.points + inward * by, np.full(count, -down)]) for by, down in section])
        points.append(rows.reshape(-1, 3))
        triangles.append(_grid(base, count, len(section), close_up=True)[:, ::-1])
        # the slope or the arc is what stays, the other sides end up in the air
        start = number(3 * len(loop.runs), lambda i, loop=loop: _rim_side(loop, plane.location, size, end[0], i))
        run = np.repeat(np.arange(len(loop.runs)), [last - first for _, first, last in loop.runs])
        kind = np.full(len(section), 1)
        kind[(1 if end[0] == 'fillet' else 0):][:flat - (end[0] == 'fillet')] = 0
        kind[0] = 2 if end[0] == 'fillet' else 0
        faces.append(np.repeat((start + kind[:, None] * len(loop.runs) + run).reshape(-1), 2))
        base += len(rows) * count
    points = np.concatenate(points) @ np.array(plane.location.rows).T + plane.location.at
    made = solid_of(points, np.concatenate(triangles), np.concatenate(faces))
    if made.volume() < 0:
        raise Unsupported('a fillet or chamfer that turned inside out')
    return made


def _rim_side(loop, place, size, how, i):
    kind, run = divmod(i, len(loop.runs))
    if kind:
        return (GeomType.OTHER,)
    end = ('fillet', size) if how == 'fillet' else ('chamfer', size, size)
    band = [(inwards, -along) for inwards, along in reversed(_corner(end))]
    kind, point, *rest = Prism([loop], place, -1.0, 0.0)._side(loop, [band], run)
    if kind == GeomType.PLANE:  # it faces out of the material that is left
        return kind, point, *rest
    return kind, point, *rest


def _edge_cutter(body, edge, end):
    """for one straight edge between two flat faces that ends square on both sides"""
    if not edge.is_line or not all(face.is_planar for face in edge.on):
        raise Unsupported('a fillet or chamfer of this kind of edge')
    a, b = edge.data
    along = (b - a).normalized()
    one, two = (face.surface.way for face in edge.on)
    size = end[1]
    angle = atan2(one.cross(two).length, one.dot(two))  # between the normals
    if angle < 1e-3 or angle > pi - 1e-2:
        raise Unsupported('a fillet or chamfer of an edge that is nearly flat')
    # directions into each face, away from the edge
    into = []
    for face, normal in zip(edge.on, (one, two)):
        way = normal.cross(along)
        points = np.concatenate([edge_points(own) for own in face._edges if own is not edge])
        reach = (points - np.array([*a])) @ np.array([*way])
        if abs(reach.min()) > abs(reach.max()):
            way, reach = -way, -reach
        into.append((way, reach, points))
    convex = into[0][0].dot(two) < 0
    back = size if end[0] == 'chamfer' else size * tan(angle / 2)
    for way, reach, points in into:
        along_edge = (points - np.array([*a])) @ np.array([*along])
        beside = (along_edge > -1e-6) & (along_edge < (b - a).length + 1e-6)
        if ((reach > 1e-6) & (reach < back + 1e-6) & beside).any() or reach.max() < back + 1e-6:
            raise Unsupported('a fillet or chamfer that swallows an edge')
    # square ends, with nothing beyond them
    ends = []
    for point, out in ((a, -along), (b, along)):
        others = {id(face): face for own in body.edges() for face in own.on
                  if any((end - point).length < 1e-6 for end in (own.spot(0), own.spot(1)))
                  and face not in edge.on}
        if len(others) != 1:
            raise Unsupported('a fillet or chamfer of an edge with a complicated end')
        only = next(iter(others.values()))
        if not only.is_planar or only.surface.way.dot(out) < 1 - 1e-6:
            raise Unsupported('a fillet or chamfer of an edge with a slanted end')
        ends.append(point + out * (BEYOND if convex else 0))
    u, v = into[0][0], into[1][0]
    sign = 1 if convex else -1  # an inside corner is filled, and the filling reaches into the material
    outer = (one + two).normalized() * (BEYOND * sign)
    first, last = u * back, v * back
    if end[0] == 'chamfer':
        slope = (last - first).normalized() * BEYOND * 2
        section = [first - slope, last + slope, outer * 3] if convex else [first, last, outer]
        if convex:
            section = [first, last, last + two * BEYOND, outer * 2, first + one * BEYOND]
    else:
        middle = first - one * size * sign
        x, y = (first - middle) / size, None
        turn = angle
        y = (last - middle) / size - x * cos(turn)
        y = y.normalized()
        count = max(4, ceil(steps(size, turn) / 2))
        arc = [middle + (x * cos(turn * i / count) + y * sin(turn * i / count)) * size for i in range(count + 1)]
        section = [*arc, last + two * BEYOND * sign, outer * 2, first + one * BEYOND * sign]
    if not convex:
        section = [*section[:len(section) - (3 if end[0] == 'fillet' else 1)], outer * 2]
    count = len(section)
    points = np.array([[*(at + corner)] for at in ends for corner in section])
    slopes = count - (3 if convex else 1) - 1
    local = Plane(a, u, u.cross(v))
    flat = np.array([[corner.dot(local.x_dir), corner.dot(local.y_dir)] for corner in section])
    if Loop.polygon(flat).area() < 0:
        raise Unsupported('a fillet or chamfer that turned inside out')
    caps = np.asarray(triangulate([flat]), 'i8')
    normal_along = u.cross(v).dot(along) > 0
    sides = _grid(0, count, 2)
    triangles = np.concatenate([sides, caps[:, ::-1], caps + count])
    if not normal_along:
        triangles = triangles[:, ::-1]
    if end[0] == 'chamfer':
        normal = (one + two).normalized() if back else one
        describe = lambda i: (GeomType.PLANE, a + first, normal, None, None)
    else:
        axis = a + first - one * size * sign
        describe = lambda i: (GeomType.CYLINDER, axis, along, size)
    start = number(1, describe)
    rest = number(2 + count, lambda i: (GeomType.PLANE, a if i == 0 else b, -along if i == 0 else along, None, None)
                  if i < 2 else (GeomType.OTHER,))
    which = np.concatenate([np.repeat([start if i < slopes + (0 if end[0] == 'fillet' else 0) else rest + 2 + i for i in range(count)], 2),
                            np.full(len(caps), rest), np.full(len(caps), rest + 1)])
    return convex, solid_of(points, triangles, which)
