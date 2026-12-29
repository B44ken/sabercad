from math import ceil

import numpy as np
from build123d import Edge, Face, GeomType, Vector
from trimesh import Trimesh

KINDS = {GeomType.PLANE: 'plane', GeomType.CYLINDER: 'cylinder', GeomType.LINE: 'line', GeomType.CIRCLE: 'circle'}
ROUND = 0.15  # radians between two points of a curve


def numbers(point, digits=4):
    return [round(value, digits) for value in point]


def meshed(shape):
    """triangles sorted by face, no corner shared between two faces so that edges stay crisp, and the face of each one"""
    shape.mesh(0.05, ROUND)
    corners, triangles, face_of = [], [], []
    for index, face in enumerate(shape.faces()):
        points, faces = face.tessellate(0.05, ROUND)
        triangles += [[corner + len(corners) for corner in triangle] for triangle in faces]
        corners += [[*point] for point in points]
        face_of += [index] * len(faces)
    return Trimesh(corners, triangles, process=False), np.array(face_of)


def topology(shape, face_of):
    faces, edges, sides = [], [], {}
    for index, face in enumerate(shape.faces()):
        start, end = np.searchsorted(face_of, [index, index + 1]).tolist()
        kind = KINDS.get(face.geom_type, 'other')
        about = {'kind': kind, 'center': numbers(face.center()), 'tris': [start, end - start]}
        if kind == 'plane':
            about['normal'] = numbers(face.normal_at())
        if kind == 'cylinder':
            axis = face.axis_of_rotation
            along = (face.center() - axis.position).dot(axis.direction)
            about['center'] = numbers(axis.position + axis.direction * along)
            about |= {'axis': numbers(axis.direction), 'radius': round(face.radius, 4)}
        faces.append(about)
        for edge in face.edges():
            sides.setdefault(edge, []).append(index)
    for edge, on in sides.items():
        if len(on) < 2:
            continue  # the seam of a round face
        kind = KINDS.get(edge.geom_type, 'other')
        about = {'kind': kind, 'length': round(edge.length, 4), 'faces': on}
        steps = 1 if kind == 'line' else 40
        if kind == 'circle':
            steps = ceil(edge.length / edge.radius / ROUND)
            about |= {'center': numbers(edge.arc_center), 'axis': numbers(edge.normal()), 'radius': round(edge.radius, 4)}
        points = edge.positions([step / steps for step in range(steps + 1)])
        edges.append(about | {'points': [value for point in points for value in numbers(point)]})
    return {'faces': faces, 'edges': edges}


def measure(label, what, box):
    kind, first = 'linear', what[0]
    if first in ('x', 'y', 'z'):
        a, b = Vector(box.min), Vector(box.min)
        setattr(b, first.upper(), getattr(box.max, first.upper()))
    elif len(what) == 2:
        a, b = (thing.center() if isinstance(thing, (Edge, Face)) else Vector(thing) for thing in what)
    elif first.geom_type in (GeomType.CIRCLE, GeomType.CYLINDER):
        kind = 'diameter'
        b = first.position_at(0.5) if isinstance(first, Edge) else first.position_at(0.5, 0.5)
        middle = first.arc_center if isinstance(first, Edge) else first.axis_of_rotation.position
        axis = first.normal() if isinstance(first, Edge) else first.axis_of_rotation.direction
        out = (b - middle) - axis * (b - middle).dot(axis)
        a = b - out * 2
    elif isinstance(first, Edge):
        a, b = first.position_at(0), first.position_at(1)
    else:
        raise ValueError(f'dim("{label}") takes "x", "y" or "z", a round edge or face, a straight edge, or two points')
    return {'label': label, 'kind': kind, 'value': round((b - a).length, 2), 'a': numbers(a), 'b': numbers(b)}
