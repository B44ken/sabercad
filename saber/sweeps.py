"""sketches along a path"""
from math import cos, radians

import numpy as np

from .kernel import Part, number, solid_of
from .rounds import swept_mesh
from .space import GeomType, Unsupported


def swept(place, loops, path):
    """the outline of one face in the x and y of `place`, along edges that go on smoothly in one plane"""
    points, ways, counts = [], [], []
    for edge in path._edges:
        if edge.points is not None or edge.geom_type == GeomType.BSPLINE:
            # a spline came out 1.9 % too large in one model, not yet known why
            raise Unsupported('a sweep along a spline or the edge of a solid')
        line, along = edge.at(edge.cuts())
        along = along / np.linalg.norm(along, axis=1)[:, None]
        if points:
            if ways[-1][-1] @ along[0] < cos(radians(1)):
                raise Unsupported('a sweep around a sharp corner')
            middle = ways[-1][-1] + along[0]
            ways[-1][-1] = middle / np.linalg.norm(middle)
            line, along = line[1:], along[1:]
        points.append(line)
        ways.append(along)
        counts.append(len(line) if counts else len(line) - 1)
    points, ways = np.concatenate(points), np.concatenate(ways)
    start = np.array([*place.z_axis.direction])
    if len(loops) > 1 or np.linalg.norm(points[0] - points[-1]) < 1e-6 or abs(start @ ways[0]) < 1 - 1e-6:
        raise Unsupported('a sweep that closes, of a sketch with holes, or of one that is not square to its path')
    # in a plane the section keeps upright
    normal = np.linalg.svd(points - points.mean(0), full_matrices=False)[2][-1]
    if np.abs((points - points[0]) @ normal).max() > 1e-6 or np.abs(ways @ normal).max() > 1e-6:
        raise Unsupported('a sweep along a path that is not flat')
    loop, across = loops[0], np.cross(ways, normal)
    ring = place.points(np.column_stack([loop.points, np.zeros(len(loop.points))])) - points[0]
    rows = points[:, None] + (ring @ normal)[:, None] * normal + (ring @ across[0])[None, :, None] * across[:, None]
    if (np.einsum('ijk,ik->ij', np.diff(rows, axis=0), ways[:-1] + ways[1:]) <= 0).any():
        raise Unsupported('a sweep around a bend tighter than the sketch')
    # a face for every edge of the path and every run of the outline
    first = number(len(counts) * len(loop.runs), lambda i: (GeomType.OTHER,))
    run = np.repeat(np.arange(len(loop.runs)), [last - begin for _, begin, last in loop.runs])
    faces = first + np.repeat(np.arange(len(counts)), counts)[:, None] * len(loop.runs) + run
    return Part(solid=solid_of(*swept_mesh(rows, False, faces, start @ ways[0] < 0)))
