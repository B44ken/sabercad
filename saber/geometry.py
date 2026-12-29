import json
from collections import namedtuple
from math import ceil

import numpy as np

from . import ON_BUILD123D, Edge, Face, GeomType, Pos, Vector

FACES = Face,
if not ON_BUILD123D:
    from .kernel import BodyFace
    FACES = Face, BodyFace

KINDS = {GeomType.PLANE: 'plane', GeomType.CYLINDER: 'cylinder', GeomType.LINE: 'line', GeomType.CIRCLE: 'circle'}
ROUND = 0.15  # radians between two points of a curve

Mesh = namedtuple('Mesh', 'vertices faces face_normals bounds')


def numbers(point, digits=4):
    return [round(value, digits) for value in point]


def meshed(shape):
    """triangles sorted by face, no corner shared between two faces so that edges stay crisp, and the face of each one"""
    if ON_BUILD123D:
        shape.mesh(0.05, ROUND)
        corners, triangles, face_of = [], [], []
        for index, face in enumerate(shape.faces()):
            points, faces = face.tessellate(0.05, ROUND)
            triangles += [[corner + len(corners) for corner in triangle] for triangle in faces]
            corners += [[*point] for point in points]
            face_of += [index] * len(faces)
        corners, triangles, face_of = np.array(corners), np.array(triangles), np.array(face_of)
    else:
        corners, triangles, face_of = shape.by_face()
    a, b, c = corners[triangles].transpose(1, 0, 2)
    across = np.cross(b - a, c - a)
    size = np.linalg.norm(across, axis=1)
    normals = across / np.where(size, size, 1)[:, None]
    return Mesh(corners, triangles, normals, np.array([corners.min(0), corners.max(0)])), face_of


def corner_normals(mesh):
    """the mean of the triangles around each corner, by their angle there"""
    out = np.zeros_like(mesh.vertices)
    corners = mesh.vertices[mesh.faces]
    for i in range(3):
        a, b = corners[:, i - 2] - corners[:, i], corners[:, i - 1] - corners[:, i]
        angle = np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), np.einsum('ij,ij->i', a, b))
        for axis in range(3):
            out[:, axis] += np.bincount(mesh.faces[:, i], angle * mesh.face_normals[:, axis], len(out))
    size = np.linalg.norm(out, axis=1)
    return out / np.where(size, size, 1)[:, None]


def write_glb(path, mesh):
    points, normals = mesh.vertices.astype('<f4'), corner_normals(mesh).astype('<f4')
    data = [mesh.faces.astype('<u4').tobytes(), points.tobytes(), normals.tobytes()]
    starts = 0, len(data[0]), len(data[0]) + len(data[1])
    about = {
        'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'name': 'part', 'mesh': 0}],
        'meshes': [{'name': 'part', 'primitives': [{'attributes': {'POSITION': 1, 'NORMAL': 2}, 'indices': 0, 'mode': 4}]}],
        'accessors': [
            {'componentType': 5125, 'type': 'SCALAR', 'bufferView': 0, 'count': mesh.faces.size},
            {'componentType': 5126, 'type': 'VEC3', 'bufferView': 1, 'count': len(points),
             'min': points.min(0).tolist(), 'max': points.max(0).tolist()},
            {'componentType': 5126, 'type': 'VEC3', 'bufferView': 2, 'count': len(points)},
        ],
        'bufferViews': [{'buffer': 0, 'byteOffset': start, 'byteLength': len(part)} for start, part in zip(starts, data)],
        'buffers': [{'byteLength': sum(map(len, data))}],
    }
    text = json.dumps(about).encode()
    text += b' ' * (-len(text) % 4)
    size = lambda value: value.to_bytes(4, 'little')
    body = b''.join(data)
    path.write_bytes(b'glTF' + size(2) + size(28 + len(text) + len(body)) + size(len(text)) + b'JSON' + text
                     + size(len(body)) + b'BIN\0' + body)


def write_stl(path, mesh):
    rows = np.zeros(len(mesh.faces), [('normal', '<f4', 3), ('corners', '<f4', (3, 3)), ('rest', '<u2')])
    rows['normal'], rows['corners'] = mesh.face_normals, mesh.vertices[mesh.faces]
    path.write_bytes(bytes(80) + len(rows).to_bytes(4, 'little') + rows.tobytes())


def matrix(place):
    """the 16 numbers of a Location, column by column"""
    origin = place.position
    columns = [(place * Pos(*unit)).position - origin for unit in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    return [value for column, last in zip([*columns, origin], (0, 0, 0, 1)) for value in (*column, last)]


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
        a, b = (thing.center() if isinstance(thing, (Edge, *FACES)) else Vector(thing) for thing in what)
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
