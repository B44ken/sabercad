"""sketches along a path, and from one to the next"""
from math import cos, hypot, radians

import numpy as np
from manifold3d import triangulate

from .flat import is_arc
from .kernel import BodyFace, Part, Prism, _grid, number, solid_of
from .space import GeomType, Unsupported


def swept(face, path):
    """a face along edges that go on smoothly"""
    if isinstance(face, BodyFace):
        face = face.flat()
    edges = path._edges
    points, ways = [], []
    for edge in edges:
        if edge.points is not None:
            raise Unsupported('a sweep along the edge of a solid')
        if edge.geom_type == GeomType.BSPLINE:
            raise Unsupported('a sweep along a spline')  # one model came out 1.9 % too large, not yet known why
        cuts = np.linspace(0, 1, len(edge.polyline())) if edge.is_line or edge.is_arc else edge._cuts()
        line, along = edge.at(cuts)
        along = along / np.linalg.norm(along, axis=1)[:, None]
        if points:
            if ways[-1][-1] @ along[0] < cos(radians(1)):
                raise Unsupported('a sweep around a sharp corner')
            middle = ways[-1][-1] + along[0]
            ways[-1][-1] = middle / np.linalg.norm(middle)
            line, along = line[1:], along[1:]
        points.append(line)
        ways.append(along.copy())
    counts = [len(line) for line in points]
    points, ways = np.concatenate(points), np.concatenate(ways)
    closed = np.linalg.norm(points[0] - points[-1]) < 1e-6
    if closed:
        raise Unsupported('a sweep that closes')
    start = np.array([*face.place.z_axis.direction])
    if abs(start @ ways[0]) < 1 - 1e-6:
        raise Unsupported('a sweep of a sketch that is not square to its path')
    # in a plane the section keeps upright. out of it only a circle around the path stays the same however it turns
    flat = np.linalg.svd(points - points.mean(0), full_matrices=False)
    normal = flat[2][-1]
    if flat[1][-1] > 1e-6 or np.abs(ways @ normal).max() > 1e-6:
        loop = face.loops[0]
        middle = face.place.inverse().point(points[0])
        if len(face.loops) > 1 or len(loop.runs) > 1 or not is_arc(loop.runs[0][0]) or hypot(
                loop.runs[0][0][1] - middle.X, loop.runs[0][0][2] - middle.Y) > 1e-6:
            raise Unsupported('a sweep along a path that is not flat')
        sides = [np.array([*face.place.x_axis.direction])]
        for old, new in zip(ways, ways[1:]):
            side = sides[-1] - new * (sides[-1] @ new)
            sides.append(side / np.linalg.norm(side))
        sides = np.array(sides)
    else:
        sides = np.repeat(normal[None], len(points), 0)
    others = np.cross(ways, sides)
    frame = np.stack([sides[0], others[0]])
    corners, triangles, faces, base, rings = [], [], [], 0, []
    looks = 1 if start @ ways[0] > 0 else -1
    for loop in face.loops:
        ring = np.column_stack([loop.points, np.zeros(len(loop.points))]) @ np.array(face.place.rows).T + face.place.at
        ring = (ring - points[0]) @ frame.T
        rows = points[:, None] + ring[None, :, :1] * sides[:, None] + ring[None, :, 1:] * others[:, None]
        if (np.einsum('ijk,ik->ij', np.diff(rows, axis=0), ways[:-1] + ways[1:]) <= 0).any():
            raise Unsupported('a sweep around a bend tighter than the sketch')
        corners.append(rows.reshape(-1, 3))
        triangles.append(_grid(base, len(ring), len(points)))
        straight = [edge.is_line for edge in edges]
        first = number(len(edges) * len(loop.runs), lambda i, loop=loop: _along(face, loop, straight, i))
        run = np.repeat(np.arange(len(loop.runs)), [last - begin for _, begin, last in loop.runs])
        piece = np.repeat(np.arange(len(edges)), [counts[0] - 1, *counts[1:]])
        faces.append(np.repeat((first + piece[:, None] * len(loop.runs) + run).reshape(-1), 2))
        rings.append((np.arange(base, base + len(ring)), np.arange(base + len(ring) * (len(points) - 1), base + len(ring) * len(points))))
        base += len(ring) * len(points)
    flat = np.asarray(triangulate([loop.points for loop in face.loops]), 'i8')
    cap = number(2, lambda side: (GeomType.PLANE, points[-1 if side else 0], ways[-1] if side else -ways[0], None, None))
    for side in (0, 1):
        index = np.concatenate([ring[side] for ring in rings])
        triangles.append(index[flat if side else flat[:, ::-1]])
        faces.append(np.full(len(flat), cap + side))
    triangles = np.concatenate(triangles)
    if looks < 0:
        triangles = triangles[:, ::-1]
    return Part(solid=solid_of(np.concatenate(corners), triangles, np.concatenate(faces)))


def _along(face, loop, straight, i):
    piece, run = divmod(i, len(loop.runs))
    if not straight[piece]:
        return (GeomType.OTHER,)
    if sum(1 for _ in straight) > 1:
        return (GeomType.OTHER,)
    return Prism([loop], face.place, 0.0, 1.0)._side(loop, [[(0.0, 0.0), (0.0, 1.0)]], run)
