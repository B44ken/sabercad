"""the project's tests look into the shapes of the Python engine. this gives them the same views of the shapes of the Blood engine.
the solids they get are made anew by manifold3d from corners and triangles, so what is measured is measured by somebody else"""
from types import SimpleNamespace

import numpy as np
from manifold3d import Manifold, Mesh64

from saber.core.engine import ask, numbers
from saber.core.shape import Shape


def solid(shape):
    corners, triangles = mesh(shape)
    return Manifold(Mesh64(corners, triangles.astype('u8')))


def mesh(shape):
    if isinstance(shape, Manifold):
        data = shape.to_mesh64()
        return np.array(data.vert_properties[:, :3]), np.array(data.tri_verts, 'i8')
    only = Shape('its solid', [shape])
    return rows('corners', only), rows('triangles', only).astype('i8')


def rows(what, shape):
    return np.reshape(numbers(what, shape.at), (-1, 3))


name = lambda shape: ask('name', shape.at).decode()
Shape.solid = property(solid)
Shape.corners = property(lambda shape: rows('corners', shape))
Shape.points = property(lambda shape: list(rows('corners', shape)) if name(shape) == 'points' else [])
Shape.curves = property(lambda shape: [rows('corners', shape)] if name(shape) == 'a curve' else [])
Shape.flats = property(lambda shape: [SimpleNamespace(outline=SimpleNamespace(area=lambda: numbers('area', shape.at)[0], to_polygons=lambda: [rows('corners', shape)[:, :2]]))]
                       if 'a flat' in name(shape) else [])
Shape.parts = property(lambda shape: [] if name(shape) == 'nothing' else [name(shape)])
Shape.later = property(lambda shape: 'a solid' in name(shape))


def vector(row):
    return tuple(float(x) for x in row)
